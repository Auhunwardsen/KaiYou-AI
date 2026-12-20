# KaiYou: guide for coding agents

KaiYou is a native desktop app (Python, tkinter) with a local, self-learning AI that talks to Ollama. This file is
read by Claude Code (through `CLAUDE.md`) and OpenCode. Keep it short; details are linked.

## CI must stay in step (a requirement, not a nicety)

Every change that adds a module, a test or a folder updates `.github/workflows/ci.yml` in the same commit:

- a new test file in `kaiyou-app/tests/` (or `dev/`, `project-board/`) is run by a workflow step — either named
  in the pytest list or covered by a step that runs the whole folder;
- the preflight job always keeps `python verify.py` and `python dev/check_command_inputs.py`;
- before committing, read the workflow and ask: *does CI still run everything I just added or changed?*
  If not, add the step (the `New-core unit checks` step is the model for a small named list).

CI is adaptive: it is edited with the code, never left behind. A commit that adds tests without touching the
workflow is not finished.

## Standing orders (always, on every change)

Architecture, stability, optimization, universal, self-efficient. Read them in full in `docs/RULES.md` ("Standing
orders"): put code in the layer that owns the job, never break what works, make each touched thing cheaper, assume
no one's PC, and let KaiYou do its own housekeeping instead of handing work to the owner.

## Rules that always apply

1. No web GUIs. Native tkinter only. No emojis anywhere.
2. Never edit `kaiyou-app/kaiyou/engines/` (the owner's Blackhole/HexBin code). Self-learning stays intact.
3. Works on any PC: Windows, macOS, Linux; AMD, Intel, NVIDIA, Apple or CPU only. Never assume the owner's hardware.
4. Gaming first: background work stops for games, fullscreen and audio apps, and frees graphics memory.
5. Every change to the user's PC is journaled and can be undone. Nothing destructive without a typed "yes".
   Quarantine, do not delete.
6. Smallest correct change. Keep existing behaviour and public names. Standard library first; no new dependencies.
7. Speed work needs a before and after measurement. Same output alone does not prove it got faster.
8. KaiYou's chat and runtime-agent roles share the one configured local reasoning model through the shared pool.
   Never start or assign a separate model per role. Media-generation backends are feature tools, not agent models.
   Development assistants are external tools and are never launched by KaiYou.
9. Say what was tested and what was not. Never claim a check that did not run.
10. No tokens, passwords, emails or personal paths in the repo.
11. Skin Studio is strictly for CS2. Do not make it work for other games or general 3D work; a universal tool is a
    separate idea for later (see `TODO.md`).
12. Project rules guide current work but can evolve when the owner directs a change. Update the relevant rule
    deliberately; do not silently bypass it or weaken safety, privacy or reversibility.

## Read this before changing anything

The idea, the decisions and the layering are in `docs/IDEAS.md` ("The universal application idea"). It is the
reference for what KaiYou is for: one native app that drives the whole machine (hardware, OS, files, media, apps)
on any PC. If a change does not fit a layer in that table, it is the wrong place for it.

The record of what was decided and why, kept so every agent reads the same page:

| What | Where |
| --- | --- |
| Rules that never bend, and why | `docs/RULES.md` |
| What KaiYou is made of, and where new code goes | `docs/STRUCTURE.md` |
| How the AI, its learning and its agents fit together | `docs/AI.md` |
| Concepts, decisions and the universal-application idea | `docs/IDEAS.md` |
| What was asked for, and is it done (with the check) | `docs/FEATURES.md` |
| Order of work | `docs/ROADMAP.md` |
| Task state and evidence (the `T-##` ledger) | `dev/task_ledger.json` |
| What the v5 research says, and what is real in it | `docs/reference/MASTER_PLAN_V5_NOTES.md` |
| Start of a session: folders, branches, what is next | `dev/NEXT_SESSION.md` |
| Small open items | `TODO.md` |

When you decide something that a later agent would otherwise have to re-derive — a rule, a refusal, a split
between layers, a reason a branch was dropped — write it in the file above that owns it, in the same commit as the
code. Do not start a new status file: extend one of these.

## Where things are

- `kaiyou-app/kaiyou/` the app. `commands.py` loads the command modules by name; a command is `fn(args, ctx)` with `args`
  as one string. `gui.py` main window, `brain.py` chat and idle work, `llm.py` Ollama, `store.py` database,
  `polite.py` game and load checks, `journal.py` undo, `safe_archive.py` ZIPs and downloads, `skins.py` and
  `skinstudio.py` Skin Studio.
- `kaiyou-app/tests/` tests. `fl-companion/` separate FL Studio helper. `dev/` development tools, not part of the app.
- Map of all modules: `dev/MODULE_MAP.md`. UI rules: `docs/reference/UI_RULES.md`. All rules with reasons:
  `docs/RULES.md`.

## Tests

Keep automated tests quiet. Use temporary profiles and headless mode for routine background runs. Use Xvfb on Linux for GUI tests. Mock desktop launches, playback, global hotkeys and timer alerts in test fixtures. Never use the owner's Live profile for test output. Check the exact GitHub Actions run for the commit before a release.

Run from `kaiyou-app/`, headless so no windows open. Use targeted tests while working and the full suite once at the end.

    KAIYOU_HEADLESS_TESTS=1 PYTHONUTF8=1 python -m pytest -q -p no:cacheprovider tests/test_skins.py
    KAIYOU_HEADLESS_TESTS=1 PYTHONUTF8=1 python -m pytest -q -p no:cacheprovider tests ../project-board ../dev

On the owner's PC `python` is `../../test-runtime/python/python.exe`. New behaviour needs a test.
Keep CI aligned with the whole project: update workflow test selectors, dependencies and supported-platform coverage
alongside feature changes. Check the Actions result for the exact pushed commit; CI maintenance is ongoing, not only
a release task.

## Agent routing and model allocation

Explicit user instructions override these routing defaults. Respect requests to work alone, use a particular model, or inspect a named file directly. Follow the permissions and agent limits of the active session.

1. **Scout first.** Before reading large files or planning changes, send one or more independent, targeted lookups to Scouts in parallel when available. Ask for relevant paths and line numbers. Avoid whole-repository dumps. Stop after discovery for simple lookups and summaries.
2. **Builder for scoped work.** Pass only the relevant evidence and ownership boundaries. A mid-tier parent can handle a well-defined change directly.
3. **Architect for complex work.** Give the Architect the Scout's map and a specific question. Summarize findings between tiers. Keep file discovery with Scouts.

| Tier | Preferred models | Scope and output |
| --- | --- | --- |
| Scout | `gpt-6-luna`, Haiku or a lightweight local model | Strictly read-only. Locate files and definitions, map packages, summarize configuration and identify log or test errors. No edits or destructive commands. Return bullets under 150 words total with exact paths, line numbers and brief evidence. |
| Builder | `gpt-6.2-sol` or Sonnet | Implement isolated changes in 1–3 files, write tests, types or docs, refactor known targets or trace one package. Stay within assigned files or directories. Run targeted tests before reporting and disclose any checks that could not run. |
| Architect | `gpt-6.3-astra` or Opus, high or extra-high reasoning | Plan architecture and multi-service migrations, investigate subtle races, leaks and dependency cycles, review authentication, permissions, payments and data integrity, or resolve repeated ambiguous failures. Start from Scout evidence. |

## Git safety reserve and WIP checkpoints

Reserve the final **15–20% of the turn and context budget** for Git and handoff. In a long conversation or near compaction, do not begin a multi-file refactor, large test suite or deep agent search. Use the emergency save below and ask the user to start a fresh session.

**After each logical subtask**, including a module change or passing test, checkpoint immediately. Do not wait for the whole feature. The coordinating agent owns Git operations in a shared checkout. Run `git status -s` before staging. Check for secrets, `.env` files, private data, build output and unrelated work. Stage only reviewed project changes. Use `git add -A` when everything listed belongs in the checkpoint. Otherwise stage the intended paths explicitly. Check `git diff --cached --stat`, then run `git commit -m "wip: <concise summary of completed step>"` and `git push`. Confirm with `git status -sb`.

**Emergency WIP save.** When interrupted, low on context, repeatedly blocked or asked to wrap up with unfinished work, stop editing immediately. Do not attempt one more fix. Apply the same status and staging checks, then commit with `git commit -m "wip: partial progress on <task> - <what remains>"` and run `git push`. If the branch lacks upstream tracking, use `git push -u origin HEAD`. Never force a push. If there is nothing to commit, verify existing commits are pushed. Report any failed save accurately.

End with a three-bullet handoff and request a fresh session when needed.

- **Files touched** — paths and purpose.
- **Current state** — branch, commit, push outcome, checks and known failures.
- **Next step** — first remaining action and any blocker.

## Git: save first, always

For every AI model, helper and person. Work that is not on GitHub does not count as saved.

1. **Start:** `git fetch`, then `git pull --ff-only`. If you find uncommitted work, commit it to a `work-*` branch and
   push it before anything else. Never discard it.
2. **During:** commit and push after every finished step and before every long one. Do not wait until tokens or time
   run low: a session can end without warning.
3. **Unfinished work is fine.** Push it to your own `work-*` branch. Start the message with `wip:` and say what is
   done, what is broken and what is next. It does not need to pass tests.
4. Use one development branch per planned main app version. The current `development` branch is the active 1.6 line;
   start each later version from updated `main`. Promote a finished version through a PR to `main` with the owner's
   approval; GitHub Auto-Merge waits for required CI. Local checkouts still need `git pull --ff-only` to receive updates.
5. Never force-push. Never commit passwords, tokens, personal data or model files: the repository is public.
6. **Stop:** commit, push, and confirm with `git status -sb` that nothing is ahead or uncommitted.

Use the repo's configured no-reply identity. Run `python dev/update_manifest.py` before a commit that goes to
`development`; `python verify.py` must pass.

## Docs must evolve with the code

A change is not finished until the docs that own it are updated in the same commit (the full table is in
[docs/RULES.md](docs/RULES.md)): `docs/FEATURES.md` and `kaiyou-app/docs/KAIYOU_SELF.md` for a feature,
`docs/IDEAS.md` for a concept, decision or refusal, `docs/RULES.md` + this file for a rule, `dev/task_ledger.json`
for task state and evidence, `docs/STRUCTURE.md` for the layout, `.github/workflows/ci.yml` for a test or module.
Replace wording that changed rather than leaving two versions to argue; move dropped ideas to "Declined" or
"Parked" with the reason. Regenerate the manifest and run `python verify.py` before the commit.

## Handoff between AIs

Start of a session: read [dev/NEXT_SESSION.md](dev/NEXT_SESSION.md) — where the folders and branches are, what is done, and the one merge that matters (`work-links`).

Any AI can run out of tokens without warning, so keep this in sync. On the owner's PC:

1. Start by running `python dev/handoff.py` and reading `dev/LIVE_HANDOFF.md` (this PC only, not in Git): who is doing what, the state of both
   working copies, what is next and the latest notes.
2. Put what the next AI needs in the pushed commit message too, so it works from any PC. When you stop, run `python dev/handoff.py --note "<you>: done ..., not finished ..., next ..."`.
3. Never discard uncommitted work you find. It belongs to whoever was interrupted.

## Local team

Local open-source agents do small tasks on the branch `local-model`. Read `dev/LOCAL_WORK.md` in the owner's main
working copy (not in Git) for what they did. Lines marked "Manager" or "Second opinion" are unchecked. After reviewing one, record it:
`python dev/work_log.py --review <task> "<decision>"`.

## What is next

`docs/README.md` says where everything is. `docs/ROADMAP.md` has the order, `docs/FEATURES.md` what was asked for and its
status, `TODO.md` small items and `dev/task_ledger.json` task state. Update them when a task is done, with evidence.
