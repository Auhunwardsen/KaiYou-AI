"""Learn from video and audio as text. Optional tools, installed only after the user said yes.

yt-dlp reads captions (or audio) of online videos; faster-whisper turns speech into text on the CPU. Both live in
`<KAIYOU_HOME>/tools/media` (removing that folder removes everything). The heavy work runs in a separate process that
exits afterwards, so memory is returned. Titles and text come from strangers: never in a command line or a path.
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time

MEDIA_EXT = frozenset({".mp4", ".mkv", ".mov", ".webm", ".avi", ".m4v", ".mp3", ".wav", ".m4a", ".flac", ".ogg",
                       ".opus", ".aac"})
MAX_SECONDS = 4 * 3600
MODEL = "base"
FLAGS = (0x08000000 | 0x00004000) if sys.platform == "win32" else 0  # no window + below-normal priority


class MediaError(Exception):
    """One plain sentence for the user."""


class Stopped(Exception):
    """The work was stopped and can be retried later; the message says why."""


def tools_dir():
    from kaiyou import config
    return os.path.join(config.home(), "tools", "media")


def ready():
    """Cheap: looks at files only. Nothing is imported or started."""
    d = tools_dir()
    try:
        with open(os.path.join(d, "ready.json"), encoding="utf-8") as f:
            mark = json.load(f)
    except (OSError, ValueError):
        return {"video_links": False, "speech": False}
    return {"video_links": bool(mark.get("video_links")) and os.path.isfile(os.path.join(d, "yt_dlp", "__init__.py")),
            "speech": bool(mark.get("speech")) and os.path.isdir(os.path.join(d, "faster_whisper"))
            and os.path.isfile(os.path.join(d, "models", MODEL, "model.bin"))}


def setup_text():
    return ("KaiYou can learn from videos, audio and PDF files as text. For that it would install optional tools:\n"
            "- yt-dlp (about 25 MB): reads the captions of online videos, or their audio when there are none.\n"
            "- faster-whisper (about 300 MB with its libraries) and the speech model 'base' (about 150 MB): turns "
            "speech into text on your processor, so graphics memory stays free for games.\n"
            "- pypdf (under 1 MB): reads PDF files.\n"
            f"Download: about 470 MB in total, into {tools_dir()}. Nothing goes into your own Python. "
            "To remove everything, delete that folder.")


def _python():
    exe = sys.executable
    if exe.lower().endswith("pythonw.exe") and os.path.exists(exe[:-5] + ".exe"):
        exe = exe[:-5] + ".exe"
    return exe


def _launch(args, extra_path, cwd, log):
    """Start a tracked helper: no window, low priority, output into the open file `log`."""
    from kaiyou import owned
    app_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    env = dict(os.environ, PYTHONUTF8="1", PYTHONNOUSERSITE="1", PYTHONDONTWRITEBYTECODE="1",
               PYTHONPATH=os.pathsep.join([app_root] + ([extra_path] if extra_path else [])))
    return owned.track(subprocess.Popen([_python(), "-B"] + args, cwd=cwd, env=env, creationflags=FLAGS,
                                        stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT))


def _run(args, extra_path, cwd, stop=None):
    """Run a helper to its end; kill its whole tree when `stop()` gives a reason. Returns (exit code, output text)."""
    from kaiyou import owned
    logfile = os.path.join(cwd, "log.txt")
    with open(logfile, "wb") as log:
        proc = _launch(args, extra_path, cwd, log)
        try:
            while True:
                try:
                    proc.wait(timeout=1)
                    break
                except subprocess.TimeoutExpired:
                    why = stop() if stop else None
                    if why:
                        owned.kill_tree(proc)
                        raise Stopped(str(why))
        except BaseException:
            owned.kill_tree(proc)
            raise
    with open(logfile, "r", encoding="utf-8", errors="replace") as f:
        return proc.returncode, f.read()


def _work(kind, job, stop=None, extra_path=None):
    """Run `python -m kaiyou.media_text <kind> <job file> <result file>` and return its result dict."""
    tmp = tempfile.mkdtemp(prefix="kaiyou_media_")
    try:
        jobf, outf = os.path.join(tmp, "job.json"), os.path.join(tmp, "out.json")
        with open(jobf, "w", encoding="utf-8") as f:
            json.dump(dict(job, tools=extra_path or tools_dir()), f)
        _run(["-m", "kaiyou.media_text", kind, jobf, outf], extra_path or tools_dir(), tmp, stop)
        try:
            with open(outf, encoding="utf-8") as f:
                res = json.load(f)
        except (OSError, ValueError):
            raise MediaError("The speech tool stopped before it finished.") from None
        if res.get("error"):
            raise MediaError(str(res["error"]))
        return res
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def transcribe(path, stop=None):
    """Speech in an audio or video file as text: {"title", "text", "seconds", "language"}."""
    if not ready()["speech"]:
        raise MediaError("Speech to text is not set up yet.")
    if not isinstance(path, str) or not os.path.isfile(path):
        raise MediaError("That file was not found.")
    res = _work("_speech", {"path": os.path.abspath(path), "max_seconds": MAX_SECONDS}, stop)
    return {"title": os.path.splitext(os.path.basename(path))[0], "text": res["text"],
            "seconds": res["seconds"], "language": res.get("language", "")}


# ------------------------------------------------------------------ installing
def _ytdlp(args, cwd, stop=None):
    return _run(["-m", "yt_dlp", "--ignore-config", "--no-warnings", "--no-plugin-dirs"] + args, tools_dir(), cwd, stop)


def install():
    """Progress messages. Only call this after the user said yes. A failure ends with a message starting with
    "Setup failed" and leaves nothing marked as ready: all work happens in a sibling folder that is renamed at the end."""
    final = tools_dir()
    new, old = final + ".new", final + ".old"
    for d in (new, old):
        shutil.rmtree(d, ignore_errors=True)
    os.makedirs(new)
    try:
        yield "Installing the video and speech tools (about 300 MB)...\n"
        rc, _ = _run(["-m", "pip", "install", "--disable-pip-version-check", "--no-input", "--only-binary=:all:",
                      "--target", new, "yt-dlp", "faster-whisper", "av<17", "pypdf"], None, new)
        if rc:
            raise MediaError("the tools could not be downloaded")
        yield "Downloading the speech model (about 150 MB)...\n"
        _work("_model", {"dest": os.path.join(new, "models", MODEL)}, extra_path=new)
        with open(os.path.join(new, "ready.json"), "w", encoding="utf-8") as f:
            json.dump({"video_links": True, "speech": True, "model": MODEL, "time": time.time()}, f)
        if os.path.isdir(final):
            os.rename(final, old)
        os.rename(new, final)
        shutil.rmtree(old, ignore_errors=True)
        yield "Done. KaiYou can now learn from videos and audio.\n"
    except (MediaError, OSError, Stopped) as exc:
        shutil.rmtree(new, ignore_errors=True)
        if os.path.isdir(old) and not os.path.isdir(final):
            os.rename(old, final)
        yield f"Setup failed: {exc}. Nothing was installed.\n"
    finally:
        shutil.rmtree(new, ignore_errors=True)


# ------------------------------------------------------------------ online video
_ERRORS = (("sign in", "This video needs a login or an age check, which KaiYou does not bypass."),
           ("age", "This video needs a login or an age check, which KaiYou does not bypass."),
           ("private", "This video is private."),
           ("country", "This video is not available in your region."),
           ("drm", "This video is copy-protected, which KaiYou does not bypass."),
           ("unsupported url", "That link is not a video page KaiYou can read."),
           ("live", "Live streams cannot be learned from."))


def _plain_error(out):
    low = out.lower()
    for key, msg in _ERRORS:
        if re.search(r"\b" + key + r"\b", low):
            return msg
    return "That video could not be read."


def _url(url):
    url = url.strip() if isinstance(url, str) else ""
    if not re.fullmatch(r"https?://[^\s\x00-\x1f]{3,2000}", url, re.I):
        raise MediaError("That does not look like a web link.")
    return url


def _track(info, lang):
    """The one caption track to use: manual before automatic, original language or English."""
    want = [lang, "en"] if lang else ["en"]
    for key in ("subtitles", "automatic_captions"):
        have = info.get(key) or {}
        for w in want:
            for cand in (w, w + "-orig", *[k for k in have if k.split("-")[0] == w.split("-")[0]]):
                if cand in have and re.fullmatch(r"[A-Za-z0-9_-]{1,20}", cand):
                    return key, cand
    return None, None


def _audio_format(info):
    """(format id, estimated bytes) of the smallest audio-only format that is not tiny."""
    secs = info.get("duration") or 0
    best = None
    for f in info.get("formats") or []:
        if f.get("vcodec") not in (None, "none") or f.get("acodec") in (None, "none"):
            continue
        if not re.fullmatch(r"[\w.-]{1,40}", str(f.get("format_id", ""))):
            continue
        size = f.get("filesize") or f.get("filesize_approx") or int((f.get("abr") or f.get("tbr") or 64) * 125 * secs)
        if (f.get("abr") or 64) < 32:
            continue
        if best is None or size < best[1]:
            best = (str(f["format_id"]), size)
    if best:
        return best
    for f in info.get("formats") or []:  # many open video sites only have picture and sound in one file
        size = f.get("filesize") or f.get("filesize_approx") or int((f.get("tbr") or 0) * 125 * secs)
        if size and f.get("acodec") != "none" and re.fullmatch(r"[\w.-]{1,40}", str(f.get("format_id", ""))):
            if best is None or size < best[1]:
                best = (str(f["format_id"]), size)
    return best or ("worstaudio/worst", int(64 * 125 * secs))


def fetch_video(url, max_bytes, bytes_per_second, stop=None, reserve=None):
    """Text of an online video: captions if it has them, else its audio through speech to text.
    {"title", "url", "text", "kind": "captions" or "speech", "bytes"}. The video itself is never stored."""
    url = _url(url)
    state = ready()
    if not state["video_links"]:
        raise MediaError("Reading video links is not set up yet.")
    tmp = tempfile.mkdtemp(prefix="kaiyou_video_")
    try:
        base = ["--no-playlist"]
        rc, out = _ytdlp(base + ["-J", "--skip-download", "--", url], tmp, stop)
        try:
            info = json.loads(next(x for x in out.splitlines() if x.startswith("{")))
        except (ValueError, StopIteration):
            raise MediaError(_plain_error(out)) from None
        if info.get("is_live") or info.get("live_status") in ("is_live", "is_upcoming"):
            raise MediaError("Live streams cannot be learned from.")
        if (info.get("duration") or 0) > MAX_SECONDS:
            raise MediaError("That video is longer than 4 hours.")
        title = str(info.get("title") or "Video")[:200]
        limits = (["--limit-rate", str(int(bytes_per_second))] if bytes_per_second else []) \
            + ["--max-filesize", str(int(max_bytes))]
        key, track = _track(info, info.get("language"))
        if track:
            rc, out = _ytdlp(base + ["--skip-download", "--write-subs" if key == "subtitles" else "--write-auto-subs",
                                     "--sub-langs", track, "--sub-format", "vtt", "-o", "sub.%(ext)s", "--", url],
                             tmp, stop)
            for name in sorted(os.listdir(tmp)):
                if name.endswith(".vtt"):
                    with open(os.path.join(tmp, name), encoding="utf-8", errors="replace") as f:
                        raw = f.read()
                    from kaiyou import readers
                    text = readers.subtitle_text(raw).strip()
                    if text:
                        return {"title": title, "url": url, "text": text, "kind": "captions", "bytes": len(raw)}
        if not state["speech"]:
            raise MediaError("This video has no captions, and speech to text is not set up.")
        fmt, est = _audio_format(info)
        if est > max_bytes:
            raise MediaError("The audio of that video is larger than the download limit.")
        if reserve is not None and not reserve(est):
            raise Stopped("the daily download limit is reached")
        rc, out = _ytdlp(base + ["-f", fmt, "-o", "audio.%(ext)s"] + limits + ["--", url], tmp, stop)
        files = [n for n in os.listdir(tmp) if n.startswith("audio.") and not n.endswith(".part")]
        if rc or not files:
            raise MediaError("The audio of that video could not be downloaded.")
        audio = os.path.join(tmp, files[0])
        size = os.path.getsize(audio)
        res = transcribe(audio, stop)
        return {"title": title, "url": url, "text": res["text"], "kind": "speech", "bytes": size}
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


# ------------------------------------------------------------------ the helper process
def _mark(sec):
    sec = int(sec)
    return f"[{sec // 3600}:{sec // 60 % 60:02d}:{sec % 60:02d}]" if sec >= 3600 else f"[{sec // 60}:{sec % 60:02d}]"


def _speech(job):
    sys.path.insert(0, job["tools"])
    from faster_whisper import WhisperModel
    model = WhisperModel(os.path.join(job["tools"], "models", MODEL), device="cpu", compute_type="int8",
                         cpu_threads=min(4, os.cpu_count() or 1), local_files_only=True)
    segments, info = model.transcribe(job["path"], vad_filter=True)
    if info.duration > job["max_seconds"]:
        return {"error": "That recording is longer than 4 hours."}
    parts, nxt = [], 0
    for seg in segments:
        text = seg.text.strip()
        if not text:
            continue
        if seg.start >= nxt or not parts:
            parts.append(("\n" if parts else "") + _mark(seg.start))
            nxt = (int(seg.start) // 60 + 1) * 60
        parts.append(text)
    return {"text": " ".join(parts).strip(), "seconds": round(info.duration, 1), "language": info.language or ""}


def _model(job):
    sys.path.insert(0, job["tools"])
    from faster_whisper.utils import download_model
    download_model(MODEL, output_dir=job["dest"])
    return {}


def _main(argv):
    kind, jobf, outf = argv[:3]
    with open(jobf, encoding="utf-8") as f:
        job = json.load(f)
    try:
        res = {"_speech": _speech, "_model": _model}[kind](job)
    except Exception as exc:
        res = {"error": "The speech tool failed (%s)." % type(exc).__name__}
    with open(outf, "w", encoding="utf-8") as f:
        json.dump(res, f)


if __name__ == "__main__" and len(sys.argv) >= 4 and sys.argv[1] in ("_speech", "_model"):
    _main(sys.argv[1:])
