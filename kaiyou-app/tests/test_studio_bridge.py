"""The Studio Bridge: discovering creative software, and the argv each operation would run.

The tests never launch a real Blender or Unreal: they check discovery, the operation list, the command lines
(pure) and that a run with a tool that is not installed fails cleanly and records the attempt.
"""
import json

import pytest

from kaiyou import hexstore, studio_bridge as SB


def test_every_tool_has_a_title_paths_and_an_override():
    for name, spec in SB.TOOLS.items():
        assert spec["title"] and spec["what"]
        assert spec["paths"], name
        assert spec["env"].startswith("KAIYOU_")


def test_detect_reports_missing_with_the_places_it_looked(monkeypatch):
    monkeypatch.delenv("KAIYOU_BLENDER", raising=False)
    monkeypatch.setattr(SB.shutil, "which", lambda exe: None)
    info = SB.detect("blender", probe=False)
    assert info.found is False and info.looked_in and info.path == ""


def test_detect_finds_a_real_file(monkeypatch, tmp_path):
    fake = tmp_path / "blender.exe"
    fake.write_text("")
    monkeypatch.setenv("KAIYOU_BLENDER", str(fake))
    info = SB.detect("blender", probe=False)
    assert info.found is True and info.path == str(fake)


def test_operations_are_named_and_tiered():
    assert "make_material" in SB.op_names("blender")
    assert "make_material" in SB.op_names("unreal")
    for op in SB.ops_for("blender"):
        assert op.tier in (0, 1, 2, 3)


def test_preflight_explains_what_is_wrong(monkeypatch):
    monkeypatch.delenv("KAIYOU_BLENDER", raising=False)
    monkeypatch.setattr(SB.shutil, "which", lambda exe: None)
    problems = SB.preflight("blender", "make_material")
    assert any("not installed" in p for p in problems)
    assert any("cannot do" in p for p in SB.preflight("blender", "nope"))
    assert SB.preflight("nope", "x") == ["unknown tool 'nope'"]


def test_blender_argv_is_headless_and_passes_the_arguments_after_a_dash_dash():
    argv = SB._argv_for("blender", "run_script", "C:/b.exe", "C:/s.py", extra={"a": 1})
    assert argv[:3] == ["C:/b.exe", "-b", "--python"]
    assert argv[3] == "C:/s.py" and argv[4] == "--" and json.loads(argv[5]) == {"a": 1}


def test_unreal_argv_is_unattended_and_headless():
    argv = SB._argv_for("unreal", "run_script", "C:/u.exe", "C:/s.py")
    assert any(a.startswith("-ExecutePythonScript=") for a in argv)
    assert "-unattended" in argv and "-nullrhi" in argv


def test_version_ops_do_not_need_a_script():
    assert SB._argv_for("blender", "version", "C:/b.exe", None) == ["C:/b.exe", "--version"]
    assert SB._argv_for("unreal", "version", "C:/u.exe", None) == ["C:/u.exe", "-version"]


def test_a_run_with_no_tool_fails_cleanly_and_is_recorded(tmp_path, monkeypatch):
    monkeypatch.delenv("KAIYOU_BLENDER", raising=False)
    monkeypatch.setattr(SB.shutil, "which", lambda exe: None)
    store = hexstore.HexStore(str(tmp_path / "knowledge.hex"))
    result = SB.run("blender", "make_material", script="print('hi')", store=store)
    assert result.ok is False and "not installed" in result.error
    rows = SB.recent_runs(store=store)
    assert rows and rows[0]["tool"] == "blender" and rows[0]["ok"] is False


def test_recent_runs_reads_back_what_was_recorded(tmp_path):
    store = hexstore.HexStore(str(tmp_path / "knowledge.hex"))
    SB._record(SB.Run(tool="godot", op="version", ok=True, seconds=0.2), store=store)
    rows = SB.recent_runs(store=store)
    assert rows[0]["tool"] == "godot" and rows[0]["ok"] is True


def test_scripts_are_shipped_for_the_creative_operations():
    assert "Principled BSDF" in SB.script_for("blender", "make_material")
    assert "AssetToolsHelpers" in SB.script_for("unreal", "make_material")
    assert SB.script_for("blender", "version") is None
