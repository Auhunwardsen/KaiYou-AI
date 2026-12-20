"""Headless command line: runs commands without the window, reports failures, keeps the yes rule."""
import json

from kaiyou import cli


def test_runs_commands_and_flags_failures(tmp_path, capsys, monkeypatch):
    monkeypatch.setenv("KAIYOU_HOME", str(tmp_path))
    assert cli.main(["--json", "/help", "/nosuchcommand"]) == 1
    rows = [json.loads(ln) for ln in capsys.readouterr().out.splitlines()]
    assert rows[0]["ok"] and "commands" in rows[0]["output"].lower()
    assert not rows[1]["ok"] and "Unknown command" in rows[1]["output"]


def test_batch_file_and_comments(tmp_path, capsys, monkeypatch):
    monkeypatch.setenv("KAIYOU_HOME", str(tmp_path))
    batch = tmp_path / "batch.txt"
    batch.write_text("# my batch\n/help\n\n/safemode\n", encoding="utf-8")
    assert cli.main(["--file", str(batch)]) == 0
    out = capsys.readouterr().out
    assert "> /help" in out and "> /safemode" in out and "# my batch" not in out


def test_confirm_commands_only_describe(tmp_path, monkeypatch):
    monkeypatch.setenv("KAIYOU_HOME", str(tmp_path))
    res = cli.run(["/safemode on"], home=str(tmp_path))
    assert res[0]["ok"]
    res = cli.run(["/memory export"], home=str(tmp_path))
    assert isinstance(res[0]["output"], str)


def test_usage_errors(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("KAIYOU_HOME", str(tmp_path))
    assert cli.main([]) == 2
    assert cli.main(["--file", str(tmp_path / "missing.txt")]) == 2


def test_malformed_batch_reports_an_input_error(tmp_path, capsys):
    batch = tmp_path / "batch.txt"
    batch.write_bytes(b"/help\n\xff")
    assert cli.main(["--file", str(batch)]) == 2
    error = capsys.readouterr().err
    assert str(batch) in error and "utf-8" in error and "Traceback" not in error


def test_unexpected_chat_error_is_visible_when_streaming(tmp_path, capsys, monkeypatch):
    from kaiyou.service import KaiYouService

    def fail(self, conv, text):
        raise RuntimeError("unavailable")

    monkeypatch.setenv("KAIYOU_HOME", str(tmp_path))
    monkeypatch.setattr(KaiYouService, "chat", fail)
    assert cli.main(["question"]) == 1
    assert "RuntimeError: unavailable" in capsys.readouterr().out
