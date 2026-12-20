import pytest

pytest.importorskip("tkinter")

from kaiyou import dashboard


@pytest.mark.parametrize(
    "snapshot, ready, expected",
    [
        ({"error": "OSError"}, True, ("Web learning status unavailable. Refresh to try again.", "BAD")),
        ({"on": True, "problem": "The website's certificate expired.", "recent": [(123, "Music", "Audio mixing", 100)]}, True,
         ("Web learning issue — The website's certificate expired.", "BAD")),
        ({"on": False}, True, ("Automatic web learning is paused. Use Learn now to run a check.", "MUTED")),
        ({"on": True}, False, ("Web learning is waiting for the PC to be free.", "MUTED")),
        ({"on": True, "actual_mbps": 0.1}, True, ("Web learning is receiving data.", "ACCENT")),
        ({"on": True, "recent": [(123, "Music", "Audio mixing", 100)]}, True, ("Web learning last saved a page just now.", "MUTED")),
        ({"on": True}, True, ("Web learning is waiting for its first saved page. Use Learn now to check.", "MUTED")),
    ],
)
def test_web_learning_status(snapshot, ready, expected, monkeypatch):
    monkeypatch.setattr(dashboard.time, "time", lambda: 124)
    assert dashboard._web_status(snapshot, ready) == expected


def test_focus_discovery_is_not_a_saved_page():
    discovery = (123, "Focus", "search: audio mixing", 100)
    page = (120, "Focus", "Audio mixing", 100)
    web = {"on": True, "recent": [discovery]}
    assert dashboard._saved_web_pages(web) == []
    assert dashboard._web_status(web, True)[0].startswith("Web learning is waiting for its first saved page")
    web["recent"].append(page)
    assert dashboard._saved_web_pages(web) == [page]


def test_throttle_keeps_recent_success_visible():
    text, color = dashboard._web_status({"on": True, "problem": "Source rate limit reached.",
                                        "recent": [(120, "PC", "Example", 100)]}, True)
    assert "Last saved" in text and "rate limit" in text and color == "MUTED"
