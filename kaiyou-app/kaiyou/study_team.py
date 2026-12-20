"""Cooperative, local topic analysis with a shared second pass and no model calls."""
from collections import defaultdict, Counter
from concurrent.futures import ThreadPoolExecutor
from itertools import islice
import json
import re
import threading
from pathlib import Path

from kaiyou.guide_index import FILE_WORKERS, MAX_JOBS, BATCH_GATE

IGNORE = set("these those about after before should would could their which where while there other through example during using first under always between because".split())


def extract(batch):
    facts = {}
    for i, item in batch:
        source = item["points"] or [c["evidence"] for c in item["cards"]]
        terms = Counter(w.casefold() for w in re.findall(r"\b[^\W_][\w-]{3,}\b", " ".join(source))
                        if w.casefold() not in IGNORE)
        facts[i] = (dict(terms.most_common(24)), (source or [""])[0][:260])
    return facts


def analyze(topics, slots):
    count = min(MAX_JOBS, slots, len(topics))
    if not count:
        return []
    indexed = list(enumerate(topics))
    batches = [indexed[i::count] for i in range(count)]
    with BATCH_GATE, ThreadPoolExecutor(max_workers=min(count, FILE_WORKERS), thread_name_prefix="study") as pool:
        facts = {}
        for result in pool.map(extract, batches):
            facts.update(result)
        # The second pass sees findings from every worker, including other batches.
        index = defaultdict(list)
        for i in sorted(facts):
            for term in facts[i][0]:
                index[term].append(i)

        def connect(batch):
            rows = []
            for i, topic in batch:
                terms, evidence = facts[i]
                links = defaultdict(list)
                for term in terms:
                    if len(index[term]) > 32:
                        continue
                    for other in index[term]:
                        if other != i:
                            links[other].append(term)
                related = sorted(links, key=lambda j: (-len(links[j]), j))[:3]
                rows.append((i, {"title":topic["title"], "evidence":evidence,
                                 "links":[[j+1, links[j][:3]] for j in related],
                                 "terms":list(islice(terms, 5)), "checks":len(topic["cards"])}))
            return rows
        return [r for _, r in sorted(pair for group in pool.map(connect, batches) for pair in group)]


def run_team(store, session, command, value):
    selected = store.kv_get("study-session:"+str(session), "")
    rows = store.query("SELECT path,digest,outline,shared FROM study ORDER BY (path=?) DESC, opened DESC LIMIT 1", (selected,))
    if not rows:
        return "Import Markdown first. Then choose Run team."
    path, digest, raw, cached = rows[0]
    store.kv_set("study-session:"+str(session), path)
    status = "Saved shared notes"
    if not cached:
        if command == "shared":
            return "Choose Run team to prepare shared notes for this version."
        setting = json.loads(store.kv_get("hub_layout", "{}")).get("Local learners", "4 slots")
        if setting == "Paused":
            return "Local learners are paused. Choose a slot count in Hub settings."
        slots = min(MAX_JOBS, max(1, int(setting.split()[0])))
        with store.lock:
            if not hasattr(store, "_study_team_lock"):
                store._study_team_lock = threading.Lock()
        if not store._study_team_lock.acquire(blocking=False):
            return "A study team is running. Check Shared notes shortly."
        try:
            report = analyze(json.loads(raw), slots)
            if not report:
                return "No topics yet. Add headings and supporting notes."
            active = min(slots, len(report))
            status = f"{active} local jobs · up to {min(active, FILE_WORKERS)} concurrent workers"
            _, updated = store.execute("UPDATE study SET shared=? WHERE path=? AND digest=?",
                                       (json.dumps(report, ensure_ascii=False), path, digest))
            if not updated:
                return "The notebook changed. Run the team again."
        finally:
            store._study_team_lock.release()
    else:
        report = json.loads(cached)
    first = max(0, int(value)-1) if re.fullmatch(r"[0-9]{1,5}",value) else 0
    if first >= len(report):
        return f"Choose a starting topic between 1 and {len(report)}."
    out = [f"{status} · {Path(path).name} · {len(report)} topics"]
    for n,item in enumerate(report[first:first+8], first+1):
        out.extend(["", f"{n}. {item['title']} ({item['checks']} checks)", item["evidence"]])
        if item["terms"]:
            out.append("Key terms — "+", ".join(item["terms"]))
        for other, shared in item["links"]:
            out.append(f"Compare topic {other} on {', '.join(shared)}")
        if not item["checks"]:
            out.append("Add Q: and A: lines to make this section testable.")
    if first+8 < len(report):
        out.append(f"Continue with /learn shared {first+9}")
    return "\n".join(out)
