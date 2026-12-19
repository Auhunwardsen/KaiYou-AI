# Local models as development helpers

**Owner's rule (2026-12-19): development only.** Local coding models speed up building KaiYou. They do not run
with KaiYou, are not added to its model list (`model_setup.TIERS`) and the worker is not in the portable app.

The split: a local model drafts one small change, tests judge it, and a stronger model or a person reviews the
short diff. The reviewer saves the tokens of writing the code, not the review.

## The local team (OpenCode)

OpenCode 2.6.4 (`npm install -g @opencode/cli`, MIT) runs a lead, finder, coder, tester, checker, reviewer and handoff manager from
`dev/opencode/opencode.jsonc`. Only Ollama on this PC is allowed, with no terminal or web access. Set up on a new PC:

    git worktree add -b local-model ../KaiYou-AI-local
    copy dev\opencode\opencode.jsonc ..\KaiYou-AI-local
    echo /opencode.jsonc>> (the repository's .git/info/exclude)

`run_assignments.py` gives the team one task at a time, runs the tests with a hidden check, commits what passes and
undoes the rest. It stops at 16 helpers per run, or 10 when `load_guard.py` sees 30 seconds of high processor, memory,
graphics memory or graphics temperature readings, and refuses changed or deleted test lines. The handoff manager, not
counted in the 16, then updates `LOCAL_WORK.md` and `LIVE_HANDOFF.md`. Daily use is in [README.md](README.md).

Helpers take turns. Measured on the RTX 3080 10 GB with the 9B: one at a time 52 tokens/s in total, two at once 47,
three 36 because the model no longer fits. OpenCode must run with thinking off (`reasoning_effort: none`) and with a
length limit: without one, a single reply ran to 22,000 tokens.

`qwen3.8:27b` (17 GB) writes 6.8 tokens/s on the same card against 90 for the 9B, and reads 484 against 3,329. So it only
gives one short second opinion per task.

## Single drafts without OpenCode

    python dev/local_worker.py --task "..." --file kaiyou/skins.py:1056 --tests tests/test_skins.py --check my_check.py

It works in a throwaway copy with an empty profile, stops for games and audio apps, and frees VRAM at the end.

For a standalone snippet, `python dev/ask_local.py "..."` prints a draft and edits nothing. First use: a small naming
function for the monitor. It got 9 of 11 cases right, missed minor versions ("Opus 5" for 5.5), and was corrected.

The Claude monitor (see [README.md](README.md)) shows a running local model and can stop it. Its last
30 results and diffs are kept in `dev/.worker`.

Rules for handing out work:
1. One function per task, with the file and line. Say exactly what must stay the same.
2. Always pass a `--check` file the model never sees.
3. For a speed task, the check must measure speed or count calls. Same output is not enough (see `_field` below).
4. Read every diff. "ready" means the tests passed, not that the change is good.
5. Keep design, security, self-repair, storage and UI architecture with the reviewer.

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
these tasks, so **stay with `qwen3.5-9b-agent`**. One run per task is a small sample.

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

DeepSeek V4 Pro, MiMo-V2.6-Pro, MiniMax M3.1 Flash and Kimi K3.1 Pro were on the owner's list. At hundreds of
billions of parameters or more, they are server models and not an option for a home PC.

**Hosted free models (OpenRouter and similar)** send source code to another company. Free use is limited to
about 20 requests a minute and 50 a day, and whether prompts are used for training was not confirmed. Use only
with the owner's yes, and never with personal data.

Before switching models, run the same three tasks on the new one and add a row to the results.
