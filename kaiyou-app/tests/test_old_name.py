"""Everything saved or written while the package was called `nova` keeps working."""
import json
import os
import subprocess
import sys

import kaiyou
from kaiyou import config, plugins, powertools

APP = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _run(code_or_args, **env):
    args = code_or_args if isinstance(code_or_args, list) else ["-c", code_or_args]
    return subprocess.run([sys.executable, *args], cwd=APP, env=dict(os.environ, **env), capture_output=True,
                          text=True, timeout=60)


def test_old_imports_are_the_same_modules():
    r = _run("from nova import commands, journal\nimport nova.engines, nova.config, kaiyou.config, kaiyou.commands\n"
             "import kaiyou.journal\nassert commands is kaiyou.commands and journal is kaiyou.journal\n"
             "assert nova.config is kaiyou.config and nova.__version__ == kaiyou.__version__\n"
             "assert kaiyou.config.__spec__.name == 'kaiyou.config' and kaiyou.config.__name__ == 'kaiyou.config'\n"
             "try:\n    import nova.not_a_module\nexcept ModuleNotFoundError:\n    print('ok')\n")
    assert r.stdout.strip() == "ok", r.stderr


def test_old_module_command_still_runs(tmp_path):
    r = _run(["-m", "nova.cli", "--help"], KAIYOU_HOME=str(tmp_path))
    assert r.returncode == 0 and "usage" in (r.stdout + r.stderr).lower(), r.stderr


def test_old_environment_names():
    env = {"NOVA_HOME": "a", "NOVA_IDLE_AFTER": "5", "KAIYOU_IDLE_AFTER": "9"}
    kaiyou._adopt_old_environment(env)
    assert env["KAIYOU_HOME"] == "a" and env["KAIYOU_IDLE_AFTER"] == "9"


def test_old_disabled_modules(tmp_path, monkeypatch):
    monkeypatch.setenv("KAIYOU_HOME", str(tmp_path))
    (tmp_path / "data").mkdir()
    (tmp_path / "data" / "config.json").write_text(json.dumps({"disabled_modules": ["nova.music", "kaiyou.labs"]}))
    assert config.Config().get("disabled_modules") == ["kaiyou.music", "kaiyou.labs"]
    from kaiyou import commands
    monkeypatch.setattr(commands, "_disabled_cache", {"mtime": None, "val": set()})
    assert commands.disabled_modules() == {"kaiyou.music", "kaiyou.labs"}


def test_old_backups_are_listed_and_counted(tmp_path, monkeypatch):
    monkeypatch.setenv("KAIYOU_HOME", str(tmp_path))
    folder = tmp_path / "backups"
    folder.mkdir()
    for name in ("nova_backup_2026-01-01_0000.zip", "nova_auto_2026-01-01_0000.zip", "kaiyou_auto_2026-01-02_0000.zip"):
        (folder / name).write_bytes(b"x")
    assert len(powertools._backup_zips()) == 3 and len(powertools._backup_zips("auto_*")) == 2


def test_old_plugin_version_key():
    assert plugins._min_version({"min_nova": "1.2"}) == "1.2"
    assert plugins._min_version({"min_kaiyou": "1.6", "min_nova": "1.2"}) == "1.6"
    assert plugins._min_version({}) == "0"


def test_1_5_1_updater_recognises_this_release():
    assert all(os.path.isfile(os.path.join(APP, "nova", f)) for f in ("__init__.py", "commands.py"))
