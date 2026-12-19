"""Exact timebase: Fraction frame rates, frame math, export arguments."""
from fractions import Fraction

import pytest

from kaiyou import export_presets as ep
from kaiyou import timebase as tb

R2997 = Fraction(30000, 1001)


def test_parse_rate_snaps_ntsc_floats():
    assert tb.parse_rate("30000/1001") == R2997
    assert tb.parse_rate(29.97) == R2997 and tb.parse_rate("29.97") == R2997
    assert tb.parse_rate(23.976) == Fraction(24000, 1001)
    assert tb.parse_rate(59.94) == Fraction(60000, 1001)
    assert tb.parse_rate(25) == 25 and tb.parse_rate("24") == 24
    assert tb.parse_rate(29.9) != R2997  # a real 29.9 is not NTSC
    for bad in (None, "", 0, -5, "abc", "1/0", 5000):
        assert tb.parse_rate(bad) is None


def test_rate_strings_for_ffmpeg():
    assert tb.rate_str(29.97) == "30000/1001" and tb.rate_str("60000/1001") == "60000/1001"
    assert tb.rate_str(30) == "30" and tb.rate_str("30/1") == "30"
    assert tb.rate_str(None) is None


def test_one_hour_at_2997_lands_on_the_exact_frame():
    # 3600 s * 30000/1001 = 107892.107... frames -> frame 107892, exactly
    assert tb.time_to_frame(3600, "29.97") == 107892
    start = tb.frame_to_time(107892, R2997)
    assert start == Fraction(107892 * 1001, 30000)
    assert tb.time_str(start) == "3599.996400"
    # treating 29.97 as 30 would be off by 108 frames per hour
    assert 3600 * 30 - 107892 == 108
    # the float path accumulates error; the exact path does not (10 hours still exact)
    n = tb.time_to_frame(36000, R2997)
    assert n == 1078921 and tb.frame_to_time(n, R2997) * R2997 == n


def test_no_drift_over_a_million_frames():
    rate = Fraction(24000, 1001)
    n = 2_000_000
    t = tb.frame_to_time(n, rate)
    assert tb.time_to_frame(t, rate) == n
    acc = 0.0
    step = float(1 / rate)
    for _ in range(n):
        acc += step
    assert abs(acc - float(t)) < 1e-3  # floats are fine here...
    # ...but the rounded 3-decimal frame duration people type in is not: 41.708 ms drifts 41 ms over this length
    assert abs(n * 0.041708 - float(t)) > 0.01
    assert tb.time_to_frame(float(t), rate) == n  # float input of an exact frame time still lands on it


def test_rounding_modes_and_snap_range():
    assert tb.time_to_frame(1.0, 24) == 24
    assert tb.time_to_frame(1.02, 24, "floor") == 24 and tb.time_to_frame(1.02, 24, "ceil") == 25
    f_in, f_out, start, length = tb.snap_range(10.0, 20.0, "24000/1001")
    assert (f_in, f_out) == (240, 480) and length == Fraction(240 * 1001, 24000)
    assert tb.snap_range(5.0, 5.0, 30)[1] - tb.snap_range(5.0, 5.0, 30)[0] == 1  # at least one frame
    assert tb.timecode(3600, 30) == "01:00:00:00" and tb.timecode(1.5, 24) == "00:00:01:12"


def _meta(fps, dur=7200.0):
    return {"duration": dur, "streams": [{"type": "video", "width": 1920, "height": 1080, "fps": fps},
                                         {"type": "audio", "rate": 48000, "channels": 2}]}


def test_export_trim_uses_exact_frames(tmp_path):
    src = tmp_path / "a.mp4"
    src.write_bytes(b"0")
    s = dict(ep.PRESETS["YouTube 1080p"], range=(3600.0, 3610.0), label="t")
    args, out, length, notes = ep.build(str(src), s, meta=_meta(29.97))
    ss, tt = args[args.index("-ss") + 1], args[args.index("-t") + 1]
    assert ss == "3599.996400"  # frame 107892 at 30000/1001, not 3600.000
    assert tt == tb.time_str(tb.frame_to_time(300, R2997))  # 10 s = 300 frames at 29.97 -> 10.010000
    assert abs(length - 10.01) < 1e-9
    audio_args, *_ = ep.build_audio(str(src), "WAV 48 kHz / 24-bit", {"range": (1.0, 2.0)}, meta={"duration": 5.0, "streams": [{"type": "audio"}]})
    assert audio_args[1] == "1.000"  # audio has no frame rate: plain seconds


def test_export_passes_rates_as_fractions_and_keeps_labels(tmp_path):
    src = tmp_path / "a.mp4"
    src.write_bytes(b"0")
    labels = [n for n, _ in ep.FRAME_RATES]
    assert "29.97" in labels and "23.976" in labels and "59.94" in labels  # visible labels unchanged
    s = dict(ep.PRESETS["YouTube 1080p"], fps="30000/1001")
    args, *_ = ep.build(str(src), s, meta=_meta(60.0, 10.0))
    vf = args[args.index("-vf") + 1]
    assert "fps=30000/1001" in vf
    s = dict(ep.PRESETS["Shorts / TikTok / Reels (9:16)"])  # fps_cap 60 applied to a 119.88 source
    args, _o, _l, notes = ep.build(str(src), s, meta=_meta(119.88, 10.0))
    assert "fps=60" in args[args.index("-vf") + 1]
    assert ep._fps_value("24000/1001") == pytest.approx(23.976, abs=1e-3) and ep._fps_value(None) is None
