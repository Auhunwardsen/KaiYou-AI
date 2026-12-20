import time

from kaiyou import polite


def test_gpu_busy_pauses_work(monkeypatch):
    saved, saved_gpu = dict(polite._cache), dict(polite._gpu_cache)
    try:
        monkeypatch.setattr(polite, "_notification_state", lambda: 5)
        monkeypatch.setattr(polite, "on_battery", lambda: False)
        monkeypatch.setattr(polite, "running_audio_app", lambda: None)
        monkeypatch.setattr(polite, "cpu_percent_recent", lambda *a, **k: 5.0)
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


def test_gpu_percent_without_any_reader_is_none_and_cached(monkeypatch):
    import shutil
    monkeypatch.setattr(shutil, "which", lambda n: None)
    monkeypatch.setattr(polite, "_windows_3d_percent", lambda *a: None)
    monkeypatch.setattr(polite, "_linux_sysfs_percent", lambda: None)
    polite._gpu_cache.update(t=0.0, val=None)
    assert polite.gpu_percent(cache_seconds=0) is None
    polite._gpu_cache.update(t=time.time(), val=33.0)
    assert polite.gpu_percent() == 33.0


def test_gpu_percent_works_without_nvidia(monkeypatch):
    """AMD/Intel: no nvidia-smi, the OS counters are used instead."""
    monkeypatch.setattr(polite, "_nvidia_percent", lambda: None)
    monkeypatch.setattr(polite, "_windows_3d_percent", lambda *a: 81.0)
    monkeypatch.setattr(polite, "_linux_sysfs_percent", lambda: 81.0)
    polite._gpu_cache.update(t=0.0, val=None)
    assert polite.gpu_percent(cache_seconds=0) == 81.0
    polite._gpu_cache.update(t=0.0, val=None)


def test_audio_apps_on_any_os():
    for name in ("FL64.exe", "FL Studio 2025", "Ableton Live 12 Suite.exe", "Logic Pro X", "REAPER", "bitwig-studio",
                 "Reason.exe", "obs"):
        assert polite.is_audio_app(name), name
    for name in ("flux.exe", "reasonlabs.exe", "explorer.exe", "observer", "steam.exe"):
        assert not polite.is_audio_app(name), name


def test_real_readers_do_not_crash():
    polite._gpu_cache.update(t=0.0, val=None)
    val = polite.gpu_percent(cache_seconds=0)
    assert val is None or 0.0 <= val <= 100.0
    polite._gpu_cache.update(t=0.0, val=None)


def test_gpu_command_without_nvidia_tool(monkeypatch):
    from kaiyou import hwprofile, pctools
    monkeypatch.setattr(pctools, "_nvsmi", lambda: None)
    monkeypatch.setattr(pctools, "_ollama_loaded", lambda: None)
    monkeypatch.setattr(polite, "gpu_percent", lambda *a, **k: 42.0)
    monkeypatch.setattr(hwprofile, "detect", lambda *a, **k: {"gpus": [
        {"name": "Intel UHD", "vram_gb": 2, "integrated": True}, {"name": "AMD Radeon RX 7800 XT", "vram_gb": 16}]})
    text = pctools.cmd_gpu()["text"]
    assert text.index("Radeon") < text.index("Intel") and "42%" in text and "missing" not in text
