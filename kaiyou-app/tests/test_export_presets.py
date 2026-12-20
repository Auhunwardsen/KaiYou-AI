"""Export presets: argument building is checked always; a tiny real encode runs when ffmpeg exists."""
import os
import shutil
import subprocess

import pytest

from kaiyou import export_presets as ep


def test_presets_cover_main_platforms():
    for name in ["YouTube 1080p", "YouTube 4K", "Shorts / TikTok / Reels (9:16)", "Discord (free, 20 MB)"]:
        assert name in ep.PRESETS
    rates = dict(ep.FRAME_RATES)
    assert rates["29.97"] == "30000/1001" and rates["23.976"] == "24000/1001"


def test_youtube_bitrates_follow_published_table():
    assert ep.youtube_bitrate(1080, 30) == 8 and ep.youtube_bitrate(1080, 60) == 12
    assert ep.youtube_bitrate(1080, 60) > ep.youtube_bitrate(1080, 30)
    assert ep.youtube_bitrate(2160, 60) > ep.youtube_bitrate(1440, 60) > ep.youtube_bitrate(1080, 60)


def test_vertical_preset_builds_vertical_scale(tmp_path):
    src = tmp_path / "a.mp4"
    src.write_bytes(b"0")
    s = dict(ep.PRESETS["Shorts / TikTok / Reels (9:16)"])
    args, out, length, notes = ep.build(str(src), s, meta={"duration": 6.0, "streams": [{"type": "video", "width": 1920, "height": 1080, "fps": 60.0},
                                                                {"type": "audio", "rate": 48000, "channels": 2}]})
    joined = " ".join(args)
    assert "1080" in joined and "1920" in joined
    assert "+faststart" in joined
    assert out.endswith(".mp4") and not os.path.exists(out)


def test_out_path_never_overwrites(tmp_path):
    src = tmp_path / "clip.mp4"
    src.write_bytes(b"0")
    first = ep.out_path(str(src), "youtube", ".mp4")
    open(first, "w").close()
    assert ep.out_path(str(src), "youtube", ".mp4") != first


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="ffmpeg not installed")
def test_real_discord_export_fits_limit(tmp_path):
    src = tmp_path / "src.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc2=size=1280x720:rate=30:duration=3",
                    "-f", "lavfi", "-i", "sine=f=440:d=3", "-c:v", "libx264", "-preset", "ultrafast", "-c:a", "aac",
                    "-shortest", str(src)], check=True)
    s = dict(ep.PRESETS["Discord (free, 20 MB)"])
    s["size_mb"] = 1.0
    args, out, length, _ = ep.build(str(src), s)
    msgs = list(ep.run_ffmpeg(args, out, length))
    assert os.path.exists(out), msgs[-3:]
    assert os.path.getsize(out) <= 1.0 * 1024 * 1024 * 1.05
    assert not any(f.endswith(".partial") for f in os.listdir(tmp_path))


def test_slash_export_with_args_reaches_presets():
    """Core /export (Markdown dump) must hand off to the video presets when given a file or 'presets'."""
    from kaiyou import commands
    out = "".join(commands.dispatch("/export presets", type("C", (), {"plugins": None})()) or [])
    assert "Export presets" in out and "YouTube 1080p" in out


# ---------------------------------------------------------------- golden visual parity (T-16)
def _ffmpeg_or_skip():
    if not shutil.which("ffmpeg"):
        pytest.skip("ffmpeg is not installed on this machine")


def test_psnr_of_the_same_video_against_itself_is_perfect(tmp_path):
    _ffmpeg_or_skip()
    src = tmp_path / "a.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc2=size=160x90:rate=10:duration=1",
                    "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", str(src)], check=True)
    r = subprocess.run(["ffmpeg", "-v", "info", "-i", str(src), "-i", str(src), "-lavfi", "psnr", "-f", "null", "-"],
                       capture_output=True, text=True)
    assert "psnr" in r.stderr.lower()
    assert "inf" in r.stderr.lower() or "average:inf" in r.stderr.lower()


def test_a_lossy_reencode_keeps_psnr_above_the_golden_floor(tmp_path):
    """Golden floor: a fast preset re-encode of the same frames stays above 30 dB PSNR."""
    _ffmpeg_or_skip()
    src = tmp_path / "src.mp4"
    out = tmp_path / "out.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc2=size=160x90:rate=10:duration=1",
                    "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", str(src)], check=True)
    subprocess.run(["ffmpeg", "-v", "error", "-i", str(src), "-c:v", "libx264", "-preset", "ultrafast",
                    "-crf", "28", "-pix_fmt", "yuv420p", str(out)], check=True)
    r = subprocess.run(["ffmpeg", "-v", "info", "-i", str(src), "-i", str(out), "-lavfi", "psnr", "-f", "null", "-"],
                       capture_output=True, text=True)
    import re
    m = re.search(r"average:([0-9.]+)", r.stderr)
    assert m, r.stderr[-500:]
    assert float(m.group(1)) >= 30.0


def test_ssim_of_the_same_video_against_itself_is_one(tmp_path):
    _ffmpeg_or_skip()
    src = tmp_path / "a.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc2=size=160x90:rate=10:duration=1",
                    "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", str(src)], check=True)
    r = subprocess.run(["ffmpeg", "-v", "info", "-i", str(src), "-i", str(src), "-lavfi", "ssim", "-f", "null", "-"],
                       capture_output=True, text=True)
    assert "ssim" in r.stderr.lower() and "1.000000" in r.stderr
