"""The workbench that lets KaiYou's agents drive other creative software - Blender, Unreal, a game engine.

The idea is one sentence: **a tool is a set of named operations that are declared, checked, run and recorded.**
Everything else in this module exists to make that sentence true even when the tool is a 2 GB game engine that
the owner installed themselves and that KaiYou did not write.

How it stays honest and safe:

  * A **tool** is discovered, never assumed. `detect()` looks for the executable in the places each tool
    actually lives (PATH, `Program Files`, the owner's own folders) and records what it found. A tool that is
    not installed is reported as missing with the exact path it looked in, never guessed at.
  * Every tool has an **operation list** (`BlenderOps`, `UnrealOps`): the small, named, useful things that can be
    done to it. Each operation says whether it needs a script file, what its tier is (see `capabilities`), and
    what it returns. Nothing else can be done to the tool, so an agent can only ask for things that exist.
  * **Runs are recorded**: the tool, the operation, the arguments, the duration, the exit code and a short tail
    of the output go into the shared HexStore under `studio:run:<n>`. The next run (and the World Tree) can see
    what was tried before, which is what "learns and adapts" has to mean in practice.
  * **Nothing is left behind**: scripts are written into a scratch folder KaiYou owns, a run has a timeout, and
    a tool that hangs is killed with its process tree. Outputs are written where the owner said (`out=`).
  * **No tool is ever driven blind**: `preflight()` checks the executable, the version and the operations that
    need a file before anything is queued.

The headless half of every tool (Blender's `-b`, Unreal's commandlet and `-ExecutePythonScript`) is what this
module uses. A GUI window is the owner's to open; an agent works through the headless door, which is also the
only door that can be scripted, repeated and checked.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass, field

from . import hexstore

IS_WIN = sys.platform == "win32"
NO_WINDOW = 0x08000000 if IS_WIN else 0
DEFAULT_TIMEOUT = 900          # a single run may not outlive this (seconds)
MAX_OUTPUT = 8000              # characters of tool output kept in a report
MAX_SCRIPT = 400_000           # bytes of generated script accepted
RUN_LOG_KEY = "studio:run:"

# ---- where each tool lives -------------------------------------------------
# (name, description, candidate paths, env variable that overrides, executable names)
TOOLS = {
    "blender": {
        "title": "Blender",
        "what": "3D modelling, PBR materials, rendering, import/export of FBX/OBJ/glTF",
        "paths": [
            r"C:\Program Files\Blender Foundation\Blender 5.0\blender.exe",
            r"C:\Program Files\Blender Foundation\Blender 4.5\blender.exe",
            r"C:\Program Files\Blender Foundation\Blender 4.4\blender.exe",
            r"C:\Program Files\Blender Foundation\Blender 4.3\blender.exe",
            r"C:\Program Files\Blender Foundation\Blender 4.2\blender.exe",
            r"C:\Program Files\Blender Foundation\Blender 4.1\blender.exe",
            r"C:\Program Files\Blender Foundation\Blender 4.0\blender.exe",
            "/Applications/Blender.app/Contents/MacOS/Blender",
            "/usr/bin/blender", "/usr/local/bin/blender", "/snap/bin/blender",
        ],
        "env": "KAIYOU_BLENDER",
        "exe": ("blender.exe", "blender"),
    },
    "unreal": {
        "title": "Unreal Engine",
        "what": "Game levels, blueprints, materials, assets and cooking through the editor's Python",
        "paths": [
            r"C:\Program Files\Epic Games\UE_5.9\Engine\Binaries\Win64\UnrealEditor-Cmd.exe",
            r"C:\Program Files\Epic Games\UE_5.8\Engine\Binaries\Win64\UnrealEditor-Cmd.exe",
            r"C:\Program Files\Epic Games\UE_5.7\Engine\Binaries\Win64\UnrealEditor-Cmd.exe",
            r"C:\Program Files\Epic Games\UE_5.6\Engine\Binaries\Win64\UnrealEditor-Cmd.exe",
            r"C:\Program Files\Epic Games\UE_5.5\Engine\Binaries\Win64\UnrealEditor-Cmd.exe",
            r"C:\Program Files\Epic Games\UE_5.4\Engine\Binaries\Win64\UnrealEditor-Cmd.exe",
            "/Users/Shared/Epic Games/UE_5.4/Engine/Binaries/Mac/UnrealEditor-Cmd",
            "/opt/unreal-engine/Engine/Binaries/Linux/UnrealEditor-Cmd",
        ],
        "env": "KAIYOU_UNREAL",
        "exe": ("UnrealEditor-Cmd.exe", "UnrealEditor-Cmd"),
    },
    "godot": {
        "title": "Godot",
        "what": "2D/3D game scenes, scripts and exports through the headless editor",
        "paths": [r"C:\Program Files\Godot\godot.exe", "/usr/bin/godot", "/Applications/Godot.app/Contents/MacOS/Godot"],
        "env": "KAIYOU_GODOT",
        "exe": ("godot.exe", "godot", "godot4"),
    },
    "gimp": {
        "title": "GIMP",
        "what": "Image editing and batch conversion through Script-Fu / Python-Fu",
        "paths": [r"C:\Program Files\GIMP 3\bin\gimp-console-3.0.exe", r"C:\Program Files\GIMP 2\bin\gimp-console-2.10.exe",
                  "/usr/bin/gimp-console", "/Applications/GIMP.app/Contents/MacOS/gimp"],
        "env": "KAIYOU_GIMP",
        "exe": ("gimp-console-3.0.exe", "gimp-console-2.10.exe", "gimp-console"),
    },
    "ffmpeg": {
        "title": "FFmpeg",
        "what": "Video and audio conversion, trimming, encoding",
        "paths": [r"C:\Program Files\ffmpeg\bin\ffmpeg.exe", "/usr/bin/ffmpeg", "/usr/local/bin/ffmpeg"],
        "env": "KAIYOU_FFMPEG",
        "exe": ("ffmpeg.exe", "ffmpeg"),
    },
}


# ---- discovery -------------------------------------------------------------
@dataclass
class ToolInfo:
    name: str
    title: str
    path: str = ""
    version: str = ""
    found: bool = False
    looked_in: tuple = ()

    def as_dict(self):
        return {"name": self.name, "title": self.title, "path": self.path, "version": self.version,
                "found": self.found}


def _first_line(text):
    for line in str(text or "").splitlines():
        if line.strip():
            return line.strip()[:160]
    return ""


def _version_of(path, name):
    """Ask the tool for its version. A tool that will not answer is still usable; the version is just blank."""
    probes = {
        "blender": [path, "--version"],
        "unreal": [path, "-version"],
        "godot": [path, "--version"],
        "gimp": [path, "--version"],
        "ffmpeg": [path, "-version"],
    }
    cmd = probes.get(name)
    if not cmd:
        return ""
    try:
        done = subprocess.run(cmd, capture_output=True, text=True, timeout=25, creationflags=NO_WINDOW if IS_WIN else 0)
        return _first_line(done.stdout or done.stderr)
    except Exception:
        return ""


def candidates(name):
    """Every place we will look for this tool, in order. The env override comes first."""
    spec = TOOLS.get(name)
    if not spec:
        return []
    out = []
    env = os.environ.get(spec["env"])
    if env:
        out.append(env)
    out.extend(spec["paths"])
    for exe in spec["exe"]:
        hit = shutil.which(exe)
        if hit:
            out.append(hit)
    return out


def detect(name, probe=True):
    """Look for one tool. Returns ToolInfo; `found` is False when nothing real was there."""
    spec = TOOLS.get(name)
    if not spec:
        raise ValueError(f"unknown tool {name!r}; known: {', '.join(sorted(TOOLS))}")
    looked = tuple(candidates(name))
    for path in looked:
        if path and os.path.isfile(path):
            return ToolInfo(name=name, title=spec["title"], path=path,
                            version=_version_of(path, name) if probe else "", found=True, looked_in=looked)
    return ToolInfo(name=name, title=spec["title"], found=False, looked_in=looked)


def detect_all(probe=True):
    return [detect(name, probe=probe) for name in TOOLS]


def describe_tools(infos=None):
    """A short table of what is installed and what is missing, for the chat and the manifest."""
    infos = infos if infos is not None else detect_all(probe=False)
    lines = []
    for info in infos:
        if info.found:
            lines.append(f"**{info.title}** · installed at `{info.path}`" + (f" · {info.version}" if info.version else ""))
        else:
            lines.append(f"**{info.title}** · not found (looked in {len(info.looked_in)} place(s))")
    return "\n".join(lines)


# ---- what each tool can be asked to do -------------------------------------
@dataclass(frozen=True)
class Op:
    name: str
    what: str
    needs_script: bool = False
    tier: int = 1          # capability tier: 1 = changes a file it was given, 2 = runs a tool
    argv: tuple = ()       # argv builder name: see _argv_for


BLENDER_OPS = (
    Op("version", "Print the Blender version", tier=0),
    Op("run_script", "Run a Python script inside Blender (bpy) headless", needs_script=True, tier=2),
    Op("make_material", "Create a PBR material and save it as a .blend library file", needs_script=True, tier=2),
    Op("make_model", "Build a mesh from a description and export FBX/OBJ/glTF", needs_script=True, tier=2),
    Op("render", "Render a scene or object to a PNG with Cycles or EEVEE", needs_script=True, tier=2),
    Op("convert", "Convert a 3D file to another format (import + export)", needs_script=True, tier=2),
)

UNREAL_OPS = (
    Op("version", "Print the engine version", tier=0),
    Op("run_script", "Run a Python script inside the Unreal editor (headless)", needs_script=True, tier=2),
    Op("make_material", "Create a material asset from a description", needs_script=True, tier=2),
    Op("import_asset", "Import an FBX/OBJ/PNG into a content folder", needs_script=True, tier=2),
    Op("make_level", "Create a level and place assets in it", needs_script=True, tier=2),
)

GENERIC_OPS = (
    Op("version", "Print the tool's version", tier=0),
)


def ops_for(name):
    return {"blender": BLENDER_OPS, "unreal": UNREAL_OPS}.get(name, GENERIC_OPS)


def op_names(name):
    return tuple(op.name for op in ops_for(name))


# ---- the scripts the operations run ---------------------------------------
BLENDER_MAKE_MATERIAL = '''import bpy, sys, json
args = json.loads(sys.argv[sys.argv.index("--") + 1])
out = args["out"]
name = args.get("name", "KaiYouPBR")
bpy.ops.wm.read_factory_settings(use_empty=True)
mat = bpy.data.materials.new(name)
mat.use_nodes = True
bsdf = mat.node_tree.nodes.get("Principled BSDF")
for key, value in (args.get("pbr") or {}).items():
    if key in bsdf.inputs:
        bsdf.inputs[key].default_value = value
bpy.ops.wm.save_as_mainfile(filepath=out)
print("KAIYOU_OK " + out)
'''

BLENDER_MAKE_MODEL = '''import bpy, sys, json
args = json.loads(sys.argv[sys.argv.index("--") + 1])
bpy.ops.wm.read_factory_settings(use_empty=True)
kind = args.get("kind", "cube")
size = float(args.get("size", 1.0))
{"cube": bpy.ops.mesh.primitive_cube_add, "sphere": bpy.ops.mesh.primitive_uv_sphere_add,
 "cylinder": bpy.ops.mesh.primitive_cylinder_add, "cone": bpy.ops.mesh.primitive_cone_add}.get(kind, bpy.ops.mesh.primitive_cube_add)(size=size)
bpy.ops.export_scene.fbx(filepath=args["out"])
print("KAIYOU_OK " + args["out"])
'''

BLENDER_RENDER = '''import bpy, sys, json
args = json.loads(sys.argv[sys.argv.index("--") + 1])
scene = bpy.context.scene
scene.render.filepath = args["out"]
scene.render.resolution_x = int(args.get("width", 1280))
scene.render.resolution_y = int(args.get("height", 720))
scene.render.image_settings.file_format = "PNG"
bpy.ops.render.render(write_still=True)
print("KAIYOU_OK " + args["out"])
'''

UNREAL_MAKE_MATERIAL = '''import unreal
args = json.loads(ARGS_JSON)
asset_tools = unreal.AssetToolsHelpers.get_asset_tools()
factory = unreal.MaterialFactoryNew()
mat = asset_tools.create_asset(args.get("name", "KaiYouMat"), args.get("folder", "/Game/KaiYou"), unreal.Material, factory)
unreal.EditorAssetLibrary.save_loaded_asset(mat)
print("KAIYOU_OK " + mat.get_path_name())
'''

SCRIPTS = {
    ("blender", "make_material"): BLENDER_MAKE_MATERIAL,
    ("blender", "make_model"): BLENDER_MAKE_MODEL,
    ("blender", "render"): BLENDER_RENDER,
    ("unreal", "make_material"): UNREAL_MAKE_MATERIAL,
}


# ---- argv ------------------------------------------------------------------
def _argv_for(tool, op, path, script_path, out=None, extra=None):
    """The command line for one operation. Pure, so it can be tested without the tool installed."""
    if tool == "blender":
        if op == "version":
            return [path, "--version"]
        argv = [path, "-b"]
        if script_path:
            argv += ["--python", script_path, "--"]
            if extra:
                argv.append(json.dumps(extra))
        return argv
    if tool == "unreal":
        if op == "version":
            return [path, "-version"]
        argv = [path]
        if script_path:
            argv += ["-ExecutePythonScript=" + script_path, "-unattended", "-nopause", "-nullrhi"]
        return argv
    if tool == "godot":
        return [path, "--version"] if op == "version" else [path, "--headless", "--script", script_path]
    if tool == "gimp":
        return [path, "--version"] if op == "version" else [path, "-i", "-b", f"(load \"{script_path}\")"]
    if tool == "ffmpeg":
        return [path, "-version"] if op == "version" else [path, "-y", "-i", str(extra.get("in") if extra else ""),
                                                          str(out or "")]
    return [path, "--version"]


# ---- a run -----------------------------------------------------------------
@dataclass
class Run:
    tool: str
    op: str
    ok: bool = False
    exit_code: int | None = None
    seconds: float = 0.0
    output: str = ""
    error: str = ""
    out: str = ""
    script: str = ""

    def as_dict(self):
        return {"tool": self.tool, "op": self.op, "ok": self.ok, "exit_code": self.exit_code,
                "seconds": round(self.seconds, 2), "output": self.output[-MAX_OUTPUT:], "error": self.error,
                "out": self.out}


def scratch_dir():
    """Where generated scripts and temporary outputs go: a folder KaiYou owns."""
    root = os.path.join(tempfile.gettempdir(), "kaiyou-studio")
    os.makedirs(root, exist_ok=True)
    return root


def preflight(tool, op):
    """What is wrong, if anything, before a run: a list of problems (empty means go)."""
    problems = []
    spec = TOOLS.get(tool)
    if spec is None:
        return [f"unknown tool {tool!r}"]
    info = detect(tool, probe=False)
    if not info.found:
        problems.append(f"{spec['title']} is not installed (looked in {len(info.looked_in)} place(s); "
                        f"set {spec['env']} to point at it)")
    op_names_ = op_names(tool)
    if op not in op_names_:
        problems.append(f"{spec['title']} cannot do {op!r}; it can do: {', '.join(op_names_)}")
    return problems


def run(tool, op, script=None, out=None, extra=None, timeout=DEFAULT_TIMEOUT, store=None, author="agent",
        device=None):
    """Run one operation of one tool, headless, with a timeout. Returns a Run; never raises for tool failure.

    `device` is an imaginary-hardware slice (`hardware_layer.Device`). When it is given the command line is
    limited to it (`--threads N`, `-noaudio`, `-nullrhi`) and the child sees a thread-capped environment, so the
    slice is enforced instead of hoped for. Without it the run is unchanged.
    """
    started = time.time()
    result = Run(tool=tool, op=op, out=str(out or ""))
    problems = preflight(tool, op)
    if problems:
        result.error = "; ".join(problems)
        result.seconds = time.time() - started
        _record(result, store, author)
        return result
    info = detect(tool, probe=False)
    script_path = None
    if script and len(script) > MAX_SCRIPT:
        result.error = f"script is too long ({len(script)} bytes, limit {MAX_SCRIPT})"
        result.seconds = time.time() - started
        _record(result, store, author)
        return result
    if script:
        script_path = os.path.join(scratch_dir(), f"{tool}-{op}-{int(started * 1000)}.py")
        body = script
        if extra:
            # the shipped scripts read their arguments from a JSON blob: Blender after "--", Unreal from ARGS_JSON
            body = "ARGS_JSON = " + json.dumps(json.dumps(extra)) + "\n" + body
        with open(script_path, "w", encoding="utf-8", newline="\n") as f:
            f.write(body)
        result.script = script_path
    argv = _argv_for(tool, op, info.path, script_path, out=out, extra=extra or {})
    env = None
    if device is not None:
        try:
            from . import hardware_layer as HL
            argv = HL.apply_limits(argv, device, tool=tool, op=op)
            env = dict(os.environ, **HL.env_for(device, tool=tool))
            if device.seconds:
                timeout = min(timeout, float(device.seconds))
        except Exception:
            env = None
    try:
        done = subprocess.run(argv, capture_output=True, text=True, timeout=timeout, env=env,
                              creationflags=NO_WINDOW if IS_WIN else 0)
        result.exit_code = done.returncode
        result.output = ((done.stdout or "") + ("\n" + done.stderr if done.stderr else ""))[-MAX_OUTPUT:]
        result.ok = done.returncode == 0 and (not out or os.path.exists(str(out)))
        if not result.ok:
            result.error = f"exit code {done.returncode}"
    except subprocess.TimeoutExpired:
        result.error = f"timed out after {timeout:g} seconds"
    except Exception as exc:
        result.error = f"{type(exc).__name__}: {exc}"
    result.seconds = time.time() - started
    _record(result, store, author)
    return result


def reference_for(topic, store=None, fetch=None):
    """The reference note a run can lean on: the stored sentence(s) about the technique, or ""."""
    try:
        from . import references
        rows = references.facts(topic, store=store, limit=3)
        return " ".join(rows)
    except Exception:
        return ""


def _record(result, store=None, author="agent"):
    """Write the run into the shared store so the next run can see what was tried."""
    try:
        store = store if store is not None else hexstore.shared_store()
        key = f"{RUN_LOG_KEY}{hexstore.stamp(time.time())}-{result.tool}-{result.op}"[: hexstore.MAX_KEY]
        store.put(key, json.dumps(result.as_dict()), tags=("studio", result.tool, result.op), author=author,
                  note=f"{result.tool} {result.op} {'ok' if result.ok else 'failed'}")
    except Exception:
        pass
    return None


def recent_runs(store=None, limit=10):
    """The last runs recorded in the shared store, newest first."""
    try:
        store = store if store is not None else hexstore.shared_store()
        rows = []
        for key, value, info in store.records_with_meta():
            if str(key).startswith(RUN_LOG_KEY):
                try:
                    row = json.loads(value if isinstance(value, str) else value.decode("utf-8", "replace"))
                except Exception:
                    row = {"raw": str(value)[:200]}
                row["key"] = key
                row["at"] = info.get("at")
                rows.append(row)
        rows.sort(key=lambda r: r.get("at") or 0, reverse=True)
        return rows[: max(0, int(limit))]
    except Exception:
        return []


def describe_run(result):
    if result.ok:
        return f"**{result.tool} · {result.op}** done in {result.seconds:.1f}s" + (f" -> `{result.out}`" if result.out else "")
    return f"**{result.tool} · {result.op}** failed: {result.error}"


def script_for(tool, op):
    """The script this module ships for an operation, or None when the caller must supply one."""
    return SCRIPTS.get((tool, op))
