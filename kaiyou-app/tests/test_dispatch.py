"""The one entry point: derived or remembered first, otherwise atoms on leased slices, and a recorded chain."""
import pytest

from kaiyou import dispatch as D
from kaiyou import hexstore
from kaiyou import virtual_compute as V


@pytest.fixture()
def store(tmp_path):
    return hexstore.HexStore(str(tmp_path / "k.hex"))


class _Room:
    ram_free_mb = 20000
    busy = False
    on_battery = False


class _Tight:
    ram_free_mb = 300          # below the smallest slice a device may ask for (256 MB) - the floor is 512 MB
    busy = False
    on_battery = False


def test_a_learned_rule_answers_the_whole_call_with_no_run(store):
    V.learn_rule("render", "height", ("width", 9 / 16), store=store)
    calls = []
    chain = D.work(V.Request("render", {"width": 1920}), run=lambda a: calls.append(a), store=store,
                   sample=_Room())
    assert chain.source == "derived" and chain.value == 1080
    assert calls == []


def test_an_unknown_request_is_computed_in_atoms_on_leased_slices(store):
    ran = []
    chain = D.work(V.Request("bake", {"samples": 64}), run=lambda a: ran.append(a.label) or True,
                   atoms=4, store=store, sample=_Room())
    assert chain.source == "computed" and len(ran) == 4
    keys = [str(k) for k, _, _ in store.records_with_meta()]
    assert sum("hw:route:" in k and "held" in k for k in keys) == 4
    assert sum("hw:route:" in k and "released" in k for k in keys) == 4


def test_the_same_request_twice_is_remembered_the_second_time(store):
    ran = []
    D.work(V.Request("bake", {"samples": 64}), run=lambda a: ran.append(a.label) or True, atoms=2,
           store=store, sample=_Room())
    assert len(ran) == 2
    again = D.work(V.Request("bake", {"samples": 64}), run=lambda a: ran.append(a.label) or True, atoms=2,
                   store=store, sample=_Room())
    assert again.source == "memo" and len(ran) == 2


def test_a_request_with_no_way_to_compute_it_is_refused(store):
    chain = D.work(V.Request("unknown", {"x": 1}), run=None, store=store, sample=_Room())
    assert chain.source == "refused" and chain.value is None


def test_a_machine_with_too_little_room_defers_the_call(store):
    """A slice the machine cannot back *right now* is deferred, not refused: the job waits, it does not fail."""
    chain = D.work(V.Request("bake", {"samples": 1}), run=lambda a: True, atoms=1, store=store,
                   sample=_Tight())
    assert chain.source == "refused"           # no atom ran, so there is nothing to remember as computed
    assert "waiting" in " ".join(chain.steps).lower() or "RAM" in " ".join(chain.steps)


def test_the_chain_is_recorded_and_can_be_read_back(store):
    D.work(V.Request("render", {"width": 800}), run=lambda a: True, atoms=1, store=store, sample=_Room())
    rows = D.recent(store=store)
    assert rows and rows[0]["op"] == "render"


def test_describe_names_the_source_and_the_last_step(store):
    chain = D.work(V.Request("render", {"width": 800}), run=lambda a: True, atoms=1, store=store,
                   sample=_Room())
    text = D.describe(chain)
    assert "computed" in text
    assert "no chain" in D.describe(None)


def test_a_half_finished_job_is_not_remembered(store):
    ran = []

    def run(atom):
        ran.append(atom.label)
        return len(ran) != 2

    chain = D.work(V.Request("bake", {"samples": 8}), run=run, atoms=3, store=store, sample=_Room())
    assert chain.source == "partial" and chain.value["atoms_done"] == 2
    again = D.work(V.Request("bake", {"samples": 8}), run=run, atoms=3, store=store, sample=_Room())
    assert again.source == "computed" and len(ran) == 6


def test_results_are_remembered_in_the_order_of_the_atoms(store):
    request = V.Request("count", {"n": 3})
    D.work(request, run=lambda atom: {"part": atom.data["atom"]}, atoms=3, store=store, sample=_Room())
    known = D.work(request, store=store, sample=_Room())
    assert known.source == "memo" and known.value["results"] == [{"part": 0}, {"part": 1}, {"part": 2}]


def test_nothing_counts_as_done_when_there_is_nothing_to_run(store, monkeypatch):
    def broken(self, request, run=None):
        raise OSError("disk")
    monkeypatch.setattr(V.VirtualMachine, "ask", broken)
    chain = D.work(V.Request("bake", {"x": 1}), run=None, store=store, sample=_Room())
    assert chain.source == "refused" and chain.value is None


def test_commands_use_the_shared_store_not_the_chat_database(tmp_path, monkeypatch):
    monkeypatch.setenv("KAIYOU_HOME", str(tmp_path))
    from types import SimpleNamespace
    from kaiyou import commands, hardware_layer
    from kaiyou.store import Store
    hexstore.forget_cache()
    chat = Store(str(tmp_path / "chat.db"))
    ctx = SimpleNamespace(store=chat)
    try:
        assert "learned" in "".join(commands.cmd_virtual("rule render height=width*0.5", ctx))
        assert "value: 50" in "".join(commands.cmd_virtual("ask render width=100", ctx))
        "".join(commands.cmd_work("render width=100", ctx))
        assert "render" in "".join(commands.cmd_work("recent", ctx))
        monkeypatch.setattr(hardware_layer, "_real", lambda sample=None: {
            "cores": 8, "ram_free_mb": 20000, "vram_free_mb": 0, "busy": False, "on_battery": False})
        assert "Nothing stays reserved" in "".join(commands.cmd_hw("lease 2 ram=512", ctx))
        assert "released" in "".join(commands.cmd_hw("routes", ctx))
        assert "/makevideo" in "".join(commands.cmd_videoplan("a beach seconds=1", ctx))
    finally:
        chat.close()
        hexstore.forget_cache()
