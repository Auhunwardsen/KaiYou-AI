"""Exercise the KaiYou command bridge against the bundled FL Companion."""
import random

import pytest

from kaiyou import music


@pytest.mark.parametrize("name,count", [("chords", 1), ("melody", 2), ("drums", 1)])
def test_repeated_midi_exports_preserve_previous_files(tmp_path, monkeypatch, name, count):
    exports = tmp_path / "Exports"
    monkeypatch.setattr(music, "EXPORT_DIR", str(exports))
    monkeypatch.setattr(music, "SETTINGS", str(tmp_path / "settings.json"))
    state = random.getstate()
    try:
        random.seed(42)
        first = music.run(name)
        originals = set(exports.glob("*.mid"))
        assert len(originals) == count, first["text"]
        for path in originals:
            assert path.read_bytes().startswith(b"MThd")
            path.write_bytes(b"user edits")
        random.seed(42)
        second = music.run(name)
    finally:
        random.setstate(state)
    assert all(path.read_bytes() == b"user edits" for path in originals)
    new = set(exports.glob("*.mid")) - originals
    assert len(new) == count, second["text"]
    for path in new:
        assert str(path) in second["text"] and path.read_bytes().startswith(b"MThd")
