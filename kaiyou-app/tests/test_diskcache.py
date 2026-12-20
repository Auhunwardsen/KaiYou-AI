"""Disk cache: keys, eviction (LRU), corruption, concurrency, off switch, /cache command, Skin Studio tier."""
import os
import threading
import time

import pytest

from kaiyou import diskcache as dcm


@pytest.fixture()
def dc(tmp_path):
    return dcm.DiskCache(root=str(tmp_path / "cache"), max_bytes=10 * 1024 * 1024)


def test_key_is_stable_and_sensitive():
    a = dcm.make_key("x", {"b": 1, "a": 2}, 3)
    assert a == dcm.make_key("x", {"a": 2, "b": 1}, 3)
    assert a != dcm.make_key("x", {"a": 2, "b": 1}, 4)
    assert dcm.make_key(b"ab", b"c") != dcm.make_key(b"a", b"bc")
    assert len(a) == 32


def test_roundtrip_and_miss(dc):
    assert dc.get("skins", "k1") is None
    assert dc.put("skins", "k1", b"hello world" * 100)
    assert dc.get("skins", "k1") == b"hello world" * 100
    assert dc.hits == 1 and dc.misses == 1
    assert not [n for n in os.listdir(dc._dir("skins")) if n.endswith(".tmp")]  # atomic: no leftovers


def test_corrupt_entries_are_misses_and_removed(dc):
    dc.put("a", "good", b"payload" * 50)
    p = dc._path("a", "good")
    blob = open(p, "rb").read()
    for bad in (blob[:-5], blob[:10], b"", b"NOPE" + blob[4:], blob[:-1] + bytes([blob[-1] ^ 0xFF])):
        with open(p, "wb") as f:
            f.write(bad)
        assert dc.get("a", "good") is None
        assert not os.path.exists(p)  # the bad file was dropped
        dc.put("a", "good", b"payload" * 50)
    assert dc.get("a", "good") == b"payload" * 50


def test_lru_eviction_keeps_recent_and_respects_cap(tmp_path):
    dc = dcm.DiskCache(root=str(tmp_path / "c"), max_bytes=1_000_000, trim_every=1)
    chunk = b"x" * 200_000
    for i in range(4):
        dc.put("a", f"k{i}", chunk)
        os.utime(dc._path("a", f"k{i}"), (1000 + i, 1000 + i))
    assert dc.get("a", "k0") == chunk  # a hit makes k0 the newest
    dc.put("a", "k4", chunk)
    dc.put("a", "k5", chunk)  # over the cap now: oldest go first
    st = dc.status()
    assert st["total"] <= 1_000_000
    assert dc.get("a", "k0") is not None and dc.get("a", "k5") is not None
    assert dc.get("a", "k1") is None  # the least recently used went first


def test_cache_off_and_oversize(tmp_path):
    off = dcm.DiskCache(root=str(tmp_path / "c"), max_bytes=0)
    assert not off.put("a", "k", b"x") and off.get("a", "k") is None
    small = dcm.DiskCache(root=str(tmp_path / "d"), max_bytes=1000)
    assert not small.put("a", "big", b"x" * 900)  # one entry may not take more than half the cap


def test_file_entries(dc, tmp_path):
    src = tmp_path / "f.png"
    src.write_bytes(b"\x89PNG fake" * 20)
    p = dc.put_file("editor", "kk", str(src))
    assert p and open(p, "rb").read() == src.read_bytes()
    assert dc.get_path("editor", "kk") == p
    dc.drop("editor", "kk", ".png")
    assert dc.get_path("editor", "kk") is None


def test_concurrent_writers_and_readers(dc):
    errors, payloads = [], {i: bytes([i]) * 5000 for i in range(8)}

    def worker(n):
        try:
            for r in range(60):
                k = f"k{(n + r) % 8}"
                dc.put("shared", k, payloads[(n + r) % 8])
                got = dc.get("shared", k)
                if got is not None and got != payloads[(n + r) % 8]:
                    errors.append("torn read")
        except Exception as e:  # noqa
            errors.append(repr(e))
    ts = [threading.Thread(target=worker, args=(i,)) for i in range(6)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert not errors
    assert not [n for n in os.listdir(dc._dir("shared")) if n.endswith(".tmp")]


def test_trim_removes_stale_temp_files(dc):
    dc.put("a", "k", b"x")
    tmp = os.path.join(dc._dir("a"), ".dead.tmp")
    open(tmp, "w").close()
    os.utime(tmp, (1, 1))
    dc.trim()
    dc.status()
    assert not os.path.exists(tmp)


def test_cache_command_status_and_clear(tmp_path, monkeypatch):
    monkeypatch.setenv("KAIYOU_HOME", str(tmp_path))
    dcm._cap_memo = (0.0, 0, "")
    d = dcm.default()
    d.put("skins", "a", b"x" * 1000)
    d.put("editor", "b", b"y" * 500)
    text = dcm.run("cache", "")["text"]
    assert "skins" in text and "editor" in text and "2048.0 MB" in text
    assert "1 cached" in dcm.run("cache", "clear skins")["text"]
    assert d.get("skins", "a") is None and d.get("editor", "b") is not None
    assert "Cleared 1" in dcm.run("cache", "clear")["text"]
    assert "Nothing cached" in dcm.run("cache", "")["text"]


def test_config_cap_zero_disables(tmp_path, monkeypatch):
    monkeypatch.setenv("KAIYOU_HOME", str(tmp_path))
    from kaiyou import config
    config.Config().set("cache_max_mb", 0)
    dcm._cap_memo = (0.0, 0, "")
    d = dcm.DiskCache()
    assert not d.enabled() and not d.put("a", "k", b"x")
    config.Config().set("cache_max_mb", 7)
    dcm._cap_memo = (0.0, 0, "")
    assert d.max_bytes() == 7 * 1024 * 1024


def test_skin_render_cache_disk_tier(tmp_path):
    PIL = pytest.importorskip("PIL")  # noqa: F841
    from kaiyou import skins as sk
    dc = dcm.DiskCache(root=str(tmp_path / "c"), max_bytes=500 * 1024 * 1024)
    doc = sk.new_doc("c", 512)
    doc["layers"].insert(0, sk.new_layer("pattern", params={"pattern": "marble", "seed": 4}))
    c1 = sk.RenderCache(disk=dc, disk_min_s=0)
    a = sk.composite(doc, 512, "color", None, None, c1)
    assert c1.disk_puts >= 1
    c2 = sk.RenderCache(disk=dc, disk_min_s=0)  # a new session
    b = sk.composite(doc, 512, "color", None, None, c2)
    assert c2.disk_hits >= 1 and a.tobytes() == b.tobytes()
    doc["layers"][0]["params"]["seed"] = 5  # different parameters never hit the old entry
    c3 = sk.RenderCache(disk=dc, disk_min_s=0)
    c = sk.composite(doc, 512, "color", None, None, c3)
    assert c.tobytes() != a.tobytes()
    # a damaged entry is a miss, not an error
    for n in os.listdir(dc._dir("skins")):
        with open(os.path.join(dc._dir("skins"), n), "r+b") as f:
            f.seek(40)
            f.write(b"\xff\xff\xff\xff")
    c4 = sk.RenderCache(disk=dc, disk_min_s=0)
    d = sk.composite(doc, 512, "color", None, None, c4)
    assert d.tobytes() == c.tobytes() and c4.disk_hits == 0
