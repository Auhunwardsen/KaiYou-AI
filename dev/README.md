# Development tracking

This folder is the durable replacement for the supplied handoff ZIP. The repository is based on the verified KaiYou 1.5.1 source archive; the supplied plan's claims about a 1.5.2 candidate have not been independently verified.

## Start here

1. Read [the current handoff](HANDOFF.md) and [the master plan](../DEVELOPMENT_PLAN.md).
2. Select the next queued item in [task_ledger.json](task_ledger.json). Keep status and evidence current as work proceeds.
3. Run the regression suite from `nova-ai/` with `python -m pytest -q`. The Windows setup script installs the desktop runtime libraries; use an isolated Python environment on other platforms.
4. Record test evidence and environment in [BASELINE.md](BASELINE.md), and update the ledger when task status changes.

## Claude monitor

Open `Claude Monitor.bat` (or run `python dev/claude_monitor.py`) for a small native window that shows what Claude Code
is doing. The top list has Claude, every helper agent it started and the local model, each with its current step. Click
one to see its task, latest words, changed files, steps, errors, time and tokens. Finished helpers stay for 2 hours.
It follows the most recent session on this PC by reading Claude's own log, so it uses no tokens and sends nothing.
That log format is internal to Claude Code (checked with 2.1.353); if an update changes it, `claude_log.py` needs
adjusting. Commands are never shown, only their descriptions. Not part of the app or the portable download.

## Local model helper

`local_worker.py` drafts small changes with a local model. Development only; see [LOCAL_MODELS.md](LOCAL_MODELS.md).

## Working rules

- Keep changes on `development`; do not treat the handoff's reported agent ownership or completion as verified.
- Preserve the original TODO backlog until candidate changes have been checked against the actual source.
- Do not mark a task done without concrete evidence; record blockers and untested hardware/platform paths.
- Keep profiles, model weights, credentials, generated files, and private user data out of Git.
- Update the release manifest if changing files listed by `SHA256SUMS.txt`; run `python verify.py` after source changes.
