"""
KaiYou Skin Studio engine - a lightweight CS2 weapon-finish texture maker.

A project is a layered document (project.json + PNG layers) in ~/KaiYou/exports/skins/<name>/.
Layers (solid, gradient, procedural pattern, image, text) are composited with Pillow into the texture set
that CS2's Workshop Tools expect for the chosen finish style, exported as power-of-two TGA files that
never overwrite earlier exports (_v001, _v002, ...). The window lives in kaiyou/skinstudio.py (/skins).

What comes from Valve's CS2 "Weapon Finishes" wiki page (developer.valvesoftware.com):
  * Base Color is used by every finish; its ALPHA channel is the wearness mask (values below 128 make the
    finish more durable). We only write a 32-bit base color when the project has "wear" layers.
  * Gunsmith uses a grayscale Material Mask: black = behaves like Custom Paint (paint scratches off with wear),
    white = behaves like Patina (metal). Patina uses a grayscale Patina Mask (white = custom patina material).
  * Hydrographic / Spray-Paint / Anodized use a Pattern of up to four user colors stored as three images in the
    R, G, B channels. Valve's CS2 page does not spell out the channel order; we use the CS:GO-era convention
    (black = color 1 base coat, R = color 2, G = color 3, B = color 4) and make it configurable
    ("pattern_encoding": "rgb" or "gray4" = 0/85/170/255 gray levels for colors 1-4).
  * Anodized's Paint-By-Number mask: only the red channel matters (where the finish appears).
  * Roughness / pearlescent masks are grayscale (effective on all RGB channels); normal maps are optional.
Weapon .obj meshes (with UVs) come from counter-strike.net/workshop/workshopresources - load your own download;
nothing of Valve's is bundled here. The wear preview is an approximation - always check in Workshop Tools.

Pillow is required for this tool (pip install Pillow). numpy is optional (faster fields, better normal maps,
and the 3D preview).
Contract: COMMANDS + run(name, args) -> {"text","needs_confirm","confirm_cmd"}
"""
import copy
import json
import math
import os
import random
import re
import threading
import time

from kaiyou import config
from kaiyou.replies import reply as _r

try:
    from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont, ImageOps
    HAVE_PIL = True
except Exception:  # pragma: no cover - Pillow missing
    Image = ImageChops = ImageDraw = ImageFilter = ImageFont = ImageOps = None
    HAVE_PIL = False

try:
    import numpy as np
except Exception:  # pragma: no cover
    np = None

PIL_HINT = "Skin Studio needs Pillow: `pip install Pillow` (numpy is optional: `pip install numpy`)."

COMMANDS = {
    "skin": {"usage": "/skin new <name> [1024|2048|4096] | /skin list | /skin export <name> [style] | "
                      "/skin camo <name> [seed] | /skin help",
             "desc": "Skin Studio - make CS2 weapon skins (layers, camo patterns, UV islands, TGA export)",
             "group": "Media"},
}

# ------------------------------------------------------------------ constants
SIZES = (1024, 2048, 4096)
STYLES = {
    "custom": "Custom Paint Job",
    "gunsmith": "Gunsmith",
    "patina": "Patina",
    "hydrographic": "Hydrographic",
    "spraypaint": "Spray-Paint",
    "anodized_multi": "Anodized Multicolored",
    "anodized_air": "Anodized Airbrushed",
}
PATTERN_STYLES = {"hydrographic", "spraypaint", "anodized_multi", "anodized_air"}
LAYER_TYPES = ("solid", "gradient", "pattern", "image", "text")
PATTERNS = ("camo", "digital", "tiger", "hex", "carbon", "noise", "marble", "splatter")
BLENDS = ("normal", "multiply", "screen", "overlay", "add")
TARGETS = {
    "color": "Base color",
    "wear": "Durability (base alpha)",
    "material": "Material / patina mask",
    "roughness": "Roughness",
    "height": "Height (-> normal map)",
    "pearl": "Pearlescent mask",
}
# background value of each grayscale map when no layer covers a pixel
TARGET_BG = {"wear": 255, "material": 0, "roughness": 128, "height": 128, "pearl": 0}
MASKS = ("none", "rect", "uv", "uv_invert")
WEAR_LEVELS = [("Factory New", 0.00, 0.07), ("Minimal Wear", 0.07, 0.15), ("Field-Tested", 0.15, 0.38),
               ("Well-Worn", 0.38, 0.45), ("Battle-Scarred", 0.45, 1.00)]
WEAR_SAMPLES = [("FN", 0.03), ("MW", 0.11), ("FT", 0.26), ("WW", 0.41), ("BS", 0.75)]
DEFAULT_PALETTE = ["#1a1c20", "#ff8a1f", "#e9e9ec", "#3d7dd8"]  # pattern styles: user colors 1-4
PATTERN_COLORS = {
    "camo": ["#4b5320", "#6b6b3a", "#2f2a1d", "#8a7f5a"],
    "digital": ["#5b6346", "#3b412c", "#8c8a6c", "#262a1c"],
    "tiger": ["#e8821e", "#141414"],
    "hex": ["#15171c", "#ff8a1f", "#c4621a", "#2b2e36"],
    "carbon": ["#0d0e10", "#3a3d44"],
    "noise": ["#1b1d22", "#7d8492"],
    "marble": ["#e9e6e0", "#3c3a3f"],
    "splatter": ["#111214", "#ff8a1f", "#e8e8e8", "#2fb5ff"],
}

GUIDE = """How to get it into CS2
1. Download the weapon .obj (with UVs) for your gun from Valve's Workshop resources page:
   counter-strike.net/workshop/workshopresources - then use "Load Weapon OBJ" here to see its UV layout.
2. Design: add layers (fill, gradient, camo/hex/carbon patterns, your own art, text). Set a pattern layer's
   "Clip To" mask to "UV Islands" so only the parts that exist on the gun get paint.
   For a full material (chrome, gold, candy, metal flake, pearlescent, iridescent, anodized, rust, carbon...)
   use Material Generator in the Finish panel: it adds base color, roughness, metal, pearlescent and height
   layers at once, and the 3D tab previews gloss, metal and the pearlescent color shift.
3. Pick the finish style and texture size (2048 is the usual choice) and press Export. You get TGA files
   that never overwrite earlier exports, plus a PNG contact sheet.
4. Open CS2 -> Workshop Tools (install them from CS2's settings if needed) -> "Workshop item tools"
   (Workshop Item Editor). Pick the weapon and the same finish style.
5. Click the folder icon next to a texture slot - it opens the workshop paintkits folder
   (items/assets/paintkits/workshop under CS2's content folder). Copy your TGAs there and select them.
6. For textures baked to the weapon's UVs (Custom Paint Job, Gunsmith): texture scale 1, offsets 0,
   rotation 0 and tick "ignore weapon size scale".
7. If the project uses a Pearlescent Mask, enter the same Pearlescent Scale as in the Finish panel.
8. Preview every wear level and seed in Workshop Tools (the wear view here is only approximate), then submit
   through the Workshop from the item editor.
Valve requires that you own the rights to your art: use original designs only - no copyrighted logos, brands or characters."""


def _need_pil():
    if not HAVE_PIL:
        raise RuntimeError(PIL_HINT)


# ------------------------------------------------------------------ colors
def hex_rgb(h):
    h = str(h or "#000000").strip().lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    try:
        return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    except Exception:
        return 0, 0, 0


def rgb_hex(c):
    return "#%02x%02x%02x" % tuple(max(0, min(255, int(v))) for v in c[:3])


# ------------------------------------------------------------------ project folders
def skins_dir():
    return os.path.join(config.home(), "exports", "skins")


def safe_name(name):
    n = re.sub(r"[^A-Za-z0-9_\-]+", "_", str(name or "").strip()).strip("_")
    return n[:48] or "skin"


def project_dir(name):
    return os.path.join(skins_dir(), safe_name(name))


def _new_id():
    return "L" + "%08x" % random.getrandbits(32)


def new_layer(kind="solid", **kw):
    """A layer dict with sensible defaults; kw overrides top-level keys, params=... merges into params."""
    params = {
        "solid": {"color": "#3a3d44"},
        "gradient": {"kind": "linear", "c1": "#15171c", "c2": "#ff8a1f", "angle": 0.0},
        "pattern": {"pattern": "camo", "seed": 1, "scale": 1.0, "colors": list(PATTERN_COLORS["camo"]),
                    "transparent": False},
        "image": {"path": "", "fit": "stretch"},
        "text": {"text": "KAIYOU", "font": "", "size": 0.08, "color": "#ffffff"},
    }[kind]
    name = {"solid": "Fill", "gradient": "Gradient", "pattern": "Pattern", "image": "Image", "text": "Text"}[kind]
    layer = {"id": _new_id(), "name": name, "type": kind, "target": "color", "visible": True, "locked": False,
             "opacity": 1.0, "blend": "normal", "transform": {"x": 0.0, "y": 0.0, "scale": 1.0, "rot": 0.0},
             "mask": {"type": "none", "rect": [0.0, 0.0, 1.0, 1.0], "feather": 0.0},
             "params": copy.deepcopy(params)}
    extra = kw.pop("params", None)
    layer.update(kw)
    if extra:
        layer["params"].update(extra)
    if kind == "pattern" and "colors" not in (extra or {}):
        layer["params"]["colors"] = list(PATTERN_COLORS.get(layer["params"]["pattern"], PATTERN_COLORS["camo"]))
    if kind == "pattern" and not kw.get("name"):
        layer["name"] = layer["params"]["pattern"].capitalize()
    return layer


def new_doc(name, size=2048, style="custom"):
    size = int(size)
    return {"version": 1, "name": safe_name(name), "size": size if _pow2(size) else 2048, "style": style,
            "palette": list(DEFAULT_PALETTE), "pattern_encoding": "rgb", "obj_path": "", "padding": 8,
            "normal_strength": 2.0, "normal_flip_g": False, "wear_seed": 7, "created": time.time(),
            "layers": [new_layer("solid", name="Base", params={"color": "#2b2e36"})]}


def _pow2(n):
    return isinstance(n, int) and n >= 16 and (n & (n - 1)) == 0


def save_project(doc, folder=None):
    folder = folder or project_dir(doc["name"])
    os.makedirs(os.path.join(folder, "layers"), exist_ok=True)
    tmp = os.path.join(folder, "project.json.tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(doc, f, indent=1)
    os.replace(tmp, os.path.join(folder, "project.json"))
    return folder


def load_project(name_or_path):
    p = name_or_path
    if not os.path.isabs(p) or not os.path.exists(p):
        p = project_dir(name_or_path)
    if os.path.isdir(p):
        p = os.path.join(p, "project.json")
    with open(p, encoding="utf-8") as f:
        doc = json.load(f)
    doc.setdefault("palette", list(DEFAULT_PALETTE))
    doc.setdefault("pattern_encoding", "rgb")
    doc.setdefault("padding", 8)
    doc.setdefault("layers", [])
    doc.setdefault("normal_strength", 2.0)
    doc.setdefault("normal_flip_g", False)
    doc.setdefault("wear_seed", 7)
    return doc, os.path.dirname(p)


def list_projects():
    root = skins_dir()
    out = []
    if os.path.isdir(root):
        for n in sorted(os.listdir(root)):
            pj = os.path.join(root, n, "project.json")
            if os.path.isfile(pj):
                out.append((n, os.path.join(root, n), os.path.getmtime(pj)))
    return out


def import_image(doc, folder, src_path):
    """Copy the user's own art into the project (layers/<id>.png) and return a new image layer."""
    _need_pil()
    layer = new_layer("image", name=os.path.splitext(os.path.basename(src_path))[0][:24] or "Image")
    os.makedirs(os.path.join(folder, "layers"), exist_ok=True)
    rel = os.path.join("layers", layer["id"] + ".png")
    with Image.open(src_path) as im:
        im.convert("RGBA").save(os.path.join(folder, rel))
    layer["params"]["path"] = rel.replace("\\", "/")
    return layer


# ------------------------------------------------------------------ history (undo/redo)
class History:
    """Snapshots of the document JSON. push() before a change; same `key` within `merge_s` coalesces
    (so dragging a slider makes one undo step)."""

    def __init__(self, limit=60, merge_s=1.0):
        self.undo_stack, self.redo_stack = [], []
        self.limit, self.merge_s = limit, merge_s
        self._last_key, self._last_t = None, 0.0

    def push(self, doc, key=None):
        now = time.time()
        if key is not None and key == self._last_key and now - self._last_t < self.merge_s:
            self._last_t = now
            return False
        self.undo_stack.append(json.dumps(doc))
        del self.undo_stack[:-self.limit]
        self.redo_stack.clear()
        self._last_key, self._last_t = key, now
        return True

    def undo(self, doc):
        if not self.undo_stack:
            return None
        self.redo_stack.append(json.dumps(doc))
        self._last_key = None
        return json.loads(self.undo_stack.pop())

    def redo(self, doc):
        if not self.redo_stack:
            return None
        self.undo_stack.append(json.dumps(doc))
        self._last_key = None
        return json.loads(self.redo_stack.pop())


# ------------------------------------------------------------------ edit journal (crash recovery)
# Every user edit becomes one small absolute command appended to <project>/journal.jsonl (see kaiyou/editlog.py):
#   {"op":"top","k":key,"v":value} / {"op":"top","k":key,"del":1}   a document field other than layers
#   {"op":"layer","id":id,"at":index,"v":layer}                      add or replace one layer
#   {"op":"del","id":id}                                              remove one layer
#   {"op":"order","ids":[...]}                                        layer order (top layer first)
# Commands are found by diffing the document against the last journaled state, so undo, redo, presets and every
# slider are captured without each editing function having to know about the journal.
JOURNAL_NAME = "journal.jsonl"


def journal_path(folder):
    return os.path.join(folder, JOURNAL_NAME)


def _dumps(v):
    return json.dumps(v, sort_keys=True, separators=(",", ":"))


class DocTracker:
    """Remembers the last journaled state of a document and turns the next state into commands."""

    def __init__(self, doc=None):
        self.top, self.layers, self.order = {}, {}, []
        if doc is not None:
            self.reset(doc)

    def reset(self, doc):
        self.top = {k: _dumps(v) for k, v in doc.items() if k != "layers"}
        self.layers = {l.get("id"): _dumps(l) for l in doc.get("layers", [])}
        self.order = [l.get("id") for l in doc.get("layers", [])]

    def diff(self, doc):
        """-> list of command dicts (without n/t) that turn the last state into `doc`; updates the tracker."""
        cmds = []
        top = {k: _dumps(v) for k, v in doc.items() if k != "layers"}
        for k, js in top.items():
            if self.top.get(k) != js:
                cmds.append({"op": "top", "k": k, "v": doc[k]})
        for k in self.top:
            if k not in top:
                cmds.append({"op": "top", "k": k, "del": 1})
        layers = doc.get("layers", [])
        new_layers = {l.get("id"): _dumps(l) for l in layers}
        new_order = [l.get("id") for l in layers]
        for old in self.layers:
            if old not in new_layers:
                cmds.append({"op": "del", "id": old})
        for i, l in enumerate(layers):
            if self.layers.get(l.get("id")) != new_layers[l.get("id")]:
                cmds.append({"op": "layer", "id": l.get("id"), "at": i, "v": l})
        kept = [i for i in self.order if i in new_layers]
        if new_order != self.order and (kept != [i for i in new_order if i in self.layers] or len(set(new_order)) != len(new_order)):
            cmds.append({"op": "order", "ids": new_order})
        self.top, self.layers, self.order = top, new_layers, new_order
        return cmds


def apply_command(doc, cmd):
    """Apply one journal command to `doc` in place. Raises ValueError/KeyError/TypeError on a bad command."""
    op = cmd.get("op")
    if op == "top":
        k = cmd["k"]
        if not isinstance(k, str) or k == "layers":
            raise ValueError("bad document field")
        if cmd.get("del"):
            doc.pop(k, None)
        else:
            doc[k] = copy.deepcopy(cmd["v"])
    elif op == "layer":
        layer = cmd["v"]
        if not isinstance(layer, dict) or layer.get("id") != cmd["id"] or "type" not in layer:
            raise ValueError("bad layer")
        layers = doc.setdefault("layers", [])
        for i, l in enumerate(layers):
            if l.get("id") == cmd["id"]:
                layers[i] = copy.deepcopy(layer)
                break
        else:
            layers.insert(max(0, min(int(cmd.get("at", 0)), len(layers))), copy.deepcopy(layer))
    elif op == "del":
        layers = doc.get("layers", [])
        doc["layers"] = [l for l in layers if l.get("id") != cmd["id"]]
    elif op == "order":
        ids = cmd["ids"]
        by = {l.get("id"): l for l in doc.get("layers", [])}
        if not isinstance(ids, list) or set(ids) != set(by) or len(ids) != len(by):
            raise ValueError("layer order does not match the layers")
        doc["layers"] = [by[i] for i in ids]
    else:
        raise ValueError(f"unknown command {op!r}")


def replay_journal(doc, entries):
    """Replay journal entries onto a copy of the snapshot `doc`.
    Each entry is applied to a scratch copy first; if it raises, that entry is skipped (the document stays as it
    was before it) and replay continues with the next one. Returns (new_doc, applied_count, skipped) where
    skipped is a list of {"n", "op", "error"} so the user can be told which steps were lost."""
    cur = copy.deepcopy(doc)
    applied, skipped = 0, []
    for e in entries:
        try:
            trial = copy.deepcopy(cur)
            apply_command(trial, e)
            if not isinstance(trial.get("layers", []), list) or any(not isinstance(l, dict) for l in trial.get("layers", [])):
                raise ValueError("layers are not a list of objects")
            cur = trial
            applied += 1
        except Exception as ex:  # a corrupt or incompatible entry must never block recovery of the rest
            skipped.append({"n": e.get("n"), "op": e.get("op"), "error": f"{type(ex).__name__}: {ex}"})
    return cur, applied, skipped


def pending_entries(folder):
    """Journal entries newer than the project snapshot (what a crash left unsaved). -> (entries, bad_lines)."""
    _h, entries, bad = _read_journal(journal_path(folder))
    try:
        snap = os.path.getmtime(os.path.join(folder, "project.json"))
    except OSError:
        snap = 0.0
    # a few ms of tolerance for coarse file timestamps; replaying a line the snapshot already holds is harmless
    return [e for e in entries if float(e.get("t", 0) or 0) > snap - 0.01], bad


def _read_journal(path):
    from kaiyou import editlog
    return editlog.read_journal(path)


def recover_project(folder):
    """Load the snapshot and replay the journal on it. -> (doc, info) where info = {"found": n entries, "applied": n,
    "skipped": [...], "bad_lines": n}; None when there is nothing to recover. Pure: no GUI, writes nothing."""
    entries, bad = pending_entries(folder)
    if not entries:
        return None
    doc, _folder = load_project(folder)
    new, applied, skipped = replay_journal(doc, entries)
    return new, {"found": len(entries), "applied": applied, "skipped": skipped, "bad_lines": bad}


def describe_skipped(skipped):
    """Plain sentence for the user about steps that could not be replayed."""
    if not skipped:
        return ""
    names = ", ".join(f"step {s.get('n')} ({s.get('op')})" for s in skipped[:5])
    more = f" and {len(skipped) - 5} more" if len(skipped) > 5 else ""
    return f"Skipped {len(skipped)} step(s) that could not be replayed: {names}{more}."


class ProjectJournal:
    """Glue used by the window: record(doc) after each edit, saved(doc) after each snapshot."""

    def __init__(self, folder, doc, sync_s=2.0):
        from kaiyou import editlog
        self.folder = folder
        self.tracker = DocTracker(doc)
        self.j = editlog.Journal(journal_path(folder), sync_s=sync_s, header={"project": doc.get("name", "")})

    def record(self, doc):
        """Journal whatever changed since the last call. Returns the number of commands written."""
        cmds = self.tracker.diff(doc)
        for c in cmds:
            op = c.pop("op")
            self.j.append(op, **c)
        return len(cmds)

    def saved(self, doc):
        """The snapshot now holds everything: compact the journal to its header."""
        self.tracker.reset(doc)
        return self.j.compact()

    def close(self):
        self.j.close()


# ------------------------------------------------------------------ .obj mesh + UV islands
def parse_obj(path):
    """-> {"v": [(x,y,z)], "vt": [(u,v)], "tris": [(v0,v1,v2,t0,t1,t2)], "edges": [(t0,t1)], "name": str}
    Polygons are fan-triangulated; UV edges come from the polygon outlines (quads stay quads in the overlay).
    Faces without texture coordinates get t = -1 (drawn in 3D, ignored for UVs)."""
    vs, vts, tris, edges = [], [], [], set()

    def idx(tok, n):
        if not tok:
            return -1
        i = int(tok)
        return i - 1 if i > 0 else n + i

    with open(path, encoding="utf-8", errors="replace") as f:
        for line in f:
            if line.startswith("v "):
                p = line.split()
                vs.append((float(p[1]), float(p[2]), float(p[3])))
            elif line.startswith("vt"):
                p = line.split()
                vts.append((float(p[1]), float(p[2]) if len(p) > 2 else 0.0))
            elif line.startswith("f "):
                corners = []
                for tok in line.split()[1:]:
                    parts = tok.split("/")
                    vi = idx(parts[0], len(vs))
                    ti = idx(parts[1], len(vts)) if len(parts) > 1 and parts[1] else -1
                    corners.append((vi, ti))
                if len(corners) < 3:
                    continue
                for k in range(1, len(corners) - 1):
                    a, b, c = corners[0], corners[k], corners[k + 1]
                    tris.append((a[0], b[0], c[0], a[1], b[1], c[1]))
                for k in range(len(corners)):
                    t0, t1 = corners[k][1], corners[(k + 1) % len(corners)][1]
                    if t0 >= 0 and t1 >= 0 and t0 != t1:
                        edges.add((min(t0, t1), max(t0, t1)))
    return {"v": vs, "vt": vts, "tris": tris, "edges": sorted(edges),
            "name": os.path.splitext(os.path.basename(path))[0]}


def _uvxy(uv, w, h):
    return uv[0] * w, (1.0 - uv[1]) * h  # OBJ v goes up, image y goes down


def islands_mask(mesh, w, h):
    """L image: 255 where a UV triangle covers the texel (the parts that exist on the weapon)."""
    _need_pil()
    m = Image.new("L", (w, h), 0)
    d = ImageDraw.Draw(m)
    pts = [_uvxy(p, w, h) for p in mesh["vt"]]  # one conversion per UV point instead of three per triangle
    polygon = d.polygon
    for t in mesh["tris"]:
        if t[3] < 0 or t[4] < 0 or t[5] < 0:
            continue
        polygon([pts[t[3]], pts[t[4]], pts[t[5]]], fill=255)
    return m


def uv_wire(mesh, w, h, color=(255, 138, 31, 200), x0=0.0, y0=0.0, sx=None, sy=None):
    """RGBA wireframe of the UV layout. (x0, y0, sx, sy) map texture space [0..1] to pixels for a zoomed view."""
    _need_pil()
    sx = w if sx is None else sx
    sy = h if sy is None else sy
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    pts = [(x0 + u * sx, y0 + (1 - v) * sy) for u, v in mesh["vt"]]  # one conversion per UV point, not two per edge
    edges = mesh["edges"]
    whole = x0 >= -2 and y0 >= -2 and x0 + sx <= w + 2 and y0 + sy <= h + 2  # the whole 0..1 layout is in view
    if np is not None and not whole and len(edges) > 4000 and len(pts) > 1:
        # A zoomed view shows a small part of the layout: skip edges that lie wholly outside the image (they draw
        # nothing; 2 px slack for line width and rounding). Same pixels, far fewer Python calls.
        try:
            xy = np.asarray(pts, dtype=np.float64)
            ed = np.asarray(edges, dtype=np.int64)
            ax, ay, bx, by = xy[ed[:, 0], 0], xy[ed[:, 0], 1], xy[ed[:, 1], 0], xy[ed[:, 1], 1]
            keep = ((np.maximum(ax, bx) >= -2) & (np.minimum(ax, bx) <= w + 2) &
                    (np.maximum(ay, by) >= -2) & (np.minimum(ay, by) <= h + 2))
            if not keep.all():
                edges = ed[keep].tolist()
        except (ValueError, IndexError, TypeError):
            edges = mesh["edges"]
    line = d.line
    for a, b in edges:
        line([pts[a], pts[b]], fill=color)
    return img


def coverage(mask):
    hist = mask.histogram()
    return sum(hist[128:]) / max(1, mask.size[0] * mask.size[1])


def _shift(img, dx, dy, fill=0):
    out = Image.new(img.mode, img.size, fill)
    out.paste(img, (dx, dy))
    return out


def dilate(img, mask, px):
    """Bleed/padding: grow the colors at the edge of the UV islands outward by `px` pixels so mipmaps and
    filtering don't pull in the background (avoids visible seams). Returns a new image; `mask` is L."""
    _need_pil()
    if px <= 0:
        return img.copy()
    cur = mask.point(lambda v: 255 if v >= 128 else 0)
    out = img.copy()
    blank = (0,) * len(img.getbands()) if len(img.getbands()) > 1 else 0
    for _ in range(int(px)):
        grown = cur
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (-1, -1), (1, -1), (-1, 1)):
            sm = _shift(cur, dx, dy)
            take = ImageChops.subtract(sm, grown)  # neighbour covered, this pixel not yet
            if take.getbbox() is None:
                continue
            out = Image.composite(_shift(out, dx, dy, blank), out, take)
            grown = ImageChops.lighter(grown, sm)
        if ImageChops.difference(grown, cur).getbbox() is None:
            break
        cur = grown
    return out


# ------------------------------------------------------------------ procedural noise / fields
def _noise(w, h, seed, cells, octaves=4, persist=0.5):
    """Seeded value noise as an L image, resolution independent (same look at 1024 and 4096)."""
    rng = random.Random(int(seed) * 7919 + 17)
    acc, total = None, 0.0
    for o in range(max(1, octaves)):
        g = max(2, int(round(cells * (2 ** o))))
        amp = persist ** o
        small = Image.frombytes("L", (g + 3, g + 3), rng.randbytes((g + 3) * (g + 3)))
        layer = small.resize((w, h), Image.BICUBIC, box=(1.0, 1.0, g + 1.0, g + 1.0))
        if acc is None:
            acc, total = layer, amp
        else:
            acc = Image.blend(acc, layer, amp / (total + amp))
            total += amp
    return ImageOps.autocontrast(acc, cutoff=0.5)


def _thresh_for(img, frac):
    """Gray level t so that about `frac` of the pixels are >= t."""
    hist = img.histogram()[:256]
    need = frac * sum(hist)
    run = 0
    for v in range(255, -1, -1):
        run += hist[v]
        if run >= need:
            return v
    return 0


def _field(fw, fh, seed, cells, fn):
    """Evaluate fn(x, y, n1, n2, S) in [0..1] on a small grid (numpy if present, else pure Python) and return
    an L image; callers upscale it (bicubic) so thresholds give smooth, sharp edges at any resolution."""
    n1 = _noise(fw, fh, seed, cells, 4)
    n2 = _noise(fw, fh, seed + 101, cells * 0.6, 3)
    if np is not None:
        ys, xs = np.mgrid[0:fh, 0:fw].astype(np.float32)
        x, y = (xs + 0.5) / fw, (ys + 0.5) / fh
        a1 = np.asarray(n1, dtype=np.float32) / 255.0
        a2 = np.asarray(n2, dtype=np.float32) / 255.0
        v = np.clip(fn(x, y, a1, a2, np.sin), 0.0, 1.0)
        return Image.fromarray((v * 255.0 + 0.5).astype(np.uint8), "L")
    d1, d2 = n1.tobytes(), n2.tobytes()
    out = bytearray(fw * fh)
    i = 0
    for yy in range(fh):
        y = (yy + 0.5) / fh
        for xx in range(fw):
            v = fn((xx + 0.5) / fw, y, d1[i] / 255.0, d2[i] / 255.0, math.sin)
            out[i] = int(max(0.0, min(1.0, v)) * 255 + 0.5)
            i += 1
    return Image.frombytes("L", (fw, fh), bytes(out))


def _field_res(w, h):
    cap = 512 if np is not None else 192
    k = min(1.0, cap / max(w, h))
    return max(8, int(w * k)), max(8, int(h * k))


def _solid(w, h, c, a=255):
    return Image.new("RGBA", (w, h), hex_rgb(c) + (a,))


def _thr_mask(img, t):
    return img.point(lambda v: 255 if v >= t else 0)


def render_pattern(kind, w, h, seed=1, scale=1.0, colors=None, transparent=False):
    """Procedural, seedable patterns (original generators, nothing copied). Returns RGBA."""
    _need_pil()
    s = max(0.05, float(scale or 1.0))
    cols = list(colors or PATTERN_COLORS.get(kind, PATTERN_COLORS["camo"]))
    while len(cols) < 4:
        cols.append(cols[-1] if cols else "#808080")
    seed = int(seed)
    rng = random.Random(seed * 1009 + len(kind))
    base = _solid(w, h, cols[0], 0 if (transparent and kind == "splatter") else 255)

    if kind == "camo":
        img = base
        for i, (frac, cells) in enumerate(((0.46, 2.6), (0.34, 3.4), (0.20, 4.4))):
            n = _noise(w, h, seed * 31 + i, cells / s, 3, 0.45)
            m = _thr_mask(n, _thresh_for(n, frac))
            img.paste(hex_rgb(cols[i + 1]) + (255,), mask=m)
        return img

    if kind == "digital":  # pixel blocks with jittered (fragmented) edges
        bw = max(8, int(110 / s))
        bh = max(8, int(round(bw * h / w)))
        img = _solid(bw, bh, cols[0])
        for i, (frac, cells) in enumerate(((0.46, 2.6), (0.34, 3.4), (0.22, 4.4))):
            n = _noise(bw, bh, seed * 31 + i, cells / s, 3, 0.45)
            jit = Image.frombytes("L", (bw, bh), rng.randbytes(bw * bh))
            n = Image.blend(n, jit, 0.12)
            img.paste(hex_rgb(cols[i + 1]) + (255,), mask=_thr_mask(n, _thresh_for(n, frac)))
        return img.resize((w, h), Image.NEAREST)

    if kind == "noise":
        n = _noise(w, h, seed, 5.0 / s, 5, 0.55)
        return ImageOps.colorize(n, hex_rgb(cols[0]), hex_rgb(cols[1])).convert("RGBA")

    if kind == "tiger":
        freq = 7.0 / s
        ang = rng.uniform(-0.35, 0.35)
        ca, sa = math.cos(ang), math.sin(ang)

        def fn(x, y, n1, n2, S):
            v = S((x * ca + y * sa) * freq * 6.2832 + (n1 - 0.5) * 7.0)
            return 0.5 + (v - (0.35 + (n2 - 0.5) * 0.9)) * 0.9

        f = _field(*_field_res(w, h), seed, 3.0 / s, fn).resize((w, h), Image.BICUBIC)
        img = base
        img.paste(hex_rgb(cols[1]) + (255,), mask=_thr_mask(f, 128))
        return img

    if kind == "marble":
        freq = 3.0 / s

        def fn(x, y, n1, n2, S):
            return abs(S((x * 0.8 + y * 0.6) * freq * 6.2832 + (n1 - 0.5) * 9.0 + (n2 - 0.5) * 3.0))

        f = _field(*_field_res(w, h), seed, 2.2 / s, fn).resize((w, h), Image.BICUBIC)
        vein = f.point(lambda v: int(255 * max(0.0, 1.0 - v / 255.0 / 0.2) ** 0.7))  # thin dark veins
        cloud = _noise(w, h, seed + 7, 3.0 / s, 4, 0.5).point(lambda v: int(v * 0.25))
        img = base
        img.paste(hex_rgb(cols[1]) + (255,), mask=cloud)  # soft tonal variation
        img.paste(hex_rgb(cols[1]) + (255,), mask=vein.filter(ImageFilter.GaussianBlur(max(0.6, w / 1400.0))))
        return img

    if kind == "hex":
        R = max(3.0, w / (16.0 / s))
        d = ImageDraw.Draw(base)
        hw, vstep = math.sqrt(3) * R, 1.5 * R
        line = max(1, int(R * 0.12))
        row = 0
        y = -R
        while y < h + R:
            x = -hw + (hw / 2 if row % 2 else 0)
            while x < w + hw:
                pts = [(x + R * math.cos(math.radians(60 * k - 30)), y + R * math.sin(math.radians(60 * k - 30)))
                       for k in range(6)]
                d.polygon(pts, fill=hex_rgb(rng.choice(cols[1:])) + (255,), outline=hex_rgb(cols[0]) + (255,),
                          width=line)
                x += hw
            y += vstep
            row += 1
        return base

    if kind == "carbon":
        c = max(4, int(w / (40.0 / s)))
        g = Image.linear_gradient("L").resize((c, c))
        bump = g.point(lambda v: int(255 * (0.25 + 0.75 * math.sin(math.pi * v / 255.0))))
        dark, light = hex_rgb(cols[0]), hex_rgb(cols[1])
        h_cell = ImageOps.colorize(bump.rotate(90), dark, light)
        v_cell = ImageOps.colorize(bump, dark, light)
        tile = Image.new("RGB", (2 * c, 2 * c))
        tile.paste(h_cell, (0, 0))
        tile.paste(v_cell, (c, 0))
        tile.paste(v_cell, (0, c))
        tile.paste(h_cell, (c, c))
        img = Image.new("RGB", (w, h))
        for yy in range(0, h, 2 * c):
            for xx in range(0, w, 2 * c):
                img.paste(tile, (xx, yy))
        return img.convert("RGBA")

    if kind == "splatter":
        d = ImageDraw.Draw(base)
        n = int(45 / max(0.3, s))
        for _ in range(n):
            cx, cy = rng.uniform(0, w), rng.uniform(0, h)
            r = w * rng.uniform(0.008, 0.05) * s
            col = hex_rgb(rng.choice(cols[1:])) + (255,)
            d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=col)
            for _ in range(rng.randint(5, 14)):
                ang, dist = rng.uniform(0, 6.2832), r * rng.uniform(1.1, 3.2)
                rr = r * rng.uniform(0.05, 0.3)
                x2, y2 = cx + math.cos(ang) * dist, cy + math.sin(ang) * dist
                d.ellipse([x2 - rr, y2 - rr, x2 + rr, y2 + rr], fill=col)
                if rng.random() < 0.3:
                    d.line([(cx, cy), (x2, y2)], fill=col, width=max(1, int(rr)))
        return base
    raise ValueError(f"unknown pattern {kind}")


# ------------------------------------------------------------------ layer rendering + compositing
_FONT_GUESSES = ("arial.ttf", "segoeui.ttf", "DejaVuSans-Bold.ttf", "DejaVuSans.ttf",
                 "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf")


def _font(path, px):
    for p in ([path] if path else []) + list(_FONT_GUESSES):
        try:
            return ImageFont.truetype(p, px)
        except Exception:
            continue
    try:
        return ImageFont.load_default(size=px)
    except Exception:  # very old Pillow
        return ImageFont.load_default()


def _affine(img, w, h, tr):
    """Scale about the center, rotate (degrees, counter-clockwise) and translate (fractions of the size)."""
    s = max(1e-3, float(tr.get("scale", 1.0)))
    th = math.radians(float(tr.get("rot", 0.0)))
    tx, ty = float(tr.get("x", 0.0)) * w, float(tr.get("y", 0.0)) * h
    if abs(s - 1) < 1e-6 and abs(th) < 1e-9 and tx == 0 and ty == 0:
        return img
    cx, cy = w / 2.0, h / 2.0
    c, sn = math.cos(th), math.sin(th)
    # output (x, y) -> input: cx + (c*dx - sn*dy)/s, cy + (sn*dx + c*dy)/s with dx = x - cx - tx
    a, b = c / s, -sn / s
    d, e = sn / s, c / s
    cc = cx - a * (cx + tx) - b * (cy + ty)
    f = cy - d * (cx + tx) - e * (cy + ty)
    return img.transform((w, h), Image.AFFINE, (a, b, cc, d, e, f), resample=Image.BICUBIC)


def _infinite(make, w, h, tr):
    """Procedural content: scale changes feature size (inside `make`), rotation renders a larger square and
    crops it, offset wraps around."""
    rot = float(tr.get("rot", 0.0)) % 360.0
    if rot:
        D = int(math.ceil(math.hypot(w, h))) + 2
        big = make(D, D).rotate(rot, resample=Image.BICUBIC)
        l, t = (D - w) // 2, (D - h) // 2
        img = big.crop((l, t, l + w, t + h))
    else:
        img = make(w, h)
    dx, dy = int(round(float(tr.get("x", 0.0)) * w)), int(round(float(tr.get("y", 0.0)) * h))
    if dx or dy:
        img = ImageChops.offset(img, dx, dy)
    return img


def render_layer(layer, w, h, folder=None):
    """The layer's own pixels (RGBA, w x h) with its transform applied, before mask/opacity/blend."""
    _need_pil()
    p, tr, kind = layer.get("params", {}), layer.get("transform", {}), layer.get("type")
    s = max(0.05, float(tr.get("scale", 1.0)))
    if kind == "solid":
        return _solid(w, h, p.get("color", "#808080"))
    if kind == "gradient":
        c1, c2 = hex_rgb(p.get("c1")), hex_rgb(p.get("c2"))
        if p.get("kind") == "radial":
            def make(W, H):
                big = max(2, int(max(W, H) * s))
                g = Image.radial_gradient("L").resize((big, big), Image.BICUBIC)  # 0 in the center
                canvas = Image.new("L", (W, H), 255)
                canvas.paste(g, ((W - big) // 2, (H - big) // 2))
                return ImageOps.colorize(canvas, c1, c2).convert("RGBA")
            return _infinite(make, w, h, tr)

        def make(W, H):  # c1 on the left -> c2 on the right; the ramp spans `scale` x the width
            span = max(2, int(W * s))
            g = Image.linear_gradient("L").rotate(90).resize((span, H), Image.BICUBIC)
            canvas = Image.new("L", (W, H), 0)
            canvas.paste(g, ((W - span) // 2, 0))
            if span < W:
                canvas.paste(255, ((W + span) // 2, 0, W, H))
            return ImageOps.colorize(canvas, c1, c2).convert("RGBA")
        return _infinite(make, w, h, {**tr, "rot": float(tr.get("rot", 0.0)) + float(p.get("angle", 0.0))})
    if kind == "pattern":
        return _infinite(lambda W, H: render_pattern(p.get("pattern", "camo"), W, H, p.get("seed", 1),
                                                     float(p.get("scale", 1.0)) * s, p.get("colors"),
                                                     bool(p.get("transparent"))), w, h, tr)
    if kind == "image":
        path = p.get("path") or ""
        if path and not os.path.isabs(path) and folder:
            path = os.path.join(folder, path)
        if not path or not os.path.exists(path):
            return Image.new("RGBA", (w, h), (0, 0, 0, 0))
        with Image.open(path) as im:
            src = im.convert("RGBA")
        fit = p.get("fit", "stretch")
        if fit == "stretch":
            img = src.resize((w, h), Image.LANCZOS)
        else:
            k = (min if fit == "contain" else max)(w / src.size[0], h / src.size[1])
            sz = (max(1, int(src.size[0] * k)), max(1, int(src.size[1] * k)))
            img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
            img.paste(src.resize(sz, Image.LANCZOS), ((w - sz[0]) // 2, (h - sz[1]) // 2))
        return _affine(img, w, h, tr)
    if kind == "text":
        img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        txt = str(p.get("text", ""))
        if txt:
            f = _font(p.get("font", ""), max(4, int(h * float(p.get("size", 0.08)))))
            d = ImageDraw.Draw(img)
            d.text((w / 2, h / 2), txt, font=f, fill=hex_rgb(p.get("color", "#ffffff")) + (255,), anchor="mm")
        return _affine(img, w, h, tr)
    return Image.new("RGBA", (w, h), (0, 0, 0, 0))


def layer_mask(layer, w, h, islands=None):
    m = layer.get("mask") or {}
    t = m.get("type", "none")
    if t == "rect":
        x0, y0, x1, y1 = (m.get("rect") or [0, 0, 1, 1])[:4]
        img = Image.new("L", (w, h), 0)
        ImageDraw.Draw(img).rectangle([min(x0, x1) * w, min(y0, y1) * h, max(x0, x1) * w - 1, max(y0, y1) * h - 1],
                                      fill=255)
    elif t in ("uv", "uv_invert") and islands is not None:
        img = islands if islands.size == (w, h) else islands.resize((w, h), Image.NEAREST)
        if t == "uv_invert":
            img = ImageOps.invert(img)
    else:
        return None
    fe = float(m.get("feather", 0) or 0)
    if fe > 0:
        img = img.filter(ImageFilter.GaussianBlur(fe * w / 1024.0))
    return img


def blend_rgb(mode, base, top):
    """Pillow implementation of the blend modes on RGB images (top over base)."""
    if mode == "multiply":
        return ImageChops.multiply(base, top)
    if mode == "screen":
        return ImageChops.screen(base, top)
    if mode == "overlay":
        return ImageChops.overlay(base, top)
    if mode == "add":
        return ImageChops.add(base, top)
    return top


def blend_px(mode, a, b):
    """Reference math for one channel (a = base, b = top), 0..255 - used by the tests."""
    if mode == "multiply":
        return a * b // 255
    if mode == "screen":
        return 255 - (255 - a) * (255 - b) // 255
    if mode == "overlay":
        return 2 * a * b // 255 if a < 128 else 255 - 2 * (255 - a) * (255 - b) // 255
    if mode == "add":
        return min(255, a + b)
    return b


CACHE_VERSION = 1  # bump when render_layer output changes, so old disk entries are never reused
DISK_MIN_S = 0.06  # only layers that took longer than this to render are worth a disk write
DISK_MIN_COMPOSITE_S = 0.12  # same for a whole flattened map


def _img_to_blob(im):
    head = json.dumps({"m": im.mode, "w": im.size[0], "h": im.size[1]}).encode() + b"\n"
    return head + im.tobytes()


def _img_from_blob(blob):
    head, _, raw = blob.partition(b"\n")
    meta = json.loads(head)
    im = Image.frombytes(meta["m"], (int(meta["w"]), int(meta["h"])), raw)  # raises on a length mismatch -> miss
    return im


class RenderCache:
    """Small LRU of rendered layer contents keyed by their parameters (so opacity/blend tweaks are instant).
    With `disk` (a kaiyou.diskcache.DiskCache) it is a two-tier cache: RAM first, then hash-keyed files that survive
    restarts and are shared by every project (the same pattern, seed and size is only generated once)."""

    def __init__(self, max_bytes=96 * 1024 * 1024, disk=None, disk_min_s=DISK_MIN_S):
        self.max_bytes, self.d, self.size = max_bytes, {}, 0
        self.disk, self.disk_min_s = disk, disk_min_s
        self.disk_hits = self.disk_puts = 0
        self._lock = threading.Lock()

    def _disk_key(self, key):
        from kaiyou import diskcache
        return diskcache.make_key("skin-layer", CACHE_VERSION, np is not None, key)

    def _make(self, key, make):
        """RAM miss: disk tier, then really render (and store on disk when it was slow)."""
        if self.disk is not None and self.disk.enabled():
            dk = self._disk_key(key)
            blob = self.disk.get("skins", dk)
            if blob is not None:
                try:
                    v = _img_from_blob(blob)
                    self.disk_hits += 1
                    return v
                except Exception:
                    self.disk.drop("skins", dk)  # damaged or from another version: a miss
            t0 = time.perf_counter()
            v = make()
            if time.perf_counter() - t0 >= self.disk_min_s and self.disk.put("skins", dk, _img_to_blob(v)):
                self.disk_puts += 1
            return v
        return make()

    def get(self, key, make):
        with self._lock:
            if key in self.d:
                v = self.d.pop(key)
                self.d[key] = v
                return v
        v = self._make(key, make)
        nb = v.size[0] * v.size[1] * len(v.getbands())
        with self._lock:
            if key not in self.d:
                self.d[key] = v
                self.size += nb
            while self.size > self.max_bytes and len(self.d) > 1:
                k = next(iter(self.d))
                old = self.d.pop(k)
                self.size -= old.size[0] * old.size[1] * len(old.getbands())
        return v


def _layer_key(layer, w, h, folder):
    p = layer.get("params", {})
    extra = ""
    if layer.get("type") == "image" and p.get("path"):
        fp = p["path"] if os.path.isabs(p["path"]) or not folder else os.path.join(folder, p["path"])
        try:
            extra = str(os.path.getmtime(fp))
        except OSError:
            extra = "missing"
    return json.dumps([layer.get("type"), p, layer.get("transform"), w, h, extra], sort_keys=True)


def composite_key(doc, w, target, islands, folder):
    """Hash of everything that decides the flattened pixels of one target (None when there is nothing to hash)."""
    from kaiyou import diskcache
    parts, uses_uv = [], False
    for layer in doc.get("layers", []):
        if not layer.get("visible", True) or layer.get("target", "color") != target:
            continue
        if float(layer.get("opacity", 1.0)) <= 0:
            continue
        m = layer.get("mask") or {}
        uses_uv = uses_uv or m.get("type") in ("uv", "uv_invert")
        parts.append([_layer_key(layer, w, w, folder), layer.get("opacity"), layer.get("blend"), m])
    isl = islands.tobytes() if (uses_uv and islands is not None) else b""
    return diskcache.make_key("skin-composite", CACHE_VERSION, np is not None, w, target, parts, isl)


def composite(doc, size=None, target="color", islands=None, folder=None, cache=None):
    """Flatten the visible layers of one target into RGBA (color) or L (grayscale targets).
    With a disk-backed RenderCache the finished result is also cached on disk (when it was slow to build), so a
    restart, an export at the preview size or a contact sheet of unchanged maps skips the whole blend."""
    _need_pil()
    disk = getattr(cache, "disk", None)
    if disk is None or not disk.enabled():
        return _composite(doc, size, target, islands, folder, cache)
    w = int(size or doc.get("size", 2048))
    ck = composite_key(doc, w, target, islands, folder)
    blob = disk.get("skins", ck)
    if blob is not None:
        try:
            cache.disk_hits += 1
            return _img_from_blob(blob)
        except Exception:
            disk.drop("skins", ck)
    t0 = time.perf_counter()
    out = _composite(doc, size, target, islands, folder, cache)
    if time.perf_counter() - t0 >= DISK_MIN_COMPOSITE_S and disk.put("skins", ck, _img_to_blob(out)):
        cache.disk_puts += 1
    return out


def _composite(doc, size=None, target="color", islands=None, folder=None, cache=None):
    w = h = int(size or doc.get("size", 2048))
    bg = TARGET_BG.get(target)
    out = Image.new("RGBA", (w, h), (0, 0, 0, 0) if bg is None else (bg, bg, bg, 255))
    for layer in reversed(doc.get("layers", [])):  # layers[0] is the TOP layer (like the list in the UI)
        if not layer.get("visible", True) or layer.get("target", "color") != target:
            continue
        op = max(0.0, min(1.0, float(layer.get("opacity", 1.0))))
        if op <= 0:
            continue
        if cache is not None:
            content = cache.get(_layer_key(layer, w, h, folder), lambda: render_layer(layer, w, h, folder))
        else:
            content = render_layer(layer, w, h, folder)
        alpha = content.getchannel("A")
        m = layer_mask(layer, w, h, islands)
        if m is not None:
            alpha = ImageChops.multiply(alpha, m)
        if op < 1.0:
            table = [int(v * op + 0.5) for v in range(256)]
            alpha = alpha.point(table)
        rgb = content.convert("RGB")
        mode = layer.get("blend", "normal")
        if mode != "normal":
            base_rgb = out.convert("RGB")
            blended = blend_rgb(mode, base_rgb, rgb)
            rgb = Image.composite(blended, rgb, out.getchannel("A"))  # nothing underneath -> plain layer
        top = rgb.convert("RGBA")
        top.putalpha(alpha)
        out = Image.alpha_composite(out, top)
    if bg is not None:
        return out.convert("L")
    return out


def has_target(doc, target):
    return any(l.get("visible", True) and l.get("target", "color") == target for l in doc.get("layers", []))


# ------------------------------------------------------------------ maps
def normal_from_height(height, strength=2.0, flip_g=False):
    """Sobel normal map from an L height image -> RGB (128,128,255 = flat). Green up (+Y, OpenGL style)
    unless flip_g (DirectX style). Workshop Tools orientation: check the preview and flip if it looks inverted."""
    _need_pil()
    if np is not None:
        a = np.asarray(height, dtype=np.float32) / 255.0
        p = np.pad(a, 1, mode="edge")
        gx = (p[:-2, 2:] + 2 * p[1:-1, 2:] + p[2:, 2:]) - (p[:-2, :-2] + 2 * p[1:-1, :-2] + p[2:, :-2])
        gy = (p[2:, :-2] + 2 * p[2:, 1:-1] + p[2:, 2:]) - (p[:-2, :-2] + 2 * p[:-2, 1:-1] + p[:-2, 2:])
        nx, ny, nz = -gx * strength, gy * strength, np.ones_like(gx)  # image y is down -> +Y up flips sign
        if flip_g:
            ny = -ny
        ln = np.sqrt(nx * nx + ny * ny + nz * nz)
        n = np.stack([nx / ln, ny / ln, nz / ln], axis=-1)
        return Image.fromarray(np.clip((n * 0.5 + 0.5) * 255.0 + 0.5, 0, 255).astype(np.uint8), "RGB")
    sc = max(0.25, 8.0 / max(0.1, strength))  # pure-Pillow fallback (approximate z)
    gx = height.filter(ImageFilter.Kernel((3, 3), [1, 0, -1, 2, 0, -2, 1, 0, -1], scale=sc, offset=128))
    gy = height.filter(ImageFilter.Kernel((3, 3), [1, 2, 1, 0, 0, 0, -1, -2, -1], scale=sc, offset=128))
    if not flip_g:
        gy = ImageOps.invert(gy)
    dist = ImageChops.add(ImageChops.difference(gx, Image.new("L", gx.size, 128)),
                          ImageChops.difference(gy, Image.new("L", gy.size, 128)))
    b = dist.point(lambda v: int(255 - min(127, v * 0.6)))
    return Image.merge("RGB", (gx, gy, b))


def quantize_slots(rgb, palette):
    """Map every pixel to the nearest of the 4 user colors -> L image of slot indices 0..3."""
    _need_pil()
    cols = [hex_rgb(c) for c in (list(palette) + list(DEFAULT_PALETTE))[:4]]
    pal = Image.new("P", (1, 1))
    flat = []
    for c in cols + [cols[0]] * 252:
        flat.extend(c)
    pal.putpalette(flat)
    q = rgb.convert("RGB").quantize(palette=pal, dither=Image.Dither.NONE)
    idx = Image.frombytes("L", q.size, q.tobytes())
    return idx.point(lambda i: i if i < 4 else 0)


def pattern_texture(slots, encoding="rgb"):
    """Slot indices -> Workshop pattern texture.
    rgb  : black = color 1, R = color 2, G = color 3, B = color 4 (CS:GO-era convention, configurable)
    gray4: gray levels 0 / 85 / 170 / 255 = colors 1 / 2 / 3 / 4"""
    if encoding == "gray4":
        g = slots.point(lambda i: (0, 85, 170, 255)[min(3, i)])
        return Image.merge("RGB", (g, g, g))
    return Image.merge("RGB", tuple(slots.point(lambda i, k=k: 255 if i == k else 0) for k in (1, 2, 3)))


def slot_preview(slots, palette):
    cols = [hex_rgb(c) for c in (list(palette) + list(DEFAULT_PALETTE))[:4]]
    lut = []
    for ch in range(3):
        lut += [cols[min(3, i)][ch] for i in range(256)]
    return Image.merge("RGB", (slots, slots, slots)).point(lut)


def wear_preview(color, wear, doc, islands=None, material=None, folder=None):
    """Approximate wear at float `wear` (0 = Factory New ... 1): grunge + UV-edge weighted scratches reveal
    bare metal; durability (wear layers / base alpha) and Gunsmith/Patina metal areas resist. RGB image."""
    _need_pil()
    w, h = color.size
    style = doc.get("style", "custom")
    seed = int(doc.get("wear_seed", 7))
    rgb = color.convert("RGB")
    if wear <= 0:
        return rgb
    g1 = _noise(w, h, seed, 6.0, 5, 0.6)
    g2 = _noise(w, h, seed + 3, 40.0, 2, 0.5)
    score = ImageChops.add(g1, g2, scale=2.0)
    if islands is not None:
        isl = islands if islands.size == (w, h) else islands.resize((w, h), Image.NEAREST)
        edge = ImageOps.invert(isl.filter(ImageFilter.GaussianBlur(max(1.0, w / 256.0))))
        edge = ImageChops.multiply(edge, isl).point(lambda v: min(255, v * 2))
        score = ImageChops.add(score.point(lambda v: int(v * 0.75)), edge.point(lambda v: int(v * 0.45)))
    if has_target(doc, "wear"):
        dur = composite(doc, w, "wear", islands, folder)
        score = ImageChops.multiply(score, dur)  # darker alpha = more durable
    thr = 255 - wear * 215
    worn = score.point(lambda v: 255 if v > thr else 0)
    if style == "gunsmith" and material is not None:  # white = patina/metal: doesn't scratch off
        worn = ImageChops.multiply(worn, ImageOps.invert(material))
    elif style == "patina":
        worn = Image.new("L", (w, h), 0)  # patina finishes darken, they don't chip
    worn = worn.filter(ImageFilter.GaussianBlur(max(0.4, w / 2048.0)))
    metal_col = ImageOps.colorize(g2, (92, 95, 100), (168, 172, 178))
    out = Image.composite(metal_col, rgb, worn)
    grime = g1.point(lambda v: int(255 - wear * 0.45 * v))
    return ImageChops.multiply(out, Image.merge("RGB", (grime, grime, grime)))


def wear_name(f):
    for name, lo, hi in WEAR_LEVELS:
        if f < hi or hi >= 1.0:
            return name
    return WEAR_LEVELS[-1][0]


# ------------------------------------------------------------------ export
# ------------------------------------------------------------------ settings (Skin Studio preferences)
SETTINGS_DEFAULTS = {
    "default_size": 2048,           # new projects
    "padding": 8,                   # UV padding/bleed in px at 2048 (scaled with the texture size)
    "autosave_s": 1.5,              # 0 = off
    "preview_quality": "High",      # Low 512 / Medium 768 / High 1024 (Low for older PCs)
    "ui_scale": 1.0,                # 0.9 .. 1.5
    "accent": "#ff8a1f",
    "export_dir": "",               # "" = <project>/export ; otherwise <export_dir>/<project name>/
    "name_pattern": "{name}_{style}_v{ver}_{map}",   # tokens: {name} {style} {map} {ver} {size}
}
PREVIEW_SIZES = {"Low": 512, "Medium": 768, "High": 1024}
NAME_TOKENS = ("name", "style", "map", "ver", "size")


def settings_path():
    return os.path.join(config.home(), "data", "skinstudio.json")


def clean_settings(d):
    out = dict(SETTINGS_DEFAULTS)
    d = d if isinstance(d, dict) else {}
    try:
        if int(d.get("default_size", 0)) in SIZES:
            out["default_size"] = int(d["default_size"])
    except (TypeError, ValueError):
        pass
    for k, lo, hi in (("padding", 0, 64), ("autosave_s", 0, 600), ("ui_scale", 0.8, 1.6)):
        try:
            out[k] = max(lo, min(hi, float(d.get(k, out[k]))))
        except (TypeError, ValueError):
            pass
    out["padding"] = int(out["padding"])
    if d.get("preview_quality") in PREVIEW_SIZES:
        out["preview_quality"] = d["preview_quality"]
    if isinstance(d.get("accent"), str) and re.fullmatch(r"#[0-9a-fA-F]{6}", d["accent"].strip()):
        out["accent"] = d["accent"].strip().lower()
    if isinstance(d.get("export_dir"), str):
        out["export_dir"] = d["export_dir"].strip()
    pat = d.get("name_pattern")
    if isinstance(pat, str) and pat.strip():
        out["name_pattern"] = normalize_pattern(pat)
    recent = d.get("recent_objs")
    if isinstance(recent, list):
        out["recent_objs"] = [p for p in recent if isinstance(p, str) and p.strip()][:8]
    return out


def normalize_pattern(pat):
    """Keep only known {tokens} and safe characters; {map} is required so files of one export never collide."""
    pat = re.sub(r"\.(tga|png)$", "", str(pat).strip(), flags=re.I)
    pat = re.sub(r"\{(\w+)\}", lambda m: m.group(0) if m.group(1) in NAME_TOKENS else "", pat)
    pat = re.sub(r"[^A-Za-z0-9_\-.{}]+", "_", pat).strip("_.")
    if "{map}" not in pat:
        pat = (pat + "_" if pat else "") + "{map}"
    return pat


def load_settings():
    try:
        with open(settings_path(), encoding="utf-8") as f:
            return clean_settings(json.load(f))
    except Exception:
        return dict(SETTINGS_DEFAULTS)


def save_settings(d):
    d = clean_settings(d)
    os.makedirs(os.path.dirname(settings_path()), exist_ok=True)
    tmp = settings_path() + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(d, f, indent=1)
    os.replace(tmp, settings_path())
    return d


def file_name(pattern, doc, mapname, ver, ext):
    """Render the naming pattern. Without {ver} in the pattern, version 1 has no suffix and later exports get
    _v002, _v003 ... appended - exports never overwrite."""
    pat = normalize_pattern(pattern)
    vals = {"name": doc["name"], "style": doc.get("style", "custom"), "map": mapname, "ver": f"{ver:03d}",
            "size": str(doc.get("size", 2048))}
    out = re.sub(r"\{(\w+)\}", lambda m: vals[m.group(1)], pat)
    if "{ver}" not in pat and ver > 1:
        out += f"_v{ver:03d}"
    return re.sub(r"[^A-Za-z0-9_\-.]+", "_", out) + ext


def _pick_version(out_dir, pattern, doc, maps):
    os.makedirs(out_dir, exist_ok=True)
    existing = set(os.listdir(out_dir))
    v = 1
    while any(file_name(pattern, doc, m, v, e) in existing for m, e in maps):
        v += 1
    return v


def save_tga(img, path):
    """Uncompressed TGA (24-bit RGB or 32-bit RGBA), bottom-left origin (descriptor bit 5 clear) - the
    classic layout every TGA loader handles; rows are stored bottom-up so it reads back the right way up."""
    if img.mode not in ("RGB", "RGBA"):
        img = img.convert("RGB")
    img.save(path, format="TGA", rle=False)  # bottom-left origin: the classic default every loader reads
    return path


def tga_header(path):
    with open(path, "rb") as f:
        hd = f.read(18)
    return {"id_len": hd[0], "cmap": hd[1], "type": hd[2], "width": hd[12] | hd[13] << 8,
            "height": hd[14] | hd[15] << 8, "bpp": hd[16], "descriptor": hd[17], "top_left": bool(hd[17] & 0x20),
            "alpha_bits": hd[17] & 0x0F}


def build_maps(doc, size=None, folder=None, mesh=None, cache=None, islands=None):
    """-> (maps {suffix: PIL image}, notes [str]) - the texture set for the doc's finish style."""
    _need_pil()
    size = int(size or doc.get("size", 2048))
    style = doc.get("style", "custom")
    if islands is None and mesh is not None:
        islands = islands_mask(mesh, size, size)
    notes = []
    color = composite(doc, size, "color", islands, folder, cache)
    flat = Image.new("RGB", (size, size), (0, 0, 0))
    flat.paste(color.convert("RGB"), mask=color.getchannel("A"))
    pad = int(round(float(doc.get("padding", 8)) * size / 2048.0))
    bleed = (lambda im: dilate(im, islands, pad)) if (islands is not None and pad > 0) else (lambda im: im)
    maps = {}
    if style in PATTERN_STYLES:
        slots = quantize_slots(flat, doc.get("palette", DEFAULT_PALETTE))
        maps["pattern"] = bleed(pattern_texture(slots, doc.get("pattern_encoding", "rgb")))
        notes.append("pattern: " + ("black = color 1, red = color 2, green = color 3, blue = color 4"
                                    if doc.get("pattern_encoding", "rgb") == "rgb" else
                                    "gray 0/85/170/255 = colors 1/2/3/4") +
                     " (set the same 4 colors in Workshop Tools; channel order is configurable)")
        if style.startswith("anodized"):
            r = islands if islands is not None else Image.new("L", (size, size), 255)
            z = Image.new("L", (size, size), 0)
            maps["pbn_mask"] = Image.merge("RGB", (r, z, z))
            notes.append("pbn_mask: red = where the anodized finish appears (green/blue unused)")
    else:
        base = bleed(flat)
        if has_target(doc, "wear"):
            a = composite(doc, size, "wear", islands, folder, cache)
            base = base.convert("RGBA")
            base.putalpha(a)
            notes.append("basecolor alpha = durability (below 128 = more durable)")
        maps["basecolor"] = base
        if style in ("gunsmith", "patina"):
            m = composite(doc, size, "material", islands, folder, cache)
            if not has_target(doc, "material"):
                if style == "patina":
                    m = Image.new("L", (size, size), 255)
                notes.append("no material-mask layers: " + ("whole finish uses the patina material" if style == "patina"
                             else "everything behaves like Custom Paint (black)"))
            maps["material_mask" if style == "gunsmith" else "patina_mask"] = Image.merge("RGB", (m, m, m))
    for t, suffix in (("roughness", "roughness"), ("pearl", "pearlescent_mask")):
        if has_target(doc, t):
            g = composite(doc, size, t, islands, folder, cache)
            maps[suffix] = Image.merge("RGB", (g, g, g))
    if has_target(doc, "height"):
        hgt = composite(doc, size, "height", islands, folder, cache)
        maps["normal"] = bleed(normal_from_height(hgt, float(doc.get("normal_strength", 2.0)),
                                                  bool(doc.get("normal_flip_g"))))
    return maps, notes, flat


def contact_sheet(doc, maps, flat, islands=None, material=None, folder=None):
    """One-page PNG: every exported map + the five approximate wear levels."""
    names = list(maps)
    W = 1600
    th = 360
    cols = max(1, min(4, len(names)))
    rows_maps = (len(names) + cols - 1) // cols
    wth = (W - 48 - 4 * 12) // 5
    H = 90 + rows_maps * (th + 40) + 40 + wth + 70
    sheet = Image.new("RGB", (W, H), (16, 17, 20))
    d = ImageDraw.Draw(sheet)
    f_big, f_small = _font("", 30), _font("", 16)
    d.text((24, 22), f"{doc['name']}  ·  {STYLES.get(doc.get('style'), doc.get('style'))}  ·  "
                     f"{doc.get('size')}x{doc.get('size')}", font=f_big, fill=(255, 138, 31))
    d.text((24, 62), "Texture maps and wear previews", font=f_small,
           fill=(138, 141, 153))
    tw = (W - 48 - (cols - 1) * 16) // cols
    side = min(tw, th)
    for i, n in enumerate(names):
        x = 24 + (i % cols) * (tw + 16)
        y = 90 + (i // cols) * (th + 40)
        im = maps[n].convert("RGB").resize((side, side), Image.LANCZOS)
        sheet.paste(im, (x, y))
        d.text((x, y + side + 6), n, font=f_small, fill=(236, 236, 241))
    y = 90 + rows_maps * (th + 40)
    d.text((24, y), "Wear preview (approximate - check in Workshop Tools)", font=f_small, fill=(236, 236, 241))
    small = flat.resize((wth, wth), Image.LANCZOS)
    isl = islands.resize((wth, wth), Image.NEAREST) if islands is not None else None
    mat = material.resize((wth, wth), Image.NEAREST) if material is not None else None
    for i, (lab, f) in enumerate(WEAR_SAMPLES):
        x = 24 + i * (wth + 12)
        sheet.paste(wear_preview(small, f, doc, isl, mat, folder), (x, y + 28))
        d.text((x, y + 34 + wth), f"{lab} ({f:.2f})", font=f_small, fill=(138, 141, 153))
    return sheet


def export(doc, folder, style=None, size=None, mesh=None, cache=None, settings=None):
    """Write the texture set as versioned TGAs + a PNG contact sheet into <project>/export/.
    Returns {"files": [...], "sheet": path, "notes": [...], "version": n}."""
    _need_pil()
    doc = copy.deepcopy(doc)
    if style:
        if style not in STYLES:
            raise ValueError(f"unknown style '{style}' - one of: {', '.join(STYLES)}")
        doc["style"] = style
    size = int(size or doc.get("size", 2048))
    if not _pow2(size):
        raise ValueError("texture size must be a power of two (1024, 2048 or 4096)")
    if mesh is None and doc.get("obj_path") and os.path.exists(doc["obj_path"]):
        mesh = parse_obj(doc["obj_path"])
    elif mesh is None and doc.get("valve_model") and not doc.get("obj_path"):
        from kaiyou import valve_models
        mesh = valve_models.build(doc["valve_model"])
    elif mesh is None and doc.get("builtin_model") and not doc.get("obj_path"):
        from kaiyou import weapon_library
        mesh = weapon_library.build(doc["builtin_model"])
    if settings is None:
        settings = load_settings()
    islands = islands_mask(mesh, size, size) if mesh is not None else None
    maps, notes, flat = build_maps(doc, size, folder, mesh, cache, islands)
    if float(doc.get("pearl_scale") or 0) > 0:
        notes = list(notes) + [f"set Pearlescent Scale to {float(doc['pearl_scale']):g} in Workshop Tools"]
    st = settings
    out_dir = os.path.join(st["export_dir"], doc["name"]) if st.get("export_dir") else os.path.join(folder, "export")
    pattern = st.get("name_pattern") or SETTINGS_DEFAULTS["name_pattern"]
    names = [(m, ".tga") for m in maps] + [("sheet", ".png"), ("artwork", ".png")]
    v = _pick_version(out_dir, pattern, doc, names)
    files = []
    for suffix, img in maps.items():
        files.append(save_tga(img, os.path.join(out_dir, file_name(pattern, doc, suffix, v, ".tga"))))
    mat = None
    for k in ("material_mask", "patina_mask"):
        if k in maps:
            mat = maps[k].convert("L")
    sheet_path = os.path.join(out_dir, file_name(pattern, doc, "sheet", v, ".png"))
    artwork = os.path.join(out_dir, file_name(pattern, doc, "artwork", v, ".png"))
    flat.save(artwork, compress_level=3)
    contact_sheet(doc, maps, flat, islands, mat, folder).save(sheet_path)
    return {"files": files, "artwork": artwork, "sheet": sheet_path, "notes": notes, "version": v, "folder": out_dir}


def save_preview(doc, folder, size=512, cache=None):
    img = composite(doc, size, "color", None, folder, cache)
    bg = Image.new("RGBA", img.size, (24, 25, 30, 255))
    p = os.path.join(folder, "preview.png")
    Image.alpha_composite(bg, img).convert("RGB").save(p)
    return p


# ------------------------------------------------------------------ 3D preview (numpy software rasterizer)
def prepare_mesh3d(mesh):
    """Center/normalize the mesh once; returns arrays for render_3d (numpy only)."""
    if np is None or not mesh.get("tris"):
        return None
    V = np.asarray(mesh["v"], dtype=np.float32)
    T = np.asarray(mesh["tris"], dtype=np.int64)
    VT = np.asarray(mesh["vt"] or [(0.0, 0.0)], dtype=np.float32)
    lo, hi = V.min(axis=0), V.max(axis=0)
    V = (V - (lo + hi) / 2) / max(1e-6, float((hi - lo).max()) / 2)
    F = T[:, 0:3]
    e1 = V[F[:, 1]] - V[F[:, 0]]
    e2 = V[F[:, 2]] - V[F[:, 0]]
    normals = np.cross(e1, e2)
    normals /= np.maximum(1e-9, np.linalg.norm(normals, axis=1, keepdims=True))
    tv = T[:, 3:6].copy()
    has_uv = (tv >= 0).all(axis=1)
    tv[tv < 0] = 0
    # Smooth vertex normals: average the face normals at each shared vertex so curved surfaces shade smoothly.
    vertex_normals = np.zeros_like(V)
    np.add.at(vertex_normals, F[:, 0], normals)
    np.add.at(vertex_normals, F[:, 1], normals)
    np.add.at(vertex_normals, F[:, 2], normals)
    vertex_normals /= np.maximum(1e-9, np.linalg.norm(vertex_normals, axis=1, keepdims=True))
    return {"V": V, "F": F, "TV": tv, "VT": VT, "has_uv": has_uv, "normals": normals,
            "vnormals": vertex_normals}


def surface_maps(doc, size=256, folder=None, cache=None):
    """HxWx3 float32 array (roughness, metal/material mask, pearlescent mask), 0..255, for the 3D material preview.
    Defaults match an empty project: mid roughness, no metal, no pearl."""
    if np is None:
        return None
    chans = [np.asarray(composite(doc, size, t, None, folder, cache), dtype=np.float32)
             for t in ("roughness", "material", "pearl")]
    return np.stack(chans, axis=2)


def _hue_rotate(col, angle):
    """Rotate the hue of Nx3 float colors by per-pixel `angle` radians (luma-preserving YIQ-style matrix)."""
    c, s = np.cos(angle)[:, None], np.sin(angle)[:, None]
    r, g, b = col[:, 0:1], col[:, 1:2], col[:, 2:3]
    nr = (.299 + .701 * c + .168 * s) * r + (.587 - .587 * c + .330 * s) * g + (.114 - .114 * c - .497 * s) * b
    ng = (.299 - .299 * c - .328 * s) * r + (.587 + .413 * c + .035 * s) * g + (.114 - .114 * c + .292 * s) * b
    nb = (.299 - .300 * c + 1.25 * s) * r + (.587 - .588 * c - 1.05 * s) * g + (.114 + .886 * c - .203 * s) * b
    return np.concatenate([nr, ng, nb], axis=1)


def drag_scale_after(scale, frame_ms):
    """Next size factor (0.4 to 1.0) for the 3D frames drawn while dragging, from how long the last frame took:
    over 60 ms shrink by 20%, under 30 ms grow by 10%, otherwise keep."""
    if frame_ms is None:
        return scale
    if frame_ms > 60:
        return round(max(0.4, scale * 0.8), 3)
    if frame_ms < 30:
        return round(min(1.0, scale * 1.1), 3)
    return scale


def _span_pixels(idx, x0, x1, x2, y0, y1, y2, xmin, xmax, ymin, ymax):
    """Candidate pixels (tri, px, py) of the triangles `idx`: for each pixel row of a triangle's box only the
    columns the triangle can reach (its horizontal extent around the row, with a margin that covers the inside
    test's tolerance), in the same order as walking the whole box, so the picked pixels are identical to testing
    every pixel of the box but far fewer are generated."""
    rows = ymax[idx] - ymin[idx] + 1
    nrows = int(rows.sum())
    rtri = np.repeat(idx, rows)
    first = np.repeat(np.cumsum(rows) - rows, rows)
    py = ymin[rtri] + (np.arange(nrows, dtype=np.int64) - first)
    ext = np.maximum(np.maximum(np.maximum(x0, x1), x2) - np.minimum(np.minimum(x0, x1), x2),
                     np.maximum(np.maximum(y0, y1), y2) - np.minimum(np.minimum(y0, y1), y2))
    m = (0.3 + 2e-4 * ext)[rtri]  # slack in pixels: the inside test accepts barycentric weights down to -1e-4
    s0, s1 = py + (0.5 - m), py + (0.5 + m)
    lo = np.full(nrows, np.inf)
    hi = np.full(nrows, -np.inf)
    xs, ys = (x0[rtri], x1[rtri], x2[rtri]), (y0[rtri], y1[rtri], y2[rtri])
    for i, j in ((0, 1), (1, 2), (2, 0)):
        xa, xb, ya, yb = xs[i], xs[j], ys[i], ys[j]
        dy = yb - ya
        flat = np.abs(dy) < 1e-9
        inv = 1.0 / np.where(flat, 1.0, dy)
        t0, t1 = (s0 - ya) * inv, (s1 - ya) * inv
        ta = np.clip(np.where(flat, 0.0, np.minimum(t0, t1)), 0.0, 1.0)
        tb = np.clip(np.where(flat, 1.0, np.maximum(t0, t1)), 0.0, 1.0)
        hit = np.where(flat, (ya >= s0) & (ya <= s1), (np.maximum(t0, t1) >= 0.0) & (np.minimum(t0, t1) <= 1.0))
        xa_ = xa + ta * (xb - xa)
        xb_ = xa + tb * (xb - xa)
        lo = np.where(hit, np.minimum(lo, np.minimum(xa_, xb_)), lo)
        hi = np.where(hit, np.maximum(hi, np.maximum(xa_, xb_)), hi)
    ok = np.isfinite(lo) & np.isfinite(hi)
    lo = np.where(ok, lo, 0.0)
    hi = np.where(ok, hi, -1.0)
    # pixel centres are at px + 0.5; keep the box limits as before
    pl = np.maximum(np.ceil(lo - 0.5 - m).astype(np.int64), xmin[rtri])
    ph = np.minimum(np.floor(hi - 0.5 + m).astype(np.int64), xmax[rtri])
    cnt = np.where(ok, np.maximum(ph - pl + 1, 0), 0)
    total = int(cnt.sum())
    if total == 0:
        return rtri[:0], rtri[:0], rtri[:0]
    tri = np.repeat(rtri, cnt)
    pyy = np.repeat(py, cnt)
    start = np.repeat(np.cumsum(cnt) - cnt, cnt)
    px = np.repeat(pl, cnt) + (np.arange(total, dtype=np.int64) - start)
    return tri, px, pyy


def render_3d(m3, tex, yaw=0.6, pitch=0.3, w=400, h=300, bg=(20, 21, 25), maps=None, pearl_scale=0.0, cull=False):
    """Orthographic z-buffered render with a PIL RGB texture or reusable HxWx3 float RGB array and simple shading, fully
    vectorized with numpy. Returns a PIL RGB image.
    With `maps` (surface_maps: roughness, metal, pearl) the preview also shows an approximate material: glossy
    highlights from roughness, tinted metal reflections, and a view-angle hue shift scaled by `pearl_scale`
    (CS2's pearlescent scale). An approximation for judging looks, not Workshop Tools' renderer.
    `cull` skips triangles facing away (about half the work) for fast frames while orbiting; open meshes may
    show small gaps then, so the settled frame renders both sides."""
    out = np.empty((h, w, 3), dtype=np.uint8)
    out[:] = bg
    if m3 is None:
        return Image.fromarray(out, "RGB")
    cy, sy, cp, sp = math.cos(yaw), math.sin(yaw), math.cos(pitch), math.sin(pitch)
    R = np.array([[cy, 0, sy], [sp * sy, cp, -sp * cy], [-cp * sy, sp, cp * cy]], dtype=np.float32)
    P = m3["V"] @ R.T
    # fit the model's projected outline to the frame (a side-on rifle uses the full width, not just the height)
    lo, hi = P[:, :2].min(axis=0), P[:, :2].max(axis=0)
    span = np.maximum(hi - lo, 1e-6)
    k = 0.9 * min(w / span[0], h / span[1])
    mid = (lo + hi) / 2
    sx = (P[:, 0] - mid[0]) * k + w / 2
    sy_ = -(P[:, 1] - mid[1]) * k + h / 2
    z = -P[:, 2]  # smaller = nearer
    F = m3["F"]
    x0, x1, x2 = sx[F[:, 0]], sx[F[:, 1]], sx[F[:, 2]]
    y0, y1, y2 = sy_[F[:, 0]], sy_[F[:, 1]], sy_[F[:, 2]]
    area = (x1 - x0) * (y2 - y0) - (x2 - x0) * (y1 - y0)
    # Discard wholly off-screen faces before building their pixel bounding boxes.
    visible = ((area < 0 if cull else True) &
               (np.maximum(np.maximum(x0, x1), x2) >= 0) &
               (np.minimum(np.minimum(x0, x1), x2) < w) &
               (np.maximum(np.maximum(y0, y1), y2) >= 0) &
               (np.minimum(np.minimum(y0, y1), y2) < h))
    if not visible.any():
        return Image.fromarray(out, "RGB")
    face_ids = np.flatnonzero(visible)
    x0, x1, x2 = x0[face_ids], x1[face_ids], x2[face_ids]
    y0, y1, y2 = y0[face_ids], y1[face_ids], y2[face_ids]
    area = area[face_ids]
    xmin = np.clip(np.floor(np.minimum(np.minimum(x0, x1), x2)), 0, w - 1).astype(np.int64)
    xmax = np.clip(np.ceil(np.maximum(np.maximum(x0, x1), x2)), 0, w - 1).astype(np.int64)
    ymin = np.clip(np.floor(np.minimum(np.minimum(y0, y1), y2)), 0, h - 1).astype(np.int64)
    ymax = np.clip(np.ceil(np.maximum(np.maximum(y0, y1), y2)), 0, h - 1).astype(np.int64)
    bw, bh = xmax - xmin + 1, ymax - ymin + 1
    ok = (np.abs(area) > 1e-9) & (bw > 0) & (bh > 0)
    idx = np.nonzero(ok)[0]
    if idx.size == 0:
        return Image.fromarray(out, "RGB")
    cnt = (bw[idx] * bh[idx])
    total = int(cnt.sum())
    if total > 6_000_000:  # absurd overdraw: skip the biggest triangles' extra work by sampling
        keep = cnt <= np.percentile(cnt, 99)
        idx, cnt = idx[keep], cnt[keep]
        total = int(cnt.sum())
    tri, px, py = _span_pixels(idx, x0, x1, x2, y0, y1, y2, xmin, xmax, ymin, ymax)
    if tri.size == 0:
        return Image.fromarray(out, "RGB")
    fx, fy = px.astype(np.float32) + 0.5, py.astype(np.float32) + 0.5
    a = area[tri]
    w0 = ((x1[tri] - fx) * (y2[tri] - fy) - (x2[tri] - fx) * (y1[tri] - fy)) / a
    w1 = ((x2[tri] - fx) * (y0[tri] - fy) - (x0[tri] - fx) * (y2[tri] - fy)) / a
    w2 = 1.0 - w0 - w1
    inside = (w0 >= -1e-4) & (w1 >= -1e-4) & (w2 >= -1e-4)
    tri, px, py, w0, w1, w2 = tri[inside], px[inside], py[inside], w0[inside], w1[inside], w2[inside]
    if tri.size == 0:
        return Image.fromarray(out, "RGB")
    face = face_ids[tri]
    depth = w0 * z[F[face, 0]] + w1 * z[F[face, 1]] + w2 * z[F[face, 2]]
    pix = py * w + px
    # z-buffer as one integer sort: pixel index in the high bits, quantized depth in the low 22 bits.
    # One argsort on an int64 key is several times faster than lexsort + unique on two float keys.
    zlo, zhi = float(depth.min()), float(depth.max())
    dq = ((depth - zlo) * (4_194_303.0 / max(zhi - zlo, 1e-9))).astype(np.int64)
    order = np.argsort((pix << 22) | dq, kind="stable")
    sp = pix[order]
    keep = np.empty(sp.size, dtype=bool)
    keep[0] = True
    np.not_equal(sp[1:], sp[:-1], out=keep[1:])
    win = order[keep]
    face, pix, w0, w1, w2 = face[win], pix[win], w0[win], w1[win], w2[win]
    # shading (two-sided): interpolate the per-vertex normals across each triangle when smooth normals exist, so
    # curved surfaces shade smoothly instead of showing flat facets. Fall back to the face normal otherwise.
    vn = m3.get("vnormals")
    light = np.array([0.35, 0.55, 0.76], dtype=np.float32)
    if vn is not None:
        vn_r = vn @ R.T
        n3 = (w0[:, None] * vn_r[F[face, 0]] + w1[:, None] * vn_r[F[face, 1]] + w2[:, None] * vn_r[F[face, 2]])
        n3 /= np.maximum(1e-9, np.linalg.norm(n3, axis=1, keepdims=True))
        ndl = np.abs(n3 @ light)
        n = n3
        face_shade = ndl
    else:
        n = m3["normals"] @ R.T
        face_shade = np.abs(n @ light)[face]
    shade = (0.38 + 0.62 * face_shade)[:, None]
    if isinstance(tex, np.ndarray):
        tex_a = tex
        if tex_a.ndim != 3 or tex_a.shape[2] != 3:
            raise ValueError("3D preview texture array must have three RGB channels")
        if tex_a.dtype != np.float32:
            tex_a = tex_a.astype(np.float32, copy=False)
    else:
        tex_a = np.asarray(tex.convert("RGB"), dtype=np.float32)
    th_, tw_ = tex_a.shape[:2]
    VT, TV = m3["VT"], m3["TV"]
    u = w0 * VT[TV[face, 0], 0] + w1 * VT[TV[face, 1], 0] + w2 * VT[TV[face, 2], 0]
    v = w0 * VT[TV[face, 0], 1] + w1 * VT[TV[face, 1], 1] + w2 * VT[TV[face, 2], 1]
    tu = np.clip(((u % 1.0) * tw_).astype(np.int64), 0, tw_ - 1)
    tvv = np.clip((((1.0 - v) % 1.0) * th_).astype(np.int64), 0, th_ - 1)
    col = tex_a[tvv, tu]
    col[~m3["has_uv"][face]] = 150.0
    flat = out.reshape(-1, 3)
    if maps is None:
        flat[pix] = np.clip(col * shade, 0, 255).astype(np.uint8)
        return Image.fromarray(out, "RGB")
    mh, mw = maps.shape[:2]
    mu = np.clip(((u % 1.0) * mw).astype(np.int64), 0, mw - 1)
    mv = np.clip((((1.0 - v) % 1.0) * mh).astype(np.int64), 0, mh - 1)
    surf = maps[mv, mu] / 255.0
    rough, metal, pearl = surf[:, 0:1], surf[:, 1:2], surf[:, 2:3]
    nf = n if vn is not None else n[face]
    nf = nf * np.sign(nf[:, 2:3] + 1e-9)  # two-sided: face the viewer
    ndv = np.clip(nf[:, 2:3], 0.0, 1.0)
    if pearl_scale:
        angle = (pearl[:, 0] * float(pearl_scale) * (1.0 - ndv[:, 0]) * 2.4).astype(np.float32)
        col = np.where(pearl > 0.004, _hue_rotate(col, angle), col)
    half = light + np.array([0.0, 0.0, 1.0], dtype=np.float32)
    half /= np.linalg.norm(half)
    ndh = np.clip(nf @ half, 0.0, 1.0)[:, None]
    gloss = (1.0 - rough) ** 2
    spec = ndh ** (4.0 + 160.0 * gloss) * (0.08 + 1.1 * gloss)
    fres = 0.04 + 0.5 * (1.0 - ndv) ** 5 * gloss  # rim reflection on glossy paint
    spec_col = (1.0 - metal) * 255.0 + metal * col  # metal tints its reflection with the base color
    diffuse = col * shade * (1.0 - 0.8 * metal)
    sky = np.clip(0.5 + 0.5 * nf[:, 1:2], 0.0, 1.0) ** 2  # fake studio environment: bright above, dark below
    env = metal * col * (0.12 + gloss * (0.1 + 1.05 * sky))
    flat[pix] = np.clip(diffuse + env + spec_col * (spec + fres), 0, 255).astype(np.uint8)
    return Image.fromarray(out, "RGB")


# ------------------------------------------------------------------ /skin command
def _starter_camo(doc, seed):
    doc["layers"].insert(0, new_layer("pattern", name="Camo", params={"pattern": "camo", "seed": int(seed)}))
    return doc


def _help():
    return ("## Skin Studio - CS2 weapon skins\n"
            "- `/skin new <name> [1024|2048|4096]` - new project (2048 is the usual size)\n"
            "- `/skin camo <name> [seed]` - quick procedural camo starter (new project, or adds a camo layer)\n"
            "- `/skin list` - your projects\n"
            "- `/skin material <name> <type> [seed]` - generate a full material (color, roughness, metal, "
            "pearlescent, height) as layers. Types: chrome, polished-gold, brushed-metal, candy, metal-flake, "
            "pearlescent, iridescent, anodized, gloss-paint, matte-paint, worn-rust, carbon-fiber\n"
            "- `/skin export <name> [style]` - versioned TGAs + contact sheet. Styles: " +
            ", ".join(f"`{k}`" for k in STYLES) + "\n"
            "- Open the window with `/skinstudio` (layers, UV overlay, wear slider, 3D preview, settings)\n\n" +
            GUIDE)


def run(name, args=""):
    if name != "skin":
        return _r(f"Unknown command /{name}")
    if not HAVE_PIL:
        return _r(PIL_HINT)
    parts = (args or "").split()
    sub = parts[0].lower() if parts else "help"
    try:
        if sub in ("help", "?", "guide"):
            return _r(_help())
        if sub == "list":
            ps = list_projects()
            if not ps:
                return _r("No skin projects yet. `/skin new myskin` or `/skin camo myskin 42`.")
            return _r("## Skin projects\n" + "\n".join(
                f"- **{n}** - {p}  ({time.strftime('%Y-%m-%d %H:%M', time.localtime(t))})" for n, p, t in ps))
        if sub in ("new", "camo"):
            if len(parts) < 2:
                return _r(f"Usage: /skin {sub} <name> " + ("[1024|2048|4096]" if sub == "new" else "[seed]"))
            name_ = safe_name(parts[1])
            folder = project_dir(name_)
            exists = os.path.isfile(os.path.join(folder, "project.json"))
            if sub == "new":
                if exists:
                    return _r(f"Project **{name_}** already exists: {folder}")
                size = int(parts[2]) if len(parts) > 2 and parts[2].isdigit() else load_settings()["default_size"]
                if size not in SIZES:
                    return _r("Size must be 1024, 2048 or 4096.")
                doc = new_doc(name_, size)
                doc["padding"] = load_settings()["padding"]
                save_project(doc, folder)
                prev = save_preview(doc, folder)
                return _r(f"Created skin project **{name_}** ({size}x{size}).\nFolder: {folder}\n"
                          f"Preview: {prev}\nOpen it with `/skins` - or `/skin camo {name_} 42` for a starter pattern.")
            seed = int(parts[2]) if len(parts) > 2 and parts[2].lstrip("-").isdigit() else random.randint(1, 9999)
            if exists:
                doc, folder = load_project(folder)
            else:
                doc = new_doc(name_, 2048)
            _starter_camo(doc, seed)
            save_project(doc, folder)
            prev = save_preview(doc, folder)
            return _r(f"{'Added a camo layer to' if exists else 'Created'} **{name_}** (seed {seed}).\n"
                      f"Folder: {folder}\nPreview: {prev}\nTry another look: `/skin camo {name_} {seed + 1}`")
        if sub == "material":
            from kaiyou import finish_library
            kinds = finish_library.GENERATOR
            if len(parts) < 3 or parts[2].lower() not in kinds:
                return _r("Usage: /skin material <name> <type> [seed]. Types: " + ", ".join(kinds))
            name_, kind = safe_name(parts[1]), parts[2].lower()
            seed = int(parts[3]) if len(parts) > 3 and parts[3].isdigit() else random.randint(1, 9999)
            folder = project_dir(name_)
            exists = os.path.isfile(os.path.join(folder, "project.json"))
            doc, folder = load_project(folder) if exists else (new_doc(name_, 2048), folder)
            os.makedirs(folder, exist_ok=True)
            layers = finish_library.apply_generated(doc, folder, kind, seed=seed)
            save_project(doc, folder)
            prev = save_preview(doc, folder)
            extra = f" Pearlescent scale {doc['pearl_scale']:g}: set the same in Workshop Tools." if doc.get("pearl_scale") else ""
            return _r(f"{'Added' if exists else 'Created'} **{name_}** with {finish_library.GENERATOR_LABELS[kind]} "
                      f"({len(layers)} layers, seed {seed}).{extra}\nFolder: {folder}\nPreview: {prev}\n"
                      f"Fine-tune it in `/skins` (Material Generator in the Finish panel).")
        if sub == "export":
            if len(parts) < 2:
                return _r("Usage: /skin export <name> [style]  (styles: " + ", ".join(STYLES) + ")")
            folder = project_dir(parts[1])
            if not os.path.isfile(os.path.join(folder, "project.json")):
                return _r(f"No project '{parts[1]}'. `/skin list` shows them.")
            doc, folder = load_project(folder)
            style = parts[2].lower() if len(parts) > 2 else None
            if style and style not in STYLES:
                return _r(f"Unknown style '{style}'. One of: " + ", ".join(STYLES))
            res = export(doc, folder, style)
            lines = [f"Exported **{doc['name']}** ({STYLES[style or doc['style']]}, v{res['version']:03d}):"]
            lines += [f"- {p}" for p in res["files"]]
            lines.append(f"- Clean artwork: {res['artwork']}")
            lines.append(f"- Contact sheet: {res['sheet']}")
            lines += [f"- note: {n}" for n in res["notes"]]
            lines.append("\nCopy the TGAs into the Workshop Tools paintkits folder (folder icon next to a texture slot)."
                         " Texture scale 1, offsets 0, ignore weapon size scale. `/skin help` has the full guide.")
            return _r("\n".join(lines))
        return _r(_help())
    except Exception as e:
        return _r(f"Skin Studio error: {e}")
