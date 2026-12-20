"""Tests for kaiyou/labs.py.  Run: python3 -m pytest tests/test_labs.py -q
No network: sockets/urlopen are mocked or point at a local fake server. ffmpeg tests skip if ffmpeg is missing.
"""
import json
import os
import re
import socket
import struct
import subprocess
import sys
import threading
import time
import urllib.error
import zipfile
import zlib
from datetime import date, datetime

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from kaiyou import labs  # noqa: E402


@pytest.fixture(autouse=True)
def home(tmp_path, monkeypatch):
    h = tmp_path / "kaiyou"
    monkeypatch.setenv("KAIYOU_HOME", str(h))
    monkeypatch.setenv("HOME", str(tmp_path / "userhome"))
    monkeypatch.setenv("USERPROFILE", str(tmp_path / "userhome"))
    monkeypatch.delenv("LOCALAPPDATA", raising=False)
    (tmp_path / "userhome").mkdir()
    return h


def _shape(r):
    assert isinstance(r, dict)
    assert {"text", "needs_confirm", "confirm_cmd"} <= set(r)
    assert isinstance(r["text"], str) and r["text"].strip()
    if r["needs_confirm"]:
        assert r["confirm_cmd"].startswith("/") and r["confirm_cmd"].endswith("yes")
    return r


# ------------------------------------------------------------------ contract
def test_commands_table_and_safe_defaults(monkeypatch):
    monkeypatch.setattr(labs, "dns_bench", lambda servers, *a, **k: {})
    monkeypatch.setattr(labs, "active_dns", lambda: None)
    monkeypatch.setattr(labs, "_tcp_latency", lambda host, n=5: (_ for _ in ()).throw(OSError("offline")))
    for name, meta in labs.COMMANDS.items():
        assert meta["usage"].startswith("/" + name) and meta["desc"] and meta["group"]
        _shape(labs.run(name, ""))
    assert "Unknown" in labs.run("nope")["text"]
    assert not set(labs.COMMANDS) & {"pc", "top", "clean", "beat", "video", "photo", "backup", "today", "revert"}


# ------------------------------------------------------------------ /typebeat
def test_typebeat_parse():
    p = labs.parse_typebeat("lil durk x future 140 C# minor drill prod=Kai_You")
    assert p["artists"] == ["Lil Durk", "Future"] and p["bpm"] == 140 and p["key"] == "C#m"
    assert p["style"] == "Drill" and p["prod"] == "Kai You"
    p = labs.parse_typebeat("Cardi B 150")
    assert p["artists"] == ["Cardi B"] and p["key"] is None and p["bpm"] == 150


def test_typebeat_kit():
    import random
    r = _shape(labs.typebeat("Lil Durk x Future 140 C#m drill", rnd=random.Random(3)))
    titles = re.findall(r"^\d\. `(.+?)` \((\d+)\)$", r["text"], re.M)
    assert len(titles) == 5
    for t, n in titles:
        assert "Lil Durk" in t and "Type Beat" in t and len(t) == int(n) <= 100
    assert titles[0][0].startswith("[FREE] Lil Durk x Future Type Beat - \"")
    tags = labs.build_tags(["Lil Durk", "Future"], "Drill", 140, "C#m")
    assert len(tags) == 30 and labs.tag_chars(tags) <= 500
    assert tags[0] == "lil durk x future type beat" and len(set(tags)) == len(tags)
    m = re.search(r"(\d+) tags, \*\*(\d+)/500\*\*", r["text"])
    assert m and int(m.group(2)) <= 500
    assert len(re.findall(r"^#\w+ #\w+ #\w+$", r["text"], re.M)) >= 1
    assert "alternative" in r["llm_followup"]
    saved = re.search(r"Saved for copy/paste: `(.+?)`", r["text"]).group(1)
    assert os.path.exists(saved)


def test_tag_limit_long_names():
    tags = labs.build_tags(["Kodak Black", "NBA YoungBoy", "Lil Baby"], "Dark Trap", 150, "Am", "Somebody")
    assert labs.tag_chars(tags) <= 500
    assert labs.tag_chars(["a b", "c"]) == 3 + 2 + 1 + 1


# ------------------------------------------------------------------ /cover
def test_cover_pillow(home, desktop_launches):
    pytest.importorskip("PIL")
    r = _shape(labs.cover('"Cold Nights" "KaiYou" neon'))
    png = re.search(r"PNG 3000x3000\*\* \(distributors\): `(.+?)`", r["text"]).group(1)
    assert labs.png_size(png) == (3000, 3000)
    from PIL import Image
    assert Image.open(png.replace(".png", ".jpg")).size == (3000, 3000)
    assert Image.open(png.replace(".png", "_yt.jpg")).size == (1280, 720)
    # never overwrites: same title again -> new file
    png2 = re.search(r"PNG 3000x3000\*\* \(distributors\): `(.+?)`", labs.cover('"Cold Nights" "KaiYou" neon')["text"]).group(1)
    assert png2 != png and os.path.exists(png)
    desktop_launches.startfile.assert_not_called()


def test_open_folder_is_quiet_only_in_tests(home, monkeypatch, desktop_launches):
    monkeypatch.setattr(labs, "IS_WIN", True)
    monkeypatch.setattr(os, "startfile", desktop_launches.startfile, raising=False)
    monkeypatch.delenv("KAIYOU_HEADLESS_TESTS", raising=False)
    assert not labs._open_folder(str(home))
    monkeypatch.delenv("KAIYOU_TEST_SESSION")
    monkeypatch.setenv("KAIYOU_HEADLESS_TESTS", "1")
    assert not labs._open_folder(str(home))
    desktop_launches.startfile.assert_not_called()
    monkeypatch.delenv("KAIYOU_HEADLESS_TESTS")
    assert labs._open_folder(str(home))
    desktop_launches.startfile.assert_called_once_with(str(home))


def test_cover_parse():
    assert labs.parse_cover("Cold Nights by Kai You grain seed=4") == ("Cold Nights", "Kai You", "grain", 4)
    assert labs.parse_cover("Midnight")[:3] == ("Midnight", "", "dark")


def test_cover_without_pillow(monkeypatch):
    monkeypatch.setitem(sys.modules, "PIL", None)
    r = _shape(labs.cover("Fallback Test minimal"))
    assert "pip install pillow" in r["text"]
    png = re.search(r"`(.+?\.png)`", r["text"]).group(1)
    assert labs.png_size(png) == (3000, 3000)


def test_png_writer_valid(tmp_path):
    p = str(tmp_path / "g.png")
    labs._png_gradient(p, 40, 30, [(0, 0, 0), (255, 0, 0), (255, 255, 255)])
    data = open(p, "rb").read()
    assert labs.png_size(p) == (40, 30)
    idat = data.index(b"IDAT")
    ln = struct.unpack(">I", data[idat - 4:idat])[0]
    raw = zlib.decompress(data[idat + 4:idat + 4 + ln])
    assert len(raw) == 30 * (1 + 40 * 3)
    assert raw[1:4] == b"\x00\x00\x00" and raw[-3:] == b"\xff\xff\xff"


# ------------------------------------------------------------------ ffmpeg: /loudness /master
def _tone(path, vol_db, secs=6):
    ff = labs._ffmpeg()
    subprocess.run([ff, "-hide_banner", "-loglevel", "error", "-y", "-f", "lavfi", "-i",
                    f"sine=frequency=110:duration={secs}:sample_rate=44100", "-af", f"volume={vol_db}dB",
                    "-ac", "2", "-c:a", "pcm_s16le", path], check=True, timeout=60)


needs_ffmpeg = pytest.mark.skipif(not labs._ffmpeg(), reason="ffmpeg not installed (pip install imageio-ffmpeg)")


@needs_ffmpeg
def test_loudness_and_compare(tmp_path):
    a, b = str(tmp_path / "my mix.wav"), str(tmp_path / "ref.wav")
    _tone(a, 0)
    _tone(b, 6)
    m = labs.measure(a)
    assert -40 < m["i"] < 0 and m["tp"] < 0
    r = _shape(labs.loudness(a))           # unquoted path with a space
    assert "LUFS" in r["text"]
    r = _shape(labs.loudness(f'"{a}" "{b}"'))
    d = float(re.search(r"\*\*([\d.]+) dB quieter\*\*", r["text"]).group(1))
    assert 5.0 < d < 7.0
    assert "not found" in labs.loudness(str(tmp_path / "nope.wav"))["text"]


@needs_ffmpeg
def test_master(tmp_path):
    src = str(tmp_path / "beat.wav")
    _tone(src, -12)
    before = os.path.getmtime(src)
    r = _shape(labs.master(f"{src} -14"))
    out = str(tmp_path / "beat_master.wav")
    assert os.path.exists(out) and os.path.getmtime(src) == before
    m = labs.measure(out)
    assert abs(m["i"] - (-14)) < 1.0 and m["tp"] <= -0.9
    assert "reference master" in r["text"] and "Before" in r["text"]
    labs.master(src)                       # never overwrites
    assert os.path.exists(str(tmp_path / "beat_master_2.wav"))
    assert not [f for f in os.listdir(tmp_path) if ".part" in f]
    assert "between -24 and -6" in labs.master(f"{src} -3")["text"]


# ------------------------------------------------------------------ /release /splitsheet /delaytime
def test_release(home):
    r = _shape(labs.release("Cold Nights", today=date(2026, 12, 18)))
    assert "Release day: **Friday Jan 15, 2027**" in r["text"]
    assert "3000x3000" in r["text"] and "ISRC" in r["text"] and "UPC" in r["text"]
    path = re.search(r"Saved: `(.+?)`", r["text"]).group(1)
    assert os.path.exists(path)


def test_release_detects_cover(home):
    d = home / "exports" / "covers"
    d.mkdir(parents=True)
    labs._png_gradient(str(d / "Cold_Nights_dark.png"), 3000, 3000, [(0, 0, 0), (9, 9, 9)])
    assert "[x] Cover art 3000x3000 found" in labs.release("Cold Nights")["text"]


def test_splitsheet_validation():
    with pytest.raises(ValueError, match="must total exactly 100"):
        labs.parse_splits('"Song" A:50 B:40')
    with pytest.raises(ValueError):
        labs.parse_splits('"Song" A:abc')
    t, people = labs.parse_splits('"Cold Nights" Kai_You:50:Producer Big_Mike:33.3 Jay:16.7')
    assert t == "Cold Nights" and people[0] == ("Kai You", 50.0, "Producer") and len(people) == 3
    assert labs.parse_splits("Cold Nights A:60 B:40")[0] == "Cold Nights"
    bad = labs.splitsheet('"Song" A:70 B:40')
    assert "110" in bad["text"] and not bad["needs_confirm"]
    ok = _shape(labs.splitsheet('"Song" A:70 B:30', today=date(2026, 12, 18)))
    assert ok["text"].count("Signature: ") == 2 and "December 18, 2026" in ok["text"]
    assert os.path.exists(re.search(r"Saved: `(.+?)`", ok["text"]).group(1))


def test_delaytime():
    t = labs.delaytime("120")["text"]
    assert "| 1/4 | 500.0 | 750.0 | 333.3 | 2.00 Hz |" in t
    assert "between" in labs.delaytime("1000")["text"]


# ------------------------------------------------------------------ /game
def test_game_scaffold(home):
    for kind in labs.TEMPLATES:
        r = _shape(labs.game(f"new {kind} My Game {kind}"))
        assert "F5" in r["text"]
        d = home / "exports" / "games" / labs._slug(f"My Game {kind}")
        proj = (d / "project.godot").read_text()
        assert "config_version=5" in proj and 'run/main_scene="res://main.tscn"' in proj
        for act in ("move_left", "move_right", "move_up", "move_down", "jump"):
            assert re.search(rf"^{act}=\{{", proj, re.M)
        assert proj.count("{") == proj.count("}")
        scene = (d / "main.tscn").read_text()
        head = re.match(r"\[gd_scene load_steps=(\d+) format=3\]", scene)
        n_res = len(re.findall(r"^\[(?:ext|sub)_resource ", scene, re.M))
        assert head and int(head.group(1)) == n_res + 1
        ids = set(re.findall(r'^\[(?:ext|sub)_resource [^\n]*id="([^"]+)"', scene, re.M))
        used = set(re.findall(r'(?:ExtResource|SubResource)\("([^"]+)"\)', scene))
        assert used <= ids
        names, paths = [], {"."}
        for name, parent in re.findall(r'^\[node name="([^"]+)" type="\w+"(?: parent="([^"]*)")?\]', scene, re.M):
            if parent:
                assert parent in paths, (name, parent)
                paths.add(name if parent == "." else f"{parent}/{name}")
            names.append(name)
        assert "Player" in names
        gd = (d / "player.gd").read_text()
        assert gd.startswith("extends CharacterBody") and "move_and_slide()" in gd and "\t" in gd
        assert not re.search(r"^ +\S", gd, re.M)          # GDScript indented with tabs only
        assert (d / "README.md").exists()
        if kind != "3d-starter":
            assert (d / "coin.gd").exists() and "CharacterBody2D" in scene
        else:
            assert "CharacterBody3D" in scene and "Camera3D" in scene
    assert "already exists" in labs.game("new top-down My Game top-down")["text"]
    assert "My_Game_top-down" in labs.game("list")["text"]
    assert "winget install" in labs.game("")["text"]


# ------------------------------------------------------------------ /dns
class FakeDNS(threading.Thread):
    """Answers every A query with 93.184.216.34, using name compression like real servers."""

    def __init__(self):
        super().__init__(daemon=True)
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.bind(("127.0.0.1", 0))
        self.sock.settimeout(0.2)
        self.port = self.sock.getsockname()[1]
        self.stop = False

    def run(self):
        while not self.stop:
            try:
                data, addr = self.sock.recvfrom(512)
            except socket.timeout:
                continue
            qid = data[:2]
            question = data[12:]
            ans = b"\xc0\x0c" + struct.pack(">HHIH", 1, 1, 60, 4) + socket.inet_aton("93.184.216.34")
            self.sock.sendto(qid + struct.pack(">HHHHH", 0x8180, 1, 1, 0, 0) + question + ans, addr)
        self.sock.close()


def test_dns_packet_and_parse():
    pkt = labs.dns_query_packet("www.example.com", 0x1234)
    assert pkt[:2] == b"\x12\x34" and b"\x03www\x07example\x03com\x00" in pkt and pkt.endswith(b"\x00\x01\x00\x01")
    with pytest.raises(ValueError):
        labs.dns_parse(b"\x00\x01" + b"\x81\x80" + b"\x00" * 8, 0x9999)


def test_dns_against_local_server():
    srv = FakeDNS()
    srv.start()
    try:
        ms, ips = labs.dns_time("127.0.0.1", "example.com", timeout=1.0, port=srv.port)
        assert ms is not None and ips == ["93.184.216.34"]
        res = labs.dns_bench({"Local": "127.0.0.1"}, ["a.com", "b.org", "c.net"], port=srv.port)
        assert res["Local"]["fails"] == 0 and res["Local"]["median"] is not None and res["Local"]["p90"] >= res["Local"]["median"]
        ms, err = labs.dns_time("127.0.0.1", "x.com", timeout=0.3, port=1)   # nothing listening
        assert ms is None
    finally:
        srv.stop = True
        srv.join(2)


def test_dns_recommendation(monkeypatch):
    monkeypatch.setattr(labs, "active_dns", lambda: {"idx": 5, "alias": "Ethernet", "servers": ["192.168.1.1"], "static": False})

    def bench(servers, *a, **k):
        med = {"Current #1": 60, "Cloudflare": 12, "Google": 20, "Quad9": 25}
        return {k: {"ip": v, "median": med[k], "p90": med[k] + 5, "fails": 0, "n": 10} for k, v in servers.items()}
    monkeypatch.setattr(labs, "dns_bench", bench)
    t = labs.dns("")["text"]
    assert "Cloudflare is 48 ms faster" in t and "/dns set cloudflare" in t

    def bench2(servers, *a, **k):
        return {k: {"ip": v, "median": 20, "p90": 25, "fails": 0, "n": 10} for k, v in servers.items()}
    monkeypatch.setattr(labs, "dns_bench", bench2)
    assert "no need to change" in labs.dns("bench")["text"]


def test_dns_set_never_acts_off_windows(monkeypatch):
    called = []
    monkeypatch.setattr(labs, "_elevated_ps", lambda s: called.append(s) or True)
    r = labs.dns("set cloudflare yes")
    if not labs.IS_WIN:
        assert "Windows-only" in r["text"] and not called
    assert "Usage" in labs.dns("set nothere")["text"]


def test_dns_restore_script():
    s = labs._dns_restore_script({"idx": 7, "servers": ["192.168.1.1", "8.8.4.4"], "static": True})
    assert "-InterfaceIndex 7 -ServerAddresses ('192.168.1.1','8.8.4.4')" in s
    assert "-ResetServerAddresses" in labs._dns_restore_script({"idx": 7, "servers": ["192.168.1.1"], "static": False})
    cmd = labs._elevated_undo_cmd("x")
    assert cmd[0] == "powershell" and "-Verb RunAs" in cmd[-1]


# ------------------------------------------------------------------ /shadercache
def test_shadercache_preview_then_clear_and_revert(tmp_path, monkeypatch):
    la = tmp_path / "AppData" / "Local"
    dx = la / "NVIDIA" / "DXCache"
    d3d = la / "D3DSCache" / "abc123"
    dx.mkdir(parents=True)
    d3d.mkdir(parents=True)
    for i in range(5):
        (dx / f"cache{i}.nvph").write_bytes(b"x" * 2000)
    (d3d / "shader.idx").write_bytes(b"y" * 500)
    monkeypatch.setenv("LOCALAPPDATA", str(la))
    r = _shape(labs.shadercache(""))
    assert "NVIDIA DirectX" in r["text"] and "Windows DirectX" in r["text"] and not r["needs_confirm"]
    r = _shape(labs.shadercache("clear"))
    assert r["needs_confirm"] and r["confirm_cmd"] == "/shadercache clear yes"
    assert len(os.listdir(dx)) == 5                       # preview never touches anything
    r = _shape(labs.shadercache("clear yes"))
    assert "Cleared" in r["text"] and os.listdir(dx) == [] and os.listdir(la / "D3DSCache") == []
    from kaiyou import journal
    e = journal.listing()[-1]
    assert e["kind"] == "shadercache" and e["undo"]["type"] == "moves"
    journal.revert(str(e["id"]))
    assert len(os.listdir(dx)) == 5 and (d3d / "shader.idx").exists()


def test_shadercache_none(monkeypatch):
    assert "No GPU shader caches" in labs.shadercache("clear yes")["text"]


# ------------------------------------------------------------------ /units
@pytest.mark.parametrize("q,expect", [
    ("212 F to C", 100.0), ("-40 C to F", -40.0), ("0 C to K", 273.15), ("98.6 °F to °C", 37.0),
    ("100 kPa to psi", 14.5037738), ("1 psi to kPa", 6.89475729), ("50 Nm to lbf·ft", 36.8781),
    ("1 lbf-ft to N·m", 1.35581795), ("1 GB to GiB", 0.931322575), ("1 GiB to MB", 1073.741824),
    ("120 km/h to mph", 74.5645), ("1 mi to km", 1.609344), ("3 ft to mm", 914.4), ("1 kWh to BTU", 3412.14163),
    ("2 hp to kW", 1.4913997), ("1 atm to bar", 1.01325), ("1 acre to m2", 4046.8564224), ("1 gal to L", 3.785411784),
    ("300 Mbps to MB/s", 37.5), ("3000 rpm to rad/s", 314.159265), ("10 MPa to ksi", 1.45037738),
    ("1 in3 to cm3", 16.387064), ("1 kN to kgf", 101.971621), ("60 min to h", 1.0), ("1 slug to kg", 14.59390294),
])
def test_units(q, expect):
    v, frm, to = re.match(r"(\S+) (.+) to (.+)", q).groups()
    out, _dim = labs.convert(float(v), frm, to)
    assert out == pytest.approx(expect, rel=1e-5)


def test_units_command():
    assert "**100 kPa = 14.5038 psi**" in labs.units("100 kPa to psi")["text"]
    assert "Can't convert" in labs.units("1 m to kg")["text"]
    assert "don't know" in labs.units("1 florp to m")["text"]
    assert "Usage" in labs.units("hello")["text"]
    assert "°C" in labs.units("100 F")["text"]


# ------------------------------------------------------------------ /cite
CROSSREF = {"status": "ok", "message": {
    "DOI": "10.1038/nature14539", "type": "journal-article", "title": ["Deep learning"],
    "author": [{"given": "Yann", "family": "LeCun", "sequence": "first"}, {"given": "Yoshua", "family": "Bengio"},
               {"given": "Geoffrey", "family": "Hinton"}],
    "container-title": ["Nature"], "short-container-title": ["Nature"], "volume": "521", "issue": "7553",
    "page": "436-444", "published-print": {"date-parts": [[2015, 5, 28]]}, "publisher": "Springer Science and Business Media LLC"}}


def test_cite_format_crossref():
    apa, ieee = labs.format_crossref(CROSSREF["message"])
    assert apa == ("LeCun, Y., Bengio, Y., & Hinton, G. (2015). Deep learning. *Nature*, *521*(7553), 436–444. "
                   "https://doi.org/10.1038/nature14539")
    assert ieee == ('Y. LeCun, Y. Bengio, and G. Hinton, "Deep learning," *Nature*, vol. 521, no. 7553, pp. 436–444, '
                    "May 2015, doi: 10.1038/nature14539.")
    many = dict(CROSSREF["message"], author=[{"given": f"A{i}", "family": f"F{i}"} for i in range(8)])
    assert "F0 *et al.*" in labs.format_crossref(many)[1]


def test_cite_command_mocked(monkeypatch, home):
    seen = []

    def fake_get(url, **k):
        seen.append(url)
        if "crossref" in url:
            return json.dumps(CROSSREF)
        return ('<html><head><title>Fallback</title><meta property="og:title" content="How Drones Spray Crops">'
                '<meta property="og:site_name" content="AgTech Weekly"><meta name="author" content="Jane Q. Doe">'
                '<meta property="article:published_time" content="2025-03-04T10:00:00Z"></head></html>')
    monkeypatch.setattr(labs, "_http_get", fake_get)
    r = _shape(labs.cite("https://doi.org/10.1038/nature14539"))
    assert seen[-1].endswith("/works/10.1038/nature14539") and "LeCun, Y." in r["text"]
    r = _shape(labs.cite("https://example.com/drones"))
    assert "Doe, J. Q. (2025, March 4). *How Drones Spray Crops*. AgTech Weekly. https://example.com/drones" in r["text"]
    assert "Accessed:" in r["text"]
    assert "LeCun" in labs.cite("list")["text"]

    def offline(url, **k):
        raise urllib.error.URLError("no network")
    monkeypatch.setattr(labs, "_http_get", offline)
    assert "Couldn't reach the internet" in labs.cite("10.1038/nature14539")["text"]


def test_html_meta_parser():
    meta, title = labs.parse_html_meta('<title> Hi  there </title><meta name="citation_doi" content="10.1/x">')
    assert title == "Hi there" and meta["citation_doi"] == "10.1/x"


# ------------------------------------------------------------------ /speedtest
class FakeResp:
    def __init__(self, n):
        self.left = n
        self.headers = None

    def read(self, n=-1):
        if self.left <= 0:
            return b""
        k = self.left if n < 0 else min(n, self.left)
        self.left -= k
        time.sleep(0.001)
        return b"\0" * k

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def test_speedtest_mocked(monkeypatch, home):
    urls = []

    def fake_urlopen(req, timeout=None):
        url = req.full_url if hasattr(req, "full_url") else req
        urls.append((url, req.get_method() if hasattr(req, "get_method") else "GET", len(req.data or b"")))
        if "__down" in url:
            return FakeResp(int(re.search(r"bytes=(\d+)", url).group(1)))
        return FakeResp(10)

    class Conn:
        def close(self):
            pass
    monkeypatch.setattr(labs.urllib.request, "urlopen", fake_urlopen)
    monkeypatch.setattr(labs.socket, "gethostbyname", lambda h: "104.16.0.1")
    monkeypatch.setattr(labs.socket, "create_connection", lambda addr, timeout=None: Conn())
    r = _shape(labs.speedtest(""))
    assert re.search(r"\*\*Download:\*\* \d+ Mbps", r["text"]) and re.search(r"\*\*Upload:\*\* \d+ Mbps", r["text"])
    assert "Used 35 MB" in r["text"]
    down = [u for u in urls if "__down" in u[0]]
    up = [u for u in urls if "__up" in u[0]]
    assert sum(int(re.search(r"bytes=(\d+)", u[0]).group(1)) for u in down) == 25_000_000
    assert sum(u[2] for u in up) == 10_000_000 and all(u[1] == "POST" for u in up)
    assert "Speed test history" in labs.speedtest("history")["text"]


def test_speedtest_offline(monkeypatch):
    monkeypatch.setattr(labs.socket, "gethostbyname", lambda h: (_ for _ in ()).throw(OSError("no dns")))
    assert "No internet" in labs.speedtest("")["text"]


# ------------------------------------------------------------------ /focus
def test_focus_flow(home):
    t0 = datetime(2026, 12, 18, 10, 0).timestamp()
    r = _shape(labs.focus("50 music", now=t0))
    assert "50 min" in r["text"] and "/timer 50m" in r["text"]
    assert "left" in labs.focus("", now=t0 + 600)["text"]
    assert "Logged **30 min** of music" in labs.focus("stop", now=t0 + 1800)["text"]
    labs.focus("25", now=t0 + 3600)
    assert "finished" in labs.focus("", now=t0 + 3600 + 40 * 60)["text"]      # auto-capped at planned 25
    st = labs._focus_load()
    assert [s["minutes"] for s in st["sessions"]] == [30, 25] and st["active"] is None
    t = labs.focus("stats", now=t0 + 7200)["text"]
    assert "music 30 min" in t and "study 25 min" in t and "Streak:** 1 day" in t


def test_focus_streak():
    day = datetime(2026, 12, 18, 12).timestamp()
    sess = [{"start": day - k * 86400, "minutes": 25, "type": "study"} for k in (0, 1, 2, 4)]
    assert labs.focus_stats(sess, now=day)["streak"] == 3
    assert labs.focus_stats(sess[1:], now=day)["streak"] == 2        # nothing today yet: streak still alive
    assert labs.focus_stats([], now=day)["streak"] == 0


def test_on_idle_finishes_focus(monkeypatch):
    from kaiyou import polite
    monkeypatch.setattr(polite, "ok_to_work", lambda *a, **k: (True, "ok"))
    labs.focus("25 music", now=time.time() - 30 * 60)
    msg = labs.on_idle(None)
    assert msg and "25 min of music logged" in msg
    monkeypatch.setattr(polite, "ok_to_work", lambda *a, **k: (False, "gaming"))
    labs.focus("25 music", now=time.time() - 30 * 60)
    assert labs.on_idle(None) is None                                 # polite: no work while busy


# ------------------------------------------------------------------ /flpbackup
def test_flpbackup(tmp_path, home):
    proj = tmp_path / "FL Projects"
    (proj / "Beats").mkdir(parents=True)
    (proj / "Backup").mkdir()
    (proj / "Beats" / "cold nights.flp").write_bytes(b"FLhd" + b"\0" * 100)
    (proj / "trap1.flp").write_bytes(b"FLhd" + b"\1" * 100)
    (proj / "Backup" / "autosave.flp").write_bytes(b"FLhd")
    (proj / "notes.txt").write_text("x")
    before = {p: os.path.getmtime(p) for p in proj.rglob("*")}
    r = _shape(labs.flpbackup(str(proj)))
    assert "Backed up **2 FL projects**" in r["text"]
    z = re.search(r"→ `(.+?\.zip)`", r["text"]).group(1)
    names = zipfile.ZipFile(z).namelist()
    assert len(names) == 2 and any(n.endswith("cold nights.flp") for n in names)
    assert "Nothing changed" in labs.flpbackup(str(proj))["text"]
    (proj / "trap1.flp").write_bytes(b"FLhd" + b"\2" * 300)
    r2 = labs.flpbackup(f"{proj} keep=1")
    assert "Backed up" in r2["text"] and "Removed 1 older" in r2["text"]
    assert len([f for f in os.listdir(home / "backups" / "flp") if f.endswith(".zip")]) == 1
    assert "FLP backups (1" in labs.flpbackup("list")["text"]
    assert all(os.path.exists(p) for p in before)


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-q"]))
