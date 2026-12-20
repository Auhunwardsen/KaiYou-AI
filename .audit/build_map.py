import os
from pathlib import Path
import subprocess
import re

os.makedirs(".audit", exist_ok=True)
skip = {
    ".git", "node_modules", "dist", "build", "target", "bin", "obj",
    "__pycache__", ".venv", "venv", ".next", ".vs", ".idea",
    "vendor", "Pods", "out", "third_party", "archive", "test-runtime", "releases", "release-candidates"
}
exts = (
    ".py", ".pyw", ".ts", ".tsx", ".js", ".jsx", ".go", ".rs", ".cs",
    ".cpp", ".cc", ".c", ".h", ".hpp", ".java", ".kt", ".swift",
    ".m", ".mm", ".sh", ".ps1", ".bat", ".lua", ".rb", ".php", ".proto"
)
builds = {
    "CMakeLists.txt", "Makefile", "Dockerfile", "meson.build",
    "Cargo.toml", "package.json", "pyproject.toml", "go.mod"
}

def sources():
    if Path(".git").exists():
        raw = subprocess.check_output(["git", "ls-files", "-z"])
        paths = (Path(os.fsdecode(name)) for name in raw.split(b"\0") if name)
    else:  # unpacked source handoff
        paths = unpacked()
    for path in paths:
        if skip.intersection(path.parts[:-1]) or path.is_symlink() or not path.is_file():
            continue
        if path.suffix in exts or path.name in builds or path.as_posix().startswith(".github/workflows/"):
            yield path.as_posix()


def unpacked():
    for base, dirs, names in os.walk("."):
        dirs[:] = [d for d in dirs if d not in skip]
        for name in names:
            yield Path(base) / name


files = sorted(sources())

pat = re.compile(
    r"^\s*(export |pub |public |private |internal |def |async def |func |fn |"
    r"class |struct |enum |interface |trait |impl |function |const \w+\s*=|"
    r"import |from .* import|use |using |#include|require\(|@app\.|@router\.|"
    r"#if.*(WIN32|LINUX|APPLE|MACOS)|TODO|FIXME)"
)

out = ["# Cross-platform source map", "Paths are relative to the project root. * marks files over 300 lines."]
domain = None
for name in files:
    path = Path(name)
    parent = path.parent.as_posix()
    if parent != domain:
        domain = parent
        out.append(f"\n## {domain}")
    symbols = []
    count = 0
    with path.open(encoding="utf-8", errors="replace") as source:
        for count, line in enumerate(source, 1):
            if pat.match(line):
                signature = re.match(r"\s*(?:async )?(?:class|def|function) (\w+)", line)
                label = signature[1] if signature else line.strip()
                symbols.append(f"{count}: {label}")
    out.append(f"### {name} ({count}{'*' if count > 300 else ''})")
    out.extend(symbols)

Path(".audit/repo-map.md").write_text("\n".join(out) + "\n", encoding="utf-8", newline="\n")
print(f"Mapped {len(files)} files")
