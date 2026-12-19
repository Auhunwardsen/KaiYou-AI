"""Saved window placement and pane widths. Pure logic, no window is opened."""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from kaiyou import winplace as wp  # noqa: E402

PRIMARY = (0, 0, 1920, 1040)
LEFT = (-1920, 0, 1920, 1040)
ABOVE = (0, -1080, 1920, 1080)


def test_parse_geometry_negative_forms():
    assert wp.parse_geometry("1100x750+40+60") == (1100, 750, 40, 60)
    assert wp.parse_geometry("1100x750+-1500+-900") == (1100, 750, -1500, -900)
    assert wp.parse_geometry("1100x750-1500-900") == (1100, 750, -1500, -900)
    assert wp.parse_geometry("1100x750") == (1100, 750, None, None)
    assert wp.parse_geometry("garbage") is None and wp.parse_geometry(None) is None
    assert wp.format_geometry(1100, 750, -1500, 40) == "1100x750+-1500+40"


def test_on_screen_window_is_untouched():
    assert wp.clamp_geometry("1100x750+40+60", [PRIMARY]) == "1100x750+40+60"
    assert wp.clamp_geometry("1100x750", [PRIMARY]) == "1100x750"


def test_monitor_to_the_left_negative_x():
    both = [LEFT, PRIMARY]
    assert wp.clamp_geometry("1100x750+-1500+100", both) == "1100x750+-1500+100"
    # the left monitor was unplugged: back onto the one that is left, fully inside
    moved = wp.parse_geometry(wp.clamp_geometry("1100x750+-1500+100", [PRIMARY]))
    assert moved == (1100, 750, 0, 100)
    assert wp.parse_geometry(wp.clamp_geometry("1100x750+-3000+100", [PRIMARY]))[2] == 0


def test_monitor_above_negative_y():
    both = [ABOVE, PRIMARY]
    assert wp.clamp_geometry("1100x750+100+-900", both) == "1100x750+100+-900"
    w, h, x, y = wp.parse_geometry(wp.clamp_geometry("1100x750+100+-900", [PRIMARY]))
    assert (x, y) == (100, 0)


def test_monitor_to_the_right_gone():
    w, h, x, y = wp.parse_geometry(wp.clamp_geometry("1100x750+2500+100", [PRIMARY]))
    assert x + w <= 1920 and x == 1920 - 1100 and y == 100
    # with a left monitor present, the nearest one wins (primary, not the far-left one)
    x2 = wp.parse_geometry(wp.clamp_geometry("1100x750+5000+100", [LEFT, PRIMARY]))[2]
    assert x2 == 1920 - 1100


def test_title_bar_must_stay_reachable():
    # 130 px of the title bar showing on the left edge: still draggable, keep it
    assert wp.clamp_geometry("1100x750+-970+100", [PRIMARY]) == "1100x750+-970+100"
    # only 50 px showing: pulled back
    assert wp.parse_geometry(wp.clamp_geometry("1100x750+-1050+100", [PRIMARY]))[2] == 0
    # above the top edge or below the bottom edge
    assert wp.parse_geometry(wp.clamp_geometry("1100x750+100+-500", [PRIMARY]))[3] == 0
    assert wp.parse_geometry(wp.clamp_geometry("1100x750+100+1030", [PRIMARY]))[3] == 1040 - 750


def test_window_larger_than_screen_is_fitted():
    w, h, x, y = wp.parse_geometry(wp.clamp_geometry("3000x2000+-100+-50", [PRIMARY]))
    assert (w, h, x, y) == (1920, 1040, 0, 0)
    # never smaller than the minimum window size
    assert wp.parse_geometry(wp.clamp_geometry("100x100+9000+9000", [PRIMARY]))[:2] == (420, 400)


def test_missing_monitor_data_changes_nothing():
    assert wp.clamp_geometry("1100x750+-1500+100", []) == "1100x750+-1500+100"
    assert wp.clamp_geometry("nonsense", [PRIMARY]) == "nonsense"


def test_pane_width_default_is_untouched():
    assert wp.clamp_pane_width(None, 500, 1.0, 56, default=248) == 248
    assert wp.clamp_pane_width("abc", None, 1.0, 56, default=248) == 248


def test_pane_width_limits():
    assert wp.clamp_pane_width(50, 1100, 1.0, 56) == 180           # minimum
    assert wp.clamp_pane_width(900, 1600, 1.0, 56) == 520          # maximum
    assert wp.clamp_pane_width(500, 700, 1.0, 56) == 284           # leave 360 px for the chat
    assert wp.clamp_pane_width(300, 1100, 1.0, 56) == 300
    assert wp.clamp_pane_width(300, 500, 1.0, 56) == 180           # tiny window: never below the minimum
    assert wp.clamp_pane_width(180, 1100, 1.5, 84) == 270          # limits scale with the text size
