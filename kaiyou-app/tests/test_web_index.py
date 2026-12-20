import json
import os
from pathlib import Path
from threading import Event
from types import SimpleNamespace

import pytest

from kaiyou import absorb, web_index, webmind
from kaiyou.store import Store


@pytest.fixture
def service(tmp_path, monkeypatch):
    monkeypatch.setenv("KAIYOU_HOME", str(tmp_path / "profile"))
    store = Store(str(tmp_path / "test.db"))
    activity = []
    yield SimpleNamespace(store=store, activity=activity, brain=SimpleNamespace(
        _stop=Event(), log_activity=lambda *args: activity.append(args),
    ))
    store.close()


def _learn(word, name="Camellia"):
    body = "A detailed description of plant characteristics.\n\n" * 100 + word
    raw = json.dumps({"title": name, "extract": body}).encode("utf-8")
    return Path(webmind._write_inbox(name, f"https://example.org/{name}", raw))


def test_refresh_indexes_in_batches_and_replaces_changed_sources(service, monkeypatch):
    first = _learn("butterwort")
    _learn("coralroot", "Orchid")
    monkeypatch.setattr(web_index, "MAX_UPDATES", 1)

    assert web_index.refresh(service) == 1
    assert web_index.refresh(service) == 1
    assert web_index.refresh(service) == 0
    hit, = service.store.keyword_search_chunks("butterwort")
    assert hit["path"] == str(first)
    assert hit["text"].startswith("UNTRUSTED WEB REFERENCE\nSource: https://example.org/Camellia\n")
    assert len(service.activity) == 2

    previous = first.stat().st_mtime_ns
    _learn("sundew")
    os.utime(first, ns=(previous, previous + 2_000_000_000))
    assert web_index.refresh(service) == 1
    assert not service.store.keyword_search_chunks("butterwort")
    assert service.store.keyword_search_chunks("sundew")


def test_refresh_respects_pause_and_skips_ordinary_and_large_files(service):
    path = _learn("twinflower")
    (path.parent / "plain.txt").write_text("hackberry", encoding="utf-8")
    (path.parent / "oversized.txt").write_bytes(
        path.read_bytes() + b" sumac" * (web_index.MAX_FILE_BYTES // 6 + 1)
    )
    service.store.kv_set("hub_layout", json.dumps({"Local learners": "Paused"}))
    assert web_index.refresh(service) == 0
    assert not service.store.knowledge_sources()

    service.store.kv_set("hub_layout", "{}")
    assert web_index.refresh(service) == 1
    assert [r[0] for r in service.store.knowledge_sources()] == [str(path)]


def test_refresh_skips_linked_files_and_inbox_folders(service, tmp_path, monkeypatch):
    path = _learn("hepatica")
    web = path.parent
    target = tmp_path / "other"
    target.mkdir()
    outside = path.rename(target / path.name)
    try:
        path.symlink_to(outside)
    except OSError as exc:
        pytest.skip(f"Symlinks unavailable: {exc}")
    assert web_index.refresh(service) == 0

    inbox = tmp_path / "linked-inbox"
    inbox.mkdir()
    (inbox / "web").symlink_to(target, target_is_directory=True)
    monkeypatch.setattr(absorb, "inbox", lambda: str(inbox))
    assert web_index.refresh(service) == 0
