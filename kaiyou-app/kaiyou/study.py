"""Local study sessions. No model, network, plugin execution or document writes."""
from pathlib import Path
import json
import re
import unicodedata

HELP = ("Use /learn team, /learn shared, /learn books, /learn book 1, /learn topics, /learn topic 1, /learn check, "
        "/learn answer <response>, /learn review or /learn watch. Use /learn unwatch to stop.")
ACTIONS = {"team", "shared", "books", "book", "topics", "topic", "check", "answer", "review", "watch", "unwatch"}


def norm(value):
    return " ".join(unicodedata.normalize("NFKC", value).casefold().split()).strip(" .!?")

def page_number(value):
    return int(value) if re.fullmatch(r"[1-9][0-9]{0,6}", value) else 0


def run(store, args, session="panel"):
    op, _, value = args.strip().partition(" ")
    op = op.casefold()
    value = value.strip()
    if op in ("team", "shared"):
        from kaiyou.study_team import run_team
        return run_team(store, session, op, value)
    with store.lock:
        books = store.query("SELECT path, watching FROM study ORDER BY path")
        if not books:
            return "Import Markdown or text notes under Knowledge, or run /learn followed by a file path."
        if op == "books":
            start = max(0, page_number(value)-1)*20
            rows = [f"{i}. {p}" + (" (watching)" if watched else "")
                    for i, (p, watched) in enumerate(books[start:start+20], start+1)]
            if start+20 < len(books):
                rows.append(f"More files with /learn books {start//20+2}")
            return "Choose a notebook with /learn book <number>\n" + "\n".join(rows)
        key = "study-session:" + str(session)
        selected = store.kv_get(key, "")
        index = page_number(value)-1
        if op == "book":
            if not 0 <= index < len(books):
                return "Choose a number from /learn books."
            selected = books[index][0]
            store.kv_set(key, selected)
            op, value = "topics", ""
        if not any(p == selected for p, _ in books):
            selected = store.query("SELECT path FROM study ORDER BY opened DESC LIMIT 1")[0][0]
            store.kv_set(key, selected)
        digest, outline, raw, watching = store.query(
            "SELECT digest,outline,progress,watching FROM study WHERE path=?", (selected,))[0]
        topics = json.loads(outline)
        state = json.loads(raw)
        results = state.setdefault("results", {})
        pending = state.setdefault("pending", {})
        who = str(session)
        title = Path(selected).name
        header = title + (" · Watching edits" if watching else " · Saved snapshot")
        if op in ("watch", "unwatch"):
            store.execute("UPDATE study SET watching=? WHERE path=?", (int(op=="watch"), selected))
            return ("Watching this file for changes while idle. " if op=="watch" else "Stopped watching. ") + selected
        if not topics:
            return header + "\nNo study text. Add a heading and a paragraph, or Q: and A: lines."
        cards = {f"{i}-{j}": (i, card) for i, topic in enumerate(topics, 1)
                 for j, card in enumerate(topic["cards"])}
        def save():
            store.execute("UPDATE study SET progress=? WHERE path=? AND digest=?",
                          (json.dumps(state), selected, digest))
        def score(i):
            ids = [f"{i}-{j}" for j in range(len(topics[i-1]["cards"]))]
            return f"{sum(results.get(k)==1 for k in ids)}/{len(ids)} correct"
        if op in ("topics", "review"):
            numbers = list(range(1, len(topics)+1))
            if op == "review":
                numbers = sorted({i for k,(i,_) in cards.items() if results.get(k)==0})
                if not numbers:
                    return header + "\nNo missed checks. Use /learn check to continue."
            start = max(0, page_number(value)-1)*20
            rows = [f"{i}. {topics[i-1]['title']} ({score(i)})" for i in numbers[start:start+20]]
            if start+20 < len(numbers):
                rows.append(f"More with /learn {op} {start//20+2}")
            return header + f"\n{len(topics)} topics · {len(cards)} checks\n" + "\n".join(rows) + "\n/learn topic <number> or /learn check"
        if op in ("topic","check") and (value or op=="topic") and not 0 <= index < len(topics):
            return "Choose a topic number from /learn topics."
        if op == "topic":
            topic = topics[index]
            return (header + "\n" + topic["title"] + "\n" + "\n".join("- "+p for p in topic["points"])
                    + f"\n{score(index+1)}. Explain the main idea in your own words and give an example."
                    + f"\n/learn check {index+1}")
        if op == "answer":
            k = pending.get(who)
            if not value or k not in cards:
                return "Use /learn check first, then /learn answer followed by your answer."
            i, card = cards[k]
            correct = norm(value)==norm(card["answer"])
            results[k] = int(correct)
            pending.pop(who)
            save()
            feedback = "Correct." if correct else "Different wording or answer. Compare with the source."
            return (f"{feedback} Expected {card['answer']}\n{title} · {topics[i-1]['title']}\n"
                    f"{card['evidence']}\n{score(i)}. /learn check for another question or /learn review for missed topics.")
        if op == "check":
            pool = [k for k,(i,_) in cards.items() if not value or i==index+1]
            if not pool:
                return "Add a factual sentence or a Q: and A: pair to this section."
            unseen = [k for k in pool if k not in results]
            missed = [k for k in pool if results.get(k)==0]
            choices = (missed or unseen or pool) if value else (unseen or missed or pool)
            k = next((k for k in choices if k!=state.get("last")), choices[0])
            pending[who] = state["last"] = k
            save()
            i, card = cards[k]
            return f"{header}\nKnowledge check · {topics[i-1]['title']}\n{card['question']}\nUse /learn answer <response>."
        return HELP


def refresh_watched(svc):
    from kaiyou.markdown_import import import_notes
    settings = json.loads(svc.store.kv_get("hub_layout", "{}"))
    if settings.get("Local learners") == "Paused":
        return
    changed = []
    for path, mtime in svc.store.query("SELECT path, (SELECT MAX(mtime) FROM chunks WHERE chunks.path=study.path) FROM study WHERE watching=1"):
        if svc.brain._stop.is_set():
            break
        try:
            file = Path(path)
            if not file.is_symlink() and file.is_file() and file.stat().st_mtime != mtime:
                changed.append(file)
        except OSError:
            continue
        if len(changed) >= 10:
            break
    if changed:
        import_notes(svc, changed)
