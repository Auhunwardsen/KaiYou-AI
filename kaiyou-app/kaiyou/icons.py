"""KaiYou's own line icons (no emoji fonts needed).

icons.bin holds antialiased alpha masks drawn on a 24-unit grid at several pixel sizes. A mask is tinted at
runtime: each pixel = fg blended over bg, so any accent color or theme works without Pillow. Each Tk root caches
its 128 most recently used tinted images. Use icon(root, "chat", 20, fg, bg); size() follows the current UI scale.
"""
from __future__ import annotations

import json
import os
import struct
import zlib
from collections import OrderedDict
from functools import lru_cache
from weakref import WeakSet

_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets")
_DATA = None
_CACHE_LIMIT = 128
_CACHE_ROOTS = WeakSet()
SCALE = 1.0  # set by the GUI from Settings -> UI scale (and Windows DPI)

# Rounded 24-unit line paths for controls that appear together in the workspace.
WORKSPACE_PATHS = {
    "workspace-sidebar": (((5, 4), (19, 4), (21, 6), (21, 18), (19, 20), (5, 20), (3, 18), (3, 6), (5, 4)),
                          ((9, 4), (9, 20)), ((5.5, 8), (6.5, 8)), ((5.5, 12), (6.5, 12))),
    "workspace-dashboard": (((3, 19), (21, 19)), ((5, 15.5), (5, 10.5), (8, 10.5), (8, 15.5)),
                            ((10.5, 15.5), (10.5, 4.5), (13.5, 4.5), (13.5, 15.5)),
                            ((16, 15.5), (16, 8), (19, 8), (19, 15.5))),
    "workspace-attach": (((17.5, 11), (10.5, 18), (8.5, 18.5), (6.5, 17), (6.5, 15), (14.5, 7),
                          (16.5, 7), (17.2, 8.5), (16.5, 10), (10.5, 16)),
                         ((5, 13.5), (13.5, 5), (16, 4.2), (19, 5.5), (20, 8.5),
                          (19, 11.2), (11, 19.5), (8.5, 20.5), (5, 19), (4, 16.5), (5, 13.5))),
    "workspace-send": (((3.5, 4.5), (21, 12), (3.5, 19.5), (6.5, 12), (3.5, 4.5)),
                       ((6.5, 12), (13.5, 12))),
}


@lru_cache(maxsize=64)
def _stroke_mask(name, px):
    segments = []
    for path in WORKSPACE_PATHS[name]:
        for (x, y), (end_x, end_y) in zip(path, path[1:]):
            dx, dy = end_x - x, end_y - y
            segments.append((x, y, dx, dy, dx * dx + dy * dy))

    def covered(x, y):
        for sx, sy, dx, dy, span in segments:
            ox, oy = x - sx, y - sy
            t = min(1, max(0, (ox * dx + oy * dy) / span))
            if (ox - t * dx) ** 2 + (oy - t * dy) ** 2 <= .88 ** 2:
                return True
        return False

    samples = (.125, .375, .625, .875)
    unit = 24 / px
    return bytes(round(255 * sum(covered((x + sx) * unit, (y + sy) * unit)
                                 for sy in samples for sx in samples) / 16)
                 for y in range(px) for x in range(px))


def _load():
    global _DATA
    if _DATA is None:
        try:
            raw = open(os.path.join(_DIR, "icons.bin"), "rb").read()
            if raw[:4] != b"KYIC":
                raise ValueError("bad icon file")
            n = struct.unpack("<I", raw[4:8])[0]
            header = json.loads(raw[8:8 + n])
            _DATA = (header, zlib.decompress(raw[8 + n:]))
        except Exception:
            _DATA = ({"sizes": [], "icons": {}}, b"")
    return _DATA


def names() -> list[str]:
    return sorted(_load()[0]["icons"].keys() | WORKSPACE_PATHS.keys())


def has(name: str) -> bool:
    return name in WORKSPACE_PATHS or name in _load()[0]["icons"]


def size(base: int = 20) -> int:
    """The stored pixel size nearest to base * SCALE."""
    sizes = _load()[0]["sizes"] or [base]
    want = base * SCALE
    return min(sizes, key=lambda s: (abs(s - want), -s))


def _rgb(c: str, root=None):
    c = c.strip()
    if c.startswith("#") and len(c) == 7:
        return int(c[1:3], 16), int(c[3:5], 16), int(c[5:7], 16)
    if root is not None:  # named Tk colors
        r, g, b = root.winfo_rgb(c)
        return r >> 8, g >> 8, b >> 8
    return 0, 0, 0


def mask(name: str, px: int) -> bytes | None:
    if name in WORKSPACE_PATHS:
        return _stroke_mask(name, px)
    header, blob = _load()
    entry = header["icons"].get(name, {}).get(str(px))
    if not entry:
        return None
    off, ln = entry
    return blob[off:off + ln]


def icon(root, name: str, px: int | None = None, fg: str = "#ececf1", bg: str = "#101114"):
    """A tk.PhotoImage of the icon tinted fg on bg, or None if the icon is unknown."""
    px = px or size()
    owner = root._root()
    cache = getattr(owner, "_kaiyou_photo_cache", None)
    if cache is None:
        cache = owner._kaiyou_photo_cache = OrderedDict()
        _CACHE_ROOTS.add(owner)
    key = (root.tk, name, px, fg, bg)
    img = cache.get(key)
    if img is not None:
        cache.move_to_end(key)
        return img
    m = mask(name, px)
    if m is None:
        return None
    import tkinter as tk
    fr, fg_, fb = _rgb(fg, root)
    br, bg_, bb = _rgb(bg, root)
    lut = ["#%02x%02x%02x" % (br + (fr - br) * a // 255, bg_ + (fg_ - bg_) * a // 255, bb + (fb - bb) * a // 255)
           for a in range(256)]
    rows = ["{" + " ".join(lut[a] for a in m[y * px:(y + 1) * px]) + "}" for y in range(px)]
    img = tk.PhotoImage(master=root, width=px, height=px)
    img.put(" ".join(rows))
    cache[key] = img
    if len(cache) > _CACHE_LIMIT:
        cache.popitem(last=False)
    return img


def app_icon(root, which: str = "kaiyou"):
    """Set the window/taskbar icon from assets/<which>.ico (Windows) or .png (elsewhere). Never raises."""
    try:
        ico = os.path.join(_DIR, f"{which}.ico")
        if os.name == "nt" and os.path.exists(ico):
            root.iconbitmap(default=ico)
            return True
        png = os.path.join(_DIR, f"{which}.png")
        if os.path.exists(png):
            import tkinter as tk
            img = tk.PhotoImage(master=root, file=png)
            root.iconphoto(True, img)
            root._kaiyou_icon = img  # keep a reference
            return True
    except Exception:
        pass
    return False


def clear_cache():
    for owner in _CACHE_ROOTS:
        owner._kaiyou_photo_cache.clear()
