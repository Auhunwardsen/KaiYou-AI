"""Network-free transport, cooldown and retry checks."""
import ssl
from types import SimpleNamespace
import urllib.error
from urllib import request
from unittest.mock import Mock

from kaiyou import bandwidth, webmind, polite


def test_transports_keep_verification_and_route_exact_hosts(monkeypatch):
    default = Mock()
    wiki = Mock()
    monkeypatch.setattr(bandwidth, "os", SimpleNamespace(name="nt"))
    build = Mock(return_value=wiki)
    monkeypatch.setattr(request, "build_opener", build)
    transport = bandwidth._web_transport(webmind._hexbin(), default)
    handler = build.call_args.args[-1]
    assert handler._context.verify_mode == ssl.CERT_REQUIRED
    assert handler._context.check_hostname
    transport.open(request.Request("https://en.wikipedia.org/test"))
    transport.open(request.Request("https://en.wikipedia.org.example.org/test"))
    wiki.open.assert_called_once()
    default.open.assert_called_once()


def test_rate_limit_stops_batch_and_honors_retry_after(tmp_path, monkeypatch):
    monkeypatch.setenv("KAIYOU_HOME", str(tmp_path))
    monkeypatch.setattr(webmind, "_cfg", lambda: {"web_learning": True})
    monkeypatch.setattr(webmind, "_hexbin", lambda: None)
    monkeypatch.setattr(webmind, "_memory", lambda h: None)
    monkeypatch.setattr(polite, "background_thread", lambda enabled: None, raising=False)
    learner = Mock()
    learner.fetch.side_effect = urllib.error.HTTPError("https://example.org", 429, "Too Many Requests",
                                                      {"Retry-After": "240"}, None)
    monkeypatch.setattr(bandwidth, "live_learner", lambda *a: learner)
    start = webmind.time.time()
    results = webmind.learn_cycle(force=True)
    assert len(results) == 1 and "rate limit" in results[0][1]
    assert webmind._load_state()["cooldown"] >= start + 240
    assert webmind.learn_cycle(force=True)[0][0] == "waiting"
    learner.fetch.assert_called_once()


def test_retry_legacy_tls_and_recheck_cap():
    assert webmind._next_check(dict(error="CERTIFICATE_VERIFY_FAILED", checked=100)) == 0
    assert webmind._next_check(dict(error="ValueError: daily budget", retry_at=99999)) == 0
