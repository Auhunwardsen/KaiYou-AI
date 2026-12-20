"""Quantum choice: probabilities, interference, measurement, and a grid of candidates for a step."""
import random

import pytest

from kaiyou import quantum as Q


def test_probabilities_are_weights_over_the_total():
    space = Q.Space([Q.Candidate("a", 3), Q.Candidate("b", 1)])
    assert [round(p, 3) for p in space.probabilities()] == [0.75, 0.25]
    assert abs(sum(space.probabilities()) - 1.0) < 1e-9


def test_a_superposition_needs_a_candidate():
    with pytest.raises(ValueError):
        Q.Space([])


def test_interference_reinforces_agreement_and_damps_the_loner():
    a = Q.Candidate("A", 1.0, data={"extra": {"roughness": 0.1}})
    b = Q.Candidate("B", 1.0, data={"extra": {"roughness": 0.1}})
    c = Q.Candidate("C", 1.0, data={"extra": {"roughness": 0.9}})
    space = Q.Space([a, b, c]).interfere()
    assert a.weight > c.weight and b.weight > c.weight
    assert abs(sum(space.probabilities()) - 1.0) < 1e-9


def test_measurement_is_the_same_for_the_same_seed():
    space = Q.Space([Q.Candidate("x"), Q.Candidate("y"), Q.Candidate("z")])
    assert space.measure(random.Random(7)).label == space.measure(random.Random(7)).label


def test_collapse_returns_the_winner_and_the_table():
    space = Q.Space([Q.Candidate("x", 2), Q.Candidate("y", 1)]).interfere()
    result = space.collapse(random.Random(1))
    assert result["winner"]["label"] in ("x", "y")
    assert len(result["table"]) == 2 and "probability" in result["table"][0]


def test_vary_builds_every_combination_and_cost_lowers_the_weight():
    cands = Q.vary({"tool": "blender", "op": "make_material", "extra": {}},
                   {"roughness": [0.1, 0.4, 0.9], "metallic": [1.0]})
    assert len(cands) == 3
    assert all("metallic=1.0" in c.label for c in cands)
    cheap = Q.vary({"extra": {}}, {"a": [1]}, cost_of=lambda d: 1)[0]
    dear = Q.vary({"extra": {}}, {"a": [1]}, cost_of=lambda d: 9)[0]
    assert cheap.weight > dear.weight


def test_choose_returns_one_candidate():
    winner = Q.choose([Q.Candidate("a"), Q.Candidate("b")], rng=random.Random(2))
    assert winner.label in ("a", "b")


def test_describe_lists_each_candidate_with_its_probability():
    space = Q.Space([Q.Candidate("a"), Q.Candidate("b")]).interfere()
    text = Q.describe(space)
    assert "2 candidate(s)" in text and "%" in text
