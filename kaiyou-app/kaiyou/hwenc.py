"""Hardware video encoders for any GPU brand: NVIDIA (NVENC), AMD (AMF), Intel (Quick Sync), or the CPU.

An encoder counts as available only after a tiny real test encode succeeds (being listed by ffmpeg is not enough:
it needs the GPU and driver). Results are cached per run, so swapping a graphics card is picked up on the next
start with no settings to change. Users can force a choice in Settings ("video_encoder": auto|nvidia|amd|intel|cpu).
"""
from __future__ import annotations

import os

VENDORS = ["nvidia", "amd", "intel"]
LABEL = {"nvidia": "NVIDIA NVENC", "amd": "AMD AMF", "intel": "Intel Quick Sync", "cpu": "CPU"}
ENCODERS = {  # family -> vendor -> ffmpeg encoder
    "h264": {"nvidia": "h264_nvenc", "amd": "h264_amf", "intel": "h264_qsv"},
    "hevc": {"nvidia": "hevc_nvenc", "amd": "hevc_amf", "intel": "hevc_qsv"},
    "av1": {"nvidia": "av1_nvenc", "amd": "av1_amf", "intel": "av1_qsv"},  # RTX 40+, RX 7000+, Arc and newer
}
CPU = {"h264": "libx264", "hevc": "libx265", "av1": "libsvtav1"}
HW_NAMES = {e for fam in ENCODERS.values() for e in fam.values()}
_OK: dict = {}


def preference() -> str:
    """auto | nvidia | amd | intel | cpu  (config key "video_encoder"; env KAIYOU_VIDEO_ENCODER overrides)."""
    env = os.environ.get("KAIYOU_VIDEO_ENCODER")
    if env:
        return env.lower()
    if os.environ.get("KAIYOU_NO_NVENC"):  # older switch: no GPU encoding at all
        return "cpu"
    try:
        import json
        from kaiyou import config
        with open(config.path("data", "config.json"), "r", encoding="utf-8") as f:
            return str(json.load(f).get("video_encoder") or "auto").lower()
    except Exception:
        return "auto"


def works(encoder: str) -> bool:
    """True when ffmpeg lists the encoder AND a 2-frame test encode succeeds on this PC."""
    from kaiyou import powertools as pt
    ff = pt._find_tool("ffmpeg")
    key = (ff, encoder)
    if key not in _OK:
        ok = False
        if ff:
            _, listing, _ = pt._run([ff, "-hide_banner", "-encoders"], 15)
            if encoder in listing:
                rc, _, _ = pt._run([ff, "-hide_banner", "-nostdin", "-loglevel", "error", "-f", "lavfi", "-i",
                                    "color=c=black:s=256x256:d=0.2", "-frames:v", "2", "-pix_fmt", "yuv420p",
                                    "-c:v", encoder, "-f", "null", "-"], 20)
                ok = rc == 0
        _OK[key] = ok
    return _OK[key]


def pick(family: str, pref: str | None = None) -> tuple[str, str]:
    """(encoder, vendor) for h264 / hevc / av1. vendor is "cpu" when no GPU encoder works or the user chose CPU."""
    pref = (pref or preference()).lower()
    if pref != "cpu":
        order = [pref] if pref in VENDORS else VENDORS
        for v in order:
            enc = ENCODERS[family][v]
            if works(enc) and not _avoided(enc, forced=pref in VENDORS):
                return enc, v
    if family == "av1":
        from kaiyou import powertools as pt
        ff = pt._find_tool("ffmpeg")
        listing = pt._run([ff, "-hide_banner", "-encoders"], 15)[1] if ff else ""
        if "libsvtav1" not in listing:
            return "libaom-av1", "cpu"
    return CPU[family], "cpu"


def _avoided(enc: str, forced: bool = False) -> bool:
    """Self-fixing: an encoder that passed the quick test but failed real exports several times in a row is skipped
    (never when the user forced that vendor in Settings)."""
    if forced:
        return False
    try:
        from kaiyou import learn
        return learn.avoided("encoder", enc)
    except Exception:
        return False


def available() -> dict:
    """{family: [vendor, ...]} of GPU encoders that really work here (for Settings and /hardware)."""
    return {fam: [v for v in VENDORS if works(ENCODERS[fam][v])] for fam in ENCODERS}


def rate_args(encoder: str, mode: str, *, kbps: int = 0, max_kbps: int = 0, quality: int = 21) -> list[str]:
    """Rate control for any encoder. mode: "vbr" (target bitrate), "cbr" (size target) or "quality" (CRF-like).
    quality uses the x264 CRF scale (17 = visually lossless, 21 balanced, 26 small)."""
    max_kbps = max_kbps or kbps
    buf = ["-bufsize", f"{max(kbps, max_kbps) * 2}k"] if kbps else []
    if encoder.endswith("_nvenc"):
        base = ["-preset", "p5", "-tune", "hq"]
        if mode == "quality":
            return base + ["-rc", "vbr", "-cq", str(quality + 2), "-b:v", "0"]
        return base + ["-rc", "cbr" if mode == "cbr" else "vbr", "-b:v", f"{kbps}k", "-maxrate", f"{max_kbps}k"] + buf
    if encoder.endswith("_amf"):
        base = ["-quality", "quality"]
        if mode == "quality":
            qp = str(quality + 1)
            return base + ["-rc", "cqp", "-qp_i", qp, "-qp_p", qp] + (["-qp_b", qp] if encoder == "h264_amf" else [])
        return base + ["-rc", "cbr" if mode == "cbr" else "vbr_peak", "-b:v", f"{kbps}k", "-maxrate", f"{max_kbps}k"] + buf
    if encoder.endswith("_qsv"):
        base = ["-preset", "slower"]
        if mode == "quality":
            return base + ["-global_quality", str(quality + 1)]
        if mode == "cbr":
            return base + ["-b:v", f"{kbps}k", "-minrate", f"{kbps}k", "-maxrate", f"{kbps}k"] + buf
        return base + ["-b:v", f"{kbps}k", "-maxrate", f"{max_kbps}k"] + buf
    # CPU encoders
    if mode == "quality":
        if encoder == "libx265":
            return ["-crf", str(quality + 3)]
        if encoder in ("libsvtav1", "libaom-av1"):
            return ["-crf", str(quality + 10), "-b:v", "0"]
        return ["-crf", str(quality)]
    return ["-b:v", f"{kbps}k", "-maxrate", f"{max_kbps}k"] + buf


def cpu_fallback(args: list[str]) -> list[str] | None:
    """Same ffmpeg args with any GPU encoder swapped for its CPU twin and vendor-only options removed.
    None when the args use no GPU encoder."""
    if not any(a in HW_NAMES for a in args):
        return None
    twin = {e: CPU[fam] for fam, by in ENCODERS.items() for e in by.values()}
    vendor_opts = {"-rc", "-cq", "-tune", "-quality", "-qp_i", "-qp_p", "-qp_b", "-global_quality"}
    out, i = [], 0
    while i < len(args):
        a = args[i]
        if a in vendor_opts:
            i += 2
            continue
        if a == "-preset" and i + 1 < len(args):
            out += ["-preset", "medium"]
            i += 2
            continue
        out.append(twin.get(a, a))
        i += 1
    for j in range(len(out) - 1):  # "-b:v 0" only meant "quality mode" for the GPU encoder
        if out[j] == "-b:v" and out[j + 1] == "0":
            del out[j:j + 2]
            break
    if "-crf" not in out and "-b:v" not in out:
        out += ["-crf", "21"]
    return out
