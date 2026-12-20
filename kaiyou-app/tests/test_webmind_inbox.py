import json
from pathlib import Path

from kaiyou import webmind


def test_web_inbox_keeps_longer_text_and_distinguishes_same_title_urls(tmp_path, monkeypatch):
    monkeypatch.setenv("KAIYOU_HOME", str(tmp_path / "profile"))
    body = "A structured paragraph about wave motion.\n\n" * 1800
    raw = json.dumps({"title": "Shared title", "extract": body}).encode("utf-8")

    first = Path(webmind._write_inbox("Shared title", "https://example.org/first", raw))
    second = Path(webmind._write_inbox("Shared title", "https://example.org/second", raw))

    assert first != second
    assert first.is_file() and second.is_file()
    assert len(first.read_text(encoding="utf-8")) > 20_000
    assert "\n\n" in first.read_text(encoding="utf-8")
