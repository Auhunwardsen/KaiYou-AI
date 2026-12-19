"""
"Polite" background work: KaiYou's learning/maintenance never gets in the way of using the PC.

  * background_thread(): puts the *current thread* into Windows background mode
    (SetThreadPriority THREAD_MODE_BACKGROUND_BEGIN) - Microsoft documents this as lowering the thread's
    CPU scheduling, disk I/O and memory priority. Only worker threads use it; the window stays snappy.
  * ok_to_work(): False while a game/video is fullscreen or Windows is in "busy"/presentation mode
    (SHQueryUserNotificationState, plus a borderless-fullscreen window check), while FL Studio or another audio app is open (no risk of audio crackles),
    while the CPU is busy (> 40% over a short sample), while another program keeps the GPU busy (> 70%, read
    from nvidia-smi when present), or while on battery.
  * Every reason is reported so the Activity tab can say why KaiYou is waiting.
"""
import ctypes
import os
import subprocess
import sys
import time

IS_WIN = sys.platform == "win32"
NO_WINDOW = 0x08000000 if IS_WIN else 0
THREAD_MODE_BACKGROUND_BEGIN = 0x00010000
THREAD_MODE_BACKGROUND_END = 0x00020000
# SHQueryUserNotificationState values
QUNS = {1: "not present", 2: "busy (fullscreen app)", 3: "fullscreen game (Direct3D)", 4: "presentation mode",
        5: "accepts notifications", 6: "quiet time", 7: "Windows Store app"}
BUSY_STATES = {1, 2, 3, 4, 6}
AUDIO_APPS = {"fl64.exe", "fl.exe", "ableton live 12 suite.exe", "ableton live 11 suite.exe", "reaper.exe",
              "studio one.exe", "cubase13.exe", "bitwig studio.exe", "obs64.exe"}
CPU_BUSY = 40.0
GPU_BUSY = 70.0  # another program is using the GPU this much (a game window, a render): leave it alone
_cache = {"t": 0.0, "val": (True, "ok")}
_gpu_cache = {"t": 0.0, "val": None}
_audio_cache = {"t": 0.0, "val": None}


def background_thread(on=True):
    """Lower (or restore) the calling thread's CPU + I/O + memory priority. Safe no-op off Windows."""
    if not IS_WIN:
        try:
            os.nice(5 if on else 0)  # Linux/mac: whole-process nice; fine for headless mode
        except Exception:
            pass
        return False
    try:
        k32 = ctypes.windll.kernel32
        k32.GetCurrentThread.restype = ctypes.c_void_p
        return bool(k32.SetThreadPriority(ctypes.c_void_p(k32.GetCurrentThread()),
                                          THREAD_MODE_BACKGROUND_BEGIN if on else THREAD_MODE_BACKGROUND_END))
    except Exception:
        return False


def _notification_state():
    if not IS_WIN:
        return None
    try:
        state = ctypes.c_int(0)
        if ctypes.windll.shell32.SHQueryUserNotificationState(ctypes.byref(state)) == 0:
            return state.value
    except Exception:
        pass
    return None


class _FT(ctypes.Structure):
    _fields_ = [("lo", ctypes.c_uint32), ("hi", ctypes.c_uint32)]


def _ft(x):
    return (x.hi << 32) | x.lo


def cpu_percent(sample=0.4):
    if not IS_WIN:
        try:
            def read():
                with open("/proc/stat") as f:
                    v = list(map(int, f.readline().split()[1:]))
                return sum(v), v[3] + (v[4] if len(v) > 4 else 0)
            t1, i1 = read()
            time.sleep(sample)
            t2, i2 = read()
            return 100.0 * (1 - (i2 - i1) / max(1, t2 - t1))
        except Exception:
            return 0.0
    try:
        idle, kern, user = _FT(), _FT(), _FT()
        g = ctypes.windll.kernel32.GetSystemTimes
        g(ctypes.byref(idle), ctypes.byref(kern), ctypes.byref(user))
        a = (_ft(idle), _ft(kern), _ft(user))
        time.sleep(sample)
        g(ctypes.byref(idle), ctypes.byref(kern), ctypes.byref(user))
        b = (_ft(idle), _ft(kern), _ft(user))
        total = (b[1] - a[1]) + (b[2] - a[2])  # kernel time includes idle
        return 100.0 * (1 - (b[0] - a[0]) / max(1, total))
    except Exception:
        return 0.0


def on_battery():
    if not IS_WIN:
        return False
    try:
        class SPS(ctypes.Structure):
            _fields_ = [("ACLineStatus", ctypes.c_ubyte), ("BatteryFlag", ctypes.c_ubyte),
                        ("BatteryLifePercent", ctypes.c_ubyte), ("SystemStatusFlag", ctypes.c_ubyte),
                        ("BatteryLifeTime", ctypes.c_ulong), ("BatteryFullLifeTime", ctypes.c_ulong)]
        s = SPS()
        if ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(s)):
            return s.ACLineStatus == 0
    except Exception:
        pass
    return False


def running_audio_app():
    """Name of an open audio/DAW program, or None. Uses psutil when installed (no subprocess); otherwise tasklist.
    Cached for 10 seconds so frequent callers (per-draft checks, dashboard) do not spawn a process each time."""
    if not IS_WIN:
        return None
    now = time.time()
    if now - _audio_cache["t"] < 10:
        return _audio_cache["val"]
    found = None
    try:
        import psutil
        for p in psutil.process_iter(["name"]):
            name = (p.info.get("name") or "").lower()
            if name in AUDIO_APPS:
                found = name
                break
    except ImportError:
        try:
            out = subprocess.run(["tasklist", "/FO", "CSV", "/NH"], capture_output=True, text=True, timeout=8,
                                 creationflags=NO_WINDOW).stdout
            for line in out.splitlines():
                name = line.split('","')[0].strip('"').lower()
                if name in AUDIO_APPS:
                    found = name
                    break
        except Exception:
            pass
    except Exception:
        pass
    _audio_cache.update(t=now, val=found)
    return found


def gpu_percent(cache_seconds=20):
    """GPU utilisation 0-100 from nvidia-smi when it exists (optional; None when it cannot be read). Cached."""
    now = time.time()
    if now - _gpu_cache["t"] < cache_seconds:
        return _gpu_cache["val"]
    val = None
    try:
        import shutil
        exe = shutil.which("nvidia-smi")
        if exe:
            out = subprocess.run([exe, "--query-gpu=utilization.gpu", "--format=csv,noheader,nounits"],
                                 capture_output=True, text=True, timeout=4, creationflags=NO_WINDOW).stdout
            vals = [float(x) for x in out.split() if x.replace(".", "", 1).isdigit()]
            if vals:
                val = max(vals)
    except Exception:
        val = None
    _gpu_cache.update(t=now, val=val)
    return val


SHELL_CLASSES = {"Progman", "WorkerW", "Shell_TrayWnd", "Shell_SecondaryTrayWnd", "Windows.UI.Core.CoreWindow"}
WS_CAPTION = 0x00C00000


class _RECT(ctypes.Structure):
    _fields_ = [("l", ctypes.c_long), ("t", ctypes.c_long), ("r", ctypes.c_long), ("b", ctypes.c_long)]


class _MONITORINFO(ctypes.Structure):
    _fields_ = [("cbSize", ctypes.c_ulong), ("rcMonitor", _RECT), ("rcWork", _RECT), ("dwFlags", ctypes.c_ulong)]


def fullscreen_app():
    """Name of the program whose borderless window fills its whole monitor (most games, fullscreen video), or None.
    Catches borderless-windowed games that Windows' own fullscreen state misses. Cheap: no subprocess."""
    if not IS_WIN:
        return None
    try:
        u = ctypes.windll.user32
        u.GetForegroundWindow.restype = ctypes.c_void_p
        u.MonitorFromWindow.restype = ctypes.c_void_p
        hwnd = u.GetForegroundWindow()
        if not hwnd:
            return None
        h = ctypes.c_void_p(hwnd)
        cls = ctypes.create_unicode_buffer(64)
        u.GetClassNameW(h, cls, 64)
        if cls.value in SHELL_CLASSES:
            return None
        if u.GetWindowLongW(h, -16) & WS_CAPTION == WS_CAPTION:  # normal or maximized window with a title bar
            return None
        r, mi = _RECT(), _MONITORINFO()
        mi.cbSize = ctypes.sizeof(_MONITORINFO)
        mon = u.MonitorFromWindow(h, 2)
        if not u.GetWindowRect(h, ctypes.byref(r)) or not mon or not u.GetMonitorInfoW(ctypes.c_void_p(mon), ctypes.byref(mi)):
            return None
        m = mi.rcMonitor
        if not (r.l <= m.l and r.t <= m.t and r.r >= m.r and r.b >= m.b):
            return None
        pid = ctypes.c_ulong(0)
        u.GetWindowThreadProcessId(h, ctypes.byref(pid))
        if pid.value == os.getpid():
            return None
        try:
            import psutil
            return psutil.Process(pid.value).name()
        except Exception:
            return "a fullscreen app"
    except Exception:
        return None


def user_busy():
    """Reason the user is gaming, watching fullscreen or making music right now, else None. Cheap enough to poll
    every few seconds; long background jobs use it to stop mid-way (their own CPU/GPU load is not counted)."""
    st = _notification_state()
    if st in (2, 3, 4):
        return QUNS.get(st, "busy")
    app = fullscreen_app()
    if app:
        return f"{app} is fullscreen"
    audio = running_audio_app()
    if audio:
        return f"{audio} is open (audio)"
    return None


def ok_to_work(allow_with_audio=False, cache_seconds=30, check_gpu=True):
    """(ok: bool, reason: str). Cached briefly so callers can ask often for free."""
    now = time.time()
    key = (bool(allow_with_audio), bool(check_gpu))
    if now - _cache["t"] < cache_seconds and _cache.get("key", key) == key:
        return _cache["val"]
    val = (True, "PC is idle")
    st = _notification_state()
    if st in BUSY_STATES:
        val = (False, f"waiting - {QUNS.get(st, 'busy')}")
    elif (full := fullscreen_app()):
        val = (False, f"waiting - {full} is fullscreen")
    elif on_battery():
        val = (False, "waiting - on battery")
    else:
        app = None if allow_with_audio else running_audio_app()
        if app:
            val = (False, f"waiting - {app} is open (protecting your audio)")
        else:
            cpu = cpu_percent()
            gpu = gpu_percent(cache_seconds) if check_gpu else None
            if cpu > CPU_BUSY:
                val = (False, f"waiting - CPU busy ({cpu:.0f}%)")
            elif gpu is not None and gpu > GPU_BUSY:
                val = (False, f"waiting - GPU busy ({gpu:.0f}%)")
    _cache.update(t=now, val=val, key=key)
    return val
