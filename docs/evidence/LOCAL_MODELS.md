# Local coding model experiments

These development-only trials measured small code changes on an RTX 3080 with 10 GB VRAM.
They are separate from the [application's inference and knowledge plans](../architecture/AI.md).
The Ollama and OpenCode configuration below describes the December 2026 trials.
It does not select a future inference runtime or ship in the portable application.

## Reusing the results

- Compare identical inputs and preserve a hidden correctness check.
- For performance work, count calls or time the actual optimized path. A silent fallback can pass output tests.
- Review each diff and record regressions, memory pressure and failed attempts alongside successful runs.
- Keep source and profile data local unless the owner explicitly authorizes sharing.

## Historical setup

The assignment runner in `run_assignments.py` expects a separate checkout on a `local-model`
branch. That workflow is retired. Do not start assignments or use the monitor's takeover controls
in the current [single-checkout workflow](../../dev/README.md).

The trials used OpenCode roles with Ollama on the same machine. The worker drafted small
functions and a separate check evaluated each diff. A passing result still required human review.

Helpers take turns. Measured on the RTX 3080 10 GB with the 9B: one at a time 52 tokens/s in total, two at once 47,
three 36 because the model no longer fits. OpenCode must run with thinking off (`reasoning_effort: none`) and with a
length limit: without one, a single reply ran to 22,000 tokens.

`qwen3.8:27b` (17 GB) writes 6.8 tokens/s on the same card against 90 for the 9B, and reads 484 against 3,329. So it only
gives one short second opinion per task.

## Measured: qwen3.5-9b-agent, RTX 3080 10 GB, 2026-12-19

| Task (from TODO.md) | Thinking on | Thinking off | Verdict |
|---|---|---|---|
| `composite` opacity lookup table | correct in 87 s | not run | Accepted |
| `_checker` tiles | 1st try empty after 381 s, then 31 s | 7 s and 3 s | Accepted: O(W+H) pastes instead of O(W*H), same pixels. It missed the stricter limit of 64 calls set in the task |
| `_field` numpy | 1st try empty after 364 s, then wrong code | 13 s, reported "ready" | Rejected: the numpy path always raised an error and fell back to the old loop, so nothing got faster |

A fourth run ("add a docstring to the first function without one") was also reported "ready", but it replaced a
good docstring with a vaguer one. Rejected.

Four tasks are too few to rate the model. They do show that thinking off is far faster, so it is the default,
and that review cannot be skipped.

## Measured: qwen3.6:35b-a3b (23 GB), same PC, thinking off, 2026-12-19

Same three tasks on the original code (8a813ad), up to two tries each. `_field` also had a new check that counts callback calls.

| Task | Time to write | Verdict |
|---|---|---|
| `composite` opacity lookup table | 81 s, including loading the model | Correct, same code as the 9B |
| `_checker` tiles | 38 s and 14 s | Rejected: rebuilds the row image for every row, so it saves nothing |
| `_field` numpy | 57 s and 33 s | Rejected: still fails a check after two tries |

It left 3.5 GB of 32 GB RAM free and used 8.4 GB of graphics memory. It was slower than the 9B and no better on
these tasks, so the trial retained `qwen3.5-9b-agent`. One run per task is a small sample.

## Models considered

Sizes are from ollama.com library pages on 2026-12-19. "Fits" is worked out from file size, not tested.

| Model | Download | On 10 GB VRAM + 32 GB RAM |
|---|---|---|
| `qwen3.5:9b` (installed) | 6.6 GB | Runs fully on the GPU |
| `gemma4:12b-it-qat` | 7.2 GB | Should fit the GPU with a smaller context |
| `gemma4:26b-a4b-it-qat` | 16 GB | Mixture of experts (MoE), part in RAM |
| `qwen3-coder:30b` | 19 GB | MoE, part in RAM |
| `qwen3.6:35b-a3b` | 23 GB | MoE, part in RAM; tried, not worth it here (see above), deleted again |
| `qwen3.8:27b` | 18 GB | Dense: runs partly on the CPU, 6.8 tokens/s. Used for the second opinion only |
| `muse-glimmer:30b` | 18 GB | Dense, same problem |

The table captures a single machine and model catalog. Recheck availability, license terms,
memory use and throughput before selecting a replacement. Keep model weights outside Git.
