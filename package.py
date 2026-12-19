"""Package the Windows runtime and suite from a clean staging directory."""
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED
import hashlib
import sys

root = Path(__file__).resolve().parent
portable = "--portable" in sys.argv
candidate = "--candidate" in sys.argv
out_dir = root.parent / "release-candidates" if candidate else root.parent
out_dir.mkdir(parents=True, exist_ok=True)
suffix = " - Candidate" if candidate else ""
out = out_dir / (f"KaiYou Suite 1.3.0 - Windows Portable{suffix}.zip" if portable
                 else f"KaiYou Suite 1.3.0 - Live Handoff{suffix}.zip")
files = {}
for path in [*root.glob("*.bat"), *root.glob("*.docx"), root/"README.md", root/"LICENSE", root/"START HERE.md", root/"QUICK START.txt", root/"verify.py", Path(__file__).resolve()]:
    if not path.name.startswith("~"):
        files[path.name] = path
for folder in ("AI_HANDOFF", "nova-ai", "fl-companion", "Screenshots", "Craft Patches", "Samples", "project-board"):
    for path in (root / folder).rglob("*"):
        if any(p.startswith((".", "pytest-of-", "kaiyou_edit_", "tmp")) or p in {"__pycache__", "venv", "node_modules"} for p in path.relative_to(root).parts):
            continue
        if path.is_file() and path.suffix.lower() not in {".pyc", ".log", ".sqlite", ".db", ".jsonl", ".lock"}:
            files[path.relative_to(root).as_posix()] = path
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
        if item.parts[:2]==("Lib","site-packages"):
            if not item.parts[2].split("-")[0] in {"numpy","numpy.libs","PIL","pillow","psutil","pip","requests","urllib3","certifi","charset_normalizer","idna","mido","packaging"}:
                continue
        files["runtime/"+item.as_posix()] = path
prefix = "KaiYou/" if portable else "KaiYou_Suite_Full/"
temp = out.with_suffix(".partial")
with ZipFile(temp, "w", ZIP_DEFLATED, compresslevel=3) as archive:
    checksums = []
    for name,path in sorted(files.items()):
        data = path.read_bytes()
        checksums.append(hashlib.sha256(data).hexdigest()+"  "+name)
        archive.writestr(prefix+name, data)
    archive.writestr(prefix+"SHA256SUMS.txt", "\n".join(checksums)+"\n")
with ZipFile(temp) as archive:
    for line in archive.read(prefix+"SHA256SUMS.txt").decode().splitlines():
        if hashlib.sha256(archive.read(prefix+line[66:])).hexdigest()!=line[:64]:
            raise RuntimeError("ZIP verification failed: "+line[66:])
temp.replace(out)
print(out, len(files), "files verified")


