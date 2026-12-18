from pathlib import Path
import hashlib
import sys

root=Path(__file__).resolve().parent
errors=[]
lines=(root/"SHA256SUMS.txt").read_text(encoding="utf8").splitlines()
for line in lines:
    path=root/line[66:]
    try:
        if not path.resolve().is_relative_to(root) or hashlib.sha256(path.read_bytes()).hexdigest()!=line[:64]:
            errors.append(line[66:])
    except OSError:
        errors.append(line[66:])
if errors:
    print("Changed or missing files:",len(errors))
    print(*errors[:20],sep="\n")
    print("Project progress changes during use. Compare a fresh extraction before troubleshooting.")
    sys.exit(1)
print("Verified",len(lines),"files.")
import tkinter, sqlite3, numpy, PIL.Image, psutil, mido, requests
print("Core libraries loaded. Open KaiYou Hub.bat next.")
