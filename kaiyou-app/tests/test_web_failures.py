import ssl
import urllib.error
from types import SimpleNamespace
from unittest.mock import Mock

from kaiyou import polite, webmind


def test_expired_focus_certificate_is_visible_until_retry_succeeds(tmp_path, monkeypatch):
    monkeypatch.setenv("KAIYOU_HOME", str(tmp_path))
    monkeypatch.setattr(webmind, "_cfg", lambda: {"web_learning": True})
    monkeypatch.setattr(webmind, "_last", [0.0])
    monkeypatch.setattr(polite, "ok_to_work", lambda: (True, "idle"))
    monkeypatch.setattr(polite, "background_thread", lambda enabled: None)
    clock = SimpleNamespace(now=1_800_000_000)
    monkeypatch.setattr(webmind, "time", SimpleNamespace(time=lambda: clock.now))
    monkeypatch.setattr(webmind, "_hexbin", lambda: None)
    monkeypatch.setattr(webmind, "_today_bytes", lambda: 0)
    memory = Mock()
    memory.get.return_value = b'{"pages": [{"key": "Sound_design"}]}'
    monkeypatch.setattr(webmind, "_memory", lambda engine: memory)
    learner = Mock()
    learner.fetch.side_effect = [
        urllib.error.URLError(ssl.SSLCertVerificationError(
            "[SSL: CERTIFICATE_VERIFY_FAILED] certificate verify failed: certificate has expired"
        )),
        "search-digest",
    ]
    monkeypatch.setattr(webmind.bandwidth, "live_learner", lambda *args: learner)
    ctx = SimpleNamespace(brain=Mock())
    webmind.set_focus("synthesis", 90)
    url = webmind.WIKI_SEARCH + "synthesis"

    webmind.on_idle(ctx)

    problem = webmind.snapshot()["problem"]
    assert "TLS certificate has expired" in problem
    assert problem in ctx.brain.log_activity.call_args.args[1]
    state = webmind._load_state()
    assert "checked" not in state["pages"][url]
    assert not state["focus"]["searched"]

    clock.now += webmind.FOCUS_EVERY
    assert webmind.learn_cycle(force=True) == [("waiting", f"Waiting to retry. {problem}")]
    learner.fetch.assert_called_once_with(url)

    clock.now += webmind.NETWORK_RETRY - webmind.FOCUS_EVERY
    webmind.on_idle(ctx)
    state = webmind._load_state()
    assert state["focus"]["searched"]
    assert state["focus"]["titles"] == ["Sound_design"]
    assert "error" not in state["pages"][url]
    assert "retry_at" not in state["pages"][url]
    assert webmind.snapshot()["problem"] == ""
    assert not webmind.snapshot()["recent"]
    assert webmind.set_focus("synthesis", 90)["titles"] == ["Sound_design"]


def test_unchanged_page_clears_previous_failure(tmp_path, monkeypatch):
    monkeypatch.setenv("KAIYOU_HOME", str(tmp_path))
    url = "https://example.org/page"
    monkeypatch.setattr(webmind, "plan", lambda *args, **kwargs: [("Sources", url, "Page")])
    monkeypatch.setattr(webmind, "_cfg", lambda: {"web_learning": True})
    monkeypatch.setattr(webmind, "_hexbin", lambda: None)
    monkeypatch.setattr(webmind, "_memory", lambda engine: None)
    monkeypatch.setattr(webmind, "_today_bytes", lambda: 0)
    learner = Mock()
    learner.fetch.return_value = "unchanged"
    monkeypatch.setattr(webmind.bandwidth, "live_learner", lambda *args: learner)
    state = webmind._load_state()
    state["pages"][url] = {"checked": 0, "error": "URLError: network unavailable"}
    webmind._save_state(state)

    assert webmind.snapshot()["problem"] == "network unavailable"
    assert webmind.learn_cycle(force=True) == [("Sources", "Page: unchanged")]
    assert webmind.snapshot()["problem"] == ""
    assert webmind.learn_cycle(force=True) == [("idle", "everything is fresh")]
