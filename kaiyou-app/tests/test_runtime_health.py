"""Local, offline checks for the native dashboard's runtime."""
import json
import os
from unittest.mock import Mock

from kaiyou import center, config, service
from dev.report import report


def test_broken_reports_do_not_hide_other_workers(tmp_path, monkeypatch):
    monkeypatch.setenv("KAIYOU_HOME", str(tmp_path))
    report("working", "running", "Two\n lines")
    folder = tmp_path / "data" / "workers"
    data = json.dumps(dict(state="running", task="Task"))
    bad = ["[" * 4000 + "]" * 4000, data + " " * 8192,
           data.replace("Task", r"\ud800"), data.replace("Task", r"\u0000")]
    for i, value in enumerate(bad):
        (folder / f"bad{i}.json").write_text(value, encoding="utf-8")
    if hasattr(os, "mkfifo"):
        os.mkfifo(folder / "pipe.json")
    rows = center.reports()
    assert rows[-1][:3] == ("working", "running", "Two lines")
    assert len(rows) == 1 + len(bad) + int(hasattr(os, "mkfifo"))
    assert all(row[1] == "invalid" for row in rows[:-1])


def test_heartbeat_boundary_and_recovery(tmp_path, monkeypatch):
    monkeypatch.setenv("KAIYOU_HOME", str(tmp_path))
    report("qa", "running", "Testing")
    path = tmp_path / "data" / "workers" / "qa.json"
    monkeypatch.setattr(center, "time", Mock(time=lambda: path.stat().st_mtime + 120))
    assert center.reports() == [("qa", "stale", "Testing", 120)]
    report("qa", "done", "Finished")
    assert center.reports() == [("qa", "done", "Finished", 120)]


def test_web_learning_requires_opt_in(tmp_path, monkeypatch):
    monkeypatch.setenv("KAIYOU_HOME", str(tmp_path))
    cfg = config.Config()
    assert cfg.get("web_learning") is False
    cfg.set("web_learning", True)
    assert config.Config().get("web_learning") is True
    cfg.set("web_learning", False)
    assert config.Config().get("web_learning") is False


def test_chat_cleanup_and_shutdown(tmp_path, monkeypatch):
    monkeypatch.setenv("KAIYOU_HOME", str(tmp_path))
    svc = service.KaiYouService(start_workers=False)
    monkeypatch.setattr(svc.llm, "is_up", lambda **kwargs: False)

    def broken_stream(*args):
        try:
            yield "Partial response"
        finally:
            raise RuntimeError("cleanup failed")

    monkeypatch.setattr(service.commands, "dispatch", broken_stream)
    try:
        stream = svc.chat(None, "/help")
        assert next(stream)["type"] == "meta"
        assert next(stream)["type"] == "token"
        stream.close()
        assert not svc._active
    finally:
        svc.shutdown()
    svc.shutdown()
    assert list(svc.chat(None, "/new")) == [{"type": "error", "text": "KaiYou is shutting down."}]
