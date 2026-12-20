"""Imaginary hardware: a described slice, leased from the real machine, never faked."""
import pytest

from kaiyou import hardware_layer as H


class _Room:
    cores, vram_free_mb = 16, 8192      # the test describes the machine, so it holds on any PC
    ram_free_mb = 20000
    busy = False
    on_battery = False


class _Busy:
    cores, vram_free_mb = 16, 8192      # the test describes the machine, so it holds on any PC
    ram_free_mb = 20000
    busy = True
    on_battery = False


class _Tight:
    ram_free_mb = 2048
    busy = False
    on_battery = False


def test_device_numbers_are_clamped_and_pure():
    d = H.Device(cores=0, ram_mb=1, vram_mb=-5, seconds=0)
    assert d.cores == 1 and d.ram_mb == 256 and d.vram_mb == 0 and d.seconds == 1
    big = H.Device(cores=9999, ram_mb=99999999)
    assert big.cores == H.MAX_CORES and big.ram_mb == H.MAX_RAM_MB


def test_the_router_holds_a_slice_the_machine_can_back():
    route = H.Router().plan(H.Device(cores=4, ram_mb=4096, vram_mb=1024, seconds=600), sample=_Room())
    assert route.kind == "local-now"


def test_a_busy_owner_defers_the_slice_not_refuses_it():
    route = H.Router().plan(H.Device(cores=4, ram_mb=4096), sample=_Busy())
    assert route.kind == "local-deferred"
    assert "busy" in route.reason


def test_a_slice_the_machine_cannot_back_is_refused_with_its_number():
    route = H.Router().plan(H.Device(cores=4, ram_mb=4096), sample=_Tight())
    assert route.kind == "refused"
    assert "RAM" in route.reason


def test_a_named_remote_machine_can_back_what_this_one_cannot():
    router = H.Router(remote=lambda device: device.ram_mb <= 8192)
    route = router.plan(H.Device(cores=4, ram_mb=4096), sample=_Tight())
    assert route.kind == "remote"


def test_lease_is_held_only_when_the_route_is_local_now():
    held = H.lease(H.Device(cores=4, ram_mb=4096), sample=_Room(), store=None)
    assert held.held and held.status == "held"
    deferred = H.lease(H.Device(cores=4, ram_mb=4096), sample=_Busy(), store=None)
    assert deferred.status == "deferred" and not deferred.held
    refused = H.lease(H.Device(cores=4, ram_mb=4096), sample=_Tight(), store=None)
    assert refused.status == "refused"


def test_release_gives_the_slice_back_and_is_idempotent():
    held = H.lease(H.Device(cores=4, ram_mb=4096), sample=_Room(), store=None)
    assert H.release(held).status == "released"
    assert H.release(held).status == "released"


def test_apply_limits_tells_the_tool_how_much_machine_it_may_use():
    device = H.Device(cores=3, ram_mb=4096, vram_mb=0)
    argv = H.apply_limits(["blender", "-b", "--python", "s.py"], device, tool="blender", op="render")
    assert "--threads" in argv and argv[argv.index("--threads") + 1] == "3"
    assert "-noaudio" in argv
    unreal = H.apply_limits(["UnrealEditor"], device, tool="unreal")
    assert "-unattended" in unreal and "-nullrhi" in unreal


def test_env_for_caps_the_threads_the_tool_reads():
    env = H.env_for(H.Device(cores=5, ram_mb=4096, vram_mb=2048))
    assert env["OMP_NUM_THREADS"] == "5" and env["KAIYOU_SLICE_CORES"] == "5"
    assert env["KAIYOU_SLICE_VRAM_MB"] == "2048"


def test_limits_for_is_pure_numbers():
    device = H.Device(cores=2, ram_mb=1024, vram_mb=0, seconds=120)
    assert H.limits_for(device)["threads"] == 2
    assert H.limits_for(device)["seconds"] == 120


def test_probe_reports_the_biggest_slice_this_machine_could_back():
    info = H.probe(sample=_Room())
    assert info["biggest"]["cores"] >= 1
    assert info["biggest"]["ram_mb"] <= _Room.ram_free_mb
    assert info["busy"] is False


def test_describe_says_what_state_the_slice_is_in():
    held = H.lease(H.Device(cores=4, ram_mb=4096), sample=_Room(), store=None)
    assert "held" in H.describe(held)
    assert "4 cores" in H.describe(held)
    assert "no lease" in H.describe(None)


def test_routes_are_recorded_in_the_store(tmp_path):
    from kaiyou import hexstore
    store = hexstore.HexStore(str(tmp_path / "k.hex"))
    H.lease(H.Device(cores=4, ram_mb=4096), sample=_Room(), store=store)
    rows = H.recent_routes(store=store)
    assert rows and rows[0]["status"] == "held"


def test_two_leases_in_the_same_moment_are_both_recorded(tmp_path, monkeypatch):
    from kaiyou import hexstore
    store = hexstore.HexStore(str(tmp_path / "k.hex"))
    monkeypatch.setattr(H.time, "time", lambda: 1_700_000_000.0)
    for _ in range(3):
        H._record(H.Lease(H.Device(), at=1_700_000_000.0), store)
    assert len(H.recent_routes(store=store)) == 3
