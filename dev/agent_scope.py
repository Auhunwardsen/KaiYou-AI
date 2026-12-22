"""Report checkout context and the documentation affected by a change."""
import argparse
from fnmatch import fnmatchcase
import json
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[1]
HANDOFF = ".audit/agent-handoff.md"
# More specific rules precede directory defaults. Each area needs its own review.
AREAS = {
    "raster": ("dev/evaluations/raster/*", "dev/evaluations/raster/README.md docs/architecture/LANGUAGE.md"),
    "noca": ("dev/evaluations/noca/* *noca*.py", "dev/evaluations/noca/README.md docs/architecture/AI.md"),
    "languages": ("*.rs *.cpp *.cc *.cs *.go *.ts *.cu *.java", "docs/architecture/LANGUAGE.md"),
    "board": ("project-board/* dev/test_board_refresh.js", "project-board/README.md project-board/STATUS.md"),
    "music": ("fl-companion/* *fl_companion*.py", "fl-companion/README.md docs/evidence/FL_VALIDATION.md"),
    "packaging": ("package.py verify.py dev/update_manifest.py", "docs/development/STRUCTURE.md dev/README.md"),
    "profiles": ("*profiles.py *profile_picker.py", "docs/user/PROFILES.md kaiyou-app/README.md"),
    "repair": ("*selfrepair*.py *updater.py *evolve.py *journal.py *safemode.py",
               "docs/user/SELF_REPAIR.md docs/development/OPERATIONS.md"),
    "models3d": ("*model3d*.py", "kaiyou-app/docs/MODEL3D.md"),
    "commands": ("*commands.py *command_inputs.py *capabilities.py *manifest.py",
                 "kaiyou-app/README.md kaiyou-app/docs/EXTENDING.md FEATURES.md"),
    "imports": ("*markdown_import*.py", "kaiyou-app/docs/MARKDOWN.md"),
    "integration": ("*shared_contracts*.py *studio_bridge*.py", "docs/architecture/SHARED_CONTRACTS.md FEATURES.md"),
    "workflow": ("dev/* .audit/* .github/*", "AGENTS.md dev/README.md"),
    "skins": ("*skin*.py *raster*.py", "kaiyou-app/docs/SKIN_STUDIO.md docs/architecture/LANGUAGE.md"),
    "ui": ("*/ui/* *dashboard.py *gui.py *skeletons.py *worldtree.py *hub*.py *theme.py *uikit.py", "docs/architecture/UI_RULES.md FEATURES.md"),
    "agents": ("*/agent_runtime/* *agent_tools*.py *agent_runtime*.py */workers.py */test_workers.py *approvals.py", "kaiyou-app/docs/AGENT_RUNTIME.md docs/architecture/AI.md"),
    "knowledge": ("*hexstore*.py *absorb*.py *preferences*.py */blackhole/* *guide*.py *store.py *learn*.py *memory*.py docs/catalog.json",
                  "docs/architecture/LEARNING_STORAGE.md docs/user/TEACH_KAIYOU.md docs/architecture/AI.md"),
    "inference": ("*inference*.py *llm.py *brain.py *service.py", "docs/architecture/AI.md docs/user/LOCAL_AGENT.md"),
    "creative": ("*video*.py *genworker.py *editor.py *create.py *genclient.py *jobs.py", "kaiyou-app/docs/CREATE.md docs/architecture/LANGUAGE.md"),
    "application": ("*", "FEATURES.md README.md docs/architecture/ARCHITECTURE.md"),
}
DERIVED = {HANDOFF, ".audit/repo-map.md", ".audit/feature-map.json", "SHA256SUMS.txt", "task_ledger.json"}


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT).decode("utf8").rstrip("\n")


def changes(base):
    tracked = git("diff", "--name-only", "--no-renames", "-z", base, "--")
    others = git("ls-files", "--others", "--exclude-standard", "-z")
    return set((tracked + others).split("\0")) - {""}


def areas(paths):
    result = {}
    for name in sorted(set(paths) - DERIVED):
        if name.endswith(".md"):
            continue
        for area, (patterns, _) in AREAS.items():
            if any(fnmatchcase(name, pattern) for pattern in patterns.split()):
                result.setdefault(area, []).append(name)
                break
    return result


def review_errors(paths, notes, previous):
    errors = []
    fresh = set(notes.partition("<!-- tracking -->")[0].splitlines()) - set(previous.splitlines())
    for area in areas(paths):
        guides = AREAS[area][1].split()
        updated = set(guides) & paths
        prefix = f"- Reviewed {area} - "
        if not updated and not any(line.startswith(prefix) and line[len(prefix):].strip() for line in fresh):
            errors.append(f"review {area} documentation ({', '.join(guides)}) or explain in {HANDOFF} using {prefix}")
    return errors


def project_brief(read):
    """Derive the startup summary from the maintained project authorities."""
    brief = []
    for name, label, marker in (
        ("README.md", "Today", "**Current boundary.** "),
        ("PROJECT.md", "Purpose", "## Purpose\n\n"),
        ("FEATURES.md", "Evidence", "# Verified capabilities\n\n"),
    ):
        passage = read(name).partition(marker)[2].partition("\n\n")[0].strip()
        if not passage:
            raise ValueError(f"missing project scope introduction in {name}")
        brief.append(f"{label} ({name}) | {passage}")
    for name, label, marker in (("DECISIONS.md", "Decisions", "## D-"), ("ROADMAP.md", "Direction", "## ")):
        headings = [line[3:] for line in read(name).splitlines()
                    if line.startswith(marker) and (name == "DECISIONS.md" or line[3:4].isdigit())]
        if not headings:
            raise ValueError(f"missing scope headings in {name}")
        brief.append(f"{label} ({name}) | " + " / ".join(headings))
    return brief


def related_guides(paths):
    """Connect a proposed document edit to the other guides for the same area."""
    for area, (_, guides) in AREAS.items():
        group = set(guides.split())
        if group & paths and group - paths:
            yield area, sorted(group - paths)


def report(base, planned):
    ledger = json.loads((ROOT / "task_ledger.json").read_text(encoding="utf8"))
    print(git("status", "-sb", "--untracked-files=no").splitlines()[0])
    print(git("log", "-1", "--oneline"))
    print(f"Checkpoint {ledger['checkpoint']} | Next when authorized: {ledger['resume_task'] or 'none'}")
    for line in project_brief(lambda name: (ROOT / name).read_text(encoding="utf8")):
        print(line)
    notes = (ROOT / HANDOFF).read_text(encoding="utf8")
    print(notes.partition("## Context")[2].partition("## Changes")[0].strip())
    print(notes.partition("## Changes")[2].partition("## Verification")[0].strip())
    print(notes.partition("## Verification")[2].partition("<!-- tracking -->")[0].strip())
    tasks = {t["task_id"]: t for t in ledger["tasks"]}
    order = (ROOT / "TODO.md").read_text(encoding="utf8").splitlines()
    queue = [line.split()[3] for line in order if line.startswith("- [ ] T-")]
    for key in dict.fromkeys(queue + list(tasks)):
        if key not in tasks:
            print("Missing ledger record", key)
            continue
        task = tasks[key]
        status = task["status"]
        if status == "done":
            continue
        print(task["task_id"], task.get("kind", "task"), status, task.get("owner") or "-",
              task.get("next_action") or task["objective"], task.get("blocker", ""))
    paths = changes(base)
    print("Changed files", ", ".join(sorted(paths)) or "none")
    for area, files in areas(paths | set(planned)).items():
        print(f"{area} | {', '.join(files)} -> {AREAS[area][1]}")
    for area, guides in related_guides(paths | set(planned)):
        print(f"Also review {area} | {', '.join(guides)}")
    for message in review_errors(paths, notes, git("show", f"{base}:{HANDOFF}")):
        print(message)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", default="HEAD")
    parser.add_argument("paths", nargs="*", help="planned repository-relative paths with forward slashes")
    args = parser.parse_args()
    # Windows pipes can otherwise replace decision punctuation or non-ASCII paths.
    import sys
    if not sys.stdout.isatty():
        sys.stdout.reconfigure(encoding="utf8")
    report(args.base, [p.replace("\\", "/").removeprefix("./") for p in args.paths])
