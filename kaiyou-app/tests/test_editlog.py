"""Edit journal: append, replay, crash recovery with a bad entry, compaction, Editor session restore."""
import json
import os
import time

import pytest

from kaiyou import editlog

PIL = pytest.importorskip("PIL")
from kaiyou import skins as sk  # noqa: E402


@pytest.fixture()
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("KAIYOU_HOME", str(tmp_path))
    return tmp_path


def _project(home, layers=2):
    doc = sk.new_doc("jtest", 1024)
    for i in range(layers):
        doc["layers"].insert(0, sk.new_layer("pattern", params={"seed": i + 1}))
    folder = sk.save_project(doc)
    return doc, folder


def test_journal_append_read_and_torn_line(tmp_path):
    p = str(tmp_path / "j.jsonl")
    j = editlog.Journal(p, sync_s=0)
    for i in range(5):
        j.append("set", k="a", v=i)
    j.close()
    with open(p, "a", encoding="utf-8") as f:
        f.write('{"n": 6, "op": "set", "k": "a", "v"')  # torn last line from a crash mid-write
    h, entries, bad = editlog.read_journal(p)
    assert h and h["h"] == 1 and [e["n"] for e in entries] == [1, 2, 3, 4, 5] and bad == 1
    j2 = editlog.Journal(p, sync_s=0)  # reopening continues the numbering
    assert j2.append("set", k="a", v=9) == 6
    j2.close()


def test_append_is_cheap_and_fsync_runs_on_a_timer(tmp_path):
    j = editlog.Journal(str(tmp_path / "j.jsonl"), sync_s=0.05)
    t = time.perf_counter()
    for i in range(1000):
        j.append("set", k="x", v=i)
    per = (time.perf_counter() - t) / 1000
    assert per < 0.001, per  # well under a millisecond per edit
    time.sleep(0.2)
    assert j._dirty is False  # the background thread synced it
    j.close()


def test_doc_tracker_diff_and_replay_roundtrip(home):
    doc, _f = _project(home, 3)
    tr = sk.DocTracker(doc)
    steps = []
    base = json.loads(json.dumps(doc))
    doc["layers"][0]["opacity"] = 0.4
    steps += tr.diff(doc)
    doc["layers"].insert(1, sk.new_layer("gradient"))
    steps += tr.diff(doc)
    doc["layers"].reverse()
    steps += tr.diff(doc)
    del doc["layers"][0]
    doc["style"] = "gunsmith"
    doc["size"] = 2048
    steps += tr.diff(doc)
    assert tr.diff(doc) == []  # nothing changed since
    for i, c in enumerate(steps):
        c["n"] = i + 1
    out, applied, skipped = sk.replay_journal(base, steps)
    assert not skipped and applied == len(steps)
    assert out == doc


def test_replay_skips_bad_entry_and_continues(home):
    doc, _f = _project(home, 2)
    lid = doc["layers"][0]["id"]
    entries = [
        {"n": 1, "op": "layer", "id": lid, "at": 0, "v": dict(doc["layers"][0], opacity=0.25)},
        {"n": 2, "op": "order", "ids": ["nope", "missing"]},          # raises ValueError
        {"n": 3, "op": "layer", "id": "Lx", "at": 0, "v": "not a layer"},  # raises ValueError
        {"n": 4, "op": "frobnicate"},                                   # unknown command
        {"n": 5, "op": "top", "k": "style", "v": "patina"},
    ]
    out, applied, skipped = sk.replay_journal(doc, entries)
    assert applied == 2 and [s["n"] for s in skipped] == [2, 3, 4]
    assert out["layers"][0]["opacity"] == 0.25 and out["style"] == "patina"
    assert "step 2" in sk.describe_skipped(skipped)
    assert doc["layers"][0]["opacity"] != 0.25  # the snapshot object is untouched


def test_crash_recovery_replays_unsaved_edits(home):
    doc, folder = _project(home, 2)
    pj = sk.ProjectJournal(folder, doc, sync_s=0)
    pj.saved(doc)  # fresh snapshot, journal compacted
    time.sleep(0.02)
    doc["layers"][0]["opacity"] = 0.5
    doc["layers"].insert(0, sk.new_layer("text"))
    assert pj.record(doc) == 2
    pj.j._f.flush()
    # simulate a crash: no close(), no save; the next session opens the folder
    rec = sk.recover_project(folder)
    assert rec is not None
    new, info = rec
    assert info["found"] == 2 and info["applied"] == 2 and not info["skipped"]
    assert new["layers"][0]["type"] == "text" and new["layers"][1]["opacity"] == 0.5
    on_disk, _ = sk.load_project(folder)
    assert len(on_disk["layers"]) == 3  # the snapshot itself was never touched by recovery
    pj.close()


def test_compaction_after_save_means_nothing_to_recover(home):
    doc, folder = _project(home, 2)
    pj = sk.ProjectJournal(folder, doc, sync_s=0)
    doc["layers"][0]["opacity"] = 0.1
    pj.record(doc)
    assert sk.recover_project(folder) is not None
    time.sleep(0.02)
    sk.save_project(doc, folder)
    pj.saved(doc)
    _h, entries, _b = editlog.read_journal(sk.journal_path(folder))
    assert entries == [] and sk.recover_project(folder) is None
    pj.close()


def test_entries_older_than_snapshot_are_ignored(home):
    # crash between "snapshot written" and "journal compacted": those lines are already in the snapshot
    doc, folder = _project(home, 1)
    pj = sk.ProjectJournal(folder, doc, sync_s=0)
    doc["layers"][0]["opacity"] = 0.3
    pj.record(doc)
    pj.j._f.flush()
    time.sleep(0.1)
    sk.save_project(doc, folder)  # snapshot is newer than the journal lines; compaction never ran
    assert sk.recover_project(folder) is None
    pj.close()


def test_recover_survives_garbage_lines(home):
    doc, folder = _project(home, 1)
    pj = sk.ProjectJournal(folder, doc, sync_s=0)
    pj.saved(doc)
    time.sleep(0.02)
    doc["style"] = "patina"
    pj.record(doc)
    pj.close()
    with open(sk.journal_path(folder), "a", encoding="utf-8") as f:
        f.write("\x00\x00garbage\n[1,2]\n")
    new, info = sk.recover_project(folder)
    assert new["style"] == "patina" and info["bad_lines"] == 2


# ------------------------------------------------------------------ Editor session
def _media(home):
    p = home / "clip.mp4"
    p.write_bytes(b"x" * 2048)
    return str(p)


def test_editor_session_restore_after_crash(home):
    src = _media(home)
    s = editlog.EditorSession(src, sync_s=0)
    assert s.set("t_in", 2.5) and s.set("t_out", 10.0) and not s.set("t_out", 10.0)  # unchanged = no line
    s.set("exact", False)
    s.set("export", {"preset": "Discord (free, 20 MB)", "size": "19", "loud": True, "junk": object()})
    s.close()  # crash: the file stays
    state, info = editlog.restore_editor(src)
    assert state["t_in"] == 2.5 and state["t_out"] == 10.0 and state["exact"] is False
    assert state["export"]["preset"].startswith("Discord") and "junk" not in state["export"]
    assert info["applied"] == 4 and not info["skipped"]
    s2 = editlog.EditorSession(src, sync_s=0)
    s2.finish()  # clean close removes it
    assert editlog.restore_editor(src) is None


def test_editor_restore_skips_bad_entries_and_ignores_changed_file(home):
    src = _media(home)
    s = editlog.EditorSession(src, sync_s=0)
    s.set("t_in", 1.0)
    s.j.append("set", k="t_out", v="not a number")
    s.j.append("set", k="wat", v=1)
    s.j.append("rm", k="t_in")
    s.set("pos", 3.0)
    s.close()
    state, info = editlog.restore_editor(src)
    assert state == {"t_in": 1.0, "pos": 3.0} and len(info["skipped"]) == 3
    with open(src, "ab") as f:  # the media file changed since: do not apply old trim points to it
        f.write(b"more")
    assert editlog.restore_editor(src) is None


def test_editor_state_clamped_to_duration():
    st = editlog.clamp_state({"t_in": 50.0, "t_out": 90.0, "pos": 99.0}, 40.0)
    assert st["t_out"] == 40.0 and st["t_in"] < st["t_out"] and st["pos"] == 40.0


def test_editor_session_squash_bounds_file(home):
    src = _media(home)
    s = editlog.EditorSession(src, sync_s=0)
    for i in range(500):
        s.set("pos", float(i))
    s.close()
    _h, entries, _b = editlog.read_journal(editlog.session_path(src))
    assert len(entries) < 250
    state, _ = editlog.restore_editor(src)
    assert state["pos"] == 499.0
