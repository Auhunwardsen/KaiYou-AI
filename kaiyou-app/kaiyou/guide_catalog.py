"""Selection policy shared by the automatic index and explicit Blackhole seeding."""

import json
from pathlib import PurePosixPath


def _unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate catalog key")
        result[key] = value
    return result


def _allowed(name, *, legacy=False):
    if not isinstance(name, str) or "\\" in name or ":" in name or "\0" in name:
        return False
    path = PurePosixPath(name)
    if path.as_posix() != name or path.suffix != ".md" or path.name.startswith("."):
        return False
    if name in ("START HERE.md", "kaiyou-app/README.md", "fl-companion/README.md"):
        return True
    folders = ("kaiyou-app/docs", "docs", "docs/reference") if legacy else ("kaiyou-app/docs", "docs/user")
    return path.parent.as_posix() in folders


def load_catalog(suite):
    """Return guide groups and old suite paths, or None when policy is unavailable."""
    catalog = suite / "docs" / "catalog.json"
    try:
        if catalog.resolve() != catalog or catalog.stat().st_size > 1024 * 1024:
            return None
        data = json.loads(catalog.read_text(encoding="utf-8"), object_pairs_hook=_unique)
        if not isinstance(data, dict) or not isinstance(data.get("documents"), dict):
            return None
        legacy = data.get("legacy_guides", [])
        if not isinstance(legacy, list) or not all(_allowed(p, legacy=True) for p in legacy):
            return None
        groups = {}
        for name, entry in data["documents"].items():
            if not isinstance(entry, dict):
                return None
            domain = entry.get("index")
            if (entry.get("status") != "current" or entry.get("category") not in ("user", "application")
                    or not isinstance(domain, str) or not domain.strip() or not _allowed(name)):
                continue
            path = suite / name
            if path.resolve() == path and path.is_file():
                groups.setdefault(domain, []).append(path)
        return groups, set(legacy)
    except (ValueError, OSError, RuntimeError):
        return None


def reconcile(store, suite, groups, legacy):
    """Retire exact suite-owned paths once. Leave attachments and study imports alone."""
    key = "suite-guide-index:" + str(suite)
    current = {path.relative_to(suite).as_posix() for paths in groups.values() for path in paths}
    value = json.dumps([sorted(current), sorted(legacy)])
    saved = store.kv_get(key)
    if saved == value:
        return
    previous, migrated = json.loads(saved) if saved else ([], [])
    obsolete = {name for name in previous if _allowed(name)} | (legacy - set(migrated))
    for name in obsolete - current:
        path = suite / name
        if path.resolve() != path or store.file_mtime(str(path)) is None:
            continue
        with store.lock:
            if store.query("SELECT path FROM study WHERE path=? UNION SELECT path FROM chat_sources WHERE path=?",
                           (str(path), str(path))):
                continue
            store.replace_file_chunks(str(path), 0, [])
    store.kv_set(key, value)
