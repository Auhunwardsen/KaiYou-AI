import json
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


def catalog(suite, *paths, legacy=()):
    docs = {p: {"status": "current", "category": "user", "index": "Suite guides"} for p in paths}
    (suite / "docs/catalog.json").write_text(json.dumps({"documents": docs, "legacy_guides": legacy}), encoding="utf8")


@pytest.fixture
def guides(tmp_path, monkeypatch):
    suite = tmp_path / "suite"
    (suite / "kaiyou-app" / "docs").mkdir(parents=True)
    (suite / "fl-companion").mkdir()
    (suite / "docs" / "reference").mkdir(parents=True)
    (suite / "docs/user").mkdir()
    catalog(suite, "START HERE.md", "kaiyou-app/docs/MODEL3D.md", "docs/user/FL_GUIDE.md",
            *(f"docs/user/GUIDE_{i}.md" for i in range(MAX_JOBS + 3)))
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
    paths = [suite / "START HERE.md", suite / "kaiyou-app" / "docs" / "MODEL3D.md", suite / "docs" / "user" / "FL_GUIDE.md"]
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
        (suite / "docs" / "user" / f"GUIDE_{i}.md").write_text(f"guide worker content {i}", encoding="utf-8")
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
        (suite / "docs" / "user" / f"GUIDE_{i}.md").write_text(f"guide worker content {i}", encoding="utf-8")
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


def test_workers_and_blackhole_share_current_only_selection(guides, monkeypatch):
    from kaiyou import seed_guides
    suite, svc, _ = guides
    guide = suite / "START HERE.md"
    guide.write_text("current text", encoding="utf8")
    entries = {"START HERE.md": {"status": "current", "category": "user", "index": "Suite guides"}}
    for tag in ("approved", "proposed", "experimental", "historical", "deprecated", "generated", "unknown"):
        path = f"docs/user/{tag}.md"
        (suite / path).write_text("excluded", encoding="utf8")
        entries[path] = dict(entries["START HERE.md"], status=tag)
    entries["docs/user/research.md"] = dict(entries["START HERE.md"], category="research")
    entries["docs/user/unsigned.md"] = {"status": "current", "category": "user"}
    for name in ("research", "unsigned", "unlisted"):
        (suite / f"docs/user/{name}.md").write_text("excluded", encoding="utf8")
    outside = suite.parent / "secret.md"
    outside.write_text("excluded", encoding="utf8")
    for unsafe in ("../secret.md", str(outside), "docs/user/../../../secret.md"):
        entries[unsafe] = entries["START HERE.md"]
    (suite / "docs/catalog.json").write_text(json.dumps({"documents": entries}), encoding="utf8")
    GuideWorkers(suite, svc).cycle()
    assert svc.store.keyword_search_chunks("current")
    assert not svc.store.keyword_search_chunks("excluded")
    seeded = []
    monkeypatch.setattr(seed_guides, "__file__", str(suite / "kaiyou-app/kaiyou/seed_guides.py"))
    monkeypatch.setattr(seed_guides.absorb, "root", lambda: suite / "memory")
    monkeypatch.setattr(seed_guides.absorb, "_memory",
                        lambda: SimpleNamespace(absorb=seeded.append, close=lambda: None))
    seed_guides.main()
    assert seeded == [guide]


def test_retire_exact_sources_once_preserving_manual_imports(guides):
    suite, svc, _ = guides
    old = "docs/reference/OLD.md"
    note = "docs/reference/STUDY.md"
    guide = suite / "START HERE.md"
    guide.write_text("activeguide", encoding="utf8")
    svc.store.replace_file_chunks(str(suite / old), 1, ["legacyguide"])
    svc.store.replace_file_chunks(str(suite / note), 1, ["studytext"], study=("digest", {}))
    svc.store.replace_file_chunks(str(suite / "personal.md"), 1, ["privatefile"])
    catalog(suite, "START HERE.md", legacy=[old, note])
    worker = GuideWorkers(suite, svc)
    worker.cycle()
    assert svc.store.keyword_search_chunks("activeguide")
    assert not svc.store.keyword_search_chunks("legacyguide")
    svc.store.replace_file_chunks(str(suite / old), 2, ["manualimport"])
    catalog(suite, legacy=[old, note])
    worker.cycle()
    assert not svc.store.keyword_search_chunks("activeguide")
    for term in ("manualimport", "privatefile", "studytext"):
        assert svc.store.keyword_search_chunks(term)


def test_bad_catalog_does_not_discard_previous_chunks(guides):
    suite, svc, _ = guides
    (suite / "START HERE.md").write_text("existing", encoding="utf8")
    worker = GuideWorkers(suite, svc)
    worker.cycle()
    for invalid in ("{", "{}", '{"documents": {}, "documents": {}}'):
        (suite / "docs/catalog.json").write_text(invalid, encoding="utf8")
        worker.cycle()
        assert not worker.plans()
        assert svc.store.keyword_search_chunks("existing")


def test_symlinked_guide_is_not_read(guides):
    suite, svc, _ = guides
    target = suite.parent / "personal.md"
    target.write_text("private", encoding="utf8")
    try:
        (suite / "START HERE.md").symlink_to(target)
    except OSError:
        pytest.skip("symlinks unavailable")
    assert not GuideWorkers(suite, svc).plans()


def test_repository_checkpoint_is_searchable_without_handoff(guides):
    suite, svc, updates = guides
    root = Path(__file__).resolve().parents[2]
    guide = "kaiyou-app/docs/KAIYOU_SELF.md"
    for name in ("docs/catalog.json", guide):
        (suite / name).write_bytes((root / name).read_bytes())
    (suite / ".audit").mkdir()
    (suite / ".audit/agent-handoff.md").write_text("handoffprivatemarker", encoding="utf8")
    worker = GuideWorkers(suite, svc)
    worker.cycle()
    assert len(updates) == 1
    checkpoint = json.loads((root / "task_ledger.json").read_text(encoding="utf8"))["checkpoint"]
    hits = svc.store.keyword_search_chunks("checkpoint")
    assert any(f"checkpoint {checkpoint}" in str(hit) for hit in hits)
    assert not svc.store.keyword_search_chunks("handoffprivatemarker")
