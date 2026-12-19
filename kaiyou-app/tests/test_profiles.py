import stat
from pathlib import Path
from types import SimpleNamespace

import pytest

from kaiyou import config, profiles


def test_existing_profile_respects_override(tmp_path):
    env = {"LOCALAPPDATA": str(tmp_path)}
    assert profiles.launch_environment(profiles.EXISTING, env) == env
    assert not (tmp_path / "KaiYou").exists()
    override = tmp_path / "older profile"
    env["KAIYOU_HOME"] = str(override)
    child = profiles.launch_environment(profiles.EXISTING, env)
    assert child["KAIYOU_HOME"] == str(override)
    assert child["KAIYOU_FL_HOME"] == str(override / "FL Companion")
    assert not override.exists()


def test_profile_settings_are_separate(tmp_path, monkeypatch):
    env = {"LOCALAPPDATA": str(tmp_path), "KAIYOU_HOME": str(tmp_path / "original")}
    original = dict(env)
    first = profiles.launch_environment("Ari", env)
    second = profiles.launch_environment("Jules", env)
    root = tmp_path / "KaiYou" / "Profiles"
    assert Path(first["KAIYOU_HOME"]) == root / "ari"
    assert Path(second["KAIYOU_HOME"]) == root / "jules"
    assert first["KAIYOU_FL_HOME"] != second["KAIYOU_FL_HOME"]
    assert env == original
    assert profiles.launch_environment(" ARI ", env) == first

    monkeypatch.setenv("KAIYOU_HOME", first["KAIYOU_HOME"])
    config.Config().update({"port": 9991})
    monkeypatch.setenv("KAIYOU_HOME", second["KAIYOU_HOME"])
    separate = config.Config()
    assert separate.get("port") == config.DEFAULTS["port"]
    assert Path(separate.file).is_relative_to(Path(second["KAIYOU_HOME"]))
    monkeypatch.setenv("KAIYOU_HOME", first["KAIYOU_HOME"])
    assert config.Config().get("port") == 9991
    assert not Path(env["KAIYOU_HOME"]).exists()


@pytest.mark.parametrize("name", ["", ".", "..", "../KaiYou", "a/b", "a\\b", "C:Users", "trailing.",
                                  "CON", "lPt3", "NUL", "A" * 49])
def test_profile_name_rejects_unsafe_names(name, tmp_path):
    with pytest.raises(ValueError):
        profiles.launch_environment(name, {"LOCALAPPDATA": str(tmp_path)})
    assert list(tmp_path.iterdir()) == []


def test_existing_reparse_point_is_excluded(tmp_path, monkeypatch):
    env = {"LOCALAPPDATA": str(tmp_path)}
    home = Path(profiles.launch_environment("sibling", env)["KAIYOU_HOME"])
    lstat = Path.lstat

    def read_stat(path):
        if path == home:
            return SimpleNamespace(st_mode=stat.S_IFDIR, st_file_attributes=stat.FILE_ATTRIBUTE_REPARSE_POINT)
        return lstat(path)

    monkeypatch.setattr(Path, "lstat", read_stat)
    assert profiles.list_profiles(env) == []
    with pytest.raises(ValueError, match="regular profile folder"):
        profiles.launch_environment("sibling", env)


def test_named_profile_list_is_not_capped(tmp_path):
    env = {"LOCALAPPDATA": str(tmp_path)}
    names = [f"profile {number:02}" for number in range(32)]
    for name in reversed(names):
        profiles.launch_environment(name, env)
    assert profiles.list_profiles(env) == names
