"""Shared zip extraction and https download rules. No real network."""
import hashlib
import io
import os
import zipfile

import pytest

from kaiyou import safe_archive


def _zip(tmp_path, entries, name="a.zip"):
    p = str(tmp_path / name)
    with zipfile.ZipFile(p, "w") as z:
        for n, data in entries:
            if isinstance(n, zipfile.ZipInfo):
                z.writestr(n, data)
            else:
                z.writestr(n, data)
    return p


def _tree(path):
    return [os.path.join(b, f) for b, _d, fs in os.walk(path) for f in fs]


def test_valid_archive(tmp_path):
    p = _zip(tmp_path, [("a/b.txt", "hello"), ("c.txt", "x"), ("d/", "")])
    dest = str(tmp_path / "out")
    safe_archive.extract(p, dest, 1000, 10)
    assert open(os.path.join(dest, "a", "b.txt")).read() == "hello"
    assert os.path.isdir(os.path.join(dest, "d"))


@pytest.mark.parametrize("name", ["/abs.txt", "\\abs.txt", "C:/x.txt", "C:x.txt", "a.txt:stream", "../x", "a/../../x", "a\\..\\x"])
def test_bad_names_refused_and_nothing_written(tmp_path, name):
    p = _zip(tmp_path, [("good.txt", "ok"), (name, "bad")])
    dest = str(tmp_path / "out")
    with pytest.raises(ValueError, match="unsafe path"):
        safe_archive.extract(p, dest, 1000)
    assert _tree(dest) == []
    assert not os.path.exists(str(tmp_path / "x"))


def test_link_refused(tmp_path):
    info = zipfile.ZipInfo("link")
    info.external_attr = 0o120777 << 16
    p = _zip(tmp_path, [("good.txt", "ok"), (info, "target")])
    dest = str(tmp_path / "out")
    with pytest.raises(ValueError, match="link"):
        safe_archive.extract(p, dest, 1000)
    assert _tree(dest) == []


def test_name_resolving_outside_refused(tmp_path, monkeypatch):
    p = _zip(tmp_path, [("good.txt", "ok"), ("sub/f.txt", "x")])
    dest = str(tmp_path / "out")
    outside = str(tmp_path / "elsewhere")
    real = os.path.realpath
    monkeypatch.setattr(os.path, "realpath", lambda q: outside if q.endswith("f.txt") else real(q))
    with pytest.raises(ValueError, match="unsafe path"):
        safe_archive.extract(p, dest, 1000)
    assert _tree(dest) == []


def test_too_many_files(tmp_path):
    p = _zip(tmp_path, [(f"f{i}.txt", "x") for i in range(5)])
    dest = str(tmp_path / "out")
    with pytest.raises(ValueError, match="too many"):
        safe_archive.extract(p, dest, 1000, 4)
    assert _tree(dest) == []
    safe_archive.extract(p, dest, 1000, 5)


def test_too_large_declared(tmp_path):
    p = _zip(tmp_path, [("a.txt", "x" * 60), ("b.txt", "x" * 60)])
    dest = str(tmp_path / "out")
    with pytest.raises(ValueError, match="larger than"):
        safe_archive.extract(p, dest, 100)
    assert _tree(dest) == []


def test_lying_size_header_stops_at_limit(tmp_path, monkeypatch):
    p = _zip(tmp_path, [("a.txt", "x")])
    real_infolist = zipfile.ZipFile.infolist

    def lying_infolist(self):
        infos = real_infolist(self)
        for i in infos:
            i.file_size = 10  # header says 10 bytes
        return infos
    monkeypatch.setattr(zipfile.ZipFile, "infolist", lying_infolist)
    monkeypatch.setattr(zipfile.ZipFile, "open", lambda self, info, *a, **k: io.BytesIO(b"x" * 5000))
    dest = str(tmp_path / "out")
    with pytest.raises(ValueError, match="larger than"):  # the declared size passes; the real data does not
        safe_archive.extract(p, dest, 100)
    assert os.path.getsize(os.path.join(dest, "a.txt")) <= 100


def test_not_a_zip(tmp_path):
    p = str(tmp_path / "n.zip")
    open(p, "wb").write(b"nope")
    with pytest.raises(ValueError, match="not a valid zip"):
        safe_archive.extract(p, str(tmp_path / "out"), 100)


class Resp(io.BytesIO):
    def __init__(self, data, url="https://x/f.zip"):
        super().__init__(data)
        self._url = url

    def geturl(self):
        return self._url

    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.close()


def test_download_ok(tmp_path):
    seen = []

    def opener(req, timeout):
        seen.append((req.full_url, req.get_header("User-agent"), timeout))
        return Resp(b"abc" * 100)
    dest = str(tmp_path / "f.zip")
    got = safe_archive.download("HTTPS://x/f.zip", dest, 1000, "UA/1", opener=opener)
    assert got == (hashlib.sha256(b"abc" * 100).hexdigest(), 300)
    assert seen == [("HTTPS://x/f.zip", "UA/1", 60)]
    assert open(dest, "rb").read() == b"abc" * 100


@pytest.mark.parametrize("url", ["http://x/f.zip", "file:///etc/passwd", "ftp://x/f", "//x/f"])
def test_download_requires_https(tmp_path, url):
    def opener(req, timeout):
        raise AssertionError("must not connect")
    with pytest.raises(ValueError, match="https"):
        safe_archive.download(url, str(tmp_path / "f"), 1000, "UA", opener=opener)
    assert not os.path.exists(str(tmp_path / "f"))


def test_download_redirect_to_http_refused(tmp_path):
    dest = str(tmp_path / "f")
    with pytest.raises(ValueError, match="https"):
        safe_archive.download("https://x/f", dest, 1000, "UA", opener=lambda r, timeout: Resp(b"x", "http://evil/f"))
    assert not os.path.exists(dest)


def test_default_opener_refuses_http_redirect():
    h = safe_archive._HttpsOnly()
    import urllib.request
    req = urllib.request.Request("https://x/f")
    with pytest.raises(ValueError, match="https"):
        h.redirect_request(req, None, 302, "Found", {}, "http://evil/f")


def test_download_size_cap(tmp_path):
    dest = str(tmp_path / "f")
    with pytest.raises(ValueError, match="larger than"):
        safe_archive.download("https://x/f", dest, 100, "UA", opener=lambda r, timeout: Resp(b"x" * 500))
    assert not os.path.exists(dest)
