"""Permission tiers and owner approval (kaiyou/approvals.py, commands._approval_gate). Headless, no models."""
import json
import os
import time

import pytest

from kaiyou import approvals as A
from kaiyou import capabilities as K
from kaiyou import commands as C


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("KAIYOU_HOME", str(tmp_path))
    return tmp_path


def test_nothing_approved_is_the_default(home):
    assert A.approved("clean") is False
    assert A.approved("") is False
    assert A.approved(None) is False
    assert A.listing() == []
    assert A.pending("clean").startswith("`/clean` is not proven safe")


def test_approve_then_revoke(home):
    assert A.approve("clean", 10) > time.time()
    assert A.approved("clean") is True and A.approved("/clean") is True
    assert A.pending("clean") is None
    assert [n for n, _e, _r in A.listing()] == ["clean"]
    assert A.revoke("clean") == 1
    assert A.approved("clean") is False
    assert A.revoke("clean") == 0


def test_approval_expires(home):
    A.approve("clean", 10)
    assert A.approved("clean", now=time.time() + 60) is True
    assert A.approved("clean", now=time.time() + 11 * 60) is False
    assert A.clear_expired(now=time.time() + 11 * 60) == 1
    assert A.listing() == []


def test_approval_until_close_has_no_expiry(home):
    A.approve("clean", 0)
    assert A.approved("clean", now=time.time() + 10 ** 6) is True
    assert A.listing()[0][1] in (0, 0.0)


def test_broken_file_grants_nothing(home):
    os.makedirs(os.path.join(home, "data"), exist_ok=True)
    with open(os.path.join(home, "data", "approvals.json"), "w", encoding="utf-8") as f:
        f.write("{not json")
    assert A.approved("clean") is False and A.listing() == []
    with open(os.path.join(home, "data", "approvals.json"), "w", encoding="utf-8") as f:
        json.dump([1, 2], f)
    assert A.approved("clean") is False
    A.approve("clean", 5)   # still works
    assert A.approved("clean") is True


def test_approve_needs_a_name(home):
    with pytest.raises(ValueError):
        A.approve("", 5)


def test_command_view(home):
    assert "No command is approved" in A.run("")["text"]
    assert "approved" in A.run("approve clean 10")["text"]
    assert A.approved("clean") is True
    assert "clean" in A.run("list")["text"]
    assert "Removed" in A.run("revoke all")["text"]
    assert A.listing() == []
    assert "Usage" in A.run("nonsense")["text"]
    assert "Usage" in A.run("approve")["text"]
    assert "Usage" in A.run("revoke")["text"]


def test_tier_helpers_agree_with_the_gate_rule(home):
    reg = K.get_registry()
    # The rule a caller applies: tier 3 and not approved -> ask.
    assert reg.needs_approval("calc") and not reg.needs_approval("stats")
    assert K.needs_approval(reg.get("calc")) and not K.needs_approval(reg.get("clean"))
    A.allow_once("calc")
    assert A.approved("calc") is True and A.pending("calc") is None
    A.revoke("calc")
    assert A.approved("calc") is False and A.pending("calc") is not None


def test_tier3_is_where_the_v5_plan_said(home):
    reg = K.get_registry()
    assert reg.get("stats").tier == 0 and reg.get("remember").tier == 1
    assert reg.get("optimize").tier == 2 and reg.get("calc").tier == 3
    assert reg.get("approvals").effect == "change" and reg.get("approvals").tier == 1


def test_the_gate_is_off_by_default_and_turns_on_for_a_gated_command(home, monkeypatch):
    """GATED_TIERS starts empty; a gated tier-3 command is stopped until the owner approves it."""
    from kaiyou import commands as C2
    assert C2.GATED_TIERS == frozenset()
    assert C2._tier_gate("delete", None) is None            # not gated
    monkeypatch.setattr(C2, "GATED_TIERS", frozenset({"delete"}))
    assert C2._tier_gate("delete", None) is not None
    assert "tier 3" in C2._tier_gate("delete", None)
    A.approve("delete", 5)
    assert C2._tier_gate("delete", None) is None            # approved
    A.revoke("delete")
    class Ctx:                                             # a context with the gate switched off
        tier_gate = False
    assert C2._tier_gate("delete", Ctx()) is None
