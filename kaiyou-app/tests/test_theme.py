"""Theme colours, contrast and system-theme detection. Pure logic, no window is opened."""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from kaiyou import theme  # noqa: E402

SURFACES = ("BG", "PANEL", "PANEL2", "HOVER")


def _pairs(pal):
    """(foreground, background) role pairs where text is drawn in the main window."""
    out = [(fg, bg) for fg in ("TEXT", "SOFT", "MUTED", "GOOD", "BAD", "LINK", "ACCENT", "ACCENT_HI")
           for bg in SURFACES if not (fg == "ACCENT_HI" and bg == "HOVER")]
    out += [("MUTED", "CODEHDR"), ("CODE_FG", "CODEBG"), ("IC_FG", "ICBG"), ("TEXT", "ACCENT_BG"),
            ("ACCENT_HI", "ACCENT_BG"), ("ACCENT", "ACCENT_BG"), ("SOFT", "CODEBG"), ("TEXT", "CODEBG"),
            ("ON_ACCENT", "ACCENT"), ("ON_ACCENT", "ACCENT_HI"), ("LITE_FG", "ACCENT"),
            ("DANGER_FG", "DANGER_BG"), ("DANGER_FG", "DANGER_HI"), ("BAD", "CODEBG")]
    return out


def test_contrast_math():
    assert abs(theme.contrast("#000000", "#ffffff") - 21.0) < 1e-6
    assert abs(theme.contrast("#777777", "#777777") - 1.0) < 1e-6
    assert theme.contrast("#767676", "#ffffff") > 4.5 > theme.contrast("#777777", "#ffffff")


def test_light_theme_text_contrast_at_least_4_5():
    bad = []
    for accent in theme.ACCENTS:
        pal = theme.palette("light", accent)
        for fg, bg in _pairs(pal):
            ratio = theme.contrast(pal[fg], pal[bg])
            if ratio < 4.5:
                bad.append((accent, fg, bg, round(ratio, 2)))
    assert not bad, bad


def test_dark_theme_text_contrast_unchanged_colours():
    # the dark palette is the original look, value for value
    pal = theme.palette("dark", "Orange")
    assert (pal["BG"], pal["PANEL"], pal["PANEL2"], pal["HOVER"], pal["BORDER"]) == (
        "#111215", "#1b1c20", "#15161a", "#27292f", "#34363d")
    assert (pal["TEXT"], pal["SOFT"], pal["MUTED"]) == ("#f4f3f5", "#d6d6dc", "#a1a3af")
    assert (pal["ACCENT"], pal["ACCENT_HI"], pal["ACCENT_BG"], pal["ON_ACCENT"]) == (
        "#ff994d", "#ffb47c", "#38271d", "#14100c")
    assert pal["DANGER_BG"] == "#4a1e22" and pal["SCROLL"] == "#3a3a48" and pal["LITE_FG"] == "#1a1006"
    assert pal["CODE_FG"] == "#e6e1cf" and pal["IC_FG"] == "#ffcf9a"
    for fg, bg in _pairs(pal):
        if fg in ("ACCENT", "ACCENT_HI", "MUTED", "TEXT", "SOFT") and bg in SURFACES + ("CODEHDR",):
            assert theme.contrast(pal[fg], pal[bg]) >= 4.5, (fg, bg)


def test_palettes_have_the_same_roles():
    assert set(theme.DARK) == set(theme.LIGHT)
    assert set(theme.palette("light")) == set(theme.palette("dark"))
    assert theme.palette("nonsense")["BG"] == theme.DARK["BG"]
    assert theme.palette("dark", "NoSuchAccent")["ACCENT"] == theme.ACCENTS["Orange"][0]


def test_resolve_mode():
    assert theme.resolve_mode("dark", False) == "dark"
    assert theme.resolve_mode("light", True) == "light"
    assert theme.resolve_mode("system", True) == "dark"
    assert theme.resolve_mode("system", False) == "light"
    assert theme.resolve_mode("system", None) == "dark"   # unreadable: dark fallback
    assert theme.resolve_mode(None, None) == "dark"
    assert theme.resolve_mode("garbage", False) == "dark"


def test_system_theme_macos():
    assert theme.system_prefers_dark("darwin", run=lambda c: "Dark\n") is True
    assert theme.system_prefers_dark("darwin", run=lambda c: "") is False   # key missing = light mode


def test_system_theme_linux():
    no_run = lambda c: ""  # noqa: E731
    assert theme.system_prefers_dark("linux", run=no_run, env={"GTK_THEME": "Adwaita:dark"}) is True
    assert theme.system_prefers_dark("linux", run=no_run, env={"GTK_THEME": "Adwaita"}) is False
    assert theme.system_prefers_dark("linux", run=lambda c: "'prefer-dark'\n", env={}) is True
    assert theme.system_prefers_dark("linux", run=lambda c: "'prefer-light'\n", env={}) is False
    assert theme.system_prefers_dark("linux", run=lambda c: "'default'\n", env={}) is False
    # nothing readable anywhere: None, so the caller falls back to dark
    assert theme.system_prefers_dark("linux", run=no_run, env={"XDG_CONFIG_HOME": os.path.join(ROOT, "no_such_dir")}) is None


def test_system_theme_linux_settings_file(tmp_path):
    cfg = tmp_path / "gtk-3.0"
    cfg.mkdir()
    (cfg / "settings.ini").write_text("[Settings]\ngtk-application-prefer-dark-theme=1\n", encoding="utf-8")
    env = {"XDG_CONFIG_HOME": str(tmp_path)}
    assert theme.system_prefers_dark("linux", run=lambda c: "", env=env) is True


def test_system_theme_never_raises():
    def boom(cmd):
        raise RuntimeError("no such tool")
    assert theme.system_prefers_dark("darwin", run=boom) is None
    assert theme.system_prefers_dark("linux", run=boom, env={}) is None


def test_spacing_scale_is_ordered():
    vals = [theme.SPACE[k] for k in ("xs", "sm", "md", "lg", "xl")]
    assert vals == sorted(vals) and len(set(vals)) == 5


def test_active_palette_reads_the_saved_choice_and_never_raises(monkeypatch):
    from kaiyou import config, theme
    light = theme.active({"theme": "light", "accent": "Blue"})
    assert light["MODE"] == "light" and light["BG"] == theme.LIGHT["BG"]
    assert theme.active({})["BG"] == theme.DARK["BG"] and theme.active("junk")["MODE"] == "dark"
    monkeypatch.setattr(theme, "system_prefers_dark", lambda: False)
    assert theme.active({"theme": "system"})["MODE"] == "light"
    monkeypatch.setattr(config, "Config", lambda: 1 / 0)
    assert theme.active()["MODE"] == "dark"
    assert theme.pick_font(("Inter", "Arial"), ["segoe ui", "inter"]) == "inter" and theme.pick_font((), ["x"]) == "TkDefaultFont"
