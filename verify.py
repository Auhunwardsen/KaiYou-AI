"""Verify a packaged KaiYou extraction and check the local Python dependencies."""
from pathlib import Path
import hashlib
import importlib
import re
import sys


ROOT = Path(__file__).resolve().parent
REQUIRED = ("tkinter", "sqlite3", "numpy", "PIL.Image", "psutil", "mido", "requests")
SUITE_COMPONENTS = {"kaiyou-app", "fl-companion", "project-board"}
WORKSPACE_COPIES = {".git", "nova-ai", "kaiyou-ai", "kaiyou-stability-work",
                    "release-candidates", "test-runtime"}


def verify_manifest(root):
    manifest = root / "SHA256SUMS.txt"
    try:
        lines = manifest.read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeError) as exc:
        return 0, [f"Cannot read SHA256SUMS.txt: {exc}"]
    if not lines:
        return 0, ["SHA256SUMS.txt is empty."]
    errors = []
    seen = set()
    for number, line in enumerate(lines, 1):
        match = re.fullmatch(r"([a-f0-9]{64})  (.+)", line)
        if match is None:
            errors.append(f"Malformed manifest line {number}")
            continue
        digest, name = match.groups()
        path = root / name
        try:
            resolved = path.resolve()
            if Path(name).is_absolute() or not resolved.is_relative_to(root.resolve()) or resolved in seen:
                errors.append(f"Invalid or duplicate path on manifest line {number}: {name}")
                continue
            seen.add(resolved)
            with resolved.open("rb") as stream:
                hasher = hashlib.sha256()
                for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                    hasher.update(chunk)
            if hasher.hexdigest() != digest:
                errors.append(name)
        except (OSError, RuntimeError, ValueError):
            errors.append(name)
    return len(lines), errors


def check_suite_path(parts):
    """Reject workspace copies embedded in a suite, using case-insensitive names."""
    parts = [part.casefold() for part in parts]
    if any(part in WORKSPACE_COPIES for part in parts):
        raise ValueError(f"Workspace copy in suite: {'/'.join(parts)}")
    if any(part in SUITE_COMPONENTS for part in parts[1:]):
        raise ValueError(f"Nested suite component: {'/'.join(parts)}")


def check_archive_layout(archive):
    """Check the application layout only, without extracting or launching any file."""
    names = [item.filename.replace(chr(92), "/").casefold() for item in archive.infolist()]
    roots = {"kaiyou/", "kaiyou_suite_full/"}
    hubs = [n for n in names if n.endswith("/kaiyou hub.bat") or n == "kaiyou hub.bat"]
    if len(hubs) != 1 or hubs[0].removesuffix("kaiyou hub.bat") not in roots:
        raise ValueError("Expected one KaiYou Hub launcher at the suite root")
    prefix = hubs[0].removesuffix("kaiyou hub.bat")
    seen = set()
    for item, name in zip(archive.infolist(), names):
        if chr(92) in item.orig_filename:
            raise ValueError(f"Invalid archive path: {item.filename}")
        parts = name.rstrip("/").split("/")
        if (not parts or parts[0] != prefix.rstrip("/") or
                any(part in {"", ".", ".."} for part in parts) or
                "/".join(parts) in seen):
            raise ValueError(f"Invalid or duplicate archive path: {item.filename}")
        seen.add("/".join(parts))
        check_suite_path(parts[1:])
    for module in ("__init__", "brain", "profiles", "live_center"):
        suffix = f"kaiyou-app/kaiyou/{module}.py"
        if [name for name in names if name.endswith("/" + suffix) or name == suffix] != [prefix + suffix]:
            raise ValueError(f"Missing or duplicate application module: {suffix}")
    item = archive.infolist()[names.index(hubs[0])]
    if item.file_size > 65536:
        raise ValueError("Unexpected Hub launcher size")
    launcher = archive.read(item).lower()
    if (b"nova-ai" in launcher or b"nova." in launcher or
            not all(token in launcher for token in (b"kaiyou-app", b"kaiyou.profiles", b"kaiyou.live_center"))):
        raise ValueError("Hub launcher does not target the current KaiYou modules")


def main():
    if sys.argv[1:2] == ["--layout"]:
        from zipfile import BadZipFile, ZipFile
        if len(sys.argv) != 3:
            print("Usage: python verify.py --layout candidate.zip")
            return 2
        try:
            with ZipFile(sys.argv[2]) as archive:
                check_archive_layout(archive)
        except (BadZipFile, OSError, RuntimeError, ValueError) as error:
            print("Layout check failed:", error)
            return 1
        print("Current KaiYou archive layout.")
        return 0
    count, errors = verify_manifest(ROOT)
    if errors:
        print("Manifest verification failed:", len(errors))
        print(*errors[:20], sep="\n")
        print("Project progress changes during use. Compare a fresh extraction before troubleshooting.")
        return 1
    print("Verified", count, "files.")
    missing = []
    for module in REQUIRED:
        try:
            importlib.import_module(module)
        except (ImportError, OSError) as exc:
            missing.append(f"{module}: {exc}")
    if missing:
        print("Files are intact, but desktop Python libraries are unavailable:")
        print(*missing, sep="\n")
        print("Run kaiyou-app/setup_kaiyou.bat on Windows or install the missing Python packages.")
        return 2
    print("Core libraries loaded. Open KaiYou Hub.bat next.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
