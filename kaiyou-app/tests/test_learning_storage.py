import json
import subprocess
import sys
import time
from contextlib import ExitStack
from pathlib import Path

import pytest

from kaiyou import learn


@pytest.fixture(autouse=True)
def profile(tmp_path, monkeypatch):
    monkeypatch.setenv("KAIYOU_HOME", str(tmp_path))
    yield tmp_path
    learn.close()


def _legacy_file(profile):
    path = profile / "data" / "learn.jsonl"
    path.parent.mkdir()
    event = {"t": time.time(), "a": "export", "e": "start", "ok": True, "preset": "Shorts",
             "path": r"C:\Projects\secret.mp4", "prompt": "private prompt"}
    line = json.dumps(event).encode()
    path.write_bytes(b"malformed\n" + b"\n".join([line, b"null", line, b"\xff", line]) + b"\n")
    return path


def test_import_is_idempotent_and_retains_legacy_source(profile):
    path = _legacy_file(profile)
    original = path.read_bytes()
    assert learn.preferred("export", "preset") == "Shorts"
    learn.note("export", "start", preset="Shorts")
    script = "from kaiyou import learn; assert len(learn.events()) == 4"
    subprocess.run([sys.executable, "-B", "-c", script], check=True, timeout=20)
    assert path.read_bytes() == original
    assert all("path" not in row and "prompt" not in row for row in learn.events())


def test_reset_as_first_operation_clears_legacy(profile):
    path = _legacy_file(profile)
    assert learn.reset() == 3
    assert not path.exists()
    script = "from kaiyou import learn; assert learn.events() == []"
    subprocess.run([sys.executable, "-B", "-c", script], check=True, timeout=20)


def test_empty_profile_can_reset():
    assert learn.events() == []
    assert learn.reset() == 0
    learn.note("fl", "export", kind="Drums")
    assert len(learn.events("fl", "export")) == 1


def test_retention_keeps_exactly_the_latest_rows(monkeypatch):
    monkeypatch.setattr(learn, "MAX_EVENTS", 5)
    for num in range(10):
        learn.note("fl", "export", steps=num)
    assert [row["steps"] for row in learn.events("fl", "export")] == list(range(5, 10))


def test_concurrent_first_writers_and_live_reads():
    script = """from kaiyou import learn
import sys
for i in range(100):
    learn.note("fl", "export", kind=sys.argv[1], steps=i)
"""
    cwd = Path(__file__).resolve().parents[1]
    with ExitStack() as stack:
        children = [
            stack.enter_context(subprocess.Popen([sys.executable, "-B", "-c", script, kind], cwd=cwd))
            for kind in ("Drums", "Melody", "Chords")
        ]
        for child in children:
            assert child.wait(timeout=20) == 0
    assert len(learn.events("fl", "export")) == 300
    subprocess.run([sys.executable, "-B", "-c", 'from kaiyou import learn; learn.note("fl", "edit")'],
                   cwd=cwd, check=True, timeout=20)
    assert len(learn.events("fl", "edit")) == 1
