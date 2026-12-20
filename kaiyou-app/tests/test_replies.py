"""The shared command answer helper: kaiyou/replies.py reply(), used as _r by the command modules."""
import importlib

import pytest

from kaiyou import replies
from kaiyou.replies import reply

SHARED_HELPER_MODULES = ["absorb", "craft", "create", "daily", "jobs", "journal", "labs", "optimize", "skins", "webmind"]


def test_reply_has_the_three_standard_keys():
    assert reply("hello") == {"text": "hello", "needs_confirm": False, "confirm_cmd": None}


def test_reply_adds_extra_keys_and_can_override_defaults():
    assert reply("x", llm_followup="follow") == {
        "text": "x", "needs_confirm": False, "confirm_cmd": None, "llm_followup": "follow"}
    assert reply("x", needs_confirm=True, confirm_cmd="do it") == {
        "text": "x", "needs_confirm": True, "confirm_cmd": "do it"}


def test_reply_returns_a_new_dict_each_time():
    first = reply("a")
    first["text"] = "changed"
    assert reply("a")["text"] == "a"


def test_reply_takes_exactly_one_positional_argument():
    with pytest.raises(TypeError):
        reply("x", None)


@pytest.mark.parametrize("name", SHARED_HELPER_MODULES)
def test_command_module_uses_the_shared_helper(name):
    mod = importlib.import_module("kaiyou." + name)
    assert mod._r is replies.reply
    assert "def _r(" not in open(mod.__file__, encoding="utf-8").read()


def test_powertools_keeps_its_own_confirm_helper():
    powertools = importlib.import_module("kaiyou.powertools")
    assert powertools._r("x", confirm="do it", follow="f") == {
        "text": "x", "needs_confirm": True, "confirm_cmd": "do it", "llm_followup": "f"}
    assert powertools._r("x") == {"text": "x", "needs_confirm": False, "confirm_cmd": None}
