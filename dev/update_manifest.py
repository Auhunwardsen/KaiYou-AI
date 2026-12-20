"""Rewrite SHA256SUMS.txt from the files Git tracks. Run before committing; verify.py and CI check the result.

    python dev/update_manifest.py
"""
import hashlib
import os
import subprocess

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SKIP = ("SHA256SUMS.txt", ".github/")


def tracked(root):
    out = subprocess.run(["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"], cwd=root, check=True,
                         capture_output=True).stdout.decode("utf-8")
    return sorted({n for n in out.split("\0") if n and not n.startswith(SKIP) and os.path.isfile(os.path.join(root, n))})


def content(root, name):
    with open(os.path.join(root, name), "rb") as f:
        return f.read()


def write(root=ROOT):
    names = tracked(root)
    lines = [hashlib.sha256(content(root, n)).hexdigest() + "  " + n for n in names]
    with open(os.path.join(root, "SHA256SUMS.txt"), "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines) + "\n")
    return len(names)


if __name__ == "__main__":
    print(write(), "files listed")
