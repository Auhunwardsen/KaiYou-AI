"""Verify a packaged KaiYou extraction and check the local Python dependencies."""
from pathlib import Path
import hashlib
import importlib
import re
import sys


ROOT = Path(__file__).resolve().parent
REQUIRED = ("tkinter", "sqlite3", "numpy", "PIL.Image", "psutil", "mido", "requests")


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


def main():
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
