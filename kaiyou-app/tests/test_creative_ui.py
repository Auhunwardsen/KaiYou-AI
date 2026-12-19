from types import SimpleNamespace

import pytest

from kaiyou import editor, skinstudio, theme


@pytest.mark.parametrize("mode", ["light", "dark"])
@pytest.mark.parametrize("dpi", [96, 120, 144])
def test_studio_scale_and_custom_accent(mode, dpi, monkeypatch):
    monkeypatch.setattr(theme, "active", lambda: theme.palette(mode))
    studio = object.__new__(skinstudio.SkinStudio)
    studio.root = SimpleNamespace(winfo_fpixels=lambda distance: dpi)
    studio.settings = {"ui_scale": 1.2, "accent": "#aaaaaa"}
    studio.ui_font = "Test Sans"

    studio._update_theme()

    assert studio.S(100) == round(120 * dpi / 96)
    assert studio.F(10) == ("Test Sans", 12, "normal")
    assert studio.colors == theme.palette(mode)
    assert studio.settings["accent"] == "#aaaaaa"
    for surface in (studio.colors["BG"], studio.colors["PANEL"], studio.sel_bg):
        assert theme.contrast(studio.acc, surface) >= 4.5
    assert theme.contrast(studio.acc_hi, studio.on_acc) >= 4.5


def test_editor_trim_keys_leave_text_entry_alone():
    ed = object.__new__(editor.QuickEditor)
    fake_entry = object.__new__(editor.tk.Entry)
    calls = []

    assert ed._trim_shortcut(SimpleNamespace(widget=fake_entry), lambda: calls.append("trim")) is None
    assert not calls
    assert ed._trim_shortcut(SimpleNamespace(widget=object()), lambda: calls.append("trim")) == "break"
    assert calls == ["trim"]
