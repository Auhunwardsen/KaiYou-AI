"""
"Polite" background work: KaiYou's learning/maintenance never gets in the way of using the PC.

  * background_thread(): puts the *current thread* into Windows background mode
    (SetThreadPriority THREAD_MODE_BACKGROUND_BEGIN) - Microsoft documents this as lowering the thread's
    CPU scheduling, disk I/O and memory priority. On Linux it lowers just the worker's CPU priority.
  * background_child(): lowers priority at dedicated child startup.
  * ok_to_work(): False while a game/video is fullscreen or Windows is in "busy"/presentation mode
    (SHQueryUserNotificationState, plus a borderless-fullscreen window check), while FL Studio or another audio app is open (no risk of audio crackles),
    while the CPU is busy (> 40% over a short sample), while another program keeps the GPU busy (> 70%, any vendor:
    nvidia-smi, Windows GPU Engine counters or Linux sysfs), or while on battery.
  * Every reason is reported so the Activity tab can say why KaiYou is waiting.
"""
import ctypes
import os
import subprocess
import sys
import threading
import time
from collections import deque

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
# Matched on any OS by process name without ".exe" (versions and editions vary, so these are prefixes).
AUDIO_PREFIXES = ("fl64", "fl studio", "ableton live", "reaper", "studio one", "cubase", "nuendo", "bitwig",
                  "logic pro", "garageband", "pro tools", "ardour", "lmms", "obs64")
AUDIO_EXACT = {"fl", "obs", "reason"}  # short names: exact match only


def is_audio_app(name):
    stem = (name or "").lower()
    stem = stem[:-4] if stem.endswith(".exe") else stem
    return stem in AUDIO_EXACT or stem.startswith(AUDIO_PREFIXES)
CPU_BUSY = 40.0
GPU_BUSY = 70.0  # another program is using the GPU this much (a game window, a render): leave it alone
_cache = {"t": 0.0, "val": (True, "ok")}
_gpu_cache = {"t": 0.0, "val": None}
_audio_cache = {"t": 0.0, "val": None}


def background_thread(on=True):
    """Set Windows thread background mode, or lower Linux worker CPU priority.

    The return value reports Windows background mode changes. Linux priority
    is lowered for the lifetime of the worker thread.
    """
    if not IS_WIN:
        if on and sys.platform.startswith("linux"):
            try:
                # On Linux, PRIO_PROCESS with 0 addresses the calling thread.
                if os.getpriority(os.PRIO_PROCESS, 0) < 5:
                    os.setpriority(os.PRIO_PROCESS, 0, 5)
            except (AttributeError, OSError):
                pass
        return False
    try:
        k32 = ctypes.windll.kernel32
        k32.GetCurrentThread.restype = ctypes.c_void_p
        return bool(k32.SetThreadPriority(ctypes.c_void_p(k32.GetCurrentThread()),
                                          THREAD_MODE_BACKGROUND_BEGIN if on else THREAD_MODE_BACKGROUND_END))
    except Exception:
        return False


def background_child():
    """Lower priority once at startup in a dedicated child process."""
    if IS_WIN:
        background_thread()
    elif os.name == "posix":
        try:
            os.nice(5)
        except (AttributeError, OSError):
            pass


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


def _cpu_counters():
    """(total, idle) CPU time counters of the whole machine, or None where they cannot be read cheaply."""
    if IS_WIN:
        try:
            idle, kern, user = _FT(), _FT(), _FT()
            ctypes.windll.kernel32.GetSystemTimes(ctypes.byref(idle), ctypes.byref(kern), ctypes.byref(user))
            return _ft(kern) + _ft(user), _ft(idle)  # kernel time includes idle
        except Exception:
            return None
    try:
        with open("/proc/stat") as f:
            v = list(map(int, f.readline().split()[1:]))
        return sum(v), v[3] + (v[4] if len(v) > 4 else 0)
    except Exception:
        return None


def _cpu_delta_percent(a, b):
    return 100.0 * (1 - (b[1] - a[1]) / max(1, b[0] - a[0]))


def cpu_percent(sample=0.4):
    """CPU load 0-100 over a blocking sample of `sample` seconds (0.0 when it cannot be read)."""
    a = _cpu_counters()
    if a is None:
        return 0.0
    time.sleep(sample)
    b = _cpu_counters()
    return 0.0 if b is None else _cpu_delta_percent(a, b)


CPU_SAMPLE_EVERY = 1.0    # seconds between background readings (two counter reads, no process spawn)
CPU_MAX_AGE = 3.0         # a reading older than this is never trusted
CPU_SAMPLER_IDLE = 120.0  # the sampler thread ends when nobody asked for this long
_cpu_state = {"thread": None, "samples": deque(maxlen=3), "t": 0.0, "asked": 0.0}
_cpu_lock = threading.Lock()


def _cpu_sampler():
    prev = _cpu_counters()
    while prev is not None:
        time.sleep(CPU_SAMPLE_EVERY)
        now = _cpu_counters()
        t = time.monotonic()
        if now is None:
            break
        with _cpu_lock:
            _cpu_state["samples"].append(_cpu_delta_percent(prev, now))
            _cpu_state["t"] = t
            if t - _cpu_state["asked"] > CPU_SAMPLER_IDLE:
                _cpu_state["thread"] = None
                return
        prev = now
    with _cpu_lock:
        _cpu_state["thread"] = None
        _cpu_state["samples"].clear()


def cpu_percent_recent():
    """CPU load without blocking: the busiest of the last three one-second readings of a tiny background sampler
    (started on first use, ends itself when unused). A reading older than CPU_MAX_AGE is never used; then this
    falls back to a fresh blocking cpu_percent(), so a stale value cannot let work start under load."""
    now = time.monotonic()
    with _cpu_lock:
        _cpu_state["asked"] = now
        fresh = now - _cpu_state["t"] <= CPU_MAX_AGE and len(_cpu_state["samples"]) >= 2
        val = max(_cpu_state["samples"]) if fresh else None
        if _cpu_state["thread"] is None and _cpu_counters() is not None:
            th = threading.Thread(target=_cpu_sampler, name="kaiyou-cpu-sampler", daemon=True)
            _cpu_state.update(thread=th, t=0.0)
            _cpu_state["samples"].clear()
            th.start()
    return val if val is not None else cpu_percent()


POWER_SUPPLY_DIR = "/sys/class/power_supply"
_battery_cache = {"t": None, "val": False}


def linux_on_battery(root=POWER_SUPPLY_DIR):
    """True when a battery is discharging and no mains supply is online (sysfs; no process, a few tiny reads).
    False when unsure: desktops have no battery, odd layouts are ignored."""
    try:
        names = os.listdir(root)
    except OSError:
        return False
    discharging, mains = False, False
    for name in names:
        def read(key, name=name):
            try:
                with open(os.path.join(root, name, key), encoding="utf-8", errors="ignore") as f:
                    return f.read().strip()
            except OSError:
                return ""
        kind = read("type").lower()
        if read("scope").lower() == "device":
            continue  # the battery of a wireless mouse, keyboard or headset, not of this computer
        if kind == "battery":
            if read("status").lower() == "discharging":
                discharging = True
        elif kind in ("mains", "usb", "ups") and read("online") == "1":
            mains = True
    return discharging and not mains


def parse_pmset_batt(text):
    """True for `pmset -g batt` output that says the Mac draws from the battery, False for AC, None if unclear."""
    low = (text or "").lower()
    if "drawing from 'battery power'" in low:
        return True
    if "drawing from 'ac power'" in low or "drawing from 'ups power'" in low:
        return False
    return None


def _mac_on_battery(max_age=30.0):
    """macOS: `pmset -g batt` (ships with the system), asked at most every max_age seconds."""
    now = time.monotonic()
    if _battery_cache["t"] is not None and now - _battery_cache["t"] < max_age:
        return _battery_cache["val"]
    val = False
    try:
        out = subprocess.run(["pmset", "-g", "batt"], capture_output=True, text=True, timeout=3).stdout
        val = bool(parse_pmset_batt(out))
    except Exception:
        val = False
    _battery_cache.update(t=now, val=val)
    return val


def on_battery():
    if sys.platform == "darwin":
        return _mac_on_battery()
    if not IS_WIN:
        return linux_on_battery() if sys.platform.startswith("linux") else False
    try:
        class SPS(ctypes.Structure):
            _fields_ = [("ACLineStatus", ctypes.c_ubyte), ("BatteryFlag", ctypes.c_ubyte),
                        ("BatteryLifePercent", ctypes.c_ubyte), ("SystemStatusFlag", ctypes.c_ubyte),
                        ("BatteryLifeTime", ctypes.c_ulong), ("BatteryFullLifeTime", ctypes.c_ulong)]
        s = SPS()
        if ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(s)):
            # battery saver can also be switched on while plugged in
            return s.ACLineStatus == 0 or s.SystemStatusFlag == 1
    except Exception:
        pass
    return False


def running_audio_app():
    """Name of an open audio/DAW/streaming program, or None, on Windows, macOS and Linux. Uses psutil when
    installed (no subprocess); otherwise tasklist on Windows. Cached for 10 seconds so frequent callers
    (per-draft checks, dashboard) do not spawn a process each time."""
    now = time.time()
    if now - _audio_cache["t"] < 10:
        return _audio_cache["val"]
    found = None
    try:
        import psutil
        for p in psutil.process_iter(["name"]):
            name = p.info.get("name") or ""
            if is_audio_app(name):
                found = name.lower()
                break
    except ImportError:
        if IS_WIN:
            try:
                out = subprocess.run(["tasklist", "/FO", "CSV", "/NH"], capture_output=True, text=True, timeout=8,
                                     creationflags=NO_WINDOW).stdout
                for line in out.splitlines():
                    name = line.split('","')[0].strip('"')
                    if is_audio_app(name):
                        found = name.lower()
                        break
            except Exception:
                pass
    except Exception:
        pass
    _audio_cache.update(t=now, val=found)
    return found


class _PDH_FMT(ctypes.Structure):
    _fields_ = [("CStatus", ctypes.c_ulong), ("doubleValue", ctypes.c_double)]


class _PDH_ITEM(ctypes.Structure):
    _fields_ = [("szName", ctypes.c_wchar_p), ("FmtValue", _PDH_FMT)]


def _nvidia_percent():
    import shutil
    exe = shutil.which("nvidia-smi")
    if not exe:
        return None
    out = subprocess.run([exe, "--query-gpu=utilization.gpu", "--format=csv,noheader,nounits"],
                         capture_output=True, text=True, timeout=4, creationflags=NO_WINDOW).stdout
    vals = [float(x) for x in out.split() if x.replace(".", "", 1).isdigit()]
    return max(vals) if vals else None


def _windows_3d_percent(sample=0.5):
    """Busiest GPU's 3D engine load from Windows' own 'GPU Engine' counters (what Task Manager shows).
    Works for AMD, Intel, NVIDIA and any other WDDM driver; no subprocess."""
    pdh = ctypes.windll.pdh
    q, c = ctypes.c_void_p(), ctypes.c_void_p()
    if pdh.PdhOpenQueryW(None, None, ctypes.byref(q)):
        return None
    try:
        if pdh.PdhAddEnglishCounterW(q, r"\GPU Engine(*engtype_3D)\Utilization Percentage", None, ctypes.byref(c)):
            return None
        pdh.PdhCollectQueryData(q)
        time.sleep(sample)
        if pdh.PdhCollectQueryData(q):
            return None
        size, count = ctypes.c_ulong(0), ctypes.c_ulong(0)
        st = pdh.PdhGetFormattedCounterArrayW(c, 0x200, ctypes.byref(size), ctypes.byref(count), None) & 0xFFFFFFFF
        if st != 0x800007D2 or not size.value:  # PDH_MORE_DATA tells the buffer size
            return 0.0 if st == 0 else None
        buf = ctypes.create_string_buffer(size.value)
        if pdh.PdhGetFormattedCounterArrayW(c, 0x200, ctypes.byref(size), ctypes.byref(count), buf):
            return None
        items = ctypes.cast(buf, ctypes.POINTER(_PDH_ITEM))
        per_gpu = {}
        for i in range(count.value):
            luid = (items[i].szName or "").split("_phys_")[0]
            per_gpu[luid] = per_gpu.get(luid, 0.0) + max(0.0, items[i].FmtValue.doubleValue)
        return min(100.0, max(per_gpu.values())) if per_gpu else 0.0
    finally:
        pdh.PdhCloseQuery(q)


def _linux_sysfs_percent():
    """AMD and Intel (and others) on Linux expose gpu_busy_percent in sysfs."""
    import glob
    vals = []
    for path in glob.glob("/sys/class/drm/card*/device/gpu_busy_percent"):
        try:
            with open(path) as f:
                vals.append(float(f.read().strip()))
        except (OSError, ValueError):
            pass
    return max(vals) if vals else None


def gpu_percent(cache_seconds=20):
    """Busiest GPU's load 0-100 for any vendor, or None when it cannot be read. NVIDIA through nvidia-smi,
    otherwise Windows' GPU Engine counters (AMD, Intel, any) or Linux sysfs. Cached."""
    now = time.time()
    if now - _gpu_cache["t"] < cache_seconds:
        return _gpu_cache["val"]
    val = None
    for probe in (_nvidia_percent, _windows_3d_percent if IS_WIN else None,
                  _linux_sysfs_percent if sys.platform.startswith("linux") else None):
        if probe is None:
            continue
        try:
            val = probe()
        except Exception:
            val = None
        if val is not None:
            break
    _gpu_cache.update(t=now, val=val)
    return val

SHELL_CLASSES = {"Progman", "WorkerW", "Shell_TrayWnd", "Shell_SecondaryTrayWnd", "Windows.UI.Core.CoreWindow"}
WS_CAPTION = 0x00C00000
WS_MAXIMIZE = 0x01000000
WS_POPUP = 0x80000000
EDGE_SLACK = 2  # px; DPI virtualization can be off by one


class _RECT(ctypes.Structure):
    _fields_ = [("l", ctypes.c_long), ("t", ctypes.c_long), ("r", ctypes.c_long), ("b", ctypes.c_long)]


class _MONITORINFO(ctypes.Structure):
    _fields_ = [("cbSize", ctypes.c_ulong), ("rcMonitor", _RECT), ("rcWork", _RECT), ("dwFlags", ctypes.c_ulong)]


SHELL_PROGRAMS = {"explorer.exe", "shellexperiencehost.exe", "startmenuexperiencehost.exe", "searchhost.exe"}


def x11_state_is_fullscreen(text):
    """True when `xprop _NET_WM_STATE` output lists _NET_WM_STATE_FULLSCREEN."""
    if not isinstance(text, str):
        return False
    for line in text.splitlines():
        if line.startswith("_NET_WM_STATE") and "=" in line:
            if "_NET_WM_STATE_FULLSCREEN" in [a.strip() for a in line.split("=", 1)[1].split(",")]:
                return True
    return False


def parse_xprop_window(text):
    """(window id or None) from `xprop -root _NET_ACTIVE_WINDOW` output ('window id # 0x3a00007')."""
    if isinstance(text, str) and "#" in text:
        wid = text.rsplit("#", 1)[1].strip().split(",")[0].strip()
        if wid.startswith("0x") and int(wid, 16) != 0:
            return wid
    return None


_x11_cache = {"t": None, "val": None}


def _xprop(args):
    return subprocess.run(["xprop"] + args, capture_output=True, text=True, timeout=1.5).stdout


def x11_fullscreen_app(max_age=3.0, run=None):
    """Linux X11: name of the program whose active window has _NET_WM_STATE_FULLSCREEN, or None (also None when
    unsure: no DISPLAY, no xprop, Wayland-only session, any error). Two short xprop calls at most every max_age
    seconds, so it is cheap to poll. `run` replaces the xprop call in tests."""
    now = time.monotonic()
    use_cache = run is None
    if use_cache and _x11_cache["t"] is not None and now - _x11_cache["t"] < max_age:
        return _x11_cache["val"]
    val = None
    try:
        if run is None:
            import shutil
            if not os.environ.get("DISPLAY") or not shutil.which("xprop"):
                raise OSError("no X11")
            run = _xprop
        wid = parse_xprop_window(run(["-root", "_NET_ACTIVE_WINDOW"]))
        if wid:
            info = run(["-id", wid, "_NET_WM_STATE", "_NET_WM_PID", "WM_CLASS"])
            if x11_state_is_fullscreen(info):
                pid, cls = None, ""
                for line in info.splitlines():
                    if line.startswith("_NET_WM_PID") and "=" in line:
                        try:
                            pid = int(line.split("=", 1)[1].strip())
                        except ValueError:
                            pass
                    elif line.startswith("WM_CLASS") and "=" in line:
                        parts = [x.strip().strip('"') for x in line.split("=", 1)[1].split(",")]
                        cls = parts[-1] if parts else ""
                if pid != os.getpid():
                    name = ""
                    try:
                        import psutil
                        name = psutil.Process(pid).name() if pid else ""
                    except Exception:
                        pass
                    val = name or cls or "a fullscreen app"
    except Exception:
        val = None
    if use_cache:
        _x11_cache.update(t=now, val=val)
    return val


def fullscreen_app():
    """Name of the program whose borderless window fills its whole monitor (most games, fullscreen video), or None.
    Catches borderless-windowed games that Windows' own fullscreen state misses. Cheap: no subprocess on Windows,
    two short xprop calls every few seconds on Linux X11. macOS has no safe cheap check without extra permission
    prompts, so it answers None there."""
    if sys.platform.startswith("linux"):
        return x11_fullscreen_app()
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
        style = u.GetWindowLongW(h, -16) & 0xFFFFFFFF
        if style & WS_CAPTION == WS_CAPTION:  # normal or maximized window with a title bar
            return None
        if style & WS_MAXIMIZE and not style & WS_POPUP:  # maximized app with a custom title bar (Discord, Steam)
            return None
        r, mi = _RECT(), _MONITORINFO()
        mi.cbSize = ctypes.sizeof(_MONITORINFO)
        mon = u.MonitorFromWindow(h, 2)
        if not u.GetWindowRect(h, ctypes.byref(r)) or not mon or not u.GetMonitorInfoW(ctypes.c_void_p(mon), ctypes.byref(mi)):
            return None
        m = mi.rcMonitor
        s = EDGE_SLACK
        if not (r.l <= m.l + s and r.t <= m.t + s and r.r >= m.r - s and r.b >= m.b - s):
            return None
        pid = ctypes.c_ulong(0)
        u.GetWindowThreadProcessId(h, ctypes.byref(pid))
        if pid.value == os.getpid():
            return None
        try:
            import psutil
            name = psutil.Process(pid.value).name()
        except Exception:
            return "a fullscreen app"
        return None if name.lower() in SHELL_PROGRAMS else name  # Task View and similar Windows overlays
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


def user_needs_pc():
    """Why background work that already runs must stop now, or None. Unlike ok_to_work() it ignores processor and
    graphics load, because that work causes some itself."""
    state = _notification_state()
    if state in BUSY_STATES:
        return QUNS.get(state, "busy")
    full = fullscreen_app()
    if full:
        return f"{full} is fullscreen"
    if on_battery():
        return "on battery"
    app = running_audio_app()
    return f"{app} is open" if app else None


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
            cpu = cpu_percent_recent()
            gpu = gpu_percent(cache_seconds) if check_gpu else None
            if cpu > CPU_BUSY:
                val = (False, f"waiting - CPU busy ({cpu:.0f}%)")
            elif gpu is not None and gpu > GPU_BUSY:
                val = (False, f"waiting - GPU busy ({gpu:.0f}%)")
    _cache.update(t=now, val=val, key=key)
    return val
