import gzip
import io
import json
import os
import shutil
import subprocess
import sys
import time
import zipfile

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from kaiyou import powertools as pt  # noqa: E402
from kaiyou import journal  # noqa: E402

FF = pt._find_tool("ffmpeg")
needs_ff = pytest.mark.skipif(not FF, reason="ffmpeg not available")


def out(res):
    if isinstance(res, dict):
        return res["text"]
    return "".join(res)


@pytest.fixture(autouse=True)
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("KAIYOU_HOME", str(tmp_path / "KaiYou"))
    monkeypatch.setenv("KAIYOU_NO_NVENC", "1")
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setenv("USERPROFILE", str(tmp_path / "home"))
    os.makedirs(tmp_path / "home", exist_ok=True)
    pt.PIL_DISABLED = False
    yield tmp_path


@pytest.fixture(scope="session")
def media(tmp_path_factory):
    if not FF:
        pytest.skip("no ffmpeg")
    d = tmp_path_factory.mktemp("media")
    v = str(d / "clip.mp4")
    subprocess.run([FF, "-v", "error", "-f", "lavfi", "-i", "testsrc=d=3:s=320x240:r=25", "-f", "lavfi", "-i",
                    "sine=f=440:d=3", "-vf", "noise=alls=30:allf=t", "-c:v", "libx264", "-crf", "18", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", v], check=True)
    v2 = str(d / "other.mp4")
    subprocess.run([FF, "-v", "error", "-f", "lavfi", "-i", "testsrc=d=2:s=160x120:r=30", "-c:v", "libx264",
                    "-pix_fmt", "yuv420p", v2], check=True)
    click = str(d / "click.wav")
    subprocess.run([FF, "-v", "error", "-f", "lavfi", "-i",
                    "aevalsrc='if(lt(mod(t\\,0.5)\\,0.02)\\,sin(2*PI*1000*t)\\,0)':s=44100:d=12", click], check=True)
    quiet = str(d / "quiet.wav")
    subprocess.run([FF, "-v", "error", "-f", "lavfi", "-i", "sine=f=220:d=6", "-af", "volume=0.05", quiet], check=True)
    return {"dir": d, "v": v, "v2": v2, "click": click, "quiet": quiet}


def fresh(media, tmp_path, key):
    p = tmp_path / os.path.basename(media[key])
    shutil.copy(media[key], p)
    return str(p)


# ------------------------------------------------------------------ parsing helpers
def test_tokens_and_paths(tmp_path):
    d = tmp_path / "My Videos"
    d.mkdir()
    f = d / "a b.mp4"
    f.write_bytes(b"x")
    p, rest = pt._take_path(pt._tokens(f"{f} 0:05 0:10"))
    assert p == str(f) and rest == ["0:05", "0:10"]
    p, rest = pt._take_path(pt._tokens(f'"{f}" yes'))
    assert p == str(f) and rest == ["yes"]
    assert pt._parse_time("1:30") == 90 and pt._parse_time("1m5s") == 65 and pt._parse_time("x") is None
    assert pt._atempo(4) == "atempo=2,atempo=2"


# ------------------------------------------------------------------ video
@needs_ff
def test_video_info_both_probes(media, monkeypatch):
    t = out(pt.run("video", f"info {media['v']}"))
    assert "320x240" in t and "aac" in t
    monkeypatch.setattr(pt, "_find_tool", lambda n: None if n == "ffprobe" else FF)
    m = pt._probe(media["v"])
    assert pt._vs(m)["width"] == 320 and abs(m["duration"] - 3) < 0.2 and pt._as(m)



def _ok(text):
    """A tool reply that reports success (failures say "failed", "Couldn't" or "needs")."""
    low = (text or "").lower()
    return bool(low.strip()) and not any(w in low for w in ("failed", "couldn't", "needs a", "error"))


@needs_ff
def test_video_ops(media, tmp_path):
    src = fresh(media, tmp_path, "v")
    t = out(pt.run("video", f"trim {src} 0.5 2"))
    assert _ok(t)
    trimmed = tmp_path / "clip_trim.mp4"
    assert trimmed.exists() and pt._probe(str(trimmed))["duration"] < 2.5
    assert _ok(out(pt.run("video", f"trim {src} 0.5 +1 exact")))
    assert _ok(out(pt.run("video", f"convert {src} mkv"))) and (tmp_path / "clip.mkv").exists()
    t = out(pt.run("video", f"compress {src} 0.15"))
    assert _ok(t), t
    small = tmp_path / "clip_small.mp4"
    assert small.stat().st_size <= 0.15e6 * 1.15
    assert _ok(out(pt.run("video", f"gif {src} 0 1"))) and (tmp_path / "clip.gif").exists()
    assert _ok(out(pt.run("video", f"audio {src} mp3"))) and (tmp_path / "clip.mp3").exists()
    assert _ok(out(pt.run("video", f"speed {src} 2")))
    assert pt._probe(str(tmp_path / "clip_speed2x.mp4"))["duration"] < 2
    assert _ok(out(pt.run("video", f"resize {src} 120x90")))
    assert pt._vs(pt._probe(str(tmp_path / "clip_120x90.mp4")))["width"] == 120
    assert _ok(out(pt.run("video", f"rotate {src} 90")))
    assert pt._vs(pt._probe(str(tmp_path / "clip_rot90.mp4")))["width"] == 240
    assert _ok(out(pt.run("video", f"crop {src} 100x100")))
    assert _ok(out(pt.run("video", f"frames {src} 1")))
    assert len(os.listdir(tmp_path / "clip_frames")) >= 3
    # never overwrites: a second trim gets a new name, original untouched
    size0 = os.path.getsize(src)
    out(pt.run("video", f"trim {src} 0 1"))
    assert (tmp_path / "clip_trim (2).mp4").exists() and os.path.getsize(src) == size0


@needs_ff
def test_video_merge(media, tmp_path):
    a = fresh(media, tmp_path, "v")
    b = str(tmp_path / "copy.mp4")
    shutil.copy(a, b)
    t = out(pt.run("video", f"merge {a} {b}"))
    assert "losslessly" in t and _ok(t)
    assert abs(pt._probe(str(tmp_path / "clip_merged.mp4"))["duration"] - 6) < 0.5
    c = fresh(media, tmp_path, "v2")
    t = out(pt.run("video", f"merge {a} {c}"))
    assert "re-encoding" in t and _ok(t), t


@needs_ff
def test_video_missing_and_errors(tmp_path):
    assert "not found" in out(pt.run("video", "info /nope/x.mp4"))
    assert "actions" in out(pt.run("video", ""))


# ------------------------------------------------------------------ audio
@needs_ff
def test_audio(media, tmp_path):
    src = fresh(media, tmp_path, "click")
    t = out(pt.run("audiofx", f"info {src}"))
    assert "LUFS" in t
    t = out(pt.run("audiofx", f"bpm {src}"))
    assert "BPM" in t and ("120" in t or "119" in t or "121" in t), t
    q = fresh(media, tmp_path, "quiet")
    t = out(pt.run("audiofx", f"normalize {q} -14"))
    assert _ok(t), t
    L = pt._loudness(str(tmp_path / "quiet_norm-14.wav"))
    assert abs(float(L["input_i"]) + 14) < 1.5
    assert _ok(out(pt.run("audiofx", f"convert {src} mp3")))
    assert _ok(out(pt.run("audiofx", f"fade {src} 1 1")))
    assert _ok(out(pt.run("audiofx", f"mono {src}")))
    assert _ok(out(pt.run("audio", f"trim {src} 1 3")))


# ------------------------------------------------------------------ photo
def _make_jpeg_with_gps(path):
    from PIL import Image
    im = Image.new("RGB", (64, 48), (200, 30, 30))
    ex = Image.Exif()
    ex[271] = "Canon"
    ex[272] = "EOS"
    ex[274] = 6
    ex[0x8825] = {2: (41.0, 30.0, 0.0)}  # Older Pillow returns a detached dict for a missing IFD.
    im.save(path, quality=90, exif=ex)


@pytest.mark.parametrize("use_pil", [True, False])
def test_photo_ops(tmp_path, use_pil):
    pytest.importorskip("PIL")
    from PIL import Image
    if not use_pil and not FF:
        pytest.skip("no ffmpeg")
    pt.PIL_DISABLED = not use_pil
    src = tmp_path / "pic.png"
    Image.new("RGBA", (200, 100), (10, 120, 200, 255)).save(src)
    assert _ok(out(pt.run("photo", f"resize {src} 100")))
    assert Image.open(tmp_path / "pic_resized.png").size == (100, 50)
    assert _ok(out(pt.run("photo", f"convert {src} jpg")))
    assert Image.open(tmp_path / "pic.jpg").format == "JPEG"
    for act in ("rotate", "flip", "grayscale", "sharpen", "brighten 1.3", "upscale 2x", "compress 70", "crop 50x50+10+10"):
        t = out(pt.run("photo", f"{act.split()[0]} {src} {' '.join(act.split()[1:])}"))
        assert _ok(t), (act, t)
    assert Image.open(tmp_path / "pic_rotate.png").size == (100, 200)
    assert Image.open(tmp_path / "pic_2x.png").size == (400, 200)
    if use_pil:
        assert _ok(out(pt.run("photo", f"watermark {src} © me")))
    # batch
    d = tmp_path / "batch"
    d.mkdir()
    for i in range(3):
        Image.new("RGB", (40, 40)).save(d / f"{i}.png")
    t = out(pt.run("photo", f"convert {d} webp"))
    assert "3 done" in t
    assert len(os.listdir(d / "kaiyou_convert")) == 3


def test_photo_strip_lossless(tmp_path):
    pytest.importorskip("PIL")
    from PIL import Image
    src = tmp_path / "gps.jpg"
    _make_jpeg_with_gps(src)
    assert "GPS" in out(pt.run("photo", f"info {src}"))
    t = out(pt.run("photo", f"strip {src}"))
    assert "lossless" in t
    clean = tmp_path / "gps_clean.jpg"
    ex = Image.open(clean).getexif()
    assert not ex.get_ifd(0x8825) and 271 not in ex and ex.get(274) == 6
    assert Image.open(clean).tobytes() == Image.open(src).tobytes()
    assert "GPS" not in out(pt.run("photo", f"info {clean}"))
    png = tmp_path / "t.png"
    from PIL import PngImagePlugin
    info = PngImagePlugin.PngInfo()
    info.add_text("Author", "secret")
    Image.new("RGB", (8, 8)).save(png, pnginfo=info)
    out(pt.run("photo", f"strip {png}"))
    assert b"secret" not in (tmp_path / "t_clean.png").read_bytes()
    assert Image.open(tmp_path / "t_clean.png").size == (8, 8)


# ------------------------------------------------------------------ organize / dupes / revert
def _mk(d, names, size=2048):
    d.mkdir(parents=True, exist_ok=True)
    old = time.time() - 3600
    for n in names:
        p = d / n
        p.write_bytes(os.urandom(size))
        os.utime(p, (old, old))


def test_organize_preview_then_yes_then_revert(tmp_path):
    d = tmp_path / "dl"
    _mk(d, ["a.jpg", "b.mp4", "c.wav", "beat.flp", "doc.pdf", "setup.exe", "x.zip", "drum stems.zip", "z.weird",
            "half.crdownload", "link.lnk"])
    res = pt.run("organize", str(d))
    assert res["needs_confirm"] and res["confirm_cmd"].endswith("yes")
    assert (d / "a.jpg").exists()  # nothing moved without yes
    res = pt.run("organize", res["confirm_cmd"][len("/organize "):])
    assert "Moved 9" in res["text"], res["text"]
    assert (d / "Images" / "a.jpg").exists() and (d / "Music Projects" / "drum stems.zip").exists()
    assert (d / "Music Projects" / "beat.flp").exists() and (d / "Other" / "z.weird").exists()
    assert (d / "half.crdownload").exists() and (d / "link.lnk").exists()
    journal.revert("last")
    assert (d / "a.jpg").exists() and not (d / "Images").exists()


def test_organize_refuses_system():
    system_dir = os.environ.get("WINDIR", r"C:\Windows") if os.name == "nt" else "/etc"
    assert "protected" in pt.run("organize", system_dir)["text"]
    assert "protected" in pt.run("organize", os.path.expanduser("~"))["text"]


def test_name_clash(tmp_path):
    d = tmp_path / "f"
    _mk(d, ["a.jpg"])
    _mk(d / "Images", ["a.jpg"])
    pt.run("organize", f"{d} yes")
    assert (d / "Images" / "a (2).jpg").exists()


def test_dupes_quarantine_revert(tmp_path, monkeypatch):
    d = tmp_path / "music"
    _mk(d, ["one.wav"], 5000)
    shutil.copy(d / "one.wav", d / "one copy.wav")
    (d / "sub").mkdir()
    shutil.copy(d / "one.wav", d / "sub" / "one.wav")
    (d / "tiny1").write_bytes(b"x" * 10)
    (d / "tiny2").write_bytes(b"x" * 10)
    _mk(d, ["unique.bin"], 5000)
    loop = d / "loop"
    try:
        os.symlink(d, loop, target_is_directory=True)
    except OSError as exc:
        if getattr(exc, "winerror", None) not in (5, 1314):
            raise
        # Exercise the walker's reparse-point exclusion without symlink privileges.
        loop.mkdir()
        shutil.copy(d / "one.wav", loop / "one.wav")
        is_reparse = pt._is_reparse
        monkeypatch.setattr(pt, "_is_reparse", lambda entry: entry.path == str(loop) or is_reparse(entry))
    res = pt.run("dupes", str(d))
    assert res["needs_confirm"] and "2 extra" in res["text"], res["text"]
    assert len(os.listdir(d)) >= 5
    res = pt.run("dupes", f"{d} yes")
    assert "Moved 2" in res["text"]
    assert (d / "one.wav").exists() and (d / "tiny2").exists()
    q = pt.run("quarantine", "")["text"]
    assert "2 files" in q
    journal.revert("last")
    assert (d / "one copy.wav").exists() and (d / "sub" / "one.wav").exists()
    res = pt.run("quarantine", "empty")
    assert "empty" in res["text"].lower()


def test_quarantine_empty_needs_yes(tmp_path):
    d = tmp_path / "x"
    _mk(d, ["a.bin"])
    shutil.copy(d / "a.bin", d / "b.bin")
    pt.run("dupes", f"{d} yes")
    res = pt.run("quarantine", "empty")
    assert res["needs_confirm"]
    assert os.listdir(os.path.join(os.environ["KAIYOU_HOME"], "quarantine"))
    pt.run("quarantine", "empty yes")
    assert not os.listdir(os.path.join(os.environ["KAIYOU_HOME"], "quarantine"))


def test_autosort(tmp_path):
    dl = tmp_path / "home" / "Downloads"
    _mk(dl, ["song.mp3", "pic.png", "new.part"])
    res = pt.run("autosort", "on")
    assert res["needs_confirm"] and not pt._autosort_cfg()["enabled"]
    pt.run("autosort", "on yes")
    assert pt._autosort_cfg()["enabled"]
    fresh_file = dl / "fresh.pdf"
    fresh_file.write_bytes(b"x" * 2000)  # modified just now: must wait
    pt._IDLE["last"] = 0
    alert = pt.on_idle(None)
    assert alert and "Sorted 2" in alert
    assert (dl / "Audio" / "song.mp3").exists() and fresh_file.exists() and (dl / "new.part").exists()
    journal.revert("last")
    assert (dl / "song.mp3").exists()
    pt.run("autosort", "off")
    assert not pt._autosort_cfg()["enabled"]


# ------------------------------------------------------------------ backup
def test_backup_and_rotation(tmp_path):
    import sqlite3
    home = os.environ["KAIYOU_HOME"]
    os.makedirs(os.path.join(home, "data"), exist_ok=True)
    con = sqlite3.connect(os.path.join(home, "data", "nova.db"))
    con.execute("create table t(x)")
    con.execute("insert into t values (42)")
    con.commit()
    extra = tmp_path / "proj"
    _mk(extra, ["song.flp"])
    pt.run("backup", f"add {extra}")
    t = out(pt.run("backup", "now"))
    assert _ok(t), t
    zips = [z for z in os.listdir(os.path.join(home, "backups")) if z.endswith(".zip")]
    names = zipfile.ZipFile(os.path.join(home, "backups", zips[0])).namelist()
    assert "data/nova.db" in names and "folders/proj/song.flp" in names
    con.close()
    bdir = os.path.join(home, "backups")
    for i in range(9):
        p = os.path.join(bdir, f"kaiyou_backup_2020-01-0{i}_0000.zip")
        open(p, "wb").close()
        os.utime(p, (1e9 + i, 1e9 + i))
    pt.make_backup()
    assert len([z for z in os.listdir(bdir) if z.startswith("kaiyou_backup_")]) == 7
    pt._IDLE["last"] = 0
    import time as _t
    from kaiyou import polite
    polite._cache.update(t=_t.time() + 999, val=(True, "test"))  # idle backups are polite-gated; pretend the PC is free
    pt.on_idle(None)
    assert any(z.startswith("kaiyou_auto_") for z in os.listdir(bdir))


# ------------------------------------------------------------------ web / prices (no network)
LD = """<html><head><title>Shop</title><script type="application/ld+json">
{"@context":"https://schema.org","@type":"Product","name":"Focusrite Scarlett 2i2",
 "offers":{"@type":"Offer","price":"169.99","priceCurrency":"USD"}}</script></head><body>Buy now</body></html>"""
GRAPH = """<script type='application/ld+json'>{"@graph":[{"@type":"WebPage","name":"x"},
{"@type":["Product"],"name":"Monitor","offers":[{"@type":"AggregateOffer","lowPrice":"1.299,00","priceCurrency":"EUR"}]}]}</script>"""
META = """<html><head><meta property="og:title" content="Headphones"><meta property="product:price:amount" content="89.50">
<meta property="product:price:currency" content="GBP"></head></html>"""
MICRO = """<div><span itemprop="price" content="12.00">$12</span><meta itemprop="priceCurrency" content="USD"></div>"""
TEXT = """<html><body><p>Our price: $1,049.00</p><p>Related: $5.00 $7.00 $9.00</p></body></html>"""
AMBIG = """<html><body><p>$1 $2 $3 $4</p></body></html>"""


def test_extract_price():
    r = pt.extract_price(LD)
    assert r["price"] == 169.99 and r["currency"] == "USD" and r["method"] == "json-ld" and "Scarlett" in r["title"]
    r = pt.extract_price(GRAPH)
    assert r["price"] == 1299.0 and r["currency"] == "EUR"
    r = pt.extract_price(META)
    assert r["price"] == 89.5 and r["currency"] == "GBP" and r["method"] == "meta"
    r = pt.extract_price(MICRO)
    assert r["price"] == 12.0 and r["method"] == "microdata"
    r = pt.extract_price(TEXT)
    assert r["price"] == 1049.0 and r["method"] == "text"
    assert pt.extract_price(AMBIG) is None
    assert pt.extract_price("<html>no price</html>") is None


DDG = """<html><body>
<div class="result results_links result--ad"><a class="result__a" href="https://duckduckgo.com/y.js?ad_domain=x.com">AD</a></div>
<div class="result"><h2 class="result__title"><a rel="nofollow" class="result__a"
 href="//duckduckgo.com/l/?uddg=https%3A%2F%2Fexample.com%2Fa&amp;rut=abc">Example <b>A</b></a></h2>
<a class="result__snippet" href="//duckduckgo.com/l/?uddg=https%3A%2F%2Fexample.com%2Fa">Snippet about <b>A</b> for $19.99</a></div>
<div class="result"><a class="result__a" href="https://example.org/b">Example B</a>
<div class="result__snippet">Second snippet</div></div>
</body></html>"""


def test_parse_ddg():
    res = pt.parse_ddg(DDG)
    assert [r["url"] for r in res] == ["https://example.com/a", "https://example.org/b"]
    assert res[0]["title"] == "Example A" and "$19.99" in res[0]["snippet"] and res[1]["snippet"] == "Second snippet"


def _fake_fetch(pages):
    def f(url, timeout=10, max_bytes=0):
        for k, v in pages.items():
            if k in url:
                return url, "text/html; charset=utf-8", v
        raise OSError("offline")
    return f


def test_research_web_price_track(monkeypatch):
    article = "<html><head><title>A</title></head><body><article>" + "<p>Fact about the topic. </p>" * 50 + "</article></body></html>"
    monkeypatch.setattr(pt, "_fetch", _fake_fetch({"duckduckgo": DDG, "example.com/a": article, "example.org/b": LD}))
    r = pt.run("research", "topic")
    assert "[1]" in r["text"] and "Fact about" in r["llm_followup"] and "ONLY" in r["llm_followup"]
    r = pt.run("web", "https://example.com/a")
    assert "llm_followup" in r and "Fact about" in r["llm_followup"]
    r = pt.run("price", "scarlett")
    assert "unverified" in r["text"] and "$169.99" in r["text"]
    r = pt.run("track", "https://example.org/b 150")
    assert "Tracking" in r["text"]
    assert "$169.99" in pt.run("prices", "")["text"]
    # price drop -> alert from on_idle
    d = pt._prices_load()
    d["items"][0]["last_check"] = 0
    pt._prices_save(d)
    monkeypatch.setattr(pt, "_fetch", _fake_fetch({"example.org/b": LD.replace("169.99", "149.00")}))
    pt._IDLE["last"] = 0
    alert = pt.on_idle(None)
    assert alert and "target" in alert
    # blocked site -> no guessing
    monkeypatch.setattr(pt, "_fetch", _fake_fetch({}))
    assert "Couldn't" in pt.run("track", "https://blocked.example/x")["text"]
    assert "Stopped" in pt.run("untrack", "1")["text"]


def test_research_wikipedia_fallback(monkeypatch):
    wiki = {"opensearch": json.dumps(["q", ["Python (programming language)"], [], []]),
            "page/summary": json.dumps({"title": "Python", "extract": "Python is a language.",
                                        "content_urls": {"desktop": {"page": "https://en.wikipedia.org/wiki/Python"}}})}
    monkeypatch.setattr(pt, "_fetch", _fake_fetch({"duckduckgo": "<html>blocked</html>", **wiki}))
    r = pt.run("research", "python")
    assert "Wikipedia" in r["text"] and "Python is a language" in r["llm_followup"]


def test_fetch_gzip_and_scheme(monkeypatch):
    class Resp(io.BytesIO):
        headers = {"Content-Type": "text/html; charset=utf-8", "Content-Encoding": "gzip"}

        def geturl(self):
            return "https://x.com/"

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False
    monkeypatch.setattr(pt, "_urlopen", lambda req, timeout=10: Resp(gzip.compress("<p>héllo</p>".encode())))
    assert "héllo" in pt._fetch("https://x.com")[2]
    with pytest.raises(ValueError):
        pt._fetch("file:///etc/passwd")


# ------------------------------------------------------------------ activity / blender / misc
def test_activity_unsupported_on_linux():
    if pt.IS_WIN:
        pytest.skip("windows")
    assert "Windows-only" in pt.run("activity", "on")["text"]
    assert pt.activity_summary() == ""


def test_activity_summary_from_data():
    pt._act_save({"enabled": False, "days": {time.strftime("%Y-%m-%d"): {"fl64.exe": 120, "chrome.exe": 30}}})
    s = pt.activity_summary(7)
    assert "FL Studio 2.0 h" in s and "Chrome" in s


def test_blender(monkeypatch, tmp_path):
    monkeypatch.setattr(pt, "_find_blender", lambda: None)
    assert "winget" in pt.run("blender", "info")["text"]
    cmd = pt._blender_cmd("blender", "a.blend", "/o", (1, 10))
    assert cmd[:4] == ["blender", "-b", "-Y", "a.blend"] and cmd[-5:] == ["-s", "1", "-e", "10", "-a"]
    assert pt._blender_cmd("b", "a.blend", "/o", (5, 5))[-2:] == ["-f", "5"]


def test_contract():
    for name, spec in pt.COMMANDS.items():
        assert {"usage", "desc", "group"} <= set(spec)
        r = pt.run(name, "")
        assert isinstance(r, dict) or hasattr(r, "__iter__")
    assert "Unknown" in pt.run("nope", "")["text"]


@pytest.fixture(autouse=True)
def _pc_is_free():
    """Idle jobs are polite-gated (they wait while the PC is busy). These tests check the jobs themselves,
    so pretend the PC is free even when the test machine is loaded. (polite.py has its own tests.)"""
    import time as _t
    from kaiyou import polite
    polite._cache.update(t=_t.time() + 999, val=(True, "test"))
    yield
