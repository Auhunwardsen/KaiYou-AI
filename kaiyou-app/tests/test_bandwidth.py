from email.message import Message
from io import BytesIO
from types import SimpleNamespace
from unittest.mock import Mock, patch

import pytest

from kaiyou import bandwidth, webmind


def test_change_during_download():
    cfg = dict(web_learning=True, web_share_percent=9, link_mbps=100)
    with patch.object(bandwidth.config, "Config", return_value=cfg), patch.object(bandwidth, "gaming", return_value=False) as game:
        worker = bandwidth.live_learner(webmind._hexbin(), None, [], cfg, object())
        assert worker.rate == 1125000
        game.return_value = True
        worker._next = 0
        assert worker.rate == 375000
        cfg["web_share_percent"] = 1
        worker._next = 0
        assert worker.rate == 125000
        cfg["web_share_percent"] = 9
        game.return_value = False
        worker._next = 0
        assert worker.rate == 1125000
        cfg["web_learning"] = False
        worker._next = 0
        try:
            worker.rate
        except bandwidth.Paused:
            return
        raise AssertionError("pause ignored")


def test_active_download_pauses_for_audio():
    cfg = dict(web_learning=True)
    with patch.object(bandwidth.config, "Config", return_value=cfg), patch.object(bandwidth.polite, "running_audio_app", return_value="FL64.exe"):
        worker = bandwidth.live_learner(webmind._hexbin(), None, [], cfg)
        try:
            worker.rate
        except bandwidth.Paused:
            return
        raise AssertionError("audio protection ignored")


def test_streaming_download_changes_rate_while_open(tmp_path):
    cfg = dict(web_learning=True, web_share_percent=9, link_mbps=100)
    hexbin = webmind._hexbin()
    url = "https://example.test/stream"
    memory = hexbin.Memory(tmp_path / "stream.hxb")
    chunk_size = 8192
    body = b"data" * chunk_size
    stream = BytesIO(body)
    headers = Message()
    headers["Content-Type"] = "text/plain"
    game = Mock(return_value=False)
    now = 0.0
    delay = 0.0
    observed_rates = []
    states_after_read = iter([(True, 9), (True, 1), (False, 9), (False, 9)])

    def sleep(seconds):
        nonlocal delay, now
        delay = seconds
        now += seconds

    def read(count):
        nonlocal now
        chunk = stream.read(count)
        if chunk:
            observed_rates.append(len(chunk) / delay)
            game.return_value, cfg["web_share_percent"] = next(states_after_read)
            now += 0.25  # The simulated transport advances the live policy refresh clock.
        return chunk

    response = SimpleNamespace(headers=headers, read=read, close=Mock())
    opener = Mock()
    opener.open.return_value = response
    with (
        patch.object(bandwidth.config, "Config", return_value=cfg),
        patch.object(bandwidth, "gaming", game),
        patch.object(bandwidth, "time", SimpleNamespace(monotonic=lambda: now)),
        patch.object(bandwidth, "_recent", bandwidth.deque(maxlen=8192)),
        patch.object(hexbin, "time", SimpleNamespace(time=hexbin.time.time, sleep=sleep)),
    ):
        worker = bandwidth.live_learner(hexbin, memory, [url], cfg, opener)
        key = worker.fetch(url)

    assert observed_rates == pytest.approx([1_125_000, 375_000, 125_000, 1_125_000])
    assert memory.get(key) == body
    opener.open.assert_called_once()
    assert opener.open.call_args.args[0].full_url == url
    response.close.assert_called_once_with()
