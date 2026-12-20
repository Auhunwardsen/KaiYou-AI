"""Virtual compute: derived first, remembered second, computed only when it must be."""
import pytest

from kaiyou import hexstore
from kaiyou import virtual_compute as V


@pytest.fixture()
def store(tmp_path):
    return hexstore.HexStore(str(tmp_path / "k.hex"))


def test_fingerprint_depends_on_what_was_asked_not_on_the_clock():
    a = V.fingerprint(V.Request("render", {"width": 1920, "height": 1080}))
    b = V.fingerprint(V.Request("render", {"height": 1080, "width": 1920}))
    assert a == b
    assert a != V.fingerprint(V.Request("render", {"width": 1280}))


def test_a_first_ask_computes_and_a_second_ask_remembers(store):
    calls = []
    vm = V.VirtualMachine(store=store)

    def run(req):
        calls.append(req.op)
        return {"file": "out.png", "seconds": 4.0}

    first = vm.ask(V.Request("render", {"width": 1920}), run=run)
    assert first.source == "computed" and calls == ["render"]
    second = vm.ask(V.Request("render", {"width": 1920}), run=run)
    assert second.source == "memo" and calls == ["render"]
    assert second.instant


def test_a_learned_rule_answers_without_computing(store):
    V.learn_rule("render", "height", ("width", 9 / 16), store=store)
    calls = []
    vm = V.VirtualMachine(store=store)
    answer = vm.ask(V.Request("render", {"width": 1920}), run=lambda r: calls.append(r.op) or 1)
    assert answer.source == "derived"
    assert answer.value == 1080
    assert calls == []
    assert "width=1920" in " ".join(answer.chain)


def test_derive_returns_none_when_the_source_parameter_is_missing(store):
    V.learn_rule("render", "height", ("width", 9 / 16), store=store)
    assert V.derive(V.Request("render", {"samples": 64}), store=store) is None


def test_an_unknown_request_with_no_way_to_compute_it_is_refused_not_invented(store):
    vm = V.VirtualMachine(store=store)
    answer = vm.ask(V.Request("bake", {"samples": 512}))
    assert answer.source == "refused" and answer.value is None


def test_what_was_computed_is_stored_with_what_it_cost(store):
    vm = V.VirtualMachine(store=store)
    vm.ask(V.Request("render", {"width": 800}), run=lambda r: {"file": "a.png", "seconds": 7.0})
    memo = vm.recall(V.Request("render", {"width": 800}))
    assert memo["seconds"] == 7.0 and memo["value"] == {"file": "a.png", "seconds": 7.0}


def test_stats_count_what_was_instant(store):
    V.learn_rule("render", "height", ("width", 9 / 16), store=store)
    vm = V.VirtualMachine(store=store)
    vm.ask(V.Request("render", {"width": 1920}))
    vm.ask(V.Request("bake", {"samples": 1}))
    stats = vm.stats()
    assert stats["asked"] == 2 and stats["instant"] == 1
    assert stats["hit_rate"] == 0.5


def test_describe_says_where_the_answer_came_from(store):
    V.learn_rule("render", "height", ("width", 9 / 16), store=store)
    vm = V.VirtualMachine(store=store)
    answer = vm.ask(V.Request("render", {"width": 1920}))
    assert "derived" in V.describe(answer) and "height=1080" in V.describe(answer)
    assert "no answer" in V.describe(None)


def test_rules_are_read_back_from_the_store(store):
    V.learn_rule("render", "height", ("width", 0.5625), store=store)
    assert V.rules_for("render", store=store) == {"height": ("width", 0.5625)}


def test_an_exact_answer_beats_a_derived_part_of_it(store):
    vm = V.VirtualMachine(store=store)
    request = V.Request("render", {"width": 1920})
    vm.remember(request, {"file": "a.png"}, seconds=5)
    V.learn_rule("render", "height", ("width", 9 / 16), store=store)
    assert vm.ask(request).source == "memo"
