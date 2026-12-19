"""/model3d: validator, naming, missing-Blender path, retry flow. No Blender, no Ollama."""
import json
import os
import time

import pytest

from kaiyou import model3d as m

CUBE = "import bpy\nbpy.ops.mesh.primitive_cube_add(size=2)\n"
BEVEL = ("import bpy, math\nbpy.ops.mesh.primitive_cube_add(size=2)\no = bpy.context.active_object\n"
         "mod = o.modifiers.new('b', 'BEVEL')\nmod.width = 0.1\n"
         "arr = o.modifiers.new('a', 'ARRAY')\narr.count = 3\n"
         "import bmesh\nfrom mathutils import Vector\nfrom math import pi\nfrom bpy import data\n")


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("KAIYOU_HOME", str(tmp_path))
    return tmp_path


def test_accepts_good_scripts():
    assert m.validate_script(CUBE) == (True, [])
    ok, errs = m.validate_script(BEVEL)
    assert ok, errs


@pytest.mark.parametrize("src", [
    "import os\n",
    "import subprocess\n",
    "import sys, bpy\n",
    "import bpy.ops\n",
    "from os import system\n",
    "from os.path import join\n",
    "from . import x\n",
    "from bpy import app\n",
    "from bpy.ops import wm\n",
    "from math import *\n",
    "import importlib\n",
    "import ctypes\n",
    "import socket, shutil, pathlib\n",
    "open('x')\n",
    "f = open\n",
    "exec('1')\n",
    "eval('1')\n",
    "compile('1','a','exec')\n",
    "__import__('os')\n",
    "import bpy\nbpy.ops.wm.save_as_mainfile(filepath='x')\n",
    "import bpy\no = bpy.ops\no.wm.quit_blender()\n",
    "import bpy\nbpy.ops.script.python_file_run(filepath='x')\n",
    "import bpy\nbpy.app.handlers.load_post.append(1)\n",
    "import bpy\nbpy.app.timers.register(lambda: 1)\n",
    "import bpy\nbpy.ops.export_scene.obj(filepath='x')\n",
    "x = ().__class__\n",
    "x = [].__class__.__bases__\n",
    "getattr(bpy, '__builtins__')\n",
    "n = '__cl' + 'ass__'\ngetattr(1, n)\n",
    "setattr(x, '__class__', 1)\n",
    "globals()\n",
    "vars(math)\n",
    "import math\nmath.__dict__\n",
    "x = '__import__'\n",
    "def f(:\n",
])
def test_rejects_bad_scripts(src):
    ok, errs = m.validate_script(src)
    assert not ok and errs


def test_getattr_constant_ok():
    assert m.validate_script("import bpy\nx = getattr(bpy.context, 'object')\n")[0]


def test_extract_code():
    assert m.extract_code("hi\n```python\nimport bpy\n```\nbye") == "import bpy\n"
    assert m.extract_code("import bpy") == "import bpy\n"


def test_naming(home):
    t = time.strptime("2026-12-18 09:05:07", "%Y-%m-%d %H:%M:%S")
    assert m.output_stem("A Low-Poly Oak Tree!", t) == "model3d_20261218-090507_a-low-poly-oak-tree"
    assert m.slugify("") == "model"
    assert m.creations_dir() == str(home / "creations")
    assert os.path.isdir(m.creations_dir())


def test_pictures_fallback(monkeypatch, tmp_path):
    monkeypatch.delenv("KAIYOU_HOME", raising=False)
    monkeypatch.setattr(os.path, "expanduser", lambda p: str(tmp_path) if p == "~" else p)
    assert m.creations_dir() == str(tmp_path / "Pictures" / "KaiYou")


def test_wrapper_is_valid_python():
    compile(m.build_wrapper(), "wrapper", "exec")


def test_missing_blender(home, monkeypatch):
    monkeypatch.setattr(m, "find_blender", lambda: None)
    r = m.generate("a cube", llm_fn=lambda msgs: "```python\n" + CUBE + "```")
    assert not r["ok"]
    assert "winget install BlenderFoundation.Blender" in r["text"]
    assert os.path.isfile(r["script"]) and open(r["script"]).read() == CUBE
    side = json.load(open(r["sidecar"]))
    assert side["prompt"] == "a cube" and side["script"] == CUBE


def _fake_blender(calls, fail_first):
    def fake(blender, wrapper, script, stem, cwd, timeout=m.TIMEOUT):
        calls.append(open(script).read())
        assert os.path.isfile(wrapper) and cwd == m.creations_dir()
        if fail_first and len(calls) == 1:
            return 1, "stuff\nTraceback (most recent call last):\nRuntimeError: boom", False
        for e in ("png", "glb", "obj"):
            open(stem + "." + e, "wb").write(b"x")
        return 0, 'MODEL3D_OK {"objects": 1}', False
    return fake


def test_success_flow(home, monkeypatch):
    calls = []
    monkeypatch.setattr(m, "find_blender", lambda: "/fake/blender")
    monkeypatch.setattr(m, "_run_blender", _fake_blender(calls, False))
    r = m.generate("a cube", llm_fn=lambda msgs: CUBE)
    assert r["ok"] and len(calls) == 1
    for k in ("png", "glb", "obj", "script", "sidecar"):
        assert os.path.isfile(r[k]) and os.path.dirname(r[k]) == m.creations_dir()
        assert os.path.basename(r[k]).startswith("model3d_")
    assert r["png"] in r["text"]


def test_retry_on_blender_error(home, monkeypatch):
    calls, prompts = [], []
    monkeypatch.setattr(m, "find_blender", lambda: "/fake/blender")
    monkeypatch.setattr(m, "_run_blender", _fake_blender(calls, True))

    def llm(msgs):
        prompts.append(msgs)
        return CUBE if len(prompts) == 1 else CUBE + "# fixed\n"
    r = m.generate("a cube", llm_fn=llm)
    assert r["ok"] and len(calls) == 2 and len(prompts) == 2
    assert "boom" in prompts[1][-1]["content"]
    assert json.load(open(r["sidecar"]))["script"].endswith("# fixed\n")


def test_retry_on_validation_failure_then_give_up(home, monkeypatch):
    monkeypatch.setattr(m, "find_blender", lambda: "/fake/blender")
    monkeypatch.setattr(m, "_run_blender", lambda *a, **k: pytest.fail("must not run unsafe script"))
    n = []

    def llm(msgs):
        n.append(1)
        return "import os\nos.system('x')\n"
    r = m.generate("evil", llm_fn=llm)
    assert not r["ok"] and len(n) == 2 and "validator" in r["error"]


def test_run_script_file(home, monkeypatch, tmp_path):
    calls = []
    monkeypatch.setattr(m, "find_blender", lambda: "/fake/blender")
    monkeypatch.setattr(m, "_run_blender", _fake_blender(calls, False))
    p = tmp_path / "my_mesh.py"
    p.write_text(CUBE)
    r = m.run_script_file(str(p))
    assert r["ok"] and "my-mesh" in r["glb"]
    p.write_text("import os\n")
    r = m.run_script_file(str(p))
    assert not r["ok"] and len(calls) == 1
    assert not m.run_script_file(str(tmp_path / "nope.py"))["ok"]


def test_run_command(home, monkeypatch):
    monkeypatch.setattr(m, "find_blender", lambda: None)
    monkeypatch.setattr(m, "_default_llm_fn", lambda: (lambda msgs: CUBE))
    text = "".join(m.run("model3d", "a cube"))
    assert "winget install" in text
    assert "Usage" in m.run("model3d", "")["text"]
    assert "model3d" in m.COMMANDS and {"usage", "desc", "group"} <= set(m.COMMANDS["model3d"])
