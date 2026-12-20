"""Import user-selected Markdown as profile-local knowledge, never commands."""
import os
import hashlib
import re
import stat
from pathlib import Path

from kaiyou import brain

EXTENSIONS = {".md", ".markdown", ".txt"}
LIMIT = 32 * 1024 * 1024


def is_link(path):
    metadata = path.lstat()
    return stat.S_ISLNK(metadata.st_mode) or bool(getattr(metadata, "st_file_attributes", 0) & 0x400)


def candidates(selection):
    for name in selection:
        root = Path(name).absolute()
        if is_link(root):
            raise ValueError(f"Select the original file or folder instead of the link {root.name}")
        if not root.is_dir():
            yield root
            continue
        def report_error(error):
            raise error
        for folder, dirs, files in os.walk(root, onerror=report_error):
            dirs[:] = sorted(d for d in dirs if not d.startswith(".") and d.lower() not in brain.SKIP_DIRS
                             and not is_link(Path(folder)/d))
            for file in sorted(files):
                path = Path(folder)/file
                if not file.startswith(".") and path.suffix.lower() in EXTENSIONS and not is_link(path):
                    yield path


def read_passages(path, with_outline=False, deep=False):
    """Use bounded windows so the standard per-call chunk cap cannot drop late sections."""
    if path.suffix.lower() not in EXTENSIONS or is_link(path) or not path.is_file():
        raise ValueError("Choose a regular .md, .markdown or .txt file")
    before = path.stat()
    if before.st_size > LIMIT:
        raise ValueError("Over 32 MiB. Split this file into smaller notes")
    with path.open("rb") as source:
        data = source.read(LIMIT + 1)
    if len(data) > LIMIT or b"\x00" in data:
        raise ValueError("Expected UTF-8 text up to 32 MiB")
    text = data.decode("utf-8-sig")
    after = path.stat()
    if (before.st_mtime_ns, before.st_ino, before.st_size) != (after.st_mtime_ns, after.st_ino, after.st_size):
        raise ValueError("File changed during import. Try again")
    result = []
    window = 512 * 1024
    for start in range(0, len(text), window):
        result.extend(brain.chunk_text(text[max(0, start-brain.CHUNK_OVERLAP):start+window]))
    if with_outline:
        from kaiyou.study_outline import topics
        return result, after.st_mtime, (hashlib.sha256(data).hexdigest(), topics(text, path.stem, deep=deep))
    return result, after.st_mtime


def _focus_outline(outline, query):
    terms = re.findall(r"[^\W_]+", query.casefold(), flags=re.UNICODE)
    if not terms:
        return outline, False
    selected = []
    for topic in outline:
        evidence = " ".join((topic.get("title", ""), *topic.get("points", []),
                             *(card.get("evidence", "") for card in topic.get("cards", [])))).casefold()
        if all(term in evidence for term in terms):
            selected.append(topic)
    return (selected, False) if selected else (outline, True)


def import_notes(svc, paths, topic=None, deep=False):
    seen, problems = set(), []
    imported = passages = 0
    with svc.brain._ingest_lock:
        try:
            for path in candidates(paths):
                if svc.brain._stop.is_set():
                    problems.append("Stopped before all files were processed.")
                    break
                if path in seen:
                    continue
                if len(seen) >= brain.MAX_FILES:
                    problems.append("Reached 5,000 files. Select smaller folders for the rest.")
                    break
                seen.add(path)
                try:
                    chunks, mtime, study = read_passages(path, with_outline=True, deep=deep)
                    if not chunks:
                        problems.append(f"{path.name} is empty. Previous entries kept.")
                        continue
                    digest, outline = study
                    if topic:
                        outline, unmatched = _focus_outline(outline, topic)
                        if unmatched:
                            problems.append(f"{path.name}: no heading or passage matched topic '{topic}'; all topics kept.")
                        study = (digest, outline)
                    svc.store.replace_file_chunks(str(path), mtime, chunks, study=study)
                    imported += 1
                    passages += len(chunks)
                except (OSError, ValueError) as exc:
                    problems.append(f"{path.name} - {exc}")
        except (OSError, ValueError) as exc:
            problems.append(str(exc))
    message = f"Imported {imported} note file(s) and {passages:,} passages."
    svc.brain.log_activity("Reference files", message)
    if not seen and not problems:
        return "No Markdown or text files found. Choose .md, .markdown or .txt files."
    if problems:
        message += f"\n{len(problems)} issue(s)\n" + "\n".join(problems[:8])
    if imported:
        message += ("\nThese passages are now in this profile's retrieval index for chat and `/research local`."
                    " Use `/learn books` to browse topics and checks; reimport after editing the source file.")
    return message
