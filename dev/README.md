# Development tracking

This folder is the durable replacement for the supplied handoff ZIP. The repository is based on the verified KaiYou 1.5.1 source archive; the supplied plan's claims about a 1.5.2 candidate have not been independently verified.

See [development evaluations](evaluations/README.md) for the synthetic transcript and native rendering checks.

## Start here

1. Read [AGENTS.md](../AGENTS.md) and [the docs index](../docs/README.md). Commit and push after every finished step.
2. Select the next queued item in [task_ledger.json](task_ledger.json). Keep status and evidence current as work proceeds.
3. Run the regression suite from `kaiyou-app/` with `python -m pytest -q`. The Windows setup script installs the desktop runtime libraries; use an isolated Python environment on other platforms.
4. Record test evidence in the ledger, run `python dev/update_manifest.py`, and update the ledger when task status changes.

## Claude monitor

Open `Claude Monitor.bat` (or run `python dev/claude_monitor.py`) for a small native window that shows what Claude Code
is doing. The top list has Claude, every helper agent it started and the local model, each with its current step. Click
one to see its task, latest words, changed files, steps, errors, time and tokens. Finished helpers stay for 2 hours.
It follows the most recent session on this PC by reading Claude's own log, so it uses no tokens and sends nothing.
That log format is internal to Claude Code (checked with 2.1.353); if an update changes it, `claude_log.py` needs
adjusting. Commands are never shown, only their descriptions. Not part of the app or the portable download.

## Local team: keep going without Claude

Open `Local Monitor.bat`. It only shows the local open-source agents and lets you give them work:

- **Type a task and press Start.** One small change per task works best: name the screen or feature, what is wrong and
  what should happen instead. The team edits its own copy of the project, and all tests must pass.
- **Continue list** runs the prepared assignments that have not passed yet. **Stop local model** stops safely.
- **Take over** is for when Claude is out of tokens: the handoff manager picks up to three small items from `TODO.md`
  and the team does them. It cannot do the large jobs, such as T-06 or the new interface.
- **Chat** opens OpenCode to ask questions about the code. Close it before starting a task.
- **Last change** opens the last diff. **Work log** opens `LOCAL_WORK.md`: what the local team did. **Handoff** opens
  `LIVE_HANDOFF.md`: where everything stands, for the next AI. It is rebuilt every two minutes while this window is open.

Changes that pass are saved on the branch `local-model`, and the next task builds on them. They do not reach
`development` until a person or a stronger AI has reviewed them. It stops when a game or music program opens; press
Continue list afterwards.

## Local model helper

`run_assignments.py` lets OpenCode with a local model work through `assignments.json`; `local_worker.py` drafts one
small change without OpenCode. Development only; see [LOCAL_MODELS.md](LOCAL_MODELS.md).

## Working rules

- Keep changes on `development`; do not treat the handoff's reported agent ownership or completion as verified.
- Preserve the original TODO backlog until candidate changes have been checked against the actual source.
- Do not mark a task done without concrete evidence; record blockers and untested hardware/platform paths.
- Keep profiles, model weights, credentials, generated files, and private user data out of Git.
- Update the release manifest if changing files listed by `SHA256SUMS.txt`; run `python verify.py` after source changes.
