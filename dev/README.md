# Development tracking

This folder is the durable replacement for the supplied handoff ZIP. The repository is based on the verified KaiYou 1.5.1 source archive; the supplied plan's claims about a 1.5.2 candidate have not been independently verified.

## Start here

1. Read [the current handoff](HANDOFF.md) and [the master plan](../DEVELOPMENT_PLAN.md).
2. Select the next queued item in [task_ledger.json](task_ledger.json). Keep status and evidence current as work proceeds.
3. Run the regression suite from `nova-ai/` with `python -m pytest -q`. The Windows setup script installs the desktop runtime libraries; use an isolated Python environment on other platforms.
4. Record test evidence and environment in [BASELINE.md](BASELINE.md), and update the ledger when task status changes.

## Local model helper

`local_worker.py` drafts small changes with a local model and `Worker Monitor.bat` shows its progress. Development only; see [LOCAL_MODELS.md](LOCAL_MODELS.md).

## Working rules

- Keep changes on `development`; do not treat the handoff's reported agent ownership or completion as verified.
- Preserve the original TODO backlog until candidate changes have been checked against the actual source.
- Do not mark a task done without concrete evidence; record blockers and untested hardware/platform paths.
- Keep profiles, model weights, credentials, generated files, and private user data out of Git.
- Update the release manifest if changing files listed by `SHA256SUMS.txt`; run `python verify.py` after source changes.
