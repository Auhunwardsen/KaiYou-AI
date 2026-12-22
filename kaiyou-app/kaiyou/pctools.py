"""KaiYou PC tools: fast, lightweight Windows helpers behind /pc, /top, /gpu, ...

Contract (see docs/architecture/ARCHITECTURE.md):
    COMMANDS: dict[name] -> {"usage": str, "desc": str, "group": "PC"}
    run(name, args="") -> {"text": markdown, "needs_confirm": bool, "confirm_cmd": str | None}

* Stdlib only. psutil is used when importable, but nothing needs it.
* Windows first (ctypes / winreg / subprocess with CREATE_NO_WINDOW). Everything
  still imports and runs on Linux, where it falls back to /proc or a short note.
* Destructive actions (clean, kill, power switch, boost) only act when the args
  end with the word "yes". Without it they preview and return needs_confirm=True.
* run() never raises. Errors come back as text.
"""
from __future__ import annotations

import csv
import fnmatch
import glob
import heapq
import io
import json
import os
import platform
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request

IS_WIN = os.name == "nt"

try:  # optional
    import psutil  # type: ignore
except Exception:  # pragma: no cover
    psutil = None

if IS_WIN:  # pragma: no cover - exercised on Windows only
    import ctypes
    from ctypes import wintypes
    import winreg
else:
    ctypes = None
    wintypes = None
    winreg = None

CREATE_NO_WINDOW = 0x08000000
DAY = 86400.0
HOME = os.path.expanduser("~")

# --------------------------------------------------------------------------- #
# Command table (consumed by commands.py and the GUI palette)
# --------------------------------------------------------------------------- #
COMMANDS: dict[str, dict] = {
    "pc":      {"usage": "/pc", "desc": "CPU, RAM, GPU, disks and top apps at a glance"},
    "top":     {"usage": "/top [n] [cpu]", "desc": "Biggest processes by RAM (or CPU)"},
    "gpu":     {"usage": "/gpu", "desc": "GPU load, temps, VRAM and which apps use it"},
    "big":     {"usage": "/big [path]", "desc": "Largest folders and files (8 s scan)"},
    "clean":   {"usage": "/clean [yes]", "desc": "Preview, then clear old temp files and crash dumps"},
    "startup": {"usage": "/startup", "desc": "Apps that start with Windows"},
    "find":    {"usage": "/find <name>", "desc": "Find files in Desktop, Documents, Downloads, Music..."},
    "open":    {"usage": "/open <app|path|url>", "desc": "Open an app (FL Studio too), a folder, a file, settings or a site"},
    "net":     {"usage": "/net", "desc": "Local IP, router, internet ping and DNS check"},
    "kill":    {"usage": "/kill <name|pid> [yes]", "desc": "Close a stuck app (asks first)"},
    "power":   {"usage": "/power [list|balanced|high|ultimate] [yes]", "desc": "Show or switch the power plan"},
    "sysinfo": {"usage": "/sysinfo", "desc": "Windows version, CPU, RAM, GPU, driver, board"},
    "updates": {"usage": "/updates", "desc": "App updates available through winget (never installs)"},
    "audio":   {"usage": "/audio", "desc": "Audio devices and ASIO drivers (Windows), with FL Studio tips"},
    "boost":   {"usage": "/boost [yes]", "desc": "Music session mode: free RAM/VRAM tips + High performance plan"},
}
for _v in COMMANDS.values():
    _v["group"] = "PC"

# --------------------------------------------------------------------------- #
# Small helpers
# --------------------------------------------------------------------------- #


def _res(text: str, confirm: str | None = None) -> dict:
    return {"text": text, "needs_confirm": bool(confirm), "confirm_cmd": confirm}


def _human(n: float | int | None) -> str:
    if n is None:
        return "?"
    n = float(n)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if abs(n) < 1024 or unit == "TB":
            return f"{n:.0f} {unit}" if unit in ("B", "KB") else f"{n:.1f} {unit}"
        n /= 1024
    return f"{n:.1f} TB"


def _cell(v) -> str:
    return str(v).replace("|", "\\|").replace("\n", " ")


def _table(headers: list[str], rows: list[list]) -> str:
    out = ["| " + " | ".join(headers) + " |", "|" + "|".join("---" for _ in headers) + "|"]
    out += ["| " + " | ".join(_cell(c) for c in r) + " |" for r in rows]
    return "\n".join(out)


def _bar(pct: float | None, width: int = 10) -> str:
    if pct is None:
        return ""
    full = int(round(max(0.0, min(100.0, pct)) / 100 * width))
    return "█" * full + "░" * (width - full)


def _split_yes(args: str) -> tuple[str, bool]:
    a = (args or "").strip()
    parts = a.split()
    if parts and parts[-1].lower() == "yes":
        return a[: a.lower().rfind("yes")].strip(), True
    return a, False


def _num(s) -> float | None:
    try:
        return float(str(s).strip().replace(",", "."))
    except (TypeError, ValueError):
        return None


def _short(path: str) -> str:
    try:
        if os.path.normcase(path).startswith(os.path.normcase(HOME)):
            return "~" + path[len(HOME):]
    except Exception:
        pass
    return path


def _decode(b: bytes) -> str:
    if not b:
        return ""
    try:
        return b.decode("utf-8")
    except UnicodeDecodeError:
        pass
    if IS_WIN:
        try:
            return b.decode("cp%d" % ctypes.windll.kernel32.GetOEMCP(), errors="replace")
        except Exception:
            pass
    return b.decode("latin-1", errors="replace")


def _sh(args: list[str], timeout: float = 5.0, merge_err: bool = False) -> tuple[int, str]:
    """Run a command quietly. Returns (returncode, stdout). -1 = not runnable, -2 = timeout."""
    kw = {}
    if IS_WIN:
        kw["creationflags"] = CREATE_NO_WINDOW
    try:
        p = subprocess.run(args, stdout=subprocess.PIPE,
                           stderr=subprocess.STDOUT if merge_err else subprocess.DEVNULL,
                           stdin=subprocess.DEVNULL, timeout=timeout, **kw)
        return p.returncode, _decode(p.stdout)
    except subprocess.TimeoutExpired:
        return -2, ""
    except Exception as e:
        return -1, str(e)


def _ps(script: str, timeout: float = 8.0) -> tuple[int, str]:
    """Run a PowerShell snippet (Windows) with UTF-8 output."""
    exe = shutil.which("powershell") or shutil.which("pwsh")
    if not exe:
        return -1, ""
    return _sh([exe, "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command",
                "[Console]::OutputEncoding=[Text.Encoding]::UTF8;" + script], timeout)


class _Bg:
    """Run fn in a daemon thread; .get() waits (bounded) for the result."""

    def __init__(self, fn, *a):
        self.val = None
        self._t = threading.Thread(target=self._go, args=(fn, a), daemon=True)
        self._t.start()

    def _go(self, fn, a):
        try:
            self.val = fn(*a)
        except Exception:
            self.val = None

    def get(self, timeout: float = 10.0):
        self._t.join(timeout)
        return self.val


def _reg_get(hive, path: str, name: str, default=None):
    if not winreg:
        return default
    try:
        with winreg.OpenKey(hive, path) as k:
            return winreg.QueryValueEx(k, name)[0]
    except OSError:
        return default


# --------------------------------------------------------------------------- #
# System probes
# --------------------------------------------------------------------------- #
if IS_WIN:  # pragma: no cover
    class _MEMSTAT(ctypes.Structure):
        _fields_ = [("dwLength", wintypes.DWORD), ("dwMemoryLoad", wintypes.DWORD),
                    ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                    ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                    ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                    ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]


def _cpu_times():
    """(idle, total) counters, or None."""
    if IS_WIN:
        idle, kern, user = wintypes.FILETIME(), wintypes.FILETIME(), wintypes.FILETIME()
        if not ctypes.windll.kernel32.GetSystemTimes(ctypes.byref(idle), ctypes.byref(kern), ctypes.byref(user)):
            return None

        def f(ft):
            return (ft.dwHighDateTime << 32) | ft.dwLowDateTime
        return f(idle), f(kern) + f(user)  # kernel time includes idle time
    try:
        with open("/proc/stat") as fh:
            vals = [int(x) for x in fh.readline().split()[1:9]]
        return vals[3] + (vals[4] if len(vals) > 4 else 0), sum(vals)
    except Exception:
        return None


def _cpu_percent(interval: float = 0.3) -> float | None:
    a = _cpu_times()
    if a is None:
        return psutil.cpu_percent(interval=interval) if psutil else None
    time.sleep(interval)
    b = _cpu_times()
    if b is None:
        return None
    di, dt = b[0] - a[0], b[1] - a[1]
    return max(0.0, min(100.0, 100.0 * (1 - di / dt))) if dt > 0 else 0.0


def _mem() -> tuple[int, int] | None:
    """(total, available) bytes."""
    if IS_WIN:
        m = _MEMSTAT()
        m.dwLength = ctypes.sizeof(_MEMSTAT)
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m)):
            return m.ullTotalPhys, m.ullAvailPhys
    if psutil:
        v = psutil.virtual_memory()
        return v.total, v.available
    try:
        info = {}
        with open("/proc/meminfo") as fh:
            for line in fh:
                k, _, rest = line.partition(":")
                info[k] = int(rest.split()[0]) * 1024
        return info["MemTotal"], info.get("MemAvailable", info.get("MemFree", 0))
    except Exception:
        return None


def _uptime() -> float | None:
    if IS_WIN:
        f = ctypes.windll.kernel32.GetTickCount64
        f.restype = ctypes.c_ulonglong
        return f() / 1000.0
    try:
        with open("/proc/uptime") as fh:
            return float(fh.read().split()[0])
    except Exception:
        return None


def _fmt_dur(sec: float | None) -> str:
    if sec is None:
        return "?"
    sec = int(sec)
    d, h, m = sec // 86400, sec % 86400 // 3600, sec % 3600 // 60
    return (f"{d}d " if d else "") + (f"{h}h " if d or h else "") + f"{m}m"


def _drives() -> list[tuple[str, int, int, int]]:
    """[(root, total, used, free)] for fixed drives."""
    out = []
    if IS_WIN:
        k = ctypes.windll.kernel32
        mask = k.GetLogicalDrives()
        for i in range(26):
            if mask >> i & 1:
                root = f"{chr(65 + i)}:\\"
                if k.GetDriveTypeW(ctypes.c_wchar_p(root)) == 3:  # DRIVE_FIXED
                    try:
                        u = shutil.disk_usage(root)
                        out.append((root, u.total, u.used, u.free))
                    except OSError:
                        pass
        return out
    seen = set()
    for root in ("/", HOME):
        try:
            dev = os.stat(root).st_dev
            if dev in seen:
                continue
            seen.add(dev)
            u = shutil.disk_usage(root)
            out.append((root, u.total, u.used, u.free))
        except OSError:
            pass
    return out


def _procs() -> list[tuple[int, str, int]]:
    """[(pid, name, working-set bytes)]."""
    out: list[tuple[int, str, int]] = []
    if psutil:
        for p in psutil.process_iter(["pid", "name", "memory_info"]):
            try:
                mi = p.info.get("memory_info")
                out.append((p.info["pid"], p.info.get("name") or "?", mi.rss if mi else 0))
            except Exception:
                pass
        return out
    if IS_WIN:
        _, txt = _sh(["tasklist", "/FO", "CSV", "/NH"], 10)
        for row in csv.reader(io.StringIO(txt)):
            if len(row) >= 5:
                try:
                    pid = int(row[1])
                except ValueError:
                    continue
                digits = re.sub(r"\D", "", row[4])
                out.append((pid, row[0], int(digits) * 1024 if digits else 0))
        return out
    page = os.sysconf("SC_PAGE_SIZE") if hasattr(os, "sysconf") else 4096
    try:
        pids = [d for d in os.listdir("/proc") if d.isdigit()]
    except OSError:
        return out
    for d in pids:
        try:
            with open(f"/proc/{d}/comm") as fh:
                name = fh.read().strip()
            with open(f"/proc/{d}/statm") as fh:
                rss = int(fh.read().split()[1]) * page
            out.append((int(d), name, rss))
        except Exception:
            pass
    return out


def _agg(procs) -> list[list]:
    """Group same-name processes: [[name, total_mem, count, [pids]], ...] by RAM desc."""
    d: dict[str, list] = {}
    for pid, name, mem in procs:
        if pid in (0,) or name.lower() in ("system idle process", "idle"):
            continue
        e = d.setdefault(name.lower(), [name, 0, 0, []])
        e[1] += mem
        e[2] += 1
        e[3].append(pid)
    return sorted(d.values(), key=lambda e: -e[1])


_NVSMI: list = []


def _nvsmi() -> str | None:
    if not _NVSMI:
        p = shutil.which("nvidia-smi")
        if not p and IS_WIN:
            for c in (os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32", "nvidia-smi.exe"),
                      r"C:\Program Files\NVIDIA Corporation\NVSMI\nvidia-smi.exe"):
                if os.path.isfile(c):
                    p = c
                    break
        _NVSMI.append(p)
    return _NVSMI[0]


def _nv_query(fields: str, kind: str = "gpu") -> list[list[str]]:
    exe = _nvsmi()
    if not exe:
        return []
    rc, txt = _sh([exe, f"--query-{kind}={fields}", "--format=csv,noheader,nounits"], 6)
    if rc != 0:
        return []
    return [[x.strip() for x in line.split(",")] for line in txt.strip().splitlines() if line.strip()]


GPU_Q = "name,utilization.gpu,memory.used,memory.total,temperature.gpu,power.draw"


def _gpus() -> list[dict]:
    out = []
    for p in _nv_query(GPU_Q):
        if len(p) >= 6:
            out.append({"name": p[0], "util": _num(p[1]), "mem_used": _num(p[2]), "mem_total": _num(p[3]),
                        "temp": _num(p[4]), "power": _num(p[5])})
    return out


def _ollama_loaded() -> list[dict] | None:
    """Models Ollama currently holds in memory (None = Ollama not reachable)."""
    try:
        with urllib.request.urlopen("http://127.0.0.1:11434/api/ps", timeout=1.0) as r:
            return json.loads(r.read().decode("utf-8")).get("models") or []
    except Exception:
        return None


# --------------------------------------------------------------------------- #
# /pc
# --------------------------------------------------------------------------- #
MUSIC_PROCS = {"fl64.exe", "fl.exe", "ilbridge.exe", "fl studio", "audiodg.exe", "asio4all", "ableton live",
               "reaper.exe", "studio one.exe", "splice.exe", "kontakt.exe", "native access.exe", "serum.exe",
               "vstbridge.exe", "ilbridge64.exe"}
SYSTEM_PROCS = {"system", "registry", "memory compression", "csrss.exe", "wininit.exe", "winlogon.exe",
                "lsass.exe", "services.exe", "smss.exe", "svchost.exe", "dwm.exe", "explorer.exe",
                "msmpeng.exe", "searchhost.exe", "fontdrvhost.exe", "sihost.exe", "ctfmon.exe",
                "runtimebroker.exe", "startmenuexperiencehost.exe", "textinputhost.exe", "secure system",
                "systemd", "init", "kthreadd", "python.exe", "pythonw.exe", "python3", "ollama.exe",
                "ollama", "ollama app.exe", "ollama_llama_server.exe", "kaiyou.exe"}


def cmd_pc(args: str = "") -> dict:
    procs_job = _Bg(_procs)
    gpu_job = _Bg(_gpus)
    cpu = _cpu_percent(0.3)
    mem = _mem()
    drives = _drives()
    up = _uptime()
    gpus = gpu_job.get(6) or []
    agg = _agg(procs_job.get(10) or [])

    rows = []
    issues = []
    rows.append(["**CPU**", f"{_bar(cpu)} {cpu:.0f}%" if cpu is not None else "?"])
    if cpu is not None and cpu > 85:
        issues.append(f"CPU is busy ({cpu:.0f}%). Check `/top cpu`.")
    if mem:
        total, avail = mem
        used = total - avail
        pct = used / total * 100 if total else 0
        rows.append(["**RAM**", f"{_bar(pct)} {_human(used)} / {_human(total)} ({pct:.0f}%)"])
        if pct > 85:
            hog = next((a for a in agg if a[0].lower() not in SYSTEM_PROCS | MUSIC_PROCS), None)
            issues.append(f"RAM is at {pct:.0f}%." + (f" Closing **{hog[0]}** would free ~{_human(hog[1])}." if hog else ""))
    for g in gpus:
        vram = ""
        if g["mem_used"] is not None and g["mem_total"]:
            vp = g["mem_used"] / g["mem_total"] * 100
            vram = f" · VRAM {g['mem_used'] / 1024:.1f}/{g['mem_total'] / 1024:.1f} GB"
            if vp > 90:
                issues.append(f"VRAM is {vp:.0f}% full. `/unload` frees KaiYou's model.")
        bits = [g["name"], f"{g['util']:.0f}%" if g["util"] is not None else None]
        tail = " · ".join(b for b in bits if b) + vram
        if g["temp"] is not None:
            tail += f" · {g['temp']:.0f}°C"
            if g["temp"] >= 83:
                issues.append(f"GPU is hot ({g['temp']:.0f}°C). Check airflow and fan curve.")
        if g["power"] is not None:
            tail += f" · {g['power']:.0f} W"
        rows.append(["**GPU**", tail])
    if not gpus:
        for line in _generic_gpu_lines():
            rows.append(["**GPU**", line])
    for root, total, used, free in drives:
        pct = used / total * 100 if total else 0
        rows.append([f"**{root}**", f"{_bar(pct)} {_human(free)} free of {_human(total)}"])
        if total and free / total < 0.10:
            issues.append(f"{root} is almost full ({_human(free)} free). Try `/big` or `/clean`.")
    rows.append(["**Uptime**", _fmt_dur(up)])
    if up and up > 7 * DAY:
        issues.append(f"Up for {_fmt_dur(up)}. A restart can clear leaks and pending updates.")

    top = ", ".join(f"{a[0]}" + (f" ×{a[2]}" if a[2] > 1 else "") + f" {_human(a[1])}" for a in agg[:5])
    verdict = "\n".join(f"- Warning: {i}" for i in issues) if issues else "All good."
    text = f"### PC at a glance\n{_table(['', ''], rows)}\n\n**Top RAM:** {top or 'n/a'}\n\n**Verdict:**\n{verdict}"
    return _res(text)


# --------------------------------------------------------------------------- #
# /top
# --------------------------------------------------------------------------- #
def cmd_top(args: str = "") -> dict:
    n, by_cpu = 10, False
    for tok in args.lower().split():
        if tok.isdigit():
            n = max(1, min(50, int(tok)))
        elif tok in ("cpu", "c"):
            by_cpu = True
    note = ""
    if by_cpu:
        if not psutil:
            note = "\n\n_CPU sorting needs psutil (`pip install psutil`). Showing RAM instead._"
        else:
            procs = []
            for p in psutil.process_iter(["pid", "name"]):
                try:
                    if p.info["pid"] == 0:
                        continue
                    p.cpu_percent(None)
                    procs.append(p)
                except Exception:
                    pass
            time.sleep(0.5)
            ncpu = psutil.cpu_count() or 1
            d: dict[str, list] = {}
            for p in procs:
                try:
                    c = p.cpu_percent(None) / ncpu
                    m = p.memory_info().rss
                except Exception:
                    continue
                e = d.setdefault((p.info["name"] or "?").lower(), [p.info["name"] or "?", 0.0, 0, 0])
                e[1] += c
                e[2] += 1
                e[3] += m
            rows = sorted(d.values(), key=lambda e: -e[1])[:n]
            return _res(f"### Top {n} by CPU (0.5 s sample)\n" + _table(
                ["#", "Process", "Count", "CPU", "RAM"],
                [[i + 1, r[0], r[2], f"{r[1]:.1f}%", _human(r[3])] for i, r in enumerate(rows)]))
    agg = _agg(_procs())
    mem = _mem()
    total = mem[0] if mem else 0
    rows = [[i + 1, a[0], a[2], _human(a[1]), f"{a[1] / total * 100:.1f}%" if total else ""]
            for i, a in enumerate(agg[:n])]
    return _res(f"### Top {n} by RAM\n" + _table(["#", "Process", "Count", "RAM", "% of RAM"], rows)
                + "\n\n_Close one with `/kill <name>`._" + note)


# --------------------------------------------------------------------------- #
# /gpu
# --------------------------------------------------------------------------- #
def _generic_gpu_lines() -> list[str]:
    """Any vendor (AMD, Intel, Apple, NVIDIA without nvidia-smi): name and VRAM from hwprofile, load from the OS."""
    try:
        from . import hwprofile, polite
        gpus = hwprofile.detect().get("gpus") or []
        load = polite.gpu_percent()
    except Exception:
        return ["not detected"]
    if not gpus:
        return ["no GPU detected (CPU only)"]
    out = []
    for g in sorted(gpus, key=lambda g: (bool(g.get("integrated")), -(g.get("vram_gb") or 0))):  # discrete first
        tail = g.get("name") or "GPU"
        if g.get("vram_gb"):
            tail += f" · {g['vram_gb']:g} GB" + (" shared" if g.get("integrated") else "")
        out.append(tail)
    if load is not None:
        out.append(f"busiest GPU {_bar(load)} {load:.0f}%")
    return out


def cmd_gpu(args: str = "") -> dict:
    exe = _nvsmi()
    if not exe:  # AMD, Intel, Apple or a missing NVIDIA tool: still report what every OS can tell us
        lines = _generic_gpu_lines()
        lm = _ollama_loaded()
        extra = ("\n\nKaiYou's model is loaded: " + ", ".join(str(m.get("name")) for m in lm) + ". `/unload` frees it."
                 if lm else "")
        return _res("### GPU\n" + "\n".join(f"- {x}" for x in lines) +
                    "\n\n_Temperatures, clocks and per-app VRAM need the vendor tool (nvidia-smi for NVIDIA)._" + extra)
    fields = ("name,driver_version,utilization.gpu,memory.used,memory.total,temperature.gpu,"
              "power.draw,power.limit,fan.speed,clocks.gr,clocks.mem,pstate")
    rows = _nv_query(fields)
    if not rows:
        return _res("`nvidia-smi` did not answer. Is the NVIDIA driver working?")
    parts = []
    for p in rows:
        p += [""] * (12 - len(p))
        used, tot = _num(p[3]), _num(p[4])
        parts.append(f"### {p[0]}\n" + _table(["", ""], [
            ["Load", f"{_bar(_num(p[2]))} {p[2]}%"],
            ["VRAM", f"{_bar(used / tot * 100 if used is not None and tot else None)} {p[3]} / {p[4]} MiB"],
            ["Temp", f"{p[5]} °C"], ["Power", f"{p[6]} / {p[7]} W"], ["Fan", f"{p[8]} %"],
            ["Clocks", f"core {p[9]} MHz · mem {p[10]} MHz"], ["State", p[11]], ["Driver", p[1]]]))
    apps = []
    for a in _nv_query("pid,process_name,used_memory", "compute-apps"):
        if len(a) >= 3:
            apps.append([a[0], os.path.basename(a[1]), (a[2] + " MiB") if _num(a[2]) is not None else "n/a"])
    if not apps:  # WDDM: parse the process table of plain nvidia-smi
        _, txt = _sh([exe], 6)
        for m in re.finditer(r"^\|\s+\d+\s+\S+\s+\S+\s+(\d+)\s+([CG+]+)\s+(.+?)\s+(\d+MiB|N/A)\s+\|\s*$", txt, re.M):
            apps.append([m.group(1), os.path.basename(m.group(3).strip()), m.group(4)])
    if apps:
        parts.append("**Apps on the GPU**\n" + _table(["PID", "Process", "VRAM"], apps[:20]))
    lm = _ollama_loaded()
    if lm:
        names = ", ".join(f"{m.get('name')} ({_human(m.get('size_vram', 0))} VRAM)" for m in lm)
        parts.append(f"KaiYou's model is loaded: {names}. Run `/unload` before a heavy game or audio session.")
    else:
        parts.append("_Tip: `/unload` frees KaiYou's model from VRAM before a heavy game or audio session._")
    return _res("\n\n".join(parts))


# --------------------------------------------------------------------------- #
# Filesystem walking (never follows symlinks / junctions)
# --------------------------------------------------------------------------- #
_REPARSE_LINK_TAGS = {0xA0000003, 0xA000000C}  # mount point (junction), symlink
_CLOUD_ATTRS = 0x400000 | 0x1000  # RECALL_ON_DATA_ACCESS | OFFLINE (OneDrive online-only)


def _is_link(entry) -> bool:
    try:
        if entry.is_symlink():
            return True
        if hasattr(entry, "is_junction") and entry.is_junction():
            return True
        if IS_WIN:
            st = entry.stat(follow_symlinks=False)
            if getattr(st, "st_reparse_tag", 0) in _REPARSE_LINK_TAGS:
                return True
    except OSError:
        return True
    return False


SKIP_DIRS = {"$recycle.bin", "system volume information", "windows", "$windows.~bt", "$windows.~ws",
             "config.msi", "recovery", "winsxs", "proc", "sys", "dev", "run"}


def _clean_arg_path(args: str) -> str:
    p = args.strip().strip('"').strip("'")
    return os.path.abspath(os.path.expandvars(os.path.expanduser(p))) if p else HOME


def cmd_big(args: str = "", budget: float = 8.0) -> dict:
    root = _clean_arg_path(args)
    if not os.path.isdir(root):
        return _res(f"Folder not found: `{root}`")
    deadline = time.monotonic() + budget
    top_files: list[tuple[int, str]] = []
    sizes: dict[str, int] = {}
    stacks: dict[str, list[str]] = {}
    root_files = 0
    counters = {"files": 0, "denied": 0}

    def push_file(sz, path):
        if len(top_files) < 12:
            heapq.heappush(top_files, (sz, path))
        elif sz > top_files[0][0]:
            heapq.heapreplace(top_files, (sz, path))

    def file_size(e):
        st = e.stat(follow_symlinks=False)
        if getattr(st, "st_file_attributes", 0) & _CLOUD_ATTRS:
            return 0
        return st.st_size

    try:
        with os.scandir(root) as it:
            for e in it:
                try:
                    if e.is_dir(follow_symlinks=False):
                        if not _is_link(e) and e.name.lower() not in SKIP_DIRS:
                            sizes[e.path] = 0
                            stacks[e.path] = [e.path]
                    elif e.is_file(follow_symlinks=False) and not e.is_symlink():
                        sz = file_size(e)
                        root_files += sz
                        counters["files"] += 1
                        push_file(sz, e.path)
                except OSError:
                    pass
    except OSError as ex:
        return _res(f"Can't read `{root}`: {ex}")

    finished = True
    active = list(stacks)
    while active:  # round-robin so a time-out still gives fair partial sizes
        if time.monotonic() > deadline:
            finished = False
            break
        nxt = []
        for top in active:
            st_ = stacks[top]
            if not st_:
                continue
            d = st_.pop()
            try:
                with os.scandir(d) as it:
                    for e in it:
                        try:
                            if e.is_dir(follow_symlinks=False):
                                if not _is_link(e) and e.name.lower() not in SKIP_DIRS:
                                    st_.append(e.path)
                            elif e.is_file(follow_symlinks=False) and not e.is_symlink():
                                sz = file_size(e)
                                sizes[top] += sz
                                counters["files"] += 1
                                push_file(sz, e.path)
                        except OSError:
                            pass
            except OSError:
                counters["denied"] += 1
            if st_:
                nxt.append(top)
            if time.monotonic() > deadline:
                finished = False
                break
        if not finished:
            break
        active = nxt

    folders = sorted(sizes.items(), key=lambda kv: -kv[1])[:12]
    total = sum(sizes.values()) + root_files
    out = [f"### Biggest in `{_short(root)}`  ({_human(total)} scanned, {counters['files']:,} files)"]
    if folders:
        out.append(_table(["Folder", "Size"], [[os.path.basename(p) or p, _human(s)] for p, s in folders]))
    if top_files:
        tf = sorted(top_files, reverse=True)[:10]
        out.append("**Largest files**\n" + _table(["File", "Size", "Where"],
                                                    [[os.path.basename(p), _human(s), _short(os.path.dirname(p))] for s, p in tf]))
    if not finished:
        out.append(f"_Stopped after {budget:.0f} s, so sizes are partial (at least this much). "
                   f"Run `/big <folder>` on a subfolder to dig deeper._")
    if counters["denied"]:
        out.append(f"_{counters['denied']} folders were skipped (no access)._")
    return _res("\n\n".join(out))


# --------------------------------------------------------------------------- #
# /clean
# --------------------------------------------------------------------------- #
def _clean_targets() -> list[tuple[str, str]]:
    """Folders /clean may empty (old files only). Tests monkeypatch this."""
    if not IS_WIN:
        return []
    t = []
    temp = os.environ.get("TEMP") or tempfile.gettempdir()
    t.append(("Your temp files", temp))
    t.append(("Windows temp", os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "Temp")))
    la = os.environ.get("LOCALAPPDATA")
    if la:
        t.append(("Crash dumps", os.path.join(la, "CrashDumps")))
    seen, out = set(), []
    for label, p in t:
        k = os.path.normcase(os.path.abspath(p))
        if k not in seen and os.path.isdir(p):
            seen.add(k)
            out.append((label, p))
    return out


def _browser_caches() -> list[tuple[str, str]]:
    """Listed only, never deleted (clear them from the browser's settings)."""
    if not IS_WIN:
        return []
    la = os.environ.get("LOCALAPPDATA", "")
    out = []
    for label, pat in (("Chrome", r"Google\Chrome\User Data\*\Cache"), ("Edge", r"Microsoft\Edge\User Data\*\Cache"),
                       ("Brave", r"BraveSoftware\Brave-Browser\User Data\*\Cache"),
                       ("Firefox", r"Mozilla\Firefox\Profiles\*\cache2")):
        for p in glob.glob(os.path.join(la, pat)):
            out.append((label, p))
    return out


def _age_ts(st) -> float:
    """Newest of modified / created, so freshly extracted files with old mtimes count as new."""
    if IS_WIN:  # st_ctime is the creation time on Windows
        return max(st.st_mtime, getattr(st, "st_birthtime", 0) or 0, st.st_ctime)
    return st.st_mtime  # on Linux st_ctime is inode-change time, not creation


def _scan_tree(root: str, deadline: float, min_age: float = DAY):
    """Walk root without following links. Returns (files, dirs, total_size, timed_out)
    files = [(path, size, is_old)], dirs = [(path, is_old)] (root excluded)."""
    now = time.time()
    files, dirs, total = [], [], 0
    stack = [root]
    while stack:
        if time.monotonic() > deadline:
            return files, dirs, total, True
        d = stack.pop()
        try:
            it = os.scandir(d)
        except OSError:
            continue
        with it:
            for e in it:
                try:
                    if _is_link(e):
                        continue
                    st = e.stat(follow_symlinks=False)
                    old = now - _age_ts(st) > min_age
                    if e.is_dir(follow_symlinks=False):
                        dirs.append((e.path, old))
                        stack.append(e.path)
                    elif e.is_file(follow_symlinks=False):
                        files.append((e.path, st.st_size, old))
                        total += st.st_size
                except OSError:
                    pass
    return files, dirs, total, False


def _dir_size(path: str, deadline: float) -> int:
    return _scan_tree(path, deadline)[2]


def cmd_clean(args: str = "") -> dict:
    _, yes = _split_yes(args)
    targets = _clean_targets()
    if not targets:
        return _res("`/clean` clears Windows temp folders and crash dumps. "
                    "Nothing to clean on this system." if not IS_WIN else "No temp folders found.")
    deadline = time.monotonic() + 8.0
    if not yes:
        rows, reclaim, any_old = [], 0, 0
        timed = False
        for label, p in targets:
            files, _dirs, total, to = _scan_tree(p, deadline)
            timed |= to
            old = [f for f in files if f[2]]
            osz = sum(f[1] for f in old)
            reclaim += osz
            any_old += len(old)
            rows.append([label, _short(p), f"{len(files):,}", _human(total), f"**{_human(osz)}**"])
        text = ("### Clean preview\n" + _table(["Where", "Folder", "Files", "Total", "Reclaimable"], rows)
                + f"\n\n**{_human(reclaim)}** in {any_old:,} files older than 24 h can go. "
                  "Newer and in-use files are left alone. Nothing has been deleted yet. "
                  "Deleted temp files cannot be restored (programs recreate what they need); "
                  "/changes will list what was cleared.")
        bc = _browser_caches()
        if bc:
            bdl = time.monotonic() + 3.0
            text += "\n\n**Browser caches** (not touched; clear them in the browser's settings):\n" + _table(
                ["Browser", "Cache", "Size"], [[b, _short(p), _human(_dir_size(p, bdl))] for b, p in bc[:6]])
        if timed:
            text += "\n\n_Scan hit the time limit; real numbers may be higher._"
        text += "\n\nType **`/clean yes`** to delete them."
        return _res(text, "/clean yes")

    rows, freed_all, skipped_all = [], 0, 0
    for label, p in targets:
        files, dirs, _total, _ = _scan_tree(p, deadline + 20)
        freed = deleted = skipped = 0
        for path, size, old in files:
            if not old:
                continue
            try:
                if os.path.islink(path):
                    continue
                os.remove(path)
                freed += size
                deleted += 1
            except OSError:
                skipped += 1  # locked / in use / no permission
        for d, old in sorted(dirs, key=lambda x: -len(x[0])):
            if old:
                try:
                    if not os.path.islink(d):
                        os.rmdir(d)  # only succeeds when empty
                except OSError:
                    pass
        freed_all += freed
        skipped_all += skipped
        rows.append([label, f"{deleted:,}", _human(freed), f"{skipped:,}"])
        if deleted:
            try:
                from kaiyou import journal
                journal.record("clean", f"Cleared {deleted:,} old temp file(s) from {label} ({_human(freed)}); "
                               "cannot be undone, they rebuild themselves",
                               {"type": "cleared", "what": label, "bytes": freed})
            except Exception:
                pass
    return _res("### Cleaned\n" + _table(["Where", "Deleted", "Freed", "Skipped (in use)"], rows)
                + f"\n\nFreed **{_human(freed_all)}** in total."
                + (" Skipped files are in use; a restart releases most of them." if skipped_all else ""))


# --------------------------------------------------------------------------- #
# /startup
# --------------------------------------------------------------------------- #
def _exe_of(cmdline: str) -> str:
    c = (cmdline or "").strip()
    m = re.match(r'^"([^"]+)"', c) or re.match(r"^(.+?\.exe)\b", c, re.I) or re.match(r"^(\S+)", c)
    return os.path.basename(m.group(1)) if m else c


def _approved() -> dict[str, bool]:
    """StartupApproved values: name -> enabled?"""
    res: dict[str, bool] = {}
    if not winreg:
        return res
    base = r"Software\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved"
    for hive in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
        for sub in ("Run", "Run32", "StartupFolder"):
            try:
                with winreg.OpenKey(hive, base + "\\" + sub) as k:
                    i = 0
                    while True:
                        try:
                            name, data, _ = winreg.EnumValue(k, i)
                        except OSError:
                            break
                        i += 1
                        if isinstance(data, (bytes, bytearray)) and data:
                            res[name.lower()] = not (data[0] & 1)
            except OSError:
                pass
    return res


def cmd_startup(args: str = "") -> dict:
    rows = []
    ap = _approved()
    if IS_WIN:
        keys = [(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Run", "You · Run"),
                (winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\RunOnce", "You · RunOnce"),
                (winreg.HKEY_LOCAL_MACHINE, r"Software\Microsoft\Windows\CurrentVersion\Run", "All users · Run"),
                (winreg.HKEY_LOCAL_MACHINE, r"Software\Microsoft\Windows\CurrentVersion\RunOnce", "All users · RunOnce"),
                (winreg.HKEY_LOCAL_MACHINE, r"Software\WOW6432Node\Microsoft\Windows\CurrentVersion\Run", "All users · Run (32-bit)")]
        for hive, path, where in keys:
            try:
                with winreg.OpenKey(hive, path) as k:
                    i = 0
                    while True:
                        try:
                            name, data, _ = winreg.EnumValue(k, i)
                        except OSError:
                            break
                        i += 1
                        state = ap.get(name.lower())
                        rows.append([name, _exe_of(str(data)), where,
                                     "on" if state in (None, True) else "**off**"])
            except OSError:
                pass
        folders = [(os.path.join(os.environ.get("APPDATA", ""), r"Microsoft\Windows\Start Menu\Programs\Startup"), "You · Startup folder"),
                   (os.path.join(os.environ.get("ProgramData", r"C:\ProgramData"), r"Microsoft\Windows\Start Menu\Programs\StartUp"), "All users · Startup folder")]
    else:
        folders = [(os.path.join(HOME, ".config", "autostart"), "autostart"), ("/etc/xdg/autostart", "system autostart")]
    for folder, where in folders:
        try:
            for e in os.scandir(folder):
                if e.name.lower() in ("desktop.ini",) or not e.is_file():
                    continue
                launches = e.name
                if e.name.endswith(".desktop"):
                    try:
                        with open(e.path, encoding="utf-8", errors="replace") as fh:
                            m = re.search(r"^Exec=(.*)$", fh.read(), re.M)
                            launches = _exe_of(m.group(1)) if m else e.name
                    except OSError:
                        pass
                state = ap.get(e.name.lower())
                rows.append([os.path.splitext(e.name)[0], launches, where, "on" if state in (None, True) else "**off**"])
        except OSError:
            pass
    if not rows:
        return _res("No startup entries found.")
    tip = ("\n\n_To turn one off: **Task Manager → Startup apps** → right-click → Disable "
           "(or `/open taskmgr`). Fewer startup apps = faster boot and more free RAM for FL Studio._") if IS_WIN else ""
    return _res(f"### Startup apps ({len(rows)})\n" + _table(["Name", "Launches", "Where", "State"], rows) + tip)


# --------------------------------------------------------------------------- #
# /find
# --------------------------------------------------------------------------- #
_FIND_SKIP = {"node_modules", "__pycache__", ".git", "appdata", "$recycle.bin", ".cache", "site-packages"}


def _find_roots() -> list[str]:
    names = ["Desktop", "Documents", "Downloads", "Music", "Pictures", "Videos"]
    roots = [os.path.join(HOME, n) for n in names]
    for od in {os.environ.get("OneDrive") or "", os.environ.get("OneDriveConsumer") or "", os.path.join(HOME, "OneDrive")}:
        if od and os.path.isdir(od):
            roots += [os.path.join(od, n) for n in names]
    seen, out = set(), []
    for r in roots:
        k = os.path.normcase(os.path.abspath(r))
        if k not in seen and os.path.isdir(r):
            seen.add(k)
            out.append(r)
    return out


def cmd_find(args: str = "", budget: float = 6.0, roots: list[str] | None = None) -> dict:
    q = args.strip().strip('"').lower()
    if not q:
        return _res("Usage: `/find <name>`, e.g. `/find 808` or `/find *.flp`")
    roots = roots if roots is not None else _find_roots()
    wild = any(c in q for c in "*?[")
    deadline = time.monotonic() + budget
    hits: list[tuple[float, str, int, bool]] = []
    timed = False
    stack = list(reversed(roots))
    while stack:
        if time.monotonic() > deadline:
            timed = True
            break
        d = stack.pop()
        try:
            it = os.scandir(d)
        except OSError:
            continue
        with it:
            for e in it:
                try:
                    is_dir = e.is_dir(follow_symlinks=False)
                    nm = e.name.lower()
                    if is_dir and (nm.startswith(".") or nm in _FIND_SKIP or _is_link(e)):
                        continue
                    if (fnmatch.fnmatch(nm, q) if wild else q in nm) and len(hits) < 5000:
                        st = e.stat(follow_symlinks=False)
                        hits.append((st.st_mtime, e.path, 0 if is_dir else st.st_size, is_dir))
                    if is_dir:
                        stack.append(e.path)
                except OSError:
                    pass
    if not hits:
        return _res(f"Nothing named like `{q}` in your Desktop, Documents, Downloads, Music, Pictures or Videos."
                    + (" (search stopped after the time limit)" if timed else ""))
    hits.sort(reverse=True)
    rows = [[("" if isd else "") + os.path.basename(p), _short(os.path.dirname(p)), "" if isd else _human(sz),
             time.strftime("%Y-%m-%d %H:%M", time.localtime(mt))] for mt, p, sz, isd in hits[:30]]
    more = f" (showing newest 30 of {len(hits)})" if len(hits) > 30 else ""
    return _res(f"### `{q}`: {len(hits)} found{more}\n" + _table(["Name", "Folder", "Size", "Modified"], rows)
                + "\n\n_Open one with `/open <full path>`._"
                + ("\n_Search stopped after the time limit; there may be more._" if timed else ""))


# --------------------------------------------------------------------------- #
# /open
# --------------------------------------------------------------------------- #
def _find_fl() -> str | None:
    hits = []
    bases = {os.environ.get("ProgramFiles", r"C:\Program Files"), os.environ.get("ProgramW6432", r"C:\Program Files"),
             os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")}
    for base in bases:
        for exe in ("FL64.exe", "FL.exe"):
            hits += glob.glob(os.path.join(base, "Image-Line", "FL Studio*", exe))
    if hits:
        hits.sort(key=lambda p: (os.path.basename(p).lower() == "fl64.exe", os.path.getmtime(p)), reverse=True)
        return hits[0]
    if winreg:  # fall back to whatever opens .flp files
        try:
            progid = winreg.QueryValue(winreg.HKEY_CLASSES_ROOT, ".flp")
            cmd = winreg.QueryValue(winreg.HKEY_CLASSES_ROOT, progid + r"\shell\open\command")
            m = re.match(r'^"([^"]+)"', cmd) or re.match(r"^(\S+)", cmd)
            if m and os.path.isfile(m.group(1)):
                return m.group(1)
        except OSError:
            pass
    return None


def kaiyou_home() -> str:
    return os.environ.get("KAIYOU_HOME") or os.path.join(HOME, "KaiYou")


def _startmenu_match(q: str) -> str | None:
    dirs = [os.path.join(os.environ.get("ProgramData", r"C:\ProgramData"), r"Microsoft\Windows\Start Menu\Programs"),
            os.path.join(os.environ.get("APPDATA", ""), r"Microsoft\Windows\Start Menu\Programs")]
    best = None
    for d in dirs:
        for dp, _dn, fns in os.walk(d):
            for fn in fns:
                stem, ext = os.path.splitext(fn)
                if ext.lower() not in (".lnk", ".url"):
                    continue
                s = stem.lower()
                if "uninstall" in s:
                    continue
                score = 3 if s == q else 2 if s.startswith(q) else 1 if q in s else 0
                if score and (best is None or score > best[0] or (score == best[0] and len(s) < best[2])):
                    best = (score, os.path.join(dp, fn), len(s))
    return best[1] if best else None


def _launch(target: str) -> None:
    if IS_WIN:
        os.startfile(target)  # type: ignore[attr-defined]
    else:
        opener = shutil.which("xdg-open")
        if not opener:
            raise OSError("no opener on this system")
        subprocess.Popen([opener, target], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def cmd_open(args: str = "") -> dict:
    a = args.strip().strip('"')
    if not a:
        return _res("Usage: `/open <app|path|url>`. Try `/open fl`, `/open downloads`, `/open settings`, `/open taskmgr`.")
    low = a.lower()
    aliases = {
        "explorer": "explorer.exe", "files": "explorer.exe", "downloads": os.path.join(HOME, "Downloads"),
        "documents": os.path.join(HOME, "Documents"), "docs": os.path.join(HOME, "Documents"),
        "desktop": os.path.join(HOME, "Desktop"), "music": os.path.join(HOME, "Music"),
        "taskmgr": "taskmgr.exe", "task manager": "taskmgr.exe", "settings": "ms-settings:",
        "sound": "ms-settings:sound", "display": "ms-settings:display", "startup apps": "ms-settings:startupapps",
        "notepad": "notepad.exe", "calc": "calc.exe", "calculator": "calc.exe", "control": "control.exe",
        "control panel": "control.exe", "kaiyou": kaiyou_home(), "kaiyou data": kaiyou_home(), "kaiyou data folder": kaiyou_home(),
        "temp": tempfile.gettempdir(),
    }
    if low in ("fl", "fl studio", "flstudio", "fl64"):
        target = _find_fl() if IS_WIN else None
        if not target:
            return _res("Couldn't find FL Studio. Expected `C:\\Program Files\\Image-Line\\FL Studio *\\FL64.exe`. "
                        "Try `/open <full path to FL64.exe>`.")
        label = "FL Studio"
    elif low in aliases:
        target, label = aliases[low], low
    elif re.match(r"^(https?://|www\.)", low):
        target, label = (a if low.startswith("http") else "https://" + a), a
    else:
        p = os.path.expandvars(os.path.expanduser(a))
        if os.path.exists(p):
            target, label = os.path.abspath(p), _short(os.path.abspath(p))
        else:
            target = None
            if IS_WIN:
                target = _startmenu_match(low) or shutil.which(a) or shutil.which(a + ".exe")
            if not target:
                if IS_WIN:
                    try:
                        os.startfile(a)  # ShellExecute also checks App Paths (chrome, spotify...)
                        return _res(f"Opened **{a}**.")
                    except OSError:
                        pass
                return _res(f"Couldn't find `{a}`. Try a full path, or an app name from the Start menu.")
            label = os.path.splitext(os.path.basename(target))[0]
    if not IS_WIN:
        return _res(f"`/open` launches apps on Windows. Here it would open: `{target}`.")
    try:
        if target.lower() in ("explorer.exe", "taskmgr.exe", "notepad.exe", "calc.exe", "control.exe"):
            subprocess.Popen([target], creationflags=0)
        else:
            _launch(target)
        return _res(f"Opened **{label}**.")
    except OSError as e:
        return _res(f"Couldn't open `{target}`: {e}")


# --------------------------------------------------------------------------- #
# /net
# --------------------------------------------------------------------------- #
def _local_ips() -> list[str]:
    ips: list[str] = []
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.settimeout(0.5)
        s.connect(("1.1.1.1", 80))  # UDP connect sends nothing; picks the outgoing interface
        ips.append(s.getsockname()[0])
        s.close()
    except OSError:
        pass
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            ip = info[4][0]
            if ip not in ips and not ip.startswith("127."):
                ips.append(ip)
    except OSError:
        pass
    return ips


def _gateway() -> str | None:
    if IS_WIN:
        _, out = _sh(["route", "print", "-4", "0.0.0.0"], 4)
        m = re.search(r"^\s*0\.0\.0\.0\s+0\.0\.0\.0\s+(\d+\.\d+\.\d+\.\d+)", out, re.M)
        return m.group(1) if m else None
    try:
        with open("/proc/net/route") as fh:
            for line in fh.readlines()[1:]:
                f = line.split()
                if len(f) > 2 and f[1] == "00000000" and f[2] != "00000000":
                    return socket.inet_ntoa(int(f[2], 16).to_bytes(4, "little"))
    except Exception:
        pass
    return None


def _ping(host: str, n: int = 3) -> tuple[int, list[float]] | None:
    """(sent, [ms...]) or None when ping can't run."""
    if not shutil.which("ping"):
        return None
    args = ["ping", "-n", str(n), "-w", "1000", host] if IS_WIN else ["ping", "-c", str(n), "-W", "1", host]
    rc, out = _sh(args, n * 1.5 + 2)
    if rc in (-1,):
        return None
    times = []
    for line in out.splitlines():
        if "ttl=" in line.lower():
            m = re.search(r"[=<]\s*(\d+(?:[.,]\d+)?)\s*ms", line)
            if m:
                times.append(float(m.group(1).replace(",", ".")))
    return n, times


def _tcp_ms(host: str, port: int = 443) -> float | None:
    t = time.perf_counter()
    try:
        socket.create_connection((host, port), timeout=2).close()
        return (time.perf_counter() - t) * 1000
    except OSError:
        return None


def _dns_ms(name: str = "example.com") -> float | None:
    t = time.perf_counter()
    try:
        socket.getaddrinfo(name, 443)
        return (time.perf_counter() - t) * 1000
    except OSError:
        return None


def cmd_net(args: str = "") -> dict:
    gw = _gateway()
    jobs = {"cf": _Bg(_ping, "1.1.1.1", 3), "g": _Bg(_ping, "8.8.8.8", 3), "dns": _Bg(_dns_ms)}
    if gw:
        jobs["gw"] = _Bg(_ping, gw, 1)
    ips = _local_ips()
    res = {k: j.get(8) for k, j in jobs.items()}

    def fmt(p):
        if not p:
            return "n/a"
        sent, times = p
        if not times:
            return "no reply"
        loss = (sent - len(times)) / sent * 100
        return f"{sum(times) / len(times):.0f} ms avg" + (f" · {loss:.0f}% loss" if loss else "")

    rows = [["Local IP", ", ".join(ips) or "none"], ["Router", (gw or "?") + (f" · {fmt(res.get('gw'))}" if gw else "")],
            ["Cloudflare 1.1.1.1", fmt(res["cf"])], ["Google 8.8.8.8", fmt(res["g"])],
            ["DNS lookup", f"{res['dns']:.0f} ms" if res["dns"] is not None else "failed"]]
    online = any(p and p[1] for p in (res["cf"], res["g"]))
    if not online:
        tcp = _tcp_ms("1.1.1.1")
        rows.append(["TCP 1.1.1.1:443", f"{tcp:.0f} ms" if tcp is not None else "failed"])
        online = tcp is not None
    gw_ok = bool(res.get("gw") and res["gw"][1])
    if online and res["dns"] is not None:
        verdict = "Internet is working."
    elif online:
        verdict = "Warning: Internet works but DNS failed. Try setting DNS to 1.1.1.1 / 8.8.8.8."
    elif gw_ok:
        verdict = "Warning: Router answers but the internet doesn't. Restart the router/modem or check your ISP."
    else:
        verdict = "Can't reach the router. Check the cable/Wi-Fi."
    return _res("### Network\n" + _table(["", ""], rows) + f"\n\n**Verdict:** {verdict}\n\n_Takes ~3 s (pings)._")


# --------------------------------------------------------------------------- #
# /kill
# --------------------------------------------------------------------------- #
CRITICAL = {"csrss", "wininit", "winlogon", "lsass", "services", "smss", "svchost", "system", "registry",
            "system idle process", "memory compression", "dwm", "fontdrvhost", "lsaiso", "secure system",
            "init", "systemd", "kthreadd", "wudfhost", "sihost"}
KILL_WARN = {"explorer": "Explorer runs the taskbar and desktop. They will vanish until it restarts "
                         "(Task Manager → Run new task → explorer).",
             "audiodg": "Audio will cut out for a moment; FL Studio may need its audio device reset.",
             "fl64": "Unsaved FL Studio work will be lost!", "fl": "Unsaved FL Studio work will be lost!"}


def _norm(name: str) -> str:
    n = name.lower().strip()
    return n[:-4] if n.endswith(".exe") else n


def _kill_pid(pid: int) -> bool:
    if psutil:
        try:
            psutil.Process(pid).kill()
            return True
        except Exception:
            return False
    if IS_WIN:
        rc, _ = _sh(["taskkill", "/PID", str(pid), "/F"], 6)
        return rc == 0
    try:
        import signal
        os.kill(pid, signal.SIGTERM)
        return True
    except OSError:
        return False


def cmd_kill(args: str = "") -> dict:
    target, yes = _split_yes(args)
    target = target.strip().strip('"')
    if not target:
        return _res("Usage: `/kill <name|pid>`, e.g. `/kill chrome` or `/kill 1234`. Use `/top` to see what's running.")
    procs = _procs()
    if target.isdigit():
        pid = int(target)
        matches = [p for p in procs if p[0] == pid]
    else:
        matches = [p for p in procs if _norm(p[1]) == _norm(target)]
    if not matches:
        similar = sorted({p[1] for p in procs if _norm(target) in _norm(p[1])})[:8]
        hint = f" Did you mean: {', '.join(f'`{s}`' for s in similar)}?" if similar else ""
        return _res(f"No running process matches `{target}`.{hint}")
    me = os.getpid()
    blocked = [p for p in matches if _norm(p[1]) in CRITICAL or p[0] in (0, 1, 4)]
    if blocked:
        return _res(f"Blocked: `{blocked[0][1]}` is a critical system process. Closing it could crash or log out your PC, "
                    "so KaiYou won't do it.")
    if any(p[0] == me for p in matches):
        return _res("Blocked: That's KaiYou itself. Close the window instead.")
    total = sum(p[2] for p in matches)
    warn = KILL_WARN.get(_norm(matches[0][1]))
    if not yes:
        rows = [[p[0], p[1], _human(p[2])] for p in matches[:15]]
        more = f"\n_…and {len(matches) - 15} more._" if len(matches) > 15 else ""
        return _res(f"### Close {len(matches)} process(es)? (frees ~{_human(total)})\n"
                    + _table(["PID", "Name", "RAM"], rows) + more
                    + (f"\n\nWarning: {warn}" if warn else "")
                    + f"\n\nUnsaved work in these apps will be lost. Type **`/kill {target} yes`** to confirm.",
                    f"/kill {target} yes")
    ok = sum(1 for p in matches if _kill_pid(p[0]))
    fail = len(matches) - ok
    return _res(f"Closed {ok} of {len(matches)} `{matches[0][1]}` process(es)"
                + (f"; {fail} refused (may need admin)." if fail else ".") + f" Freed ~{_human(total)}.")


# --------------------------------------------------------------------------- #
# /power
# --------------------------------------------------------------------------- #
PLAN_GUIDS = {"balanced": "381b4222-f694-41f0-9685-ff5bb260df2e",
              "high": "8c5e7fda-e8bf-4a96-9a85-a6e23a8c635c",
              "ultimate": "e9a42b02-d5df-448d-aa00-03f14749eb61"}
PLAN_ALIASES = {"balanced": "balanced", "normal": "balanced", "default": "balanced",
                "high": "high", "high performance": "high", "performance": "high", "max": "high",
                "ultimate": "ultimate", "ultimate performance": "ultimate"}


def _power_plans() -> list[tuple[str, str, bool]] | None:
    """[(guid, name, active)] or None when powercfg isn't available."""
    if not IS_WIN:
        return None
    rc, out = _sh(["powercfg", "/list"], 5)
    if rc < 0:
        return None
    return [(m.group(1).lower(), m.group(2), bool(m.group(3)))
            for m in re.finditer(r"([0-9a-fA-F]{8}-[0-9a-fA-F-]{27})\s+\((.+?)\)\s*(\*)?", out)]


def _switch_plan(key: str, plans) -> str:
    """Activate a plan (creating High/Ultimate from Windows' template if hidden). Returns message."""
    guid = PLAN_GUIDS[key]
    by_name = {"high": ("high", "höchst", "haute", "alto", "elevado"), "ultimate": ("ultimate",), "balanced": ("balanced",)}
    found = next((g for g, n, _ in plans if g == guid), None) or \
        next((g for g, n, _ in plans if any(w in n.lower() for w in by_name[key])), None)
    if not found:
        rc, out = _sh(["powercfg", "-duplicatescheme", guid], 6)
        m = re.search(r"([0-9a-fA-F]{8}-[0-9a-fA-F-]{27})", out)
        if rc != 0 or not m:
            return f"Couldn't create the {key} plan (it may need an admin terminal)."
        found = m.group(1)
    rc, _ = _sh(["powercfg", "/setactive", found], 6)
    return f"Power plan switched to **{key}**." if rc == 0 else "powercfg refused to switch plans."


def cmd_power(args: str = "") -> dict:
    rest, yes = _split_yes(args)
    want = PLAN_ALIASES.get(rest.lower().strip()) if rest.strip() and rest.lower().strip() != "list" else None
    if rest.strip() and rest.lower().strip() != "list" and not want:
        return _res("Usage: `/power` (list), `/power balanced`, `/power high`, `/power ultimate`.")
    plans = _power_plans()
    if plans is None:
        return _res("Power plans are a Windows feature (`powercfg`). Nothing to change here.")
    active = next((n for g, n, a in plans if a), "?")
    listing = _table(["Plan", "Active"], [[n, "" if a else ""] for g, n, a in plans]) if plans else "_No plans listed._"
    if not want:
        return _res(f"### Power plans\n{listing}\n\n_Switch with `/power high` (best for FL Studio sessions) "
                    "or `/power balanced` (quieter, saves energy)._")
    if not yes:
        extra = " (Windows hides it by default; KaiYou will create it from the built-in template)" \
            if want == "ultimate" and not any("ultimate" in n.lower() for _, n, _ in plans) else ""
        return _res(f"Switch power plan from **{active}** to **{want}**{extra}? "
                    f"Type **`/power {want} yes`** to confirm.", f"/power {want} yes")
    return _res(_switch_plan(want, plans))


# --------------------------------------------------------------------------- #
# /sysinfo
# --------------------------------------------------------------------------- #
def _physical_cores() -> int | None:
    if psutil:
        try:
            return psutil.cpu_count(logical=False)
        except Exception:
            pass
    if IS_WIN:
        try:
            k = ctypes.windll.kernel32
            size = wintypes.DWORD(0)
            k.GetLogicalProcessorInformation(None, ctypes.byref(size))
            buf = ctypes.create_string_buffer(size.value)
            if not k.GetLogicalProcessorInformation(buf, ctypes.byref(size)):
                return None
            ptr = ctypes.sizeof(ctypes.c_void_p)
            stride = 32 if ptr == 8 else 24
            raw = buf.raw
            return sum(1 for off in range(0, size.value - stride + 1, stride)
                       if int.from_bytes(raw[off + ptr: off + ptr + 4], "little") == 0)
        except Exception:
            return None
    try:
        cores = set()
        phys = core = None
        with open("/proc/cpuinfo") as fh:
            for line in fh:
                if line.startswith("physical id"):
                    phys = line.split(":")[1].strip()
                elif line.startswith("core id"):
                    core = line.split(":")[1].strip()
                    cores.add((phys, core))
        return len(cores) or None
    except Exception:
        return None


def _cpu_name() -> str:
    if IS_WIN:
        n = _reg_get(winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DESCRIPTION\System\CentralProcessor\0", "ProcessorNameString")
        if n:
            return str(n).strip()
    try:
        with open("/proc/cpuinfo") as fh:
            for line in fh:
                if line.startswith("model name"):
                    return line.split(":", 1)[1].strip()
    except Exception:
        pass
    return platform.processor() or "?"


def _os_name() -> str:
    if IS_WIN:
        p = r"SOFTWARE\Microsoft\Windows NT\CurrentVersion"
        H = winreg.HKEY_LOCAL_MACHINE
        name = str(_reg_get(H, p, "ProductName", "Windows"))
        build = str(_reg_get(H, p, "CurrentBuild", "") or "")
        ubr = _reg_get(H, p, "UBR", None)
        disp = _reg_get(H, p, "DisplayVersion", "") or _reg_get(H, p, "ReleaseId", "")
        if build.isdigit() and int(build) >= 22000:
            name = name.replace("Windows 10", "Windows 11")
        return f"{name} {disp} (build {build}{'.' + str(ubr) if ubr is not None else ''})".replace("  ", " ")
    try:
        with open("/etc/os-release") as fh:
            m = re.search(r'^PRETTY_NAME="?(.*?)"?$', fh.read(), re.M)
            if m:
                return f"{m.group(1)} (kernel {platform.release()})"
    except Exception:
        pass
    return platform.platform()


def _gpu_names() -> list[str]:
    rows = _nv_query("name,driver_version,memory.total")
    if rows:
        return [f"{r[0]} · driver {r[1]} · {(_num(r[2]) or 0) / 1024:.0f} GB" for r in rows if len(r) >= 3]
    if IS_WIN:
        rc, out = _ps("Get-CimInstance Win32_VideoController | Select-Object Name,DriverVersion | ConvertTo-Csv -NoTypeInformation")
        res = []
        for row in list(csv.reader(io.StringIO(out.strip())))[1:]:
            if len(row) >= 2:
                res.append(f"{row[0]} · driver {row[1]}")
        return res
    return []


def cmd_sysinfo(args: str = "") -> dict:
    gpu_job = _Bg(_gpu_names)
    mem = _mem()
    rows = [["OS", _os_name()], ["CPU", _cpu_name()],
            ["Cores / threads", f"{_physical_cores() or '?'} / {os.cpu_count() or '?'}"],
            ["RAM", _human(mem[0]) if mem else "?"]]
    for g in (gpu_job.get(10) or ["?"]):
        rows.append(["GPU", g])
    if IS_WIN:
        bios = r"HARDWARE\DESCRIPTION\System\BIOS"
        H = winreg.HKEY_LOCAL_MACHINE
        board = " ".join(str(x) for x in (_reg_get(H, bios, "BaseBoardManufacturer", ""), _reg_get(H, bios, "BaseBoardProduct", "")) if x)
        if board:
            rows.append(["Motherboard", board + f" · BIOS {_reg_get(H, bios, 'BIOSVersion', '?')}"])
    for root, total, used, free in _drives():
        rows.append([f"Drive {root}", f"{_human(total)} ({_human(free)} free)"])
    rows.append(["Python", f"{platform.python_version()} ({platform.architecture()[0]})"])
    rows.append(["psutil", "yes" if psutil else "no (optional)"])
    return _res("### System info\n" + _table(["", ""], rows))


# --------------------------------------------------------------------------- #
# /updates
# --------------------------------------------------------------------------- #
def _parse_winget(out: str) -> list[list[str]] | None:
    lines = [ln.split("\r")[-1].rstrip() for ln in out.splitlines()]
    idx = next((i for i, ln in enumerate(lines) if re.fullmatch(r"-{10,}", ln.strip())), None)
    if idx is None or idx == 0:
        return None
    header = lines[idx - 1]
    starts = [m.start() for m in re.finditer(r"(?:^|(?<=\s))\S", header)]
    if len(starts) < 4:
        return None
    rows = []
    for ln in lines[idx + 1:]:
        if not ln.strip() or len(ln) < starts[3]:
            break
        cols = [ln[s:e].strip() for s, e in zip(starts, starts[1:] + [len(ln) + 1])]
        if len(cols) >= 4 and cols[1]:
            rows.append(cols[:4])
    return rows


def cmd_updates(args: str = "") -> dict:
    if not IS_WIN:
        return _res("`/updates` uses Windows' **winget**. On this system use your package manager.")
    exe = shutil.which("winget")
    if not exe:
        return _res("winget isn't installed. Get **App Installer** from the Microsoft Store.")
    rc, out = _sh([exe, "upgrade", "--disable-interactivity"], 45, merge_err=True)
    if rc == -2:
        return _res("winget took too long (> 45 s). Try `winget upgrade` in a terminal.")
    if "disable-interactivity" in out and ("argument" in out.lower() or "unrecognized" in out.lower()):
        rc, out = _sh([exe, "upgrade"], 45, merge_err=True)
    if "agreement" in out.lower() and "-----" not in out:
        return _res("winget wants you to accept its source terms once. Run `winget upgrade` in a terminal, "
                    "answer the prompt, then try `/updates` again.")
    rows = _parse_winget(out)
    if rows is None:
        clean = "\n".join(ln.split("\r")[-1].rstrip() for ln in out.splitlines() if ln.strip())[-3000:]
        if not clean.strip() or "no installed package" in clean.lower() or "no available upgrade" in clean.lower():
            return _res("Everything is up to date. ")
        return _res("### Updates\n```\n" + clean + "\n```")
    if not rows:
        return _res("Everything is up to date. ")
    return _res(f"### {len(rows)} update(s) available\n"
                + _table(["App", "Id", "Installed", "Available"], rows[:40])
                + "\n\n_KaiYou never installs anything. To update, run in a terminal: "
                  "`winget upgrade --id <Id>` (one app) or `winget upgrade --all`._")


# --------------------------------------------------------------------------- #
# /audio
# --------------------------------------------------------------------------- #
_PK_NAME = "{a45c254e-df1c-4efd-8020-67d146a850e0},2"
_PK_IFACE = "{b3f8fa53-0004-438e-9003-51a46e139bfc},6"


def _audio_endpoints() -> list[list[str]]:
    rows: list[list[str]] = []
    if not winreg:
        return rows
    base = r"SOFTWARE\Microsoft\Windows\CurrentVersion\MMDevices\Audio"
    for flow, label in (("Render", "Output"), ("Capture", "Input")):
        try:
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, base + "\\" + flow) as k:
                i = 0
                while True:
                    try:
                        sub = winreg.EnumKey(k, i)
                    except OSError:
                        break
                    i += 1
                    try:
                        with winreg.OpenKey(k, sub) as ek:
                            if winreg.QueryValueEx(ek, "DeviceState")[0] != 1:
                                continue
                            with winreg.OpenKey(ek, "Properties") as pk:
                                name = winreg.QueryValueEx(pk, _PK_NAME)[0]
                                try:
                                    iface = winreg.QueryValueEx(pk, _PK_IFACE)[0]
                                except OSError:
                                    iface = ""
                            rows.append([label, f"{name} ({iface})" if iface else str(name)])
                    except OSError:
                        pass
        except OSError:
            pass
    return rows


def _asio_drivers() -> list[str]:
    if not winreg:
        return []
    out = []
    for path in (r"SOFTWARE\ASIO", r"SOFTWARE\WOW6432Node\ASIO"):
        try:
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, path) as k:
                i = 0
                while True:
                    try:
                        n = winreg.EnumKey(k, i)
                    except OSError:
                        break
                    i += 1
                    if n not in out:
                        out.append(n)
        except OSError:
            pass
    return out


AUDIO_TIPS = """**FL Studio audio tips** (Options → Audio settings)
- **Device:** your interface's own ASIO driver if you have one, otherwise **FL Studio ASIO**. Avoid "Primary Sound Driver" (high latency).
- **Buffer:** **128 samples** (~3 ms) while recording/playing live, **256–512** while mixing heavy projects.
- Keep FL's sample rate (44.1 or 48 kHz) the same as Windows' device rate to avoid resampling.
- Turn on *Multithreaded generator/mixer processing* and use *Smart disable* on idle plugins.
- Crackles? Raise the buffer, run `/boost`, and `/unload` KaiYou's model to free CPU/VRAM."""


def cmd_audio(args: str = "") -> dict:
    parts = ["### Audio"]
    if IS_WIN:
        hw_job = _Bg(_ps, "Get-CimInstance Win32_SoundDevice | Select-Object Name,Status | ConvertTo-Csv -NoTypeInformation", 8)
        eps = _audio_endpoints()
        if eps:
            parts.append(_table(["Type", "Device"], eps))
        asio = _asio_drivers()
        parts.append("**ASIO drivers:** " + (", ".join(f"`{a}`" for a in asio) if asio else
                                             "none found. Install FL Studio (includes FL Studio ASIO) or ASIO4ALL."))
        rc_out = hw_job.get(10) or (-1, "")
        hw = [r for r in list(csv.reader(io.StringIO(rc_out[1].strip())))[1:] if len(r) >= 2]
        if hw:
            parts.append("**Sound hardware:** " + ", ".join(f"{r[0]} ({r[1]})" for r in hw))
    else:
        cards = ""
        try:
            with open("/proc/asound/cards") as fh:
                cards = fh.read().strip()
        except OSError:
            pass
        parts.append(f"```\n{cards}\n```" if cards else "_Device listing is Windows-only here._")
    parts.append(AUDIO_TIPS)
    return _res("\n\n".join(parts))


# --------------------------------------------------------------------------- #
# /boost
# --------------------------------------------------------------------------- #
def cmd_boost(args: str = "") -> dict:
    _, yes = _split_yes(args)
    plans = _power_plans()
    if yes:
        if plans is None:
            return _res("Power plans are Windows-only; nothing switched. Close the apps listed in `/boost` by hand.")
        if any(a and ("high" in n.lower() or "ultimate" in n.lower() or g == PLAN_GUIDS["high"]) for g, n, a in plans):
            return _res("Already on a high-performance plan. Nothing else changed: KaiYou never closes apps by itself.")
        return _res(_switch_plan("high", plans) + " Nothing else was changed (KaiYou never closes apps by itself). "
                    "Switch back later with `/power balanced`.")
    lm_job = _Bg(_ollama_loaded)
    agg = _agg(_procs())
    hogs = [a for a in agg if a[0].lower() not in SYSTEM_PROCS and a[0].lower() not in MUSIC_PROCS
            and _norm(a[0]) not in CRITICAL and a[1] > 300 * 1024 * 1024][:6]
    out = ["### Boost for a music session"]
    if plans is None:
        out.append("- Power plan: Windows-only.")
    else:
        active = next((n for g, n, a in plans if a), "?")
        is_high = any(a and ("high" in n.lower() or "ultimate" in n.lower() or g == PLAN_GUIDS["high"]) for g, n, a in plans)
        out.append(f"- Power plan: **{active}**" + (" " if is_high else " → switch to **High performance** for steadier audio."))
    lm = lm_job.get(2)
    if lm:
        out.append("- KaiYou's model is in memory (" + ", ".join(f"{m.get('name')}" for m in lm)
                   + "). Run `/unload` to free VRAM/RAM.")
    elif lm is None:
        out.append("- Ollama isn't running, so no model is using VRAM. ")
    else:
        out.append("- KaiYou's model is unloaded. ")
    if hogs:
        out.append("- Apps using lots of RAM you might close:\n" + _table(
            ["App", "Count", "RAM", "Close with"], [[h[0], h[2], _human(h[1]), f"`/kill {_norm(h[0])}`"] for h in hogs]))
    else:
        out.append("- No big RAM hogs. ")
    out.append("_Also: buffer 128 for recording / 256–512 for mixing (`/audio`)._")
    if plans is None:
        return _res("\n".join(out))
    out.append("\nType **`/boost yes`** to switch to High performance. KaiYou won't close any app by itself.")
    return _res("\n".join(out), "/boost yes")


# --------------------------------------------------------------------------- #
# Dispatcher
# --------------------------------------------------------------------------- #
_HANDLERS = {"pc": cmd_pc, "top": cmd_top, "gpu": cmd_gpu, "big": cmd_big, "clean": cmd_clean,
             "startup": cmd_startup, "find": cmd_find, "open": cmd_open, "net": cmd_net, "kill": cmd_kill,
             "power": cmd_power, "sysinfo": cmd_sysinfo, "updates": cmd_updates, "audio": cmd_audio,
             "boost": cmd_boost}


def run(name: str, args: str = "") -> dict:
    """Run a PC command. Never raises."""
    key = (name or "").strip().lstrip("/").lower()
    try:
        fn = _HANDLERS.get(key)
        if not fn:
            return _res(f"Unknown PC command `/{key}`. Try: " + ", ".join(f"`/{k}`" for k in COMMANDS))
        out = fn((args or "").strip())
        if isinstance(out, str):
            out = _res(out)
        out.setdefault("needs_confirm", False)
        out.setdefault("confirm_cmd", None)
        return out
    except Exception as e:  # pragma: no cover - safety net
        return _res(f"Warning: `/{key}` failed: {type(e).__name__}: {e}")


if __name__ == "__main__":  # quick manual use: python -m kaiyou.pctools pc
    a = sys.argv[1:] or ["pc"]
    print(run(a[0], " ".join(a[1:]))["text"])
