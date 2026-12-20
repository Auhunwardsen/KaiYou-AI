"""Diagnostic bundle: redaction, the ZIP contents, and the /diagnostics command. Headless, no models."""
import json
import os
import zipfile

import pytest

from kaiyou import diagnostics as D
from kaiyou import learn


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("KAIYOU_HOME", str(tmp_path))
    yield tmp_path
    learn.close()


def test_redact_text_removes_paths_and_secrets():
    out = D.redact_text(r"C:\Users\Austin\Documents\secret.mp4 failed")
    assert "Austin" not in out and "[path]" in out
    assert D.redact_text("token abcdef0123456789abcdef0123456789") == "token [redacted]"
    assert D.redact_text("https://me:hunter2@example.com/x") == "https://[redacted]@example.com/x"
    assert D.redact_text("no secrets here") == "no secrets here"


def test_redact_removes_values_under_secret_keys():
    data = {"api_key": "abc", "password": "p", "cookie": "c", "model": "qwen", "nested": {"token": "t", "x": 1},
            "list": [{"secret": "s", "ok": True}]}
    out = D.redact(data)
    assert out["api_key"] == out["password"] == out["cookie"] == "[redacted]"
    assert out["model"] == "qwen" and out["nested"] == {"token": "[redacted]", "x": 1}
    assert out["list"] == [{"secret": "[redacted]", "ok": True}]


def test_bundle_is_a_zip_with_the_expected_files(home):
    learn.note("export", "start", True, seconds=1.5, preset="YouTube 1080p")
    learn.note("export", "finish", False, seconds=2.0, reason="encoder")
    path = D.write_bundle()
    assert os.path.exists(path) and path.endswith(".zip")
    with zipfile.ZipFile(path) as z:
        names = set(z.namelist())
        assert {"report.json", "hardware.md", "log.txt"} <= names
        report = json.loads(z.read("report.json").decode("utf-8"))
    assert report["app"]["name"] == "KaiYou" and report["app"]["python"]
    assert "hardware" in report and "timings" in report and "errors" in report
    assert any(r.get("e") == "finish" for r in report["errors"] if isinstance(r, dict))
    blob = json.dumps(report)
    assert "Users\\\\Austin" not in blob and "C:\\\\Users" not in blob


def test_the_bundle_never_contains_a_secret_or_the_home_path(home):
    cfg_dir = home / "data"
    cfg_dir.mkdir(parents=True, exist_ok=True)
    (cfg_dir / "config.json").write_text(json.dumps({"name": "KaiYou", "user_name": "Austin", "api_key": "sk-live-1234567890abcdef1234567890abcdef"}), encoding="utf-8")
    (cfg_dir / "kaiyou.log").write_text("error at C:\\Users\\Austin\\thing.py token=abcdef1234567890abcdef1234567890\n", encoding="utf-8")
    path = D.write_bundle()
    with zipfile.ZipFile(path) as z:
        blob = z.read("report.json").decode("utf-8") + z.read("log.txt").decode("utf-8")
    assert "sk-live-1234567890abcdef1234567890abcdef" not in blob
    assert "Austin" not in blob


def test_collect_works_when_a_source_fails(home, monkeypatch):
    from kaiyou import hwprofile
    monkeypatch.setattr(hwprofile, "detect", lambda: (_ for _ in ()).throw(RuntimeError("no gpu")))
    report = D.collect()
    assert "error" in report["hardware"] and report["app"]["name"] == "KaiYou"


def test_command_reports_the_path(home):
    out = D.run("")
    assert "Wrote the diagnostic bundle" in out["text"] and out["needs_confirm"] is False
    assert os.path.exists(out["text"].split("`")[1])


def test_a_folder_can_be_given(home, tmp_path):
    other = tmp_path / "elsewhere"
    out = D.run(str(other))
    assert str(other) in out["text"] and list(other.glob("kaiyou-diagnostics-*.zip"))
