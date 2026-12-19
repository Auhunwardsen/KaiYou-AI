"""Strict ZIP unpacking and https-only downloading, shared by the updater, plugins and Craft.

Both functions raise ValueError with a plain-English message when something is refused.
"""
import hashlib
import os
import stat
import urllib.request
import zipfile

CHUNK = 1 << 20


def _mb(n):
    return f"{n / (1024 * 1024):.0f} MB"


def _inside(root, path):
    root, path = os.path.normcase(root), os.path.normcase(path)
    return path == root or path.startswith(root + os.sep)


def extract(zpath, dest, max_bytes, max_files=None):
    """Unpack `zpath` into `dest`. Every name is checked before anything is written.

    Refuses absolute paths, drive letters / colons (NTFS streams), '..', links, names that resolve outside
    `dest`, too many files and too much data. The limit counts bytes really written, not the declared sizes.
    """
    try:
        z = zipfile.ZipFile(zpath)
    except zipfile.BadZipFile:
        raise ValueError("that file is not a valid zip archive") from None
    with z:
        infos = z.infolist()
        if max_files is not None and len(infos) > max_files:
            raise ValueError(f"the archive has too many files ({len(infos)}, limit {max_files})")
        os.makedirs(dest, exist_ok=True)
        root = os.path.realpath(dest)
        total, plan = 0, []
        for info in infos:
            name = info.filename.replace("\\", "/")
            if name.startswith("/") or ":" in name or ".." in name.split("/"):
                raise ValueError(f"unsafe path in zip: {info.filename}")
            if stat.S_ISLNK(info.external_attr >> 16):
                raise ValueError(f"unsafe link in zip: {info.filename}")
            target = os.path.realpath(os.path.join(root, name))
            if not _inside(root, target):
                raise ValueError(f"unsafe path in zip: {info.filename}")
            total += info.file_size
            if total > max_bytes:
                raise ValueError(f"the archive is larger than {_mb(max_bytes)} unpacked")
            plan.append((info, target))
        written = 0
        for info, target in plan:
            if info.is_dir():
                os.makedirs(target, exist_ok=True)
                continue
            os.makedirs(os.path.dirname(target), exist_ok=True)
            with z.open(info) as src, open(target, "wb") as out:
                while True:
                    block = src.read(CHUNK)
                    if not block:
                        break
                    written += len(block)
                    if written > max_bytes:
                        raise ValueError(f"the archive is larger than {_mb(max_bytes)} unpacked")
                    out.write(block)


class _HttpsOnly(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not newurl.lower().startswith("https://"):
            raise ValueError("refused: the download was redirected to a non-https address")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


_default_open = urllib.request.build_opener(_HttpsOnly).open


def download(url, dest, max_bytes, user_agent, opener=None, timeout=60):
    """Fetch an https URL into `dest`; returns (sha256 hex, size in bytes). Redirects must stay on https.

    `opener(request, timeout=...)` is for tests; it defaults to an https-only urllib opener.
    """
    if not url.lower().startswith("https://"):
        raise ValueError("only https:// downloads are allowed")
    req = urllib.request.Request(url, headers={"User-Agent": user_agent})
    h, n = hashlib.sha256(), 0
    try:
        with (opener or _default_open)(req, timeout=timeout) as r:
            final = getattr(r, "geturl", lambda: url)()
            if not final.lower().startswith("https://"):
                raise ValueError("refused: the download was redirected to a non-https address")
            with open(dest, "wb") as f:
                while True:
                    b = r.read(CHUNK)
                    if not b:
                        break
                    n += len(b)
                    if n > max_bytes:
                        raise ValueError(f"download is larger than {_mb(max_bytes)}")
                    h.update(b)
                    f.write(b)
    except BaseException:
        try:
            os.remove(dest)
        except OSError:
            pass
        raise
    return h.hexdigest(), n
