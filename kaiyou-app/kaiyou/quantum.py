"""Quantum: many candidate answers at once, interference that cancels the bad ones, measurement that picks one.

KaiYou plans a heavy job as steps. A step usually has more than one way to be done - a roughness value, a
resolution, a format, an order of operations - and the usual way to choose is to guess, or to try them one
after another and keep the last. This module does the third thing: it holds **every candidate at the same
time**, lets each one be weighted by the evidence there is (a reference, a recipe that worked, the cost it
would take), lets the weights interfere so the weak candidates cancel, and only then measures - picks the one
answer to actually run.

That is the honest sense in which KaiYou is "quantum": a superposition of candidate plans, an amplitude per
candidate, interference, and one measurement. It is not a physical quantum computer and claims nothing about
one; it is an algorithm, written plainly, with every number visible so anyone can check it.

The mathematics is small and exact:

  * a candidate's **amplitude** is sqrt(weight), and its probability is weight / total weight;
  * **interference** multiplies two candidates that share a parameter: candidates that agree reinforce, those
    that disagree damp each other by `INTERFERENCE`, which is what makes a wrong guess cost less than trying it;
  * **measurement** is a seeded draw from the probability distribution (`rng`), so the same seed gives the same
    answer and a test can pin it; `collapse` returns the winner and the full table it was chosen from;
  * **cost** is the estimated seconds and megabytes of a candidate, so a plan that would need 40 GB loses to one
    that needs 4 GB with the same evidence - the governor's rule, applied before anything runs.

Public API:
  Candidate(label, weight=1.0, cost=0.0, data=None)
  Space(candidates)  .total  .probabilities()  .interfere()  .measure(rng=None)  .collapse(rng=None)
  vary(template, grid) -> [Candidate]          the candidate grid of a step (out=, extra= values)
  choose(candidates, rng=None) -> Candidate    one line: the measured winner
  describe(space) -> str                       the table, for the chat and the dashboard
"""
from __future__ import annotations

import math
import random
import time

INTERFERENCE = 0.35      # how much two disagreeing candidates damp each other (0 = none, 1 = fully)
MIN_WEIGHT = 1e-9
MAX_CANDIDATES = 64      # a superposition is bounded: more than this is not a choice, it is a search


class Candidate:
    """One way a step could be done, with the evidence for it and what it would cost."""

    def __init__(self, label, weight=1.0, cost=0.0, data=None):
        self.label = str(label)
        self.weight = max(MIN_WEIGHT, float(weight))
        self.cost = max(0.0, float(cost))
        self.data = data if data is not None else {}
        self.amplitude = math.sqrt(self.weight)

    def as_dict(self):
        return {"label": self.label, "weight": round(self.weight, 6), "cost": round(self.cost, 3),
                "amplitude": round(self.amplitude, 6), "data": self.data}

    def __repr__(self):
        return f"Candidate({self.label!r}, w={self.weight:.3g}, cost={self.cost:.3g})"


def _signature(candidate):
    """The parameters two candidates can agree or disagree on: everything in `data` except the label."""
    return {k: v for k, v in (candidate.data or {}).items() if not str(k).startswith("_")}


class Space:
    """A superposition of candidates: probabilities, interference, and one measurement."""

    def __init__(self, candidates):
        self.candidates = list(candidates)[:MAX_CANDIDATES]
        if not self.candidates:
            raise ValueError("a superposition needs at least one candidate")
        self.interfered = False

    # -- the numbers -----------------------------------------------------
    @property
    def total(self):
        return sum(c.weight for c in self.candidates)

    def probabilities(self):
        total = self.total
        return [c.weight / total for c in self.candidates] if total > 0 else []

    def interfere(self, strength=INTERFERENCE):
        """Let candidates that share a parameter damp each other when they disagree.

        Two candidates that set the same key to different values lose `strength` of their weight each; two
        that agree keep it. This is the step that makes the space prefer a consistent answer over a noisy one.
        """
        strength = max(0.0, min(1.0, float(strength)))
        sigs = [_signature(c) for c in self.candidates]
        # the support for each value of each shared parameter: a value most candidates agree on reinforces them,
        # a value only one candidate chose is damped. Every factor is the same for both sides of a comparison,
        # so the ordering of the space is kept and no candidate is punished twice.
        factors = []
        for i in range(len(self.candidates)):
            factor = 1.0
            for key, value in sigs[i].items():
                peers = [sigs[j][key] for j in range(len(self.candidates))
                         if j != i and key in sigs[j]]
                if not peers:
                    continue
                share = sum(1 for other in peers if other == value) / len(peers)
                factor *= (1.0 + strength * share) * (1.0 - strength * (1.0 - share))
            factors.append(factor)
        # normalise so interference only moves weight between candidates: the total stays what it was
        mean = sum(factors) / len(factors) or 1.0
        for candidate, factor in zip(self.candidates, factors):
            candidate.weight = max(MIN_WEIGHT, candidate.weight * factor / mean)
            candidate.amplitude = math.sqrt(candidate.weight)
        self.interfered = True
        return self

    def measure(self, rng=None):
        """Pick one candidate: a draw from the probability distribution. Same rng, same answer."""
        probs = self.probabilities()
        pick = (rng or random).random()
        acc = 0.0
        for candidate, p in zip(self.candidates, probs):
            acc += p
            if pick <= acc:
                return candidate
        return self.candidates[-1]

    def collapse(self, rng=None):
        """Measure, and return the winner with the table it was chosen from."""
        winner = self.measure(rng)
        rows = [dict(c.as_dict(), probability=round(p, 6)) for c, p in zip(self.candidates, self.probabilities())]
        return {"winner": winner.as_dict(), "table": rows, "interfered": self.interfered}


# ---- building the space ----------------------------------------------------
def vary(template, grid, evidence=1.0, cost_of=None):
    """The candidates of one step: `template` with each combination of `grid` values applied.

    template: {"tool": ..., "op": ..., "out": ..., "extra": {...}}
    grid:     {"roughness": [0.1, 0.4], "metallic": [1.0]}   -> 2 candidates
    evidence: the weight every candidate starts with (raise it for a recipe that already worked)
    cost_of:  a function(candidate_data) -> estimated cost; the default is the number of parameters
    """
    template = dict(template or {})
    grid = {k: list(v) for k, v in (grid or {}).items() if v}
    keys = sorted(grid)
    combos = [{}]
    for k in keys:
        combos = [dict(c, **{k: v}) for c in combos for v in grid[k]]
    out = []
    for combo in combos[:MAX_CANDIDATES]:
        data = dict(template)
        data.setdefault("extra", {})
        data["extra"] = dict(data.get("extra") or {}, **combo)
        cost = float(cost_of(data) if cost_of else len(combo))
        out.append(Candidate(label=" ".join(f"{k}={v}" for k, v in combo.items()) or "base",
                             weight=max(MIN_WEIGHT, float(evidence) / (1.0 + cost)),
                             cost=cost, data=data))
    return out


def choose(candidates, rng=None, interfere=True):
    """Measure one winner out of the candidates. The one line most callers need."""
    space = Space(candidates)
    if interfere:
        space.interfere()
    return space.measure(rng)


def describe(space):
    rows = [f"**{len(space.candidates)} candidate(s)**" + (" · interfered" if space.interfered else "")]
    for candidate, p in zip(space.candidates, space.probabilities()):
        rows.append(f"- {candidate.label}: {p * 100:.1f}% · cost {candidate.cost:g}")
    return "\n".join(rows)


def seeded(seed=None):
    """A random source a test can pin, or the ordinary one."""
    return random.Random(seed) if seed is not None else random


def stamp():
    return int(time.time() * 1000)
