"""
Windows 11 window polish for tkinter - zero runtime cost (one API call per window).

  * Dark title bar (DWMWA_USE_IMMERSIVE_DARK_MODE) so there's no white strip above a dark app.
  * Title bar + border tinted to the app's background (DWMWA_CAPTION_COLOR / DWMWA_BORDER_COLOR, Windows 11).
  * Rounded corners requested explicitly (DWMWA_WINDOW_CORNER_PREFERENCE = ROUND).
Does nothing on other systems or older Windows; never raises.
"""
import sys

DWMWA_USE_IMMERSIVE_DARK_MODE = 20
DWMWA_USE_IMMERSIVE_DARK_MODE_OLD = 19   # Windows 10 1809-1909
DWMWA_WINDOW_CORNER_PREFERENCE = 33
DWMWA_BORDER_COLOR = 34
DWMWA_CAPTION_COLOR = 35
DWMWA_TEXT_COLOR = 36
DWMWCP_ROUND = 2


def _colorref(hex_color):
    h = hex_color.lstrip("#")
    r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    return b << 16 | g << 8 | r  # COLORREF is 0x00BBGGRR


def apply(window, caption="#101114", border="#2a2c34", text="#ececf1", dark=True):
    if sys.platform != "win32":
        return False
    try:
        import ctypes
        from ctypes import wintypes
        window.update_idletasks()
        hwnd = ctypes.windll.user32.GetParent(window.winfo_id()) or window.winfo_id()
        dwm = ctypes.windll.dwmapi.DwmSetWindowAttribute
        dwm.argtypes = [wintypes.HWND, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD]

        def setattr_(attr, value):
            v = ctypes.c_int(value)
            return dwm(hwnd, attr, ctypes.byref(v), ctypes.sizeof(v)) == 0

        flag = 1 if dark else 0   # light theme: light title bar buttons and text
        if not setattr_(DWMWA_USE_IMMERSIVE_DARK_MODE, flag):
            setattr_(DWMWA_USE_IMMERSIVE_DARK_MODE_OLD, flag)
        setattr_(DWMWA_WINDOW_CORNER_PREFERENCE, DWMWCP_ROUND)
        setattr_(DWMWA_CAPTION_COLOR, _colorref(caption))   # Windows 11 only; ignored elsewhere
        setattr_(DWMWA_BORDER_COLOR, _colorref(border))
        setattr_(DWMWA_TEXT_COLOR, _colorref(text))
        # nudge the frame to repaint with the new colors
        window.withdraw()
        window.deiconify()
        return True
    except Exception:
        return False
