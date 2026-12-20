"""Shared interface-craft helpers: pure parts run anywhere; widgets only where Tk can start."""

import pytest

from kaiyou import skeletons


def test_skeleton_widths_never_zero():
    rows = skeletons.skeleton_widths(320)
    assert rows and all(w >= 24 and h >= 6 for w, h in rows)
    assert (
        skeletons.skeleton_widths(10)[0][0] >= 24
    )  # narrow panel still has a visible bar


def test_skeleton_colours_follow_theme():
    colors = {"PANEL2": "#222", "HOVER": "#333"}
    assert skeletons.skeleton_colours(colors) == ("#222", "#333")
    base, hi = skeletons.skeleton_colours({})
    assert base and hi and base != hi


def test_progress_text_and_toast_seconds():
    assert skeletons.progress_text(3, 12) == "3 of 12"
    assert skeletons.progress_text(0, 0) == "working"
    assert skeletons.progress_text(5, 0) == "5 done"
    assert skeletons.progress_text(20, 12) == "12 of 12"
    short = skeletons.toast_seconds("Saved")
    long = skeletons.toast_seconds("x" * 400)
    assert short < long
    assert 1.6 <= long <= 6.0


def test_notice_colours_kinds():
    colors = {
        "PANEL2": "#111",
        "TEXT": "#eee",
        "DANGER_FG": "#fdd",
        "GOOD": "#0f0",
        "ACCENT": "#fa0",
    }
    for kind in ("info", "good", "warn", "bad"):
        bg, fg = skeletons.notice_colours(colors, kind)
        assert bg.startswith("#") and fg.startswith("#")
    assert skeletons.notice_colours(colors, "bad")[1] == "#fdd"
    assert skeletons.notice_colours(colors, "good")[1] == "#0f0"


def test_motion_ok_returns_bool():
    assert isinstance(skeletons.motion_ok("win32"), bool)
    assert isinstance(
        skeletons.motion_ok("linux", env={"GTK_THEME": "Adwaita:reduce"}), bool
    )


def test_shimmer_step_sweeps_zero_to_one():
    vals = [skeletons.shimmer_step(p) for p in (0.0, 1.57, 3.14, 4.71)]
    assert all(0.0 <= v <= 1.0 for v in vals)
    assert max(vals) > 0.99 and min(vals) < 0.01


def test_skeleton_widget_starts_and_stops():
    from tests.tk_test import tk_available

    if not tk_available():
        pytest.skip("Tk cannot start here")
    import tkinter as tk

    root = tk.Tk()
    try:
        frame = tk.Frame(root, bg="#111")
        frame.pack()
        skel = skeletons.Skeleton(
            frame, {"PANEL2": "#222", "HOVER": "#333"}, animate=False
        )
        assert skel.frame.winfo_exists()
        skel.stop()
        assert not skel.frame.winfo_exists()
    finally:
        root.destroy()
