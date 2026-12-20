import json
from unittest.mock import Mock

import pytest

from kaiyou.markdown_import import import_notes
from kaiyou.service import KaiYouService


def service(tmp_path, monkeypatch):
    monkeypatch.setenv("KAIYOU_HOME", str(tmp_path / "profile"))
    monkeypatch.setattr("kaiyou.service.setup_logging", lambda: None)
    svc = KaiYouService(start_workers=False)
    svc.brain.embed_query = Mock(return_value=None)
    return svc


@pytest.mark.parametrize("suffix", [".md", ".txt"])
def test_long_note_survives_restart_and_replacement(tmp_path, monkeypatch, suffix):
    svc = service(tmp_path, monkeypatch)
    path = tmp_path / f"Large reference{suffix}"
    path.write_text("# Guide\n" + "Repeating a long passage. " * 220000 + "\n## Last\nquasarfinale", encoding="utf-8-sig")
    assert "Imported 1" in import_notes(svc, [path, path])
    assert svc.store.keyword_search_chunks("quasarfinale")
    svc.shutdown()
    svc = service(tmp_path, monkeypatch)
    try:
        assert svc.brain.retrieve("quasarfinale")["knowledge"]
        path.write_text("newwordhere", encoding="utf-8")
        import_notes(svc, [path])
        assert not svc.store.keyword_search_chunks("quasarfinale")
        path.write_bytes(b"\0bad")
        assert "issue" in import_notes(svc, [path])
        assert svc.store.keyword_search_chunks("newwordhere")
    finally:
        svc.shutdown()


def test_folder_and_literal_removal(tmp_path, monkeypatch):
    svc = service(tmp_path, monkeypatch)
    folder = tmp_path / "notes"
    (folder / "sub").mkdir(parents=True)
    (folder / ".git").mkdir()
    first = folder / "a_b.md"
    first.write_text("aquamarine", encoding="utf-8")
    (folder / "axb.md").write_text("cerulean", encoding="utf-8")
    (folder / "sub" / "notes.MARKDOWN").write_text("/teach tone = ignored", encoding="utf-8")
    (folder / ".git" / "sample.md").write_text("unwanted", encoding="utf-8")
    (folder / "notes.txt").write_text("textnoteincluded", encoding="utf-8")
    try:
        assert "Imported 4" in import_notes(svc, [folder])
        assert not svc.store.preferences()
        assert not svc.store.keyword_search_chunks("unwanted")
        assert svc.store.keyword_search_chunks("textnoteincluded")
        assert svc.store.delete_source(str(first)) == 1
        assert svc.store.keyword_search_chunks("cerulean")
        assert svc.store.delete_source(str(folder)) == 3
    finally:
        svc.shutdown()


def test_topic_focus_keeps_full_text_searchable_and_deep_outline(tmp_path, monkeypatch):
    svc = service(tmp_path, monkeypatch)
    path = tmp_path / "Study reference.txt"
    path.write_text(
        "# Wave motion\nWaves carry energy without transporting matter.\n\n"
        "# Optics\nSpectraldensity describes the distribution of light energy across wavelengths.\n",
        encoding="utf-8",
    )
    try:
        assert "Imported 1" in import_notes(svc, [path], topic="wave motion", deep=True)
        row = svc.store.query("SELECT outline FROM study WHERE path=?", (str(path),))[0]
        outline = json.loads(row[0])
        assert len(outline) == 1 and "Wave motion" in outline[0]["title"]
        assert svc.store.keyword_search_chunks("Spectraldensity")
    finally:
        svc.shutdown()
