"""Vendor-neutral encoder choice: NVIDIA, AMD, Intel or CPU, decided by real test encodes (mocked here)."""
import pytest

from kaiyou import hwenc


@pytest.fixture
def gpu(monkeypatch):
    def set_working(*encoders):
        monkeypatch.setattr(hwenc, "works", lambda e: e in encoders)
    monkeypatch.delenv("KAIYOU_NO_NVENC", raising=False)
    monkeypatch.setattr(hwenc, "preference", lambda: "auto")
    return set_working


@pytest.mark.parametrize("working,expect", [
    (("h264_nvenc",), ("h264_nvenc", "nvidia")),
    (("h264_amf",), ("h264_amf", "amd")),
    (("h264_qsv",), ("h264_qsv", "intel")),
    ((), ("libx264", "cpu")),
])
def test_pick_any_vendor(gpu, working, expect):
    gpu(*working)
    assert hwenc.pick("h264") == expect


def test_swapped_gpu_and_user_choice(gpu):
    gpu("hevc_amf", "hevc_qsv")  # e.g. an AMD card plus Intel integrated graphics
    assert hwenc.pick("hevc") == ("hevc_amf", "amd")
    assert hwenc.pick("hevc", "intel") == ("hevc_qsv", "intel")
    assert hwenc.pick("hevc", "nvidia") == ("libx265", "cpu")  # forced vendor that isn't there: CPU, never a crash
    assert hwenc.pick("hevc", "cpu") == ("libx265", "cpu")


def test_rate_args_per_vendor():
    assert "-cq" in hwenc.rate_args("h264_nvenc", "quality", quality=21)
    amf = hwenc.rate_args("h264_amf", "vbr", kbps=8000, max_kbps=12000)
    assert "vbr_peak" in amf and "8000k" in amf
    assert "-global_quality" in hwenc.rate_args("hevc_qsv", "quality")
    assert hwenc.rate_args("libx264", "quality", quality=21) == ["-crf", "21"]


def test_cpu_fallback_strips_vendor_options():
    args = ["-i", "a.mp4", "-c:v", "h264_amf", "-quality", "quality", "-rc", "cqp", "-qp_i", "22", "-qp_p", "22",
            "-qp_b", "22", "out.mp4"]
    cpu = hwenc.cpu_fallback(args)
    assert "libx264" in cpu and "-qp_i" not in cpu and "-rc" not in cpu and "-crf" in cpu
    nv = hwenc.cpu_fallback(["-c:v", "hevc_nvenc", "-preset", "p5", "-rc", "vbr", "-cq", "23", "-b:v", "0"])
    assert nv[:2] == ["-c:v", "libx265"] and "p5" not in nv and "0" not in nv and "-crf" in nv
    assert hwenc.cpu_fallback(["-c:v", "libx264"]) is None


def test_export_uses_amd_when_that_is_the_gpu(gpu, tmp_path):
    gpu("h264_amf")
    from kaiyou import export_presets as ep
    src = tmp_path / "a.mp4"
    src.write_bytes(b"0")
    meta = {"duration": 5.0, "streams": [{"type": "video", "width": 1920, "height": 1080, "fps": 30.0},
                                         {"type": "audio", "rate": 48000, "channels": 2}]}
    args, out, _, notes = ep.build(str(src), dict(ep.PRESETS["YouTube 1080p"]), meta=meta)
    assert "h264_amf" in args and any("AMD" in n for n in notes)
