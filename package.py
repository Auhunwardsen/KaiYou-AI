"""Package the Windows runtime and suite from a clean staging directory."""
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED
import hashlib
from verify import check_archive_layout, check_suite_path
import os
import subprocess
import re
import sys

root = Path(__file__).resolve().parent
tracked = None
if (root / ".git").exists():
    listing = subprocess.check_output(["git", "ls-files", "-z", "--cached"], cwd=root)
    tracked = {os.fsdecode(name) for name in listing.split(b"\0") if name}


def included(path):
    return tracked is None or path.relative_to(root).as_posix() in tracked


version_match = re.search(r'(?m)^__version__ = "([0-9]+(?:\.[0-9]+)+)"$', (root / "kaiyou-app/kaiyou/__init__.py").read_text(encoding="utf-8"))
if not version_match:
    raise RuntimeError("Could not determine KaiYou version")
version = version_match.group(1)
portable = "--portable" in sys.argv
candidate = "--candidate" in sys.argv
out_dir = root.parent / "release-candidates" if candidate else root.parent
out_dir.mkdir(parents=True, exist_ok=True)
suffix = " - Candidate" if candidate else ""
out = out_dir / (f"KaiYou Suite {version} - Windows Portable{suffix}.zip" if portable
                 else f"KaiYou Suite {version} - Live Handoff{suffix}.zip")
files = {}
if not portable:
    for tool in (".audit/build_map.py", ".audit/update_manifest.py"):
        if included(root / tool):
            files[tool] = root / tool
root_files = ["README.md", "PROJECT.md", "FEATURES.md", "ROADMAP.md", "DECISIONS.md",
              "CHANGELOG.md", "task_ledger.json", "TODO.md", ".gitignore", "LICENSE",
              "START HERE.md", "QUICK START.txt", "verify.py", "package.py"]
# Bundle the public reference set. Private machine reports remain excluded.
root_files.extend(["AGENTS.md", "CLAUDE.md", ".audit/repo-map.md", ".audit/agent-handoff.md"])
for path in [*root.glob("*.bat"), *(root / name for name in root_files)]:
    if path.resolve() != path:
        raise ValueError(f"Linked root file: {path}")
    if not path.name.startswith("~") and included(path) and path.is_file():
        files[path.relative_to(root).as_posix()] = path
# Written by the tests on every run (screenshots, decompiler fixtures): never shipped.
GENERATED = ("dev/LIVE_HANDOFF.md", "dev/LOCAL_WORK.md", "kaiyou-app/tests/screens/", "kaiyou-app/tests/fixtures/")
# Example outputs a user makes in seconds themselves (/beat preview audio, /model3d result): source handoff only.
PORTABLE_SKIP = {"dev/local_worker.py", "dev/worker_status.py", "dev/claude_log.py", "dev/ask_local.py", "dev/module_map.py", "dev/test_module_map.py", "dev/feature_map.py",
                 "dev/claude_monitor.py", "dev/test_claude_monitor.py", "dev/Claude Monitor.bat", "dev/run_assignments.py",
                 "dev/test_run_assignments.py", "dev/assignments.json", "dev/opencode/opencode.jsonc", "dev/OpenCode.bat", "dev/LOCAL_WORK.md", "dev/LIVE_HANDOFF.md", "dev/handoff.py", "dev/load_guard.py",
                 "dev/work_log.py", "dev/local_monitor.py", "dev/test_local_monitor.py", "dev/Local Monitor.bat",  # development helper, not part of the app
                 "Samples/Companion 142 BPM/0 Beat preview.wav", "Samples/Controller.glb"}
# Portable packages include only screenshots linked by their documentation.
folders = ("docs", "kaiyou-app", "fl-companion", "Craft Patches", "Samples", "project-board", "dev")


def source_files(folder):
    """Walk only source directories, refusing embedded checkouts and links."""
    start = root / folder
    if start.is_symlink() or getattr(start, "is_junction", lambda: False)():
        raise ValueError(f"Linked source directory: {start}")
    for base, dirs, names in os.walk(start, followlinks=False):
        if ".git" in dirs or ".git" in names:
            raise ValueError(f"Nested Git checkout: {base}")
        dirs[:] = [d for d in dirs if not d.startswith((".", "pytest-of-", "kaiyou_edit_", "tmp"))
                   and d not in {"__pycache__", "venv", "node_modules", "archive", "releases", "release-candidates", "test-runtime"}]
        for name in dirs + names:
            path = Path(base) / name
            rel = path.relative_to(root)
            if any(p.startswith((".", "pytest-of-", "kaiyou_edit_", "tmp")) for p in rel.parts):
                continue
            check_suite_path(rel.parts)
            if path.is_symlink() or getattr(path, "is_junction", lambda: False)():
                raise ValueError(f"Linked source path: {rel}")
        for name in names:
            path = Path(base) / name
            if not any(p.startswith((".", "pytest-of-", "kaiyou_edit_", "tmp"))
                       for p in path.relative_to(root).parts):
                yield path


for folder in folders if portable else folders + ("Screenshots",):
    for path in source_files(folder):
        rel = path.relative_to(root).as_posix()
        evaluation_code = rel.startswith("dev/evaluations/") and not (
            rel.endswith("/README.md") or rel == "dev/evaluations/compute_quality.json")
        if rel.startswith(GENERATED) or (portable and (rel in PORTABLE_SKIP or evaluation_code)):
            continue
        if included(path) and path.is_file() and path.suffix.lower() not in {".pyc", ".log", ".sqlite", ".db", ".jsonl", ".lock"}:
            files[rel] = path
if portable:
    import posixpath
    from urllib.parse import unquote
    for name, doc in list(files.items()):
        if doc.suffix != ".md":
            continue
        for target in re.findall(r"\]\(([^)\n]+)\)", doc.read_text(encoding="utf-8")):
            rel = posixpath.normpath(posixpath.join(posixpath.dirname(name), unquote(target)))
            if rel.startswith("Screenshots/"):
                path = root / rel
                if included(path) and path.resolve() == path and path.is_file():
                    files[rel] = path

# Expose the actual document selection for CI without requiring a Windows runtime.
if "--check-layout" in sys.argv:
    if "--list-files" in sys.argv:
        import json
        print(json.dumps(sorted(files)))
    else:
        print("Portable layout checked." if portable else "Source layout checked.", len(files), "files selected.")
    sys.exit(0)

# Standard-library parts KaiYou never uses (IDE, installers, demos, C test modules, Tix): smaller download.
STDLIB_SKIP = {"ensurepip", "idlelib", "venv", "pydoc_data", "lib2to3", "turtledemo", "msilib", "test",
               "turtle.py", "tix8.4.3", "nmake"}
# Third-party packages: app needs + pytest (self-repair tests its own changes in a testing version).
SITE_KEEP = {"numpy", "numpy.libs", "PIL", "pillow", "psutil", "pip", "requests", "urllib3", "certifi",
             "charset_normalizer", "idna", "mido", "packaging",
             "pytest", "_pytest", "pluggy", "iniconfig", "colorama", "pygments", "py.py"}
if portable:
    runtime = root.parent / "test-runtime" / "python"
    if not (runtime/"pythonw.exe").is_file():
        raise RuntimeError("Stage a clean Windows Python distribution in ../test-runtime/python first")
    for path in runtime.rglob("*"):
        item = path.relative_to(runtime)
        if not path.is_file() or "__pycache__" in item.parts or path.suffix.lower() in {".pyc", ".pdb", ".lib", ".log"}:
            continue
        if len(item.parts)==1:
            if path.name not in {"python.exe","pythonw.exe","LICENSE.txt","python312.dll","python3.dll","vcruntime140.dll","vcruntime140_1.dll"}:
                continue
        elif item.parts[0] not in {"DLLs","Lib","tcl"}:
            continue
        elif item.parts[1] in STDLIB_SKIP or (item.parts[0] == "DLLs" and item.name.startswith("_test")):
            continue
        if item.parts[:2]==("Lib","site-packages"):
            if item.parts[2].split("-")[0] not in SITE_KEEP:
                continue
        files["runtime/"+item.as_posix()] = path
prefix = "KaiYou/" if portable else "KaiYou_Suite_Full/"
temp = out.with_suffix(".partial")
with ZipFile(temp, "w", ZIP_DEFLATED, compresslevel=3) as archive:
    checksums = []
    for name,path in sorted(files.items()):
        digest = hashlib.sha256()
        with path.open("rb") as source, archive.open(prefix+name, "w", force_zip64=path.stat().st_size >= 2**31) as target:
            for chunk in iter(lambda: source.read(1024 * 1024), b""):
                target.write(chunk)
                digest.update(chunk)
        checksums.append(digest.hexdigest()+"  "+name)
    archive.writestr(prefix+"SHA256SUMS.txt", "\n".join(checksums)+"\n")
with ZipFile(temp) as archive:
    check_archive_layout(archive)
    for line in archive.read(prefix+"SHA256SUMS.txt").decode().splitlines():
        with archive.open(prefix+line[66:]) as entry:
            digest = hashlib.sha256()
            for chunk in iter(lambda: entry.read(1024 * 1024), b""):
                digest.update(chunk)
        if digest.hexdigest() != line[:64]:
            raise RuntimeError("ZIP verification failed: "+line[66:])
temp.replace(out)
print(out, len(files), "files verified")
