"""/model3d - KaiYou writes a Blender (bpy) script, we validate it, run Blender headless, and hand back a preview
PNG plus .glb and .obj files.

  /model3d <description>      local LLM writes the script; validate; render + export
  /model3d run <script.py>    same validation and pipeline for a hand-written script

The script is UNTRUSTED. validate_script() is a static AST allow-list (imports, builtins, attributes). The wrapper
that Blender runs is written by this module, clears the scene, execs the validated script with a restricted
__builtins__ (defense in depth), then renders and exports. Everything lands in the creations folder.

Public API (for nova/create.py): generate(), run_script_file(), validate_script(), creations_dir(), find_blender(),
output_stem(), COMMANDS, run().
"""
import ast
import json
import os
import re
import subprocess
import sys
import time

IS_WIN = sys.platform == "win32"
TIMEOUT = 120
ALLOWED_IMPORTS = {"bpy", "bmesh", "mathutils", "math", "random"}
BLENDER_INSTALL = "winget install BlenderFoundation.Blender"

COMMANDS = {
    "model3d": {"usage": "/model3d <description>  |  /model3d run <script.py>",
                "desc": "Describe a 3D model; Blender builds it and gives you a preview PNG, .glb and .obj",
                "group": "Media"},
}

# Names that may not appear at all (call or reference).
FORBIDDEN_NAMES = {"open", "exec", "eval", "compile", "__import__", "globals", "locals", "vars", "dir", "input",
                   "breakpoint", "exit", "quit", "memoryview", "help"}
# getattr/setattr/delattr only with a constant, non-underscore attribute name.
GUARDED_CALLS = {"getattr", "setattr", "delattr", "hasattr"}
# Attribute names that may not appear anywhere (file ops, handlers, preferences, scripting).
FORBIDDEN_ATTRS = {"app", "wm", "script", "utils", "preferences", "libraries", "save", "save_render",
                   "save_as_mainfile", "save_mainfile", "write", "load", "filepath_raw", "system", "popen",
                   "handlers", "timers"}
FORBIDDEN_OPS_PREFIX = ("import_", "export_")
# `from bpy import X` may only bring in these names.
BPY_FROM_OK = {"data", "context", "types", "props"}


# ------------------------------------------------------------------ validation
def validate_script(src):
    """Static safety check. Returns (ok, [error strings]). Never executes the code."""
    errors = []
    try:
        tree = ast.parse(src)
    except SyntaxError as e:
        return False, [f"syntax error line {e.lineno}: {e.msg}"]

    def bad(node, msg):
        errors.append(f"line {getattr(node, 'lineno', '?')}: {msg}")

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for a in node.names:
                if a.name.split(".")[0] not in ALLOWED_IMPORTS:
                    bad(node, f"import of '{a.name}' is not allowed")
                elif a.name != a.name.split(".")[0]:
                    bad(node, f"import of submodule '{a.name}' is not allowed (use 'import {a.name.split('.')[0]}')")
        elif isinstance(node, ast.ImportFrom):
            mod = node.module or ""
            root = mod.split(".")[0]
            if node.level or root not in ALLOWED_IMPORTS:
                bad(node, f"from-import of '{'.' * node.level}{mod}' is not allowed")
            elif any(a.name == "*" for a in node.names):
                bad(node, "star imports are not allowed")
            elif root == "bpy" and (mod != "bpy" or any(a.name not in BPY_FROM_OK for a in node.names)):
                bad(node, "only 'from bpy import data/context/types/props' is allowed")
            elif root != "bpy" and mod != root:
                bad(node, f"from-import of submodule '{mod}' is not allowed")
        elif isinstance(node, ast.Name):
            if node.id in FORBIDDEN_NAMES:
                bad(node, f"use of '{node.id}' is not allowed")
            elif node.id.startswith("__"):
                bad(node, f"name '{node.id}' is not allowed")
            elif node.id in GUARDED_CALLS:
                pass  # checked at the Call
        elif isinstance(node, ast.Attribute):
            if node.attr.startswith("__"):
                bad(node, f"attribute '{node.attr}' is not allowed")
            elif node.attr in FORBIDDEN_ATTRS:
                bad(node, f"attribute '{node.attr}' is not allowed (file/system/handler access)")
            elif node.attr.startswith(FORBIDDEN_OPS_PREFIX):
                bad(node, f"'{node.attr}' does file I/O; the wrapper exports for you")
        elif isinstance(node, ast.Call):
            f = node.func
            if isinstance(f, ast.Name) and f.id in GUARDED_CALLS:
                arg = node.args[1] if len(node.args) > 1 else None
                if not (isinstance(arg, ast.Constant) and isinstance(arg.value, str) and not arg.value.startswith("_")):
                    bad(node, f"{f.id}() needs a plain constant attribute name")
        elif isinstance(node, ast.Constant) and isinstance(node.value, str):
            if node.value.startswith("__") and node.value.isidentifier():
                bad(node, f"string '{node.value}' looks like a dunder lookup")
        elif isinstance(node, (ast.Global, ast.Nonlocal)):
            pass
    seen, out = set(), []
    for e in errors:
        if e not in seen:
            seen.add(e)
            out.append(e)
    return not out, out


def extract_code(text):
    """Pull the python out of an LLM reply (fenced block preferred)."""
    m = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text or "", re.S | re.I)
    if m:
        return max(m, key=len).strip() + "\n"
    return (text or "").strip() + "\n"


# ------------------------------------------------------------------ paths and naming
def creations_dir():
    nh = os.environ.get("NOVA_HOME")
    d = os.path.join(nh, "creations") if nh else os.path.join(os.path.expanduser("~"), "Pictures", "KaiYou")
    os.makedirs(d, exist_ok=True)
    return d


def slugify(text, maxlen=32):
    s = re.sub(r"[^a-z0-9]+", "-", (text or "").lower()).strip("-")[:maxlen].strip("-")
    return s or "model"


def output_stem(description, now=None):
    """model3d_{yyyymmdd-hhmmss}_{slug}; add .png/.glb/.obj/.py/.json"""
    return f"model3d_{time.strftime('%Y%m%d-%H%M%S', now or time.localtime())}_{slugify(description)}"


def find_blender():
    """Path to Blender, honoring an explicit portable/custom install before auto-discovery."""
    configured = os.environ.get("KAIYOU_BLENDER_PATH", "").strip().strip('"')
    if configured:
        candidate = os.path.join(configured, "blender.exe") if os.path.isdir(configured) else configured
        if os.path.isfile(candidate):
            return candidate
    try:
        from .powertools import _find_tool
        hit = _find_tool("blender")
        if hit:
            return hit
    except Exception:
        pass
    import glob
    import shutil
    cands = [shutil.which("blender")]
    if IS_WIN:
        for env in ("ProgramFiles", "ProgramW6432"):
            base = os.environ.get(env)
            if base:
                cands += sorted(glob.glob(os.path.join(base, "Blender Foundation", "Blender*", "blender.exe")), reverse=True)
    for c in cands:
        if c and os.path.isfile(c):
            return c
    return None


# ------------------------------------------------------------------ Blender wrapper (written by us, not the LLM)
WRAPPER = r'''
import sys, os, math, json, builtins
import bpy
from mathutils import Vector

argv = sys.argv[sys.argv.index("--") + 1:]
SCRIPT, STEM = argv[0], argv[1]
ALLOWED = %(allowed)r
BANNED = %(banned)r

def _imp(name, globals=None, locals=None, fromlist=(), level=0):
    if level or name.split(".")[0] not in ALLOWED:
        raise ImportError("import not allowed: " + name)
    return builtins.__import__(name, globals, locals, fromlist, level)

safe = {k: v for k, v in vars(builtins).items() if k not in BANNED}
safe["__import__"] = _imp

bpy.ops.wm.read_factory_settings(use_empty=True)
for coll in (bpy.data.objects, bpy.data.meshes, bpy.data.materials, bpy.data.cameras, bpy.data.lights):
    for it in list(coll):
        coll.remove(it)

with open(SCRIPT, "r", encoding="utf-8") as f:
    code = f.read()
exec(compile(code, SCRIPT, "exec"), {"__name__": "model3d_script", "__builtins__": safe})

meshes = [o for o in bpy.context.scene.objects if o.type in {"MESH", "CURVE", "SURFACE", "FONT"}]
if not meshes:
    raise RuntimeError("script produced no geometry")
lo = Vector((1e9, 1e9, 1e9)); hi = Vector((-1e9, -1e9, -1e9))
for o in meshes:
    for c in o.bound_box:
        w = o.matrix_world @ Vector(c)
        lo = Vector(map(min, lo, w)); hi = Vector(map(max, hi, w))
center = (lo + hi) / 2
size = max((hi - lo).length, 0.1)

scene = bpy.context.scene
if not any(o.type == "CAMERA" for o in scene.objects):
    cam_data = bpy.data.cameras.new("m3d_cam")
    cam = bpy.data.objects.new("m3d_cam", cam_data)
    scene.collection.objects.link(cam)
    cam.location = center + Vector((0.9, -1.1, 0.7)) * size * 1.15
    direction = center - cam.location
    cam.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
    scene.camera = cam
if not any(o.type == "LIGHT" for o in scene.objects):
    sun = bpy.data.objects.new("m3d_sun", bpy.data.lights.new("m3d_sun", "SUN"))
    scene.collection.objects.link(sun)
    sun.rotation_euler = (math.radians(50), 0, math.radians(35))

scene.render.engine = "BLENDER_WORKBENCH"
try:
    scene.display.shading.light = "STUDIO"
    scene.display.shading.color_type = "MATERIAL"
except Exception:
    pass
scene.render.resolution_x, scene.render.resolution_y = 960, 720
scene.render.image_settings.file_format = "PNG"
scene.render.filepath = STEM + ".png"
bpy.ops.render.render(write_still=True)

bpy.ops.object.select_all(action="DESELECT")
for o in meshes:
    o.select_set(True)
bpy.context.view_layer.objects.active = meshes[0]
bpy.ops.export_scene.gltf(filepath=STEM + ".glb", export_format="GLB", use_selection=True)
try:
    bpy.ops.wm.obj_export(filepath=STEM + ".obj", export_selected_objects=True)
except AttributeError:
    bpy.ops.export_scene.obj(filepath=STEM + ".obj", use_selection=True)
print("MODEL3D_OK " + json.dumps({"objects": len(meshes), "size": round(size, 3)}))
'''


def build_wrapper():
    return WRAPPER % {"allowed": sorted(ALLOWED_IMPORTS), "banned": sorted(FORBIDDEN_NAMES - {"__import__"})}


def _run_blender(blender, wrapper_path, script_path, stem_path, cwd, timeout=TIMEOUT):
    """Run Blender headless at below-normal priority. Returns (rc, output_text, timed_out). Tests replace this."""
    cmd = [blender, "--background", "--factory-startup", "--python", wrapper_path, "--", script_path, stem_path]
    kw = {}
    if IS_WIN:
        kw["creationflags"] = 0x08000000 | 0x00004000  # NO_WINDOW | BELOW_NORMAL_PRIORITY_CLASS
    else:
        kw["preexec_fn"] = lambda: os.nice(5)
    try:
        p = subprocess.run(cmd, cwd=cwd, capture_output=True, timeout=timeout, stdin=subprocess.DEVNULL, **kw)
        return p.returncode, (p.stdout.decode("utf-8", "replace") + "\n" + p.stderr.decode("utf-8", "replace")), False
    except subprocess.TimeoutExpired:
        return -1, f"Blender timed out after {timeout}s", True
    except Exception as e:
        return -1, str(e), False


def _error_tail(out, n=1500):
    """The useful part of Blender's output: the traceback if present, else the tail."""
    i = out.rfind("Traceback")
    return (out[i:] if i >= 0 else out)[-n:].strip()


# ------------------------------------------------------------------ LLM
SYSTEM_PROMPT = (
    "You write Blender Python (bpy) scripts that build a 3D model. Output ONE python code block and nothing else.\n"
    "Rules: only import bpy, bmesh, mathutils, math, random. No file or system access, no open/exec/eval, no "
    "underscore-prefixed attributes, no bpy.ops.wm, bpy.ops.script, bpy.app, import/export operators. The scene is "
    "already empty; do not delete things, do not render, do not save or export - that is handled for you. Build with "
    "bpy.ops.mesh.primitive_* , bmesh, modifiers (bevel, array, mirror, subsurf), and simple materials "
    "(bpy.data.materials.new with use_nodes and a Principled BSDF base color). Keep the model centered near the "
    "origin, roughly 2 units across, resting on z=0. Add no camera or light unless needed."
)


def _default_llm_fn():
    from . import config
    from .llm import LLM
    cfg = config.Config()
    llm = LLM(cfg)
    model = cfg.get("code_model") or cfg.get("model")
    return lambda messages: llm.chat(messages, model=model, timeout=300)


# ------------------------------------------------------------------ pipeline
def _result(ok, text, **kw):
    d = {"ok": ok, "text": text, "needs_confirm": False, "confirm_cmd": None, "png": None, "glb": None, "obj": None,
         "script": None, "sidecar": None, "error": None}
    d.update(kw)
    return d


def _write_sidecar(path, meta):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(meta, f, indent=2)


def _process(script_src, stem, meta, progress=None, retry_fn=None):
    """Validate + run Blender for script_src. retry_fn(error_text) -> new script source or None.
    Returns result dict. Always saves the (last) script and a JSON sidecar."""
    say = progress or (lambda s: None)
    out = creations_dir()
    stem_path = os.path.join(out, stem)
    script_path = stem_path + ".py"
    attempts = []
    blender = None
    for attempt in (1, 2):
        ok, errs = validate_script(script_src)
        with open(script_path, "w", encoding="utf-8") as f:
            f.write(script_src)
        meta["script"] = script_src
        if not ok:
            err = "script rejected by safety validator:\n" + "\n".join(errs)
            attempts.append({"attempt": attempt, "stage": "validate", "error": err})
        else:
            blender = blender or find_blender()
            if not blender:
                attempts.append({"attempt": attempt, "stage": "blender", "error": "Blender not installed"})
                meta["attempts"] = attempts
                sc = stem_path + ".json"
                _write_sidecar(sc, meta)
                return _result(False, "Blender isn't installed, so I could not build the model. The script passed "
                               f"validation and is saved at `{script_path}`.\nInstall Blender with:\n"
                               f"`{BLENDER_INSTALL}`\nthen run `/model3d run {script_path}`.",
                               script=script_path, sidecar=sc, error="blender missing")
            say(f"Running Blender (attempt {attempt})...\n")
            wp = stem_path + ".wrapper.py"
            with open(wp, "w", encoding="utf-8") as f:
                f.write(build_wrapper())
            rc, log, timed = _run_blender(blender, wp, script_path, stem_path, out)
            try:
                os.remove(wp)
            except OSError:
                pass
            files = {e: stem_path + "." + e for e in ("png", "glb", "obj")}
            if rc == 0 and "MODEL3D_OK" in log and all(os.path.exists(p) for p in files.values()):
                meta["attempts"] = attempts + [{"attempt": attempt, "stage": "blender", "error": None}]
                meta["outputs"] = files
                sc = stem_path + ".json"
                _write_sidecar(sc, meta)
                return _result(True, "Model built.\n"
                               f"- Preview: `{files['png']}`\n- glTF: `{files['glb']}`\n- OBJ: `{files['obj']}`\n"
                               f"- Script: `{script_path}`", png=files["png"], glb=files["glb"], obj=files["obj"],
                               script=script_path, sidecar=sc)
            err = "Blender timed out" if timed else "Blender failed:\n" + _error_tail(log)
            attempts.append({"attempt": attempt, "stage": "blender", "error": err})
        if attempt == 1 and retry_fn:
            say("That failed; asking the model to fix it...\n")
            try:
                new = retry_fn(attempts[-1]["error"])
            except Exception as e:
                attempts.append({"attempt": 2, "stage": "llm", "error": str(e)})
                break
            if not new:
                break
            script_src = new
            continue
        break
    meta["attempts"] = attempts
    sc = stem_path + ".json"
    _write_sidecar(sc, meta)
    last = attempts[-1]["error"] if attempts else "unknown error"
    return _result(False, f"I couldn't build that model.\n```\n{last[-1200:]}\n```\nThe last script is saved at "
                   f"`{script_path}` if you want to edit it and use `/model3d run`.", script=script_path,
                   sidecar=sc, error=last)


def generate(description, llm_fn=None, progress=None, now=None):
    """Description -> LLM script -> validate -> Blender -> {ok,text,png,glb,obj,script,sidecar,error}.
    llm_fn(messages) -> str; defaults to the configured code_model/model via Ollama. progress(str) is optional."""
    description = (description or "").strip()
    if not description:
        return _result(False, "Describe the model, e.g. `/model3d a low-poly oak tree`.", error="empty")
    try:
        fn = llm_fn or _default_llm_fn()
        msgs = [{"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": f"Build this 3D model: {description}"}]
        (progress or (lambda s: None))("Writing the Blender script...\n")
        reply = fn(msgs)
    except Exception as e:
        return _result(False, f"The local model could not write the script ({e}). Is Ollama running?", error=str(e))
    src = extract_code(reply)

    def retry(err):
        m2 = msgs + [{"role": "assistant", "content": reply},
                     {"role": "user", "content": "That script failed:\n" + err + "\nReturn the corrected full script "
                      "as one python code block, following the rules."}]
        return extract_code(fn(m2))

    meta = {"prompt": description, "created": time.strftime("%Y-%m-%d %H:%M:%S", now or time.localtime()),
            "kind": "generated"}
    return _process(src, output_stem(description, now), meta, progress, retry)


def run_script_file(path, progress=None, now=None):
    """Same validation and pipeline for a hand-written script file (no LLM, no retry)."""
    path = os.path.expanduser((path or "").strip().strip('"'))
    if not os.path.isfile(path):
        return _result(False, f"Script not found: `{path}`", error="not found")
    try:
        with open(path, "r", encoding="utf-8") as f:
            src = f.read()
    except (OSError, UnicodeDecodeError) as e:
        return _result(False, f"Could not read `{path}`: {e}", error=str(e))
    name = os.path.splitext(os.path.basename(path))[0]
    meta = {"prompt": f"run {path}", "created": time.strftime("%Y-%m-%d %H:%M:%S", now or time.localtime()),
            "kind": "script"}
    return _process(src, output_stem(name, now), meta, progress, None)


# ------------------------------------------------------------------ command entry
def run(name, args=""):
    if name != "model3d":
        return {"text": f"Unknown command {name}", "needs_confirm": False, "confirm_cmd": None}
    args = (args or "").strip()
    if not args:
        return {"text": "Usage: " + COMMANDS["model3d"]["usage"], "needs_confirm": False, "confirm_cmd": None}

    def gen():
        pieces = []
        if args.lower().startswith("run ") or args.lower() == "run":
            res = run_script_file(args[3:], progress=pieces.append)
        else:
            res = generate(args, progress=pieces.append)
        yield from pieces
        yield "\n" + res["text"]
    from nova import jobs
    return jobs.submit_run("3d", args[4:].strip() if args.lower().startswith("run ") else args, "/model3d " + args, gen)
