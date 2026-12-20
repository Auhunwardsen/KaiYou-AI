"""The compute fabric: split, price, place, run one slice at a time, reuse what was already done."""
import pytest

from kaiyou import compute_fabric as F


class _Room:
    ram_free_mb = 20000
    busy = False
    on_battery = False


class _Tight:
    ram_free_mb = 2048
    busy = False
    on_battery = False


def test_split_cuts_a_job_into_equal_atoms_and_counts_them():
    atoms = F.split({"label": "render", "seconds": 320, "ram_mb": 2048}, atoms=32)
    assert len(atoms) == 32
    assert abs(sum(a.seconds for a in atoms) - 320) < 1e-6
    assert atoms[0].label == "render[1/32]" and atoms[-1].label == "render[32/32]"


def test_split_never_goes_past_the_ceiling_or_below_one():
    assert len(F.split({"label": "x", "seconds": 10}, atoms=9999)) == F.MAX_ATOMS
    assert len(F.split({"label": "x", "seconds": 10}, atoms=0)) == 1


def test_peak_is_the_largest_atom_not_the_sum():
    fab = F.Fabric(sample=_Room())
    fab.plan({"label": "render", "seconds": 320, "ram_mb": 2048, "vram_mb": 1024}, atoms=32)
    assert fab.peak()["ram_mb"] == 2048
    assert fab.total()["atoms"] == 32


def test_place_gives_every_atom_the_cheapest_tier_that_can_hold_it():
    atoms = F.split({"label": "r", "seconds": 100, "ram_mb": 1024}, atoms=4)
    placements = F.place(atoms, sample=_Room())
    assert all(p.route == "local-now" for p in placements)


def test_an_atom_too_big_for_the_machine_is_refused_with_its_number():
    atoms = F.split({"label": "huge", "seconds": 100, "ram_mb": 900000}, atoms=2)
    placements = F.place(atoms, sample=_Tight())
    assert all(p.route == "refused" for p in placements)
    assert "RAM" in placements[0].reason


def test_run_holds_a_slice_per_atom_and_gives_it_back(tmp_path):
    from kaiyou import hexstore
    store = hexstore.HexStore(str(tmp_path / "k.hex"))
    fab = F.Fabric(store=store, sample=_Room())
    fab.plan({"label": "r", "seconds": 32, "ram_mb": 512}, atoms=4)
    ran = []
    fab.run(lambda atom: ran.append(atom.label) or True)
    assert len(ran) == 4
    assert fab.status()["counts"] == {"done": 4}
    keys = [str(k) for k, _, _ in store.records_with_meta()]
    assert sum("hw:route:" in k and "held" in k for k in keys) == 4
    assert sum("hw:route:" in k and "released" in k for k in keys) == 4


def test_a_refused_atom_fails_the_job_instead_of_running_anyway():
    fab = F.Fabric(sample=_Tight())
    fab.plan({"label": "huge", "seconds": 100, "ram_mb": 900000}, atoms=2)
    ran = []
    fab.run(lambda atom: ran.append(atom.label) or True)
    assert ran == []
    assert "refused" in fab.note


def test_what_was_priced_and_done_is_reused_by_the_next_job(tmp_path):
    from kaiyou import hexstore
    store = hexstore.HexStore(str(tmp_path / "k.hex"))
    first = F.Fabric(store=store, sample=_Room())
    first.plan({"label": "r", "seconds": 32, "ram_mb": 512}, atoms=4)
    first.run(lambda atom: True)
    second = F.Fabric(store=store, sample=_Room())
    second.plan({"label": "r", "seconds": 32, "ram_mb": 512}, atoms=4)
    assert all(a.data.get("_priced") for a in second.atoms)
    for atom in second.atoms:
        atom.status = "done"
    ran = []
    second.run(lambda atom: ran.append(atom.label) or True)
    assert ran == []


def test_a_deferred_route_skips_the_atom_rather_than_failing_it():
    class _Busy:
        ram_free_mb = 20000
        busy = True
        on_battery = False
    fab = F.Fabric(sample=_Busy())
    fab.plan({"label": "r", "seconds": 32, "ram_mb": 512}, atoms=2)
    fab.run(lambda atom: True)
    assert fab.status()["counts"].get("skipped") == 2
    assert "waiting" in fab.note


def test_describe_reports_atoms_and_the_peak():
    fab = F.Fabric(sample=_Room())
    fab.plan({"label": "r", "seconds": 32, "ram_mb": 512}, atoms=4)
    text = fab.describe()
    assert "4 atom(s)" in text and "peak" in text


def test_a_refused_or_deferred_lease_gives_the_slice_back(monkeypatch):
    from kaiyou import hardware_layer as H
    from kaiyou import slices
    slices.reset()
    for status in ("deferred", "refused"):
        fab = F.Fabric(sample=_Room())
        fab.plan({"label": "r", "seconds": 1, "ram_mb": 512}, atoms=2)
        monkeypatch.setattr(fab, "_hold", lambda atom, cores: H.Lease(H.Device(), status=status, reason="changed"))
        fab.run(lambda atom: True)
        assert slices.busy() is None


def test_recent_is_newest_first(tmp_path):
    from kaiyou import hexstore
    store = hexstore.HexStore(str(tmp_path / "k.hex"))
    for i in range(7):
        store.put(f"fabric:{1700000000000 + i}", str(i))
    assert [r["value"] for r in F.recent(store, limit=3)] == [b"6", b"5", b"4"]
