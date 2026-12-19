# The user's Blackhole engine tests use bare imports; they run via test_selfsuite.BlackholeEngineSuite.
collect_ignore = ["blackhole"]

import os as _os

import pytest as _pytest


@_pytest.fixture(autouse=True)
def desktop_launches(monkeypatch):
    """Keep native window tests available, but intercept external shell launches."""
    from unittest.mock import Mock
    import webbrowser

    monkeypatch.setenv("KAIYOU_TEST_SESSION", "1")
    launches = Mock()
    if hasattr(_os, "startfile"):
        monkeypatch.setattr(_os, "startfile", launches.startfile)
    monkeypatch.setattr(webbrowser, "open", launches.browser)
    try:
        import winsound
    except ImportError:
        pass
    else:
        for method in ("PlaySound", "Beep", "MessageBeep"):
            monkeypatch.setattr(winsound, method, getattr(launches, method))
    try:
        import tkinter
    except ImportError:
        pass
    else:
        monkeypatch.setattr(tkinter.Misc, "bell", launches.bell)
    return launches


@_pytest.fixture(autouse=True)
def _isolate_env(request):
    """Each test leaves KAIYOU_HOME and the polite-gate cache exactly as it found them."""
    saved = _os.environ.get("KAIYOU_HOME")
    try:
        from kaiyou import polite as _polite
        cache = dict(_polite._cache)
    except Exception:
        _polite, cache = None, None
    yield
    # Tk image finalizers must run on the creating thread. Otherwise a later
    # mock HTTP worker can spend seconds trying to call a destroyed Tk root.
    if _opens_windows(request.node, _window_sources):
        import gc
        gc.collect()
    if saved is None:
        _os.environ.pop("KAIYOU_HOME", None)
    else:
        _os.environ["KAIYOU_HOME"] = saved
    if _polite is not None:
        _polite._cache.clear()
        _polite._cache.update(cache)


_window_sources = {}
_GUI_MARKERS = ("tkinter", "Tk(", "KaiYouWindow", "live_center", "embedded_tool", "from kaiyou import hub", "kaiyou.hub",
                "kaiyou.gui", "from kaiyou import gui")


def _opens_windows(item, cache):
    """True when the test function (or a module whose every test is GUI, like test_gui.py) opens windows."""
    import inspect
    path = str(item.fspath)
    if path not in cache:
        try:
            with open(path, encoding="utf-8", errors="replace") as f:
                cache[path] = f.read()
        except OSError:
            cache[path] = ""
    name = _os.path.basename(path)
    if name in ("test_gui.py", "test_center.py", "test_hub.py"):
        return any(m in cache[path] for m in _GUI_MARKERS)
    fn = getattr(item, "function", None)
    try:
        src = inspect.getsource(fn) if fn is not None else ""
    except (OSError, TypeError):
        src = ""
    return any(m in src for m in _GUI_MARKERS)


def pytest_collection_modifyitems(config, items):
    """KAIYOU_HEADLESS_TESTS=1 (used by self-repair background runs): skip tests that open windows,
    so testing never steals focus from whatever the user is doing."""
    if _os.environ.get("KAIYOU_HEADLESS_TESTS") != "1":
        return
    cache = {}
    skip = _pytest.mark.skip(reason="headless run: test opens windows")
    for item in items:
        if _opens_windows(item, cache):
            item.add_marker(skip)


@_pytest.fixture(autouse=True)
def _generation_in_process(monkeypatch):
    """Tests mock torch and diffusers in this process, so generation runs in-process unless a test asks for the
    worker (tests/test_genworker.py sets KAIYOU_GEN_WORKER=process itself)."""
    monkeypatch.setenv("KAIYOU_GEN_WORKER", "inprocess")
    from kaiyou import create as _create
    _create._ENGINE[0] = None
    yield
    _create._ENGINE[0] = None
