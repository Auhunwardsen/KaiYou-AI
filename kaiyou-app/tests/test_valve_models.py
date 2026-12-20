from io import BytesIO
from zipfile import BadZipFile, ZipFile

import pytest

from kaiyou import valve_models


OBJ = """v 0 0 -1
v 0 0 1
v 0 1 1
vt 0.1 0.1
vt 0.9 0.1
vt 0.9 0.9
f 1/1 2/2 3/3
"""


@pytest.fixture
def archive(tmp_path, monkeypatch):
    monkeypatch.setenv("KAIYOU_HOME", str(tmp_path / "profile"))
    path = tmp_path / "official.zip"
    with ZipFile(path, "w") as source:
        source.writestr("weapon_rif_ak47.obj", OBJ)
        source.writestr("weapon_pist_usp_silencer.obj", OBJ)
        source.writestr("../weapon_snip_awp.obj", OBJ)
    return path


def test_archive_is_cached_without_extracting_member_paths(archive):
    assert valve_models.list_models() == {}
    expected = {"weapon_rif_ak47": "AK-47", "weapon_pist_usp_silencer": "USP-S"}
    assert valve_models.install(archive) == expected
    assert valve_models.list_models() == expected
    assert valve_models.cache_path().read_bytes() == archive.read_bytes()
    assert list(valve_models.cache_path().parent.iterdir()) == [valve_models.cache_path()]
    mesh = valve_models.build("weapon_rif_ak47")
    assert mesh["name"] == "AK-47"
    assert mesh["v"] == [(-1, 0, 0), (1, 0, 0), (1, 1, 0)]
    assert mesh["tris"] == [(0, 1, 2, 0, 1, 2)]
    assert list(valve_models.cache_path().parent.iterdir()) == [valve_models.cache_path()]
    with pytest.raises(KeyError):
        valve_models.build("weapon_snip_awp")


def test_recently_loaded_mesh_is_cached_without_sharing_mutable_geometry(archive, monkeypatch):
    valve_models.install(archive)
    original_parser = valve_models.skins.parse_obj
    calls = []

    def counted_parser(path):
        calls.append(path)
        return original_parser(path)

    monkeypatch.setattr(valve_models.skins, "parse_obj", counted_parser)
    first = valve_models.build("weapon_rif_ak47")
    first["v"].clear()
    second = valve_models.build("weapon_rif_ak47")

    assert len(calls) == 1
    assert second["v"] == [(-1, 0, 0), (1, 0, 0), (1, 1, 0)]


def test_invalid_archive_preserves_existing_cache(archive, tmp_path):
    catalog = valve_models.install(archive)
    invalid = tmp_path / "invalid.zip"
    invalid.write_bytes(b"partial zip")
    with pytest.raises(BadZipFile):
        valve_models.install(invalid)
    assert valve_models.list_models() == catalog
    assert valve_models.cache_path().read_bytes() == archive.read_bytes()
    assert list(valve_models.cache_path().parent.iterdir()) == [valve_models.cache_path()]


def test_on_demand_download_reports_progress_then_reuses_cache(archive, monkeypatch):
    payload = archive.read_bytes()
    requests = []

    class Response(BytesIO):
        headers = {"Content-Length": str(len(payload))}

        def geturl(self):
            return valve_models.ARCHIVE_URL

    def open_(request, timeout):
        requests.append((request.full_url, timeout))
        return Response(payload)

    monkeypatch.setattr(valve_models, "urlopen", open_)
    progress = []
    expected = valve_models.download(lambda received, total: progress.append((received, total)))
    assert expected["weapon_rif_ak47"] == "AK-47"
    assert valve_models.download() == expected
    assert requests == [(valve_models.ARCHIVE_URL, 30)]
    assert progress == [(len(payload), len(payload))]


def _count_opens(monkeypatch):
    opened = []
    real = valve_models.ZipFile
    monkeypatch.setattr(valve_models, "ZipFile", lambda *a, **k: opened.append(1) or real(*a, **k))
    return opened


def test_list_and_build_open_the_archive_only_when_it_changed(archive, monkeypatch):
    expected = valve_models.install(archive)
    valve_models.list_models()
    valve_models.build("weapon_rif_ak47")  # warms the parsed-mesh cache too
    opened = _count_opens(monkeypatch)
    for _ in range(3):
        assert valve_models.list_models() == expected
        valve_models.build("weapon_rif_ak47")
        with pytest.raises(KeyError):
            valve_models.build("weapon_snip_awp")
    assert opened == []


def test_a_replaced_archive_is_checked_again(archive, tmp_path):
    valve_models.install(archive)
    assert set(valve_models.list_models()) == {"weapon_rif_ak47", "weapon_pist_usp_silencer"}
    other = tmp_path / "other.zip"
    with ZipFile(other, "w") as source:
        source.writestr("weapon_smg_mp9.obj", OBJ + "# changed\n")
    valve_models.install(other)
    assert valve_models.list_models() == {"weapon_smg_mp9": "MP9"}
    with pytest.raises(KeyError):
        valve_models.build("weapon_rif_ak47")


def test_a_damaged_archive_is_not_remembered_as_good(archive):
    valve_models.install(archive)
    assert valve_models.list_models()
    path = valve_models.cache_path()
    path.write_bytes(b"not a zip at all")
    assert valve_models.list_models() == {}
    with pytest.raises(BadZipFile):
        valve_models.build("weapon_rif_ak47")
    assert valve_models.list_models() == {}  # still checked, still refused
