# Development baseline

## Source

- Baseline: KaiYou 1.5.1 source snapshot from `KaiYou Suite 1.5.1 - Live Handoff.zip`.
- `unzip -tq` reported no archive errors.
- `python verify.py` verified all 296 paths in `SHA256SUMS.txt` and loaded the core desktop dependencies.
- The original archive, development handoff ZIP, and master-plan DOCX have been replaced by tracked repository documentation and the task ledger.

## Regression run

| Field | Result |
| --- | --- |
| Platform | Linux x86_64 |
| Python | 3.12 |
| Command | `cd kaiyou-app && python -m pytest -q` |
| Result | 644 passed, 11 skipped |
| Duration | 92.21 seconds |
| Warnings | 2 Pillow `Image.getdata()` deprecation warnings in `tests/test_skins.py` |

Tests ran in a disposable virtual environment with pytest and the desktop runtime packages (`numpy`, Pillow, `mido`, `requests`, `psutil`). No project dependency manifest was changed. The 11 skips are reported by pytest; platform-specific behavior and real-device integrations remain outside this headless Linux run.

## Windows headless run (2026-12-19)

- Windows 11, bundled Python, `KAIYOU_HEADLESS_TESTS=1`, `kaiyou-app/tests` plus `project-board`.
- `development` at 8a813ad: 1 failed, 651 passed, 17 skipped. The failure was a real Windows bug in `kaiyou/learn.py` (damaged database not replaced).
- After the fix: 652 passed, 17 skipped. Window tests are skipped in headless mode, so the GUI was not checked in this run.

## Agent-runtime scaffold check

The structure-only additions passed **3 focused tests** (`tests/test_agent_runtime_contracts.py`). The full application suite was not rerun because the scaffold is not wired into chat, jobs, or application execution.

## Limits

- This validates the supplied 1.5.1 source, not the 1.5.2 candidate mentioned in the development plan.
- It does not validate Windows packaging/installers, real GPU inference or rendering, Ollama model behavior, FL Studio, or hardware-specific performance.
- The old development ZIP described a dependency graph and checkpoint as complete, but did not contain those artifacts; the ledger tracks them as not yet verified.
