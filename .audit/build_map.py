import os
import re

os.makedirs(".audit", exist_ok=True)
skip = {
    ".git", "node_modules", "dist", "build", "target", "bin", "obj",
    "__pycache__", ".venv", "venv", ".next", ".audit", ".vs", ".idea",
    "vendor", "Pods", "out", "third_party", "archive", "test-runtime", "releases", "release-candidates"
}
exts = (
    ".py", ".ts", ".tsx", ".js", ".jsx", ".go", ".rs", ".cs",
    ".cpp", ".cc", ".c", ".h", ".hpp", ".java", ".kt", ".swift",
    ".m", ".mm", ".sh", ".ps1", ".bat", ".lua", ".rb", ".php", ".proto"
)
builds = {
    "CMakeLists.txt", "Makefile", "Dockerfile", "meson.build",
    "Cargo.toml", "package.json", "pyproject.toml", "go.mod"
}

files = []
for r, d, fs in os.walk("."):
    d[:] = [x for x in d if x not in skip]
    for f in fs:
        fp = os.path.join(r, f)
        if (f.endswith(exts) or f in builds) and os.path.getsize(fp) < 200000:
            files.append(fp)

pat = re.compile(
    r"^\s*(export |pub |public |private |internal |def |async def |func |fn |"
    r"class |struct |enum |interface |trait |impl |function |const \w+\s*=|"
    r"import |from .* import|use |using |#include|require\(|@app\.|@router\.|"
    r"#if.*(WIN32|LINUX|APPLE|MACOS)|TODO|FIXME)"
)

out = ["# CROSS-PLATFORM REPO MAP\n## ALL TRACKED FILES\n" + "\n".join(sorted(files)) + "\n\n## SYMBOLS, IMPORTS & OS DIRECTIVES"]
for f in sorted(files):
    with open(f, encoding="utf-8", errors="ignore") as fp:
        lines = [f"{i+1}: {l.strip()}" for i, l in enumerate(fp) if pat.match(l)]
    if lines:
        out.append(f"\n### {f}\n" + "\n".join(lines))

with open(".audit/repo-map.md", "w", encoding="utf-8") as fp:
    fp.write("\n".join(out))

print(f"ALL DONE! Mapped {len(files)} files -> .audit/repo-map.md")