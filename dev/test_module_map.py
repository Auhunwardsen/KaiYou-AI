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
