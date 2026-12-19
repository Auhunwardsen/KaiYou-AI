"""Undo gaps: /clean and the browser cache clear are journaled as not undoable; debloat is revertible (all fakes)."""
import os
import sys
import tempfile
import time
import types
from unittest.mock import patch

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest  # noqa: E402

from kaiyou import journal, optimize, pctools  # noqa: E402

OLD = time.time() - 3 * 86400


@pytest.fixture()
def home(monkeypatch):
    with tempfile.TemporaryDirectory() as d:
        monkeypatch.setenv("KAIYOU_HOME", d)
        yield d


def _mk(path, data=b"x" * 1000):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as fh:
        fh.write(data)
    os.utime(path, (OLD, OLD))


class FakeWinreg:
    HKEY_CURRENT_USER = "HKCU"
    HKEY_LOCAL_MACHINE = "HKLM"
    REG_DWORD = 4

    def __init__(self):
        self.store = {}

    def CreateKey(self, hive, path):
        outer = self

        class K:
            def __enter__(s):
                return (hive, path)

            def __exit__(s, *a):
                return False
        return K()

    def SetValueEx(self, k, name, _r, _t, val):
        self.store[(k, name)] = val

    def DeleteValue(self, k, name):
        self.store.pop((k, name), None)


def test_clean_is_journaled_and_revert_reports_not_undoable(home):
    with tempfile.TemporaryDirectory() as d:
        f = os.path.join(d, "old.tmp")
        _mk(f, b"y" * 5000)
        with patch.object(pctools, "_clean_targets", return_value=[("Test temp", d)]), \
                patch.object(pctools, "_age_ts", side_effect=lambda st: st.st_mtime):
            pre = pctools.run("clean", "")
            assert "cannot be restored" in pre["text"] and pre["needs_confirm"]
            assert os.path.exists(f)
            pctools.run("clean", "yes")
        assert not os.path.exists(f)
    items = journal.listing()
    assert len(items) == 1 and items[0]["undo"]["type"] == "cleared"
    assert "cannot be undone" in items[0]["desc"]
    shown = journal.run("changes")["text"]
    assert "cannot be undone" in shown
    out = journal.revert("all")
    assert "cannot be undone" in out and "FAILED" not in out


def test_browser_cache_clear_is_journaled(home):
    with tempfile.TemporaryDirectory() as la:
        root = os.path.join(la, "Google", "Chrome", "User Data")
        cache = os.path.join(root, "Default", "Cache")
        _mk(os.path.join(cache, "data_0"), b"z" * 2000)
        with patch.dict(os.environ, {"LOCALAPPDATA": la}), \
                patch.object(optimize, "_proc_running", return_value=False):
            pre = optimize.chrome_check("clear", False)
            assert pre["needs_confirm"] and "cannot be undone" in pre["text"]
            assert os.path.isdir(cache)
            optimize.chrome_check("clear", True)
        assert not os.path.isdir(cache)
    items = journal.listing()
    assert len(items) == 1 and items[0]["undo"]["type"] == "cleared"
    assert "cannot be undone" in journal.revert("last")


def test_cleared_does_not_block_other_entries(home):
    moved_to = os.path.join(home, "q", "a.txt")
    orig = os.path.join(home, "orig", "a.txt")
    _mk(moved_to)
    journal.record("move", "moved a", {"type": "moves", "pairs": [[moved_to, orig]]})
    journal.record("clean", "cleared", {"type": "cleared", "what": "x", "bytes": 1})
    out = journal.revert("all")
    assert "FAILED" not in out and os.path.exists(orig)
    assert journal.listing() == []


def test_debloat_can_be_reverted(home):
    fake = FakeWinreg()
    ads = next(iter(optimize.ADS_VALUES))
    key = ("HKCU", optimize.CDM)
    fake.store[(key, ads)] = 1  # ads currently on
    app = next(iter(optimize.DEBLOAT_SAFE))
    pk = [{"name": app, "full": app + "_1.0", "nonremovable": False}]
    ps_calls = []

    def fake_ps(cmd, timeout=12):
        ps_calls.append(cmd)
        return "ok"

    def fake_reg(root, path, name):
        return fake.store.get(((root.replace("HKEY_CURRENT_USER", "HKCU"), path), name))

    with patch.dict(sys.modules, {"winreg": fake}), \
            patch.object(optimize, "IS_WIN", True), patch.object(journal, "IS_WIN", True), \
            patch.object(optimize, "_appx_list", return_value=pk), \
            patch.object(optimize, "_ps", side_effect=fake_ps), \
            patch.object(optimize, "_reg", side_effect=fake_reg), \
            patch.object(optimize, "BACKUP", os.path.join(home, "backup.json")):
        pre = optimize.debloat("", False)
        assert pre["needs_confirm"] and not ps_calls
        optimize.debloat("", True)
        assert len(ps_calls) == 1 and "Remove-AppxPackage" in ps_calls[0]
        assert fake.store[(key, ads)] == 0
        kinds = [e["undo"]["type"] for e in journal.listing()]
        assert "appx" in kinds and "registry" in kinds
        out = journal.revert("all")
        assert "FAILED" not in out and "Microsoft Store" in out
        assert fake.store[(key, ads)] == 1
        assert journal.listing() == []
