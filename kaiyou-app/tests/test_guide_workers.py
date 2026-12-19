import os
import subprocess
import sys
from pathlib import Path
import threading
from types import SimpleNamespace

import pytest

from kaiyou import brain, polite
from kaiyou.guide_index import FILE_WORKERS, MAX_JOBS, GuideWorkers, _index_lease
from kaiyou.store import Store


@pytest.fixture
def guides(tmp_path, monkeypatch):
    suite = tmp_path / "suite"
    (suite / "kaiyou-app" / "docs").mkdir(parents=True)
    (suite / "fl-companion").mkdir()
    (suite / "docs" / "reference").mkdir(parents=True)
    db_path = tmp_path / "guide-test.db"
    svc = SimpleNamespace(store=Store(str(db_path)), brain=SimpleNamespace(log_activity=lambda *_: None))
    updates = []
    monkeypatch.setattr("kaiyou.guide_index.learn.note", lambda *args, **kwargs: updates.append(kwargs))
    monkeypatch.setattr(polite, "ok_to_work", lambda: (True, "idle"))
    try:
        yield suite, svc, updates
    finally:
        svc.store.close()


def test_indexes_only_changed_guides_and_keeps_index_after_restart(guides, monkeypatch):
    suite, svc, updates = guides
    paths = [suite / "START HERE.md", suite / "kaiyou-app" / "docs" / "MODEL3D.md", suite / "docs" / "reference" / "FL_GUIDE.md"]
    for path in paths:
        path.write_text("KaiYou guide needles", encoding="utf-8")
    (suite / "personal.md").write_text("private scope marker", encoding="utf-8")
    worker = GuideWorkers(suite, svc)
    worker.limit = 15
    worker.cycle()
    assert len(updates) == len(paths)
    assert len(svc.store.keyword_search_chunks("needles")) == len(paths)
    assert not svc.store.keyword_search_chunks("private")
    assert len(worker.reports()) == 3

    old = paths[0].stat()
    paths[0].write_text("updated workflow", encoding="utf-8")
    os.utime(paths[0], ns=(old.st_atime_ns, old.st_mtime_ns + 1_000_000_000))
    worker.cycle()
    assert len(updates) == 4
    assert len(svc.store.keyword_search_chunks("needles")) == 2
    assert svc.store.keyword_search_chunks("workflow")

    svc.store.close()
    svc.store = Store(str(Path(svc.store.path)))
    monkeypatch.setattr(brain, "chunk_text", lambda *_: pytest.fail("Unchanged guide was read again"))
    GuideWorkers(suite, svc).cycle()
    assert len(updates) == 4


def test_pause_waits_for_changed_work_and_respects_polite_policy(guides, monkeypatch):
    suite, svc, updates = guides
    (suite / "START HERE.md").write_text("KaiYou guide", encoding="utf-8")
    worker = GuideWorkers(suite, svc)
    worker.limit = 0
    worker.cycle()
    assert not updates and worker.parallelism == 0
    worker.limit = 1
    monkeypatch.setattr(polite, "ok_to_work", lambda: (False, "FL Studio is open"))
    worker.cycle()
    assert not updates
    monkeypatch.setattr(polite, "ok_to_work", lambda: (True, "idle"))
    worker.cycle()
    assert len(updates) == 1
    with pytest.raises(ValueError):
        worker.limit = 16


def test_jobs_are_real_and_thread_count_is_bounded(guides, monkeypatch):
    suite, svc, updates = guides
    for i in range(MAX_JOBS + 3):
        (suite / "docs" / "reference" / f"GUIDE_{i}.md").write_text(f"guide worker content {i}", encoding="utf-8")
    lock = threading.Lock()
    workers = set()

    def chunk(text):
        with lock:
            workers.add(threading.get_ident())
        return [text]

    monkeypatch.setattr(brain, "chunk_text", chunk)
    worker = GuideWorkers(suite, svc)
    worker.limit = MAX_JOBS
    worker.cycle()
    assert 1 <= len(workers) <= FILE_WORKERS
    assert len(updates) == MAX_JOBS + 3
    assert len({update["kind"] for update in updates}) == len(updates)
    assert len(worker.reports()) == MAX_JOBS


def test_empty_guide_clears_stale_chunks_once(guides):
    suite, svc, updates = guides
    path = suite / "START HERE.md"
    path.write_text("obsolete text", encoding="utf-8")
    worker = GuideWorkers(suite, svc)
    worker.cycle()
    old = path.stat()
    path.write_text("", encoding="utf-8")
    os.utime(path, ns=(old.st_atime_ns, old.st_mtime_ns + 1_000_000_000))
    worker.cycle()
    worker.cycle()
    assert len(updates) == 2 and not svc.store.keyword_search_chunks("obsolete")


def test_another_suite_process_cannot_repeat_active_guide_cycle(guides):
    suite, svc, updates = guides
    (suite / "START HERE.md").write_text("KaiYou guide", encoding="utf-8")
    worker = GuideWorkers(suite, svc)
    with _index_lease(svc.store.path) as acquired:
        assert acquired
        worker.cycle()
        script = "from kaiyou.guide_index import _index_lease; import sys\nwith _index_lease(sys.argv[1]) as acquired: assert not acquired"
        subprocess.run([sys.executable, "-B", "-c", script, svc.store.path], check=True, timeout=15)
    assert not updates
    worker.cycle()
    assert len(updates) == 1


def test_pause_during_read_does_not_commit_and_resume_picks_up(guides, monkeypatch):
    suite, svc, updates = guides
    (suite / "START HERE.md").write_text("KaiYou guide", encoding="utf-8")
    worker = GuideWorkers(suite, svc)
    started, finish = threading.Event(), threading.Event()

    def chunk(text):
        started.set()
        assert finish.wait(5)
        return [text]

    monkeypatch.setattr(brain, "chunk_text", chunk)
    cycle = threading.Thread(target=worker.cycle)
    cycle.start()
    try:
        assert started.wait(5)
        worker.limit = 0
    finally:
        finish.set()
        cycle.join(timeout=5)
    assert not cycle.is_alive()
    assert not updates
    assert not svc.store.keyword_search_chunks("guide")
    worker.limit = 1
    worker.cycle()
    assert len(updates) == 1


@pytest.mark.parametrize("slots", [5, MAX_JOBS])
def test_admitted_jobs_follow_the_slot_setting(guides, monkeypatch, slots):
    suite, svc, updates = guides
    for i in range(MAX_JOBS + 1):
        (suite / "docs" / "reference" / f"GUIDE_{i}.md").write_text(f"guide worker content {i}", encoding="utf-8")
    worker = GuideWorkers(suite, svc)
    worker.limit = slots
    started, finish = threading.Event(), threading.Event()

    def chunk(text):
        started.set()
        assert finish.wait(5)
        return [text]

    monkeypatch.setattr(brain, "chunk_text", chunk)
    cycle = threading.Thread(target=worker.cycle)
    cycle.start()
    try:
        assert started.wait(5)
        reports = worker.reports()
        assert len(reports) == slots
        assert all(state in ("queued", "running") for _, state, _, _ in reports)
        assert sum(state == "running" for _, state, _, _ in reports) <= FILE_WORKERS
    finally:
        finish.set()
        cycle.join(timeout=5)
    assert not cycle.is_alive()
    assert len(updates) == MAX_JOBS + 1


def test_old_plans_are_not_indexed_as_facts(tmp_path):
    from pathlib import Path
    from kaiyou.guide_index import GuideWorkers
    suite = Path(tmp_path).resolve()
    for folder in ("docs", "docs/reference", "docs/history"):
        (suite / folder).mkdir()
        (suite / folder / "X.md").write_text("x", encoding="utf-8")
    worker = GuideWorkers.__new__(GuideWorkers)
    worker.suite = suite
    text = str(worker.plans()).replace("\\\\", "/")
    assert "docs/X.md" in text and "docs/reference/X.md" in text and "docs/history" not in text
