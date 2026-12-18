# The user's Blackhole engine tests use bare imports; they run via test_selfsuite.BlackholeEngineSuite.
collect_ignore = ["blackhole"]

import os as _os

import pytest as _pytest


@_pytest.fixture(autouse=True)
def _isolate_env():
    """Each test leaves NOVA_HOME and the polite-gate cache exactly as it found them."""
    saved = _os.environ.get("NOVA_HOME")
    try:
        from nova import polite as _polite
        cache = dict(_polite._cache)
    except Exception:
        _polite, cache = None, None
    yield
    if saved is None:
        _os.environ.pop("NOVA_HOME", None)
    else:
        _os.environ["NOVA_HOME"] = saved
    if _polite is not None:
        _polite._cache.clear()
        _polite._cache.update(cache)
