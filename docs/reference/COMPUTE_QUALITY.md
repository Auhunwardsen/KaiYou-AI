# Compute quality: speed, cost and what backs the claim

**Purpose.** A short, repeatable measurement that answers one question for a reader who has not read the code:
*does the invented layer actually compute faster, and where does the number come from?*

This is a **measurement record**, not a benchmark contest. It is small on purpose: every number below can be
reproduced on any machine with the commands shown, and nothing is claimed that the run did not print.

Related documents: `WHITE_PAPER_IMAGINARY_HARDWARE.md` (what the layer is), `IDEAS.md` (why it exists),
`dev/LIVE_HANDOFF.md` (where the work stands), `docs/FEATURES.md` (what is shipped).

## What is being measured

The invention has four parts, and each has its own speed claim:

| Part | Claim | How it is checked |
|---|---|---|
| **Memoisation** (`virtual_compute.py`) | The same question asked twice costs nothing the second time | ask twice, compare `Answer.source` and elapsed seconds |
| **Derivation** (`virtual_compute.py`) | Some answers are implied by answers already known, so no work is done | `derive()` returns a chain, `source == "derived"` |
| **Fabric** (`compute_fabric.py`) | Peak load is the largest atom, not the sum of the plan | `fabric.plan()` reports `peak_load`, run both ways |
| **Video as atoms** (`video_plan.py`) | A stopped clip resumes at the first frame left, never at frame 0 | render, stop, `resume_from()`, count frames |

## How to run it (one command)

```bash
python dev/evaluations/measure_compute.py
```

It prints a table and writes `dev/evaluations/compute_quality.json` — the same numbers, machine-readable, so another agent
can diff two runs instead of re-measuring.

## What the run actually printed

Run on this machine (Windows, i7-13700K, 31.7 GB RAM) on 2026-02-17, with `python dev/evaluations/measure_compute.py`:

| Measurement | Result |
|---|---|
| memo | first ask `computed` in **0.0526 s**; second ask of the same request `memo` in **0.000053 s**, `saved 0.05 s` — **memo_hit true** |
| derived | `found: false` — the rule I wrote did not match the request, so the layer correctly fell back to the memo (`ask_source: memo`) instead of inventing an answer |
| peak load | 4 atoms, total 400 s, **peak 100 s and 4096 MB** — `peak_is_one_atom: true` (the machine never holds the sum) |
| resume | 8 frames, stopped at 4, `resume_from: 4`, **4 frames rendered after resume** — `resume_correct: true` |

The `derived` row is the honest one: a rule that does not match is not applied, and the layer says so.

## What the numbers mean

- **`memo hit`** — the second ask of the same request. `saved` seconds is the time the first ask took; the
  claim is that the second ask returns in well under a millisecond and reports `source = memo`.
- **`derived`** — an answer produced from a known rule with no execution. `saved` is the whole cost of the
  avoided work.
- **`peak_load`** — the largest single atom in a plan. The claim is that the machine never has to hold the sum
  of every step, only the biggest one.
- **`resume`** — frames rendered on a second pass after a stop. The claim is `frames == total - stopped_at`.

## Honest limits

- The numbers are **wall-clock on the machine that ran them**. They are not a comparison against Blender,
  Unreal or any other tool; they measure the layer's own promises.
- A cache hit is not a computation. When the layer has no answer it says `refused` and names the missing
  number; it never invents a result to look fast.
- "Quantum" in this project means **exact arithmetic** (see `quantum.py`), never a physical quantum computer.
- Nothing here measures **quality of output** beyond "the same request produced the same answer". Output
  quality is the tool's business, not this layer's.

## What another agent should take from this

1. If you change `virtual_compute.py`, `compute_fabric.py` or `video_plan.py`, run the command above and commit
   the new `dev/evaluations/compute_quality.json` with the change.
2. A claim in `FEATURES.md` or `IDEAS.md` that is not backed by a row in that file is a claim to fix, not to
   repeat.
3. Speed without the safety rule is not a win: the one-slice policy (`slices.py`) and the lease
   (`hardware_layer.lease`) still apply to every atom measured here.
