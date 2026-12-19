"""
Hash-keyed disk cache: content hash of (inputs + parameters) -> a file in <KaiYou home>/cache/<area>/.

Used as the second tier behind Skin Studio's in-RAM RenderCache (procedural patterns, finishes, previews) and for
Editor frame previews. Rules:
  * the key is a blake2b hash of a JSON description of the inputs, so a changed parameter is a new entry and a
    stale entry can never be returned for new inputs (no explicit invalidation needed);
  * writes are atomic (temp file in the same folder, then os.replace), so a crash never leaves a half entry;
  * byte entries carry a header with the payload length and a checksum; a damaged, truncated or foreign file is a
    miss and is deleted (a cache must never turn into an error);
  * total size is capped (config key cache_max_mb, default 2048, 0 = cache off); the least recently used files
    (by access time, which a hit refreshes) are removed first;
  * safe for several threads: file operations are atomic and the size bookkeeping is under one lock.
Command: /cache (status, clear [area]).
"""
import hashlib
import json
import os
import threading
import time

from kaiyou import config

MAGIC = b"KYC1"
DEFAULT_MAX_MB = 2048
_HDR = len(MAGIC) + 8 + 8  # magic + payload length + checksum


def make_key(*parts):
    """Stable hex key for any JSON-able inputs (bytes are hashed by value)."""
    h = hashlib.blake2b(digest_size=16)

    def feed(x):
        if isinstance(x, (bytes, bytearray)):
            h.update(b"b%d:" % len(x))
            h.update(x)
        else:
            h.update(json.dumps(x, sort_keys=True, separators=(",", ":"), default=repr).encode("utf-8"))
        h.update(b"\x00")
    for p in parts:
        feed(p)
    return h.hexdigest()


def _checksum(data):
    return hashlib.blake2b(data, digest_size=8).digest()


def _safe_area(area):
    a = "".join(c for c in str(area) if c.isalnum() or c in "-_")[:32]
    return a or "misc"


_cap_memo = (0.0, 0, "")


def max_bytes_setting():
    """Cap in bytes from the cache_max_mb config key (re-read at most every 5 s; reading the file per call is slow)."""
    global _cap_memo
    now = time.monotonic()
    home = config.home()
    if now - _cap_memo[0] < 5.0 and _cap_memo[0] and _cap_memo[2] == home:
        return _cap_memo[1]
    val = _read_cap()
    _cap_memo = (now, val, home)
    return val


def _read_cap():
    try:
        mb = config.Config().get("cache_max_mb")
        mb = DEFAULT_MAX_MB if mb is None else int(mb)
    except Exception:
        mb = DEFAULT_MAX_MB
    return max(0, mb) * 1024 * 1024


class DiskCache:
    def __init__(self, root=None, max_bytes=None, trim_every=32):
        self._root = root
        self._max = max_bytes  # None = read the config key at use time
        self._lock = threading.Lock()
        self._puts = 0
        self._trim_every = trim_every
        self.hits = self.misses = self.puts = 0

    # ---------------------------------------------------------------- paths / settings
    def root(self):
        return self._root or os.path.join(config.home(), "cache")

    def max_bytes(self):
        return max_bytes_setting() if self._max is None else self._max

    def enabled(self):
        return self.max_bytes() > 0

    def _dir(self, area):
        return os.path.join(self.root(), _safe_area(area))

    def _path(self, area, key, ext=".bin"):
        return os.path.join(self._dir(area), str(key)[:64] + ext)

    # ---------------------------------------------------------------- byte entries (checked)
    def get(self, area, key):
        """-> payload bytes, or None on a miss (absent, cache off, or damaged entry, which is deleted)."""
        if not self.enabled():
            return None
        p = self._path(area, key)
        try:
            with open(p, "rb") as f:
                blob = f.read()
        except OSError:
            self.misses += 1
            return None
        if len(blob) < _HDR or blob[:4] != MAGIC:
            return self._bad(p)
        n = int.from_bytes(blob[4:12], "little")
        data = blob[_HDR:]
        if len(data) != n or _checksum(data) != blob[12:20]:
            return self._bad(p)
        self.hits += 1
        try:
            os.utime(p, None)  # LRU: a hit makes the entry the newest
        except OSError:
            pass
        return data

    def _bad(self, p):
        self.misses += 1
        try:
            os.remove(p)
        except OSError:
            pass
        return None

    def put(self, area, key, data):
        """Store bytes atomically. Returns True when stored. Never raises."""
        if not self.enabled() or len(data) > self.max_bytes() // 2:
            return False
        blob = MAGIC + len(data).to_bytes(8, "little") + _checksum(data) + bytes(data)
        return self._write(area, key, ".bin", lambda f: f.write(blob))

    # ---------------------------------------------------------------- file entries (e.g. preview PNGs from ffmpeg)
    def get_path(self, area, key, ext=".png"):
        """-> path of the cached file or None. The caller validates the content (a bad file: call drop())."""
        if not self.enabled():
            return None
        p = self._path(area, key, ext)
        if os.path.isfile(p) and os.path.getsize(p) > 0:
            self.hits += 1
            try:
                os.utime(p, None)
            except OSError:
                pass
            return p
        self.misses += 1
        return None

    def put_file(self, area, key, src, ext=".png"):
        """Copy `src` into the cache atomically; -> the cached path or None."""
        if not self.enabled():
            return None
        try:
            if os.path.getsize(src) > self.max_bytes() // 2:
                return None
        except OSError:
            return None

        def cp(f):
            with open(src, "rb") as s:
                while True:
                    chunk = s.read(1 << 20)
                    if not chunk:
                        break
                    f.write(chunk)
        return self._path(area, key, ext) if self._write(area, key, ext, cp) else None

    def drop(self, area, key, ext=".bin"):
        try:
            os.remove(self._path(area, key, ext))
        except OSError:
            pass

    # ---------------------------------------------------------------- internals
    def _write(self, area, key, ext, writer):
        d = self._dir(area)
        final = self._path(area, key, ext)
        tmp = os.path.join(d, f".{os.getpid()}-{threading.get_ident()}-{time.monotonic_ns()}.tmp")
        try:
            os.makedirs(d, exist_ok=True)
            with open(tmp, "wb") as f:
                writer(f)
            os.replace(tmp, final)
        except OSError:
            try:
                os.remove(tmp)
            except OSError:
                pass
            return False
        self.puts += 1
        with self._lock:
            self._puts += 1
            due = self._puts % self._trim_every == 0
        if due:
            self.trim()
        return True

    def _entries(self, area=None):
        out = []
        root = self.root()
        areas = [_safe_area(area)] if area else (os.listdir(root) if os.path.isdir(root) else [])
        for a in areas:
            d = os.path.join(root, a)
            try:
                names = os.listdir(d)
            except OSError:
                continue
            for n in names:
                p = os.path.join(d, n)
                try:
                    st = os.stat(p)
                except OSError:
                    continue
                if n.endswith(".tmp"):
                    if time.time() - st.st_mtime > 3600:  # leftovers of a crashed write
                        try:
                            os.remove(p)
                        except OSError:
                            pass
                    continue
                if os.path.isfile(p):
                    out.append((st.st_mtime, st.st_size, p, a))
        return out

    def trim(self, cap=None):
        """Remove least-recently-used files until the total is under the cap. -> bytes freed."""
        cap = self.max_bytes() if cap is None else cap
        with self._lock:
            ents = self._entries()
            total = sum(e[1] for e in ents)
            freed = 0
            if total <= cap:
                return 0
            target = int(cap * 0.9)  # leave headroom so the next write does not trim again at once
            for _m, size, p, _a in sorted(ents):
                if total <= target:
                    break
                try:
                    os.remove(p)
                except OSError:
                    continue
                total -= size
                freed += size
            return freed

    def status(self):
        """-> {"total": bytes, "cap": bytes, "areas": {area: (files, bytes)}}"""
        areas = {}
        for _m, size, _p, a in self._entries():
            f, b = areas.get(a, (0, 0))
            areas[a] = (f + 1, b + size)
        return {"total": sum(b for _f, b in areas.values()), "cap": self.max_bytes(), "areas": areas}

    def clear(self, area=None):
        """Delete every entry (of one area, or all). -> (files, bytes) removed."""
        n = b = 0
        with self._lock:
            for _m, size, p, _a in self._entries(area):
                try:
                    os.remove(p)
                    n, b = n + 1, b + size
                except OSError:
                    pass
        return n, b


_default = DiskCache()


def default():
    return _default


# ------------------------------------------------------------------ /cache command
COMMANDS = {"cache": {"usage": "/cache  ·  /cache clear [area]",
                      "desc": "Show or clear the render and preview cache (Skin Studio layers, Editor frames)",
                      "group": "Tools"}}


def _mb(n):
    return f"{n / 1048576:.1f} MB"


def run(name, args=""):
    toks = (args or "").split()
    dc = default()
    if toks and toks[0].lower() == "clear":
        area = toks[1] if len(toks) > 1 else None
        n, b = dc.clear(area)
        return {"text": f"Cleared {n} cached file(s), {_mb(b)} freed" + (f" from `{area}`." if area else "."),
                "needs_confirm": False, "confirm_cmd": None}
    st = dc.status()
    cap = st["cap"]
    lines = ["## Cache", f"Location: `{dc.root()}`",
             f"Total: {_mb(st['total'])} of " + (f"{_mb(cap)} allowed" if cap else "0 (cache is off; set `cache_max_mb`)")]
    if st["areas"]:
        lines += [f"- **{a}**: {f} file(s), {_mb(b)}" for a, (f, b) in sorted(st["areas"].items())]
    else:
        lines.append("Nothing cached yet.")
    lines += ["", "The cache only holds things KaiYou can make again (rendered layers, preview frames). "
              "`/cache clear` or `/cache clear <area>` removes them; old files go first when the cap is reached."]
    return {"text": "\n".join(lines), "needs_confirm": False, "confirm_cmd": None}
