"""World Tree: the tree data is deterministic, bounded and safe; the view is optional (needs a display)."""
import pytest

from kaiyou import worldtree as W


def _feed(n, source="selfrepair", text="fixed a failing test"):
    return [{"time": 1000.0 + i, "source": source, "text": text} for i in range(n)]


def test_empty_profile_still_has_a_small_tree():
    """Verify an empty profile initializes a minimal tree structure with default bounds."""
    t = W.build([])
    assert t["leaves"] >= 1 and W.limb_count(t) >= 2
    assert t["total"] == 0 and t["counts"] == {}
    assert "Nothing learned yet" in W.branch_summary(t)
    t = W.build([])
    assert t["leaves"] >= 1 and W.limb_count(t) >= 2
    assert t["total"] == 0 and t["counts"] == {}
    assert "Nothing learned yet" in W.branch_summary(t)


def test_tree_is_deterministic_for_the_same_activity():
    """Verify tree construction is deterministic with identical seeds and feeds."""
    a = W.build(_feed(12), seed="profile-1")
    b = W.build(_feed(12), seed="profile-1")
    assert a["trunk"] == b["trunk"] and a["leaves"] == b["leaves"]
    other = W.build(_feed(12), seed="profile-2")
    assert other["trunk"] != a["trunk"]
    a = W.build(_feed(12), seed="profile-1")
    b = W.build(_feed(12), seed="profile-1")
    assert a["trunk"] == b["trunk"] and a["leaves"] == b["leaves"]
    other = W.build(_feed(12), seed="profile-2")
    assert other["trunk"] != a["trunk"]


def test_more_activity_grows_the_tree_and_stops_at_the_limit():
    """Verify tree grows with more activity and respects event limits."""
    small = W.build(_feed(2))
    big = W.build(_feed(60))
    assert big["leaves"] > small["leaves"]
    huge = W.build(_feed(5000))
    assert huge["total"] == W.MAX_EVENTS            # the feed is capped, so the tree cannot run away
    assert huge["leaves"] < 4000
    small = W.build(_feed(2))
    big = W.build(_feed(60))
    assert big["leaves"] > small["leaves"]
    huge = W.build(_feed(5000))
    assert huge["total"] == W.MAX_EVENTS            # the feed is capped, so the tree cannot run away
    assert huge["leaves"] < 4000


def test_counts_by_source_and_unknown_sources_are_tolerated():
    feed = [{"source": "webmind", "text": "page saved"}, ("t", "study", "chapter 1"), "plain string", None]
    info = W.summarise(feed)
    assert info["counts"]["web"] == 1 and info["counts"]["study"] == 1
    assert info["counts"]["activity"] >= 1
    assert info["total"] == 4
    assert all(len(e["text"]) <= 120 for e in info["events"])


def test_every_segment_is_drawable_and_leaves_have_positions():
    t = W.build(_feed(25, "evolve"))
    segs = list(W.all_segments(t["trunk"]))
    assert len(segs) == W.limb_count(t)
    for seg in segs:
        assert seg["x0"] == seg["x0"] and seg["y1"] == seg["y1"]   # not NaN
        assert seg["w"] >= 1 and seg["depth"] >= 0
    leaves = W.leaf_positions(t)
    assert len(leaves) == t["leaves"] and all("role" in leaf for leaf in leaves)


def test_role_colour_uses_the_theme_and_never_invents_one():
    colors = {"LINK": "#6cb6ff", "TEXT": "#f4f3f5"}
    assert W.role_colour("LINK", colors) == "#6cb6ff"
    assert W.role_colour("MISSING_ROLE", colors) == "#f4f3f5"
    assert W.role_colour("LINK", {})                              # always something drawable


def test_view_needs_a_display_but_the_data_does_not():
    import tkinter as tk
    try:
        root = tk.Tk()
    except Exception:
        pytest.skip("no display in this environment")
    try:
        view = W.WorldTreeView(root, {"BG": "#111215", "PANEL": "#1b1c20", "TEXT": "#f4f3f5", "MUTED": "#a1a3af",
                                      "LINK": "#6cb6ff", "GOOD": "#3ecf6e", "ACCENT": "#ff994d", "BAD": "#ff5d5d"},
                               "TkDefaultFont", width=600, height=400)
        assert view.set_activity(_feed(5)) is True
        assert view.set_activity(_feed(5)) is False                # same feed: no rebuild
        view.start()
        view.stop()
        view.stop()                                                # safe twice
        view.destroy()
    finally:
        root.destroy()
