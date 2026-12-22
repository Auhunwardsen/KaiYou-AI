"""
Modern export presets for the KaiYou Editor (and the /export command).

Numbers come from the platforms' own docs (checked Dec 2026):
  * YouTube recommended SDR upload bitrates: 1080p 8 Mbps (24/25/30 fps) / 12 Mbps (48/50/60 fps); 1440p 16/24;
    4K 35-45 / 53-68; 720p 5/7.5. Audio AAC-LC 48 kHz, stereo 384 kbps. H.264 High profile, progressive,
    2 B-frames, moov atom at the front (fast start), BT.709 color for SDR.
  * Discord: free upload limit 20 MB (Aug 2026), Nitro Basic 50 MB, Nitro 500 MB.
  * AV1 hardware encoding needs an RTX 40-series (Ada) or newer GPU; RTX 30 cards decode AV1 but can't encode it,
    so AV1 exports run on the CPU (SVT-AV1) - slower, labeled as such.
Short-form vertical (Shorts / TikTok / Reels) uses the widely documented 1080x1920 (9:16) H.264 + AAC MP4.

Every export: never overwrites (versioned names), uses NVENC on NVIDIA GPUs when a real test encode proves it
works (falls back to the CPU automatically), and streams progress.
"""
import os
import re
import subprocess
import sys
import time

from kaiyou import owned
from kaiyou import powertools as pt
from kaiyou import timebase as tb

NO_WINDOW = 0x08000000 if sys.platform == "win32" else 0
BELOW_NORMAL = 0x00004000 if sys.platform == "win32" else 0

FRAME_RATES = [("Source", None), ("23.976", "24000/1001"), ("24", "24"), ("25", "25"), ("29.97", "30000/1001"),
               ("30", "30"), ("48", "48"), ("50", "50"), ("59.94", "60000/1001"), ("60", "60"), ("120", "120")]
RESOLUTIONS = [("Source", None), ("720p 16:9", (1280, 720)), ("1080p 16:9", (1920, 1080)), ("1440p 16:9", (2560, 1440)),
               ("4K 16:9", (3840, 2160)), ("Vertical 9:16 1080x1920", (1080, 1920)), ("Square 1:1 1080", (1080, 1080)),
               ("Portrait 4:5 1080x1350", (1080, 1350))]
CODECS = ["H.264", "HEVC (H.265)", "AV1 (CPU - slow on RTX 30)", "ProRes 422 HQ (editing)"]
FITS = ["Fit (bars)", "Fill (crop)", "Stretch"]
QUALITY = ["Platform bitrate", "High (visually lossless)", "Balanced", "Small file", "Target size (MB)"]
AUDIO = ["AAC 384 kbps", "AAC 320 kbps", "AAC 192 kbps", "AAC 128 kbps", "Copy original", "No audio"]

YT = {720: (5, 7.5), 1080: (8, 12), 1440: (16, 24), 2160: (40, 60)}  # Mbps (std fps, high fps); 4K = middle of range

PRESETS = {
    "YouTube 1080p": dict(res=(1920, 1080), fit="Fit (bars)", codec="H.264", quality="Platform bitrate", audio="AAC 384 kbps"),
    "YouTube 1440p": dict(res=(2560, 1440), fit="Fit (bars)", codec="H.264", quality="Platform bitrate", audio="AAC 384 kbps"),
    "YouTube 4K": dict(res=(3840, 2160), fit="Fit (bars)", codec="H.264", quality="Platform bitrate", audio="AAC 384 kbps"),
    "Shorts / TikTok / Reels (9:16)": dict(res=(1080, 1920), fit="Fill (crop)", codec="H.264", quality="Platform bitrate",
                                           audio="AAC 320 kbps", fps_cap=60),
    "Instagram square (1:1)": dict(res=(1080, 1080), fit="Fill (crop)", codec="H.264", quality="Platform bitrate",
                                   audio="AAC 320 kbps", fps_cap=60),
    "Instagram portrait (4:5)": dict(res=(1080, 1350), fit="Fill (crop)", codec="H.264", quality="Platform bitrate",
                                     audio="AAC 320 kbps", fps_cap=60),
    "X / Twitter 1080p": dict(res=(1920, 1080), fit="Fit (bars)", codec="H.264", quality="Platform bitrate",
                              audio="AAC 192 kbps", fps_cap=60),
    "Discord (free, 20 MB)": dict(res=(1920, 1080), fit="Fit (bars)", codec="H.264", quality="Target size (MB)",
                                  size_mb=19.0, audio="AAC 128 kbps", fps_cap=60),
    "Discord Nitro Basic (50 MB)": dict(res=(1920, 1080), fit="Fit (bars)", codec="H.264", quality="Target size (MB)",
                                        size_mb=48.0, audio="AAC 192 kbps", fps_cap=60),
    "Master (high quality)": dict(res=None, fit="Fit (bars)", codec="H.264", quality="High (visually lossless)",
                                  audio="AAC 384 kbps"),
    "Editing intermediate (ProRes 422 HQ)": dict(res=None, fit="Fit (bars)", codec="ProRes 422 HQ (editing)",
                                                 quality="High (visually lossless)", audio="Copy original"),
    "Small share (HEVC)": dict(res=(1920, 1080), fit="Fit (bars)", codec="HEVC (H.265)", quality="Small file",
                               audio="AAC 128 kbps"),
}
AUDIO_PRESETS = {"WAV 48 kHz / 24-bit": ("wav", ["-c:a", "pcm_s24le", "-ar", "48000"]),
                 "MP3 320 kbps": ("mp3", ["-c:a", "libmp3lame", "-b:a", "320k", "-ar", "48000"]),
                 "AAC 384 kbps (M4A)": ("m4a", ["-c:a", "aac", "-b:a", "384k", "-ar", "48000"])}


def _fps_value(fps):
    """Frame rate as a float, for bitrate math only (frame math uses the exact Fraction from kaiyou.timebase)."""
    fr = tb.parse_rate(fps)
    return float(fr) if fr else None


def _src_rate(meta):
    """The source frame rate as an exact Fraction (29.97 -> 30000/1001), or None."""
    return tb.parse_rate((pt._vs(meta) or {}).get("fps"))


def trim_args(meta, rng, dur):
    """-> (start_str, length_str, length_seconds) for -ss / -t. With a known frame rate the In/Out points are snapped
    to whole frames with exact fraction math, so a trim late in a long file lands on the right frame."""
    rate = _src_rate(meta)
    t_in, t_out = rng or (0.0, dur)
    t_out = t_out or dur
    if rng and rate:
        _fi, _fo, start, length = tb.snap_range(t_in, t_out, rate)
        return tb.time_str(start), tb.time_str(length), float(length)
    length = max(0.1, (t_out - t_in) if t_out else dur)
    return f"{t_in:.3f}", f"{length:.3f}", length


def _src_fps(meta):
    v = pt._vs(meta) or {}
    try:
        return float(v.get("fps") or 0) or None
    except (TypeError, ValueError):
        return None


def youtube_bitrate(height, fps):
    """YouTube's recommended SDR bitrate (Mbps) for the output height and frame rate."""
    tier = min(YT, key=lambda h: abs(h - height)) if height else 1080
    std, high = YT[tier]
    return high if (fps or 30) > 31 else std


def _slug(text):
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:32]


def out_path(src, label, ext):
    base, _ = os.path.splitext(src)
    p = f"{base}_{_slug(label)}.{ext}"
    n = 2
    while os.path.exists(p):
        p = f"{base}_{_slug(label)}_{n}.{ext}"
        n += 1
    return p


def build(src, settings, meta=None):
    """settings: preset fields (+ overrides: fps, range=(in,out), loudnorm, size_mb, label).
    Returns (args_without_ffmpeg, output_path, duration_s, notes)."""
    meta = meta or pt._probe(src)
    s = dict(settings)
    dur = float(meta.get("duration") or 0)
    ss, tt, length = trim_args(meta, s.get("range"), dur)
    v = pt._vs(meta) or {}
    a = pt._as(meta)
    notes = []

    # frame rate (exact rational strings; optional platform cap)
    fps = tb.rate_str(s.get("fps"))  # always "num/den" or an integer string, never a float
    src_fps = _src_fps(meta)
    if not fps and s.get("fps_cap") and src_fps and src_fps > s["fps_cap"] + 0.5:
        fps = tb.rate_str(s["fps_cap"])
        notes.append(f"Frame rate capped at {s['fps_cap']} fps for this platform.")
    out_fps = _fps_value(fps) or src_fps or 30

    # resolution + fit
    res = s.get("res")
    filters = []
    if res:
        w, h = res
        fit = s.get("fit", "Fit (bars)")
        if fit.startswith("Fill"):
            filters.append(f"scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h}")
        elif fit.startswith("Stretch"):
            filters.append(f"scale={w}:{h}")
        else:
            filters.append(f"scale={w}:{h}:force_original_aspect_ratio=decrease,pad={w}:{h}:(ow-iw)/2:(oh-ih)/2:color=black")
        out_h = min(w, h)  # quality tier follows the short side (1080x1920 vertical = a 1080p tier)
    else:
        out_h = min(int(v.get("height") or 1080), int(v.get("width") or 1920))
    if fps:
        filters.append(f"fps={fps}")
    codec = s.get("codec", "H.264")
    prores = codec.startswith("ProRes")
    filters.append("setsar=1")
    filters.append("format=yuv422p10le" if prores else "format=yuv420p")

    # video encoder + rate control
    q = s.get("quality", "Platform bitrate")
    a_kbps = {"AAC 384 kbps": 384, "AAC 320 kbps": 320, "AAC 192 kbps": 192, "AAC 128 kbps": 128}.get(s.get("audio"), 0)
    venc = []
    ext = "mov" if prores else "mp4"
    if prores:
        venc = ["-c:v", "prores_ks", "-profile:v", "3", "-vendor", "apl0"]
    else:
        from kaiyou import hwenc
        fam = "h264" if codec.startswith("H.264") else "hevc" if codec.startswith("HEVC") else "av1"
        enc, vendor = hwenc.pick(fam, "cpu" if s.get("force_cpu") else s.get("encoder"))
        hw = enc if vendor != "cpu" else None
        venc = ["-c:v", enc]
        if fam == "h264":
            venc += ["-profile:v", "high"] + (["-bf", "2"] if vendor in ("cpu", "nvidia") else [])
            venc += [] if hw else ["-preset", "medium"]
        elif fam == "hevc":
            venc += ([] if hw else ["-preset", "medium"]) + ["-tag:v", "hvc1"]  # plays in Apple/QuickTime players
        elif not hw:
            venc += ["-preset", "8"] if enc == "libsvtav1" else ["-cpu-used", "6", "-row-mt", "1"]
            notes.append("AV1 is encoded on the CPU here (needs RTX 40, Radeon RX 7000 or Intel Arc for GPU AV1) "
                         "- expect a slow export.")
        notes.append(f"Video encoder: {hwenc.LABEL[vendor]} ({enc})")
        crf = {"High (visually lossless)": 17, "Balanced": 21, "Small file": 26}
        if q == "Platform bitrate":
            mbps = youtube_bitrate(out_h, out_fps)
            if codec.startswith("HEVC"):
                mbps = round(mbps * 0.65, 1)
            venc += hwenc.rate_args(enc, "vbr", kbps=int(mbps * 1000), max_kbps=int(mbps * 1500))
            notes.append(f"Bitrate {mbps} Mbps (YouTube's recommendation for {out_h}p at {out_fps:.3g} fps)")
        elif q == "Target size (MB)":
            size = float(s.get("size_mb") or 19)
            total_kbps = size * 8 * 1000 / length * 0.96  # 4% container + safety margin
            ceiling = int(youtube_bitrate(out_h, out_fps) * 1000 * 1.25)  # no point going above platform quality
            vk = max(150, min(ceiling, int(total_kbps - a_kbps)))
            venc += hwenc.rate_args(enc, "cbr", kbps=vk)
            notes.append(f"Stays under {size:g} MB: video {vk} kbps over {length:.1f} s")
            if vk < 1500 and res and res[1] > 720:  # too few bits for 1080p: step down so it still looks clean
                filters[0] = filters[0].replace(f"{res[0]}:{res[1]}", f"{res[0] * 720 // res[1]}:720")
                notes.append("Low bitrate - output reduced to 720p so it stays sharp")
        else:
            venc += hwenc.rate_args(enc, "quality", quality=crf.get(q, 21))
        venc += ["-g", str(int(round(out_fps * 2))), "-colorspace", "bt709", "-color_primaries", "bt709",
                 "-color_trc", "bt709", "-movflags", "+faststart"]

    # audio
    aud = s.get("audio", "AAC 384 kbps")
    aenc = []
    if not a or aud == "No audio":
        aenc = ["-an"]
    elif aud == "Copy original" and not s.get("loudnorm"):
        aenc = ["-c:a", "copy"] if not prores else ["-c:a", "pcm_s24le"]
    elif prores:
        aenc = ["-c:a", "pcm_s24le", "-ar", "48000"]
    else:
        aenc = ["-c:a", "aac", "-b:a", f"{a_kbps or 320}k", "-ar", "48000", "-ac", "2"]
    if s.get("loudnorm") and aenc[0] != "-an":
        aenc = ["-af", "loudnorm=I=-14:TP=-1:LRA=11"] + aenc
        notes.append("Audio normalized to -14 LUFS / -1 dBTP")

    args = ["-ss", ss, "-i", src, "-t", tt, "-map", "0:v:0", "-map", "0:a:0?",
            "-vf", ",".join(filters)] + venc + aenc
    out = out_path(src, s.get("label") or codec, ext)
    return args, out, length, notes


def build_audio(src, preset, settings=None, meta=None):
    meta = meta or pt._probe(src)
    s = settings or {}
    ext, enc = AUDIO_PRESETS[preset]
    dur = float(meta.get("duration") or 0)
    ss, tt, length = trim_args(meta, s.get("range"), dur)
    af = ["-af", "loudnorm=I=-14:TP=-1:LRA=11"] if s.get("loudnorm") else []
    return (["-ss", ss, "-i", src, "-t", tt, "-vn", "-map", "0:a:0"] + af + enc,
            out_path(src, preset, ext), length, [])


_enc_cache = {}


def _has_encoder(name):
    if name not in _enc_cache:
        ff = pt._find_tool("ffmpeg")
        try:
            out = subprocess.run([ff, "-hide_banner", "-encoders"], capture_output=True, text=True, timeout=20,
                                 creationflags=NO_WINDOW).stdout
        except Exception:
            out = ""
        _enc_cache[name] = f" {name} " in out
    return _enc_cache[name]


def _learn_encode(args, ok, seconds):
    """Tell the learning layer which encoder just worked or failed (names only, no paths)."""
    try:
        from kaiyou import learn
        enc = args[args.index("-c:v") + 1] if "-c:v" in args else "?"
        learn.note("export", "encode", ok, seconds, encoder=enc)
    except Exception:
        pass


def run_ffmpeg(args, out, length, cancel=None):
    """Run ffmpeg; yields progress strings; last yield is the final message. Writes to a temp name, renames on success."""
    ff = pt._find_tool("ffmpeg")
    if not ff:
        yield "ffmpeg isn't installed: winget install -e --id Gyan.FFmpeg"
        return
    tmp = out + ".partial" + os.path.splitext(out)[1]
    cmd = [ff, "-nostdin", "-hide_banner", "-v", "error", "-y"] + args + ["-progress", "pipe:1", tmp]
    t0 = time.time()
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                         creationflags=NO_WINDOW | BELOW_NORMAL)
    owned.track(p)
    last = 0
    try:
        for line in p.stdout:
            if cancel is not None and cancel.is_set():
                p.kill()
                yield "Export cancelled."
                return
            if line.startswith("out_time_us=") or line.startswith("out_time_ms="):
                try:
                    secs = int(line.split("=")[1]) / 1e6
                except ValueError:
                    continue
                pct = int(min(99, secs / length * 100)) if length else 0
                if pct >= last + 5:
                    last = pct
                    yield f"Exporting... {pct}%"
        p.wait()
        err = p.stderr.read()
    finally:
        if p.poll() is None:
            p.kill()
    if p.returncode != 0 or not os.path.exists(tmp):
        try:
            os.remove(tmp)
        except OSError:
            pass
        # a GPU encoder can pass the test yet fail on a real file (driver, size limits): retry once on the CPU
        _learn_encode(args, False, time.time() - t0)
        from kaiyou import hwenc
        cleaned = hwenc.cpu_fallback(args)
        if cleaned is not None:
            yield "GPU encoder failed - retrying on the CPU..."
            yield from run_ffmpeg(cleaned, out, length, cancel)
            return
        yield f"Export failed: {(err or 'unknown error').strip().splitlines()[-1][:300] if err else 'unknown error'}"
        return
    os.replace(tmp, out)
    _learn_encode(args, True, time.time() - t0)
    mb = os.path.getsize(out) / 1e6
    yield f"Saved {out}  ({mb:.1f} MB in {time.time() - t0:.0f} s)"


# ------------------------------------------------------------------ /export command (chat)
COMMANDS = {"export": {"usage": "/export <file> [preset name]  ·  /export presets",
                       "desc": "Export a video/audio file with a platform preset (YouTube, Shorts, Discord 20 MB...)",
                       "group": "Media"}}


def _match_preset(text):
    t = text.lower()
    for name in list(PRESETS) + list(AUDIO_PRESETS):
        if t and (t in name.lower() or name.lower().startswith(t)):
            return name
    keys = {"youtube": "YouTube 1080p", "yt": "YouTube 1080p", "4k": "YouTube 4K", "shorts": "Shorts / TikTok / Reels (9:16)",
            "tiktok": "Shorts / TikTok / Reels (9:16)", "reels": "Shorts / TikTok / Reels (9:16)",
            "discord": "Discord (free, 20 MB)", "nitro": "Discord Nitro Basic (50 MB)", "twitter": "X / Twitter 1080p",
            "x": "X / Twitter 1080p", "prores": "Editing intermediate (ProRes 422 HQ)", "master": "Master (high quality)",
            "wav": "WAV 48 kHz / 24-bit", "mp3": "MP3 320 kbps", "instagram": "Instagram portrait (4:5)",
            "square": "Instagram square (1:1)"}
    return keys.get(t.split()[0]) if t else None


def run_command(name, args=""):
    toks = pt._tokens(args or "")
    if not toks or toks[0].lower() == "presets":
        lines = ["## Export presets", *[f"- **{n}**" for n in PRESETS], "", "Audio: " + ", ".join(AUDIO_PRESETS),
                 "", "Example: `/export \"C:\\Videos\\clip.mp4\" shorts` · or open the Editor (rail icon or Ctrl+E) for every setting."]
        return {"text": "\n".join(lines), "needs_confirm": False, "confirm_cmd": None}
    src, rest = pt._take_path(toks)
    if not os.path.isfile(src):
        return {"text": f"File not found: `{src}`", "needs_confirm": False, "confirm_cmd": None}
    preset = _match_preset(" ".join(rest)) or "YouTube 1080p"
    if preset in AUDIO_PRESETS:
        a, out, length, notes = build_audio(src, preset)
    else:
        a, out, length, notes = build(src, dict(PRESETS[preset], label=preset))

    def gen():
        yield f"{preset}\n" + "".join(f"- {n}\n" for n in notes)
        for msg in run_ffmpeg(a, out, length):
            yield msg + "\n"
    return gen()



def run(name, args=""):
    """Command-module contract (see docs/architecture/ARCHITECTURE.md)."""
    try:
        return run_command(name, args)
    except Exception as e:
        return {"text": f"Export error: {type(e).__name__}: {e}", "needs_confirm": False, "confirm_cmd": None}
