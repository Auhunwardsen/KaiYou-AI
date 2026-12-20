import json
from types import SimpleNamespace

import pytest

from kaiyou import polite, webmind


@pytest.fixture
def cycle(tmp_path, monkeypatch):
    monkeypatch.setenv("KAIYOU_HOME", str(tmp_path / "profile"))
    monkeypatch.setattr(webmind, "_hexbin", lambda: None)
    monkeypatch.setattr(webmind, "_cfg", lambda: {})
    monkeypatch.setattr(polite, "background_thread", lambda enabled: None)
    memory = SimpleNamespace(get=lambda key: memory.body, docs=[], refs={})
    learner = SimpleNamespace()
    monkeypatch.setattr(webmind, "_memory", lambda engine: memory)
    monkeypatch.setattr(webmind.bandwidth, "live_learner", lambda *args: learner)
    return learner, memory


@pytest.mark.parametrize("replace", [False, True])
def test_in_flight_search_preserves_focus_change(cycle, replace):
    learner, memory = cycle
    memory.body = b'{"pages": [{"key": "Old_result"}]}'
    webmind.set_focus("Old", 60)

    def fetch(url):
        if replace:
            webmind.set_focus("New", 60)
        else:
            webmind.stop_focus()
        return "digest"

    learner.fetch = fetch
    webmind.learn_cycle(force=True)
    state = webmind._load_state()

    assert state["pages"][webmind.WIKI_SEARCH + "Old"]["titles"] == ["Old_result"]
    if replace:
        assert state["focus"]["topic"] == "New"
        assert not state["focus"]["searched"]
    else:
        assert "focus" not in state


def test_invalid_search_body_and_unchanged_response_remain_retryable(cycle):
    learner, memory = cycle
    invalid = b'{"pages": [{"key": 123}]}'
    memory.body = invalid
    url = webmind.WIKI_SEARCH + "Focus"
    memory.docs = [invalid]
    memory.refs = {url: 0}
    webmind.set_focus("Focus", 60)
    learner.fetch = lambda url: "digest"

    assert "Failed to fetch" in webmind.learn_cycle(force=True)[0][1]
    state = webmind._load_state()
    record = state["pages"][url]
    assert record["retry_at"] == record["failed"] + webmind.NETWORK_RETRY
    assert not state["focus"]["searched"]

    record["retry_at"] = 0
    webmind._save_state(state)
    learner.fetch = lambda url: "unchanged"

    assert "Failed to fetch" in webmind.learn_cycle(force=True)[0][1]
    state = webmind._load_state()
    assert not state["focus"]["searched"]

    state["pages"][url]["retry_at"] = 0
    webmind._save_state(state)
    memory.body = json.dumps({"pages": [{"key": "Valid"}, {"key": None}]}).encode()
    learner.fetch = lambda url: "new digest"

    assert "found 1 related pages" in webmind.learn_cycle(force=True)[0][1]
    assert webmind.focus_info()["titles"] == ["Valid"]
