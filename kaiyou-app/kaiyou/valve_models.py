"""Download and read the official CS2 Workshop weapon archive from Valve."""

from pathlib import Path, PurePosixPath
from functools import lru_cache
import re
import shutil
import tempfile
import threading
from urllib.parse import urlsplit
from urllib.request import Request, urlopen
from zipfile import BadZipFile, ZipFile

from kaiyou import config, skins


RESOURCES_URL = "https://www.counter-strike.net/workshop/workshopresources"
ARCHIVE_URL = "https://media.steampowered.com/apps/csgo/images/workshop/workshop/cs2_weapon_model_geometry.zip"
ARCHIVE_NAME = "cs2_weapon_model_geometry.zip"
MAX_ARCHIVE_BYTES = 64 * 1024 * 1024
MAX_EXPANDED_BYTES = 256 * 1024 * 1024
MAX_MODEL_BYTES = 16 * 1024 * 1024
_DOWNLOAD_LOCK = threading.Lock()
_MODEL_MEMBER = re.compile(r"weapon_(?:rif|snip|pist|smg|shot|mach)_([a-z0-9_]+)\.obj")
_LABELS = {
    "ak47": "AK-47", "aug": "AUG", "awp": "AWP", "bizon": "PP-Bizon",
    "cz75a": "CZ75-Auto", "deagle": "Desert Eagle", "elite": "Dual Berettas", "famas": "FAMAS",
    "fiveseven": "Five-SeveN", "g3sg1": "G3SG1", "galilar": "Galil AR", "glock18": "Glock-18",
    "hkp2000": "P2000", "m249": "M249", "m4a1_silencer": "M4A1-S", "m4a4": "M4A4", "mac10": "MAC-10",
    "mag7": "MAG-7", "mp5sd": "MP5-SD", "mp7": "MP7", "mp9": "MP9", "negev": "Negev",
    "nova": "Nova", "p250": "P250", "p90": "P90", "revolver": "R8 Revolver", "sawedoff": "Sawed-Off",
    "scar20": "SCAR-20", "sg556": "SG 553", "ssg08": "SSG 08", "taser": "Zeus x27", "tec9": "Tec-9",
    "ump45": "UMP-45", "usp_silencer": "USP-S", "xm1014": "XM1014",
}


def cache_path() -> Path:
    return Path(config.home()) / "data" / "workshop" / ARCHIVE_NAME


def _models(archive: ZipFile):
    entries = archive.infolist()
    if len(entries) > 256 or sum(item.file_size for item in entries) > MAX_EXPANDED_BYTES:
        raise BadZipFile("Workshop archive exceeds its expanded size limit")
    models = {}
    for entry in entries:
        name = PurePosixPath(entry.filename)
        match = _MODEL_MEMBER.fullmatch(name.name)
        if not match or len(name.parts) != 1:
            continue
        if entry.file_size <= 0 or entry.file_size > MAX_MODEL_BYTES or name.stem in models:
            raise BadZipFile("Invalid model entry in Workshop archive")
        label = _LABELS.get(match[1], match[1].replace("_", " ").upper())
        models[name.stem] = (label, entry)
    if not models:
        raise BadZipFile("No Workshop weapon OBJ models in archive")
    return dict(sorted(models.items(), key=lambda item: item[1][0].casefold()))


@lru_cache(maxsize=4)
def _catalog(path_text, modified_ns, changed_ns, size):
    """Open and validate the archive once per archive version (the key changes when the file is replaced or
    rewritten). Failures raise and are never cached, so a bad archive is re-checked on every call."""
    with ZipFile(path_text) as archive:
        return {slug: label for slug, (label, _) in _models(archive).items()}


def _version_catalog(path: Path) -> dict[str, str]:
    stat = path.stat()
    if stat.st_size > MAX_ARCHIVE_BYTES:
        raise BadZipFile("Workshop archive exceeds its download size limit")
    return dict(_catalog(str(path), stat.st_mtime_ns, stat.st_ctime_ns, stat.st_size))


def _read_cache(path: Path) -> dict[str, str]:
    try:
        return _version_catalog(path)
    except (OSError, BadZipFile):
        return {}


def list_models() -> dict[str, str]:
    """List cached Valve OBJ entries by stable slug and friendly label."""
    return _read_cache(cache_path())


def _stage(path, source, total, progress):
    if total is not None and total > MAX_ARCHIVE_BYTES:
        raise ValueError("Workshop archive exceeds its download size limit")
    path.parent.mkdir(parents=True, exist_ok=True)
    received = 0
    with tempfile.NamedTemporaryFile(dir=path.parent, suffix=".part", delete=False) as temp:
        partial = Path(temp.name)
        try:
            while block := source.read(1024 * 1024):
                received += len(block)
                if received > MAX_ARCHIVE_BYTES:
                    raise ValueError("Workshop archive exceeds its download size limit")
                temp.write(block)
                if progress is not None:
                    progress(received, total)
            temp.close()
            if total is not None and received != total:
                raise BadZipFile("Workshop archive download is incomplete")
            with ZipFile(partial) as archive:
                models = _models(archive)
                if archive.testzip() is not None:
                    raise BadZipFile("Workshop archive failed its integrity check")
            try:
                partial.replace(path)
            except PermissionError:
                existing = _read_cache(path)
                if existing:
                    return existing
                raise
            return {slug: label for slug, (label, _) in models.items()}
        finally:
            temp.close()
            partial.unlink(missing_ok=True)


def download(progress=None) -> dict[str, str]:
    """Cache Valve's archive on demand and return its model catalog."""
    path = cache_path()
    with _DOWNLOAD_LOCK:
        models = _read_cache(path)
        if models:
            return models
        request = Request(ARCHIVE_URL, headers={"User-Agent": "KaiYou Workshop Preview"})
        with urlopen(request, timeout=30) as response:
            url = urlsplit(response.geturl())
            if url.scheme != "https" or url.hostname != "media.steampowered.com":
                raise OSError("Workshop download was redirected outside the Valve CDN")
            content_length = response.headers.get("Content-Length")
            total = int(content_length) if content_length and content_length.isdecimal() else None
            return _stage(path, response, total, progress)


def install(source) -> dict[str, str]:
    """Validate and cache a previously downloaded Valve archive."""
    path = cache_path()
    with _DOWNLOAD_LOCK:
        source = Path(source)
        if source.resolve() == path.resolve():
            if source.stat().st_size > MAX_ARCHIVE_BYTES:
                raise BadZipFile("Workshop archive exceeds its download size limit")
            with ZipFile(path) as archive:
                models = _models(archive)
                if archive.testzip() is not None:
                    raise BadZipFile("Workshop archive failed its integrity check")
                return {slug: label for slug, (label, _) in models.items()}
        with source.open("rb") as archive:
            return _stage(path, archive, source.stat().st_size, None)


@lru_cache(maxsize=2)
def _build_cached(path_text, modified_ns, changed_ns, size, slug):
    """Parse and orient a recently selected model; the key invalidates on archive replacement."""
    path = Path(path_text)
    with ZipFile(path) as archive:
        label, entry = _models(archive)[slug]
        with tempfile.TemporaryDirectory(prefix="model-", dir=path.parent) as folder:
            model_path = Path(folder) / "model.obj"
            with archive.open(entry) as source, model_path.open("wb") as output:
                shutil.copyfileobj(source, output, length=1024 * 1024)
            mesh = skins.parse_obj(model_path)
    # Valve uses Y up with the barrel along Z. Keep Y upright and rotate toward positive X.
    mesh["v"] = [(z, y, -x) for x, y, z in mesh["v"]]
    mesh["name"] = label
    return mesh


def build(slug):
    """Load one cached model using Skin Studio's Wavefront OBJ parser."""
    path = cache_path()
    stat = path.stat()
    if stat.st_size > MAX_ARCHIVE_BYTES:
        raise BadZipFile("Workshop archive exceeds its download size limit")
    # Validate the archive and requested member even on a parsed-mesh cache hit (the archive itself is only
    # opened again when its size, modified or changed time differ from the last check).
    if slug not in _version_catalog(path):
        raise KeyError(slug)
    mesh = _build_cached(str(path), stat.st_mtime_ns, stat.st_ctime_ns, stat.st_size, slug)
    # Callers are free to edit a loaded mesh; never let those edits corrupt the preview cache.
    return {
        **mesh,
        "v": list(mesh["v"]),
        "vt": list(mesh["vt"]),
        "tris": list(mesh["tris"]),
    }
