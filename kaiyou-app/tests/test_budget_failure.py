import ssl
from urllib.error import URLError
from unittest.mock import Mock

import pytest

from kaiyou import bandwidth, webmind


@pytest.mark.parametrize("wrap", [False, True])
def test_certificate_failure_releases_its_reservation(tmp_path, wrap):
    cfg = dict(web_budget_mb_day=3)
    hexbin = webmind._hexbin()
    memory = hexbin.Memory(tmp_path / "web.hxb")
    reserved = hexbin.MAX + 1
    assert memory.reserve(reserved, 3_000_000)
    url = "https://example.test/"
    error = ssl.SSLCertVerificationError("certificate verification failed")
    opener = Mock()
    opener.open.side_effect = URLError(error) if wrap else error
    learner = bandwidth.live_learner(hexbin, memory, [url], cfg, opener)

    for _ in range(3):
        with pytest.raises(type(opener.open.side_effect)):
            learner.fetch(url)

    assert opener.open.call_count == 3
    assert hexbin.Memory(memory.path).settings["used"] == reserved


def test_ambiguous_ssl_error_keeps_reservation_and_cap(tmp_path):
    cfg = dict(web_budget_mb_day=2)
    hexbin = webmind._hexbin()
    memory = hexbin.Memory(tmp_path / "web.hxb")
    url = "https://example.test/"
    opener = Mock()
    opener.open.side_effect = URLError(ssl.SSLError("TLS connection closed"))
    learner = bandwidth.live_learner(hexbin, memory, [url], cfg, opener)

    with pytest.raises(URLError):
        learner.fetch(url)
    with pytest.raises(ValueError, match="daily budget"):
        learner.fetch(url)

    assert hexbin.Memory(memory.path).settings["used"] == hexbin.MAX + 1
    opener.open.assert_called_once()
