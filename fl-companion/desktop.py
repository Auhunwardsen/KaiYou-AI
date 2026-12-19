"""Desktop services shared with KaiYou when it is installed alongside Companion."""
import re
import sys
from pathlib import Path

_suite = Path(__file__).resolve().parents[1] / "kaiyou-app"
if (_suite / "kaiyou" / "uikit.py").is_file() and (_suite / "kaiyou" / "winplace.py").is_file():
    if str(_suite) not in sys.path:
        sys.path.append(str(_suite))
    from kaiyou.uikit import accel, bind_context, label, pack_buttons
    from kaiyou.winplace import clamp_geometry, dpi_aware, monitor_work_areas, parse_geometry, ui_scale
else:
    # The FL Companion folder can also be installed on its own.
    def accel(widget, key, command):
        modifier = "Command" if sys.platform == "darwin" else "Control"
        keys = (key.lower(), key.upper()) if len(key) == 1 else (key,)
        for keysym in keys:
            widget.bind(f"<{modifier}-{keysym}>", command)

    def label(key):
        modifier = "Cmd" if sys.platform == "darwin" else "Ctrl"
        return f"{modifier}+{',' if key == 'comma' else key.upper()}"

    def bind_context(widget, handler):
        widget.bind("<Button-3>", handler, add="+")
        if sys.platform == "darwin":
            widget.bind("<Button-2>", handler, add="+")
            widget.bind("<Control-Button-1>", handler, add="+")

    def pack_buttons(ok, cancel):
        left, right = (ok, cancel) if sys.platform == "win32" else (cancel, ok)
        right.pack(side="right")
        left.pack(side="right", padx=(0, 6))

    def parse_geometry(geometry):
        match = re.fullmatch(r"(\d+)x(\d+)(?:\+?(-\d+)|\+(\d+))(?:\+?(-\d+)|\+(\d+))", geometry)
        if match:
            w, h, neg_x, pos_x, neg_y, pos_y = match.groups()
            return int(w), int(h), int(neg_x or pos_x), int(neg_y or pos_y)

    def monitor_work_areas(root):
        return [(root.winfo_vrootx(), root.winfo_vrooty(), root.winfo_vrootwidth(), root.winfo_vrootheight())]

    def clamp_geometry(geometry, monitors, min_size):
        parsed = parse_geometry(geometry)
        if not parsed or not monitors:
            return geometry
        width, height, x, y = parsed
        left, top, available_w, available_h = monitors[0]
        if (x <= left + available_w - 120 and x + width >= left + 120
                and y <= top + available_h - 20 and y + 32 >= top + 20):
            return geometry
        width = min(available_w, max(min_size[0], width))
        height = min(available_h, max(min_size[1], height))
        x = min(max(left, x), left + available_w - width)
        y = min(max(top, y), top + available_h - height)
        return f"{width}x{height}+{x}+{y}"

    def dpi_aware():
        if sys.platform == "win32":
            try:
                import ctypes
                ctypes.windll.user32.SetProcessDPIAware()
            except (AttributeError, OSError):
                pass

    def ui_scale(widget):
        return max(1.0, widget.winfo_fpixels("1i") / 96.0)
