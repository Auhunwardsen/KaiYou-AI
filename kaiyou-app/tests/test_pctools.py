"""Tests for kaiyou/pctools.py. Run: python3 -m pytest tests/test_pctools.py  (or python3 tests/test_pctools.py)"""
import os
import sys
import tempfile
import time
from contextlib import ExitStack
from types import SimpleNamespace
from unittest.mock import MagicMock, Mock, patch

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from kaiyou import pctools  # noqa: E402

OLD = time.time() - 3 * 86400


def _shape(r):
    assert isinstance(r, dict)
    assert set(r) >= {"text", "needs_confirm", "confirm_cmd"}
    assert isinstance(r["text"], str) and r["text"].strip()
    assert isinstance(r["needs_confirm"], bool)
    assert r["confirm_cmd"] is None or isinstance(r["confirm_cmd"], str)
    if r["needs_confirm"]:
        assert r["confirm_cmd"] and r["confirm_cmd"].startswith("/") and r["confirm_cmd"].endswith("yes")


def _mk(path, data=b"x" * 1000, old=True):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as fh:
        fh.write(data)
    if old:
        os.utime(path, (OLD, OLD))


def test_commands_table():
    assert len(pctools.COMMANDS) >= 15
    for name, meta in pctools.COMMANDS.items():
        assert meta["usage"].startswith("/" + name)
        assert meta["desc"] and meta["group"] == "PC"


def test_every_command_runs_safely():
    """Every command returns the contract shape and never raises (args without 'yes')."""
    args = {"big": tempfile.gettempdir(), "find": "zz_kaiyou_nothing_zz", "open": "zz_kaiyou_no_such_app",
            "kill": "zz_kaiyou_no_such_proc", "power": "", "top": "3"}
    for name in pctools.COMMANDS:
        t = time.time()
        r = pctools.run(name, args.get(name, ""))
        _shape(r)
        assert time.time() - t < 20, name


def test_unknown_and_slash_prefix():
    _shape(pctools.run("nope"))
    assert "Unknown" in pctools.run("nope")["text"]
    assert "PC at a glance" in pctools.run("/pc")["text"]


def test_run_never_raises():
    orig = pctools._HANDLERS["pc"]
    pctools._HANDLERS["pc"] = lambda a: 1 / 0
    try:
        r = pctools.run("pc")
        _shape(r)
        assert "failed" in r["text"]
    finally:
        pctools._HANDLERS["pc"] = orig


def test_clean_preview_does_not_delete():
    with tempfile.TemporaryDirectory() as d:
        old_f, new_f = os.path.join(d, "a", "old.tmp"), os.path.join(d, "new.tmp")
        _mk(old_f)
        _mk(new_f, old=False)
        orig = pctools._clean_targets
        pctools._clean_targets = lambda: [("Test temp", d)]
        try:
            r = pctools.run("clean")
        finally:
            pctools._clean_targets = orig
        _shape(r)
        assert r["needs_confirm"] and r["confirm_cmd"] == "/clean yes"
        assert os.path.exists(old_f) and os.path.exists(new_f)
        assert "Reclaimable" in r["text"]


def test_clean_yes_deletes_only_old_and_never_follows_links():
    with tempfile.TemporaryDirectory() as d, tempfile.TemporaryDirectory() as outside, ExitStack() as patches:
        old_f = os.path.join(d, "sub", "old.tmp")
        new_f = os.path.join(d, "fresh.tmp")
        precious = os.path.join(outside, "precious.wav")
        _mk(old_f, b"y" * 5000)
        _mk(new_f, old=False)
        _mk(precious)  # old, but lives outside the target
        link = os.path.join(d, "link_to_outside")
        try:
            os.symlink(outside, link, target_is_directory=True)
        except (OSError, NotImplementedError):
            # Restricted Windows accounts may forbid creating links. Simulate
            # the directory entry, leaving the scan and deletion paths intact.
            precious = os.path.join(link, "precious.wav")
            _mk(precious)
            scandir = os.scandir

            def scandir_with_link(path):
                if path != d:
                    return scandir(path)
                with scandir(path) as entries:
                    contents = [Mock(wraps=entry, path=entry.path, is_symlink=lambda: True)
                                if entry.path == link else entry for entry in entries]
                return MagicMock(__iter__=Mock(return_value=iter(contents)))

            patches.enter_context(patch.object(os, "scandir", scandir_with_link))
        os.utime(os.path.join(d, "sub"), (OLD, OLD))
        # os.utime backdates modification times while Windows also checks creation time.
        with patch.object(pctools, "_clean_targets", return_value=[("Test temp", d)]), \
                patch.object(pctools, "_age_ts", side_effect=lambda st: st.st_mtime):
            r = pctools.run("clean", "yes")
        _shape(r)
        assert not r["needs_confirm"]
        assert not os.path.exists(old_f), r["text"]
        assert os.path.exists(new_f), "fresh file must stay"
        assert os.path.exists(precious), "must never follow symlinks/junctions"
        assert os.path.lexists(link)
        assert "Freed" in r["text"]


def test_age_uses_creation_time_on_windows():
    now = time.time()
    stat = SimpleNamespace(st_mtime=OLD, st_ctime=now, st_birthtime=now)
    with patch.object(pctools, "IS_WIN", True):
        assert pctools._age_ts(stat) == now
        stat.st_ctime = stat.st_birthtime = OLD
        assert pctools._age_ts(stat) == OLD


def test_kill_requires_yes():
    pid = os.getpid() + 1
    with patch.object(pctools, "_procs", return_value=[(pid, "kaiyou_test", 1)]), \
            patch.object(pctools, "_kill_pid", return_value=True) as kill:
        r = pctools.run("kill", str(pid))
        _shape(r)
        assert r["needs_confirm"] and r["confirm_cmd"] == f"/kill {pid} yes"
        kill.assert_not_called()
        r = pctools.run("kill", f"{pid} yes")
        _shape(r)
        assert not r["needs_confirm"]
        assert "Closed 1 of 1" in r["text"]
        kill.assert_called_once_with(pid)


def test_kill_refuses_critical_and_self():
    orig = pctools._procs
    pctools._procs = lambda: [(777001, "csrss.exe", 5_000_000), (os.getpid(), "kaiyou_self", 1)]
    try:
        r = pctools.run("kill", "csrss yes")
        _shape(r)
        assert "critical" in r["text"] and not r["needs_confirm"]
        r = pctools.run("kill", f"{os.getpid()} yes")
        assert "KaiYou itself" in r["text"]
    finally:
        pctools._procs = orig


def test_power_and_boost_require_yes():
    calls = []
    plans = [("381b4222-f694-41f0-9685-ff5bb260df2e", "Balanced", True),
             ("8c5e7fda-e8bf-4a96-9a85-a6e23a8c635c", "High performance", False)]
    o_plans, o_sh = pctools._power_plans, pctools._sh
    pctools._power_plans = lambda: plans
    pctools._sh = lambda a, *k, **kw: (calls.append(a) or (0, ""))
    try:
        r = pctools.run("power")
        _shape(r)
        assert "Balanced" in r["text"] and not r["needs_confirm"]
        r = pctools.run("power", "high")
        assert r["needs_confirm"] and r["confirm_cmd"] == "/power high yes"
        r = pctools.run("boost")
        assert r["needs_confirm"] and r["confirm_cmd"] == "/boost yes"
        assert not any("/setactive" in a for a in calls), "nothing switched without yes"
        r = pctools.run("power", "high yes")
        assert any("/setactive" in a and plans[1][0] in a for a in calls)
        assert "switched" in r["text"]
    finally:
        pctools._power_plans, pctools._sh = o_plans, o_sh


def test_big_and_find_in_temp_tree():
    with tempfile.TemporaryDirectory() as d:
        _mk(os.path.join(d, "Samples", "kick_808.wav"), b"k" * 50_000)
        _mk(os.path.join(d, "Projects", "beat 808 v2.flp"), b"f" * 3000, old=False)
        _mk(os.path.join(d, "small.txt"), b"s")
        r = pctools.cmd_big(d, budget=3)
        _shape(r)
        assert "Samples" in r["text"] and "kick_808.wav" in r["text"]
        r = pctools.cmd_find("808", roots=[d])
        _shape(r)
        assert "2 found" in r["text"]
        assert r["text"].index("beat 808 v2.flp") < r["text"].index("kick_808.wav"), "newest first"
        assert "1 found" in pctools.cmd_find("*.flp", roots=[d])["text"]


def test_winget_parser():
    sample = ("\r   - \r   \\ \rName               Id                    Version   Available Source\r\n"
              "------------------------------------------------------------------------\n"
              "Discord            Discord.Discord       1.0.900   1.0.910   winget\n"
              "Google Chrome      Google.Chrome         120.0.1   121.0.2   winget\n"
              "2 upgrades available.\n")
    rows = pctools._parse_winget(sample)
    assert rows[0] == ["Discord", "Discord.Discord", "1.0.900", "1.0.910"]
    assert rows[1][0] == "Google Chrome" and len(rows) == 2


def test_helpers():
    assert pctools._split_yes("chrome yes") == ("chrome", True)
    assert pctools._split_yes("yesman") == ("yesman", False)
    assert pctools._human(1536) == "2 KB" and pctools._human(5 * 1024 ** 3) == "5.0 GB"
    assert "\\|" in pctools._table(["a"], [["x|y"]])


if __name__ == "__main__":
    fails = 0
    for k, f in list(globals().items()):
        if k.startswith("test_") and callable(f):
            try:
                f()
                print("PASS", k)
            except Exception as e:  # noqa: BLE001
                fails += 1
                print("FAIL", k, type(e).__name__, e)
    sys.exit(1 if fails else 0)
