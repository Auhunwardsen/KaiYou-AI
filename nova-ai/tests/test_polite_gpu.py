import time

from nova import polite


def test_gpu_busy_pauses_work(monkeypatch):
    saved, saved_gpu = dict(polite._cache), dict(polite._gpu_cache)
    try:
        monkeypatch.setattr(polite, "_notification_state", lambda: 5)
        monkeypatch.setattr(polite, "on_battery", lambda: False)
        monkeypatch.setattr(polite, "running_audio_app", lambda: None)
        monkeypatch.setattr(polite, "cpu_percent", lambda *a, **k: 5.0)
        monkeypatch.setattr(polite, "gpu_percent", lambda *a, **k: 95.0)
        ok, why = polite.ok_to_work(cache_seconds=0)
        assert not ok and "GPU busy" in why
        ok, _ = polite.ok_to_work(cache_seconds=0, check_gpu=False)
        assert ok
        monkeypatch.setattr(polite, "gpu_percent", lambda *a, **k: None)  # no nvidia-smi: never blocks
        assert polite.ok_to_work(cache_seconds=0)[0]
    finally:
        polite._cache.update(saved)
        polite._gpu_cache.update(saved_gpu)


def test_gpu_percent_without_nvidia_smi_is_none_and_cached(monkeypatch):
    import shutil
    monkeypatch.setattr(shutil, "which", lambda n: None)
    polite._gpu_cache.update(t=0.0, val=None)
    assert polite.gpu_percent(cache_seconds=0) is None
    polite._gpu_cache.update(t=time.time(), val=33.0)
    assert polite.gpu_percent() == 33.0
