# KaiYou production monitor

The board shows operational reports published by local tools. Its `progress.json` and generated preview describe those reports. For repository priorities and verified development status, use [TODO](../TODO.md) and the [ledger](../task_ledger.json). Updating the board does not close a ledger task.

[Open the status preview](STATUS.md) or [the local interactive board](http://127.0.0.1:8766). In a portable extraction use runtime/python.exe in place of python below. Open Project Board.bat once for the live viewer. For a simpler native, read-only viewer, run Project Monitor.bat or `python project-board/monitor.py` (requires Tk, no AI dependencies). It refreshes every three seconds, retains the last good snapshot after a read error, and reports only updates published by local tools. Use Copy handoff on any task to pass its current details to another model. The Markdown preview is generated on each CLI write. Leave it out of manual edits.


`progress.json` is the shared source for the browser viewer, native hub and other local consumers. From the suite root, run:

```powershell
python project-board/board.py serve
```

Open [the local board](http://127.0.0.1:8766). The viewer polls every four seconds and keeps showing the last successful result during a brief read failure. Use its status filters or search to find a task. Stop the server with Ctrl+C. Use `serve --port 8787` if 8766 is already in use. The server binds only to IPv4 loopback. It serves the viewer assets and a read-only JSON endpoint and uses no remote resources.

## Updating from any local app or agent

```powershell
python project-board/board.py list
python project-board/board.py add review --title "Review the next test run" --owner "Validation"
python project-board/board.py set review --status running --detail "Collecting test output"
python project-board/board.py set review --status done --detail "Validated the complete run"
```

The exact top-level keys are `schema_version` (integer 1) and `tasks` (an array with up to 1,000 entries). Each task has six string fields.

| Field | Rules |
| --- | --- |
| `id` | Unique, 1–64 characters, begins with a lowercase letter or digit. Later characters may include lowercase letters, digits, hyphens and underscores. |
| `title` | Nonblank, up to 120 characters. |
| `owner` | Nonblank, up to 80 characters. Use an app, team, person or model identifier. |
| `status` | `queued`, `running`, `done` or `blocked`. |
| `updated` | UTC in `YYYY-MM-DDTHH:MM:SSZ` format. The CLI sets it on each update. |
| `detail` | Up to 1,000 characters. Record what happened and where to find evidence. |

Use the CLI for writes so readers see a complete snapshot and concurrent writers cannot overwrite each other's changes. If a writer reports that the board is locked, retry the operation shortly. Readers can use `GET /progress.json` or read the local file directly.

Run the tests with `python -B -m unittest discover -s project-board`.

## Production limit

The board accepts up to 15 running entries on the production board. Keep additional tasks queued until a running task finishes. Existing entries can still be updated. The board tracks reported work. It cannot stop external applications or enforce another provider’s concurrency rules.

[KaiYou app](../kaiyou-app/README.md)
