"""Battery readers and the non-blocking processor reading of polite.py."""
import time

from kaiyou import polite


def _supply(root, name, **files):
    d = root / name
    d.mkdir()
    for k, v in files.items():
        (d / k).write_text(v, encoding="utf-8")


def test_linux_battery_discharging_without_mains(tmp_path):
    _supply(tmp_path, "BAT0", type="Battery\n", status="Discharging\n")
    _supply(tmp_path, "AC", type="Mains\n", online="0\n")
    assert polite.linux_on_battery(str(tmp_path)) is True


def test_linux_battery_plugged_desktop_or_unknown_is_false(tmp_path):
    _supply(tmp_path, "BAT0", type="Battery\n", status="Discharging\n")
    _supply(tmp_path, "AC", type="Mains\n", online="1\n")
    assert polite.linux_on_battery(str(tmp_path)) is False  # mains online wins
    assert polite.linux_on_battery(str(tmp_path / "missing")) is False
    empty = tmp_path / "empty"
    empty.mkdir()
    assert polite.linux_on_battery(str(empty)) is False


def test_linux_battery_charging_is_not_battery(tmp_path):
    _supply(tmp_path, "BAT0", type="Battery\n", status="Charging\n")
    assert polite.linux_on_battery(str(tmp_path)) is False


def test_parse_pmset_batt():
    assert polite.parse_pmset_batt("Now drawing from 'Battery Power'\n -InternalBattery-0 55%; discharging") is True
    assert polite.parse_pmset_batt("Now drawing from 'AC Power'\n") is False
    assert polite.parse_pmset_batt("") is None
    assert polite.parse_pmset_batt(None) is None


def test_on_battery_dispatches_by_platform(monkeypatch):
    monkeypatch.setattr(polite, "IS_WIN", False)
    monkeypatch.setattr(polite, "linux_on_battery", lambda *a: True)
    monkeypatch.setattr(polite, "_mac_on_battery", lambda *a: True)
    monkeypatch.setattr(polite.sys, "platform", "linux")
    assert polite.on_battery() is True
    monkeypatch.setattr(polite.sys, "platform", "darwin")
    assert polite.on_battery() is True
    monkeypatch.setattr(polite.sys, "platform", "freebsd")
    assert polite.on_battery() is False


def _reset_cpu(monkeypatch):
    monkeypatch.setattr(polite, "_cpu_state", {"thread": object(), "samples": polite.deque(maxlen=3),
                                                "t": 0.0, "asked": 0.0})  # a "running" sampler that never ticks


def test_cpu_recent_uses_fresh_samples_without_blocking(monkeypatch):
    _reset_cpu(monkeypatch)
    polite._cpu_state["samples"].extend([10.0, 30.0])
    polite._cpu_state["t"] = time.monotonic()
    monkeypatch.setattr(polite, "cpu_percent", lambda *a, **k: (_ for _ in ()).throw(AssertionError("blocked")))
    assert polite.cpu_percent_recent() == 30.0  # busiest of the recent readings


def test_cpu_recent_never_trusts_a_stale_value(monkeypatch):
    _reset_cpu(monkeypatch)
    polite._cpu_state["samples"].extend([1.0, 2.0])
    polite._cpu_state["t"] = time.monotonic() - polite.CPU_MAX_AGE - 1
    monkeypatch.setattr(polite, "cpu_percent", lambda *a, **k: 88.0)
    assert polite.cpu_percent_recent() == 88.0  # measured fresh, so load is seen
    polite._cpu_state["samples"].clear()
    polite._cpu_state["samples"].append(1.0)  # too few readings are also not trusted
    polite._cpu_state["t"] = time.monotonic()
    assert polite.cpu_percent_recent() == 88.0


def test_ok_to_work_waits_when_stale_cpu_would_hide_load(monkeypatch):
    _reset_cpu(monkeypatch)
    polite._cpu_state["samples"].extend([0.0, 0.0])
    polite._cpu_state["t"] = time.monotonic() - 60
    saved = dict(polite._cache)
    try:
        monkeypatch.setattr(polite, "_notification_state", lambda: 5)
        monkeypatch.setattr(polite, "fullscreen_app", lambda: None)
        monkeypatch.setattr(polite, "on_battery", lambda: False)
        monkeypatch.setattr(polite, "running_audio_app", lambda: None)
        monkeypatch.setattr(polite, "cpu_percent", lambda *a, **k: 90.0)
        ok, why = polite.ok_to_work(cache_seconds=0, check_gpu=False)
        assert not ok and "CPU busy" in why
    finally:
        polite._cache.update(saved)


def test_real_sampler_starts_reads_and_ok_to_work_does_not_block():
    polite._cpu_state.update(thread=None, t=0.0)
    polite._cpu_state["samples"].clear()
    first = polite.cpu_percent_recent()  # blocks once (0.4 s) while the sampler starts
    assert 0.0 <= first <= 100.0
    time.sleep(polite.CPU_SAMPLE_EVERY * 2.3)
    t0 = time.perf_counter()
    val = polite.cpu_percent_recent()
    assert time.perf_counter() - t0 < 0.1 and 0.0 <= val <= 100.0


def test_wireless_mouse_battery_is_not_the_computer_running_on_battery(tmp_path):
    from kaiyou import polite as P
    mouse = tmp_path / "hidpp_battery_0"
    mouse.mkdir()
    for key, value in {"type": "Battery", "status": "Discharging", "scope": "Device"}.items():
        (mouse / key).write_text(value, encoding="utf-8")
    assert P.linux_on_battery(str(tmp_path)) is False
    laptop = tmp_path / "BAT0"
    laptop.mkdir()
    (laptop / "type").write_text("Battery", encoding="utf-8")
    (laptop / "status").write_text("Discharging", encoding="utf-8")
    assert P.linux_on_battery(str(tmp_path)) is True
