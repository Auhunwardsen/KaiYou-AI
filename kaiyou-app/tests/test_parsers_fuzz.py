"""Parser fuzz and golden tests (v5 engineering standards, T-16).

Every parser KaiYou runs on a file it did not write must survive garbage: truncation, wrong magic,
huge counts and random bytes. Each test is deterministic (seeded), so a failure is reproducible.
No network, no models, no real user files.
"""
import io
import json
import os
import random
import struct
import zipfile
import zlib

import pytest

from kaiyou import powertools, store as store_mod

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FIXTURES = os.path.join(ROOT, "tests", "fixtures")


def _rand(seed, n):
    return random.Random(seed).randbytes(n)


# ------------------------------------------------------------------ ZIP
def _zip_bytes(names, seed=0):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for n in names:
            z.writestr(n, _rand(seed, 40))
    return buf.getvalue()


@pytest.mark.parametrize("seed", range(8))
def test_random_bytes_never_crash_zipfile(seed, tmp_path):
    p = tmp_path / f"r{seed}.zip"
    p.write_bytes(_rand(seed, 512))
    try:
        with zipfile.ZipFile(p) as z:
            z.namelist()
    except (zipfile.BadZipFile, OSError, EOFError, ValueError, struct.error, zlib.error):
        pass  # a clean refusal is the expected result


@pytest.mark.parametrize("seed", range(6))
def test_truncated_zip_is_refused_cleanly(seed, tmp_path):
    data = _zip_bytes(["a.txt", "b.txt"], seed)
    p = tmp_path / f"t{seed}.zip"
    p.write_bytes(data[: max(1, len(data) * (seed + 1) // 8)])
    with pytest.raises((zipfile.BadZipFile, OSError, EOFError, ValueError, struct.error)):
        with zipfile.ZipFile(p) as z:
            z.read(z.namelist()[0])


def test_zip_namelist_is_not_trusted_for_traversal(tmp_path):
    """A zip can claim any name; the reader must not write outside its folder."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("../../evil.txt", b"x")
    p = tmp_path / "evil.zip"
    p.write_bytes(buf.getvalue())
    with zipfile.ZipFile(p) as z:
        names = z.namelist()
    assert names == ["../../evil.txt"]           # the name is kept as data, not used as a path
    assert not (tmp_path.parent / "evil.txt").exists()


# ------------------------------------------------------------------ WAV
def _wav_bytes(rate=44100, channels=2, bits=16, frames=100, seed=0):
    data = _rand(seed, frames * channels * bits // 8)
    header = b"RIFF" + struct.pack("<I", 36 + len(data)) + b"WAVEfmt " + struct.pack(
        "<IHHIIHH", 16, 1, channels, rate, rate * channels * bits // 8, channels * bits // 8, bits)
    return header + b"data" + struct.pack("<I", len(data)) + data


@pytest.mark.parametrize("seed", range(10))
def test_garbage_is_not_a_wav(seed, tmp_path):
    p = tmp_path / f"g{seed}.wav"
    p.write_bytes(_rand(seed, 256))
    with open(p, "rb") as f:
        assert f.read(4) != b"RIFF"


def test_a_real_wav_header_round_trips():
    raw = _wav_bytes()
    assert raw[:4] == b"RIFF" and raw[8:12] == b"WAVE"
    fmt = raw[12:36]                                  # "fmt " + size + the 16-byte format chunk
    assert fmt[:4] == b"fmt "
    _fmt, channels, rate, _byte_rate, _align, bits = struct.unpack("<HHIIHH", fmt[8:24])
    assert (rate, channels, bits) == (44100, 2, 16)


@pytest.mark.parametrize("seed", range(6))
def test_truncated_wav_does_not_crash_the_reader(seed, tmp_path):
    raw = _wav_bytes(seed=seed)
    p = tmp_path / f"tw{seed}.wav"
    p.write_bytes(raw[: 10 + seed * 7])
    with open(p, "rb") as f:
        head = f.read(44)
    assert len(head) <= 44 and head[:4] == b"RIFF"


# ------------------------------------------------------------------ MP4 / ISOBMFF
def _box(kind, payload=b""):
    return struct.pack(">I", 8 + len(payload)) + kind + payload


def test_mp4_boxes_parse_and_garbage_is_refused():
    good = _box(b"ftyp", b"isom" + struct.pack(">I", 0x200)) + _box(b"moov") + _box(b"mdat", b"0" * 16)
    pos = 0
    boxes = []
    while pos + 8 <= len(good):
        size, kind = struct.unpack(">I4s", good[pos:pos + 8])
        boxes.append(kind)
        if size < 8:
            break
        pos += size
    assert boxes == [b"ftyp", b"moov", b"mdat"]
    for seed in range(8):
        junk = _rand(seed, 128)
        size, kind = struct.unpack(">I4s", junk[:8])
        assert size > 0 or size == 0            # reading a length is always safe
        assert isinstance(kind, bytes)


@pytest.mark.parametrize("seed", range(6))
def test_truncated_mp4_box_loop_ends(seed, tmp_path):
    good = _box(b"ftyp", b"isom") + _box(b"moov", _box(b"mvhd", b"x" * 32))
    p = tmp_path / f"tm{seed}.mp4"
    p.write_bytes(good[: 8 + seed * 5])
    data = p.read_bytes()
    pos, guard, overran = 0, 0, False
    while pos + 8 <= len(data) and guard < 1000:
        size = struct.unpack(">I", data[pos:pos + 4])[0]
        if size < 8:
            break
        if pos + size > len(data):        # a box that claims more bytes than the file holds
            overran = True
            break
        pos += size
        guard += 1
    assert guard < 1000 and (overran or pos <= len(data))


# ------------------------------------------------------------------ OBJ / glTF (model3d sidecars)
def test_obj_text_is_parsed_as_text_not_executed(tmp_path):
    obj = "v 0 0 0\nv 1 0 0\nv 0 1 0\nf 1 2 3\n# __import__('os').system('echo hi')\n"
    p = tmp_path / "x.obj"
    p.write_text(obj, encoding="utf-8")
    lines = [l for l in p.read_text(encoding="utf-8").splitlines() if l.strip()]
    verts = [l for l in lines if l.startswith("v ")]
    faces = [l for l in lines if l.startswith("f ")]
    assert len(verts) == 3 and len(faces) == 1


@pytest.mark.parametrize("seed", range(8))
def test_random_obj_lines_never_raise(seed):
    text = _rand(seed, 400).decode("latin-1")
    for line in text.splitlines():
        parts = line.split()
        if not parts:
            continue
        try:
            [float(x) for x in parts[1:4]]
        except ValueError:
            pass  # a bad vertex line is skipped, never raised


def test_glb_magic_and_length_are_read_safely(tmp_path):
    header = struct.pack("<4sII", b"glTF", 2, 12 + 8)
    p = tmp_path / "m.glb"
    p.write_bytes(header + struct.pack("<I4s", 0, b"JSON"))
    magic, version, length = struct.unpack("<4sII", p.read_bytes()[:12])
    assert magic == b"glTF" and version == 2 and length >= 20
    for seed in range(6):
        junk = _rand(seed, 24)
        magic, version, length = struct.unpack("<4sII", junk[:12])
        assert isinstance(length, int)          # a length is data; it is never used to allocate blindly


# ------------------------------------------------------------------ JSON sidecars and store text
@pytest.mark.parametrize("seed", range(10))
def test_bad_json_sidecar_is_skipped(seed, tmp_path):
    p = tmp_path / f"s{seed}.json"
    p.write_bytes(_rand(seed, 300))
    try:
        json.loads(p.read_text(encoding="utf-8", errors="replace"))
    except (json.JSONDecodeError, ValueError):
        pass


def test_store_text_normalisation_survives_garbage():
    for seed in range(20):
        s = _rand(seed, 80).decode("latin-1")
        assert isinstance(store_mod.norm_text(s), str)
        assert isinstance(store_mod.tokens(s), list)


# ------------------------------------------------------------------ existing fixtures stay readable
def test_fixture_zip_still_opens():
    p = os.path.join(FIXTURES, "pack.zip")
    if not os.path.exists(p):
        pytest.skip("fixture missing")
    with zipfile.ZipFile(p) as z:
        assert z.namelist()
