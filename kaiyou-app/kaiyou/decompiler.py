"""KaiYou decompiler / file analyzer.

Drop any file on it and it tells you what the file is and extracts / decompiles it
as deep as it can.  Pure standard library for the built-in analyzers; free
open-source tools (Ghidra, ILSpy, jadx, CFR, pycdc, 7-Zip, radare2, UPX) are used
automatically when they are installed.

Public API (see docs/architecture/ARCHITECTURE.md):
    analyze(path, out_dir, deep=True) -> dict      # never raises
    tool_status() -> list[dict]

Only analyze files you own or are permitted to analyze.  This module contains no
cracking, licence-bypass or malware-building functionality.
"""
from __future__ import annotations

import base64
import bz2
import datetime as _dt
import dis
import glob
import gzip
import hashlib
import importlib.util
import io
import json
import lzma
import marshal
import math
import mmap
import os
import re
import shutil
import struct
import subprocess
import sys
import tarfile
import tempfile
import time
import zipfile
import zlib

try:  # optional speed-up for entropy
    import numpy as _np  # type: ignore
except Exception:  # pragma: no cover
    _np = None

__all__ = ["analyze", "tool_status"]

# --------------------------------------------------------------------------- limits
LEGAL_NOTE = ("> Note: only decompile/analyze files you own or are permitted to analyze "
              "(your own exes, scripts, projects).")
REPORT_LIMIT = 12000
TOOL_TIMEOUT = int(os.environ.get("KAIYOU_TOOL_TIMEOUT", "180") or 180)
GHIDRA_TIMEOUT = int(os.environ.get("KAIYOU_GHIDRA_TIMEOUT", "600") or 600)
MAX_MEM_BYTES = 200 * 1024 * 1024          # never pull more than this into RAM
STR_SCAN_HEAD = 40 * 1024 * 1024           # strings: scan first 40 MB ...
STR_SCAN_TAIL = 8 * 1024 * 1024            # ... and last 8 MB of big files
MAX_STRINGS = 30000
ENTROPY_SAMPLE = 4 * 1024 * 1024
EXTRACT_MAX_FILES = 5000
EXTRACT_MAX_TOTAL = 1536 * 1024 * 1024     # bytes written to disk per analysis
EXTRACT_MAX_FILE = 512 * 1024 * 1024
HASH_MAX = 4 * 1024 * 1024 * 1024
TOOLS_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "tools")
IS_WIN = os.name == "nt"


# =========================================================================== helpers
def _now() -> float:
    return time.time()


def _fmt_size(n: int) -> str:
    f = float(n)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if f < 1024 or unit == "TB":
            return f"{f:.0f} {unit}" if unit == "B" else f"{f:.1f} {unit}"
        f /= 1024
    return f"{n} B"


def _ts(t: int) -> str:
    try:
        if not t:
            return "0"
        return _dt.datetime.fromtimestamp(t, _dt.timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    except Exception:
        return str(t)


def _u(fmt: str, buf, off: int):
    return struct.unpack_from(fmt, buf, off)


def _cstr(buf, off: int, maxlen: int = 512, enc: str = "utf-8") -> str:
    if off < 0 or off >= len(buf):
        return ""
    end = buf.find(b"\0", off, min(len(buf), off + maxlen))
    if end < 0:
        end = min(len(buf), off + maxlen)
    return bytes(buf[off:end]).decode(enc, "replace")


def _wstr(buf, off: int, maxchars: int = 512) -> tuple[str, int]:
    """Read NUL terminated UTF-16LE.  Returns (text, offset after terminator)."""
    out = bytearray()
    i = off
    lim = min(len(buf) - 1, off + maxchars * 2)
    while i < lim:
        if buf[i] == 0 and buf[i + 1] == 0:
            return out.decode("utf-16-le", "replace"), i + 2
        out += bytes(buf[i:i + 2])
        i += 2
    return out.decode("utf-16-le", "replace"), i


def _align(n: int, a: int = 4) -> int:
    return (n + a - 1) // a * a


def _dedup(items, cap=None):
    seen = set()
    out = []
    for x in items:
        if x in seen:
            continue
        seen.add(x)
        out.append(x)
        if cap and len(out) >= cap:
            break
    return out


def entropy(data) -> float:
    """Shannon entropy (bits/byte) of a bytes-like object; samples large inputs."""
    n = len(data)
    if n == 0:
        return 0.0
    if n > ENTROPY_SAMPLE:
        chunk = 64 * 1024
        k = ENTROPY_SAMPLE // chunk
        step = max(chunk, (n - chunk) // max(1, k - 1))
        data = b"".join(bytes(data[i:i + chunk]) for i in range(0, n - chunk + 1, step))[:ENTROPY_SAMPLE]
        n = len(data)
        if n == 0:
            return 0.0
    else:
        data = bytes(data)
    if _np is not None:
        try:
            counts = _np.bincount(_np.frombuffer(data, dtype=_np.uint8), minlength=256)
            p = counts[counts > 0] / n
            return float(-(p * _np.log2(p)).sum())
        except Exception:
            pass
    ent = 0.0
    for b in range(256):
        c = data.count(bytes((b,)))
        if c:
            p = c / n
            ent -= p * math.log2(p)
    return ent


def file_hashes(path: str, size: int) -> dict:
    if size > HASH_MAX:
        return {"md5": "(skipped: file larger than 4 GB)", "sha256": "(skipped)"}
    md5, sha = hashlib.md5(), hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            b = f.read(1 << 20)
            if not b:
                break
            md5.update(b)
            sha.update(b)
    return {"md5": md5.hexdigest(), "sha256": sha.hexdigest()}


_ASCII_RE = re.compile(rb"[\x20-\x7e\t]{5,}")
_U16_RE = re.compile(rb"(?:[\x20-\x7e]\x00){5,}")


def extract_strings(buf, start: int = 0, end: int | None = None, limit: int = MAX_STRINGS,
                    maxlen: int = 400) -> list[str]:
    """ASCII + UTF-16LE strings (min length 5) from buf[start:end]; big buffers are windowed."""
    n = len(buf)
    end = n if end is None else min(end, n)
    windows = []
    if end - start > STR_SCAN_HEAD + STR_SCAN_TAIL:
        windows = [(start, start + STR_SCAN_HEAD), (end - STR_SCAN_TAIL, end)]
    else:
        windows = [(start, end)]
    out: list[str] = []
    seen = set()
    for a, b in windows:
        for rx, enc in ((_ASCII_RE, "ascii"), (_U16_RE, "utf-16-le")):
            for m in rx.finditer(buf, a, b):
                s = m.group().decode(enc, "replace").strip()
                if len(s) < 5:
                    continue
                s = s[:maxlen]
                if s in seen:
                    continue
                seen.add(s)
                out.append(s)
                if len(out) >= limit:
                    return out
    return out


# ------------------------------------------------------------------ IOC extraction
_IOC_RX = {
    "urls": re.compile(r"\b(?:https?|ftp|wss?)://[^\s\"'<>`{}|\\^]{4,300}", re.I),
    "ips": re.compile(r"(?<![\d.])(?:(?:25[0-5]|2[0-4]\d|1?\d?\d)\.){3}(?:25[0-5]|2[0-4]\d|1?\d?\d)(?![\d.])"),
    "emails": re.compile(r"\b[A-Za-z0-9._%+-]{1,64}@[A-Za-z0-9-]{1,63}(?:\.[A-Za-z0-9-]{1,63})*\.[A-Za-z]{2,10}\b"),
    "registry": re.compile(r"\b(?:HKEY_[A-Z_]+|HKLM|HKCU|HKCR|HKU)\\[^\s\"'<>|]{2,200}|"
                           r"\b(?:SOFTWARE|Software|SYSTEM)\\(?:Microsoft|Classes|CurrentControlSet|Policies|"
                           r"Wow6432Node|Image-Line)[^\s\"'<>|]{0,200}"),
    "paths": re.compile(r"\b[A-Za-z]:\\[^\s\"'<>|*?\x00]{2,250}|%[A-Za-z_]+%\\[^\"'<>|*?\x00]{2,200}|"
                        r"(?<![\w/.])/(?:usr|etc|bin|tmp|home|var|opt|Library|Applications|System|Users)/"
                        r"[^\s\"'<>|]{2,200}"),
    "pdb": re.compile(r"[^\s\"'<>|*?]{1,240}\.pdb\b", re.I),
    "secrets-ish": re.compile(r".{0,40}(?:password|passwd|api[_-]?key|secret|token|BEGIN (?:RSA |EC )?"
                              r"(?:PRIVATE|PUBLIC) KEY|user-agent:|Mozilla/5\.0).{0,60}", re.I),
}


def find_iocs(strings, cap: int = 60) -> dict[str, list[str]]:
    found: dict[str, list[str]] = {k: [] for k in _IOC_RX}
    for s in strings:
        for k, rx in _IOC_RX.items():
            if len(found[k]) >= cap * 4:
                continue
            for m in rx.finditer(s):
                v = m.group().strip().rstrip(".,;)]}")
                if k == "ips":
                    octs = [int(x) for x in v.split(".")]
                    if max(octs) < 10 or v in ("0.0.0.0", "255.255.255.255"):
                        continue  # version numbers like 1.0.0.1
                if k == "emails" and re.search(r"\.(png|jpg|gif|dll|exe|so)$", v, re.I):
                    continue
                found[k].append(v)
    return {k: _dedup(v, cap) for k, v in found.items() if v}


# ------------------------------------------------------------ capability heuristics
_CAPS: list[tuple[str, re.Pattern]] = [
    ("network", re.compile(r"^(WSAStartup|WSASocket|socket|connect|send|recv|sendto|recvfrom|bind|listen|accept|"
                           r"getaddrinfo|gethostbyname|Internet\w+|Http\w+|WinHttp\w+|URLDownloadTo\w+|"
                           r"URLOpen\w+|DnsQuery\w*|curl_\w+|WSAConnect|inet_addr|"
                           r"System\.Net\b.*|java\.net\..*|okhttp.*)$")),
    ("crypto", re.compile(r"^(Crypt\w+|BCrypt\w+|NCrypt\w+|CertOpen\w*|EVP_\w+|AES_\w+|RSA_\w+|SHA\d+_\w+|"
                          r"System\.Security\.Cryptography.*|javax\.crypto\..*)$")),
    ("file I/O", re.compile(r"^(CreateFile\w*|ReadFile\w*|WriteFile\w*|DeleteFile\w*|MoveFile\w*|CopyFile\w*|"
                            r"FindFirstFile\w*|FindNextFile\w*|SetFileAttributes\w*|GetTempPath\w*|"
                            r"fopen|fwrite|fread|open|unlink|System\.IO\b.*|java\.io\.File.*)$")),
    ("registry", re.compile(r"^(Reg\w+(Key|Value)\w*|SHGetValue\w*|SHSetValue\w*|Microsoft\.Win32\.Registry.*)$")),
    ("process creation", re.compile(r"^(CreateProcess\w*|ShellExecute\w*|WinExec|system|_wsystem|popen|execve?|"
                                    r"fork|posix_spawn|System\.Diagnostics\.Process.*|java\.lang\.Runtime.*|"
                                    r"java\.lang\.ProcessBuilder.*)$")),
    ("process/injection-ish (also used by debuggers, overlays, game tools)",
     re.compile(r"^(CreateRemoteThread\w*|WriteProcessMemory|ReadProcessMemory|VirtualAllocEx|VirtualProtectEx|"
                r"OpenProcess|NtUnmapViewOfSection|ZwUnmapViewOfSection|QueueUserAPC|SetThreadContext|"
                r"NtCreateThreadEx|RtlCreateUserThread|SetWindowsHookEx\w*|ptrace)$")),
    ("anti-debug / environment checks", re.compile(r"^(IsDebuggerPresent|CheckRemoteDebuggerPresent|"
                                                    r"NtQueryInformationProcess|OutputDebugString\w*|"
                                                    r"NtSetInformationThread)$")),
    ("dynamic code loading", re.compile(r"^(LoadLibrary\w*|GetProcAddress|LdrLoadDll|dlopen|dlsym|"
                                        r"System\.Reflection\.Assembly.*|java\.lang\.ClassLoader.*|"
                                        r"dalvik\.system\.DexClassLoader.*)$")),
    ("keyboard / input hooks", re.compile(r"^(GetAsyncKeyState|GetKeyState|GetKeyboardState|RegisterRawInputDevices|"
                                          r"RegisterHotKey|keybd_event|SendInput|mouse_event)$")),
    ("clipboard", re.compile(r"^(OpenClipboard|GetClipboardData|SetClipboardData)$")),
    ("services", re.compile(r"^(OpenSCManager\w*|CreateService\w*|StartService\w*|ControlService)$")),
    ("privileges / tokens", re.compile(r"^(AdjustTokenPrivileges|LookupPrivilegeValue\w*|OpenProcessToken|"
                                       r"ImpersonateLoggedOnUser|DuplicateTokenEx?)$")),
    ("GUI", re.compile(r"^(CreateWindowEx\w*|MessageBox\w*|DialogBox\w*|ShowWindow|GetMessage\w*|"
                       r"DispatchMessage\w*|D3D\w+|D3D11CreateDevice\w*|Direct3DCreate\w+|wgl\w+|glBegin|"
                       r"System\.Windows\.Forms.*|System\.Windows\b.*|javax\.swing\..*|java\.awt\..*)$")),
    ("audio / MIDI", re.compile(r"^(waveOut\w+|waveIn\w+|midiIn\w+|midiOut\w+|DirectSound\w+|XAudio2Create|"
                                r"AvSetMmThreadCharacteristics\w*|mixer\w+|PlaySound\w*|ASIO\w*|"
                                r"Pa_\w+|snd_pcm_\w+|NAudio.*|javax\.sound\..*)$")),
    ("time / sleep", re.compile(r"^(Sleep|SleepEx|NtDelayExecution|timeSetEvent)$")),
]
_DLL_CAPS = {
    "ws2_32.dll": "network", "wsock32.dll": "network", "wininet.dll": "network", "winhttp.dll": "network",
    "urlmon.dll": "network", "dnsapi.dll": "network", "iphlpapi.dll": "network",
    "bcrypt.dll": "crypto", "ncrypt.dll": "crypto", "crypt32.dll": "crypto", "libcrypto": "crypto",
    "winmm.dll": "audio / MIDI", "dsound.dll": "audio / MIDI", "xaudio2_9.dll": "audio / MIDI",
    "avrt.dll": "audio / MIDI", "libasound.so.2": "audio / MIDI",
    "user32.dll": "GUI", "gdi32.dll": "GUI", "comctl32.dll": "GUI", "d3d11.dll": "GUI", "d3d9.dll": "GUI",
    "opengl32.dll": "GUI", "dxgi.dll": "GUI", "libgtk-3.so.0": "GUI", "libx11.so.6": "GUI",
}


def capabilities(func_names, dll_names=()) -> dict[str, list[str]]:
    caps: dict[str, list[str]] = {}
    for fn in func_names:
        base = fn.split("!")[-1]
        base = re.sub(r"^_+|@\d+$", "", base)
        for cat, rx in _CAPS:
            if rx.match(base):
                caps.setdefault(cat, [])
                if base not in caps[cat]:
                    caps[cat].append(base)
    for d in dll_names:
        cat = _DLL_CAPS.get(d.lower())
        if cat:
            caps.setdefault(cat, [])
            tag = f"[{d.lower()}]"
            if tag not in caps[cat]:
                caps[cat].append(tag)
    return caps


def _caps_md(caps: dict) -> str:
    if not caps:
        return "- No notable capability APIs found."
    lines = []
    for cat, names in caps.items():
        shown = ", ".join(names[:12]) + (f", … (+{len(names) - 12})" if len(names) > 12 else "")
        lines.append(f"- **{cat}**: {shown}")
    return "\n".join(lines)


# --------------------------------------------------------------------- safe paths
_WIN_RESERVED = {"con", "prn", "aux", "nul"} | {f"com{i}" for i in range(1, 10)} | {f"lpt{i}" for i in range(1, 10)}


def safe_join(base: str, name: str) -> str | None:
    """Join an archive member name under base, refusing anything that escapes (zip-slip)."""
    name = str(name).replace("\\", "/")
    parts = []
    for p in name.split("/"):
        if p in ("", ".", ".."):
            continue
        p = re.sub(r"^[A-Za-z]:", "", p)
        if not p:
            continue
        p = re.sub(r'[<>:"|?*\x00-\x1f]', "_", p).rstrip(" .") or "_"
        if p.split(".")[0].lower() in _WIN_RESERVED:
            p = "_" + p
        parts.append(p[:120])
    if not parts:
        return None
    full = os.path.abspath(os.path.join(base, *parts))
    root = os.path.abspath(base)
    if not (full == root or full.startswith(root + os.sep)):
        return None
    return full


class _Budget:
    def __init__(self):
        self.files = 0
        self.bytes = 0
        self.skipped = 0

    def allow(self, size: int) -> bool:
        if self.files >= EXTRACT_MAX_FILES or size > EXTRACT_MAX_FILE or self.bytes + size > EXTRACT_MAX_TOTAL:
            self.skipped += 1
            return False
        self.files += 1
        self.bytes += size
        return True


def _write_bytes(path: str, data: bytes) -> None:
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "wb") as f:
        f.write(data)


# ------------------------------------------------------------- external tools
def _which(*names: str) -> str | None:
    for n in names:
        p = shutil.which(n)
        if p:
            return p
    return None


def _first_existing(paths) -> str | None:
    for p in paths:
        if p and os.path.isfile(p):
            return p
    return None


def _home() -> str:
    return os.path.expanduser("~")


def find_java() -> str | None:
    p = _which("java")
    if p:
        return p
    jh = os.environ.get("JAVA_HOME")
    if jh:
        return _first_existing([os.path.join(jh, "bin", "java.exe" if IS_WIN else "java")])
    if IS_WIN:
        for pat in (r"C:\Program Files\Eclipse Adoptium\*\bin\java.exe", r"C:\Program Files\Java\*\bin\java.exe",
                    r"C:\Program Files\Microsoft\jdk*\bin\java.exe"):
            hits = sorted(glob.glob(pat), reverse=True)
            if hits:
                return hits[0]
    return None


def find_ghidra() -> str | None:
    """Return path of support/analyzeHeadless(.bat) or None."""
    script = "analyzeHeadless.bat" if IS_WIN else "analyzeHeadless"
    roots = []
    for env in ("GHIDRA_HOME", "GHIDRA_INSTALL_DIR"):
        if os.environ.get(env):
            roots.append(os.environ[env])
    pats = [os.path.join(_home(), "ghidra*"), os.path.join(_home(), "Downloads", "ghidra*"),
            os.path.join(_home(), "tools", "ghidra*"), "/opt/ghidra*", "/usr/share/ghidra*"]
    if IS_WIN:
        pats = [r"C:\ghidra*", r"C:\Program Files\ghidra*", r"C:\Program Files (x86)\ghidra*",
                r"C:\Tools\ghidra*", r"C:\ProgramData\chocolatey\lib\ghidra\tools\ghidra*"] + pats
    for pat in pats:
        roots += sorted(glob.glob(pat), reverse=True)
    for r in roots:
        for cand in (os.path.join(r, "support", script), os.path.join(r, script)):
            if os.path.isfile(cand):
                return cand
        # one nested level (zip extracted into a folder of the same name)
        for sub in sorted(glob.glob(os.path.join(r, "ghidra*")), reverse=True):
            cand = os.path.join(sub, "support", script)
            if os.path.isfile(cand):
                return cand
    p = _which("analyzeHeadless")
    return p


def find_cfr() -> str | None:
    env = os.environ.get("CFR_JAR")
    if env and os.path.isfile(env):
        return env
    hits = sorted(glob.glob(os.path.join(TOOLS_DIR, "cfr*.jar")), reverse=True)
    return hits[0] if hits else None


def find_7z() -> str | None:
    p = _which("7z", "7za", "7zz")
    if p:
        return p
    if IS_WIN:
        return _first_existing([r"C:\Program Files\7-Zip\7z.exe", r"C:\Program Files (x86)\7-Zip\7z.exe"])
    return None


def find_ilspy() -> str | None:
    p = _which("ilspycmd")
    if p:
        return p
    return _first_existing([os.path.join(_home(), ".dotnet", "tools", "ilspycmd.exe" if IS_WIN else "ilspycmd")])


def find_jadx() -> str | None:
    p = _which("jadx")
    if p:
        return p
    if IS_WIN:
        hits = sorted(glob.glob(os.path.join(_home(), "AppData", "Local", "Microsoft", "WinGet", "Packages",
                                             "skylot.jadx*", "**", "jadx.bat"), recursive=True))
        return hits[0] if hits else None
    return None


def find_pycdc() -> str | None:
    return _which("pycdc") or _first_existing([os.path.join(TOOLS_DIR, "pycdc.exe" if IS_WIN else "pycdc")])


def find_r2() -> str | None:
    return _which("radare2", "r2")


_TOOLS = [
    {"name": "Ghidra", "find": find_ghidra,
     "for": "native EXE/DLL/ELF/Mach-O -> C pseudo-code (all functions)",
     "install": "Download from https://github.com/NationalSecurityAgency/ghidra/releases (or https://ghidra-sre.org), "
                "unzip to C:\\ghidra and set GHIDRA_HOME; needs JDK 21 (see java)"},
    {"name": "java", "find": find_java, "for": "runs Ghidra and CFR",
     "install": "winget install -e --id EclipseAdoptium.Temurin.21.JDK"},
    {"name": "ilspycmd", "find": find_ilspy, "for": ".NET EXE/DLL -> full C# project",
     "install": "dotnet tool install -g ilspycmd   (needs the .NET SDK: winget install -e --id Microsoft.DotNet.SDK.8)"},
    {"name": "jadx", "find": find_jadx, "for": "Android APK/DEX/AAB and JARs -> Java source",
     "install": "winget install -e --id skylot.jadx   (or https://github.com/skylot/jadx/releases)"},
    {"name": "CFR", "find": find_cfr, "for": "Java .class/.jar -> Java source",
     "install": "Download cfr-<ver>.jar from https://github.com/leibnitz27/cfr/releases (or https://www.benf.org/other/cfr/) "
                "and save it as kaiyou/tools/cfr.jar (or set CFR_JAR)"},
    {"name": "pycdc", "find": find_pycdc, "for": "Python .pyc (PyInstaller apps) -> .py source",
     "install": "Build Decompyle++ from https://github.com/zrax/pycdc (cmake) and put pycdc on PATH or in kaiyou/tools/"},
    {"name": "7-Zip", "find": find_7z, "for": "7z/RAR/ISO/MSI/NSIS installers and more archive formats",
     "install": "winget install -e --id 7zip.7zip"},
    {"name": "radare2", "find": find_r2, "for": "native binaries: function list + quick pseudo-code (lighter than Ghidra)",
     "install": "Download the Windows zip from https://github.com/radareorg/radare2/releases and add its bin folder to PATH"},
    {"name": "UPX", "find": lambda: _which("upx"), "for": "unpacking UPX-packed EXE/DLL before analysis",
     "install": "Download from https://github.com/upx/upx/releases and put upx.exe on PATH"},
    {"name": "innoextract", "find": lambda: _which("innoextract"), "for": "extracting Inno Setup installers",
     "install": "Download from https://constexpr.org/innoextract/ and put innoextract.exe on PATH"},
]
_TOOL_BY_NAME = {t["name"]: t for t in _TOOLS}


def tool_status() -> list[dict]:
    out = []
    for t in _TOOLS:
        try:
            p = t["find"]()
        except Exception:
            p = None
        out.append({"name": t["name"], "installed": bool(p), "path": p, "for": t["for"], "install": t["install"]})
    return out


def run_tool(cmd: list[str], log_path: str, timeout: int = TOOL_TIMEOUT, cwd: str | None = None) -> tuple[int, str]:
    """Run an external tool at low priority, stdout/stderr to log_path.  Returns (rc, tail of log)."""
    os.makedirs(os.path.dirname(log_path) or ".", exist_ok=True)
    kwargs: dict = {"stdin": subprocess.DEVNULL, "cwd": cwd}
    if IS_WIN:
        kwargs["creationflags"] = 0x08000000 | 0x00004000  # CREATE_NO_WINDOW | BELOW_NORMAL_PRIORITY_CLASS
    else:
        nice = shutil.which("nice")
        if nice:
            cmd = [nice, "-n", "10"] + list(cmd)
    rc = -1
    with open(log_path, "wb") as log:
        try:
            proc = subprocess.Popen(cmd, stdout=log, stderr=subprocess.STDOUT, **kwargs)
        except Exception as e:
            log.write(f"failed to start: {e}".encode())
            return -1, f"failed to start: {e}"
        from kaiyou import owned
        owned.track(proc)
        try:
            rc = proc.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            if IS_WIN:
                subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)], stdout=subprocess.DEVNULL,
                               stderr=subprocess.DEVNULL, creationflags=0x08000000)
            proc.kill()
            try:
                proc.wait(10)
            except Exception:
                pass
            rc = -9
            log.write(f"\n[kaiyou] timed out after {timeout}s\n".encode())
    try:
        with open(log_path, "rb") as f:
            f.seek(0, 2)
            n = f.tell()
            f.seek(max(0, n - 1500))
            tail = f.read().decode("utf-8", "replace")
    except Exception:
        tail = ""
    return rc, tail


# =========================================================================== context
class _Ctx:
    def __init__(self, path: str, out_dir: str, deep: bool, depth: int = 0):
        self.path = path
        self.out_dir = out_dir
        self.deep = deep
        self.depth = depth
        self.name = os.path.basename(path.rstrip("/\\")) or path
        self.buf = None
        self._mm = None
        self._fh = None
        self.size = 0
        self.type = "Unknown"
        self.summary = ""
        self.facts: list[tuple[str, str]] = []
        self.sections: list[tuple[str, str]] = []
        self.outputs: list[str] = []
        self.tools_used: list[str] = []
        self.missing: list[dict] = []
        self.errors: list[str] = []
        self.strings: list[str] | None = None
        self.want_strings = True
        self.budget = _Budget()

    # ---- buffer
    def open(self):
        self.size = os.path.getsize(self.path)
        if self.size == 0:
            self.buf = b""
            return
        self._fh = open(self.path, "rb")
        try:
            self._mm = mmap.mmap(self._fh.fileno(), 0, access=mmap.ACCESS_READ)
            self.buf = self._mm
        except Exception:
            self.buf = self._fh.read(MAX_MEM_BYTES)

    def close(self):
        for o in (self._mm, self._fh):
            try:
                if o is not None:
                    o.close()
            except Exception:
                pass
        self._mm = self._fh = None

    # ---- report helpers
    def fact(self, k: str, v) -> None:
        if v is None or v == "":
            return
        self.facts.append((k, str(v)))

    def add(self, title: str, body: str) -> None:
        if body and body.strip():
            self.sections.append((title, body.rstrip()))

    def err(self, where: str, e: BaseException) -> None:
        self.errors.append(f"{where}: {type(e).__name__}: {e}")

    def out(self, p: str) -> str:
        if p and p not in self.outputs:
            self.outputs.append(p)
        return p

    def write(self, rel: str, text: str | bytes) -> str:
        p = os.path.join(self.out_dir, rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        if isinstance(text, str):
            with open(p, "w", encoding="utf-8", errors="replace", newline="\n") as f:
                f.write(text)
        else:
            with open(p, "wb") as f:
                f.write(text)
        return self.out(p)

    def tool(self, name: str) -> None:
        if name not in self.tools_used:
            self.tools_used.append(name)

    def need(self, name: str, why: str) -> None:
        t = _TOOL_BY_NAME.get(name)
        inst = t["install"] if t else ""
        if not any(m["name"] == name for m in self.missing):
            self.missing.append({"name": name, "why": why, "install": inst})

    def get_strings(self) -> list[str]:
        if self.strings is None:
            try:
                self.strings = extract_strings(self.buf) if self.buf else []
            except Exception as e:
                self.err("strings", e)
                self.strings = []
        return self.strings

    # ---- final report
    def _render(self, budget: int | None) -> str:
        head = [f"# KaiYou file analysis: {self.name}", LEGAL_NOTE, "",
                f"**Type:** {self.type}", f"**Summary:** {self.summary or self.type}", ""]
        if self.facts:
            head.append("## Key facts")
            head += [f"- {k}: {v}" for k, v in self.facts]
            head.append("")
        tail = []
        if self.missing:
            tail.append("## Optional free tools that would go deeper")
            tail += [f"- **{m['name']}** — {m['why']}. Install: {m['install']}" for m in self.missing]
            tail.append("")
        if self.errors:
            tail.append("## Analyzer notes / errors")
            tail += [f"- {e}" for e in self.errors[:15]]
            tail.append("")
        tail.append("## Output files")
        tail += [f"- {p}" for p in self.outputs[:40]] or ["- (none)"]
        if len(self.outputs) > 40:
            tail.append(f"- … and {len(self.outputs) - 40} more under {self.out_dir}")
        head_s = "\n".join(head) + "\n"
        tail_s = "\n" + "\n".join(tail) + "\n"
        secs = [(f"## {t}\n", b + "\n\n") for t, b in self.sections]
        if budget is None:
            return head_s + "".join(t + b for t, b in secs) + tail_s
        if len(head_s) > budget * 0.45:
            head_s = head_s[: int(budget * 0.45)] + "\n…\n"
        if len(tail_s) > budget * 0.2:
            tail_s = tail_s[: int(budget * 0.2)] + "\n…\n"
        avail = budget - len(head_s) - len(tail_s) - sum(len(t) for t, _ in secs) - 60
        # water-filling: short sections keep everything, long ones share the rest
        lens = sorted(len(b) for _, b in secs)
        cap = 0
        remaining = max(0, avail)
        k = len(lens)
        for i, ln in enumerate(lens):
            share = remaining // max(1, k - i)
            if ln <= share:
                remaining -= ln
                cap = ln
            else:
                cap = share
                break
        else:
            cap = max(lens) if lens else 0
        body = []
        note = "\n… (truncated — full text in report.md)\n\n"
        for t, b in secs:
            if len(b) > cap:
                cut = max(0, cap - len(note))
                nl = b.rfind("\n", 0, cut)
                b = b[: nl if nl > cut * 0.6 else cut] + note
            body.append(t + b)
        out = head_s + "".join(body) + tail_s
        if len(out) > budget:
            out = out[: budget - 40] + "\n… (truncated — see report.md)\n"
        return out

    def result(self) -> dict:
        full_path = os.path.join(self.out_dir, "report.md")
        try:
            if full_path not in self.outputs:
                self.outputs.insert(0, full_path)
            full = self._render(None)
            with open(full_path, "w", encoding="utf-8", errors="replace", newline="\n") as f:
                f.write(full)
        except Exception as e:
            self.errors.append(f"writing report.md: {e}")
            full = ""
        try:
            rep = full if len(full) <= REPORT_LIMIT and full else self._render(REPORT_LIMIT)
        except Exception as e:  # pragma: no cover
            rep = f"# KaiYou file analysis\n{LEGAL_NOTE}\nreport rendering failed: {e}"
        return {"type": self.type, "summary": self.summary or self.type, "report": rep,
                "outputs": list(self.outputs), "tools_used": list(self.tools_used),
                "missing_tools": list(self.missing)}


# =========================================================================== detection
_PY_MAGIC_RANGES = [
    ((62171, 62211), "2.7"), ((3000, 3131), "3.0"), ((3141, 3151), "3.1"), ((3160, 3180), "3.2"),
    ((3190, 3230), "3.3"), ((3250, 3310), "3.4"), ((3320, 3351), "3.5"), ((3360, 3379), "3.6"),
    ((3390, 3399), "3.7"), ((3400, 3419), "3.8"), ((3420, 3429), "3.9"), ((3430, 3449), "3.10"),
    ((3450, 3499), "3.11"), ((3500, 3549), "3.12"), ((3550, 3599), "3.13"), ((3600, 3649), "3.14"),
    ((3650, 3699), "3.15"),
]
_PY_FINAL_MAGIC = {"2.7": 62211, "3.5": 3351, "3.6": 3379, "3.7": 3394, "3.8": 3413, "3.9": 3425, "3.10": 3439,
                   "3.11": 3495, "3.12": 3531, "3.13": 3571, "3.14": 3627}
RUNNING_PY = f"{sys.version_info[0]}.{sys.version_info[1]}"
RUNNING_MAGIC = importlib.util.MAGIC_NUMBER


def pyc_version(magic: bytes) -> str | None:
    if len(magic) < 4 or magic[2:4] != b"\r\n":
        return None
    if magic == RUNNING_MAGIC:
        return RUNNING_PY
    n = int.from_bytes(magic[:2], "little")
    for (a, b), v in _PY_MAGIC_RANGES:
        if a <= n <= b:
            return v
    return None


def _magic_for(ver: str) -> bytes | None:
    if ver == RUNNING_PY:
        return RUNNING_MAGIC
    n = _PY_FINAL_MAGIC.get(ver)
    return (n.to_bytes(2, "little") + b"\r\n") if n else None


def _looks_text(head: bytes) -> str | None:
    if not head:
        return None
    if head.startswith(b"\xef\xbb\xbf"):
        return "utf-8-sig"
    if head.startswith((b"\xff\xfe", b"\xfe\xff")):
        return "utf-16"
    if b"\0" in head:
        odd = head[1::2]
        if len(odd) > 8 and odd.count(0) > 0.9 * len(odd) and head[0::2].count(0) < 0.05 * len(odd):
            return "utf-16-le"
        return None
    sample = head[:-4] if len(head) > 8 else head
    try:
        txt = sample.decode("utf-8")
        enc = "utf-8"
    except UnicodeDecodeError:
        txt = sample.decode("cp1252", "replace")
        enc = "cp1252"
    if not txt:
        return None
    good = sum(1 for c in txt if c.isprintable() or c in "\r\n\t\f")
    return enc if good / len(txt) > 0.95 else None


def detect(buf, size: int, name: str = "") -> str:
    h = bytes(buf[:4096]) if size else b""
    ext = os.path.splitext(name)[1].lower()
    if size == 0:
        return "empty"
    if h[:2] == b"MZ":
        return "pe"
    if h[:4] == b"\x7fELF":
        return "elf"
    if h[:4] in (b"\xfe\xed\xfa\xce", b"\xce\xfa\xed\xfe", b"\xfe\xed\xfa\xcf", b"\xcf\xfa\xed\xfe"):
        return "macho"
    if h[:4] == b"\xca\xfe\xba\xbe" and len(h) >= 8:
        n = struct.unpack(">I", h[4:8])[0]
        return "macho" if n < 40 else "class"
    if h[:4] == b"FLhd":
        return "flp"
    if h[:4] in (b"PK\x03\x04", b"PK\x05\x06"):
        return "zip"
    if h[:4] == b"dex\n":
        return "dex"
    if pyc_version(h[:4]):
        return "pyc"
    if h[:2] == b"\x1f\x8b" or h[:3] == b"BZh" or h[:6] == b"\xfd7zXZ\x00":
        return "compressed"
    if len(h) > 262 and h[257:262] == b"ustar":
        return "tar"
    if h[:6] == b"7z\xbc\xaf\x27\x1c" or h[:6] == b"Rar!\x1a\x07":
        return "7z"
    if h[:4] == b"\x04\x00\x00\x00" and b'{"files"' in h[8:32]:
        return "asar"
    if h[:4] == b"RIFF" and h[8:12] == b"WAVE":
        return "wav"
    if h[:4] == b"FORM" and h[8:12] in (b"AIFF", b"AIFC"):
        return "aiff"
    if h[:3] == b"ID3" or (ext == ".mp3" and h[:1] == b"\xff" and (h[1] & 0xE0) == 0xE0):
        return "mp3"
    if h[:4] == b"fLaC":
        return "flac"
    if h[:4] == b"MThd":
        return "midi"
    if h[:4] in (b"OggS",) or (h[:4] == b"RIFF") or h[4:8] == b"ftyp" or h[:4] == b"\x1aE\xdf\xa3":
        return "media"
    if h[:8] == b"\x89PNG\r\n\x1a\n" or h[:3] == b"\xff\xd8\xff" or h[:4] in (b"GIF8",) or \
            (h[:2] == b"BM" and ext == ".bmp") or h[:4] in (b"II*\x00", b"MM\x00*"):
        return "image"
    if h[:5] == b"%PDF-" or b"%PDF-" in h[:1024]:
        return "pdf"
    if h[:8] == b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1":
        return "ole"
    if h[:4] == b"\x4c\x00\x00\x00" and h[4:20] == bytes.fromhex("0114020000000000c000000000000046"):
        return "lnk"
    if h[:16] == b"SQLite format 3\x00":
        return "sqlite"
    if _looks_text(h[:4096]):
        return "text"
    return "binary"


# =========================================================================== PE
_MACHINES = {0x14c: "x86", 0x8664: "x64", 0x1c0: "ARM", 0x1c4: "ARMv7", 0xaa64: "ARM64", 0x200: "IA64",
             0xebc: "EFI byte code", 0x0: "unknown"}
_SUBSYS = {1: "native/driver", 2: "Windows GUI", 3: "Windows console", 5: "OS/2 console", 7: "POSIX console",
           9: "Windows CE", 10: "EFI application", 11: "EFI boot driver", 12: "EFI runtime driver",
           14: "Xbox", 16: "Windows boot application"}
_RES_TYPES = {1: "CURSOR", 2: "BITMAP", 3: "ICON", 4: "MENU", 5: "DIALOG", 6: "STRING", 7: "FONTDIR", 8: "FONT",
              9: "ACCELERATOR", 10: "RCDATA", 11: "MESSAGETABLE", 12: "GROUP_CURSOR", 14: "GROUP_ICON",
              16: "VERSION", 17: "DLGINCLUDE", 19: "PLUGPLAY", 20: "VXD", 21: "ANICURSOR", 22: "ANIICON",
              23: "HTML", 24: "MANIFEST"}
_ORD_NAMES = {
    "ws2_32.dll": {1: "accept", 2: "bind", 3: "closesocket", 4: "connect", 5: "getpeername", 6: "getsockname",
                   7: "getsockopt", 8: "htonl", 9: "htons", 10: "ioctlsocket", 11: "inet_addr", 12: "inet_ntoa",
                   13: "listen", 14: "ntohl", 15: "ntohs", 16: "recv", 17: "recvfrom", 18: "select", 19: "send",
                   20: "sendto", 21: "setsockopt", 22: "shutdown", 23: "socket", 51: "gethostbyaddr",
                   52: "gethostbyname", 57: "gethostname", 111: "WSAGetLastError", 115: "WSAStartup",
                   116: "WSACleanup", 151: "__WSAFDIsSet"},
    "oleaut32.dll": {2: "SysAllocString", 4: "SysAllocStringLen", 6: "SysFreeString", 7: "SysStringLen",
                     8: "VariantInit", 9: "VariantClear", 10: "VariantCopy"},
}
_ORD_NAMES["wsock32.dll"] = _ORD_NAMES["ws2_32.dll"]
_DOTNET_BUNDLE_SIG = bytes([0x8b, 0x12, 0x02, 0xb9, 0x6a, 0x61, 0x20, 0x38, 0x72, 0x7b, 0x93, 0x02, 0x14, 0xd7,
                            0xa0, 0x32, 0x13, 0xf5, 0xb9, 0xe6, 0xef, 0xae, 0x33, 0x18, 0xee, 0x3b, 0x2d, 0xce,
                            0x24, 0xb3, 0x6a, 0xae])
_PE_MARKERS = re.compile(
    rb"(Nullsoft Install System|NullsoftInst|Inno Setup Setup Data|Inno Setup|rDlPtS|"
    rb"electron\.asar|Electron Framework|app\.asar|"
    rb"[Nn]uitka|NUITKA_ONEFILE|>AUTOHOTKEY SCRIPT<|>AHK WITH ICON<|AutoHotkey|"
    rb"Go build ID:|runtime\.gopanic|go\.buildid|"
    rb"rustc/[0-9a-f]{8}|RUST_BACKTRACE|/rustc/|"
    rb"Embarcadero|Borland|TApplication|"
    rb"JUCE v?\d|juce::|"
    rb"_MEIPASS|pyi-runtime-tmpdir|PyInstaller|"
    rb"WixBundle|WiX Toolset|InstallShield|Setup Factory|"
    rb"UPX!|"
    rb"GCC: \(|mingw|"
    rb"Qt5Core|Qt6Core|UnityPlayer|UnrealEngine|"
    rb"steam_api|Steamworks)")


class PEFile:
    def __init__(self, buf, size: int):
        self.buf = buf
        self.size = size
        self.sections: list[dict] = []
        self.dirs: list[tuple[int, int]] = []
        self.ok = False
        self.parse_headers()

    def parse_headers(self):
        b = self.buf
        self.e_lfanew = _u("<I", b, 0x3C)[0]
        if self.e_lfanew + 24 > self.size or bytes(b[self.e_lfanew:self.e_lfanew + 4]) != b"PE\0\0":
            raise ValueError("MZ file without a valid PE header (DOS program or corrupted)")
        o = self.e_lfanew + 4
        (self.machine, self.nsec, self.timestamp, _, _, self.opt_size, self.characteristics) = _u("<HHIIIHH", b, o)
        self.opt = o + 20
        self.magic = _u("<H", b, self.opt)[0]
        self.is64 = self.magic == 0x20B
        if self.magic not in (0x10B, 0x20B):
            raise ValueError(f"unknown optional header magic {self.magic:#x}")
        self.entry = _u("<I", b, self.opt + 16)[0]
        self.image_base = _u("<Q", b, self.opt + 24)[0] if self.is64 else _u("<I", b, self.opt + 28)[0]
        self.size_of_headers = _u("<I", b, self.opt + 60)[0]
        self.checksum = _u("<I", b, self.opt + 64)[0]
        self.subsystem, self.dll_chars = _u("<HH", b, self.opt + 68)
        nrva_off = self.opt + (108 if self.is64 else 92)
        nrva = min(_u("<I", b, nrva_off)[0], 16)
        for i in range(nrva):
            self.dirs.append(_u("<II", b, nrva_off + 4 + 8 * i))
        while len(self.dirs) < 16:
            self.dirs.append((0, 0))
        so = self.opt + self.opt_size
        for i in range(min(self.nsec, 96)):
            if so + 40 * (i + 1) > self.size:
                break
            nm, vs, va, rs, rp = _u("<8sIIII", b, so + 40 * i)
            chars = _u("<I", b, so + 40 * i + 36)[0]
            self.sections.append({"name": nm.rstrip(b"\0").decode("latin-1"), "vsize": vs, "va": va,
                                  "rsize": rs, "rptr": rp, "chars": chars})
        self.ok = True

    @property
    def is_dll(self) -> bool:
        return bool(self.characteristics & 0x2000)

    def rva2off(self, rva: int) -> int | None:
        for s in self.sections:
            span = max(s["vsize"], s["rsize"])
            if s["va"] <= rva < s["va"] + span:
                off = s["rptr"] + (rva - s["va"])
                if rva - s["va"] >= s["rsize"] or off >= self.size:
                    return None
                return off
        if rva < self.size_of_headers and rva < self.size:
            return rva
        return None

    def cstr_rva(self, rva: int, maxlen: int = 512) -> str:
        off = self.rva2off(rva)
        return _cstr(self.buf, off, maxlen) if off is not None else ""

    # ---------------------------------------------------------------- imports
    def imports(self) -> list[tuple[str, list[str]]]:
        res = []
        rva, sz = self.dirs[1]
        if rva:
            res += self._imports_from(rva, delay=False)
        rva, sz = self.dirs[13]
        if rva:
            res += self._imports_from(rva, delay=True)
        return res

    def _imports_from(self, rva: int, delay: bool) -> list[tuple[str, list[str]]]:
        b = self.buf
        off = self.rva2off(rva)
        if off is None:
            return []
        out = []
        psz = 8 if self.is64 else 4
        pfmt = "<Q" if self.is64 else "<I"
        ordflag = 1 << 63 if self.is64 else 1 << 31
        dsz = 32 if delay else 20
        total = 0
        for i in range(2048):
            d = off + dsz * i
            if d + dsz > self.size:
                break
            if delay:
                attrs, name_rva, _, iat, int_rva = _u("<IIIII", b, d)
                if not name_rva and not int_rva:
                    break
                if not (attrs & 1):  # old VA-based delay descriptors
                    name_rva = (name_rva - self.image_base) & 0xFFFFFFFF
                    int_rva = (int_rva - self.image_base) & 0xFFFFFFFF
                thunk = int_rva
            else:
                oft, _, _, name_rva, ft = _u("<IIIII", b, d)
                if not (oft or name_rva or ft):
                    break
                thunk = oft or ft
            dll = self.cstr_rva(name_rva, 256) or "?"
            funcs = []
            toff = self.rva2off(thunk) if thunk else None
            if toff is not None:
                for j in range(8192):
                    p = toff + psz * j
                    if p + psz > self.size:
                        break
                    v = _u(pfmt, b, p)[0]
                    if v == 0:
                        break
                    if v & ordflag:
                        ordn = v & 0xFFFF
                        funcs.append(_ORD_NAMES.get(dll.lower(), {}).get(ordn, f"ord{ordn}"))
                    else:
                        nm = self.cstr_rva((v & 0x7FFFFFFF) + 2, 256)
                        funcs.append(nm or f"?{v:#x}")
                    total += 1
                    if total > 30000:
                        break
            out.append((dll + (" (delay-load)" if delay else ""), funcs))
        return out

    # ---------------------------------------------------------------- exports
    def exports(self) -> tuple[str, list[str]]:
        rva, sz = self.dirs[0]
        if not rva:
            return "", []
        off = self.rva2off(rva)
        if off is None:
            return "", []
        b = self.buf
        (_, _, _, _, name_rva, base, nfuncs, nnames, af, an, ao) = _u("<IIHHIIIIIII", b, off)
        dllname = self.cstr_rva(name_rva, 256)
        names = []
        noff = self.rva2off(an) if an else None
        oo = self.rva2off(ao) if ao else None
        if noff is not None:
            for i in range(min(nnames, 20000)):
                if noff + 4 * i + 4 > self.size:
                    break
                nm = self.cstr_rva(_u("<I", b, noff + 4 * i)[0], 256)
                if oo is not None and oo + 2 * i + 2 <= self.size:
                    nm = f"{nm}"
                names.append(nm)
        if not names and nfuncs:
            names = [f"ord{base + i}" for i in range(min(nfuncs, 200))]
        return dllname, names

    # ---------------------------------------------------------------- resources
    def resources(self) -> list[dict]:
        rva, sz = self.dirs[2]
        if not rva:
            return []
        base = self.rva2off(rva)
        if base is None:
            return []
        b = self.buf
        out: list[dict] = []

        def name_of(v):
            if v & 0x80000000:
                o = base + (v & 0x7FFFFFFF)
                if o + 2 > self.size:
                    return "?"
                n = _u("<H", b, o)[0]
                return bytes(b[o + 2:o + 2 + 2 * min(n, 256)]).decode("utf-16-le", "replace")
            return v

        def walk(off, level, path, seen):
            if off in seen or len(out) > 5000 or off + 16 > self.size:
                return
            seen.add(off)
            nnamed, nid = _u("<HH", b, off + 12)
            for i in range(min(nnamed + nid, 4096)):
                e = off + 16 + 8 * i
                if e + 8 > self.size:
                    return
                nm, data = _u("<II", b, e)
                key = name_of(nm)
                if data & 0x80000000:
                    if level < 3:
                        walk(base + (data & 0x7FFFFFFF), level + 1, path + [key], seen)
                else:
                    de = base + data
                    if de + 16 > self.size:
                        continue
                    drva, dsize, cp, _ = _u("<IIII", b, de)
                    p = path + [key]
                    out.append({"type": p[0] if p else "?", "name": p[1] if len(p) > 1 else "?",
                                "lang": p[2] if len(p) > 2 else 0, "rva": drva, "size": dsize})

        walk(base, 0, [], set())
        return out

    def res_data(self, r: dict, cap: int = 8 * 1024 * 1024) -> bytes:
        off = self.rva2off(r["rva"])
        if off is None:
            return b""
        return bytes(self.buf[off:off + min(r["size"], cap)])

    # ---------------------------------------------------------------- misc dirs
    def pdb_path(self) -> str:
        rva, sz = self.dirs[6]
        if not rva:
            return ""
        off = self.rva2off(rva)
        if off is None:
            return ""
        for i in range(min(sz // 28, 32)):
            e = off + 28 * i
            if e + 28 > self.size:
                break
            _, _, _, _, typ, dsz, draw, dptr = _u("<IIHHIIII", self.buf, e)
            if typ == 2 and dptr and dptr + 24 < self.size and bytes(self.buf[dptr:dptr + 4]) == b"RSDS":
                return _cstr(self.buf, dptr + 24, 400)
        return ""

    def overlay(self) -> tuple[int, int]:
        end = self.size_of_headers
        for s in self.sections:
            if s["rsize"]:
                end = max(end, s["rptr"] + s["rsize"])
        if end >= self.size:
            return end, 0
        return end, self.size - end


def parse_version_info(blob: bytes) -> dict[str, str]:
    """Parse VS_VERSIONINFO resource -> {CompanyName: ..., FileVersion: ...}."""
    out: dict[str, str] = {}

    def node(off, end, depth):
        if depth > 6 or off + 6 > end:
            return off + 6
        wlen, vlen, wtype = struct.unpack_from("<HHH", blob, off)
        if wlen < 6:
            return end
        nend = min(off + wlen, end)
        key, p = _wstr(blob, off + 6, 128)
        p = _align(p)
        if key == "VS_VERSION_INFO":
            if vlen >= 52 and p + 52 <= nend:
                sig, _, ms, ls, pms, pls = struct.unpack_from("<IIIIII", blob, p)
                if sig == 0xFEEF04BD:
                    out.setdefault("_FileVersion(bin)", f"{ms >> 16}.{ms & 0xFFFF}.{ls >> 16}.{ls & 0xFFFF}")
            p = _align(p + vlen)
        elif wtype == 1 and depth >= 3:
            val, _ = _wstr(blob, p, max(vlen, 1) + 1024 if vlen else 1)
            if vlen:
                out[key] = val.strip()
            return _align(nend)
        else:
            p = _align(p + (vlen if wtype == 0 else vlen * 2))
        while p + 6 <= nend:
            np_ = node(p, nend, depth + 1)
            if np_ <= p:
                break
            p = _align(np_)
        return _align(nend)

    try:
        node(0, len(blob), 0)
    except Exception:
        pass
    if len([k for k in out if not k.startswith("_")]) == 0:  # fallback: scan UTF-16 keys
        for key in ("CompanyName", "FileDescription", "FileVersion", "InternalName", "LegalCopyright",
                    "OriginalFilename", "ProductName", "ProductVersion"):
            k = key.encode("utf-16-le") + b"\0\0"
            i = blob.find(k)
            if i >= 0:
                j = _align(i + len(k))
                while j + 1 < len(blob) and blob[j] == 0 and blob[j + 1] == 0:
                    j += 2
                val, _ = _wstr(blob, j, 256)
                if val:
                    out[key] = val
    return out


def _analyze_pe(ctx: _Ctx) -> None:
    b = ctx.buf
    try:
        pe = PEFile(b, ctx.size)
    except Exception as e:
        ctx.type = "MS-DOS / malformed MZ executable"
        ctx.summary = f"MZ header but no usable PE header ({e})."
        return
    arch = _MACHINES.get(pe.machine, f"machine {pe.machine:#x}")
    kind = "DLL" if pe.is_dll else ("driver" if pe.subsystem == 1 else "EXE")
    ctx.fact("Architecture", f"{arch} ({'PE32+' if pe.is64 else 'PE32'})")
    ctx.fact("Kind", f"{kind}, subsystem {_SUBSYS.get(pe.subsystem, pe.subsystem)}")
    ctx.fact("Compile timestamp", f"{_ts(pe.timestamp)}" + (" (may be a reproducible-build hash)"
                                                            if pe.timestamp > time.time() + 86400 * 365 else ""))
    ctx.fact("Entry point", f"RVA {pe.entry:#x} (image base {pe.image_base:#x})")
    flags = []
    if pe.dll_chars & 0x40:
        flags.append("ASLR")
    if pe.dll_chars & 0x100:
        flags.append("DEP/NX")
    if pe.dll_chars & 0x4000:
        flags.append("CFG")
    ctx.fact("Security flags", ", ".join(flags) or "none")

    # sections
    rows = ["| Name | VirtAddr | VirtSize | RawSize | Entropy | Flags |", "|---|---|---|---|---|---|"]
    packed_hits = []
    for s in pe.sections:
        data = b[s["rptr"]:s["rptr"] + min(s["rsize"], 32 * 1024 * 1024)] if s["rsize"] and s["rptr"] < ctx.size else b""
        ent = entropy(data)
        s["entropy"] = ent
        fl = ("R" if s["chars"] & 0x40000000 else "") + ("W" if s["chars"] & 0x80000000 else "") + \
             ("X" if s["chars"] & 0x20000000 else "")
        note = ""
        if ent > 7.2 and s["rsize"] > 1024:
            note = " (high)"
            packed_hits.append(f"{s['name']} entropy {ent:.2f}")
        if s["name"].upper().startswith("UPX") or s["name"] in (".aspack", ".adata", ".themida", ".vmp0", ".vmp1",
                                                               ".enigma1", ".MPRESS1", ".petite", "pebundle"):
            packed_hits.append(f"packer section name {s['name']}")
        rows.append(f"| {s['name']} | {s['va']:#x} | {s['vsize']:#x} | {s['rsize']:#x} | {ent:.2f}{note} | {fl} |")
    ctx.add("Sections", "\n".join(rows))

    # imports
    imports: list[tuple[str, list[str]]] = []
    try:
        imports = pe.imports()
    except Exception as e:
        ctx.err("imports", e)
    all_funcs = [f for _, fs in imports for f in fs]
    dlls = [d.split(" ")[0] for d, _ in imports]
    if imports:
        full = []
        short = []
        for d, fs in imports:
            full.append(f"{d} ({len(fs)})\n" + "\n".join(f"    {f}" for f in fs))
            short.append(f"- **{d}** ({len(fs)}): " + ", ".join(fs[:25]) + (" …" if len(fs) > 25 else ""))
        ctx.write("imports.txt", "\n".join(full) + "\n")
        ctx.add(f"Imports ({len(dlls)} DLLs, {len(all_funcs)} functions)", "\n".join(short))
    else:
        ctx.add("Imports", "- No import table (packed, .NET-only, or statically linked).")

    caps = capabilities(all_funcs, dlls)
    # exports
    exp_name, exports = "", []
    try:
        exp_name, exports = pe.exports()
    except Exception as e:
        ctx.err("exports", e)
    if exports:
        ctx.write("exports.txt", "\n".join(exports) + "\n")
        ctx.add(f"Exports ({len(exports)})", (f"DLL name: {exp_name}\n" if exp_name else "") +
                ", ".join(exports[:80]) + (" …" if len(exports) > 80 else ""))

    # resources + version info + manifest
    vinfo: dict[str, str] = {}
    res = []
    rcdata_names = []
    try:
        res = pe.resources()
    except Exception as e:
        ctx.err("resources", e)
    if res:
        counts: dict[str, int] = {}
        for r in res:
            t = _RES_TYPES.get(r["type"], str(r["type"])) if isinstance(r["type"], int) else str(r["type"])
            counts[t] = counts.get(t, 0) + 1
            if r["type"] == 16 and not vinfo:
                vinfo = parse_version_info(pe.res_data(r, 65536))
            elif r["type"] == 24:
                man = pe.res_data(r, 65536).decode("utf-8", "replace")
                m = re.search(r'requestedExecutionLevel\s+level="(\w+)"', man)
                if m:
                    ctx.fact("UAC level (manifest)", m.group(1))
                ctx.write("manifest.xml", man)
            elif r["type"] == 10:
                rcdata_names.append(str(r["name"]))
        ctx.add("Resources", ", ".join(f"{k}×{v}" for k, v in counts.items()) +
                (f"\nRCDATA names: {', '.join(rcdata_names[:30])}" if rcdata_names else ""))
    if vinfo:
        keys = ["CompanyName", "ProductName", "FileDescription", "FileVersion", "ProductVersion",
                "OriginalFilename", "InternalName", "LegalCopyright"]
        lines = [f"- {k}: {vinfo[k]}" for k in keys if vinfo.get(k)]
        lines += [f"- {k}: {v}" for k, v in vinfo.items() if k not in keys and not k.startswith("_")][:8]
        if not lines and vinfo.get("_FileVersion(bin)"):
            lines.append(f"- FileVersion: {vinfo['_FileVersion(bin)']}")
        ctx.add("Version info", "\n".join(lines))

    # misc
    sec_rva, sec_size = pe.dirs[4]
    ctx.fact("Authenticode signature", f"present ({sec_size} bytes; validity not checked)" if sec_rva and sec_size
             else "not signed")
    pdb = ""
    try:
        pdb = pe.pdb_path()
    except Exception:
        pass
    ctx.fact("PDB path (build path)", pdb)
    if pe.dirs[9][0]:
        ctx.fact("TLS callbacks", "TLS directory present (runs code before entry point; used by some runtimes/protectors)")
    rich = bytes(b[0x80:min(pe.e_lfanew, 0x400)]).find(b"Rich") >= 0
    ov_off, ov_size = pe.overlay()
    if ov_size and sec_rva and sec_rva >= ov_off and sec_rva + sec_size >= ctx.size - 16:
        ov_size = max(0, sec_rva - ov_off)  # cert table sits at the end; don't count it
    ov_desc = ""
    if ov_size > 0:
        head = bytes(b[ov_off:ov_off + 64])
        guess = _sniff_blob(head)
        ov_ent = entropy(b[ov_off:ov_off + min(ov_size, ENTROPY_SAMPLE)])
        ov_desc = f"{_fmt_size(ov_size)} at offset {ov_off:#x}, entropy {ov_ent:.2f}" + (f", looks like {guess}" if guess else "")
        ctx.fact("Overlay (data appended after the image)", ov_desc)

    # .NET
    clr_rva, clr_size = pe.dirs[14]
    is_net = bool(clr_rva and clr_size)

    # markers / framework detection
    found = set()
    scan_windows = [(0, min(ctx.size, STR_SCAN_HEAD))]
    if ctx.size > STR_SCAN_HEAD:
        scan_windows.append((max(STR_SCAN_HEAD, ctx.size - STR_SCAN_TAIL), ctx.size))
    for a, z in scan_windows:
        for m in _PE_MARKERS.finditer(b, a, z):
            found.add(m.group().decode("latin-1"))
            if len(found) > 60:
                break
    tail_start = max(0, ctx.size - 32 * 1024 * 1024)
    pyi_pos = b.rfind(b"MEI\x0c\x0b\x0a\x0b\x0e", tail_start)
    lower_dlls = {d.lower() for d in dlls}
    lower_exports = {e.lower() for e in exports}
    tech = []
    if is_net:
        tech.append(".NET (CLR header)")
    if pyi_pos >= 0:
        tech.append("PyInstaller")
    if b.find(_DOTNET_BUNDLE_SIG, tail_start) >= 0:
        tech.append(".NET single-file bundle (apphost)")
    if any(x in found for x in ("Nullsoft Install System", "NullsoftInst")):
        tech.append("NSIS installer")
    if any(x in found for x in ("Inno Setup Setup Data", "rDlPtS")) or "inno setup" in str(vinfo).lower():
        tech.append("Inno Setup installer")
    if any(x in found for x in ("WixBundle", "WiX Toolset")):
        tech.append("WiX installer")
    if "InstallShield" in found:
        tech.append("InstallShield installer")
    if any(x in found for x in ("electron.asar", "Electron Framework")) or "electron" in str(vinfo).lower():
        tech.append("Electron app")
    if any(x.lower() == "nuitka" for x in found) or "NUITKA_ONEFILE" in found:
        tech.append("Nuitka (Python compiled to C)")
    ahk_res = [n for n in rcdata_names if "AUTOHOTKEY" in n.upper() or "AHK" in n.upper()]
    if ahk_res or ">AUTOHOTKEY SCRIPT<" in found or "autohotkey" in str(vinfo).lower():
        tech.append("AutoHotkey compiled script")
    if any(x in found for x in ("Go build ID:", "runtime.gopanic", "go.buildid")):
        tech.append("Go")
    if any(x.startswith(("rustc/", "/rustc/")) or x == "RUST_BACKTRACE" for x in found):
        tech.append("Rust")
    if any(x in found for x in ("Embarcadero", "Borland", "TApplication")) or \
            any(n in ("DVCLAL", "PACKAGEINFO") for n in rcdata_names):
        tech.append("Delphi/C++Builder")
    if "msvbvm60.dll" in lower_dlls:
        tech.append("Visual Basic 6")
    if any(x.startswith("JUCE") or x == "juce::" for x in found):
        tech.append("JUCE framework (common for audio plugins)")
    if {"qt5core.dll", "qt6core.dll"} & lower_dlls or {"Qt5Core", "Qt6Core"} & found:
        tech.append("Qt")
    if "unityplayer.dll" in lower_dlls:
        tech.append("Unity game")
    if any(x in found for x in ("GCC: (", "mingw")):
        tech.append("MinGW/GCC")
    elif rich:
        tech.append("MSVC (Rich header)")
    upx = any(s["name"].upper().startswith("UPX") for s in pe.sections) or "UPX!" in found
    if upx:
        tech.append("UPX packed")
    plugin = []
    if "vstpluginmain" in lower_exports or ("main" in lower_exports and pe.is_dll and "VSTPluginMain" not in exports):
        plugin.append("VST2 plugin")
    if "getpluginfactory" in lower_exports:
        plugin.append("VST3 plugin")
    if "clap_entry" in lower_exports:
        plugin.append("CLAP plugin")
    if "createpluginstance" in lower_exports:
        plugin.append("FL Studio native plugin")
    if plugin:
        tech = plugin + tech
    if packed_hits and not upx:
        tech.append("possibly packed/compressed (" + "; ".join(packed_hits[:3]) + ")")
    ctx.fact("Detected tech", ", ".join(tech) or "plain native code")

    label = ("VST3 plugin" if "VST3 plugin" in plugin else plugin[0] if plugin else
             "PyInstaller app" if pyi_pos >= 0 else ".NET assembly" if is_net else "Windows PE")
    if label == "Windows PE":
        ctx.type = f"Windows PE (native {arch}{' DLL' if pe.is_dll else ''})"
    elif label == ".NET assembly":
        ctx.type = f".NET assembly ({arch} {kind})"
    else:
        ctx.type = f"{label} (Windows {arch} {kind})"
    desc = vinfo.get("FileDescription") or vinfo.get("ProductName") or ""
    comp = vinfo.get("CompanyName", "")
    ctx.summary = (f"{arch} {kind}" + (f" — {desc}" if desc else "") + (f" by {comp}" if comp else "") +
                   (f"; {', '.join(tech[:4])}" if tech else "") + f"; {len(all_funcs)} imported APIs.")

    ctx.add("Capabilities (from imports — heuristic, not a verdict)", _caps_md(caps))

    # ---- deeper handlers
    if is_net:
        try:
            _analyze_dotnet(ctx, pe, clr_rva)
        except Exception as e:
            ctx.err(".NET metadata", e)
    if pyi_pos >= 0:
        try:
            pyinstaller_extract(ctx, pyi_pos)
        except Exception as e:
            ctx.err("PyInstaller extraction", e)
    if ahk_res:
        for r in res:
            if r["type"] == 10 and str(r["name"]) in ahk_res:
                data = pe.res_data(r)
                p = ctx.write(os.path.join("extracted", "autohotkey_script.ahk"), data)
                ctx.add("AutoHotkey script (extracted from RCDATA)",
                        f"Saved to {p}\n```\n{data[:1500].decode('utf-8', 'replace')}\n```")
                break
    if upx:
        _try_upx(ctx)
    if any(t.endswith("installer") for t in tech) or "Electron app" in tech:
        _installer_hint(ctx, tech)
    if ctx.deep and not is_net and pyi_pos < 0:
        _native_decompile(ctx)


def _sniff_blob(head: bytes) -> str:
    sigs = [(b"PK\x03\x04", "ZIP archive"), (b"7z\xbc\xaf", "7-Zip archive"), (b"Rar!", "RAR archive"),
            (b"MZ", "another PE executable"), (b"\x1f\x8b", "gzip data"), (b"MEI\x0c", "PyInstaller data"),
            (b"\xef\xbe\xad\xdeNullsoft", "NSIS data"), (b"zlb\x1a", "Inno Setup data"),
            (b"%PDF", "PDF"), (b"\x89PNG", "PNG image"), (b"BZh", "bzip2 data"), (b"\xfd7zXZ", "xz data"),
            (b"MSCF", "CAB archive"), (b"\x00\x00\x00\x00", "zero padding")]
    for s, d in sigs:
        if head.startswith(s):
            return d
    if b"NullsoftInst" in head:
        return "NSIS data"
    return ""


def _installer_hint(ctx: _Ctx, tech: list[str]) -> None:
    tips = []
    z7 = find_7z()
    if "NSIS installer" in tech or "Electron app" in tech:
        tips.append("NSIS/Electron installers can be unpacked with 7-Zip (`7z x setup.exe`); Electron app source "
                    "lives in resources/app.asar — drop that file on KaiYou to extract its JavaScript.")
    if "Inno Setup installer" in tech:
        tips.append("Inno Setup installers: `innoextract setup.exe` extracts the installed files.")
    if "WiX installer" in tech:
        tips.append("WiX bundles: the embedded MSI can be pulled out with 7-Zip or `dark.exe` (WiX toolset).")
    if ctx.deep and z7 and ("NSIS installer" in tech or "Electron app" in tech):
        dest = os.path.join(ctx.out_dir, "extracted")
        rc, tail = run_tool([z7, "x", "-y", f"-o{dest}", ctx.path], os.path.join(ctx.out_dir, "logs", "7z.log"))
        ctx.tool("7-Zip")
        if os.path.isdir(dest):
            ctx.out(dest)
            tips.append(f"7-Zip extracted the installer payload to {dest} (rc={rc}).")
    elif not z7:
        ctx.need("7-Zip", "unpack installer payloads")
    if "Inno Setup installer" in tech:
        ie = _which("innoextract")
        if ie and ctx.deep:
            dest = os.path.join(ctx.out_dir, "extracted_inno")
            rc, _ = run_tool([ie, "-e", "-s", "-d", dest, ctx.path], os.path.join(ctx.out_dir, "logs", "innoextract.log"))
            ctx.tool("innoextract")
            if os.path.isdir(dest):
                ctx.out(dest)
        elif not ie:
            ctx.need("innoextract", "extract files from Inno Setup installers")
    ctx.add("Installer / packaging", "\n".join(f"- {t}" for t in tips))


def _try_upx(ctx: _Ctx) -> None:
    upx = _which("upx")
    if not upx:
        ctx.need("UPX", "unpack this UPX-packed file to see its real imports and code")
        return
    if not ctx.deep:
        return
    dst = os.path.join(ctx.out_dir, "unpacked_" + ctx.name)
    try:
        shutil.copyfile(ctx.path, dst)
        rc, tail = run_tool([upx, "-d", dst], os.path.join(ctx.out_dir, "logs", "upx.log"), timeout=120)
        ctx.tool("UPX")
        if rc == 0:
            ctx.out(dst)
            _child(ctx, dst, "UPX-unpacked file")
        else:
            ctx.errors.append(f"upx -d failed (rc={rc}): {tail[-200:]}")
    except Exception as e:
        ctx.err("upx", e)


def _child(ctx: _Ctx, path: str, label: str, max_chars: int = 2500) -> dict | None:
    """Analyze a nested file (one level) and attach a short summary."""
    if ctx.depth >= 2:
        return None
    sub = os.path.join(ctx.out_dir, "nested", re.sub(r"[^\w.-]", "_", os.path.basename(path))[:80])
    c = _Ctx(path, sub, deep=False, depth=ctx.depth + 1)
    try:
        c.open()
        _dispatch(c)
    except Exception as e:
        c.err("nested", e)
    finally:
        c.close()
    r = c.result()
    ctx.out(os.path.join(sub, "report.md"))
    rep = r["report"]
    ctx.add(f"{label}: {os.path.basename(path)} — {r['type']}", r["summary"] + "\n" + rep[rep.find("## Key facts"):][:max_chars]
            if "## Key facts" in rep else r["summary"])
    return r


# ------------------------------------------------------------------ native decompile
def _native_decompile(ctx: _Ctx) -> None:
    gh = find_ghidra()
    java = find_java()
    if gh and (java or IS_WIN):
        out_c = os.path.join(ctx.out_dir, "decompiled.c")
        proj = tempfile.mkdtemp(prefix="ghidra_", dir=ctx.out_dir)
        cmd = [gh, proj, "kaiyou_tmp", "-import", ctx.path, "-scriptPath", TOOLS_DIR,
               "-postScript", "KaiYouDecompile.java", out_c, "3000", "30",
               "-deleteProject", "-max-cpu", "2", "-analysisTimeoutPerFile", str(max(60, GHIDRA_TIMEOUT - 120))]
        rc, tail = run_tool(cmd, os.path.join(ctx.out_dir, "logs", "ghidra.log"), timeout=GHIDRA_TIMEOUT)
        shutil.rmtree(proj, ignore_errors=True)
        ctx.tool("Ghidra")
        if os.path.isfile(out_c) and os.path.getsize(out_c) > 0:
            ctx.out(out_c)
            with open(out_c, "r", encoding="utf-8", errors="replace") as f:
                head = f.read(200000)
            nfun = head.count("\n// ==== ")
            # prefer showing entry/main-ish functions
            m = re.search(r"\n// ==== (?:main|wmain|WinMain|wWinMain|entry|_start)\b[^\n]*\n.*?(?=\n// ==== |\Z)", head, re.S)
            sample = (m.group() if m else head[:2500])[:2500]
            ctx.add("Native decompilation (Ghidra)", f"Wrote {out_c} ({nfun}+ functions).\n```c\n{sample.strip()}\n```")
        else:
            ctx.errors.append(f"Ghidra produced no output (rc={rc}); see logs/ghidra.log. {tail[-300:]}")
        return
    r2 = find_r2()
    if r2:
        out_t = os.path.join(ctx.out_dir, "r2_functions_and_pseudo.txt")
        rc, _ = run_tool([r2, "-q", "-2", "-c", "aa;afl;s entry0;s main;pdc", ctx.path], out_t)
        ctx.tool("radare2")
        if os.path.isfile(out_t):
            ctx.out(out_t)
            with open(out_t, "r", encoding="utf-8", errors="replace") as f:
                txt = f.read(4000)
            ctx.add("radare2 function list + pseudo-code", f"Full output: {out_t}\n```\n{txt[:3000]}\n```")
    if not gh:
        ctx.need("Ghidra", "full C pseudo-code for every function in native code")
        if not java:
            ctx.need("java", "Ghidra needs a JDK 21")
    if not r2 and not gh:
        ctx.need("radare2", "lightweight function list / pseudo-code if you don't want Ghidra")


# =========================================================================== .NET
_HAS_CA = ["MethodDef", "Field", "TypeRef", "TypeDef", "Param", "InterfaceImpl", "MemberRef", "Module",
           "DeclSecurity", "Property", "Event", "StandAloneSig", "ModuleRef", "TypeSpec", "Assembly",
           "AssemblyRef", "File", "ExportedType", "ManifestResource", "GenericParam", "GenericParamConstraint",
           "MethodSpec"]
_CODED = {
    "TypeDefOrRef": (2, ["TypeDef", "TypeRef", "TypeSpec"]),
    "HasConstant": (2, ["Field", "Param", "Property"]),
    "HasCustomAttribute": (5, _HAS_CA),
    "HasFieldMarshal": (1, ["Field", "Param"]),
    "HasDeclSecurity": (2, ["TypeDef", "MethodDef", "Assembly"]),
    "MemberRefParent": (3, ["TypeDef", "TypeRef", "ModuleRef", "MethodDef", "TypeSpec"]),
    "HasSemantics": (1, ["Event", "Property"]),
    "MethodDefOrRef": (1, ["MethodDef", "MemberRef"]),
    "MemberForwarded": (1, ["Field", "MethodDef"]),
    "Implementation": (2, ["File", "AssemblyRef", "ExportedType"]),
    "CustomAttributeType": (3, [None, None, "MethodDef", "MemberRef", None]),
    "ResolutionScope": (2, ["Module", "ModuleRef", "AssemblyRef", "TypeRef"]),
    "TypeOrMethodDef": (1, ["TypeDef", "MethodDef"]),
}
# (table id, name, columns) ; column kinds: int width, 's' string, 'g' guid, 'b' blob, 't:X' table index, 'c:X' coded
_TABLES = [
    (0x00, "Module", [("Generation", 2), ("Name", "s"), ("Mvid", "g"), ("EncId", "g"), ("EncBaseId", "g")]),
    (0x01, "TypeRef", [("Scope", "c:ResolutionScope"), ("Name", "s"), ("Namespace", "s")]),
    (0x02, "TypeDef", [("Flags", 4), ("Name", "s"), ("Namespace", "s"), ("Extends", "c:TypeDefOrRef"),
                       ("FieldList", "t:Field"), ("MethodList", "t:MethodDef")]),
    (0x03, "FieldPtr", [("Field", "t:Field")]),
    (0x04, "Field", [("Flags", 2), ("Name", "s"), ("Signature", "b")]),
    (0x05, "MethodPtr", [("Method", "t:MethodDef")]),
    (0x06, "MethodDef", [("RVA", 4), ("ImplFlags", 2), ("Flags", 2), ("Name", "s"), ("Signature", "b"),
                         ("ParamList", "t:Param")]),
    (0x07, "ParamPtr", [("Param", "t:Param")]),
    (0x08, "Param", [("Flags", 2), ("Sequence", 2), ("Name", "s")]),
    (0x09, "InterfaceImpl", [("Class", "t:TypeDef"), ("Interface", "c:TypeDefOrRef")]),
    (0x0A, "MemberRef", [("Class", "c:MemberRefParent"), ("Name", "s"), ("Signature", "b")]),
    (0x0B, "Constant", [("Type", 2), ("Parent", "c:HasConstant"), ("Value", "b")]),
    (0x0C, "CustomAttribute", [("Parent", "c:HasCustomAttribute"), ("Type", "c:CustomAttributeType"), ("Value", "b")]),
    (0x0D, "FieldMarshal", [("Parent", "c:HasFieldMarshal"), ("NativeType", "b")]),
    (0x0E, "DeclSecurity", [("Action", 2), ("Parent", "c:HasDeclSecurity"), ("PermissionSet", "b")]),
    (0x0F, "ClassLayout", [("PackingSize", 2), ("ClassSize", 4), ("Parent", "t:TypeDef")]),
    (0x10, "FieldLayout", [("Offset", 4), ("Field", "t:Field")]),
    (0x11, "StandAloneSig", [("Signature", "b")]),
    (0x12, "EventMap", [("Parent", "t:TypeDef"), ("EventList", "t:Event")]),
    (0x13, "EventPtr", [("Event", "t:Event")]),
    (0x14, "Event", [("Flags", 2), ("Name", "s"), ("EventType", "c:TypeDefOrRef")]),
    (0x15, "PropertyMap", [("Parent", "t:TypeDef"), ("PropertyList", "t:Property")]),
    (0x16, "PropertyPtr", [("Property", "t:Property")]),
    (0x17, "Property", [("Flags", 2), ("Name", "s"), ("Type", "b")]),
    (0x18, "MethodSemantics", [("Semantics", 2), ("Method", "t:MethodDef"), ("Association", "c:HasSemantics")]),
    (0x19, "MethodImpl", [("Class", "t:TypeDef"), ("Body", "c:MethodDefOrRef"), ("Decl", "c:MethodDefOrRef")]),
    (0x1A, "ModuleRef", [("Name", "s")]),
    (0x1B, "TypeSpec", [("Signature", "b")]),
    (0x1C, "ImplMap", [("Flags", 2), ("Member", "c:MemberForwarded"), ("ImportName", "s"),
                       ("ImportScope", "t:ModuleRef")]),
    (0x1D, "FieldRVA", [("RVA", 4), ("Field", "t:Field")]),
    (0x1E, "EncLog", [("Token", 4), ("FuncCode", 4)]),
    (0x1F, "EncMap", [("Token", 4)]),
    (0x20, "Assembly", [("HashAlg", 4), ("Major", 2), ("Minor", 2), ("Build", 2), ("Rev", 2), ("Flags", 4),
                        ("PublicKey", "b"), ("Name", "s"), ("Culture", "s")]),
    (0x21, "AssemblyProcessor", [("Processor", 4)]),
    (0x22, "AssemblyOS", [("Platform", 4), ("Major", 4), ("Minor", 4)]),
    (0x23, "AssemblyRef", [("Major", 2), ("Minor", 2), ("Build", 2), ("Rev", 2), ("Flags", 4),
                           ("PublicKeyOrToken", "b"), ("Name", "s"), ("Culture", "s"), ("Hash", "b")]),
    (0x24, "AssemblyRefProcessor", [("Processor", 4), ("AssemblyRef", "t:AssemblyRef")]),
    (0x25, "AssemblyRefOS", [("Platform", 4), ("Major", 4), ("Minor", 4), ("AssemblyRef", "t:AssemblyRef")]),
    (0x26, "File", [("Flags", 4), ("Name", "s"), ("Hash", "b")]),
    (0x27, "ExportedType", [("Flags", 4), ("TypeDefId", 4), ("Name", "s"), ("Namespace", "s"),
                            ("Implementation", "c:Implementation")]),
    (0x28, "ManifestResource", [("Offset", 4), ("Flags", 4), ("Name", "s"), ("Implementation", "c:Implementation")]),
    (0x29, "NestedClass", [("Nested", "t:TypeDef"), ("Enclosing", "t:TypeDef")]),
    (0x2A, "GenericParam", [("Number", 2), ("Flags", 2), ("Owner", "c:TypeOrMethodDef"), ("Name", "s")]),
    (0x2B, "MethodSpec", [("Method", "c:MethodDefOrRef"), ("Instantiation", "b")]),
    (0x2C, "GenericParamConstraint", [("Owner", "t:GenericParam"), ("Constraint", "c:TypeDefOrRef")]),
]
_TID = {name: tid for tid, name, _ in _TABLES}


def parse_dotnet_metadata(buf, md_off: int, md_size: int) -> dict:
    """Parse ECMA-335 metadata root at file offset md_off.  Returns dict of useful bits."""
    b = buf
    sig, _, _, _, vlen = _u("<IHHII", b, md_off)
    if sig != 0x424A5342:
        raise ValueError("bad metadata signature")
    version = bytes(b[md_off + 16:md_off + 16 + vlen]).rstrip(b"\0").decode("ascii", "replace")
    p = md_off + 16 + vlen
    _, nstreams = _u("<HH", b, p)
    p += 4
    streams = {}
    for _ in range(min(nstreams, 16)):
        so, ss = _u("<II", b, p)
        nm = _cstr(b, p + 8, 32)
        p += 8 + _align(len(nm) + 1)
        streams[nm] = (md_off + so, ss)
    info: dict = {"runtime": version, "streams": list(streams)}
    str_off, str_size = streams.get("#Strings", (0, 0))

    def S(i):
        if not str_off or i >= str_size:
            return ""
        return _cstr(b, str_off + i, 512)

    # user strings
    us = []
    if "#US" in streams:
        o, sz = streams["#US"]
        i = 1
        while i < sz and len(us) < 3000:
            c = b[o + i]
            if c & 0x80 == 0:
                ln, hl = c, 1
            elif c & 0xC0 == 0x80:
                ln, hl = ((c & 0x3F) << 8) | b[o + i + 1], 2
            else:
                ln, hl = ((c & 0x1F) << 24) | (b[o + i + 1] << 16) | (b[o + i + 2] << 8) | b[o + i + 3], 4
            i += hl
            if ln == 0:
                continue
            s = bytes(b[o + i:o + i + ln - 1]).decode("utf-16-le", "replace") if ln > 1 else ""
            i += ln
            if s.strip():
                us.append(s)
    info["user_strings"] = us

    tstream = streams.get("#~") or streams.get("#-")
    tables: dict[str, list[dict]] = {}
    if tstream:
        t = tstream[0]
        heap_sizes = b[t + 6]
        valid = _u("<Q", b, t + 8)[0]
        rows = [0] * 64
        q = t + 24
        for i in range(64):
            if valid >> i & 1:
                rows[i] = _u("<I", b, q)[0]
                q += 4
        if heap_sizes & 0x40:
            q += 4
        sw = 4 if heap_sizes & 1 else 2
        gw = 4 if heap_sizes & 2 else 2
        bw = 4 if heap_sizes & 4 else 2

        def cwidth(kind):
            if kind.startswith("t:"):
                return 2 if rows[_TID[kind[2:]]] < 0x10000 else 4
            bits, tl = _CODED[kind[2:]]
            mx = max((rows[_TID[x]] for x in tl if x), default=0)
            return 2 if mx < (1 << (16 - bits)) else 4

        layout = {}
        for tid, name, cols in _TABLES:
            ws = []
            for cn, kind in cols:
                if isinstance(kind, int):
                    ws.append((cn, kind, kind))
                elif kind == "s":
                    ws.append((cn, sw, kind))
                elif kind == "g":
                    ws.append((cn, gw, kind))
                elif kind == "b":
                    ws.append((cn, bw, kind))
                else:
                    ws.append((cn, cwidth(kind), kind))
            layout[tid] = (name, ws, sum(w for _, w, _ in ws))
        want = {"Module", "TypeRef", "TypeDef", "MethodDef", "Field", "MemberRef", "ModuleRef", "ImplMap",
                "Assembly", "AssemblyRef", "ManifestResource"}
        for tid in range(64):
            if not rows[tid]:
                continue
            if tid not in layout:
                break  # unknown table: can't compute further offsets
            name, ws, rsz = layout[tid]
            if name in want:
                lst = []
                for r in range(min(rows[tid], 50000)):
                    ro = q + r * rsz
                    row = {}
                    for cn, w, kind in ws:
                        v = _u("<H" if w == 2 else "<I" if w == 4 else "<B", b, ro)[0] if w in (1, 2, 4) else 0
                        ro += w
                        row[cn] = S(v) if kind == "s" else v
                    lst.append(row)
                tables[name] = lst
            q += rows[tid] * rsz
    info["tables"] = tables
    return info


def _analyze_dotnet(ctx: _Ctx, pe: PEFile, clr_rva: int) -> None:
    off = pe.rva2off(clr_rva)
    if off is None:
        return
    cb, maj, mnr, md_rva, md_size, flags, ep = _u("<IHHIIII", ctx.buf, off)
    md_off = pe.rva2off(md_rva)
    ctx.fact(".NET flags", ("IL-only" if flags & 1 else "mixed-mode (contains native code)") +
             (", 32-bit required" if flags & 2 else "") + (", strong-name signed" if flags & 8 else ""))
    if md_off is None:
        return
    info = parse_dotnet_metadata(ctx.buf, md_off, md_size)
    ctx.fact(".NET runtime (metadata version)", info["runtime"])
    t = info["tables"]
    asm = t.get("Assembly", [{}])[0] if t.get("Assembly") else {}
    if asm:
        ctx.fact("Assembly", f"{asm.get('Name')} v{asm.get('Major')}.{asm.get('Minor')}.{asm.get('Build')}.{asm.get('Rev')}")
    refs = [f"{r['Name']} {r['Major']}.{r['Minor']}" for r in t.get("AssemblyRef", [])]
    typedefs = t.get("TypeDef", [])
    methods = t.get("MethodDef", [])
    lines = []
    ns_map: dict[str, list[str]] = {}
    for i, td in enumerate(typedefs):
        if td["Name"] == "<Module>":
            continue
        start = td["MethodList"] - 1
        end = typedefs[i + 1]["MethodList"] - 1 if i + 1 < len(typedefs) else len(methods)
        mnames = [m["Name"] for m in methods[max(0, start):max(0, end)]]
        full = (td["Namespace"] + "." if td["Namespace"] else "") + td["Name"]
        ns_map.setdefault(td["Namespace"] or "(global)", []).append(td["Name"])
        lines.append(f"class {full}\n" + "".join(f"    {m}()\n" for m in mnames))
    if lines:
        ctx.write("dotnet_types.txt", "\n".join(lines))
    typerefs = [(r["Namespace"] + "." if r["Namespace"] else "") + r["Name"] for r in t.get("TypeRef", [])]
    memberrefs = []
    trs = t.get("TypeRef", [])
    for mr in t.get("MemberRef", []):
        cls = mr["Class"]
        tag, idx = cls & 7, cls >> 3
        owner = ""
        if tag == 1 and 0 < idx <= len(trs):
            r = trs[idx - 1]
            owner = (r["Namespace"] + "." if r["Namespace"] else "") + r["Name"]
        memberrefs.append(f"{owner}.{mr['Name']}" if owner else mr["Name"])
    pinv = []
    mods = t.get("ModuleRef", [])
    for im in t.get("ImplMap", []):
        dll = mods[im["ImportScope"] - 1]["Name"] if 0 < im["ImportScope"] <= len(mods) else "?"
        pinv.append(f"{dll}!{im['ImportName']}")
    body = []
    if refs:
        body.append("**Referenced assemblies:** " + ", ".join(refs[:40]))
    body.append(f"**Types defined:** {sum(len(v) for v in ns_map.values())} in {len(ns_map)} namespaces; "
                f"**methods:** {len(methods)}")
    for ns, names in list(ns_map.items())[:25]:
        body.append(f"- `{ns}`: " + ", ".join(names[:20]) + (" …" if len(names) > 20 else ""))
    if pinv:
        body.append("**P/Invoke (native calls):** " + ", ".join(pinv[:40]))
    res = [r["Name"] for r in t.get("ManifestResource", [])]
    if res:
        body.append("**Embedded resources:** " + ", ".join(res[:20]))
    ctx.add(".NET metadata", "\n".join(body))
    us = info.get("user_strings", [])
    if us:
        ctx.write("dotnet_user_strings.txt", "\n".join(us))
        ctx.add(f".NET user strings ({len(us)})", "\n".join(f"- {s[:160]}" for s in us[:40]))
        ctx.strings = (ctx.get_strings() or []) + us
    caps = capabilities(typerefs + memberrefs + [p.split("!")[-1] for p in pinv],
                        [p.split("!")[0] for p in pinv])
    ctx.add("Capabilities (.NET API usage — heuristic)", _caps_md(caps))
    ilspy = find_ilspy()
    if ilspy and ctx.deep:
        dest = os.path.join(ctx.out_dir, "src")
        rc, tail = run_tool([ilspy, "-p", "-o", dest, ctx.path], os.path.join(ctx.out_dir, "logs", "ilspycmd.log"))
        ctx.tool("ilspycmd")
        cs = glob.glob(os.path.join(dest, "**", "*.cs"), recursive=True)
        if cs:
            ctx.out(dest)
            ctx.add("C# decompilation (ILSpy)", f"Decompiled {len(cs)} .cs files into {dest}")
        else:
            ctx.errors.append(f"ilspycmd produced no .cs files (rc={rc}): {tail[-300:]}")
    elif not ilspy:
        ctx.need("ilspycmd", "decompile this .NET assembly into a full C# project")


# =========================================================================== PyInstaller
PYI_MAGIC = b"MEI\x0c\x0b\x0a\x0b\x0e"


def _pyc_header(magic: bytes, ver: str | None) -> bytes:
    try:
        major, minor = (int(x) for x in (ver or "3.8").split(".")[:2])
    except Exception:
        major, minor = 3, 8
    if major >= 3 and minor >= 7:
        return magic + b"\0" * 12
    if major >= 3 and minor >= 3:
        return magic + b"\0" * 8
    return magic + b"\0" * 4


def pyinstaller_extract(ctx: _Ctx, cookie_pos: int) -> None:
    b = ctx.buf
    size = ctx.size
    tail = bytes(b[cookie_pos + 24:cookie_pos + 88]).lower()
    if b"python" in tail:
        magic, pkg_len, toc, toc_len, pyver, pylib = _u("!8sIIii64s", b, cookie_pos)
        cookie_size = 88
        pylib = pylib.split(b"\0")[0].decode("latin-1", "replace")
        pyi_ver = "2.1+"
    else:
        magic, pkg_len, toc, toc_len, pyver = _u("!8siiii", b, cookie_pos)
        cookie_size = 24
        pylib = ""
        pyi_ver = "2.0"
    major, minor = (pyver // 100, pyver % 100) if pyver >= 100 else (pyver // 10, pyver % 10)
    ver = f"{major}.{minor}"
    tail_bytes = size - cookie_pos - cookie_size
    overlay_pos = size - (pkg_len + tail_bytes)
    toc_pos = overlay_pos + toc
    entries = []
    p = toc_pos
    end = toc_pos + toc_len
    while p < end and len(entries) < 20000:
        esz = _u("!i", b, p)[0]
        if esz < 18:
            break
        epos, csz, usz, cflag, ctype = _u("!IIIBc", b, p + 4)
        name = bytes(b[p + 18:p + esz]).rstrip(b"\0").decode("utf-8", "replace")
        if not name:
            name = f"unnamed_{len(entries)}"
        entries.append((name, overlay_pos + epos, csz, usz, cflag, ctype.decode("latin-1")))
        p += esz
    ctx.fact("PyInstaller", f"archive format {pyi_ver}, Python {ver}" + (f" ({pylib})" if pylib else "") +
             f", {len(entries)} entries")
    ctx.type = f"PyInstaller app (Python {ver})"
    out = os.path.join(ctx.out_dir, "extracted")
    ctx.out(out)
    pyc_magic = None
    scripts, modules, binaries, pyz_list = [], [], [], []
    # first pass: discover pyc magic from module entries
    datas = []
    for name, pos, csz, usz, cflag, ctype in entries:
        try:
            raw = bytes(b[pos:pos + csz])
            data = zlib.decompress(raw) if cflag == 1 else raw
        except Exception:
            data = None
        datas.append(data)
        if data and ctype in ("M", "m") and data[2:4] == b"\r\n" and pyc_magic is None:
            pyc_magic = data[:4]
    if pyc_magic is None:
        pyc_magic = _magic_for(ver) or RUNNING_MAGIC
    can_dis = (ver == RUNNING_PY)
    dis_texts = []
    for (name, pos, csz, usz, cflag, ctype), data in zip(entries, datas):
        if data is None:
            ctx.errors.append(f"could not decompress {name}")
            continue
        if not ctx.budget.allow(len(data)):
            continue
        if ctype == "s":
            target = safe_join(out, name + ".pyc")
            if not target:
                continue
            _write_bytes(target, _pyc_header(pyc_magic, ver) + data)
            scripts.append(target)
            if can_dis and not name.startswith(("pyiboot", "pyi_rth_")):
                try:
                    code = marshal.loads(data)
                    sio = io.StringIO()
                    dis.dis(code, file=sio)
                    dp = safe_join(out, name + ".dis.txt")
                    if dp:
                        with open(dp, "w", encoding="utf-8") as f:
                            f.write(sio.getvalue())
                        ctx.out(dp)
                    dis_texts.append((name, code))
                except Exception as e:
                    ctx.err(f"disassembling {name}", e)
        elif ctype in ("M", "m"):
            target = safe_join(out, name + ".pyc")
            if not target:
                continue
            _write_bytes(target, data if data[2:4] == b"\r\n" else _pyc_header(pyc_magic, ver) + data)
            modules.append(target)
        elif ctype in ("z", "Z"):
            target = safe_join(out, name)
            if not target:
                continue
            _write_bytes(target, data)
            pyz_list.append(target)
            try:
                n = _extract_pyz(ctx, data, target + "_extracted", pyc_magic, ver)
                ctx.fact("PYZ archive", f"{name}: {n} modules extracted")
            except Exception as e:
                ctx.err(f"PYZ {name}", e)
        else:
            target = safe_join(out, name)
            if not target:
                continue
            _write_bytes(target, data)
            binaries.append(name)
    main_names = [os.path.basename(s)[:-4] for s in scripts]
    user_main = [n for n in main_names if not n.startswith(("pyiboot", "pyi_rth_", "pyimod"))]
    body = [f"Extracted to {out}",
            f"- Entry-point scripts (your code): {', '.join(user_main) or '(none found)'}",
            f"- Runtime hooks/bootstrap: {', '.join(n for n in main_names if n not in user_main)[:300]}",
            f"- Bundled binaries/data ({len(binaries)}): " + ", ".join(binaries[:40]) + (" …" if len(binaries) > 40 else "")]
    for name, code in dis_texts:
        if name in user_main:
            body.append(f"\n**{name}** summary:\n" + _code_summary(code))
    ctx.add("PyInstaller extraction", "\n".join(body))
    _decompile_pycs(ctx, [s for s in scripts if os.path.basename(s)[:-4] in user_main], ver)


def _extract_pyz(ctx: _Ctx, data: bytes, dest: str, pyc_magic: bytes, ver: str) -> int:
    if data[:4] != b"PYZ\0":
        raise ValueError("not a PYZ archive")
    pyz_magic = data[4:8]
    toc_pos = struct.unpack("!i", data[8:12])[0]
    try:
        toc = marshal.loads(data[toc_pos:])
    except Exception as e:
        raise ValueError(f"PYZ table of contents unreadable by Python {RUNNING_PY} ({e}); "
                         f"run KaiYou with Python {ver} to extract it") from None
    if isinstance(toc, dict):
        toc = list(toc.items())
    n = 0
    os.makedirs(dest, exist_ok=True)
    ctx.out(dest)
    for item in toc:
        try:
            key, val = item
            if isinstance(key, bytes):
                key = key.decode("utf-8", "replace")
            if len(val) == 3:
                typ, pos, length = val
            else:
                continue
            blob = data[pos:pos + length]
            try:
                code = zlib.decompress(blob)
                suffix = ".pyc"
            except zlib.error:
                code, suffix = blob, ".pyc.encrypted"
            ispkg = typ == 1
            rel = key.replace(".", "/") + ("/__init__" if ispkg else "") + suffix
            target = safe_join(dest, rel)
            if not target or not ctx.budget.allow(len(code)):
                continue
            _write_bytes(target, (_pyc_header(pyz_magic or pyc_magic, ver) + code) if suffix == ".pyc" else code)
            n += 1
        except Exception:
            continue
    return n


def _decompile_pycs(ctx: _Ctx, pycs: list[str], ver: str | None) -> None:
    if not pycs or not ctx.deep:
        return
    tool = find_pycdc()
    name = "pycdc"
    if not tool:
        for alt, maxv in (("decompyle3", (3, 8)), ("uncompyle6", (3, 8))):
            p = _which(alt)
            try:
                vv = tuple(int(x) for x in (ver or "9.9").split("."))
            except Exception:
                vv = (9, 9)
            if p and vv <= maxv:
                tool, name = p, alt
                break
    if not tool:
        ctx.need("pycdc", "turn the extracted .pyc bytecode back into readable .py source")
        return
    done = []
    for pyc in pycs[:50]:
        target = pyc[:-4] + ".py"
        rc, _ = run_tool([tool, pyc], target, timeout=min(TOOL_TIMEOUT, 120))
        if os.path.isfile(target) and os.path.getsize(target) > 0:
            done.append(target)
            ctx.out(target)
    ctx.tool(name)
    if done:
        with open(done[0], "r", encoding="utf-8", errors="replace") as f:
            src = f.read(2500)
        ctx.add(f"Decompiled Python ({name})", f"{len(done)} file(s), e.g. {done[0]}:\n```python\n{src}\n```")


# =========================================================================== .pyc
def _walk_code(code, depth=0, acc=None):
    if acc is None:
        acc = {"functions": [], "classes": [], "imports": [], "strings": [], "names": set()}
    if depth > 30:
        return acc
    try:
        for ins in dis.get_instructions(code):
            if ins.opname == "IMPORT_NAME":
                acc["imports"].append(str(ins.argval))
    except Exception:
        pass
    acc["names"].update(getattr(code, "co_names", ()))
    for c in getattr(code, "co_consts", ()):
        if isinstance(c, types_CodeType):
            q = getattr(c, "co_qualname", c.co_name)
            if "__module__" in c.co_names and "__qualname__" in c.co_names:
                acc["classes"].append(q)
            elif not c.co_name.startswith("<"):
                args = c.co_varnames[:c.co_argcount + c.co_kwonlyargcount]
                acc["functions"].append(f"{q}({', '.join(args)})")
            _walk_code(c, depth + 1, acc)
        elif isinstance(c, str) and len(c) >= 4:
            acc["strings"].append(c)
        elif isinstance(c, bytes) and len(c) >= 6:
            acc["strings"].append(repr(c[:120]))
    return acc


types_CodeType = type(compile("0", "<x>", "eval"))


def _code_summary(code) -> str:
    acc = _walk_code(code)
    lines = []
    if acc["imports"]:
        lines.append("- imports: " + ", ".join(_dedup(acc["imports"], 60)))
    if acc["classes"]:
        lines.append("- classes: " + ", ".join(_dedup(acc["classes"], 60)))
    if acc["functions"]:
        lines.append("- functions: " + ", ".join(_dedup(acc["functions"], 80)))
    strs = _dedup([s.replace("\n", "\\n")[:120] for s in acc["strings"]], 40)
    if strs:
        lines.append("- string constants: " + " | ".join(strs))
    return "\n".join(lines) or "- (empty module)"


def _analyze_pyc(ctx: _Ctx) -> None:
    b = ctx.buf
    magic = bytes(b[:4])
    ver = pyc_version(magic) or "?"
    ctx.type = f"Python {ver} .pyc"
    try:
        major, minor = (int(x) for x in ver.split(".")[:2])
    except Exception:
        major, minor = 3, 99
    if (major, minor) >= (3, 7):
        flags = _u("<I", b, 4)[0]
        hdr = 16
        ctx.fact("Header", "hash-based pyc" if flags & 1 else f"source mtime {_ts(_u('<I', b, 8)[0])}, "
                                                              f"source size {_u('<I', b, 12)[0]} bytes")
    elif (major, minor) >= (3, 3):
        hdr = 12
        ctx.fact("Header", f"source mtime {_ts(_u('<I', b, 4)[0])}")
    else:
        hdr = 8
    ctx.fact("Bytecode magic", f"{int.from_bytes(magic[:2], 'little')} -> Python {ver}")
    code = None
    if magic == RUNNING_MAGIC:
        try:
            code = marshal.loads(bytes(b[hdr:hdr + MAX_MEM_BYTES]))
        except Exception as e:
            ctx.err("marshal", e)
    if code is not None:
        sio = io.StringIO()
        dis.dis(code, file=sio)
        ctx.write("disassembly.txt", sio.getvalue())
        ctx.fact("Original filename", code.co_filename)
        ctx.add("Module contents (from bytecode)", _code_summary(code))
        acc = _walk_code(code)
        ctx.strings = acc["strings"] + sorted(acc["names"])
        ctx.want_strings = True
        ctx.summary = f"Python {ver} bytecode for {os.path.basename(code.co_filename)}; full disassembly written."
    else:
        ctx.summary = f"Python {ver} bytecode (KaiYou runs Python {RUNNING_PY}, so it can't unmarshal it directly)."
    _decompile_pycs_single(ctx, ver)


def _decompile_pycs_single(ctx: _Ctx, ver: str) -> None:
    if not ctx.deep:
        return
    tool = find_pycdc()
    if not tool:
        ctx.need("pycdc", "decompile .pyc back into .py source (any Python version)")
        return
    target = os.path.join(ctx.out_dir, os.path.splitext(ctx.name)[0] + ".decompiled.py")
    run_tool([tool, ctx.path], target, timeout=min(TOOL_TIMEOUT, 120))
    ctx.tool("pycdc")
    if os.path.isfile(target) and os.path.getsize(target):
        ctx.out(target)
        with open(target, "r", encoding="utf-8", errors="replace") as f:
            ctx.add("Decompiled source (pycdc)", "```python\n" + f.read(3000) + "\n```")


# =========================================================================== Java
_JPRIM = {"B": "byte", "C": "char", "D": "double", "F": "float", "I": "int", "J": "long", "S": "short",
          "Z": "boolean", "V": "void"}


def _jtype(desc: str, i: int = 0) -> tuple[str, int]:
    dims = 0
    while i < len(desc) and desc[i] == "[":
        dims += 1
        i += 1
    if i >= len(desc):
        return "?", i
    c = desc[i]
    if c == "L":
        j = desc.find(";", i)
        if j < 0:
            return desc[i + 1:], len(desc)
        t = desc[i + 1:j].replace("/", ".")
        i = j + 1
        if t.startswith("java.lang.") and t.count(".") == 2:
            t = t[10:]
    else:
        t = _JPRIM.get(c, "?")
        i += 1
    return t + "[]" * dims, i


def _jflags(f: int, kind: str) -> str:
    out = []
    for bit, w in ((1, "public"), (2, "private"), (4, "protected"), (8, "static"), (0x10, "final")):
        if f & bit:
            out.append(w)
    if kind == "m":
        for bit, w in ((0x20, "synchronized"), (0x100, "native"), (0x400, "abstract")):
            if f & bit:
                out.append(w)
    elif kind == "f":
        for bit, w in ((0x40, "volatile"), (0x80, "transient")):
            if f & bit:
                out.append(w)
    return " ".join(out)


def parse_class(data: bytes) -> dict:
    if data[:4] != b"\xca\xfe\xba\xbe":
        raise ValueError("not a class file")
    minor, major, cpn = struct.unpack_from(">HHH", data, 4)
    p = 10
    cp: list = [None] * cpn
    i = 1
    while i < cpn:
        tag = data[p]
        if tag == 1:
            ln = struct.unpack_from(">H", data, p + 1)[0]
            cp[i] = ("utf8", data[p + 3:p + 3 + ln].decode("utf-8", "replace"))
            p += 3 + ln
        elif tag in (3, 4):
            cp[i] = ("int" if tag == 3 else "float", struct.unpack_from(">i" if tag == 3 else ">f", data, p + 1)[0])
            p += 5
        elif tag in (5, 6):
            cp[i] = ("long" if tag == 5 else "double", struct.unpack_from(">q" if tag == 5 else ">d", data, p + 1)[0])
            p += 9
            i += 1
        elif tag in (7, 8, 16, 19, 20):
            cp[i] = ({7: "class", 8: "string", 16: "mtype", 19: "module", 20: "package"}[tag],
                     struct.unpack_from(">H", data, p + 1)[0])
            p += 3
        elif tag in (9, 10, 11, 12, 17, 18):
            cp[i] = ({9: "fref", 10: "mref", 11: "imref", 12: "nat", 17: "dyn", 18: "indy"}[tag],
                     struct.unpack_from(">HH", data, p + 1))
            p += 5
        elif tag == 15:
            cp[i] = ("mhandle", struct.unpack_from(">BH", data, p + 1))
            p += 4
        else:
            raise ValueError(f"bad constant pool tag {tag} at {p}")
        i += 1

    def U(idx):
        e = cp[idx] if 0 < idx < len(cp) else None
        return e[1] if e and e[0] == "utf8" else ""

    def C(idx):
        e = cp[idx] if 0 < idx < len(cp) else None
        return U(e[1]).replace("/", ".") if e and e[0] == "class" else ""

    acc, this, sup, nint = struct.unpack_from(">HHHH", data, p)
    p += 8
    ifaces = [C(struct.unpack_from(">H", data, p + 2 * k)[0]) for k in range(nint)]
    p += 2 * nint

    def members(p):
        n = struct.unpack_from(">H", data, p)[0]
        p += 2
        out = []
        for _ in range(n):
            f, ni, di, na = struct.unpack_from(">HHHH", data, p)
            p += 8
            for _ in range(na):
                alen = struct.unpack_from(">I", data, p + 2)[0]
                p += 6 + alen
            out.append((f, U(ni), U(di)))
        return out, p

    fields, p = members(p)
    methods, p = members(p)
    strings = [U(e[1]) for e in cp if e and e[0] == "string"]
    classes = [C(k) for k, e in enumerate(cp) if e and e[0] == "class"]
    mrefs = []
    for e in cp:
        if e and e[0] in ("mref", "imref"):
            ci, nat = e[1]
            ne = cp[nat] if 0 < nat < len(cp) else None
            if ne and ne[0] == "nat":
                mrefs.append(f"{C(ci)}.{U(ne[1][0])}")
    return {"major": major, "minor": minor, "access": acc, "name": C(this), "super": C(sup),
            "interfaces": ifaces, "fields": fields, "methods": methods, "strings": strings,
            "classes": classes, "methodrefs": mrefs}


def java_version(major: int) -> str:
    if major >= 49:
        return f"Java {major - 44}"
    return {45: "Java 1.1", 46: "Java 1.2", 47: "Java 1.3", 48: "Java 1.4"}.get(major, f"class v{major}")


def class_skeleton(c: dict) -> str:
    acc = c["access"]
    kind = "interface" if acc & 0x200 else "enum" if acc & 0x4000 else "class"
    if acc & 0x2000:
        kind = "@interface"
    mods = " ".join(x for x in ("public" if acc & 1 else "", "final" if acc & 0x10 and kind == "class" else "",
                                "abstract" if acc & 0x400 and kind == "class" else "") if x)
    head = f"{mods + ' ' if mods else ''}{kind} {c['name']}"
    if c["super"] and c["super"] not in ("java.lang.Object", "java.lang.Enum"):
        head += f" extends {c['super']}"
    if c["interfaces"]:
        head += (" extends " if kind == "interface" else " implements ") + ", ".join(
            x[10:] if x.startswith("java.lang.") and x.count(".") == 2 else x for x in c["interfaces"])
    lines = [head + " {"]
    for f, n, d in c["fields"]:
        t, _ = _jtype(d)
        lines.append(f"    {_jflags(f, 'f') + ' ' if _jflags(f, 'f') else ''}{t} {n};")
    simple = c["name"].split(".")[-1]
    for f, n, d in c["methods"]:
        if n == "<clinit>":
            lines.append("    static { … }")
            continue
        params = []
        i = 1
        while i < len(d) and d[i] != ")":
            t, i = _jtype(d, i)
            params.append(t)
        ret, _ = _jtype(d, i + 1) if i < len(d) else ("void", 0)
        if f & 0x80 and params and params[-1].endswith("[]"):
            params[-1] = params[-1][:-2] + "..."
        args = ", ".join(f"{t} arg{k}" for k, t in enumerate(params))
        fl = _jflags(f, "m")
        if n == "<init>":
            lines.append(f"    {fl + ' ' if fl else ''}{simple}({args});")
        else:
            lines.append(f"    {fl + ' ' if fl else ''}{ret} {n}({args});")
    lines.append("}")
    return "\n".join(lines)


def _java_caps(classes, mrefs) -> dict:
    return capabilities(list(classes) + list(mrefs))


def _analyze_class(ctx: _Ctx) -> None:
    data = bytes(ctx.buf[:MAX_MEM_BYTES])
    c = parse_class(data)
    ctx.type = f"Java class file ({java_version(c['major'])})"
    ctx.summary = f"Java class {c['name']} — {len(c['methods'])} methods, {len(c['fields'])} fields."
    sk = class_skeleton(c)
    ctx.write("class_skeleton.java.txt", sk)
    ctx.add("Class outline", "```java\n" + sk[:5000] + "\n```")
    ext = sorted({x for x in c["classes"] if x and not x.startswith(c["name"])})
    ctx.add("Referenced classes", ", ".join(ext[:80]))
    ctx.add("Capabilities (Java API usage — heuristic)", _caps_md(_java_caps(c["classes"], c["methodrefs"])))
    ctx.strings = c["strings"]
    if c["strings"]:
        ctx.add("String constants", "\n".join(f"- {s[:160]}" for s in _dedup(c["strings"], 50)))
    ctx.want_strings = False
    _java_decompile(ctx)


def _java_decompile(ctx: _Ctx, apk: bool = False) -> None:
    if not ctx.deep:
        return
    dest = os.path.join(ctx.out_dir, "src")
    jadx = find_jadx()
    java = find_java()
    cfr = find_cfr()
    if not apk and java and cfr:
        rc, tail = run_tool([java, "-Xmx1g", "-jar", cfr, ctx.path, "--outputdir", dest, "--silent", "true"],
                            os.path.join(ctx.out_dir, "logs", "cfr.log"))
        ctx.tool("CFR")
    elif jadx:
        rc, tail = run_tool([jadx, "-d", dest, "-j", "2", ctx.path], os.path.join(ctx.out_dir, "logs", "jadx.log"))
        ctx.tool("jadx")
    else:
        if apk:
            ctx.need("jadx", "decompile the Android app's DEX bytecode into Java source")
        else:
            ctx.need("CFR", "decompile Java bytecode into readable Java source")
            if not java:
                ctx.need("java", "CFR runs on Java")
            ctx.need("jadx", "alternative Java/Android decompiler")
        return
    srcs = glob.glob(os.path.join(dest, "**", "*.java"), recursive=True)
    if srcs:
        ctx.out(dest)
        srcs.sort(key=lambda s: (("/R.java" in s or "android" in s.replace("\\", "/").split("/src/")[-1][:12]), len(s)))
        with open(srcs[0], "r", encoding="utf-8", errors="replace") as f:
            sample = f.read(2500)
        ctx.add("Java decompilation", f"{len(srcs)} .java files in {dest}. Sample ({os.path.basename(srcs[0])}):\n"
                                      f"```java\n{sample}\n```")
    else:
        ctx.errors.append(f"Java decompiler produced no .java files (rc={rc}): {tail[-300:]}")


# =========================================================================== zip family
def _zip_kind(names: set[str]) -> str:
    if "AndroidManifest.xml" in names and any(n.endswith(".dex") for n in names):
        return "apk"
    if "base/manifest/AndroidManifest.xml" in names:
        return "aab"
    if "[Content_Types].xml" in names:
        if any(n.startswith("word/") for n in names):
            return "docx"
        if any(n.startswith("xl/") for n in names):
            return "xlsx"
        if any(n.startswith("ppt/") for n in names):
            return "pptx"
        if "extension.vsixmanifest" in names:
            return "vsix"
        if any(n.endswith(".nuspec") for n in names):
            return "nupkg"
        return "ooxml"
    if "META-INF/MANIFEST.MF" in names or any(n.endswith(".class") for n in names):
        return "jar"
    if any(n.endswith(".nuspec") for n in names):
        return "nupkg"
    return "zip"


def extract_zip(ctx: _Ctx, zf: zipfile.ZipFile, dest: str, only=None) -> int:
    n = 0
    os.makedirs(dest, exist_ok=True)
    for zi in zf.infolist():
        if zi.is_dir():
            continue
        if only and not only(zi.filename):
            continue
        if zi.flag_bits & 1:
            continue  # encrypted
        if zi.compress_size and zi.file_size / max(1, zi.compress_size) > 500 and zi.file_size > 50 * 1024 * 1024:
            ctx.errors.append(f"skipped suspicious zip-bomb member {zi.filename}")
            continue
        target = safe_join(dest, zi.filename)
        if not target or not ctx.budget.allow(zi.file_size):
            continue
        os.makedirs(os.path.dirname(target), exist_ok=True)
        try:
            with zf.open(zi) as src, open(target, "wb") as dst:
                copied = 0
                while True:
                    chunk = src.read(1 << 20)
                    if not chunk:
                        break
                    copied += len(chunk)
                    if copied > EXTRACT_MAX_FILE:
                        break
                    dst.write(chunk)
            n += 1
        except Exception as e:
            ctx.errors.append(f"extract {zi.filename}: {e}")
    return n


def _listing_md(rows: list[tuple[str, int]], cap: int = 60) -> str:
    out = [f"- {n} ({_fmt_size(s)})" for n, s in rows[:cap]]
    if len(rows) > cap:
        out.append(f"- … {len(rows) - cap} more (see listing.txt)")
    return "\n".join(out)


def _analyze_zip(ctx: _Ctx) -> None:
    try:
        zf = zipfile.ZipFile(ctx.path)
    except Exception as e:
        ctx.type = "ZIP archive (damaged)"
        ctx.summary = f"Looks like ZIP but can't be opened: {e}"
        return
    with zf:
        infos = zf.infolist()
        names = {i.filename for i in infos}
        kind = _zip_kind(names)
        rows = [(i.filename, i.file_size) for i in infos]
        total = sum(s for _, s in rows)
        ctx.write("listing.txt", "\n".join(f"{s:>12}  {n}" for n, s in rows))
        enc = sum(1 for i in infos if i.flag_bits & 1)
        ctx.fact("Entries", f"{len(infos)} ({_fmt_size(total)} uncompressed)" + (f", {enc} encrypted" if enc else ""))
        if kind == "jar":
            _analyze_jar(ctx, zf)
        elif kind in ("apk", "aab"):
            _analyze_apk(ctx, zf, kind)
        elif kind in ("docx", "xlsx", "pptx", "ooxml"):
            ctx.type = {"docx": "Word document (.docx)", "xlsx": "Excel workbook (.xlsx)",
                        "pptx": "PowerPoint deck (.pptx)"}.get(kind, "Office Open XML document")
            macros = [n for n in names if n.lower().endswith("vbaproject.bin")]
            ext = [n for n in names if "externalLink" in n or n.endswith(".rels")]
            ctx.fact("Macros (VBA)", "YES — vbaProject.bin present" if macros else "none")
            core = ""
            if "docProps/core.xml" in names:
                core = zf.read("docProps/core.xml")[:4000].decode("utf-8", "replace")
                for tag in ("dc:title", "dc:creator", "cp:lastModifiedBy", "dcterms:created", "dcterms:modified"):
                    m = re.search(rf"<{tag}[^>]*>([^<]*)</{tag}>", core)
                    if m:
                        ctx.fact(tag.split(":")[1], m.group(1))
            rel_urls = []
            for n in ext[:50]:
                try:
                    rel_urls += re.findall(r'Target="(https?://[^"]+)"', zf.read(n)[:200000].decode("utf-8", "replace"))
                except Exception:
                    pass
            if rel_urls:
                ctx.add("External links / remote templates", "\n".join(f"- {u}" for u in _dedup(rel_urls, 30)))
            ctx.summary = f"{ctx.type}; macros: {'yes' if macros else 'no'}."
            n = extract_zip(ctx, zf, os.path.join(ctx.out_dir, "extracted"))
            ctx.out(os.path.join(ctx.out_dir, "extracted"))
            ctx.add("Contents", _listing_md(rows))
        else:
            ctx.type = {"vsix": "VS Code / Visual Studio extension (.vsix)", "nupkg": "NuGet package (.nupkg)"}.get(
                kind, "ZIP archive")
            dest = os.path.join(ctx.out_dir, "extracted")
            n = extract_zip(ctx, zf, dest)
            ctx.out(dest)
            ctx.summary = f"{ctx.type} with {len(infos)} entries; extracted {n} files."
            ctx.add("Contents", _listing_md(rows))
            _summarize_extracted(ctx, dest)
    ctx.want_strings = False


def _summarize_extracted(ctx: _Ctx, dest: str, max_children: int = 3) -> None:
    """Identify interesting files inside an extracted tree; deep-analyze a few."""
    interesting = []
    by_kind: dict[str, int] = {}
    count = 0
    for root, _, files in os.walk(dest):
        for fn in files:
            count += 1
            if count > 3000:
                break
            p = os.path.join(root, fn)
            try:
                with open(p, "rb") as f:
                    head = f.read(4096)
                k = detect(head, len(head) or os.path.getsize(p), fn)
            except Exception:
                continue
            by_kind[k] = by_kind.get(k, 0) + 1
            if k in ("pe", "elf", "macho", "class", "dex", "pyc", "flp", "asar", "zip", "lnk") or \
                    fn.lower().endswith((".ps1", ".bat", ".cmd", ".vbs", ".js", ".hta")):
                interesting.append((k, p))
    if by_kind:
        ctx.add("Extracted file types", ", ".join(f"{k}×{v}" for k, v in sorted(by_kind.items(), key=lambda x: -x[1])))
    if interesting:
        rel = [os.path.relpath(p, dest) for _, p in interesting[:40]]
        ctx.add("Notable extracted files", "\n".join(f"- {r}" for r in rel))
        prio = {"flp": 0, "pe": 1, "asar": 2, "pyc": 3, "class": 4, "dex": 4, "elf": 5, "macho": 5}
        interesting.sort(key=lambda x: prio.get(x[0], 9))
        for k, p in interesting[:max_children]:
            _child(ctx, p, "Nested", max_chars=1500)


def _analyze_jar(ctx: _Ctx, zf: zipfile.ZipFile) -> None:
    names = [i.filename for i in zf.infolist()]
    classes = [n for n in names if n.endswith(".class")]
    manifest = ""
    if "META-INF/MANIFEST.MF" in names:
        manifest = zf.read("META-INF/MANIFEST.MF")[:20000].decode("utf-8", "replace")
    mc = re.search(r"^Main-Class:\s*(\S+)", manifest, re.M)
    ctx.type = "Java JAR" + (" (runnable)" if mc else "")
    if mc:
        ctx.fact("Main-Class", mc.group(1))
    for key in ("Implementation-Title", "Implementation-Version", "Created-By", "Automatic-Module-Name",
                "Plugin-Class", "Premain-Class"):
        m = re.search(rf"^{key}:\s*(.+)$", manifest, re.M)
        if m:
            ctx.fact(key, m.group(1).strip())
    pkgs: dict[str, int] = {}
    for n in classes:
        pk = n.rsplit("/", 1)[0].replace("/", ".") if "/" in n else "(default)"
        pkgs[pk] = pkgs.get(pk, 0) + 1
    ctx.add(f"Packages ({len(pkgs)}) / classes ({len(classes)})",
            "\n".join(f"- {p}: {c}" for p, c in sorted(pkgs.items(), key=lambda x: -x[1])[:40]))
    skel, all_cls, all_mr, all_str = [], [], [], []
    versions = set()
    parsed = 0
    main_sk = ""
    for n in classes[:400]:
        try:
            zi = zf.getinfo(n)
            if zi.file_size > 4 * 1024 * 1024:
                continue
            c = parse_class(zf.read(n))
            parsed += 1
            versions.add(c["major"])
            sk = class_skeleton(c)
            skel.append(sk)
            all_cls += c["classes"]
            all_mr += c["methodrefs"]
            all_str += c["strings"]
            if mc and c["name"] == mc.group(1):
                main_sk = sk
        except Exception as e:
            ctx.errors.append(f"class {n}: {e}")
    if skel:
        ctx.write("class_skeletons.java.txt", "\n\n".join(skel))
    if versions:
        ctx.fact("Bytecode", ", ".join(java_version(v) for v in sorted(versions)))
    if main_sk:
        ctx.add("Main class outline", "```java\n" + main_sk[:3000] + "\n```")
    elif skel:
        ctx.add("Sample class outline", "```java\n" + skel[0][:2000] + "\n```")
    ctx.add("Capabilities (Java API usage — heuristic)", _caps_md(_java_caps(all_cls, all_mr)))
    ctx.strings = _dedup(all_str)
    ctx.summary = (f"Java archive with {len(classes)} classes in {len(pkgs)} packages" +
                   (f", main class {mc.group(1)}" if mc else "") + f"; outlined {parsed} classes.")
    res = [n for n in names if not n.endswith(".class") and not n.endswith("/")]
    if res:
        ctx.add("Non-class resources", _listing_md([(n, zf.getinfo(n).file_size) for n in res], 30))
    dest = os.path.join(ctx.out_dir, "extracted")
    extract_zip(ctx, zf, dest, only=lambda n: not n.endswith(".class"))
    _java_decompile(ctx)


# --------------------------------------------------------------------- Android
def parse_axml(data: bytes) -> str:
    """Decode Android binary XML (AndroidManifest.xml) into readable XML text."""
    if len(data) < 8 or struct.unpack_from("<H", data, 0)[0] != 0x0003:
        raise ValueError("not binary XML")
    strings: list[str] = []
    p = struct.unpack_from("<H", data, 2)[0]
    out: list[str] = []
    ns_pending: list[tuple[str, str]] = []
    prefixes: dict[str, str] = {}
    depth = 0

    def S(i):
        return strings[i] if 0 <= i < len(strings) else ""

    while p + 8 <= len(data):
        ctype, hsize, csize = struct.unpack_from("<HHI", data, p)
        if csize < 8:
            break
        if ctype == 0x0001:  # string pool
            count, _, flags, sstart, _ = struct.unpack_from("<IIIII", data, p + 8)
            utf8 = bool(flags & 0x100)
            offs = struct.unpack_from(f"<{count}I", data, p + hsize) if count else ()
            base = p + sstart
            for o in offs:
                q = base + o
                try:
                    if utf8:
                        n1 = data[q]
                        q += 2 if n1 & 0x80 else 1
                        n2 = data[q]
                        if n2 & 0x80:
                            n2 = ((n2 & 0x7F) << 8) | data[q + 1]
                            q += 2
                        else:
                            q += 1
                        strings.append(data[q:q + n2].decode("utf-8", "replace"))
                    else:
                        n = struct.unpack_from("<H", data, q)[0]
                        q += 2
                        if n & 0x8000:
                            n = ((n & 0x7FFF) << 16) | struct.unpack_from("<H", data, q)[0]
                            q += 2
                        strings.append(data[q:q + 2 * n].decode("utf-16-le", "replace"))
                except Exception:
                    strings.append("")
        elif ctype == 0x0100:  # start namespace
            pfx, uri = struct.unpack_from("<II", data, p + 16)
            prefixes[S(uri)] = S(pfx)
            ns_pending.append((S(pfx), S(uri)))
        elif ctype == 0x0102:  # start element
            ns, name, astart, asize, acount = struct.unpack_from("<IIHHH", data, p + 16)
            attrs = []
            for k in range(acount):
                a = p + 16 + astart + k * (asize or 20)
                ans, aname, raw, _, _, dtype, dval = struct.unpack_from("<IIIHBBI", data, a)
                key = S(aname)
                if ans != 0xFFFFFFFF and S(ans) in prefixes:
                    key = prefixes[S(ans)] + ":" + key
                if raw != 0xFFFFFFFF:
                    val = S(raw)
                elif dtype == 0x03:
                    val = S(dval)
                elif dtype == 0x12:
                    val = "true" if dval else "false"
                elif dtype == 0x10:
                    val = str(struct.unpack("<i", struct.pack("<I", dval))[0])
                elif dtype == 0x11:
                    val = f"0x{dval:08x}"
                elif dtype == 0x01:
                    val = f"@0x{dval:08x}"
                elif dtype == 0x02:
                    val = f"?0x{dval:08x}"
                elif dtype == 0x04:
                    val = str(struct.unpack("<f", struct.pack("<I", dval))[0])
                else:
                    val = f"0x{dval:x}"
                val = val.replace("&", "&amp;").replace('"', "&quot;").replace("<", "&lt;")
                attrs.append(f'{key}="{val}"')
            for pfx, uri in ns_pending:
                attrs.insert(0, f'xmlns:{pfx}="{uri}"')
            ns_pending = []
            ind = "  " * depth
            if len(attrs) > 2:
                out.append(f"{ind}<{S(name)}\n" + "\n".join(f"{ind}    {a}" for a in attrs) + ">")
            else:
                out.append(f"{ind}<{S(name)}{''.join(' ' + a for a in attrs)}>")
            depth += 1
        elif ctype == 0x0103:  # end element
            depth = max(0, depth - 1)
            name = struct.unpack_from("<I", data, p + 20)[0]
            out.append(f"{'  ' * depth}</{S(name)}>")
        elif ctype == 0x0104:  # CDATA
            out.append("  " * depth + S(struct.unpack_from("<I", data, p + 16)[0]))
        p += csize
    return '<?xml version="1.0" encoding="utf-8"?>\n' + "\n".join(out) + "\n"


def parse_dex(data: bytes) -> dict:
    if data[:4] != b"dex\n":
        raise ValueError("not dex")
    ver = data[4:7].decode("ascii", "replace")
    (sids_n, sids_off, tids_n, tids_off, _, _, _, _, mids_n, _, cdefs_n, cdefs_off) = struct.unpack_from("<12I", data, 0x38)

    def string(i):
        if i >= sids_n:
            return ""
        off = struct.unpack_from("<I", data, sids_off + 4 * i)[0]
        # uleb128 length
        n = shift = 0
        while True:
            c = data[off]
            off += 1
            n |= (c & 0x7F) << shift
            shift += 7
            if not c & 0x80:
                break
        end = data.find(b"\0", off)
        return data[off:end if end >= 0 else off + n * 3].decode("utf-8", "replace")

    classes = []
    for k in range(min(cdefs_n, 20000)):
        cidx = struct.unpack_from("<I", data, cdefs_off + 32 * k)[0]
        if cidx < tids_n:
            d = string(struct.unpack_from("<I", data, tids_off + 4 * cidx)[0])
            classes.append(d[1:-1].replace("/", ".") if d.startswith("L") else d)
    all_strings = [string(i) for i in range(min(sids_n, 30000))]
    return {"version": ver, "strings": sids_n, "types": tids_n, "methods": mids_n, "classes": classes,
            "string_list": all_strings}


def _analyze_apk(ctx: _Ctx, zf: zipfile.ZipFile, kind: str) -> None:
    names = [i.filename for i in zf.infolist()]
    dexes = [n for n in names if re.search(r"(^|/)classes\d*\.dex$", n)]
    ctx.type = "Android app (.apk)" if kind == "apk" else "Android App Bundle (.aab)"
    man_name = "AndroidManifest.xml" if kind == "apk" else "base/manifest/AndroidManifest.xml"
    xml = ""
    try:
        raw = zf.read(man_name)
        if kind == "apk":
            xml = parse_axml(raw)
        else:
            xml = raw.decode("utf-8", "replace") if raw[:1] == b"<" else ""
            if not xml:
                ctx.errors.append("AAB manifest is protobuf-encoded; showing strings only")
                xml = "\n".join(extract_strings(raw, limit=400))
        ctx.write("AndroidManifest.xml", xml)
    except Exception as e:
        ctx.err("AndroidManifest", e)
    pkg = re.search(r'\bpackage="([^"]+)"', xml)
    vname = re.search(r'versionName="([^"]+)"', xml)
    perms = _dedup(re.findall(r'<uses-permission[^>]*?android:name="([^"]+)"', xml, re.S))
    comps = {}
    for tag in ("activity", "service", "receiver", "provider"):
        comps[tag] = _dedup(re.findall(rf'<{tag}\b[^>]*?android:name="([^"]+)"', xml, re.S))
    sdk = re.search(r'minSdkVersion="([^"]+)"', xml)
    tsdk = re.search(r'targetSdkVersion="([^"]+)"', xml)
    if pkg:
        ctx.fact("Package", pkg.group(1))
    if vname:
        ctx.fact("Version", vname.group(1))
    if sdk or tsdk:
        ctx.fact("SDK", f"min {sdk.group(1) if sdk else '?'}, target {tsdk.group(1) if tsdk else '?'}")
    ctx.fact("DEX files", len(dexes))
    natives = sorted({n.split("/")[1] for n in names if n.startswith("lib/") and n.count("/") >= 2})
    if natives:
        ctx.fact("Native libraries for", ", ".join(natives))
    if perms:
        ctx.add(f"Permissions ({len(perms)})", "\n".join(f"- {p}" for p in perms[:60]))
    comp_lines = [f"- {k}s ({len(v)}): " + ", ".join(v[:15]) for k, v in comps.items() if v]
    if comp_lines:
        ctx.add("Components", "\n".join(comp_lines))
    all_classes, all_strings = [], []
    for d in dexes[:8]:
        try:
            zi = zf.getinfo(d)
            if zi.file_size > 150 * 1024 * 1024:
                continue
            info = parse_dex(zf.read(d))
            all_classes += info["classes"]
            all_strings += info["string_list"]
            ctx.fact(d, f"dex v{info['version']}: {len(info['classes'])} classes, {info['methods']} method refs")
        except Exception as e:
            ctx.err(d, e)
    if all_classes:
        ctx.write("dex_classes.txt", "\n".join(all_classes))
        pkgs: dict[str, int] = {}
        for c in all_classes:
            pk = c.rsplit(".", 1)[0] if "." in c else "(default)"
            pk = ".".join(pk.split(".")[:3])
            pkgs[pk] = pkgs.get(pk, 0) + 1
        ctx.add("Top packages in code", "\n".join(f"- {p}: {n} classes" for p, n in
                                                  sorted(pkgs.items(), key=lambda x: -x[1])[:25]))
    ctx.strings = [s for s in all_strings if len(s) >= 5][:MAX_STRINGS]
    ctx.add("Capabilities (from permissions)", _caps_from_perms(perms))
    ctx.summary = (f"Android app {pkg.group(1) if pkg else ''} with {len(dexes)} dex file(s), "
                   f"{len(perms)} permissions, {len(all_classes)} classes.")
    dest = os.path.join(ctx.out_dir, "extracted")
    extract_zip(ctx, zf, dest, only=lambda n: not n.endswith(".dex") and not n.startswith("res/"))
    ctx.out(dest)
    _java_decompile(ctx, apk=True)


def _caps_from_perms(perms) -> str:
    groups = {"network": ("INTERNET", "ACCESS_NETWORK_STATE", "ACCESS_WIFI_STATE"),
              "location": ("LOCATION",), "camera/microphone": ("CAMERA", "RECORD_AUDIO"),
              "SMS/calls": ("SMS", "CALL_PHONE", "READ_CALL_LOG", "READ_PHONE_STATE"),
              "contacts/accounts": ("CONTACTS", "GET_ACCOUNTS"), "storage": ("STORAGE", "MEDIA"),
              "accessibility/overlay": ("BIND_ACCESSIBILITY_SERVICE", "SYSTEM_ALERT_WINDOW"),
              "install apps": ("REQUEST_INSTALL_PACKAGES",), "boot start": ("RECEIVE_BOOT_COMPLETED",)}
    lines = []
    for g, keys in groups.items():
        hit = [p.split(".")[-1] for p in perms if any(k in p for k in keys)]
        if hit:
            lines.append(f"- **{g}**: {', '.join(_dedup(hit))}")
    return "\n".join(lines) or "- none notable"


def _analyze_dex(ctx: _Ctx) -> None:
    info = parse_dex(bytes(ctx.buf[:MAX_MEM_BYTES]))
    ctx.type = f"Android DEX bytecode (v{info['version']})"
    ctx.summary = f"{len(info['classes'])} classes, {info['methods']} method references."
    ctx.write("dex_classes.txt", "\n".join(info["classes"]))
    ctx.add("Classes", "\n".join(f"- {c}" for c in info["classes"][:60]))
    ctx.strings = [s for s in info["string_list"] if len(s) >= 5]
    _java_decompile(ctx, apk=True)


# =========================================================================== ELF / Mach-O
_ELF_MACH = {3: "x86", 62: "x86-64", 40: "ARM", 183: "AArch64", 8: "MIPS", 20: "PowerPC", 21: "PowerPC64",
             243: "RISC-V", 2: "SPARC", 247: "BPF"}


def _analyze_elf(ctx: _Ctx) -> None:
    b = ctx.buf
    cls, data_enc, _, osabi = b[4], b[5], b[6], b[7]
    e = "<" if data_enc == 1 else ">"
    is64 = cls == 2
    if is64:
        etype, mach, _, entry, phoff, shoff, _, _, _, _, shentsize, shnum, shstrndx = _u(e + "HHIQQQIHHHHHH", b, 16)
    else:
        etype, mach, _, entry, phoff, shoff, _, _, _, _, shentsize, shnum, shstrndx = _u(e + "HHIIIIIHHHHHH", b, 16)
    types_ = {1: "relocatable object (.o)", 2: "executable", 3: "shared object / PIE executable", 4: "core dump"}
    arch = _ELF_MACH.get(mach, f"machine {mach}")
    ctx.type = f"ELF {'64' if is64 else '32'}-bit {types_.get(etype, etype)} ({arch})"
    ctx.fact("Entry point", hex(entry))
    ctx.fact("OS ABI", {0: "System V/Linux", 3: "Linux", 9: "FreeBSD", 97: "ARM"}.get(osabi, osabi))
    secs = []
    for i in range(min(shnum, 400)):
        o = shoff + i * shentsize
        if o + shentsize > ctx.size:
            break
        if is64:
            name, stype, flags, addr, off, size, link = _u(e + "IIQQQQI", b, o)
        else:
            name, stype, flags, addr, off, size, link = _u(e + "IIIIIII", b, o)
        secs.append({"name_off": name, "type": stype, "addr": addr, "off": off, "size": size, "link": link})
    if secs and shstrndx < len(secs):
        so = secs[shstrndx]["off"]
        for s in secs:
            s["name"] = _cstr(b, so + s["name_off"], 64)
    for s in secs:
        s.setdefault("name", "?")
    if secs:
        ctx.add("Sections", ", ".join(f"{s['name']}({_fmt_size(s['size'])})" for s in secs if s["name"])[:2500])
    needed, syms = [], []
    dyn = next((s for s in secs if s["type"] == 6), None)
    if dyn and dyn["link"] < len(secs):
        strtab = secs[dyn["link"]]["off"]
        esz = 16 if is64 else 8
        for i in range(min(dyn["size"] // esz, 4096)):
            tag, val = _u(e + ("qQ" if is64 else "iI"), b, dyn["off"] + i * esz)
            if tag == 0:
                break
            if tag == 1:
                needed.append(_cstr(b, strtab + val, 256))
            elif tag == 14:
                ctx.fact("SONAME", _cstr(b, strtab + val, 256))
    dsym = next((s for s in secs if s["type"] == 11), None)
    if dsym and dsym["link"] < len(secs):
        strtab = secs[dsym["link"]]["off"]
        esz = 24 if is64 else 16
        for i in range(1, min(dsym["size"] // esz, 20000)):
            o = dsym["off"] + i * esz
            nm = _u(e + "I", b, o)[0]
            shndx = _u(e + "H", b, o + (6 if is64 else 14))[0]
            if shndx == 0:  # undefined -> imported
                n = _cstr(b, strtab + nm, 200)
                if n:
                    syms.append(n.split("@")[0])
    if needed:
        ctx.add("Shared libraries needed", ", ".join(needed))
    if syms:
        ctx.write("imported_symbols.txt", "\n".join(syms))
        ctx.add(f"Imported symbols ({len(syms)})", ", ".join(syms[:120]))
    ctx.add("Capabilities (from imported symbols — heuristic)", _caps_md(capabilities(syms, needed)))
    names = {s["name"] for s in secs}
    tech = []
    if ".go.buildinfo" in names or ".gopclntab" in names:
        tech.append("Go")
    if any(".rustc" in n for n in names) or b.find(b"/rustc/") >= 0:
        tech.append("Rust")
    if ".note.go.buildid" in names:
        tech.append("Go")
    if not any(s["name"] == ".symtab" for s in secs):
        tech.append("stripped")
    ctx.fact("Notes", ", ".join(_dedup(tech)))
    ctx.summary = f"{ctx.type}; {len(needed)} shared libs, {len(syms)} imported symbols."
    if ctx.deep:
        _native_decompile(ctx)


_MACHO_CPU = {7: "x86", 0x01000007: "x86_64", 12: "ARM", 0x0100000C: "ARM64", 18: "PowerPC"}


def _analyze_macho(ctx: _Ctx) -> None:
    b = ctx.buf
    magic = bytes(b[:4])
    base = 0
    if magic == b"\xca\xfe\xba\xbe":
        n = _u(">I", b, 4)[0]
        archs = []
        for i in range(min(n, 10)):
            cpu, _, off, size, _ = _u(">IIIII", b, 8 + 20 * i)
            archs.append((_MACHO_CPU.get(cpu, hex(cpu)), off, size))
        ctx.fact("Universal binary slices", ", ".join(a for a, _, _ in archs))
        base = archs[0][1] if archs else 0
        magic = bytes(b[base:base + 4])
    e = "<" if magic in (b"\xce\xfa\xed\xfe", b"\xcf\xfa\xed\xfe") else ">"
    is64 = magic in (b"\xcf\xfa\xed\xfe", b"\xfe\xed\xfa\xcf")
    cpu, _, ftype, ncmds, sizeofcmds, flags = _u(e + "IIIIII", b, base + 4)
    ft = {1: "object", 2: "executable", 6: "dylib", 8: "bundle (plugin)", 9: "dylib stub", 10: "dSYM"}.get(ftype, ftype)
    ctx.type = f"Mach-O {'64' if is64 else '32'}-bit {ft} ({_MACHO_CPU.get(cpu, hex(cpu))})"
    p = base + (32 if is64 else 28)
    libs, segs = [], []
    for _ in range(min(ncmds, 512)):
        cmd, size = _u(e + "II", b, p)
        if size < 8:
            break
        if cmd in (0xC, 0xD, 0x80000018, 0x8000001F):
            off = _u(e + "I", b, p + 8)[0]
            libs.append(_cstr(b, p + off, 300))
        elif cmd in (0x1, 0x19):
            segs.append(bytes(b[p + 8:p + 24]).rstrip(b"\0").decode("latin-1"))
        elif cmd == 0x80000028:
            ctx.fact("Entry offset (LC_MAIN)", hex(_u(e + "Q", b, p + 8)[0]))
        elif cmd == 0x1D:
            ctx.fact("Code signature", "present")
        p += size
    ctx.add("Segments", ", ".join(segs))
    if libs:
        ctx.add("Linked libraries", "\n".join(f"- {l}" for l in libs[:80]))
    ctx.summary = f"{ctx.type}; {len(libs)} linked libraries."
    if ctx.deep:
        _native_decompile(ctx)


# =========================================================================== FL Studio
_FL_CHAN_TYPES = {0: "Sampler", 1: "TS404 (legacy)", 2: "Generator plugin", 3: "Layer", 4: "Audio clip",
                  5: "Automation clip"}


def _fl_text(data: bytes, utf16: bool) -> str:
    if not data:
        return ""
    looks16 = len(data) >= 2 and len(data) % 2 == 0 and data[1::2].count(0) >= len(data) // 2 * 0.6
    if utf16 or looks16:
        if looks16 or not utf16:
            return data.decode("utf-16-le", "replace").rstrip("\0").strip()
        try:
            return data.decode("utf-16-le").rstrip("\0").strip()
        except UnicodeDecodeError:
            pass
    return data.rstrip(b"\0").decode("utf-8", "replace").strip()


def parse_flp(buf) -> dict:
    if bytes(buf[:4]) != b"FLhd":
        raise ValueError("not an FL Studio project")
    hlen = struct.unpack_from("<I", buf, 4)[0]
    fmt, nchan, ppq = struct.unpack_from("<hHH", buf, 8)
    p = 8 + hlen
    if bytes(buf[p:p + 4]) != b"FLdt":
        raise ValueError("FLdt chunk missing")
    dlen = struct.unpack_from("<I", buf, p + 4)[0]
    p += 8
    end = min(len(buf), p + dlen)
    proj: dict = {"format": fmt, "header_channels": nchan, "ppq": ppq, "version": "", "tempo": None,
                  "title": "", "author": "", "genre": "", "comments": "", "url": "", "data_path": "",
                  "channels": [], "patterns": {}, "inserts": [], "markers": [], "arrangements": [],
                  "tracks": [], "event_count": 0}
    utf16 = False
    chan = None
    cur_pat = None
    mixer_mode = False
    insert = {"name": "", "effects": []}
    pending_plugin: dict = {}
    n = 0
    while p < end:
        eid = buf[p]
        p += 1
        if eid < 64:
            val = buf[p]
            p += 1
            data = None
        elif eid < 128:
            val = struct.unpack_from("<H", buf, p)[0]
            p += 2
            data = None
        elif eid < 192:
            val = struct.unpack_from("<I", buf, p)[0]
            p += 4
            data = None
        else:
            ln = shift = 0
            while p < end:
                c = buf[p]
                p += 1
                ln |= (c & 0x7F) << shift
                shift += 7
                if not c & 0x80 or shift > 35:
                    break
            data = bytes(buf[p:p + min(ln, 4 * 1024 * 1024)])
            p += ln
            val = None
        n += 1
        if eid == 199:  # FL version
            v = data.rstrip(b"\0").decode("ascii", "replace")
            proj["version"] = v
            try:
                parts = [int(x) for x in re.findall(r"\d+", v)[:2]]
                utf16 = tuple(parts) >= (11, 5)
            except Exception:
                utf16 = True
        elif eid == 156:
            proj["tempo"] = val / 1000.0
        elif eid == 66 and proj["tempo"] is None:
            proj["tempo"] = float(val)
        elif eid == 159:
            proj["build"] = val
        elif eid == 194:
            proj["title"] = _fl_text(data, utf16)
        elif eid == 195:
            proj["comments"] = _fl_text(data, utf16)
        elif eid == 206:
            proj["genre"] = _fl_text(data, utf16)
        elif eid == 207:
            proj["author"] = _fl_text(data, utf16)
        elif eid == 197:
            proj["url"] = _fl_text(data, utf16)
        elif eid == 202:
            proj["data_path"] = _fl_text(data, utf16)
        elif eid == 64:  # new channel
            chan = {"index": val, "name": "", "plugin": "", "type": "", "sample": ""}
            proj["channels"].append(chan)
        elif eid == 21 and chan is not None and not mixer_mode:
            chan["type"] = _FL_CHAN_TYPES.get(val, str(val))
        elif eid == 65:
            cur_pat = val
            proj["patterns"].setdefault(val, "")
        elif eid == 193 and cur_pat is not None:
            proj["patterns"][cur_pat] = _fl_text(data, utf16)
        elif eid == 196 and chan is not None and not mixer_mode:
            chan["sample"] = _fl_text(data, utf16)
        elif eid == 192 and chan is not None and not mixer_mode and not chan["name"]:
            chan["name"] = _fl_text(data, utf16)
        elif eid in (201, 203):
            txt = _fl_text(data, utf16)
            if mixer_mode:
                pending_plugin["internal" if eid == 201 else "name"] = txt
            elif chan is not None:
                if eid == 201:
                    chan["plugin"] = txt
                else:
                    chan["name"] = txt
        elif eid in (236, 98, 147, 204, 149, 154, 95):
            mixer_mode = True
            if eid == 98 and pending_plugin:
                insert["effects"].append(pending_plugin.get("name") or pending_plugin.get("internal") or "?")
                pending_plugin = {}
            elif eid == 204:
                insert["name"] = _fl_text(data, utf16)
            elif eid == 147:
                proj["inserts"].append(insert)
                insert = {"name": "", "effects": []}
        elif eid == 205:
            proj["markers"].append(_fl_text(data, utf16))
        elif eid == 241:
            proj["arrangements"].append(_fl_text(data, utf16))
        elif eid == 239:
            t = _fl_text(data[4:], utf16) if data and len(data) > 4 and not utf16 else _fl_text(data, utf16)
            if t:
                proj["tracks"].append(t)
    if insert["name"] or insert["effects"]:
        proj["inserts"].append(insert)
    proj["event_count"] = n
    return proj


def _analyze_flp(ctx: _Ctx) -> None:
    pr = parse_flp(ctx.buf)
    ctx.type = "FL Studio project (.flp)"
    tempo = f"{pr['tempo']:.3f}".rstrip("0").rstrip(".") + " BPM" if pr["tempo"] else "?"
    chans = pr["channels"]
    pats = {k: v for k, v in pr["patterns"].items()}
    ctx.fact("FL Studio version", pr["version"] or "unknown (very old project)")
    ctx.fact("Tempo", tempo)
    ctx.fact("PPQ", pr["ppq"])
    ctx.fact("Channels", len(chans) or pr["header_channels"])
    ctx.fact("Patterns", len(pats))
    for k in ("title", "author", "genre", "url"):
        ctx.fact(k.capitalize(), pr[k])
    if pr["comments"]:
        ctx.fact("Comments", pr["comments"][:300])
    lines = ["| # | Name | Type | Plugin / instrument | Sample |", "|---|---|---|---|---|"]
    samples = []
    plugins = []
    for c in chans:
        plug = c["plugin"]
        if plug == "Fruity Wrapper":
            plug = f"VST: {c['name']}" if c["name"] else "VST (Fruity Wrapper)"
        if c["plugin"]:
            plugins.append(c["name"] if c["plugin"] == "Fruity Wrapper" and c["name"] else c["plugin"])
        typ = c["type"] or ("Generator plugin" if c["plugin"] else "Sampler" if c["sample"] else "")
        lines.append(f"| {c['index']} | {c['name'] or '-'} | {typ} | {plug or '-'} | "
                     f"{os.path.basename(c['sample'].replace(chr(92), '/')) if c['sample'] else '-'} |")
        if c["sample"]:
            samples.append(c["sample"])
    if chans:
        ctx.add(f"Channel rack ({len(chans)})", "\n".join(lines))
    if pats:
        ctx.add(f"Patterns ({len(pats)})", ", ".join(f"{k}: {v or '(unnamed)'}" for k, v in sorted(pats.items())))
    ins = [(i, x) for i, x in enumerate(pr["inserts"]) if x["name"] or x["effects"]]
    if ins:
        ctx.add("Mixer inserts with names/effects", "\n".join(
            f"- {'Master' if i == 0 else f'Insert {i}'}{(' “' + x['name'] + '”') if x['name'] else ''}: "
            f"{', '.join(x['effects']) or 'no effects'}" for i, x in ins[:60]))
    fx = [e for _, x in ins for e in x["effects"]]
    if plugins or fx:
        ctx.add("Plugins used", "- Instruments: " + (", ".join(_dedup(plugins)) or "none") +
                "\n- Effects: " + (", ".join(_dedup(fx)) or "none"))
    if pr["markers"]:
        ctx.add("Time markers", ", ".join(pr["markers"][:50]))
    if pr["tracks"]:
        ctx.add("Playlist tracks", ", ".join(_dedup(pr["tracks"], 60)))
    if samples:
        missing = []
        for s in samples:
            if "%" in s:  # FL factory placeholders like %FLStudioFactoryData%
                exp = os.path.expandvars(s)
                if exp == s:
                    continue
                s2 = exp
            else:
                s2 = s
            if not os.path.exists(s2):
                missing.append(s)
        ctx.add(f"Samples ({len(samples)})", "\n".join(f"- {s}" for s in _dedup(samples, 80)))
        ctx.fact("Missing samples on this PC", f"{len(missing)}" + (" — " + "; ".join(
            os.path.basename(m.replace(chr(92), '/')) for m in missing[:10]) if missing else ""))
    txt = [f"FL Studio project summary: {ctx.name}", f"Version: {pr['version']}", f"Tempo: {tempo}",
           f"Title: {pr['title']}", f"Author: {pr['author']}", f"Genre: {pr['genre']}", "", "Channels:"]
    txt += [f"  {c['index']:>3}  {c['name'] or '-':<30} {c['plugin'] or '-':<22} {c['sample']}" for c in chans]
    txt += ["", "Patterns:"] + [f"  {k}: {v}" for k, v in sorted(pats.items())]
    txt += ["", "Mixer:"] + [f"  {i}: {x['name']} -> {', '.join(x['effects'])}" for i, x in ins]
    ctx.write("flp_summary.txt", "\n".join(txt))
    ctx.write("flp_summary.json", json.dumps(pr, indent=1, default=str))
    ctx.summary = (f"FL Studio {pr['version'] or ''} project at {tempo}: {len(chans)} channels, {len(pats)} patterns, "
                   f"{len([1 for _, x in ins if x['effects']])} mixer inserts with effects.")
    ctx.want_strings = False


# =========================================================================== media
def _analyze_wav(ctx: _Ctx) -> None:
    b = ctx.buf
    p = 12
    fmt = None
    data_size = 0
    info = {}
    while p + 8 <= ctx.size:
        cid = bytes(b[p:p + 4])
        csz = _u("<I", b, p + 4)[0]
        body = p + 8
        if cid == b"fmt " and csz >= 16:
            fmt = _u("<HHIIHH", b, body)
        elif cid == b"data":
            data_size = csz
        elif cid == b"acid" and csz >= 24:
            flags, root, _, _, beats, den, num, tempo = _u("<IHHfIHHf", b, body)
            info["ACID loop"] = f"{tempo:.2f} BPM, {beats} beats, {num}/{den}, root note {root}" + \
                                (" (one-shot)" if flags & 1 else "")
        elif cid == b"smpl" and csz >= 36:
            unity = _u("<I", b, body + 12)[0]
            nloops = _u("<I", b, body + 28)[0]
            names = "C C# D D# E F F# G G# A A# B".split()
            info["Root note (smpl)"] = f"{names[unity % 12]}{unity // 12 - 1} (MIDI {unity}), loops: {nloops}"
        elif cid == b"LIST" and bytes(b[body:body + 4]) == b"INFO":
            q = body + 4
            while q + 8 <= body + csz:
                tid = bytes(b[q:q + 4]).decode("latin-1")
                tsz = _u("<I", b, q + 4)[0]
                info[f"INFO {tid}"] = bytes(b[q + 8:q + 8 + min(tsz, 300)]).rstrip(b"\0").decode("latin-1")
                q += 8 + tsz + (tsz & 1)
        p = body + csz + (csz & 1)
        if csz == 0 and cid not in (b"data",):
            p += 0
        if p > ctx.size or len(info) > 50:
            break
    ctx.type = "WAV audio"
    if fmt:
        af, ch, sr, br, ba, bps = fmt
        codec = {1: "PCM", 3: "IEEE float", 0xFFFE: "PCM (extensible)", 2: "MS ADPCM", 85: "MP3"}.get(af, f"codec {af}")
        dur = data_size / br if br else 0
        ctx.fact("Format", f"{codec}, {ch} ch, {sr} Hz, {bps}-bit")
        ctx.fact("Duration", f"{dur:.2f} s")
        ctx.summary = f"WAV {codec} {ch}ch {sr} Hz {bps}-bit, {dur:.2f} s."
    for k, v in info.items():
        ctx.fact(k, v)
    ctx.want_strings = False


def _ext80(bts: bytes) -> float:
    exp = ((bts[0] & 0x7F) << 8) | bts[1]
    mant = int.from_bytes(bts[2:10], "big")
    if exp == 0 and mant == 0:
        return 0.0
    return mant * 2.0 ** (exp - 16383 - 63)


def _analyze_aiff(ctx: _Ctx) -> None:
    b = ctx.buf
    p = 12
    ctx.type = "AIFF audio"
    while p + 8 <= ctx.size:
        cid = bytes(b[p:p + 4])
        csz = _u(">I", b, p + 4)[0]
        if cid == b"COMM":
            ch, frames, bits = _u(">hIh", b, p + 8)
            sr = _ext80(bytes(b[p + 16:p + 26]))
            ctx.fact("Format", f"{ch} ch, {sr:.0f} Hz, {bits}-bit")
            ctx.fact("Duration", f"{frames / sr:.2f} s" if sr else "?")
            ctx.summary = f"AIFF {ch}ch {sr:.0f} Hz {bits}-bit."
            break
        p += 8 + csz + (csz & 1)
    ctx.want_strings = False


_ID3_NAMES = {"TIT2": "Title", "TPE1": "Artist", "TALB": "Album", "TBPM": "BPM", "TKEY": "Key", "TCON": "Genre",
              "TYER": "Year", "TDRC": "Year", "TCOM": "Composer", "TPUB": "Publisher", "TSSE": "Encoder",
              "TENC": "Encoded by", "COMM": "Comment", "TRCK": "Track"}


def _analyze_mp3(ctx: _Ctx) -> None:
    b = ctx.buf
    ctx.type = "MP3 audio"
    p = 0
    if bytes(b[:3]) == b"ID3":
        ver = b[3]
        sz = (b[6] << 21) | (b[7] << 14) | (b[8] << 7) | b[9]
        ctx.fact("ID3", f"v2.{ver}")
        q = 10
        end = min(10 + sz, ctx.size)
        while q + 10 <= end:
            fid = bytes(b[q:q + 4]).decode("latin-1", "replace")
            if not fid.strip("\0"):
                break
            raw = bytes(b[q + 4:q + 8])
            fsz = ((raw[0] << 21) | (raw[1] << 14) | (raw[2] << 7) | raw[3]) if ver >= 4 else int.from_bytes(raw, "big")
            body = bytes(b[q + 10:q + 10 + min(fsz, 2000)])
            if fid in _ID3_NAMES and body:
                enc = body[0]
                txt = body[1:]
                if fid == "COMM":
                    txt = txt[3:]
                codec = {0: "latin-1", 1: "utf-16", 2: "utf-16-be", 3: "utf-8"}.get(enc, "latin-1")
                try:
                    val = txt.decode(codec, "replace").replace("\0", " ").strip()
                except Exception:
                    val = ""
                if val:
                    ctx.fact(_ID3_NAMES[fid], val[:200])
            q += 10 + fsz
            if fsz <= 0:
                break
        p = 10 + sz
    # first frame header
    j = p
    lim = min(ctx.size - 4, p + 65536)
    while j < lim:
        if b[j] == 0xFF and (b[j + 1] & 0xE0) == 0xE0:
            h = int.from_bytes(bytes(b[j:j + 4]), "big")
            vid = (h >> 19) & 3
            layer = (h >> 17) & 3
            bri = (h >> 12) & 15
            sri = (h >> 10) & 3
            if vid != 1 and layer == 1 and 0 < bri < 15 and sri < 3:
                br_tab = [0, 32, 40, 48, 56, 64, 80, 96, 112, 128, 160, 192, 224, 256, 320] if vid == 3 else \
                    [0, 8, 16, 24, 32, 40, 48, 56, 64, 80, 96, 112, 128, 144, 160]
                sr_tab = {3: [44100, 48000, 32000], 2: [22050, 24000, 16000], 0: [11025, 12000, 8000]}[vid]
                br = br_tab[bri]
                ctx.fact("Stream", f"MPEG layer III, {br} kbps (first frame), {sr_tab[sri]} Hz")
                ctx.fact("Approx. duration", f"{(ctx.size - p) * 8 / (br * 1000):.1f} s (assuming CBR)")
                break
        j += 1
    ctx.summary = "MP3 audio" + "".join(f"; {k}: {v}" for k, v in ctx.facts if k in ("Title", "Artist", "BPM", "Key"))
    ctx.want_strings = False


def _analyze_midi(ctx: _Ctx) -> None:
    b = ctx.buf
    fmt, ntrk, div = _u(">HHH", b, 8)
    ctx.type = "MIDI file"
    ctx.fact("Format", f"type {fmt}, {ntrk} tracks, {div} ticks/quarter" if div < 0x8000 else f"type {fmt}, SMPTE timing")
    data = bytes(b[:min(ctx.size, 8 * 1024 * 1024)])
    names = []
    for m in re.finditer(rb"\xff\x03", data):
        i = m.start()
        if i + 3 < len(data) and data[i + 2] < 0x80:
            names.append(data[i + 3:i + 3 + data[i + 2]].decode("latin-1", "replace"))
        if len(names) > 200:
            break
    tempos = []
    for m in re.finditer(rb"\xff\x51\x03(...)", data, re.S):
        us = int.from_bytes(m.group(1), "big")
        if us:
            tempos.append(round(60_000_000 / us, 2))
    if tempos:
        ctx.fact("Tempo", f"{tempos[0]} BPM" + (f" (+{len(tempos) - 1} tempo changes)" if len(tempos) > 1 else ""))
    ts = re.search(rb"\xff\x58\x04(.)(.)", data, re.S)
    if ts:
        ctx.fact("Time signature", f"{ts.group(1)[0]}/{2 ** ts.group(2)[0]}")
    ks = re.search(rb"\xff\x59\x02(.)(.)", data, re.S)
    if ks:
        sf = struct.unpack("b", ks.group(1))[0]
        mi = ks.group(2)[0]
        maj = ["Cb", "Gb", "Db", "Ab", "Eb", "Bb", "F", "C", "G", "D", "A", "E", "B", "F#", "C#"]
        mnr = ["Ab", "Eb", "Bb", "F", "C", "G", "D", "A", "E", "B", "F#", "C#", "G#", "D#", "A#"]
        if -7 <= sf <= 7:
            ctx.fact("Key signature", (mnr if mi else maj)[sf + 7] + (" minor" if mi else " major"))
    if names:
        ctx.add("Track names", ", ".join(_dedup([n for n in names if n.strip()], 64)))
    notes = len(re.findall(rb"[\x90-\x9f][\x00-\x7f][\x01-\x7f]", data))
    ctx.fact("Approx. note-on events", notes)
    ctx.summary = f"MIDI type {fmt} with {ntrk} tracks" + (f" at {tempos[0]} BPM" if tempos else "") + "."
    ctx.want_strings = False


def _analyze_flac(ctx: _Ctx) -> None:
    b = ctx.buf
    ctx.type = "FLAC audio"
    if ctx.size >= 42 and (b[4] & 0x7F) == 0:
        si = bytes(b[8:8 + 34])
        x = int.from_bytes(si[10:18], "big")
        sr = x >> 44
        ch = ((x >> 41) & 7) + 1
        bps = ((x >> 36) & 31) + 1
        total = x & ((1 << 36) - 1)
        ctx.fact("Format", f"{ch} ch, {sr} Hz, {bps}-bit")
        if sr:
            ctx.fact("Duration", f"{total / sr:.2f} s")
        ctx.summary = f"FLAC {ch}ch {sr} Hz {bps}-bit."
    ctx.want_strings = False


def _analyze_image(ctx: _Ctx) -> None:
    b = ctx.buf
    h = bytes(b[:32])
    if h.startswith(b"\x89PNG"):
        w, hh, bd, ct = struct.unpack(">IIBB", h[16:26])
        ctx.type = "PNG image"
        ctx.fact("Dimensions", f"{w}×{hh}, bit depth {bd}, color type {ct}")
    elif h.startswith(b"GIF8"):
        w, hh = struct.unpack("<HH", h[6:10])
        ctx.type = "GIF image"
        ctx.fact("Dimensions", f"{w}×{hh}")
    elif h.startswith(b"\xff\xd8"):
        ctx.type = "JPEG image"
        p = 2
        lim = min(ctx.size, 4 * 1024 * 1024)
        while p + 9 < lim:
            if b[p] != 0xFF:
                p += 1
                continue
            mk = b[p + 1]
            if mk in (0xD8, 0x01) or 0xD0 <= mk <= 0xD7:
                p += 2
                continue
            ln = _u(">H", b, p + 2)[0]
            if 0xC0 <= mk <= 0xCF and mk not in (0xC4, 0xC8, 0xCC):
                hh, w = _u(">HH", b, p + 5)
                ctx.fact("Dimensions", f"{w}×{hh}")
                break
            if mk == 0xE1 and bytes(b[p + 4:p + 8]) == b"Exif":
                ctx.fact("EXIF", "present (may contain camera/GPS data)")
            p += 2 + ln
    elif h.startswith(b"BM"):
        ctx.type = "BMP image"
        w, hh = struct.unpack("<ii", h[18:26])
        ctx.fact("Dimensions", f"{w}×{abs(hh)}")
    else:
        ctx.type = "TIFF image"
    ctx.summary = ctx.type + "".join(f", {v}" for k, v in ctx.facts if k == "Dimensions")
    ctx.want_strings = False


def _analyze_media(ctx: _Ctx) -> None:
    h = bytes(ctx.buf[:16])
    if h[4:8] == b"ftyp":
        brand = h[8:12].decode("latin-1")
        ctx.type = "MP4/M4A/MOV media" + (f" (brand {brand})" if brand else "")
    elif h.startswith(b"OggS"):
        head = bytes(ctx.buf[:256])
        ctx.type = "Ogg " + ("Vorbis audio" if b"vorbis" in head else "Opus audio" if b"OpusHead" in head else "media")
    elif h.startswith(b"RIFF"):
        ctx.type = {b"AVI ": "AVI video", b"WEBP": "WebP image"}.get(h[8:12], f"RIFF {h[8:12]!r} file")
    elif h.startswith(b"\x1aE\xdf\xa3"):
        ctx.type = "Matroska/WebM media"
    ctx.summary = ctx.type
    ctx.want_strings = False


# =========================================================================== documents
def _analyze_pdf(ctx: _Ctx) -> None:
    b = ctx.buf
    head = bytes(b[:1024])
    m = re.search(rb"%PDF-(\d\.\d)", head)
    ctx.type = f"PDF document (v{m.group(1).decode() if m else '?'})"
    win = [(0, min(ctx.size, 64 * 1024 * 1024))]
    pages = 0
    flags: dict[str, int] = {}
    rx = re.compile(rb"/Type\s*/Page(?![s\w])|/(JavaScript|JS|OpenAction|AA|Launch|EmbeddedFile|"
                    rb"RichMedia|XFA|AcroForm|Encrypt|URI|SubmitForm|ObjStm)\b")
    for a, z in win:
        for mm in rx.finditer(b, a, z):
            if mm.group(1):
                k = mm.group(1).decode()
                flags[k] = flags.get(k, 0) + 1
            else:
                pages += 1
    cnt = re.search(rb"/Count\s+(\d+)", bytes(b[:min(ctx.size, 4 * 1024 * 1024)]))
    ctx.fact("Pages (estimate)", pages or (cnt.group(1).decode() if cnt else "?") +
             (" (object streams in use; count may be low)" if flags.get("ObjStm") else ""))
    risky = {k: v for k, v in flags.items() if k in ("JavaScript", "JS", "OpenAction", "AA", "Launch",
                                                       "EmbeddedFile", "RichMedia", "XFA", "SubmitForm")}
    ctx.fact("Active content", ", ".join(f"/{k}×{v}" for k, v in risky.items()) or "none found")
    if "Encrypt" in flags:
        ctx.fact("Encrypted", "yes")
    tm = re.search(rb"/Title\s*\(([^)]{1,200})\)", bytes(b[:min(ctx.size, 4 * 1024 * 1024)]))
    if tm:
        ctx.fact("Title", tm.group(1).decode("latin-1", "replace"))
    ctx.summary = f"{ctx.type}, ~{pages} pages; " + ("contains JavaScript/auto-actions" if risky else "no active content flags") + "."


def _analyze_ole(ctx: _Ctx) -> None:
    b = ctx.buf
    data = bytes(b[:min(ctx.size, 32 * 1024 * 1024)])
    u = lambda s: s.encode("utf-16-le")
    kind = "OLE compound file"
    if u("WordDocument") in data:
        kind = "Word 97-2003 document (.doc)"
    elif u("Workbook") in data or u("Book") in data:
        kind = "Excel 97-2003 workbook (.xls)"
    elif u("PowerPoint Document") in data:
        kind = "PowerPoint 97-2003 (.ppt)"
    elif u("SummaryInformation") in data and (b"Windows Installer" in data or u("Installer") in data or
                                              ctx.name.lower().endswith(".msi")):
        kind = "Windows Installer package (.msi)"
    elif ctx.name.lower().endswith(".msi"):
        kind = "Windows Installer package (.msi)"
    ctx.type = kind
    macros = u("_VBA_PROJECT") in data or u("VBA") in data or b"Attribute VB_Name" in data
    ctx.fact("VBA macros", "YES" if macros else "none detected")
    auto = re.findall(rb"(AutoOpen|Document_Open|Workbook_Open|Auto_Open|Shell|CreateObject|WScript\.Shell|"
                      rb"URLDownloadToFile|PowerShell)", data, re.I)
    if auto:
        ctx.fact("Macro keywords", ", ".join(_dedup(a.decode() for a in auto)[:15]))
    ctx.summary = f"{kind}; macros: {'yes' if macros else 'no'}."
    if "msi" in kind.lower():
        z7 = find_7z()
        if z7 and ctx.deep:
            dest = os.path.join(ctx.out_dir, "extracted")
            run_tool([z7, "x", "-y", f"-o{dest}", ctx.path], os.path.join(ctx.out_dir, "logs", "7z.log"))
            ctx.tool("7-Zip")
            ctx.out(dest)
        elif not z7:
            ctx.need("7-Zip", "extract files from MSI packages")


def _analyze_lnk(ctx: _Ctx) -> None:
    b = bytes(ctx.buf[:min(ctx.size, 1024 * 1024)])
    flags = struct.unpack_from("<I", b, 0x14)[0]
    p = 0x4C
    ctx.type = "Windows shortcut (.lnk)"
    if flags & 0x1:
        p += 2 + struct.unpack_from("<H", b, p)[0]
    target = ""
    if flags & 0x2:
        li_size, li_hdr, li_flags, vol_off, lbp_off = struct.unpack_from("<IIIII", b, p)
        if li_flags & 1 and lbp_off:
            target = _cstr(b, p + lbp_off, 520, "cp1252")
        if li_hdr >= 0x24:
            uo = struct.unpack_from("<I", b, p + 0x1C)[0]
            if uo:
                target = _wstr(b, p + uo, 520)[0] or target
        p += li_size
    uni = bool(flags & 0x80)
    fields = {}
    for bit, nm in ((0x4, "Description"), (0x8, "Relative path"), (0x10, "Working dir"), (0x20, "Arguments"),
                    (0x40, "Icon")):
        if flags & bit:
            n = struct.unpack_from("<H", b, p)[0]
            p += 2
            if uni:
                fields[nm] = b[p:p + 2 * n].decode("utf-16-le", "replace")
                p += 2 * n
            else:
                fields[nm] = b[p:p + n].decode("cp1252", "replace")
                p += n
    ctx.fact("Target", target or fields.get("Relative path", "?"))
    for k, v in fields.items():
        ctx.fact(k, v[:500])
    args = fields.get("Arguments", "")
    if args:
        _script_flags(ctx, args, "lnk arguments")
    ctx.summary = f"Shortcut to {target or fields.get('Relative path', '?')}" + (f" with arguments: {args[:120]}" if args else "")
    ctx.strings = [target] + list(fields.values())


# =========================================================================== scripts / text
_SCRIPT_FLAGS = [
    (r"(?i)\b(?:IEX|Invoke-Expression)\b", "Invoke-Expression (runs a string as code)"),
    (r"(?i)FromBase64String|\batob\s*\(|base64\.b64decode|certutil\s+-decode", "base64 decoding"),
    (r"(?i)DownloadString|DownloadFile|Invoke-WebRequest|\biwr\b|Net\.WebClient|Start-BitsTransfer|"
     r"urllib\.request|requests\.get|XMLHTTP|\bcurl\b|\bwget\b|URLDownloadToFile", "downloads from the internet"),
    (r"(?i)-w(?:indowstyle)?\s+hid(?:den)?|-nop\b|-noni\b", "hidden/non-interactive PowerShell"),
    (r"(?i)-ep\s+bypass|-ExecutionPolicy\s+Bypass|Set-ExecutionPolicy", "execution-policy bypass"),
    (r"(?i)\bmshta\b|\bregsvr32\b|\brundll32\b|\bbitsadmin\b|\bwmic\b", "LOLBin usage (mshta/regsvr32/rundll32/bitsadmin/wmic)"),
    (r"(?i)schtasks\s+/create|Register-ScheduledTask|\\CurrentVersion\\Run", "persistence (scheduled task / Run key)"),
    (r"(?i)vssadmin\s+delete|wbadmin\s+delete|bcdedit\s+/set", "deletes backups / recovery"),
    (r"(?i)Add-MpPreference|Set-MpPreference\s+-Disable", "changes Windows Defender settings"),
    (r"(?i)String\.fromCharCode|\[char\]\s*0x|\[char\]\d+\s*\+|chr\(\d+\)\s*[&+]", "character-code obfuscation"),
    (r"(?i)\beval\s*\(|\bexec\s*\(|new\s+Function\s*\(", "dynamic code execution (eval/exec)"),
    (r"(?i)WScript\.Shell|Shell\.Application|CreateObject\(", "COM automation (WScript.Shell etc.)"),
    (r"(?i)Remove-Item\s+.*-Recurse|\brd\s+/s|\bdel\s+/[fqs]|rm\s+-rf", "recursive delete"),
]
_ENC_RX = re.compile(r"(?i)(?:^|\s)-(?:e|ec|en|enc|enco|encod|encode|encoded|encodedc\w*)\s+([A-Za-z0-9+/=]{16,})")
_B64_RX = re.compile(r"[A-Za-z0-9+/]{120,}={0,2}")


def _script_flags(ctx: _Ctx, text: str, where: str = "script") -> list[str]:
    hits = []
    for rx, label in _SCRIPT_FLAGS:
        if re.search(rx, text):
            hits.append(label)
    decoded = []
    for m in _ENC_RX.finditer(text):
        try:
            raw = base64.b64decode(m.group(1) + "=" * (-len(m.group(1)) % 4))
            s = raw.decode("utf-16-le", "replace")
            decoded.append(s)
        except Exception:
            pass
    if decoded:
        hits.insert(0, "PowerShell -EncodedCommand (base64 UTF-16 payload)")
        body = "\n\n".join(f"```powershell\n{d[:2000]}\n```" for d in decoded[:3])
        ctx.add(f"Decoded -EncodedCommand payload ({where})", body)
        ctx.write("decoded_encodedcommand.ps1", "\n\n# ----\n".join(decoded))
        ctx.extra_strings = getattr(ctx, "extra_strings", []) + [ln for d in decoded for ln in d.splitlines()]
        if where != "decoded payload":
            for d in decoded:  # analyze the payload itself (one level)
                _script_flags(ctx, d, "decoded payload")
    blobs = _B64_RX.findall(text)
    if blobs:
        hits.append(f"{len(blobs)} long base64 blob(s)")
        previews = []
        for bl in blobs[:5]:
            try:
                raw = base64.b64decode(bl + "=" * (-len(bl) % 4))
            except Exception:
                continue
            if raw[:2] == b"MZ":
                previews.append(f"- {len(bl)} chars → decodes to a Windows executable (MZ header)")
            elif raw[:2] == b"\x1f\x8b":
                previews.append(f"- {len(bl)} chars → gzip data")
            else:
                t = raw.decode("utf-16-le", "replace") if raw[1:2] == b"\0" else raw.decode("utf-8", "replace")
                printable = sum(ch.isprintable() for ch in t[:200]) / max(1, len(t[:200]))
                previews.append(f"- {len(bl)} chars → " + (f"text: {t[:150]!r}" if printable > 0.9 else f"{len(raw)} binary bytes"))
        if previews:
            ctx.add("Base64 blobs", "\n".join(previews))
    long_lines = sum(1 for ln in text.splitlines() if len(ln) > 1000)
    if long_lines:
        hits.append(f"{long_lines} very long line(s) (minified or obfuscated)")
    if hits:
        ctx.add(f"Flags ({where}) — heuristic", "\n".join(f"- {h}" for h in hits))
    return hits


_LANG_BY_EXT = {".ps1": "PowerShell", ".psm1": "PowerShell", ".bat": "Batch", ".cmd": "Batch", ".vbs": "VBScript",
                ".vbe": "VBScript (encoded)", ".js": "JavaScript", ".mjs": "JavaScript", ".ts": "TypeScript",
                ".py": "Python", ".pyw": "Python", ".sh": "Shell", ".ahk": "AutoHotkey", ".lua": "Lua",
                ".hta": "HTML Application", ".html": "HTML", ".htm": "HTML", ".json": "JSON", ".xml": "XML",
                ".reg": "Registry file", ".ini": "INI", ".cfg": "Config", ".txt": "Text", ".md": "Markdown",
                ".c": "C", ".cpp": "C++", ".h": "C header", ".cs": "C#", ".java": "Java", ".rb": "Ruby",
                ".php": "PHP", ".sql": "SQL", ".csv": "CSV", ".yml": "YAML", ".yaml": "YAML", ".toml": "TOML",
                ".jsx": "JavaScript (React)", ".go": "Go", ".rs": "Rust", ".lnk": "?", ".log": "Log",
                ".nfo": "Text", ".sfz": "SFZ instrument", ".scl": "Scala tuning"}


def _analyze_text(ctx: _Ctx) -> None:
    head = bytes(ctx.buf[:4096])
    enc = _looks_text(head) or "utf-8"
    cap = min(ctx.size, 8 * 1024 * 1024)
    text = bytes(ctx.buf[:cap]).decode(enc if enc != "utf-16" else "utf-16", "replace")
    ext = os.path.splitext(ctx.name)[1].lower()
    lang = _LANG_BY_EXT.get(ext)
    first = text.lstrip()[:200]
    if not lang or lang == "?":
        if first.startswith("#!"):
            sh = first.split("\n", 1)[0]
            lang = "Python" if "python" in sh else "Shell" if "sh" in sh else "Script"
        elif first.startswith("<?xml") or first.startswith("<"):
            lang = "XML/HTML"
        elif first.startswith(("{", "[")):
            lang = "JSON"
        elif re.search(r"(?im)^\s*(param\s*\(|\$\w+\s*=|Write-Host|function\s+\w+-\w+)", text[:5000]):
            lang = "PowerShell"
        elif re.search(r"(?im)^\s*@echo\s+off", text[:2000]):
            lang = "Batch"
        else:
            lang = "Text"
    lines = text.count("\n") + 1
    ctx.type = f"{lang} script/text" if lang not in ("Text", "Log", "Markdown", "CSV", "JSON", "XML/HTML") else f"{lang} file"
    ctx.fact("Encoding", enc)
    ctx.fact("Lines", lines + (0 if cap == ctx.size else 0))
    if cap < ctx.size:
        ctx.fact("Note", f"only the first {_fmt_size(cap)} were read")
    hits = _script_flags(ctx, text)
    if lang == "Python":
        try:
            import ast
            tree = ast.parse(text)
            imps, funcs, classes = [], [], []
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    imps += [a.name for a in node.names]
                elif isinstance(node, ast.ImportFrom):
                    imps.append(node.module or ".")
                elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    funcs.append(node.name)
                elif isinstance(node, ast.ClassDef):
                    classes.append(node.name)
            ctx.add("Python structure", f"- imports: {', '.join(_dedup(imps, 60))}\n- classes: {', '.join(classes[:60])}"
                                        f"\n- functions: {', '.join(funcs[:100])}")
        except Exception as e:
            ctx.errors.append(f"Python parse: {e}")
    shown = text[:3500]
    ctx.add("Content (head)", f"```\n{shown}\n```" + ("\n… (more in the file)" if len(text) > 3500 else ""))
    ctx.strings = text.splitlines()[:MAX_STRINGS] + getattr(ctx, "extra_strings", [])
    ctx.summary = f"{lang}, {lines} lines" + (f"; flags: {', '.join(hits[:4])}" if hits else "; nothing suspicious flagged") + "."


# =========================================================================== archives
def _analyze_tar_or_compressed(ctx: _Ctx, kind: str) -> None:
    dest = os.path.join(ctx.out_dir, "extracted")
    try:
        if tarfile.is_tarfile(ctx.path):
            with tarfile.open(ctx.path, "r:*") as tf:
                members = []
                for m in tf:
                    members.append(m)
                    if len(members) >= EXTRACT_MAX_FILES:
                        break
                ctx.type = "TAR archive" + ("" if kind == "tar" else f" ({_comp_name(ctx)})")
                rows = [(m.name, m.size) for m in members]
                ctx.write("listing.txt", "\n".join(f"{s:>12}  {n}" for n, s in rows))
                ctx.fact("Entries", len(members))
                n = 0
                os.makedirs(dest, exist_ok=True)
                for m in members:
                    if not m.isfile():
                        continue
                    target = safe_join(dest, m.name)
                    if not target or not ctx.budget.allow(m.size):
                        continue
                    src = tf.extractfile(m)
                    if src is None:
                        continue
                    os.makedirs(os.path.dirname(target), exist_ok=True)
                    with src, open(target, "wb") as f:
                        shutil.copyfileobj(src, f, 1 << 20)
                    n += 1
                ctx.out(dest)
                ctx.add("Contents", _listing_md(rows))
                ctx.summary = f"{ctx.type} with {len(members)} entries; extracted {n} files (links/devices skipped)."
                _summarize_extracted(ctx, dest)
                ctx.want_strings = False
                return
    except Exception as e:
        ctx.err("tar", e)
    # single compressed stream
    opener = {b"\x1f\x8b": gzip.open, b"BZ": bz2.open, b"\xfd7": lzma.open}.get(bytes(ctx.buf[:2]))
    if not opener:
        ctx.type = "Compressed data (unknown)"
        return
    inner = os.path.splitext(ctx.name)[0] or "data"
    if opener is gzip.open:
        try:  # gzip FNAME field
            if ctx.buf[3] & 0x08:
                inner = os.path.basename(_cstr(ctx.buf, 10, 255, "latin-1")) or inner
        except Exception:
            pass
    target = safe_join(dest, inner) or os.path.join(dest, "data")
    os.makedirs(dest, exist_ok=True)
    written = 0
    try:
        with opener(ctx.path, "rb") as src, open(target, "wb") as f:
            while True:
                chunk = src.read(1 << 20)
                if not chunk:
                    break
                written += len(chunk)
                if written > EXTRACT_MAX_FILE:
                    ctx.errors.append("decompressed size cap reached; output truncated")
                    break
                f.write(chunk)
    except Exception as e:
        ctx.err("decompress", e)
    ctx.type = f"{_comp_name(ctx)} compressed file"
    ctx.out(target)
    ctx.summary = f"{ctx.type}; decompressed {_fmt_size(written)} to {os.path.basename(target)}."
    if written:
        _child(ctx, target, "Decompressed content")
    ctx.want_strings = False


def _comp_name(ctx: _Ctx) -> str:
    h = bytes(ctx.buf[:2])
    return {b"\x1f\x8b": "gzip", b"BZ": "bzip2", b"\xfd7": "xz"}.get(h, "compressed")


def _analyze_7z(ctx: _Ctx) -> None:
    ctx.type = "7-Zip archive" if bytes(ctx.buf[:2]) == b"7z" else "RAR archive"
    z7 = find_7z()
    if not z7:
        ctx.need("7-Zip", "list and extract 7z/RAR archives")
        ctx.summary = f"{ctx.type}; install 7-Zip so KaiYou can open it."
        return
    lst = os.path.join(ctx.out_dir, "listing.txt")
    run_tool([z7, "l", ctx.path], lst, timeout=60)
    ctx.out(lst)
    ctx.tool("7-Zip")
    with open(lst, "r", encoding="utf-8", errors="replace") as f:
        listing = f.read(6000)
    ctx.add("Listing (7-Zip)", f"```\n{listing[-4000:]}\n```")
    if ctx.deep:
        dest = os.path.join(ctx.out_dir, "extracted")
        rc, _ = run_tool([z7, "x", "-y", "-p", f"-o{dest}", ctx.path], os.path.join(ctx.out_dir, "logs", "7z.log"))
        if os.path.isdir(dest):
            ctx.out(dest)
            _summarize_extracted(ctx, dest)
    ctx.summary = f"{ctx.type} (opened with 7-Zip)."
    ctx.want_strings = False


def _analyze_asar(ctx: _Ctx) -> None:
    b = ctx.buf
    _, hsize, _, jlen = _u("<IIII", b, 0)
    header = json.loads(bytes(b[16:16 + jlen]).decode("utf-8"))
    base = 8 + hsize
    dest = os.path.join(ctx.out_dir, "extracted")
    files = []

    def walk(node, prefix):
        for name, sub in (node.get("files") or {}).items():
            path = f"{prefix}/{name}" if prefix else name
            if "files" in sub:
                walk(sub, path)
            else:
                files.append((path, sub))

    walk(header, "")
    n = 0
    for path, meta in files:
        if meta.get("unpacked") or "offset" not in meta:
            continue
        size = int(meta.get("size", 0))
        target = safe_join(dest, path)
        if not target or not ctx.budget.allow(size):
            continue
        off = base + int(meta["offset"])
        _write_bytes(target, bytes(b[off:off + size]))
        n += 1
    ctx.type = "Electron app archive (.asar)"
    ctx.out(dest)
    pkg = next((m for p, m in files if p == "package.json"), None)
    if pkg and "offset" in pkg:
        try:
            pj = json.loads(bytes(b[base + int(pkg["offset"]):base + int(pkg["offset"]) + int(pkg["size"])]))
            ctx.fact("App name", f"{pj.get('productName') or pj.get('name')} {pj.get('version', '')}")
            ctx.fact("Main script", pj.get("main"))
            deps = list((pj.get("dependencies") or {}).keys())
            if deps:
                ctx.add("npm dependencies", ", ".join(deps[:80]))
        except Exception as e:
            ctx.err("package.json", e)
    js = [p for p, _ in files if p.endswith((".js", ".ts", ".mjs", ".cjs")) and "node_modules/" not in p]
    ctx.add("App source files (excluding node_modules)", "\n".join(f"- {p}" for p in js[:80]))
    ctx.summary = f"Electron app archive with {len(files)} files ({len(js)} app scripts); extracted {n} to {dest}."
    ctx.want_strings = False


def _analyze_sqlite(ctx: _Ctx) -> None:
    ctx.type = "SQLite database"
    try:
        import sqlite3
        con = sqlite3.connect(f"file:{ctx.path}?mode=ro", uri=True)
        try:
            tabs = con.execute("select name, sql from sqlite_master where type='table'").fetchall()
            lines = []
            for name, sql in tabs[:60]:
                try:
                    cnt = con.execute(f'select count(*) from "{name}"').fetchone()[0]
                except Exception:
                    cnt = "?"
                lines.append(f"- {name} ({cnt} rows)")
            ctx.add("Tables", "\n".join(lines))
            ctx.write("schema.sql", "\n\n".join((s or "") + ";" for _, s in tabs))
            ctx.summary = f"SQLite database with {len(tabs)} tables."
        finally:
            con.close()
    except Exception as e:
        ctx.err("sqlite", e)
    ctx.want_strings = False


def _analyze_dir(ctx: _Ctx) -> None:
    ctx.type = "Folder"
    rows = []
    for root, dirs, files in os.walk(ctx.path):
        for fn in files:
            p = os.path.join(root, fn)
            try:
                rows.append((os.path.relpath(p, ctx.path), os.path.getsize(p)))
            except OSError:
                pass
            if len(rows) >= 20000:
                break
    ctx.write("listing.txt", "\n".join(f"{s:>12}  {n}" for n, s in rows))
    ctx.fact("Files", len(rows))
    ctx.fact("Total size", _fmt_size(sum(s for _, s in rows)))
    asar = [n for n, _ in rows if n.endswith("app.asar")]
    if asar:
        ctx.fact("Electron app", f"resources archive at {asar[0]} — analyze that file to extract the JS source")
    ctx.add("Largest files", _listing_md(sorted(rows, key=lambda x: -x[1]), 25))
    ctx.summary = f"Folder with {len(rows)} files."
    _summarize_extracted(ctx, ctx.path, max_children=2)


# =========================================================================== dispatcher
def _generic_strings(ctx: _Ctx) -> None:
    strings = ctx.get_strings()
    if not strings:
        return
    iocs = find_iocs(strings)
    if iocs:
        parts = []
        for k, v in iocs.items():
            parts.append(f"**{k}** ({len(v)}):\n" + "\n".join(f"- {x[:200]}" for x in v[:25]))
        ctx.add("Notable strings (URLs, IPs, paths, registry, emails…)", "\n".join(parts))
    if ctx.depth == 0 or len(strings) < 5000:
        ctx.write("strings.txt", "\n".join(strings))
    ctx.fact("Strings extracted", len(strings))


_ANALYZERS = {
    "pe": _analyze_pe, "elf": _analyze_elf, "macho": _analyze_macho, "class": _analyze_class, "zip": _analyze_zip,
    "dex": _analyze_dex, "pyc": _analyze_pyc, "flp": _analyze_flp, "compressed": _analyze_tar_or_compressed,
    "tar": _analyze_tar_or_compressed, "7z": _analyze_7z, "asar": _analyze_asar, "wav": _analyze_wav,
    "aiff": _analyze_aiff, "mp3": _analyze_mp3, "flac": _analyze_flac, "midi": _analyze_midi,
    "media": _analyze_media, "image": _analyze_image, "pdf": _analyze_pdf, "ole": _analyze_ole,
    "lnk": _analyze_lnk, "text": _analyze_text, "sqlite": _analyze_sqlite,
}


def _dispatch(ctx: _Ctx) -> None:
    if ctx.size >= 0 and ctx.buf is not None:
        if ctx.size:
            try:
                h = file_hashes(ctx.path, ctx.size)
                ctx.facts.insert(0, ("SHA-256", h["sha256"]))
                ctx.facts.insert(0, ("MD5", h["md5"]))
            except Exception as e:
                ctx.err("hashing", e)
        ctx.facts.insert(0, ("Size", f"{_fmt_size(ctx.size)} ({ctx.size} bytes)"))
    if ctx.size == 0:
        ctx.type = "Empty file"
        ctx.summary = "The file is empty (0 bytes)."
        return
    kind = detect(ctx.buf, ctx.size, ctx.name)
    try:
        ent = entropy(ctx.buf)
        ctx.facts.insert(3, ("Entropy", f"{ent:.2f} bits/byte" + (" (compressed or encrypted)" if ent > 7.5 else "")))
    except Exception as e:
        ctx.err("entropy", e)
    fn = _ANALYZERS.get(kind)
    if fn:
        try:
            if kind in ("compressed", "tar"):
                fn(ctx, kind)
            else:
                fn(ctx)
        except Exception as e:
            ctx.err(f"{kind} analyzer", e)
            if ctx.type == "Unknown":
                ctx.type = f"{kind} (parse failed)"
    else:
        ctx.type = "Unknown binary data"
        ent = entropy(ctx.buf)
        ctx.summary = ("Unrecognized binary; " + ("high entropy — likely compressed or encrypted data."
                                                   if ent > 7.5 else "showing strings and indicators."))
    if ctx.want_strings:
        _generic_strings(ctx)


def analyze(path: str, out_dir: str, deep: bool = True) -> dict:
    """Identify and decompile/extract a file.  Never raises; see module docstring."""
    t0 = _now()
    try:
        path = os.path.abspath(os.path.expanduser(str(path).strip().strip('"')))
        out_dir = os.path.abspath(os.path.expanduser(str(out_dir)))
        os.makedirs(out_dir, exist_ok=True)
    except Exception as e:
        return {"type": "Error", "summary": f"bad arguments: {e}", "report": f"# KaiYou file analysis\nError: {e}",
                "outputs": [], "tools_used": [], "missing_tools": []}
    ctx = _Ctx(path, out_dir, deep)
    try:
        if not os.path.exists(path):
            ctx.type = "Not found"
            ctx.summary = f"File not found: {path}"
        elif os.path.isdir(path):
            _analyze_dir(ctx)
        else:
            ctx.open()
            _dispatch(ctx)
    except MemoryError:
        ctx.errors.append("ran out of memory (file too large for this analyzer)")
    except Exception as e:
        ctx.err("analyze", e)
    finally:
        ctx.close()
    ctx.fact("Analysis time", f"{_now() - t0:.1f} s" + ("" if deep else " (quick mode)"))
    try:
        return ctx.result()
    except Exception as e:  # pragma: no cover - last resort
        return {"type": ctx.type, "summary": ctx.summary, "report": f"# KaiYou file analysis\nreport failed: {e}",
                "outputs": ctx.outputs, "tools_used": ctx.tools_used, "missing_tools": ctx.missing}


if __name__ == "__main__":  # python -m kaiyou.decompiler <file> [out_dir]
    if len(sys.argv) < 2:
        print("usage: python -m kaiyou.decompiler <file> [out_dir] [--quick]")
        for t in tool_status():
            print(f"{'OK ' if t['installed'] else '-- '} {t['name']:<12} {t['path'] or t['install']}")
        sys.exit(0)
    target = sys.argv[1]
    od = sys.argv[2] if len(sys.argv) > 2 and not sys.argv[2].startswith("--") else \
        os.path.join(os.environ.get("KAIYOU_HOME", os.path.join(_home(), "KaiYou")), "decompiled",
                     re.sub(r"[^\w.-]", "_", os.path.basename(target)))
    r = analyze(target, od, deep="--quick" not in sys.argv)
    print(r["report"])
