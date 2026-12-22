"""Repository invariants, using tracked paths rather than a recursive workspace scan."""
import ast
from collections import defaultdict
from difflib import SequenceMatcher
import hashlib
import json
import posixpath
from pathlib import Path
import re
import subprocess
import sys
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "kaiyou-app"))
from kaiyou import guide_catalog  # noqa: E402

AUTHORITIES = set("README.md PROJECT.md FEATURES.md ROADMAP.md DECISIONS.md TODO.md "
                  "task_ledger.json AGENTS.md CHANGELOG.md".split())
STATES = set("current approved proposed experimental historical deprecated generated".split())
CATEGORIES = set("user architecture development application research evidence history".split())
SKIP = {"archive", "releases", "release-candidates", "test-runtime", "node_modules", ".venv", ".git"}
PRIVATE = {"dev/LIVE_HANDOFF.md", "dev/LOCAL_WORK.md"}
RETIRED = {"kaiyou-app/SPEC.md", "dev/NEXT_SESSION.md", "dev/answer_eval.py",
           "dev/test_answer_eval.py", "dev/compute_quality.json", "dev/measure_compute.py"}
DOC_EXTRAS = {"QUICK START.txt", "task_ledger.json", "dev/evaluations/compute_quality.json"}


def unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate JSON key {key}")
        result[key] = value
    return result


def ledger_errors(ledger, todo):
    errors, by_id = [], {}
    for task in ledger["tasks"]:
        key = task["task_id"]
        if key in by_id or not re.fullmatch(r"T-\d{2,}", key):
            errors.append(f"duplicate or invalid task {key}")
        if task["status"] not in {"queued", "in_progress", "blocked", "done"}:
            errors.append(f"invalid status for {key}")
        if not task.get("objective", "").strip() or not task.get("evidence", "").strip():
            errors.append(f"missing objective or evidence for {key}")
        by_id[key] = task["status"]
    active = re.findall(r"^- \[ \] (T-\d+)\b", todo, re.M)
    if len(active) != len(set(active)) or len(active) != len(re.findall(r"^- \[", todo, re.M)):
        errors.append("TODO requires unique active task IDs")
    if set(active) != {k for k, v in by_id.items() if v != "done"}:
        errors.append("TODO and open ledger tasks disagree")
    if not active or active[0] != ledger.get("resume_task") or "roadmap" in ledger:
        errors.append("resume_task must lead TODO and the roadmap belongs in ROADMAP.md")
    return errors


def catalog_errors(names, docs):
    expected = DOC_EXTRAS | {p for p in names if p.lower().endswith((".md", ".docx")) or
                             (p.startswith("docs/") and p.endswith(".svg"))}
    errors = [f"catalog mismatch: {p}" for p in sorted((expected ^ set(docs)) | (expected - names))]
    for name, entry in docs.items():
        status, category = entry.get("status"), entry.get("category")
        if status not in STATES or category not in CATEGORIES:
            errors.append(f"invalid classification: {name}")
        if name.startswith("docs/") and name.count("/") > 1 and category != name.split("/")[1]:
            errors.append(f"wrong category: {name}")
        if category in {"research", "history", "evidence"} and status in {"current", "approved"}:
            errors.append(f"invalid evidence or research status: {name}")
        if "index" in entry and (status != "current" or category not in {"user", "application"}
                                 or not guide_catalog._allowed(name) or not isinstance(entry["index"], str)
                                 or not entry["index"].strip()):
            errors.append(f"unsafe index selection: {name}")
    return errors


def link_errors(texts, paths, documents):
    edges, errors = defaultdict(set), []
    anchors = {p: {re.sub(r"[^\w -]", "", title.lower()).replace(" ", "-")
                   for title in re.findall(r"^#+ (.+)$", body, re.M)} for p, body in texts.items()}
    for p, body in texts.items():
        for link in re.findall(r"\]\(([^)\n]+)\)", body):
            if re.match(r"^(?:https?://|mailto:)", link):
                continue
            url, _, anchor = link.partition("#")
            dest = posixpath.normpath(posixpath.join(posixpath.dirname(p), unquote(url))) if url else p
            if dest not in paths and not any(q.startswith(dest + "/") for q in paths):
                errors.append(f"{p}: missing reference {link}")
            elif anchor and dest in anchors and unquote(anchor) not in anchors[dest]:
                errors.append(f"{p}: missing heading {link}")
            edges[p].add(dest)
    seen, stack = set(), ["README.md"]
    while stack:
        p = stack.pop()
        if p not in seen:
            seen.add(p)
            stack.extend(edges[p] - seen)
    return errors + [f"orphan document: {p}" for p in sorted(set(documents) - seen)]


def duplicate_errors(texts):
    errors, owners, tokens = [], {}, {}
    for path, body in texts.items():
        words = re.findall(r"\w+", body.casefold())
        if not words:
            continue
        digest = hashlib.sha256(" ".join(words).encode()).digest()
        if digest in owners:
            errors.append(f"duplicate: {owners[digest]} and {path}")
        owners[digest] = path
        if len(words) >= 80 and path.endswith(".md"):
            for old, prior in tokens.items():
                if min(len(words), len(prior)) < .85 * max(len(words), len(prior)):
                    continue
                match = SequenceMatcher(None, prior, words)
                if match.quick_ratio() > .9 and match.ratio() > .9:
                    errors.append(f"near duplicate: {old} and {path}")
            tokens[path] = words
    return errors


def package_errors(selection, indexed, portable):
    required = AUTHORITIES | indexed | {
        "docs/catalog.json", "kaiyou-app/kaiyou/guide_catalog.py", "kaiyou-app/kaiyou/seed_guides.py",
        "kaiyou-app/kaiyou/guide_index.py", "docs/README.md", "QUICK START.txt"}
    if not portable:
        required |= {"dev/evaluations/answer_eval.py", "dev/evaluations/measure_compute.py",
                     "dev/evaluations/test_answer_eval.py", "dev/evaluations/compute_quality.json"}
    bad = (PRIVATE | RETIRED) & selection
    if portable:
        bad |= {p for p in selection if p.startswith("dev/evaluations/") and not
                (p.endswith("/README.md") or p == "dev/evaluations/compute_quality.json")}
    return [f"package membership (portable={portable}): {p}" for p in sorted((required - selection) | bad)]


def check():
    raw = subprocess.check_output(["git", "ls-files", "-z"], cwd=ROOT).decode("utf-8")
    names = {p for p in raw.split("\0") if p and SKIP.isdisjoint(p.split("/"))}
    def read(name):
        return (ROOT / name).read_text(encoding="utf-8-sig")
    policy = json.loads(read("docs/catalog.json"), object_pairs_hook=unique)
    docs = policy["documents"]
    ledger = json.loads(read("task_ledger.json"), object_pairs_hook=unique)
    errors = ledger_errors(ledger, read("TODO.md")) + catalog_errors(names, docs)
    manifest = {line[66:] for line in read("SHA256SUMS.txt").splitlines() if line}
    expected = {p for p in names if p != "SHA256SUMS.txt" and not p.startswith(".github/")}
    errors.extend(f"manifest membership: {p}" for p in sorted(expected ^ manifest))
    for p in sorted(names):
        if p.startswith("docs/") and Path(p).name in AUTHORITIES - {"README.md"}:
            errors.append(f"duplicate authority: {p}")
    for p in sorted((AUTHORITIES - names) | ((PRIVATE | RETIRED) & names)):
        errors.append(f"missing authority or retired path: {p}")
    if not read("CLAUDE.md").startswith("@AGENTS.md\n") or len(read("CLAUDE.md").splitlines()) > 4:
        errors.append("CLAUDE.md must delegate to AGENTS.md")
    texts = {p: read(p) for p in names if p.endswith(".md")}
    errors.extend(link_errors(texts, names, docs))
    # Compare scripts independent of comments, formatting and docstrings.
    for p in sorted(names):
        if p.startswith("dev/") and p.endswith(".py"):
            tree = ast.parse(read(p))
            if ast.get_docstring(tree) is not None:
                tree.body.pop(0)
            if tree.body:
                texts[p] = ast.dump(tree)
        elif p.startswith("dev/") and p.endswith(".json"):
            texts[p] = json.dumps(json.loads(read(p)), sort_keys=True)
    errors.extend(duplicate_errors(texts))
    indexed = {p for p, d in docs.items() if "index" in d}
    legacy = policy.get("legacy_guides", [])
    if len(legacy) != len(set(legacy)) or indexed.intersection(legacy):
        errors.append("duplicate or still indexed legacy guide")
    catalog = guide_catalog.load_catalog(ROOT)
    if not catalog or not indexed or indexed != {path.relative_to(ROOT).as_posix()
                                                for group in catalog[0].values() for path in group}:
        errors.append("runtime guide selection differs from catalog")
    for portable in (False, True):
        args = [sys.executable, "package.py", "--check-layout", "--list-files"]
        selection = json.loads(subprocess.check_output(args + (["--portable"] if portable else []), cwd=ROOT))
        errors.extend(package_errors(set(selection), indexed, portable))
        missing = set(docs) - set(selection)
        if missing:
            errors.append(f"unpackaged documentation: {sorted(missing)}")
        errors.extend(link_errors({p: texts[p] for p in selection if p.endswith(".md") and p in texts},
                                  set(selection), docs))
    if errors:
        raise SystemExit("\n".join(errors))
    print(f"Verified {len(docs)} documents, {len(indexed)} indexed guides, {len(ledger['tasks'])} tasks and both layouts.")


if __name__ == "__main__":
    check()
