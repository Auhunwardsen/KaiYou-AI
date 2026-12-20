import ast
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import module_map as mm  # noqa: E402


def test_imports_and_load_time():
    known = {"kaiyou.a", "kaiyou.b", "kaiyou.c", "kaiyou"}
    tree = ast.parse("from . import b\nimport os\ndef f():\n    from .c import x\n")
    assert mm.imports(tree, "kaiyou.a", False, known) == {"kaiyou.b": True, "kaiyou.c": False}
    side = ast.parse("import b")
    assert mm.imports(side, "fl-companion.a", False, {"fl-companion.b"}) == {"fl-companion.b": True}


def test_copies_ignore_variable_names_but_not_calls():
    def key(src):
        return mm.shape(ast.parse(src).body[0])[1]
    a = key("def f(x):\n    y = g(x)\n    return y + 1")
    assert a == key("def h(n):\n    'Doc.'\n    out = g(n)\n    return out + 1")
    assert a != key("def f(x):\n    y = other(x)\n    return y + 1")


def test_cycles():
    assert mm.cycles({"a": ["b"], "b": ["a"], "c": ["a"]}) == [["a", "b"]]
    assert mm.build()["cycles"] == []  # the app has no import loops; keep it that way


def test_source_map_from_unpacked_handoff(tmp_path):
    import subprocess
    from pathlib import Path

    script = Path(__file__).resolve().parents[1] / ".audit/build_map.py"
    (tmp_path / "launch.pyw").write_text("#" * 200001 + "\ndef launch(): pass")
    subprocess.run([sys.executable, str(script)], cwd=tmp_path, check=True)
    text = (tmp_path / ".audit/repo-map.md").read_text(encoding="utf8")
    assert "launch.pyw" in text and "2: launch" in text


def test_git_map_excludes_retired_sources(tmp_path):
    import subprocess
    from pathlib import Path

    script = Path(__file__).resolve().parents[1] / ".audit/build_map.py"
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    for rel in ("archive/legacy/nova.py", ".audit/tool.py", "active.py"):
        path = tmp_path / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("def start(): pass")
    subprocess.run(["git", "add", "."], cwd=tmp_path, check=True)
    subprocess.run([sys.executable, str(script)], cwd=tmp_path, check=True)
    text = (tmp_path / ".audit/repo-map.md").read_text(encoding="utf8")
    assert "active.py" in text and ".audit/tool.py" in text and "nova.py" not in text


def test_only_intentional_command_sharing_is_allowed():
    from feature_map import conflicts

    assert not conflicts({"studio": ["core", "window"], "export": ["core", "kaiyou.export_presets"]})
    assert conflicts({"studio": ["core", "window", "kaiyou.music"]})
    assert conflicts({"export": ["core", "core"]})
    assert conflicts({"other": ["kaiyou.one", "kaiyou.two"]})
