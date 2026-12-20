"""
KaiYou Skin Studio - a lightweight native CS2 weapon-skin maker window (engine: kaiyou/skins.py).

Left: layers (add, reorder, hide, lock).  Center: texture canvas (wheel = zoom, right/middle drag = pan,
left drag = move the selected layer), UV overlay, view picker, wear slider, optional 3D preview (numpy).
Right: properties of the selected layer + finish style, texture size and Export.

Rendering runs on a worker thread: a reduced-resolution preview while you drag a slider or a layer, the full
preview resolution (Settings > Preview quality: Low 512 / Medium 768 / High 1024) once you let go, and the
full texture size only on export. The UI thread never renders layers. Icons are drawn in code (no emoji, no
image files) so they stay crisp at any UI scale. Projects auto-save to ~/KaiYou/exports/skins/<name>/.
Keyboard shortcuts use Cmd on macOS and Ctrl on Windows and Linux.
Open with /skinstudio (or /skins) or the rail button.
"""
import copy
import json
import math
import os
import queue
import random
import subprocess
import sys
import threading
import time
import tkinter as tk
from tkinter import colorchooser, filedialog, font as tkfont, messagebox, simpledialog, ttk

from kaiyou import diskcache, finish_library, learn, skins as sk, theme, uikit, valve_models, weapon_library, winplace
from kaiyou.embedded_tool import mount_frame

DEFAULT_COLORS = theme.palette("dark")
IMAGE_EXT = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tga", ".tif", ".tiff"}
WIRE = (90, 220, 255, 215)
FULL_WIRE = 1024  # px of the cached whole-UV wireframe used while the view moves (fast to rescale)

VIEWS = [("Base Color", "color"), ("Durability (Alpha)", "wear"), ("Material / Patina Mask", "material"),
         ("Roughness", "roughness"), ("Height", "height"), ("Normal Map", "normal"),
         ("Pattern Colors (1-4)", "slots"), ("Pearlescent Mask", "pearl")]
TARGET_LABELS = {"color": "Base Color", "wear": "Durability (Alpha)", "material": "Material / Patina Mask",
                 "roughness": "Roughness", "height": "Height (Normal Map)", "pearl": "Pearlescent Mask"}
TARGET_TAGS = {"wear": "ALPHA", "material": "MASK", "roughness": "ROUGH", "height": "HEIGHT", "pearl": "PEARL"}
BLEND_LABELS = {"normal": "Normal", "multiply": "Multiply", "screen": "Screen", "overlay": "Overlay", "add": "Add"}
MASK_LABELS = {"none": "None", "rect": "Rectangle", "uv": "UV Islands", "uv_invert": "Outside UV Islands"}
PATTERN_LABELS = {"camo": "Woodland Camo", "digital": "Digital Camo", "tiger": "Tiger Stripe", "hex": "Hex Grid",
                  "carbon": "Carbon Fiber", "noise": "Noise", "marble": "Marble", "splatter": "Paint Splatter"}
FIT_LABELS = {"stretch": "Stretch (UV Baked)", "contain": "Contain", "cover": "Cover"}
ENC_LABELS = {"rgb": "RGB Channels", "gray4": "Gray Levels"}
AUTOSAVE_LABELS = [("Off", 0.0), ("1 Second", 1.0), ("3 Seconds", 3.0), ("10 Seconds", 10.0)]
UI_SCALES = [("90%", 0.9), ("100%", 1.0), ("115%", 1.15), ("130%", 1.3), ("150%", 1.5)]

try:
    from PIL import Image, ImageTk
except Exception:  # pragma: no cover
    Image = ImageTk = None


def _get(d, path):
    for k in path.split("."):
        d = d[int(k)] if isinstance(d, list) else d.get(k)
    return d


def _set(d, path, value):
    keys = path.split(".")
    for k in keys[:-1]:
        d = d[int(k)] if isinstance(d, list) else d.setdefault(k, {})
    if isinstance(d, list):
        d[int(keys[-1])] = value
    else:
        d[keys[-1]] = value


def _inv(d):
    return {v: k for k, v in d.items()}


# ------------------------------------------------------------------ vector icons (drawn in code)
def draw_icon(c, name, x, y, size, color, bg=DEFAULT_COLORS["PANEL"]):
    """Draw a 16-unit icon with its top-left at (x, y) scaled to `size` px. Pure canvas vectors -> crisp."""
    k = size / 16.0
    lw = max(1.0, 1.6 * k)

    def P(*pts):
        return [v * k + (x if i % 2 == 0 else y) for i, v in enumerate(pts)]
    if name in ("eye", "eye_off"):
        c.create_oval(*P(1.5, 4, 14.5, 12), outline=color, width=lw)
        c.create_oval(*P(5.8, 5.8, 10.2, 10.2), fill=color, outline=color)
        if name == "eye_off":
            c.create_line(*P(2.5, 13.5, 13.5, 2.5), fill=bg, width=lw * 2.6)
            c.create_line(*P(2.5, 13.5, 13.5, 2.5), fill=color, width=lw)
    elif name in ("lock", "unlock"):
        c.create_rectangle(*P(3.5, 7.5, 12.5, 14.5), fill=color, outline=color)
        if name == "lock":
            c.create_arc(*P(5, 2, 11, 12), start=0, extent=180, style="arc", outline=color, width=lw)
            c.create_line(*P(5, 7, 5, 8), fill=color, width=lw)
            c.create_line(*P(11, 7, 11, 8), fill=color, width=lw)
        else:
            c.create_arc(*P(8, 1, 14, 11), start=0, extent=180, style="arc", outline=color, width=lw)
            c.create_line(*P(14, 6, 14, 8), fill=color, width=lw)
    elif name == "up":
        c.create_polygon(*P(8, 3.5, 13.5, 11.5, 2.5, 11.5), fill=color, outline=color)
    elif name == "down":
        c.create_polygon(*P(2.5, 4.5, 13.5, 4.5, 8, 12.5), fill=color, outline=color)
    elif name == "copy":
        c.create_rectangle(*P(2, 2, 10, 10), outline=color, width=lw)
        c.create_rectangle(*P(6, 6, 14, 14), fill=bg, outline=color, width=lw)
    elif name == "trash":
        c.create_line(*P(2, 4, 14, 4), fill=color, width=lw)
        c.create_line(*P(6, 4, 6, 2, 10, 2, 10, 4), fill=color, width=lw)
        c.create_polygon(*P(3.8, 5.5, 12.2, 5.5, 11.2, 14.5, 4.8, 14.5), fill="", outline=color, width=lw)
        c.create_line(*P(8, 7.5, 8, 12.5), fill=color, width=lw)
    elif name == "plus":
        c.create_line(*P(8, 2.5, 8, 13.5), fill=color, width=lw * 1.2)
        c.create_line(*P(2.5, 8, 13.5, 8), fill=color, width=lw * 1.2)
    elif name == "chevron":
        c.create_line(*P(3.5, 6, 8, 10.5, 12.5, 6), fill=color, width=lw)
    elif name == "dice":
        c.create_rectangle(*P(2, 2, 14, 14), outline=color, width=lw)
        for px, py in ((5, 5), (11, 11), (8, 8), (11, 5), (5, 11)):
            c.create_oval(*P(px - 1.1, py - 1.1, px + 1.1, py + 1.1), fill=color, outline=color)
    elif name == "gear":
        for i in range(8):
            a = i * math.pi / 4
            c.create_line(*P(8 + 4.2 * math.cos(a), 8 + 4.2 * math.sin(a), 8 + 7 * math.cos(a), 8 + 7 * math.sin(a)),
                          fill=color, width=lw * 1.4)
        c.create_oval(*P(3.2, 3.2, 12.8, 12.8), outline=color, width=lw * 1.2)
        c.create_oval(*P(6.2, 6.2, 9.8, 9.8), outline=color, width=lw)
    elif name == "logo":
        hexa = []
        for r in (7.6, 4.4, 2.0):
            hexa.append([v for i in range(6) for v in (8 + r * math.cos(math.radians(60 * i - 30)),
                                                       8 + r * math.sin(math.radians(60 * i - 30)))])
        c.create_polygon(*P(*hexa[0]), fill=color, outline=color)
        c.create_polygon(*P(*hexa[1]), fill=bg, outline=bg)
        c.create_polygon(*P(*hexa[2]), fill=color, outline=color)


class Tip:
    """Small hover tooltip (plain text)."""

    def __init__(self, widget, text, font, colors=None):
        self.colors = colors or DEFAULT_COLORS
        self.w, self.text, self.font, self.top, self.job = widget, text, font, None, None
        widget.bind("<Enter>", self._sched, add="+")
        widget.bind("<Leave>", self._hide, add="+")
        widget.bind("<ButtonPress>", self._hide, add="+")
        widget.bind("<Destroy>", self._hide, add="+")

    def _sched(self, e=None):
        self.job = self.w.after(450, self._show)

    def _show(self):
        self.job = None
        try:
            t = self.top = tk.Toplevel(self.w)
            t.wm_overrideredirect(True)
            t.configure(bg=self.colors["BORDER"])
            tk.Label(t, text=self.text, bg=self.colors["PANEL2"], fg=self.colors["TEXT"], font=self.font, padx=8, pady=3).pack(padx=1, pady=1)
            t.geometry(f"+{self.w.winfo_rootx()}+{self.w.winfo_rooty() + self.w.winfo_height() + 4}")
        except tk.TclError:
            self.top = None

    def _hide(self, e=None):
        if self.job:
            self.w.after_cancel(self.job)
            self.job = None
        if self.top is not None:
            try:
                self.top.destroy()
            except tk.TclError:
                pass
            self.top = None


class IconButton(tk.Canvas):
    def __init__(self, parent, icon, cmd, size=16, pad=5, bg=None, fg=None, hover=None, tip=None, font=None, colors=None):
        colors = colors or DEFAULT_COLORS
        bg = bg or colors["PANEL"]
        fg = fg or colors["TEXT"]
        hover = hover or colors["HOVER"]
        d = size + 2 * pad
        super().__init__(parent, width=d, height=d, bg=bg, highlightthickness=0, bd=0, cursor="hand2", takefocus=True)
        self.icon, self.size, self.pad, self.fg, self.bg0, self.hover = icon, size, pad, fg, bg, hover
        self._draw(bg)
        self.bind("<Button-1>", lambda e: cmd())
        self.bind("<Return>", lambda e: (cmd(), "break")[1])
        self.bind("<space>", lambda e: (cmd(), "break")[1])
        self.bind("<FocusIn>", lambda e: self._draw(hover))
        self.bind("<FocusOut>", lambda e: self._draw(bg))
        self.bind("<Enter>", lambda e: self._draw(hover))
        self.bind("<Leave>", lambda e: self._draw(self.bg0))
        if tip:
            Tip(self, tip, font or ("TkDefaultFont", 9), colors=colors)

    def _draw(self, bg):
        self.delete("all")
        self.configure(bg=bg)
        draw_icon(self, self.icon, self.pad, self.pad, self.size, self.fg, bg)

    def set_icon(self, icon, fg=None):
        self.icon, self.fg = icon, fg or self.fg
        self._draw(self.bg0)


class Slider(tk.Canvas):
    """Flat slider: rounded track, accent fill, round handle. Click/drag, arrow keys, wheel-free (so the
    panel can scroll). command(v) while moving; on_press/on_release bracket a drag."""

    def __init__(self, parent, lo, hi, value, res, command, accent, scale=1.0, bg=None, on_press=None,
                 on_release=None, colors=None):
        self.colors = colors or DEFAULT_COLORS
        bg = bg or self.colors["PANEL"]
        self.h = int(22 * scale)
        super().__init__(parent, height=self.h, bg=bg, highlightthickness=0, bd=0, cursor="hand2", takefocus=1)
        self.lo, self.hi, self.res, self.cmd, self.acc, self.k = float(lo), float(hi), float(res), command, accent, scale
        self.on_press, self.on_release = on_press, on_release
        self.value = self._snap(value)
        self.r = max(5, int(7 * scale))
        self.bind("<Configure>", lambda e: self._draw())
        self.bind("<ButtonPress-1>", self._press)
        self.bind("<B1-Motion>", lambda e: self._set_x(e.x))
        self.bind("<ButtonRelease-1>", self._release)
        self.bind("<Left>", lambda e: self.set(self.value - self.res, True))
        self.bind("<Right>", lambda e: self.set(self.value + self.res, True))
        self.bind("<FocusIn>", lambda e: self._draw())
        self.bind("<FocusOut>", lambda e: self._draw())

    def _snap(self, v):
        v = max(self.lo, min(self.hi, float(v)))
        if self.res > 0:
            v = self.lo + round((v - self.lo) / self.res) * self.res
        return round(max(self.lo, min(self.hi, v)), 6)

    def _x(self, v):
        w = max(2 * self.r + 2, self.winfo_width())
        return self.r + 1 + (w - 2 * self.r - 2) * (v - self.lo) / max(1e-9, self.hi - self.lo)

    def _draw(self):
        self.delete("all")
        w, cy = self.winfo_width(), self.h / 2
        if w < 4:
            return
        th = max(3, int(4 * self.k))
        self.create_line(self.r + 1, cy, w - self.r - 1, cy, fill=self.colors["BORDER"], width=th, capstyle="round")
        x = self._x(self.value)
        self.create_line(self.r + 1, cy, x, cy, fill=self.acc, width=th, capstyle="round")
        ring = self.acc if self.focus_get() is self else self.colors["BORDER"]
        self.create_oval(x - self.r, cy - self.r, x + self.r, cy + self.r, fill=self.colors["TEXT"], outline=ring, width=2)

    def _press(self, e):
        self.focus_set()
        if self.on_press:
            self.on_press()
        self._set_x(e.x)

    def _release(self, e):
        if self.on_release:
            self.on_release()

    def _set_x(self, x):
        w = max(2 * self.r + 3, self.winfo_width())
        v = self.lo + (x - self.r - 1) / (w - 2 * self.r - 2) * (self.hi - self.lo)
        self.set(v, True)

    def set(self, v, notify=False):
        v = self._snap(v)
        if v == self.value:
            return
        self.value = v
        self._draw()
        if notify and self.cmd:
            self.cmd(v)

    def get(self):
        return self.value


def _seed_images(state, picks):
    """Build replacements before discarding the last usable strip."""
    images = {}
    for seed in dict.fromkeys(picks):
        try:
            params = {key: state[key] for key in ("base", "accent", "roughness", "metal", "pearl",
                                                  "pearl_scale", "flake", "scale")}
            material = finish_library.generate_material(state["kind"], 64, seed=seed, **params)
            images[seed] = ImageTk.PhotoImage(material["color"].resize((84, 84)))
        except Exception:
            continue
    return images


class _PreviewRenderer:
    """Owned by one preview worker. Never holds Tk objects."""

    def __init__(self):
        self.cache = self.scene = None
        self.islands = {}

    def render(self, req):
        if "scene" in req:
            if req["scene"] is not None:
                self.scene = req["scene"]
            if self.scene is None:
                return None  # worker restarted and needs the scene again
            mesh, texture, maps = self.scene
            started = time.perf_counter()
            frame = sk.render_3d(mesh, texture, req["yaw"], req["pitch"], req["w"], req["h"],
                                 bg=(20, 21, 25), maps=maps, pearl_scale=req["pearl_scale"], cull=req["dragging"])
            return frame, (time.perf_counter() - started) * 1000.0

        if self.cache is None:
            try:
                self.cache = sk.RenderCache(disk=diskcache.default())
            except Exception:
                self.cache = sk.RenderCache()
        cache, islands = self.cache, self.islands
        messages = []
        t0 = time.time()
        size, doc, mesh, folder = req["size"], req["doc"], req["mesh"], req["folder"]
        isl = None
        if mesh is not None:
            key = (req["revision"], size)
            if key not in islands:
                if len(islands) > 2:
                    islands.clear()
                islands[key] = sk.islands_mask(mesh, size, size)
            isl = islands[key]
        view, color = req["view"], None
        if view == "color":
            img = color = sk.composite(doc, size, "color", isl, folder, cache)
            if req["wear"] > 0:
                mat = sk.composite(doc, size, "material", isl, folder, cache) if doc.get("style") == "gunsmith" else None
                flat = Image.new("RGB", img.size, (0, 0, 0))
                flat.paste(img.convert("RGB"), mask=img.getchannel("A"))
                img = sk.wear_preview(flat, req["wear"], doc, isl, mat, folder).convert("RGBA")
        elif view == "normal":
            h = sk.composite(doc, size, "height", isl, folder, cache)
            img = sk.normal_from_height(h, float(doc.get("normal_strength", 2.0)) * size / 1024.0,
                                        bool(doc.get("normal_flip_g"))).convert("RGBA")
        elif view == "slots":
            color = sk.composite(doc, size, "color", isl, folder, cache)
            flat = Image.new("RGB", color.size, (0, 0, 0))
            flat.paste(color.convert("RGB"), mask=color.getchannel("A"))
            pal = doc.get("palette", sk.DEFAULT_PALETTE)
            img = sk.slot_preview(sk.quantize_slots(flat, pal), pal).convert("RGBA")
        else:
            img = sk.composite(doc, size, view, isl, folder, cache).convert("RGBA")
        messages.append(("render", req["id"], img, isl, color, time.time() - t0, req["fast"]))
        if not req["fast"] and sk.np is not None:  # material preview for the 3D view (small, cheap)
            try:
                messages.append(("maps", req["id"], sk.surface_maps(doc, 256, folder, cache)))
            except Exception as e:
                messages.append(("status", f"3D material preview error: {e}"))
        return messages


class _PreviewClient:
    """Keep UI polling independent of IPC. Never replay a crashed render in the app."""

    def __init__(self, messages):
        self.messages = messages
        self.client = self.scene = None
        self.local = _PreviewRenderer()
        self.local_only = False

    def request(self, req):
        from kaiyou import genclient
        if self.client is None and not self.local_only and genclient.worker_mode() == "process":
            try:
                self.client = genclient.WorkerClient(hang_seconds=60)
                self.client.start()
            except Exception:
                self.close()
                self.messages.put(("status", "Preview worker unavailable. Using local previews."))
                self.local_only = True
        if self.client is None:
            return self.local.render(req)
        scene = req.get("scene")
        # Preview frames are tiny (a few ms to render); poll the pipe fast so a drag does not wait a 200 ms
        # tick per frame (the default poll used by long generation jobs).
        fast_poll = 0.002
        if scene and self.scene and all(a is b for a, b in zip(scene, self.scene)):
            result = self.client.request("skin_preview", dict(req, scene=None), poll=fast_poll)
            if result is not None:
                return result
        self.scene = None
        result = self.client.request("skin_preview", req, poll=fast_poll)
        self.scene = scene
        return result

    def close(self):
        if self.client is not None:
            self.client.stop()
            self.client = None


class SkinStudio:
    _open = None

    @classmethod
    def show(cls, root, path=None):
        if cls._open is not None and cls._open.win.winfo_exists():
            cls._open.win.deiconify()
            cls._open.win.lift()
            if path:
                cls._open.open_path(path)
            return cls._open
        cls._open = cls(root, path)
        return cls._open

    @classmethod
    def mount(cls, parent, path=None):
        """Create a studio inside the supplied hub page."""
        return cls(parent.winfo_toplevel(), path, parent=parent)

    # ------------------------------------------------------------ setup
    def __init__(self, root, path=None, *, parent=None):
        self.root = root
        self._mounted = parent is not None
        families = tkfont.families(root)
        self.ui_font = theme.pick_font(families, theme.UI_FONTS)
        self.mono_font = theme.pick_font(families, theme.MONO_FONTS, "TkFixedFont")
        self.settings = sk.load_settings() if sk.HAVE_PIL else dict(sk.SETTINGS_DEFAULTS)
        self._update_theme()
        self.q = queue.Queue()
        self.doc, self.folder = None, None
        self.hist = sk.History()
        self.pj = None  # edit journal (crash recovery), attached once the project has a folder
        self.sel = 0
        self.mesh = self.m3 = None
        self._mesh_revision = 0
        self._mesh_loading = False
        self._workshop_downloading = False
        self._workshop_models = valve_models.list_models()
        self.tex = self.islands = None
        self._tex_color = None
        self.rendered_once = False
        self.last_export = None
        self.has3d = sk.np is not None and ImageTk is not None
        self.zoom, self.pan, self._fit = 1.0, (0.0, 0.0), True
        self._imgs = {}
        self._render_job = self._save_job = self._settle_job = None
        self._poll_job = self._style_job = None
        self._req, self._req_id, self._shown_id = None, 0, 0
        self._busy = False
        self._interacting = 0
        self._ev = threading.Event()
        self._alive = True
        self._exporting = False
        self._wire_cache = (None, None)
        self._full_wire = (None, None)  # whole-UV wireframe at FULL_WIRE px, reused while panning/zooming
        self._view_moving = False
        self._view_job = self._redraw_job = None
        self._check = None
        self._drag = None
        self._guide = self._settings_win = None
        self.tab = "2d"
        self.yaw, self.pitch = 0.6, 0.25
        self._ev3, self._req3, self._last3 = threading.Event(), None, 0.0
        self._render3d_id = 0
        self._drag_scale = 1.0   # size factor of drag frames, adapts to how long a frame takes (sk.drag_scale_after)
        self._visible3d, self._retry3d = True, None
        self._tex_maps = None
        self.frame3d_count = 0
        self.last_quality = None
        if self._mounted:
            w = self.win = mount_frame(parent, self.colors["BG"])
        else:
            w = self.win = tk.Toplevel(root, bg=self.colors["BG"])
            w.title("KaiYou - Skin Studio")
            screen = (w.winfo_screenwidth(), w.winfo_screenheight())
            initial = tuple(min(self.S(size), limit) for size, limit in zip((1280, 800), screen))
            minimum = tuple(min(self.S(size), limit) for size, limit in zip((1000, 660), screen))
            w.geometry(f"{initial[0]}x{initial[1]}")
            w.minsize(*minimum)
            w.protocol("WM_DELETE_WINDOW", self.close)
            try:
                from kaiyou import winstyle
                self._style_job = w.after(50, lambda: winstyle.apply(w, self.colors["BG"], self.colors["BORDER"], self.colors["TEXT"]))
            except Exception:
                pass
        self._style()
        self._build()
        w.bind("<Destroy>", self._on_destroy, add="+")
        for key, action in (("z", self.undo), ("y", self.redo), ("s", self.save), ("d", self.duplicate)):
            uikit.accel(w, key, lambda e, run=action: (run(), "break")[1])
        uikit.accel(w, "z", lambda e: (self.redo(), "break")[1], shift=True)
        w.bind("<Delete>", lambda e: None if isinstance(e.widget, (tk.Entry, tk.Text, tk.Spinbox, ttk.Entry))
               else self.delete_layer())
        for seq in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
            w.bind(seq, self._wheel_scroll, add="+")
        threading.Thread(target=self._worker, daemon=True).start()
        if self.has3d:
            threading.Thread(target=self._worker3d, daemon=True).start()
        self._poll()
        if ImageTk is None:
            self._status(sk.PIL_HINT)
            return
        self._open_initial(path)

    def _update_theme(self):
        self.colors = theme.active()
        self.text_scale = float(self.settings["ui_scale"])
        self.k = self.text_scale * winplace.ui_scale(self.root)
        accent = self.settings["accent"]
        self.sel_bg = theme.mix(self.colors["PANEL2"], accent, 0.12)
        self.acc = accent
        for step in range(21):
            self.acc = theme.mix(accent, self.colors["TEXT"], step / 20)
            if all(theme.contrast(self.acc, surface) >= 4.5
                   for surface in (self.colors["BG"], self.colors["PANEL"], self.sel_bg)):
                break
        self.acc_hi = theme.mix(self.acc, self.colors["TEXT"], 0.16)
        self.on_acc = self.colors["BG"]

    def F(self, size=10, weight="normal", family=None):
        return (family or self.ui_font, max(9, int(round(size * self.text_scale))), weight)

    def S(self, px):
        return int(round(px * self.k))

    def _style(self):
        st = ttk.Style(self.win)
        if st.theme_use() in ("vista", "winnative", "xpnative"):
            st.theme_use("clam")
        st.map("Skin.TCombobox", fieldbackground=[("readonly", self.colors["PANEL2"])], foreground=[("readonly", self.colors["TEXT"])],
               selectbackground=[("readonly", self.colors["PANEL2"])], selectforeground=[("readonly", self.colors["TEXT"])],
               bordercolor=[("focus", self.acc)], arrowcolor=[("active", self.acc)])
        st.configure("Skin.TCombobox", fieldbackground=self.colors["PANEL2"], foreground=self.colors["TEXT"], background=self.colors["ICBG"], arrowcolor=self.colors["TEXT"],
                     bordercolor=self.colors["BORDER"], lightcolor=self.colors["PANEL2"], darkcolor=self.colors["PANEL2"], padding=(6, self.S(3)),
                     arrowsize=self.S(12))
        self.win.option_add("*TCombobox*Listbox.background", self.colors["PANEL2"])
        self.win.option_add("*TCombobox*Listbox.foreground", self.colors["TEXT"])
        self.win.option_add("*TCombobox*Listbox.selectBackground", self.colors["ACCENT_BG"])
        self.win.option_add("*TCombobox*Listbox.selectForeground", self.colors["TEXT"])
        self.win.option_add("*TCombobox*Listbox.font", self.F(10))
        st.configure("Skin.Vertical.TScrollbar", background=self.colors["ICBG"], troughcolor=self.colors["PANEL"], bordercolor=self.colors["PANEL"],
                     arrowcolor=self.colors["MUTED"], lightcolor=self.colors["ICBG"], darkcolor=self.colors["ICBG"], gripcount=0)

    def _btn(self, parent, text, cmd, accent=False, bg=None):
        base = bg or self.colors["ICBG"]
        b = tk.Button(parent, text=text, command=cmd, bg=self.acc if accent else base,
                      fg=self.on_acc if accent else self.colors["TEXT"], activeforeground=self.on_acc if accent else self.colors["TEXT"],
                      activebackground=self.acc_hi if accent else self.colors["HOVER"], bd=0, relief="flat",
                      takefocus=True, highlightthickness=2, highlightbackground=parent.cget("bg"),
                      highlightcolor=self.acc, font=self.F(10, "bold" if accent else "normal"),
                      padx=self.S(9), pady=self.S(3), cursor="hand2")
        b.bind("<Return>", lambda e: (b.invoke(), "break")[1])
        b.bind("<Enter>", lambda e: b.configure(bg=self.acc_hi if accent else self.colors["HOVER"]))
        b.bind("<Leave>", lambda e: b.configure(bg=self.acc if accent else base))
        return b

    def _combo(self, parent, labels, current, cb=None, width=18):
        c = ttk.Combobox(parent, values=labels, state="readonly", width=width, style="Skin.TCombobox",
                         font=self.F(10))
        c.set(current)
        if cb is not None:
            c.bind("<<ComboboxSelected>>", lambda e: (c.selection_clear(), cb(c.get())))
        return c

    def _icon(self, parent, icon, cmd, tip, bg=None, size=15):
        return IconButton(parent, icon, cmd, size=self.S(size), pad=self.S(5), bg=bg, tip=tip, font=self.F(9), colors=self.colors)

    def _build(self):
        w = self.win
        top = tk.Frame(w, bg=self.colors["BG"])
        top.pack(fill="x", padx=self.S(14), pady=(self.S(12), self.S(8)))
        logo = tk.Canvas(top, width=self.S(24), height=self.S(24), bg=self.colors["BG"], highlightthickness=0)
        draw_icon(logo, "logo", 0, 0, self.S(24), self.acc, self.colors["BG"])
        logo.pack(side="left")
        tk.Label(top, text="Skin Studio", bg=self.colors["BG"], fg=self.colors["TEXT"], font=self.F(15, "bold")).pack(side="left", padx=(self.S(8), 0))
        self.title_lbl = tk.Label(top, text="", bg=self.colors["BG"], fg=self.colors["MUTED"], font=self.F(10))
        self.title_lbl.pack(side="left", padx=(self.S(14), 0))
        self._btn(top, "Export", self.export, accent=True).pack(side="right")
        gear = self._icon(top, "gear", self.open_settings, "Settings", bg=self.colors["BG"], size=16)
        gear.pack(side="right", padx=(0, self.S(8)))
        for text, cmd in (("CS2 Guide", self.show_guide), ("Import OBJ", self.pick_obj), ("Save", self.save),
                          ("Open", self.pick_project), ("New", self.ask_new)):
            self._btn(top, text, cmd).pack(side="right", padx=(0, self.S(6)))

        self._build_presets()
        body = tk.PanedWindow(w, orient="horizontal", bg=self.colors["BG"], bd=0,
                              sashwidth=self.S(theme.SPACE["sm"]), sashrelief="raised")
        body.pack(fill="both", expand=True, padx=self.S(14), pady=(0, self.S(4)))

        # ---- left: layers
        left = tk.Frame(body, bg=self.colors["PANEL"], width=self.S(226))
        body.add(left, width=self.S(226), minsize=self.S(155), stretch="never")
        left.pack_propagate(False)
        hd = tk.Frame(left, bg=self.colors["PANEL"])
        hd.pack(fill="x", padx=self.S(10), pady=(self.S(10), self.S(6)))
        tk.Label(hd, text="LAYERS", bg=self.colors["PANEL"], fg=self.colors["MUTED"], font=self.F(9, "bold")).pack(side="left")
        add = tk.Frame(hd, bg=self.acc, cursor="hand2")
        add.pack(side="right")
        ai = tk.Canvas(add, width=self.S(14), height=self.S(14), bg=self.acc, highlightthickness=0)
        draw_icon(ai, "plus", 0, 0, self.S(14), self.on_acc, self.acc)
        ai.pack(side="left", padx=(self.S(8), self.S(4)), pady=self.S(4))
        al = tk.Label(add, text="Add Layer", bg=self.acc, fg=self.on_acc, font=self.F(9, "bold"))
        al.pack(side="left", padx=(0, self.S(9)))
        add.configure(takefocus=True, highlightthickness=1, highlightbackground=self.colors["PANEL"],
                      highlightcolor=self.acc)
        for wd in (add, ai, al):
            wd.bind("<Button-1>", lambda e: self._add_menu(add))
        for key in ("<Return>", "<space>"):
            add.bind(key, lambda e: (self._add_menu(add), "break")[1])
        lf = tk.Frame(left, bg=self.colors["PANEL2"], highlightthickness=1, highlightbackground=self.colors["BORDER"])
        lf.pack(fill="both", expand=True, padx=self.S(10))
        self.lcv = tk.Canvas(lf, bg=self.colors["PANEL2"], highlightthickness=1, bd=0,
                             highlightbackground=self.colors["PANEL2"], highlightcolor=self.acc, takefocus=True)
        self.lcv.pack(fill="both", expand=True)
        self.lcv.bind("<Up>", lambda e: (self.select(self.sel - 1), "break")[1])
        self.lcv.bind("<Down>", lambda e: (self.select(self.sel + 1), "break")[1])
        for seq in ("<Menu>", "<Shift-F10>"):
            self.lcv.bind(seq, self._layer_menu_from_keyboard)
        self.lrows = tk.Frame(self.lcv, bg=self.colors["PANEL2"])
        self._lwin = self.lcv.create_window(0, 0, window=self.lrows, anchor="nw")
        self.layer_menu = self._build_layer_menu()
        self.lrows.bind("<Configure>", lambda e: self.lcv.configure(scrollregion=self.lcv.bbox("all")))
        self.lcv.bind("<Configure>", lambda e: self.lcv.itemconfigure(self._lwin, width=e.width))
        row = tk.Frame(left, bg=self.colors["PANEL"])
        row.pack(fill="x", padx=self.S(8), pady=self.S(8))
        for icon, cmd, tip in (("up", lambda: self.move(-1), "Move Up"), ("down", lambda: self.move(1), "Move Down"),
                               ("eye", lambda: self.toggle("visible"), "Show / Hide"),
                               ("lock", lambda: self.toggle("locked"), "Lock / Unlock"),
                               ("copy", self.duplicate, uikit.tip("Duplicate", "d")), ("trash", self.delete_layer, "Delete")):
            self._icon(row, icon, cmd, tip).pack(side="left", padx=(0, self.S(2)))
        self.mesh_lbl = tk.Label(left, text="", bg=self.colors["PANEL"], fg=self.colors["MUTED"], font=self.F(9), anchor="w", justify="left",
                                 wraplength=self.S(204))
        self.mesh_lbl.pack(fill="x", padx=self.S(10), pady=(0, self.S(10)))

        # ---- center: canvas
        center = tk.Frame(body, bg=self.colors["PANEL"])
        body.add(center, minsize=self.S(260), stretch="always")
        tb = tk.Frame(center, bg=self.colors["PANEL"])
        tb.pack(fill="x", padx=self.S(10), pady=(self.S(8), self.S(6)))
        self.tab_btns = {}
        for key, text in (("2d", "2D Texture"), ("3d", "3D")):
            if key == "3d" and not self.has3d:
                continue
            b = self._btn(tb, text, lambda k=key: self.show_tab(k))
            b.pack(side="left", padx=(0, 2))
            self.tab_btns[key] = b
        self.view_cb = self._combo(tb, [v[0] for v in VIEWS], VIEWS[0][0], lambda v: self.schedule_render(0), 12)
        self.view_cb.pack(side="left", padx=(self.S(10), 0))
        Tip(self.view_cb, "Which map to show: base color, masks, height, normal map ...", self.F(9), colors=self.colors)
        self.uv_var = tk.BooleanVar(value=True)
        tk.Checkbutton(tb, text="UV Overlay", variable=self.uv_var, command=self.redraw, bg=self.colors["PANEL"], fg=self.colors["TEXT"],
                       selectcolor=self.colors["PANEL2"], activebackground=self.colors["PANEL"], activeforeground=self.colors["TEXT"], highlightthickness=0,
                       bd=0, font=self.F(10)).pack(side="left", padx=(self.S(10), 0))

        self.stage = tk.Frame(center, bg=self.colors["PANEL2"])
        self.stage.pack(fill="both", expand=True, padx=self.S(10))
        self.cv = tk.Canvas(self.stage, bg=self.colors["PANEL2"], highlightthickness=1, highlightbackground=self.colors["BORDER"], cursor="crosshair")
        self.cv.pack(fill="both", expand=True)
        self.cv.bind("<Configure>", lambda e: self._on_resize())
        self.cv.bind("<MouseWheel>", lambda e: self._wheel(e, 1 if e.delta > 0 else -1))
        self.cv.bind("<Button-4>", lambda e: self._wheel(e, 1))
        self.cv.bind("<Button-5>", lambda e: self._wheel(e, -1))
        for b in ("<ButtonPress-2>", "<ButtonPress-3>"):
            self.cv.bind(b, self._pan_start)
        for b in ("<B2-Motion>", "<B3-Motion>"):
            self.cv.bind(b, self._pan_move)
        self.cv.bind("<ButtonPress-1>", self._move_start)
        self.cv.bind("<B1-Motion>", self._move_drag)
        self.cv.bind("<ButtonRelease-1>", self._move_end)
        self.cv3 = tk.Canvas(self.stage, bg=self.colors["PANEL2"], highlightthickness=1, highlightbackground=self.colors["BORDER"], cursor="fleur")
        self.cv3.bind("<ButtonPress-1>", lambda e: setattr(self, "_drag3", (e.x, e.y)))
        self.cv3.bind("<B1-Motion>", self._orbit_drag)
        self.cv3.bind("<ButtonRelease-1>", lambda e: self.request_3d(force=True))
        self.cv3.bind("<Configure>", lambda e: self.request_3d(force=True))
        self.cv3.bind("<Map>", lambda e: (setattr(self, "_visible3d", True), self.request_3d(force=True)))
        self.cv3.bind("<Unmap>", lambda e: setattr(self, "_visible3d", False))

        wr = tk.Frame(center, bg=self.colors["PANEL"])
        wr.pack(fill="x", padx=self.S(10), pady=(self.S(8), 0))
        tk.Label(wr, text="Wear", bg=self.colors["PANEL"], fg=self.colors["MUTED"], font=self.F(9, "bold"), width=6, anchor="w").pack(side="left")
        self.wear_var = tk.DoubleVar(value=0.0)
        self.wear_slider = Slider(wr, 0, 1, 0, 0.01, lambda v: (self.wear_var.set(v), self.on_wear()), self.acc,
                                  self.k, self.colors["PANEL"], on_press=self._grab, on_release=self._let_go, colors=self.colors)
        self.wear_lbl = tk.Label(wr, text="", bg=self.colors["PANEL"], fg=self.colors["TEXT"], font=self.F(10), anchor="e", width=19)
        self.wear_lbl.pack(side="right")
        self.wear_slider.pack(side="left", fill="x", expand=True, padx=(0, self.S(10)))
        foot = tk.Frame(center, bg=self.colors["PANEL"])
        foot.pack(fill="x", padx=self.S(10), pady=(self.S(2), self.S(8)))
        self._btn(foot, "Fit", self.fit).pack(side="right")
        tk.Label(foot, text="Wear view is approximate. Verify in Workshop Tools.", bg=self.colors["PANEL"], fg=self.colors["MUTED"],
                 font=self.F(9), anchor="w").pack(side="left")

        # ---- right: properties (scrollable)
        right = tk.Frame(body, bg=self.colors["PANEL"], width=self.S(312))
        body.add(right, width=self.S(312), minsize=self.S(222), stretch="never")
        self.side_panes = body, left, right
        right.pack_propagate(False)
        self.pcv = tk.Canvas(right, bg=self.colors["PANEL"], highlightthickness=0, bd=0)
        sb = ttk.Scrollbar(right, orient="vertical", command=self.pcv.yview, style="Skin.Vertical.TScrollbar")
        self.pcv.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.pcv.pack(side="left", fill="both", expand=True)
        self.props = tk.Frame(self.pcv, bg=self.colors["PANEL"])
        self._pwin = self.pcv.create_window(0, 0, window=self.props, anchor="nw")
        self.props.bind("<Configure>", lambda e: self.pcv.configure(scrollregion=self.pcv.bbox("all")))
        self.pcv.bind("<Configure>", lambda e: self.pcv.itemconfigure(self._pwin, width=e.width))
        self.wrap = self.S(312) - self.S(44)

        self.status = tk.Label(w, text="", bg=self.colors["BG"], fg=self.colors["MUTED"], font=self.F(9), anchor="w")
        self.status.pack(fill="x", padx=self.S(14), pady=(self.S(2), self.S(10)))
        self.style_var = tk.StringVar(value="custom")
        self.on_wear()
        self.show_tab("2d")

    def _build_presets(self):
        bar = tk.Frame(self.win, bg=self.colors["PANEL"], highlightthickness=1, highlightbackground=self.colors["BORDER"])
        bar.pack(fill="x", padx=self.S(14), pady=(0, self.S(10)))
        groups = []
        for title, choices, current, button_text, apply in (
            ("Weapon model", self._weapon_options(), "Choose a model", "Load model", self._choose_weapon),
            ("Material", finish_library.MATERIALS, next(iter(finish_library.MATERIALS.values())), "Apply material",
             self.apply_finish),
            ("Pattern", finish_library.PATTERNS, next(iter(finish_library.PATTERNS.values())), "Add pattern",
             self.apply_finish),
        ):
            group = tk.Frame(bar, bg=self.colors["PANEL"])
            group.grid_columnconfigure(0, weight=1)
            tk.Label(group, text=title, bg=self.colors["PANEL"], fg=self.colors["TEXT"], font=self.F(10, "bold"), anchor="w").grid(
                row=0, column=0, columnspan=2, sticky="ew", pady=(0, self.S(4)))
            choice = self._combo(group, tuple(choices.values()), current, width=13)
            choice.grid(row=1, column=0, sticky="ew", padx=(0, self.S(5)))

            def apply_choice(c=choice, options=_inv(choices), action=apply, is_model=title == "Weapon model"):
                key = _inv(self._weapon_options()).get(c.get()) if is_model else options.get(c.get())
                if key is not None:
                    action(key)

            self._btn(group, button_text, apply_choice).grid(row=1, column=1)
            if title == "Weapon model":
                self.weapon_combo = choice
                self.workshop_button = self._btn(group, "Download Workshop models", self.download_workshop_models)
                self.workshop_button.grid(row=2, column=0, columnspan=2, sticky="w", pady=(self.S(5), 0))
                if self._workshop_models:
                    self.workshop_button.grid_remove()
                elif self._workshop_downloading:
                    self.workshop_button.configure(text="Downloading Workshop models…", state="disabled")
            elif title == "Material":
                self.material_combo = choice
            else:
                self.pattern_combo = choice
            groups.append(group)

        def layout(_event=None):
            width = bar.winfo_width()
            columns = 3 if width >= self.S(790) else 2 if width >= self.S(520) else 1
            for i in range(3):
                bar.grid_columnconfigure(i, weight=int(i < columns), uniform="presets" if i < columns else "")
            for i, group in enumerate(groups):
                group.grid(row=i // columns, column=i % columns, sticky="ew", padx=self.S(10), pady=self.S(7))

        bar.bind("<Configure>", layout)
        layout()

    def _weapon_options(self):
        return {**weapon_library.MODELS,
                **{f"workshop:{slug}": f"{label} (Workshop)" for slug, label in self._workshop_models.items()}}

    def _choose_weapon(self, key):
        if key.startswith("workshop:"):
            self.choose_workshop_model(key.split(":", 1)[1])
        else:
            self.choose_model(key)

    def download_workshop_models(self):
        if self._workshop_downloading:
            return
        self._workshop_downloading = True
        self.workshop_button.configure(text="Downloading Workshop models…", state="disabled")
        self._status("Downloading Valve Workshop models to this profile…")

        def work():
            last_progress = 0.0

            def progress(received, total):
                nonlocal last_progress
                now = time.monotonic()
                if now - last_progress >= .4:
                    last_progress = now
                    amount = f"{received / total:.0%}" if total else f"{received / 1_048_576:.1f} MiB"
                    self.q.put(("status", f"Downloading Valve Workshop models… {amount}"))

            try:
                self.q.put(("workshop_ready", valve_models.download(progress=progress)))
            except Exception as exc:
                self.q.put(("workshop_failed", str(exc)))

        threading.Thread(target=work, daemon=True).start()

    def _on_workshop_ready(self, models):
        self._workshop_downloading = False
        self._workshop_models = models
        self.workshop_button.configure(text="Download Workshop models", state="normal")
        if models:
            self.workshop_button.grid_remove()
        self.weapon_combo.configure(values=tuple(self._weapon_options().values()))
        if self.doc:
            self._sync_model_choice()
            slug = self.doc.get("valve_model")
            if slug in models and self.mesh is None:
                self.choose_workshop_model(slug, record=False)
        self._status(f"{len(models)} Valve Workshop model(s) available in the weapon picker.")

    def apply_finish(self, preset_id):
        if not self.doc:
            return
        folder = self.folder or sk.project_dir(self.doc["name"])
        updated = copy.deepcopy(self.doc)
        try:
            layers = finish_library.apply_preset(updated, folder, preset_id)
        except (OSError, ValueError, KeyError) as exc:
            self._status(f"Could not apply finish: {exc}")
            return
        self._before()
        self.doc, self.folder = updated, folder
        self.sel = self.doc["layers"].index(layers[0])
        self._changed(relist=True, rebuild_props=True)
        self._status(f"Added {layers[0]['name']} as editable layers. {uikit.label('z')} to undo.")

    # ------------------------------------------------------------ material generator
    def open_material_generator(self):
        """Pick a material type (chrome, candy, pearlescent, iridescent, ...), tune it, preview it on the current
        model, and add it as editable layers: base color, roughness, metal mask, pearlescent mask and height."""
        if not self.doc:
            return
        g = self._dialog("Material Generator", 460, 640)
        kinds = finish_library.GENERATOR_LABELS
        state = {"kind": next(iter(kinds))}
        state.update(finish_library.generator_defaults(state["kind"]))
        body = tk.Frame(g, bg=self.colors["BG"])
        body.pack(fill="both", expand=True, padx=self.S(14), pady=self.S(10))
        prev = tk.Label(body, bg=self.colors["PANEL2"], height=self.S(9))
        prev.pack(fill="x", pady=(0, self.S(8)))
        controls = tk.Frame(body, bg=self.colors["BG"])
        controls.pack(fill="x")
        job = [None]
        seeds_strip = tk.Frame(body, bg=self.colors["BG"])
        seeds_strip.pack(fill="x", pady=(self.S(6), 0))
        seed_thumbs = {}

        def show_seed_previews(base_seed):
            """Four random seeds rendered as thumbnails; click one to adopt it. Shows how the pattern seed changes
            the look before adding anything to the project."""
            picks = [base_seed] + [random.randint(1, 99999) for _ in range(3)]
            images = _seed_images(state, picks)
            if not images:
                self._status("Seed previews unavailable. Try again to refresh them.")
                return
            for w in seeds_strip.winfo_children():
                w.destroy()
            seed_thumbs.clear()
            seed_thumbs.update(images)
            tk.Label(seeds_strip, text="Random seeds (click to use):", bg=self.colors["BG"],
                     fg=self.colors["MUTED"], font=self.F(8)).pack(anchor="w")
            row_f = tk.Frame(seeds_strip, bg=self.colors["BG"])
            row_f.pack(fill="x")
            for sd, ph in seed_thumbs.items():
                try:
                    btn = tk.Button(row_f, image=ph, bg=self.colors["PANEL2"], bd=0, highlightthickness=1,
                                    highlightbackground=self.colors["BORDER"], cursor="hand2",
                                    command=lambda s=sd: adopt_seed(s))
                    btn.pack(side="left", padx=(0, self.S(6)))
                    tk.Label(row_f, text=str(sd), bg=self.colors["BG"], fg=self.colors["MUTED"],
                             font=self.F(7)).pack(side="left", padx=(0, self.S(6)))
                except Exception:
                    continue

        def adopt_seed(sd):
            state["seed"] = int(sd)
            try:
                seed_var.set(int(sd))
            except Exception:
                pass
            changed()

        seed_var = None

        def refresh_preview():
            job[0] = None
            if not g.winfo_exists():
                return
            try:
                params = {k: state[k] for k in ("base", "accent", "roughness", "metal", "pearl", "pearl_scale",
                                                 "flake", "scale", "seed")}
                mat = finish_library.generate_material(state["kind"], 192, **params)
                width = max(200, g.winfo_width() - self.S(28))
                if self.m3 is not None and sk.np is not None:
                    tex = sk.np.asarray(mat["color"], dtype=sk.np.float32)
                    maps = sk.np.stack([sk.np.asarray(mat[c], dtype=sk.np.float32)
                                        for c in ("roughness", "material", "pearl")], axis=2)
                    img = sk.render_3d(self.m3, tex, self.yaw, self.pitch, width, self.S(150), bg=(20, 21, 25),
                                       maps=maps, pearl_scale=mat["pearl_scale"])
                else:
                    img = mat["color"].resize((width, self.S(150)))
                ph = ImageTk.PhotoImage(img)
                self._imgs["matgen"] = ph
                prev.configure(image=ph, height=self.S(150))
            except Exception as exc:
                prev.configure(text=f"Preview failed: {exc}", fg=self.colors["MUTED"], image="")

        def changed(*_):
            if job[0] is not None:
                g.after_cancel(job[0])
            job[0] = g.after(120, refresh_preview)

        def build_controls():
            for w in controls.winfo_children():
                w.destroy()

            def row(label):
                r = tk.Frame(controls, bg=self.colors["BG"])
                r.pack(fill="x", pady=self.S(3))
                tk.Label(r, text=label, bg=self.colors["BG"], fg=self.colors["MUTED"], font=self.F(9), width=12, anchor="w").pack(side="left")
                return r

            def pick_kind(label):
                state["kind"] = _inv(kinds)[label]
                state.update(finish_library.generator_defaults(state["kind"]))
                build_controls()
                changed()
            r = row("Material")
            self._combo(r, list(kinds.values()), kinds[state["kind"]], pick_kind, 24).pack(side="left", fill="x",
                                                                                           expand=True)
            r = row("Colors")
            for key in ("base", "accent"):
                self._swatch(r, state[key], lambda col, key=key: (state.__setitem__(key, col), changed())).pack(
                    side="left", padx=(0, self.S(6)))
            tk.Label(r, text="base / accent (flakes, pearl shift, bands)", bg=self.colors["BG"], fg=self.colors["MUTED"],
                     font=self.F(8)).pack(side="left")
            for key, label, lo, hi, res in (("roughness", "Roughness", 0, 255, 1), ("metal", "Metal", 0, 255, 1),
                                            ("pearl", "Pearl mask", 0, 255, 1), ("pearl_scale", "Pearl scale", 0, 6, 0.05),
                                            ("flake", "Flakes", 0, 1, 0.01), ("scale", "Pattern scale", 0.25, 4, 0.05)):
                r = row(label)
                Slider(r, lo, hi, float(state[key]), res,
                       lambda v, key=key, res=res: (state.__setitem__(key, v if res < 1 else int(v)), changed()),
                       self.acc, self.k, self.colors["BG"], colors=self.colors).pack(side="left", fill="x", expand=True)
            r = row("Seed")
            nonlocal seed_var
            seed_var = tk.IntVar(g, value=int(state["seed"]))
            seed_lbl = tk.Label(r, text=str(state["seed"]), bg=self.colors["BG"], fg=self.colors["TEXT"], font=self.F(10), width=6, anchor="w")
            seed_lbl.pack(side="left")

            def set_seed(v):
                state["seed"] = int(float(v))
                seed_lbl.configure(text=str(state["seed"]))
                changed()

            Slider(r, 1, 99999, float(state["seed"]), 1,
                   lambda v: (seed_var.set(int(v)), set_seed(v)),
                   self.acc, self.k, self.colors["BG"], colors=self.colors).pack(side="left", fill="x", expand=True)

            def reseed():
                sd = random.randint(1, 99999)
                seed_var.set(sd)
                set_seed(sd)
                show_seed_previews(sd)
            self._btn(r, "Randomize", reseed).pack(side="left")
            show_seed_previews(int(state["seed"]))

        def apply():
            folder = self.folder or sk.project_dir(self.doc["name"])
            updated = copy.deepcopy(self.doc)
            params = {k: state[k] for k in ("base", "accent", "roughness", "metal", "pearl", "pearl_scale",
                                             "flake", "scale", "seed")}
            try:
                layers = finish_library.apply_generated(updated, folder, state["kind"], **params)
            except (OSError, ValueError, KeyError) as exc:
                self._status(f"Could not generate material: {exc}")
                return
            self._before()
            self.doc, self.folder = updated, folder
            self.sel = self.doc["layers"].index(layers[0]) if layers else 0
            self._changed(relist=True, rebuild_props=True)
            self._status(f"Added {kinds[state['kind']]} as {len(layers)} editable layer(s). {uikit.label('z')} to undo.")
            g.destroy()

        build_controls()
        foot = tk.Frame(g, bg=self.colors["BG"])
        foot.pack(fill="x", side="bottom", padx=self.S(14), pady=self.S(10))
        uikit.pack_buttons(self._btn(foot, "Add to Project", apply, accent=True),
                           self._btn(foot, "Cancel", g.destroy), gap=self.S(theme.SPACE["sm"]))
        tk.Label(foot, text="Adds layers you can still edit, mask or delete.", bg=self.colors["BG"], fg=self.colors["MUTED"],
                 font=self.F(8)).pack(side="left")
        g.after(60, refresh_preview)
        self._matgen = g
        return g

    # ------------------------------------------------------------ document
    def _free_name(self, base):
        n = sk.safe_name(base)
        names = {p[0] for p in sk.list_projects()}
        cand, i = n, 1
        while cand in names:
            i += 1
            cand = f"{n}_{i}"
        return cand

    def _open_initial(self, path):
        if path:
            self.open_path(path)
            if self.doc:
                return
        recent = sorted(sk.list_projects(), key=lambda p: -p[2])
        if recent:
            self.open_project(recent[0][1])
        if not self.doc:
            doc = sk.new_doc(self._free_name("my_skin"), self.settings["default_size"])
            doc["padding"] = self.settings["padding"]
            doc["builtin_model"] = "rifle"
            self._set_doc(doc, None)
            if self.has3d:
                self.show_tab("3d")

    def open_path(self, path):
        """Project folder / project.json / weapon .obj / an image to import (from /skinstudio <file>)."""
        p = str(path).strip().strip('"')
        ext = os.path.splitext(p)[1].lower()
        if ext == ".obj" and os.path.isfile(p):
            if not self.doc:
                doc = sk.new_doc(self._free_name("my_skin"), self.settings["default_size"])
                doc["padding"] = self.settings["padding"]
                self._set_doc(doc, None)
            self.load_obj(p)
        elif ext in IMAGE_EXT and os.path.isfile(p):
            if not self.doc:
                self._open_initial(None)
            self.import_image(p)
        else:
            self.open_project(p)

    def _set_doc(self, doc, folder):
        self.doc, self.folder = doc, folder
        self._tex_color = None
        self.hist = sk.History()
        self._pj_attach()
        self.sel = 0
        self.last_export = None
        self.style_var.set(doc.get("style", "custom"))
        self._restore_model()
        self._refresh_all()
        self._fit = True
        self._on_resize()
        self.schedule_render(0)

    def new_project(self, name, size=None):
        name = sk.safe_name(name)
        if os.path.isfile(os.path.join(sk.project_dir(name), "project.json")):
            return self.open_project(sk.project_dir(name))
        doc = sk.new_doc(name, int(size or self.settings["default_size"]))
        doc["padding"] = self.settings["padding"]
        doc["builtin_model"] = "rifle"
        folder = sk.save_project(doc)
        self._set_doc(doc, folder)
        self._status(f"New project {name} ({doc['size']} x {doc['size']}) in {folder}")

    def open_project(self, path):
        try:
            doc, folder = sk.load_project(path)
        except Exception as e:
            self._status(f"Could not open {path}: {e}")
            return
        try:
            note = self._offer_recovery(doc, folder)
        except OSError as exc:
            self._status(f"Could not reset recovery history. Close other project windows and retry. {exc}")
            return
        if note is not None:
            doc = note[0]
        self._set_doc(doc, folder)
        if note is not None:
            self._pj_save(force=True)  # the recovered state becomes the new snapshot; the journal is compacted
            self._status(note[1])
        else:
            self._status(f"Opened {doc['name']} ({folder})")

    # ------------------------------------------------------------ crash recovery (edit journal)
    def _ask_recover(self, found):
        """Yes/no question; a method of its own so tests can answer it without a dialog."""
        return messagebox.askyesno(
            "Recover edits",
            f"Skin Studio found {found} edit(s) that were not saved. It may have closed unexpectedly.\n\n"
            "Recover them?", parent=self.win.winfo_toplevel())

    def _offer_recovery(self, doc, folder):
        """-> (recovered_doc, message) when the user recovers journaled edits, else None. A declined or empty
        journal is discarded so the question is asked once."""
        try:
            rec = sk.recover_project(folder)
        except Exception:
            rec = None
        if not rec:
            return None
        new, info = rec
        if info["applied"] and self._ask_recover(info["found"]):
            msg = f"Recovered {info['applied']} of {info['found']} unsaved edit(s) in {new.get('name', 'project')}."
            skip = sk.describe_skipped(info["skipped"])
            return new, (msg + " " + skip).strip()
        from kaiyou import editlog
        if not editlog.Journal(sk.journal_path(folder)).compact():
            raise OSError("The journal is locked or the folder is not writable.")
        return None

    def _pj_attach(self):
        if self.pj is not None:
            try:
                self.pj.close()
            except Exception:
                pass
            self.pj = None
        if self.doc and self.folder and os.path.isdir(self.folder):
            try:
                self.pj = sk.ProjectJournal(self.folder, self.doc)
            except Exception:
                self.pj = None

    def _pj_record(self):
        if self.pj is None and self.doc and self.folder and os.path.isdir(self.folder):
            self._pj_attach()  # the project got its folder after it was opened (first save)
        if self.pj is not None and self.doc:
            try:
                self.pj.record(self.doc)
            except Exception:
                pass

    def _pj_save(self, force=False):
        """Write the snapshot (project.json), then compact the journal. Used by Save, autosave and close."""
        had = self.folder
        self.folder = sk.save_project(self.doc, self.folder)
        if self.pj is None or had != self.folder:
            self._pj_attach()
        if self.pj is not None:
            try:
                self.pj.saved(self.doc)
            except Exception:
                pass

    def ask_new(self):
        name = simpledialog.askstring("New Skin", "Project name:", parent=self.win.winfo_toplevel(),
                                      initialvalue=self._free_name("my_skin"))
        if name:
            self.new_project(name)

    def pick_project(self):
        os.makedirs(sk.skins_dir(), exist_ok=True)
        p = filedialog.askopenfilename(parent=self.win.winfo_toplevel(), title="Open Skin Project", initialdir=sk.skins_dir(),
                                       filetypes=[("Skin project", "project.json"), ("All files", "*.*")])
        if p:
            self.open_project(p)

    def save(self):
        if not self.doc:
            return
        self._pj_save()
        self._status(f"Saved {self.doc['name']} to {self.folder}")

    def _changed(self, render=True, rebuild_props=False, relist=False):
        self._pj_record()
        if relist:
            self._refresh_list()
        if rebuild_props:
            self._refresh_props()
        if render:
            self.schedule_render()
        if self._save_job:
            self.win.after_cancel(self._save_job)
            self._save_job = None
        delay = float(self.settings.get("autosave_s", 1.5))
        if delay > 0:
            self._save_job = self.win.after(int(delay * 1000), self._autosave)

    def _autosave(self):
        self._save_job = None
        if self.doc:
            try:
                self._pj_save()
            except Exception as e:
                if self.status.winfo_exists():
                    self._status(f"Auto-save failed: {e}")

    def _before(self, key=None):
        self.hist.push(self.doc, key)

    def undo(self):
        self._restore(self.hist.undo(self.doc), "Undo")

    def redo(self):
        self._restore(self.hist.redo(self.doc), "Redo")

    def _restore(self, state, what):
        if state is None:
            self._status(f"Nothing to {what.lower()}")
            return
        sel_id = self.layer()["id"] if self.layer() else None
        model_changed = self._model_source(self.doc) != self._model_source(state)
        self.doc = state
        ids = [l["id"] for l in self.doc["layers"]]
        self.sel = ids.index(sel_id) if sel_id in ids else min(self.sel, max(0, len(ids) - 1))
        self.style_var.set(self.doc.get("style", "custom"))
        if model_changed:
            self._restore_model()
        self._refresh_all()
        self._changed()
        self._status(what)

    # ------------------------------------------------------------ layers
    def layer(self):
        ls = self.doc["layers"] if self.doc else []
        return ls[self.sel] if 0 <= self.sel < len(ls) else None

    def _insert(self, layer):
        self._before()
        self.doc["layers"].insert(self.sel if self.layer() else 0, layer)
        self.sel = self.doc["layers"].index(layer)
        self._changed(relist=True, rebuild_props=True)
        return layer

    def add_layer(self, kind, pattern=None, **params):
        if kind == "pattern":
            pattern = pattern or params.get("pattern") or "camo"
            params["pattern"] = pattern
            params.setdefault("colors", list(sk.PATTERN_COLORS.get(pattern, sk.PATTERN_COLORS["camo"])))
            params.setdefault("transparent", pattern == "splatter")
            params.setdefault("seed", random.randint(1, 9999))
        layer = sk.new_layer(kind, params=params)
        if kind == "pattern":
            layer["name"] = PATTERN_LABELS.get(pattern, pattern.title())
        elif kind == "gradient":
            layer["name"] = "Radial Gradient" if params.get("kind") == "radial" else "Linear Gradient"
        return self._insert(layer)

    def import_image(self, path):
        if not self.folder:
            self.folder = sk.save_project(self.doc)
        try:
            layer = sk.import_image(self.doc, self.folder, path)
        except Exception as e:
            self._status(f"Could not import {os.path.basename(path)}: {e}")
            return None
        self._insert(layer)
        self._status("Image imported. Use your own art only: Valve requires that you own the rights to it.")
        return layer

    def add_image(self):
        p = filedialog.askopenfilename(parent=self.win.winfo_toplevel(), title="Import Your Own Art",
                                       filetypes=[("Images", " ".join("*" + e for e in sorted(IMAGE_EXT))),
                                                  ("All files", "*.*")])
        if p:
            self.import_image(p)

    def _add_menu(self, anchor):
        opts = dict(tearoff=0, bg=self.colors["PANEL2"], fg=self.colors["TEXT"], activebackground=self.colors["ACCENT_BG"], activeforeground=self.colors["TEXT"], bd=0, font=self.F(10))
        m = tk.Menu(self.win, **opts)
        m.add_command(label="Solid Fill", command=lambda: self.add_layer("solid"))
        m.add_command(label="Linear Gradient", command=lambda: self.add_layer("gradient", kind="linear"))
        m.add_command(label="Radial Gradient", command=lambda: self.add_layer("gradient", kind="radial"))
        pm = tk.Menu(m, **opts)
        for k in sk.PATTERNS:
            pm.add_command(label=PATTERN_LABELS.get(k, k), command=lambda kk=k: self.add_layer("pattern", pattern=kk))
        m.add_cascade(label="Pattern", menu=pm)
        m.add_command(label="Image (Your Own Art)...", command=self.add_image)
        m.add_command(label="Text", command=lambda: self.add_layer("text"))
        try:
            m.tk_popup(anchor.winfo_rootx(), anchor.winfo_rooty() + anchor.winfo_height())
        finally:
            m.grab_release()

    def select(self, i):
        if self.doc and 0 <= i < len(self.doc["layers"]) and i != self.sel:
            self.sel = i
            self._refresh_list()
            self._refresh_props()

    def move(self, d):
        ls = self.doc["layers"]
        j = self.sel + d
        if self.layer() and 0 <= j < len(ls):
            self._before()
            ls[self.sel], ls[j] = ls[j], ls[self.sel]
            self.sel = j
            self._changed(relist=True)

    def toggle(self, key, index=None):
        if index is not None:
            self.sel = index
        l = self.layer()
        if l:
            self._before()
            l[key] = not l.get(key, key == "visible")
            self._changed(render=key == "visible", relist=True, rebuild_props=True)

    def duplicate(self):
        l = self.layer()
        if l:
            self._before()
            c = copy.deepcopy(l)
            c["id"] = sk._new_id()
            c["name"] = (l["name"] + " Copy")[:32]
            self.doc["layers"].insert(self.sel, c)
            self._changed(relist=True, rebuild_props=True)

    def delete_layer(self):
        l = self.layer()
        if not l:
            return
        if l.get("locked"):
            self._status("This layer is locked. Unlock it first.")
            return
        self._before()
        self.doc["layers"].pop(self.sel)
        self.sel = max(0, min(self.sel, len(self.doc["layers"]) - 1))
        self._changed(relist=True, rebuild_props=True)

    def set_prop(self, path, value, rebuild=False):
        l = self.layer()
        if not l:
            return
        if l.get("locked") and path not in ("visible", "locked"):
            self._status("This layer is locked.")
            return
        try:
            if _get(l, path) == value:
                return
        except Exception:
            pass
        self._before((l["id"], path))
        _set(l, path, value)
        self._changed(relist=path in ("name", "target"), rebuild_props=rebuild)

    def set_mask(self, kind):
        if kind in ("uv", "uv_invert") and self.mesh is None:
            self._status("Load the weapon OBJ first: the UV-island mask comes from its UV layout.")
        self.set_prop("mask.type", kind, rebuild=True)

    def set_doc(self, path, value, rebuild=False, render=True):
        if _get(self.doc, path) == value:
            return
        self._before(("doc", path))
        _set(self.doc, path, value)
        self._changed(render=render, rebuild_props=rebuild)
        self._update_title()

    def on_style(self):
        self.set_doc("style", self.style_var.get(), rebuild=True)

    # ------------------------------------------------------------ UV / mesh
    @staticmethod
    def _model_source(doc):
        return doc.get("obj_path") or "", doc.get("builtin_model") or "", doc.get("valve_model") or ""

    def _sync_model_choice(self):
        path, slug, valve_slug = self._model_source(self.doc)
        if path:
            label = "Imported OBJ"
        elif valve_slug:
            label = f"{self._workshop_models.get(valve_slug, valve_slug)} (Workshop)"
        else:
            label = weapon_library.MODELS.get(slug, "Choose a model")
        self.weapon_combo.set(label)

    def _restore_model(self):
        self._mesh_revision += 1
        self._mesh_loading = False
        self.mesh = self.m3 = None
        self.cv3.delete("all")
        self._wire_cache = (None, None)
        self._full_wire = (None, None)
        self._sync_model_choice()
        path, slug, valve_slug = self._model_source(self.doc)
        if path and os.path.isfile(path):
            self.load_obj(path, record=False)
        elif path:
            self.mesh_lbl.configure(text="The imported OBJ is missing. Reimport it or choose a model.", fg=self.colors["MUTED"])
        elif valve_slug in self._workshop_models:
            self.choose_workshop_model(valve_slug, record=False)
        elif valve_slug:
            self.mesh_lbl.configure(text="Download the Workshop models to restore this project's weapon.", fg=self.colors["MUTED"])
        elif slug in weapon_library.MODELS:
            self.choose_model(slug, record=False)
        else:
            self.mesh_lbl.configure(text="Choose a model or import your own OBJ.", fg=self.colors["MUTED"])

    def choose_model(self, slug, record=True):
        if not self.doc:
            return
        try:
            mesh = weapon_library.build(slug)
            m3 = sk.prepare_mesh3d(mesh) if self.has3d else None
        except (KeyError, ValueError) as exc:
            self._status(f"Could not load model: {exc}")
            return
        self._mesh_revision += 1
        self._mesh_loading = False
        self._on_mesh(None, mesh, m3, record, slug=slug)
        if record and self.has3d:
            self.show_tab("3d")

    def _obj_recent(self):
        """Recently opened knife / glove OBJs for this profile (most recent first), so re-loading is one click."""
        try:
            recent = list(sk.load_settings().get("recent_objs", []))
        except Exception:
            recent = []
        return [p for p in recent if isinstance(p, str)]

    def _remember_obj(self, path):
        try:
            recent = [path] + [p for p in self._obj_recent() if p != path]
            s = sk.load_settings()
            s["recent_objs"] = recent[:8]
            sk.save_settings(s)
        except Exception:
            pass

    def pick_obj(self):
        """Load a knife or glove OBJ (or a gun model): offers recent files first, then a file picker."""
        recent = self._obj_recent()
        if recent:
            menu = tk.Menu(self.win, tearoff=False, bg=self.colors["PANEL2"], fg=self.colors["TEXT"])
            for p in recent:
                menu.add_command(label=os.path.basename(p), command=lambda path=p: self.load_obj(path))
            menu.add_separator()
            menu.add_command(label="Choose another OBJ…", command=self._pick_obj_file)
            try:
                menu.tk_popup(self.win.winfo_pointerx(), self.win.winfo_pointery())
            finally:
                menu.grab_release()
        else:
            self._pick_obj_file()

    def _pick_obj_file(self):
        p = filedialog.askopenfilename(parent=self.win.winfo_toplevel(),
                                       title="Knife, glove or weapon OBJ (any Wavefront OBJ)",
                                       filetypes=[("Wavefront OBJ", "*.obj"), ("All files", "*.*")])
        if p:
            self.load_obj(p)

    def load_obj(self, path, record=True):
        self._remember_obj(path)
        self._load_mesh(os.path.basename(path), lambda: sk.parse_obj(path), record, path=path)

    def choose_workshop_model(self, slug, record=True):
        label = self._workshop_models.get(slug)
        if self.doc and label:
            self._load_mesh(label, lambda: valve_models.build(slug), record, valve_slug=slug)
            if record and self.has3d:
                self.show_tab("3d")

    def _load_mesh(self, label, build, record, *, path=None, valve_slug=""):
        self._mesh_revision += 1
        revision = self._mesh_revision
        if not self._mesh_loading:
            self._mesh_previous = self.mesh, self.m3
        previous = self._mesh_previous
        self._mesh_loading = True
        self.mesh = self.m3 = None
        self._status(f"Loading {label}…")

        def work():
            try:
                mesh = build()
                m3 = sk.prepare_mesh3d(mesh) if self.has3d else None
                self.q.put(("mesh", revision, path, mesh, m3, record, "", valve_slug))
            except Exception as e:
                self.q.put(("mesh_error", revision, previous, f"Could not load {label}: {e}"))
        threading.Thread(target=work, daemon=True).start()

    def _on_mesh(self, path, mesh, m3, record, slug="", valve_slug=""):
        self.mesh, self.m3 = mesh, m3
        if record and self._model_source(self.doc) != (path or "", slug, valve_slug):
            self._before()
            self.doc["obj_path"] = path or ""
            if slug:
                self.doc["builtin_model"] = slug
            else:
                self.doc.pop("builtin_model", None)
            if valve_slug:
                self.doc["valve_model"] = valve_slug
            else:
                self.doc.pop("valve_model", None)
            self._changed(render=False)
        self._sync_model_choice()
        n_uv = sum(1 for t in mesh["tris"] if t[3] >= 0)
        if mesh["tris"] and n_uv == 0:
            self.mesh_lbl.configure(text=f"{mesh['name']}\n{len(mesh['tris']):,} triangles - NO UVs",
                                    fg=self.colors["DANGER_FG"] if "DANGER_FG" in self.colors else self.colors["TEXT"])
            self._status(f"{mesh['name']} has no UV coordinates, so the texture cannot show on it. "
                         "Pick a mesh exported with UVs (the CS2 model files include them).")
        else:
            self.mesh_lbl.configure(text=f"Weapon: {mesh['name']}\n{len(mesh['tris']):,} triangles, {n_uv:,} with UVs",
                                    fg=self.colors["TEXT"])
            self._status(f"Loaded {mesh['name']}.")
        self._wire_cache = (None, None)
        self._full_wire = (None, None)
        self.schedule_render(0)
        self.request_3d(force=True)

    # ------------------------------------------------------------ layer list
    def _refresh_list(self):
        for c in self.lrows.winfo_children():
            c.destroy()
        for i, l in enumerate(self.doc["layers"]):
            sel = i == self.sel
            bg = self.sel_bg if sel else self.colors["PANEL2"]
            r = tk.Frame(self.lrows, bg=bg, cursor="hand2")
            r.pack(fill="x")
            tk.Frame(r, bg=self.acc if sel else bg, width=self.S(3)).pack(side="left", fill="y")
            vis = l.get("visible", True)
            eye = IconButton(r, "eye" if vis else "eye_off", lambda i=i: self.toggle("visible", i), size=self.S(14),
                             pad=self.S(6), bg=bg, fg=self.colors["TEXT"] if vis else self.colors["MUTED"], hover=self.colors["HOVER"],
                             tip="Show / Hide", font=self.F(9), colors=self.colors)
            eye.pack(side="left")
            name = tk.Label(r, text=l["name"], bg=bg, fg=self.colors["TEXT"] if vis else self.colors["MUTED"], font=self.F(10, "bold" if sel else "normal"),
                            anchor="w")
            name.pack(side="left", fill="x", expand=True, padx=(self.S(2), 0), pady=self.S(4))
            if l.get("locked"):
                IconButton(r, "lock", lambda i=i: self.toggle("locked", i), size=self.S(12), pad=self.S(6), bg=bg,
                           fg=self.colors["MUTED"], hover=self.colors["HOVER"], tip="Unlock", font=self.F(9), colors=self.colors).pack(side="right")
            tag = TARGET_TAGS.get(l.get("target", "color"))
            if tag:
                tk.Label(r, text=tag, bg=bg, fg=self.acc, font=self.F(8, "bold")).pack(side="right", padx=self.S(4))
            for wd in (r, name):
                wd.bind("<Button-1>", lambda e, i=i: (self.lcv.focus_set(), self.select(i)))
                uikit.bind_context(wd, lambda e, i=i: self._layer_menu(e, i))
        self._update_title()

    def _build_layer_menu(self):
        menu = tk.Menu(self.lcv, tearoff=False, bg=self.colors["PANEL2"], fg=self.colors["TEXT"])
        menu.add_command(label="Move Up", command=lambda: self.move(-1))
        menu.add_command(label="Move Down", command=lambda: self.move(1))
        menu.add_command(label="Show / Hide", command=lambda: self.toggle("visible"))
        menu.add_command(label="Lock / Unlock", command=lambda: self.toggle("locked"))
        menu.add_separator()
        menu.add_command(label="Duplicate", accelerator=uikit.label("d"), command=self.duplicate)
        menu.add_command(label="Delete", accelerator="Delete", command=self.delete_layer)
        return menu

    def _layer_menu(self, event, index):
        self.lcv.focus_set()
        self.select(index)
        return self._popup_layer_menu(event.x_root, event.y_root)

    def _layer_menu_from_keyboard(self, event):
        if self.layer():
            return self._popup_layer_menu(self.lcv.winfo_rootx(), self.lcv.winfo_rooty())

    def _popup_layer_menu(self, x, y):
        try:
            self.layer_menu.tk_popup(x, y)
        finally:
            self.layer_menu.grab_release()
        return "break"

    def _update_title(self):
        if self.doc:
            self.title_lbl.configure(text=f"{self.doc['name']}   {self.doc['size']} px   "
                                          f"{sk.STYLES.get(self.doc.get('style'), '')}")

    def _refresh_all(self):
        self._refresh_list()
        self._refresh_props()

    # ------------------------------------------------------------ properties panel
    def _section(self, title):
        tk.Label(self.props, text=title, bg=self.colors["PANEL"], fg=self.colors["MUTED"], font=self.F(9, "bold"), anchor="w").pack(
            fill="x", padx=self.S(14), pady=(self.S(14), self.S(4)))

    def _row(self, label):
        f = tk.Frame(self.props, bg=self.colors["PANEL"])
        f.pack(fill="x", padx=self.S(14), pady=self.S(3))
        tk.Label(f, text=label, bg=self.colors["PANEL"], fg=self.colors["MUTED"], font=self.F(9), width=10, anchor="w").pack(side="left")
        return f

    def _note(self, text, color=None):
        tk.Label(self.props, text=text, bg=self.colors["PANEL"], fg=color or self.colors["MUTED"], font=self.F(9), wraplength=self.wrap, justify="left",
                 anchor="w").pack(fill="x", padx=self.S(14), pady=(self.S(2), self.S(2)))

    def _grab(self):
        self._interacting += 1

    def _let_go(self):
        self._interacting = max(0, self._interacting - 1)
        self.schedule_render(0)

    def _slider(self, label, value, lo, hi, cb, res=0.01, fmt="{:.2f}"):
        f = self._row(label)
        val = tk.Label(f, text=fmt.format(value), bg=self.colors["PANEL"], fg=self.colors["TEXT"], font=self.F(9, family=self.mono_font), width=7, anchor="e")
        val.pack(side="right")

        def on(v):
            val.configure(text=fmt.format(v))
            cb(v)
        s = Slider(f, lo, hi, value, res, on, self.acc, self.k, self.colors["PANEL"], on_press=self._grab, on_release=self._let_go, colors=self.colors)
        s.pack(side="left", fill="x", expand=True, padx=(0, self.S(6)))
        return s

    def _swatch(self, parent, color, cb):
        s = tk.Frame(parent, bg=color, width=self.S(26), height=self.S(20), cursor="hand2",
                     highlightthickness=1, highlightbackground=self.colors["BORDER"])

        def pick(e=None):
            c = colorchooser.askcolor(color=s.cget("bg"), parent=self.win.winfo_toplevel())
            if c and c[1]:
                s.configure(bg=c[1])
                cb(c[1])
        s.bind("<Button-1>", pick)
        return s

    def _entry(self, parent, value, cb):
        e = tk.Entry(parent, bg=self.colors["PANEL2"], fg=self.colors["TEXT"], insertbackground=self.acc, relief="flat", highlightthickness=1,
                     highlightbackground=self.colors["BORDER"], highlightcolor=self.acc, font=self.F(10))
        e.insert(0, value)
        e.bind("<KeyRelease>", lambda ev: cb(e.get()))
        return e

    def _refresh_props(self):
        for c in self.props.winfo_children():
            c.destroy()
        l = self.layer()
        if l:
            self._layer_props(l)
        self._finish_props()
        self.pcv.yview_moveto(0)

    def _layer_props(self, l):
        kinds = {"solid": "Solid Fill", "gradient": "Gradient", "pattern": "Pattern", "image": "Image", "text": "Text"}
        self._section(f"LAYER   {kinds.get(l['type'], l['type']).upper()}")
        if l.get("locked"):
            self._note("This layer is locked. Unlock it to edit.", self.acc)
            return
        r = self._row("Name")
        self._entry(r, l["name"], lambda v: self.set_prop("name", v[:32] or "Layer")).pack(
            side="left", fill="x", expand=True, ipady=self.S(3))
        r = self._row("Affects")
        self._combo(r, list(TARGET_LABELS.values()), TARGET_LABELS.get(l.get("target", "color")),
                    lambda v: self.set_prop("target", _inv(TARGET_LABELS)[v]), 22).pack(side="left", fill="x", expand=True)
        r = self._row("Blend")
        self._combo(r, list(BLEND_LABELS.values()), BLEND_LABELS.get(l.get("blend", "normal")),
                    lambda v: self.set_prop("blend", _inv(BLEND_LABELS)[v]), 12).pack(side="left")
        self._slider("Opacity", float(l.get("opacity", 1.0)), 0, 1, lambda v: self.set_prop("opacity", v), 0.01, "{:.0%}")
        p, t = l["params"], l["type"]
        if t == "solid":
            r = self._row("Color")
            self._swatch(r, p.get("color", "#808080"), lambda c: self.set_prop("params.color", c)).pack(side="left")
        elif t == "gradient":
            r = self._row("Type")
            self._combo(r, ["Linear", "Radial"], p.get("kind", "linear").title(),
                        lambda v: self.set_prop("params.kind", v.lower()), 10).pack(side="left")
            r = self._row("Colors")
            self._swatch(r, p.get("c1"), lambda c: self.set_prop("params.c1", c)).pack(side="left", padx=(0, self.S(6)))
            self._swatch(r, p.get("c2"), lambda c: self.set_prop("params.c2", c)).pack(side="left")
            self._slider("Angle", float(p.get("angle", 0.0)), -180, 180, lambda v: self.set_prop("params.angle", v),
                         1, "{:.0f} deg")
        elif t == "pattern":
            r = self._row("Pattern")
            self._combo(r, [PATTERN_LABELS[k] for k in sk.PATTERNS], PATTERN_LABELS.get(p.get("pattern", "camo")),
                        lambda v: self._set_pattern(_inv(PATTERN_LABELS)[v]), 18).pack(side="left")
            r = self._row("Seed")
            sv = tk.Spinbox(r, from_=0, to=999999, width=8, bg=self.colors["PANEL2"], fg=self.colors["TEXT"], buttonbackground=self.colors["ICBG"], relief="flat",
                            insertbackground=self.acc, highlightthickness=1, highlightbackground=self.colors["BORDER"],
                            font=self.F(10))
            sv.delete(0, "end")
            sv.insert(0, str(p.get("seed", 1)))
            sv.configure(command=lambda: self._seed_from(sv))
            sv.bind("<KeyRelease>", lambda ev: self._seed_from(sv))
            sv.pack(side="left", ipady=self.S(2))
            self._icon(r, "dice", lambda: self._dice(sv), "Random Seed").pack(side="left", padx=self.S(6))
            self._slider("Size", float(p.get("scale", 1.0)), 0.2, 4.0, lambda v: self.set_prop("params.scale", v),
                         0.05, "{:.2f}x")
            r = self._row("Colors")
            for i, c in enumerate(p.get("colors", [])):
                self._swatch(r, c, lambda col, i=i: self.set_prop(f"params.colors.{i}", col)).pack(
                    side="left", padx=(0, self.S(5)))
            if p.get("pattern") == "splatter":
                v = tk.BooleanVar(value=bool(p.get("transparent")))
                tk.Checkbutton(self.props, text="Transparent Background", variable=v,
                               command=lambda: self.set_prop("params.transparent", v.get()), bg=self.colors["PANEL"], fg=self.colors["TEXT"],
                               selectcolor=self.colors["PANEL2"], activebackground=self.colors["PANEL"], activeforeground=self.colors["TEXT"], highlightthickness=0,
                               bd=0, font=self.F(10)).pack(anchor="w", padx=self.S(14))
        elif t == "image":
            r = self._row("Fit")
            self._combo(r, list(FIT_LABELS.values()), FIT_LABELS.get(p.get("fit", "stretch")),
                        lambda v: self.set_prop("params.fit", _inv(FIT_LABELS)[v]), 18).pack(side="left")
            self._note("Stretch fills the whole texture: use it for art painted on the weapon's UV template.")
        elif t == "text":
            r = self._row("Text")
            self._entry(r, p.get("text", ""), lambda v: self.set_prop("params.text", v)).pack(
                side="left", fill="x", expand=True, ipady=self.S(3))
            r = self._row("Color")
            self._swatch(r, p.get("color", "#ffffff"), lambda c: self.set_prop("params.color", c)).pack(side="left")
            self._btn(r, os.path.basename(p["font"])[:18] if p.get("font") else "Choose Font",
                      self._pick_font).pack(side="left", padx=self.S(8))
            self._slider("Size", float(p.get("size", 0.08)), 0.01, 0.5, lambda v: self.set_prop("params.size", v),
                         0.005, "{:.3f}")
        tr = l["transform"]
        self._section("TRANSFORM")
        self._slider("Offset X", float(tr.get("x", 0)), -1, 1, lambda v: self.set_prop("transform.x", v), 0.005, "{:+.3f}")
        self._slider("Offset Y", float(tr.get("y", 0)), -1, 1, lambda v: self.set_prop("transform.y", v), 0.005, "{:+.3f}")
        self._slider("Scale", float(tr.get("scale", 1)), 0.1, 4, lambda v: self.set_prop("transform.scale", v), 0.01,
                     "{:.2f}x")
        self._slider("Rotation", float(tr.get("rot", 0)), -180, 180, lambda v: self.set_prop("transform.rot", v), 1,
                     "{:.0f} deg")
        m = l.get("mask") or {}
        self._section("MASK")
        r = self._row("Clip To")
        self._combo(r, list(MASK_LABELS.values()), MASK_LABELS.get(m.get("type", "none")),
                    lambda v: self.set_mask(_inv(MASK_LABELS)[v]), 20).pack(side="left")
        if m.get("type") == "rect":
            rc = m.get("rect") or [0, 0, 1, 1]
            for i, lab in enumerate(("Left", "Top", "Right", "Bottom")):
                self._slider(lab, float(rc[i]), 0, 1, lambda v, i=i: self.set_prop(f"mask.rect.{i}", v), 0.005, "{:.3f}")
        if m.get("type", "none") != "none":
            self._slider("Feather", float(m.get("feather", 0)), 0, 40, lambda v: self.set_prop("mask.feather", v), 0.5,
                         "{:.1f}")

    def _finish_props(self):
        d = self.doc
        self._section("FINISH AND EXPORT")
        r = self._row("Style")
        self._combo(r, list(sk.STYLES.values()), sk.STYLES.get(d.get("style", "custom")), self._pick_style, 22).pack(
            side="left", fill="x", expand=True)
        r = self._row("Size")
        self._combo(r, [f"{s} px" for s in sk.SIZES], f"{d.get('size', 2048)} px",
                    lambda v: self.set_doc("size", int(v.split()[0]), render=True), 10).pack(side="left")
        self._slider("UV Padding", float(d.get("padding", 8)), 0, 32,
                     lambda v: self.set_doc("padding", int(v), render=False), 1, "{:.0f} px")
        self._slider("Pearlescent", float(d.get("pearl_scale", 0.0)), 0, 6, self._set_pearl_scale, 0.05, "{:.2f}")
        self._note("Pearlescent scale: how strongly colors shift with the viewing angle where the Pearlescent "
                   "Mask is white. Enter the same value in Workshop Tools; the 3D tab previews it.")
        self._btn(self.props, "Material Generator...", self.open_material_generator).pack(
            fill="x", padx=self.S(14), pady=(self.S(6), self.S(2)))
        if d.get("style") in sk.PATTERN_STYLES:
            r = self._row("Colors 1-4")
            for i, c in enumerate(d.get("palette", sk.DEFAULT_PALETTE)[:4]):
                self._swatch(r, c, lambda col, i=i: self.set_doc(f"palette.{i}", col)).pack(side="left", padx=(0, self.S(5)))
            r = self._row("Encoding")
            self._combo(r, list(ENC_LABELS.values()), ENC_LABELS.get(d.get("pattern_encoding", "rgb")),
                        lambda v: self.set_doc("pattern_encoding", _inv(ENC_LABELS)[v], render=False), 14).pack(side="left")
            self._note("RGB Channels: black = color 1, red / green / blue = colors 2 / 3 / 4. Gray Levels: "
                       "0 / 85 / 170 / 255. Design with your 4 colors; export snaps each pixel to the nearest.")
        if sk.has_target(d, "height"):
            self._slider("Normal", float(d.get("normal_strength", 2.0)), 0.2, 10,
                         lambda v: self.set_doc("normal_strength", v), 0.1, "{:.1f}")
            v = tk.BooleanVar(value=bool(d.get("normal_flip_g")))
            tk.Checkbutton(self.props, text="Flip Green (DirectX Style)", variable=v,
                           command=lambda: self.set_doc("normal_flip_g", v.get()), bg=self.colors["PANEL"], fg=self.colors["TEXT"], selectcolor=self.colors["PANEL2"],
                           activebackground=self.colors["PANEL"], activeforeground=self.colors["TEXT"], highlightthickness=0, bd=0,
                           font=self.F(10)).pack(anchor="w", padx=self.S(14))
        hint = {"custom": "Exports the base color. Add Durability (Alpha) layers to control how fast paint wears.",
                "gunsmith": "Exports base color and material mask: black wears off like paint, white stays as metal. "
                            "Add layers that affect Material / Patina Mask.",
                "patina": "Exports base color and patina mask (white = your patina material).",
                }.get(d.get("style"), "Exports the 4-color pattern texture" +
                      (" and the paint-by-number mask (red = where the finish appears)."
                       if str(d.get("style")).startswith("anodized") else "."))
        self._note(hint + " Roughness, pearlescent and normal maps are added when layers use them.")
        self._btn(self.props, "Export Textures", self.export, accent=True).pack(fill="x", padx=self.S(14), pady=(self.S(8), self.S(4)))
        self.export_lbl = tk.Label(self.props, text="", bg=self.colors["PANEL"], fg=self.colors["TEXT"], font=self.F(9), wraplength=self.wrap,
                                   justify="left", anchor="w", cursor="hand2")
        self.export_lbl.pack(fill="x", padx=self.S(14), pady=(self.S(2), self.S(14)))
        self.export_lbl.bind("<Button-1>", lambda e: self.open_export_folder())
        if self.last_export:
            self._show_export(self.last_export)

    def _set_pearl_scale(self, v):
        self.set_doc("pearl_scale", round(float(v), 2), render=False)
        self.request_3d(force=True)

    def _pick_style(self, label):
        self.style_var.set(_inv(sk.STYLES)[label])
        self.on_style()

    def _set_pattern(self, kind):
        l = self.layer()
        self._before((l["id"], "pattern"))
        old = l["params"].get("pattern")
        l["params"]["pattern"] = kind
        l["params"]["colors"] = list(sk.PATTERN_COLORS.get(kind, sk.PATTERN_COLORS["camo"]))
        l["params"]["transparent"] = kind == "splatter"
        if l["name"] in (PATTERN_LABELS.get(old), "Pattern", (old or "").title()):
            l["name"] = PATTERN_LABELS.get(kind, kind.title())
        self._changed(relist=True, rebuild_props=True)

    def _seed_from(self, sv):
        try:
            self.set_prop("params.seed", int(sv.get()))
        except ValueError:
            pass

    def _dice(self, sv):
        n = random.randint(1, 99999)
        sv.delete(0, "end")
        sv.insert(0, str(n))
        self.set_prop("params.seed", n)

    def _pick_font(self):
        p = filedialog.askopenfilename(parent=self.win.winfo_toplevel(), title="Font File",
                                       filetypes=[("Fonts", "*.ttf *.otf"), ("All files", "*.*")])
        if p:
            self.set_prop("params.font", p, rebuild=True)

    def _wheel_scroll(self, e):
        try:
            w = self.win.winfo_containing(e.x_root, e.y_root)
        except Exception:
            return
        for cv, inner in ((self.pcv, self.props), (self.lcv, self.lrows)):
            x = w
            while x is not None and x is not cv:
                x = getattr(x, "master", None)
            if x is cv and inner.winfo_height() > cv.winfo_height():
                d = -1 if (getattr(e, "delta", 0) > 0 or getattr(e, "num", 0) == 4) else 1
                cv.yview_scroll(d * 2, "units")
                return

    # ------------------------------------------------------------ rendering (worker thread)
    def view_key(self):
        lab = self.view_cb.get()
        return next((k for t, k in VIEWS if t == lab), "color")

    def preview_size(self, fast=False):
        full = min(sk.PREVIEW_SIZES.get(self.settings.get("preview_quality"), 1024), int(self.doc.get("size", 2048)))
        return max(256, full // 2) if fast else full

    def schedule_render(self, delay=None):
        """Debounced render request. While a slider/layer is being dragged a half-resolution preview renders
        quickly; letting go (or 250 ms of no change) renders the full preview resolution."""
        if not self.doc or not self.win.winfo_exists():
            return
        fast = self._interacting > 0
        if delay is None:
            delay = 30 if fast else 70
        if self._render_job:
            self.win.after_cancel(self._render_job)
        self._render_job = self.win.after(delay, lambda: self._kick(fast))
        if self._settle_job:
            self.win.after_cancel(self._settle_job)
            self._settle_job = None
        if fast:
            self._settle_job = self.win.after(400, self._settle)

    def _settle(self):
        """No change for 400 ms (even mid-drag): render the full preview resolution once."""
        self._settle_job = None
        if self._render_job:
            self.win.after_cancel(self._render_job)
        self._render_job = None
        self._kick(False)

    def _kick(self, fast=False):
        self._render_job = None
        self._req_id += 1
        self._req = {"id": self._req_id, "revision": self._mesh_revision, "doc": json.loads(json.dumps(self.doc)), "folder": self.folder,
                     "view": self.view_key(), "wear": float(self.wear_var.get()), "mesh": self.mesh,
                     "size": self.preview_size(fast), "fast": fast}
        self._ev.set()

    def _worker(self):
        preview = _PreviewClient(self.q)
        while self._alive:
            self._ev.wait(0.5)
            if not self._alive:
                break
            if not self._ev.is_set():
                continue
            self._ev.clear()
            req, self._req = self._req, None
            if not req:
                continue
            self._busy = True
            try:
                for message in preview.request(req):
                    self.q.put(message)
            except Exception as e:
                self.q.put(("status", f"Render error: {e}"))
            finally:
                self._busy = False
        preview.close()

    def idle(self):
        return (self._render_job is None and self._settle_job is None and self._req is None and not self._busy
                and self.q.empty() and not self._exporting)

    def _on_render(self, rid, img, isl, color, dt, fast):
        if rid < self._shown_id:
            return
        self._shown_id = rid
        self.tex, self.islands = img, isl
        if color is not None:
            self._tex_color = color
        self.rendered_once = True
        self.last_quality = ("draft " if fast else "") + f"{img.size[0]} px"
        self.redraw()
        if self.tab == "3d" and not fast:
            self.request_3d(force=True)
        self._render_ms = int(dt * 1000)
        self._zoom_text()

    def _zoom_text(self):
        if self.doc:
            pct = int(self.zoom / max(1, int(self.doc.get("size", 2048))) * 100)
            extra = f"  ({self.last_quality}, {getattr(self, '_render_ms', 0)} ms)" if self.last_quality else ""
            self.zoom_text = f"Zoom {pct}%{extra}"
            c = self.cv
            c.delete("zoom")
            if c.winfo_height() > 40:
                t = c.create_text(self.S(10), c.winfo_height() - self.S(8), anchor="sw", text=self.zoom_text,
                                  fill=self.colors["MUTED"], font=self.F(9), tags="zoom")
                bb = c.bbox(t)
                if bb:
                    c.create_rectangle(bb[0] - 4, bb[1] - 2, bb[2] + 4, bb[3] + 2, fill=self.colors["PANEL2"], outline="", tags="zoom")
                    c.tag_raise(t)

    # ------------------------------------------------------------ 2D canvas
    def _on_resize(self):
        if self._fit:
            self.fit()
        else:
            self.redraw()

    def fit(self):
        cw, ch = self.cv.winfo_width(), self.cv.winfo_height()
        self._fit = True
        if cw < 20 or ch < 20:  # not mapped yet - <Configure> calls fit() again with the real size
            return
        self.zoom = 0.94 * min(cw, ch)
        self.pan = ((cw - self.zoom) / 2.0, (ch - self.zoom) / 2.0)
        self.redraw()

    def _wheel(self, e, d):
        f = 1.2 if d > 0 else 1 / 1.2
        nz = max(64.0, min(16000.0, self.zoom * f))
        k = nz / self.zoom
        self.pan = (e.x - (e.x - self.pan[0]) * k, e.y - (e.y - self.pan[1]) * k)
        self.zoom, self._fit = nz, False
        self._view_motion()

    def _pan_start(self, e):
        self._drag = ("pan", e.x, e.y, self.pan)

    def _pan_move(self, e):
        if self._drag and self._drag[0] == "pan":
            _, x, y, p = self._drag
            self.pan = (p[0] + e.x - x, p[1] + e.y - y)
            self._fit = False
            self._view_motion()

    def _move_start(self, e):
        l = self.layer()
        if l and not l.get("locked") and l["type"] != "solid" and self.tab == "2d":
            self._drag = ("move", e.x, e.y, (l["transform"].get("x", 0.0), l["transform"].get("y", 0.0)))
            self._grab()
        else:
            self._drag = None

    def _move_drag(self, e):
        if self._drag and self._drag[0] == "move":
            _, x, y, (ox, oy) = self._drag
            l = self.layer()
            self._before((l["id"], "move"))
            l["transform"]["x"] = round(ox + (e.x - x) / self.zoom, 4)
            l["transform"]["y"] = round(oy + (e.y - y) / self.zoom, 4)
            self._changed()

    def _move_end(self, e):
        if self._drag and self._drag[0] == "move":
            self._drag = None
            self._let_go()
            self._refresh_props()

    def _checker(self, w, h):
        if self._check is None or self._check.size[0] < w or self._check.size[1] < h:
            W, H = max(w, 256) + 32, max(h, 256) + 32
            tile = Image.new("RGB", (16, 16), (42, 44, 50))
            tile.paste((32, 34, 39), (0, 0, 8, 8))
            tile.paste((32, 34, 39), (8, 8, 16, 16))
            img = Image.new("RGB", (W, H))
            row = Image.new("RGB", (W, 16))
            for xx in range(0, W, 16):
                row.paste(tile, (xx, 0))
            for yy in range(0, H, 16):
                img.paste(row, (0, yy))
            self._check = img
        return self._check.crop((0, 0, w, h))

    def _view_motion(self):
        """Pan/zoom: at most one redraw per frame (mouse events arrive far faster than frames), using the
        cached whole-UV wireframe; the crisp wireframe for the exact view is drawn once motion stops."""
        self._view_moving = True
        if self._redraw_job is None:
            self._redraw_job = self.win.after(16, self._redraw_tick)
        if self._view_job is not None:
            self.win.after_cancel(self._view_job)
        self._view_job = self.win.after(180, self._view_settled)

    def _redraw_tick(self):
        self._redraw_job = None
        if self._alive and self.win.winfo_exists():
            self.redraw()

    def _view_settled(self):
        self._view_job = None
        self._view_moving = False
        if self._alive and self.win.winfo_exists():
            self.redraw()

    def _wire_layer(self, box, P, size, S, ox, oy, x0, y0, x1, y1):
        if self._view_moving:
            key = (id(self.mesh), len(self.mesh.get("edges", ())))
            if self._full_wire[0] != key:
                self._full_wire = (key, sk.uv_wire(self.mesh, FULL_WIRE, FULL_WIRE, WIRE))
            wbox = tuple(v / P * FULL_WIRE for v in box)
            return self._full_wire[1].resize(size, Image.NEAREST, box=wbox)  # moving: speed over crispness
        key = (round(S, 2), round(ox - x0, 1), round(oy - y0, 1), x1 - x0, y1 - y0)
        if self._wire_cache[0] != key:
            self._wire_cache = (key, sk.uv_wire(self.mesh, x1 - x0, y1 - y0, WIRE, ox - x0, oy - y0, S, S))
        return self._wire_cache[1]

    def redraw(self):
        c = self.cv
        c.delete("all")
        cw, ch = c.winfo_width(), c.winfo_height()
        if cw < 20 or ch < 20:
            return
        if self.tex is None:
            c.create_text(cw // 2, ch // 2, text="Rendering preview...", fill=self.colors["MUTED"], font=self.F(11))
            return
        S = float(self.zoom)
        ox, oy = self.pan
        x0, y0 = max(0, int(math.ceil(ox))), max(0, int(math.ceil(oy)))
        x1, y1 = min(cw, int(math.floor(ox + S))), min(ch, int(math.floor(oy + S)))
        if x1 - x0 < 2 or y1 - y0 < 2:
            return
        P = self.tex.size[0]

        def clamp(v):
            return max(0.0, min(float(P), v))
        box = (clamp((x0 - ox) / S * P), clamp((y0 - oy) / S * P), clamp((x1 - ox) / S * P), clamp((y1 - oy) / S * P))
        if box[2] - box[0] <= 0 or box[3] - box[1] <= 0:
            return
        rs = Image.NEAREST if S > P * 1.5 or self._view_moving else Image.BILINEAR
        part = self.tex.resize((x1 - x0, y1 - y0), rs, box=box)
        out = Image.alpha_composite(self._checker(x1 - x0, y1 - y0).convert("RGBA"), part)
        if self.uv_var.get() and self.mesh is not None:
            if self.islands is not None:
                Pi = self.islands.size[0]
                ibox = tuple(v / P * Pi for v in box)
                isl = self.islands.resize((x1 - x0, y1 - y0), Image.NEAREST, box=ibox)
                dim = Image.new("RGBA", out.size, (8, 9, 11, 0))
                dim.putalpha(isl.point(lambda v: 0 if v else 150))
                out = Image.alpha_composite(out, dim)
            out = Image.alpha_composite(out, self._wire_layer(box, P, out.size, S, ox, oy, x0, y0, x1, y1))
        img = ImageTk.PhotoImage(out.convert("RGB"))
        self._imgs["2d"] = img
        c.create_image(x0, y0, image=img, anchor="nw")
        c.create_rectangle(ox - 1, oy - 1, ox + S, oy + S, outline=self.colors["BORDER"])
        self._zoom_text()

    # ------------------------------------------------------------ 3D preview (numpy)
    def show_tab(self, key):
        if key == "3d" and not self.has3d:
            return
        self.tab = key
        for k, b in self.tab_btns.items():
            b.configure(bg=self.sel_bg if k == key else self.colors["ICBG"], fg=self.acc if k == key else self.colors["TEXT"])
        if key == "3d":
            self.cv.pack_forget()
            self.cv3.pack(fill="both", expand=True)
            if self.m3 is None:
                self.cv3.delete("all")
                self.cv3.create_text(max(150, self.cv3.winfo_width() // 2), max(100, self.cv3.winfo_height() // 2),
                                     text="Choose a model or import an OBJ to preview it in 3D.", fill=self.colors["MUTED"],
                                     font=self.F(11))
            self.request_3d(force=True)
        else:
            self.cv3.pack_forget()
            self.cv.pack(fill="both", expand=True)
            self.redraw()

    def orbit(self, dx, dy):
        self.yaw += dx * 0.012
        self.pitch = max(-1.5, min(1.5, self.pitch + dy * 0.012))
        self.request_3d()

    def _orbit_drag(self, e):
        x, y = getattr(self, "_drag3", (e.x, e.y))
        self._drag3 = (e.x, e.y)
        self.orbit(e.x - x, e.y - y)

    def _preview_shown(self):
        """False while the window is minimized or hidden (or the canvas is not on screen): nothing to draw for."""
        try:
            return bool(self._visible3d and self.cv3.winfo_viewable())
        except tk.TclError:
            return False

    def _retry_3d_later(self):
        """Hidden now: look again in a second (one cheap check) so the preview comes back after a restore."""
        if self._retry3d is None:
            def again():
                self._retry3d = None
                self.request_3d(force=True)
            try:
                self._retry3d = self.win.after(1000, again)
            except tk.TclError:
                self._retry3d = None

    def request_3d(self, force=False):
        """Renders only on demand: while dragging (max ~15 fps, smaller frame) and once on release/change.
        Nothing is rendered while the window is minimized or hidden."""
        if not self.has3d or self.tab != "3d" or self.m3 is None:
            return
        if not self._preview_shown():
            self._retry_3d_later()
            return
        now = time.time()
        if not force and now - self._last3 < 1 / 15.0:
            return
        self._last3 = now
        cw, ch = self.cv3.winfo_width() - 4, self.cv3.winfo_height() - 4
        cap = (420, 315) if not force else (860, 620)
        faces = len(self.m3["F"])
        # Keep imported high-poly models responsive; static models still use the same path,
        # and small models retain the existing crisp 860x620 release preview.
        if faces > 150_000:
            cap = (min(cap[0], 420), min(cap[1], 306)) if force else (300, 225)
        elif faces > 40_000:
            cap = (min(cap[0], 600), min(cap[1], 435)) if force else (340, 255)
        if self.settings.get("preview_quality") == "Low":
            cap = (320, 240)
        if not force:  # drag frames shrink when frames are slow and grow back when they are fast
            cap = (int(cap[0] * self._drag_scale), int(cap[1] * self._drag_scale))
        w, h = max(80, min(cw, cap[0])), max(60, min(ch, cap[1]))
        self._render3d_id += 1
        maps = self._tex_maps if self.settings.get("preview_quality") != "Low" else None
        self._req3 = (self._mesh_revision, self._render3d_id, self.m3, self._tex_color,
                      self.yaw, self.pitch, w, h, maps, float((self.doc or {}).get("pearl_scale", 0.0)), not force)
        self._ev3.set()

    def _worker3d(self):
        preview = _PreviewClient(self.q)
        small_key, small, small_array = None, None, None
        while self._alive:
            self._ev3.wait(0.5)
            if not self._alive:
                break
            if not self._ev3.is_set():
                continue
            self._ev3.clear()
            req, self._req3 = self._req3, None
            if not req:
                continue
            revision, render_id, m3, tex, yaw, pitch, w, h, maps, pearl_scale, dragging = req
            if not self._visible3d:
                continue  # minimized or hidden since the request: skip the frame, <Map> asks again
            try:
                if tex is None:
                    tex_rgb = Image.new("RGB", (64, 64), (150, 150, 155))
                    tex_array = None
                elif small_key is tex:
                    tex_array = small_array
                else:
                    flat = Image.new("RGB", tex.size, (40, 42, 48))
                    flat.paste(tex.convert("RGB"), mask=tex.getchannel("A"))
                    small_key, small = tex, flat.resize((512, 512), Image.BILINEAR)
                    tex_array = sk.np.asarray(small, dtype=sk.np.float32)
                    small_array = tex_array
                if tex is None:
                    tex_array = sk.np.asarray(tex_rgb, dtype=sk.np.float32)
                frame, elapsed = preview.request(dict(scene=(m3, tex_array, maps), yaw=yaw, pitch=pitch,
                                                      w=w, h=h, pearl_scale=pearl_scale, dragging=dragging))
                if dragging:
                    self._drag_scale = sk.drag_scale_after(self._drag_scale, elapsed)
                self.q.put(("3d", revision, render_id, frame))
            except Exception as e:
                self.q.put(("status", f"3D preview error: {e}"))

        preview.close()

    def _on_3d(self, img):
        self.frame3d_count += 1
        c = self.cv3
        c.delete("all")
        ph = ImageTk.PhotoImage(img)
        self._imgs["3d"] = ph
        c.create_image(c.winfo_width() // 2, c.winfo_height() // 2, image=ph)
        c.create_text(self.S(10), self.S(10), anchor="nw", fill=self.colors["MUTED"], font=self.F(9),
                      text=f"Drag to orbit · {len(self.m3['F']):,} faces · "
                           + ("material preview (roughness, metal, pearlescent)" if self._tex_maps is not None
                              else "base color preview") + " · approximate shading")

    # ------------------------------------------------------------ wear + export
    def on_wear(self):
        v = float(self.wear_var.get())
        if abs(self.wear_slider.get() - v) > 1e-6:
            self.wear_slider.set(v)
        self.wear_lbl.configure(text=f"{sk.wear_name(v)}  {v:.2f}" if v > 0 else "Off (Clean)")
        if self.doc:
            self.schedule_render(40 if self._interacting else 0)

    def export(self):
        if self._exporting or not self.doc:
            return
        if self._mesh_loading:
            self._status("Wait for the weapon model to finish loading before exporting.")
            return
        try:
            self._start_export()
        except Exception as exc:
            self._exporting = False
            self._status(f"Export failed: {exc}")

    def _start_export(self):
        self._exporting = True
        self.save()
        doc, folder, mesh, st = json.loads(json.dumps(self.doc)), self.folder, self.mesh, dict(self.settings)
        self._status(f"Exporting {doc['size']} x {doc['size']} {sk.STYLES[doc['style']]}...")

        def work():
            try:
                start = time.monotonic()
                result = sk.export(doc, folder, mesh=mesh, settings=st,
                                   cache=sk.RenderCache(max_bytes=256 * 1024 * 1024, disk=diskcache.default()))
                learn.note("skin", "export", seconds=time.monotonic()-start, style=doc["style"], size=doc["size"])
                self.q.put(("export", result))
            except Exception as e:
                learn.note("skin", "export", False, style=doc.get("style"), size=doc.get("size"))
                self.q.put(("status", f"Export failed: {e}"))
            finally:
                self._exporting = False
        threading.Thread(target=work, daemon=True).start()

    def _show_export(self, res):
        paths = [*res["files"], res.get("artwork"), res.get("sheet")]
        names = "\n".join(os.path.basename(f) for f in paths if f)
        if getattr(self, "export_lbl", None) is not None and self.export_lbl.winfo_exists():
            self.export_lbl.configure(text=f"Exported version {res['version']} (click to open the folder):\n{names}")

    def open_export_folder(self):
        if not self.last_export:
            return
        p = self.last_export["folder"]
        try:
            if sys.platform == "win32":
                os.startfile(p)  # noqa
            else:
                subprocess.Popen(["xdg-open", p], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except Exception:
            pass

    def _dialog(self, title, w, h):
        g = tk.Toplevel(self.win)
        g.title(title)
        g.configure(bg=self.colors["BG"])
        g.geometry(f"{self.S(w)}x{self.S(h)}")
        g.transient(self.win.winfo_toplevel())
        g.bind("<Escape>", lambda e: (g.destroy(), "break")[1])
        try:
            from kaiyou import winstyle
            g.after(50, lambda: winstyle.apply(g, self.colors["BG"], self.colors["BORDER"], self.colors["TEXT"]))
        except Exception:
            pass
        return g

    def show_guide(self):
        if self._guide is not None and self._guide.winfo_exists():
            self._guide.lift()
            return
        g = self._guide = self._dialog("Skin Studio - CS2 Guide", 680, 640)
        tk.Label(g, text="How to Get Your Skin Into CS2", bg=self.colors["BG"], fg=self.colors["TEXT"], font=self.F(14, "bold")).pack(
            anchor="w", padx=self.S(18), pady=(self.S(14), self.S(8)))
        t = tk.Text(g, bg=self.colors["PANEL2"], fg=self.colors["TEXT"], relief="flat", wrap="word", font=self.F(10), padx=self.S(14),
                    pady=self.S(12), highlightthickness=1, highlightbackground=self.colors["BORDER"], spacing1=2, spacing3=4)
        t.tag_configure("h", font=self.F(11, "bold"), foreground=self.acc, spacing1=8)
        lines = []
        for ln in sk.GUIDE.split("\n")[1:]:  # re-flow the hard-wrapped guide so the Text widget wraps it
            if ln.startswith("   ") and lines:
                lines[-1] += " " + ln.strip()
            else:
                lines.append(ln)
        t.insert("end", "\n".join(lines) + "\n")
        t.insert("end", "\nTexture Sets per Finish Style\n", "h")
        t.insert("end", "Custom Paint Job: basecolor (its alpha is durability when you add Durability layers).\n"
                        "Gunsmith: basecolor + material_mask (black wears off like paint, white stays as metal).\n"
                        "Patina: basecolor + patina_mask.\n"
                        "Hydrographic / Spray-Paint / Anodized: pattern with 4 colors (black = color 1, red = 2, "
                        "green = 3, blue = 4; switch Encoding to Gray Levels if Workshop Tools shows other colors). "
                        "Anodized also gets pbn_mask (red = where the finish appears).\n"
                        "Optional: roughness, pearlescent_mask, normal (generated from Height layers).\n")
        t.configure(state="disabled")
        t.pack(fill="both", expand=True, padx=self.S(18), pady=(0, self.S(16)))

    # ------------------------------------------------------------ settings
    def open_settings(self):
        if self._settings_win is not None and self._settings_win.winfo_exists():
            self._settings_win.lift()
            return self._settings_win
        st = dict(self.settings)
        g = self._settings_win = self._dialog("Skin Studio - Settings", 560, 600)
        tk.Label(g, text="Settings", bg=self.colors["BG"], fg=self.colors["TEXT"], font=self.F(14, "bold")).pack(anchor="w", padx=self.S(18),
                                                                                 pady=(self.S(14), self.S(6)))
        box = tk.Frame(g, bg=self.colors["PANEL"])
        box.pack(fill="both", expand=True, padx=self.S(18))
        vals = {}

        def row(label):
            f = tk.Frame(box, bg=self.colors["PANEL"])
            f.pack(fill="x", padx=self.S(14), pady=self.S(6))
            tk.Label(f, text=label, bg=self.colors["PANEL"], fg=self.colors["TEXT"], font=self.F(10), width=18, anchor="w").pack(side="left")
            return f

        def combo(label, options, current, key):
            f = row(label)
            labels = [o[0] for o in options]
            cur = next((o[0] for o in options if o[1] == current), labels[0])
            c = ttk.Combobox(f, values=labels, state="readonly", width=16, style="Skin.TCombobox", font=self.F(10))
            c.set(cur)
            c.pack(side="left")
            vals[key] = lambda: dict(options)[c.get()]

        combo("Default Texture Size", [(f"{s} px", s) for s in sk.SIZES], st["default_size"], "default_size")
        f = row("UV Padding")
        pad_lbl = tk.Label(f, text=f"{int(st['padding'])} px", bg=self.colors["PANEL"], fg=self.colors["TEXT"], font=self.F(9, family=self.mono_font), width=6)
        pad_lbl.pack(side="right")
        pad = Slider(f, 0, 32, st["padding"], 1, lambda v: pad_lbl.configure(text=f"{int(v)} px"), self.acc, self.k, colors=self.colors)
        pad.pack(side="left", fill="x", expand=True, padx=(0, self.S(6)))
        vals["padding"] = lambda: int(pad.get())
        combo("Autosave", AUTOSAVE_LABELS, st["autosave_s"], "autosave_s")
        combo("Preview Quality", [("Low (512 px)", "Low"), ("Medium (768 px)", "Medium"), ("High (1024 px)", "High")],
              st["preview_quality"], "preview_quality")
        combo("UI Scale", UI_SCALES, min(UI_SCALES, key=lambda o: abs(o[1] - st["ui_scale"]))[1], "ui_scale")
        f = row("Accent Color")
        acc = {"v": st["accent"]}
        sw = self._swatch(f, st["accent"], lambda c: acc.__setitem__("v", c))
        sw.pack(side="left")
        self._btn(f, "Reset", lambda: (acc.__setitem__("v", sk.SETTINGS_DEFAULTS["accent"]),
                                       sw.configure(bg=sk.SETTINGS_DEFAULTS["accent"]))).pack(side="left", padx=self.S(8))
        vals["accent"] = lambda: acc["v"]
        f = row("Export Folder")
        ed = tk.Entry(f, bg=self.colors["PANEL2"], fg=self.colors["TEXT"], insertbackground=self.acc, relief="flat", highlightthickness=1,
                      highlightbackground=self.colors["BORDER"], font=self.F(10))
        ed.insert(0, st["export_dir"])
        ed.pack(side="left", fill="x", expand=True, ipady=self.S(3))

        def browse():
            p = filedialog.askdirectory(parent=g, title="Export Folder")
            if p:
                ed.delete(0, "end")
                ed.insert(0, p)
        self._btn(f, "Browse", browse).pack(side="left", padx=(self.S(6), 0))
        vals["export_dir"] = lambda: ed.get().strip()
        tk.Label(box, text="Empty = the project's own export folder.", bg=self.colors["PANEL"], fg=self.colors["MUTED"], font=self.F(9),
                 anchor="w").pack(fill="x", padx=self.S(14))
        f = row("File Names")
        en = tk.Entry(f, bg=self.colors["PANEL2"], fg=self.colors["TEXT"], insertbackground=self.acc, relief="flat", highlightthickness=1,
                      highlightbackground=self.colors["BORDER"], font=self.F(10, family=self.mono_font))
        en.insert(0, st["name_pattern"])
        en.pack(side="left", fill="x", expand=True, ipady=self.S(3))
        ex = tk.Label(box, text="", bg=self.colors["PANEL"], fg=self.colors["MUTED"], font=self.F(9), anchor="w", justify="left",
                      wraplength=self.S(480))
        ex.pack(fill="x", padx=self.S(14))

        def example(e=None):
            demo = {"name": self.doc["name"] if self.doc else "my_skin", "style": "gunsmith", "size": 2048}
            ex.configure(text="Tokens: {name} {style} {map} {ver} {size}. Example: " +
                              sk.file_name(en.get(), demo, "basecolor", 1, ".tga") +
                              ". Exports never overwrite: without {ver}, later exports get _v002, _v003 ...")
        en.bind("<KeyRelease>", example)
        example()
        vals["name_pattern"] = lambda: en.get()
        bar = tk.Frame(g, bg=self.colors["BG"])
        bar.pack(fill="x", padx=self.S(18), pady=self.S(14))
        save = self._btn(bar, "Save", lambda: self.apply_settings({k: f() for k, f in vals.items()}), accent=True)
        uikit.pack_buttons(save, self._btn(bar, "Cancel", g.destroy), gap=self.S(theme.SPACE["sm"]))
        self._btn(bar, "Restore Defaults", lambda: self.apply_settings(dict(sk.SETTINGS_DEFAULTS))).pack(side="left")
        return g

    def apply_settings(self, values):
        """Save settings; look-and-feel changes (scale, accent) reopen the window on the same project."""
        new = sk.save_settings({**self.settings, **values})
        rebuild = new["ui_scale"] != self.settings["ui_scale"] or new["accent"] != self.settings["accent"]
        self.settings = new
        if self._settings_win is not None and self._settings_win.winfo_exists():
            self._settings_win.destroy()
        self._settings_win = None
        if rebuild and self._mounted:
            self.save()
            self._rebuild_view()
        elif rebuild:
            self.save()
            folder, root, geo = self.folder, self.root, self.win.geometry()
            self.close()
            st = SkinStudio.show(root, folder)
            st.win.geometry(geo)
            st._status("Settings saved.")
            return st
        self._changed()
        self._status("Settings saved.")
        return self

    def _rebuild_view(self):
        tab, view, wear, overlay = self.tab, self.view_cb.get(), self.wear_var.get(), self.uv_var.get()
        mesh_label, mesh_color = self.mesh_lbl.cget("text"), self.mesh_lbl.cget("fg")
        for widget in self.win.winfo_children():
            if not isinstance(widget, tk.Toplevel):
                widget.destroy()
        self._update_theme()
        self._style()
        self._build()
        self.mesh_lbl.configure(text=mesh_label, fg=mesh_color)
        self.view_cb.set(view)
        self.wear_var.set(wear)
        self.uv_var.set(overlay)
        self.on_wear()
        if self.doc:
            self.style_var.set(self.doc.get("style", "custom"))
            self._sync_model_choice()
            self._refresh_all()
        self.show_tab(tab)

    # ------------------------------------------------------------ queue
    def _status(self, text):
        self.status.configure(text=text)

    def _poll(self):
        if not self.win.winfo_exists():
            return
        try:
            while True:
                msg = self.q.get_nowait()
                k = msg[0]
                if k == "render":
                    self._on_render(*msg[1:])
                elif k == "mesh":
                    if msg[1] == self._mesh_revision:
                        self._mesh_loading = False
                        self._on_mesh(*msg[2:])
                elif k == "mesh_error":
                    if msg[1] == self._mesh_revision:
                        self._mesh_loading = False
                        self.mesh, self.m3 = msg[2]
                        self._status(msg[3])
                        self.schedule_render(0)
                elif k == "workshop_ready":
                    self._on_workshop_ready(msg[1])
                elif k == "workshop_failed":
                    self._workshop_downloading = False
                    self.workshop_button.configure(text="Download Workshop models", state="normal")
                    self._status(f"Workshop download failed: {msg[1]}")
                elif k == "maps":
                    if msg[1] >= self._shown_id:
                        self._tex_maps = msg[2]
                        if self.tab == "3d":
                            self.request_3d(force=True)
                elif k == "3d":
                    if msg[1] == self._mesh_revision and msg[2] == self._render3d_id:
                        self._on_3d(msg[3])
                elif k == "export":
                    self.last_export = msg[1]
                    self._show_export(msg[1])
                    self._status(f"Exported {len(msg[1]['files'])} TGA file(s) and a contact sheet to {msg[1]['folder']}"
                                 + ("   Note: " + "; ".join(msg[1]["notes"]) if msg[1]["notes"] else ""))
                elif k == "status":
                    self._status(msg[1])
        except queue.Empty:
            pass
        busy = self._busy or self._exporting or self._req is not None or self._req3 is not None
        self._poll_job = self.win.after(30 if busy else 120, self._poll)

    def _on_destroy(self, event):
        if event.widget is self.win:
            self._release()

    def _release(self):
        if not self._alive:
            return
        self._alive = False
        self._ev.set()
        self._ev3.set()
        for job in (self._render_job, self._settle_job, self._poll_job, self._style_job, self._view_job,
                    self._redraw_job, self._retry3d):
            if job:
                self.win.after_cancel(job)
        if self._save_job:
            self.win.after_cancel(self._save_job)
            self._autosave()
        if self.pj is not None:
            try:
                self.pj.close()
            except Exception:
                pass
        if SkinStudio._open is self:
            SkinStudio._open = None

    def close(self):
        if self._alive:
            self._release()
            self.win.destroy()
