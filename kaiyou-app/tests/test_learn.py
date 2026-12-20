"""App-wide learning: privacy, preferences, self-fixing (avoid repeat failures), wiring into dispatch/exports."""
import sqlite3
from contextlib import closing

import pytest

from kaiyou import hwenc, learn


@pytest.fixture(autouse=True)
def _fresh(tmp_path, monkeypatch):
    monkeypatch.setenv("KAIYOU_HOME", str(tmp_path))
    yield
    learn.close()


def test_no_paths_or_free_text_are_stored(tmp_path):
    learn.note("export", "start", True, preset="YouTube 1080p", path="C:\\Users\\me\\secret.mp4", prompt="private idea")
    rec = learn.events()[-1]
    assert rec["preset"] == "YouTube 1080p" and "path" not in rec and "prompt" not in rec
    with closing(sqlite3.connect(tmp_path / "data" / "learn.sqlite")) as db:
        assert db.execute("SELECT details FROM learning_events").fetchone()[0] == '{"preset":"YouTube 1080p"}'


def test_preferred_needs_repeat_use_then_wins():
    assert learn.preferred("export", "preset", "X", event="start") == "X"
    for _ in range(2):
        learn.note("export", "start", True, preset="Shorts")
    assert learn.preferred("export", "preset", "X", event="start") == "X"  # only 2 uses
    learn.note("export", "start", True, preset="Shorts")
    learn.note("export", "start", True, preset="Discord")
    assert learn.preferred("export", "preset", "X", event="start") == "Shorts"


def test_avoid_after_repeated_failures_and_recover():
    for _ in range(3):
        learn.note("export", "encode", False, encoder="h264_amf")
    assert learn.avoided("encoder", "h264_amf")
    assert not learn.avoided("encoder", "h264_nvenc")
    learn.note("export", "encode", True, encoder="h264_amf")  # it works again: stop avoiding
    assert not learn.avoided("encoder", "h264_amf")


def test_encoder_choice_skips_a_gpu_that_keeps_failing(monkeypatch):
    monkeypatch.setattr(hwenc, "works", lambda e: e in ("h264_amf", "h264_qsv"))
    monkeypatch.setattr(hwenc, "preference", lambda: "auto")
    assert hwenc.pick("h264")[0] == "h264_amf"
    for _ in range(3):
        learn.note("export", "encode", False, encoder="h264_amf")
    assert hwenc.pick("h264")[0] == "h264_qsv"  # learned to skip AMF
    assert hwenc.pick("h264", "amd")[0] == "h264_amf"  # but never overrides the user's own forced choice


def test_dispatch_records_every_command():
    from kaiyou import commands

    class Ctx:
        plugins = None
    list(commands.dispatch("/learned", Ctx()))
    evs = learn.events("command", "run")
    assert evs and evs[-1]["name"] == "learned" and evs[-1]["ok"]


def test_insights_and_reset():
    for _ in range(3):
        learn.note("create", "image", True, 30.0, profile="mid")
    ins = learn.insights()
    assert any("mid" in i for i in ins) and any("take about 30 s" in i for i in ins)
    out = learn.run("learned", "")["text"]
    assert "What KaiYou has learned" in out
    assert "Cleared" in learn.run("learned", "reset")["text"]
    assert learn.events() == []


def test_trim_keeps_file_bounded(monkeypatch):
    monkeypatch.setattr(learn, "MAX_EVENTS", 50)
    for i in range(6000):
        learn.note("command", "run", True, 0.1, name="x" * 30, kind="builtin")
    assert len(learn.events(days=10 ** 6)) < 6000


def test_preference_changes_a_default_after_enough_uses_and_follows_a_new_habit():
    presets = ["YouTube 1080p", "Shorts", "Discord"]
    pick = lambda: learn.preferred_choice("export", "preset", presets, "YouTube 1080p", event="start")  # noqa: E731
    assert pick() == "YouTube 1080p"                       # nothing learned yet
    for _ in range(2):
        learn.note("export", "start", True, preset="Discord")
    assert pick() == "YouTube 1080p"                       # two uses are not a habit
    learn.note("export", "start", True, preset="Discord")
    assert pick() == "Discord"                             # three are
    for _ in range(3):
        learn.note("export", "start", True, preset="Shorts")
    assert pick() == "Shorts"                              # a newer habit takes over (tie goes to the latest)
    learn.note("export", "start", True, preset="Removed Preset")
    for _ in range(5):
        learn.note("export", "start", True, preset="Removed Preset")
    assert pick() == "YouTube 1080p"                       # a value that no longer exists is never offered


def test_failed_option_is_skipped_by_the_encoder_choice():
    for _ in range(3):
        learn.note("export", "encode", False, encoder="h264_amf")
    assert hwenc is not None and learn.avoided("encoder", "h264_amf")


def test_damaged_learning_database_is_kept_and_replaced(tmp_path):
    learn.note("export", "start", True, preset="A")
    learn.close()
    path = tmp_path / "data" / "learn.sqlite"
    path.write_bytes(b"garbage" * 500)
    learn.note("export", "start", True, preset="B")
    assert [e["preset"] for e in learn.events()] == ["B"]
    assert list((tmp_path / "data").glob("learn.sqlite.corrupt-*"))


def test_learning_database_has_wal_and_a_timeout(tmp_path):
    learn.note("export", "start", True, preset="A")
    db = learn._db()
    assert db.execute("PRAGMA journal_mode").fetchone()[0] == "wal"
    assert db.execute("PRAGMA busy_timeout").fetchone()[0] >= 1000
    assert db.execute("PRAGMA foreign_keys").fetchone()[0] == 1


def test_an_old_learning_database_is_backed_up_before_it_is_upgraded(tmp_path):
    data = tmp_path / "data"
    data.mkdir(parents=True, exist_ok=True)
    path = data / "learn.sqlite"
    with closing(sqlite3.connect(path)) as db:          # a database from before the schema existed
        db.execute("CREATE TABLE old_stuff(x)")
        db.commit()
    learn.note("export", "start", True, preset="A")
    assert list(data.glob("learn.sqlite.pre-migration-v1.bak"))
    assert [e["preset"] for e in learn.events()] == ["A"]
