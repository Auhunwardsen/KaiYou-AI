# Module map and duplicates (T-02)

The counts and duplicate groups below are historical. For current dependencies run `python dev/module_map.py` from the checkout root. It prints a report. For navigation see the [module reference](../development/MODULE_REFERENCE.md) and [source map](../../.audit/repo-map.md).

Made on 2026-12-19 from `development`. Refresh with `python dev/module_map.py`. It covers kaiyou-app, fl-companion,
project-board and dev; it leaves out tests and the owner's Blackhole engine. It reads imports, so calls made
through strings are not seen.

## Shape

- 96 modules, about 45,000 lines. No modules import each other in a loop at load time.
- Most shared: `config` (32 modules use it), `polite` (14), `learn` (13), `journal` (10), `llm` (9), `hwprofile` (7).
  A change there needs the full test suite.
- Largest: `decompiler` (3,944 lines), `powertools` (2,762), `gui` (2,511), `labs` (2,360), `skinstudio` (2,217).
- Modules nothing imports directly are programs (`app`, `cli`, `genworker`, `live_center`, `profiles`,
  `seed_guides`), command modules that `commands.py` loads by name (`daily`, `labs`, `optimize`, `pctools`,
  `music`, `model3d`, `decompiler`) or the unfinished `agent_runtime`. None was shown to be dead code.

## Exact copies

| Copies | Suggestion |
|---|---|
| `_run` in `hwprofile` and `vramwatch` | **Done 2026-12-19**: `vramwatch` uses the one in `hwprofile` |
| `creations_dir` in `model3d` and `videogen` | **Done 2026-12-19**: `model3d` uses the one in `videogen` |
| Four functions in `icons.py` and two in `winstyle.py`, in both kaiyou and fl-companion | Keep for now: FL Companion runs on its own. Share them if T-07 adds a common package |

## Same job, written separately

| What | Where | Suggestion |
|---|---|---|
| Unpacking ZIPs safely (`_safe_extract`) | `craft`, `plugins`, `updater` | **Done 2026-12-19** in `safe_archive.py`. Before, the rules differed: `updater` has no limit on unpacked size, `craft` skips bad paths silently while the others refuse the file. One strict function with a size limit |
| Downloading to a file (`_download`) | `craft`, `plugins`, `updater` | Merge with the size limit as an argument. Only `plugins` insists on https itself. `labs._download` is a speed test, not a copy |
| Building a command answer (`_r`) | 11 modules | **Done 2026-12-19** in `replies.py`; `powertools` keeps its own |
| Running PowerShell (`_ps`), readable sizes (`_human`), folder size (`_tree_size`), file-safe names (`_slug`), `_num` | 3 or 4 modules each | Merge when the module is being changed anyway; compare behaviour first |

`run`, `on_idle`, `main` and `install` repeat by design: they are the interface each command module offers.

## TODO check against the code

- Done but still listed as open: the `lexsort` + `unique` sort in `render_3d` (now one integer sort). The rest of
  that item, drawing every pixel of each triangle's box, is still open.
- Partly done: `valve_models.build()` already keeps the last two parsed models in memory. The ZIP is still opened
  and checked on every call.
- The other open speed, gaming, Skin Studio and UI items were searched for and no implementation was found.
- Closed 2026-12-19: `polite.on_battery()` now covers macOS and Linux too (tested with sample data only).

## What this means for the next tasks

- **T-06 (command list):** `commands.py` already loads every command module by name, so the list can be built
  there. Replace the 11 `_r` helpers in the same step.
- **T-07 (shared parts):** start with one file for unpacking, downloading and `creations_dir`.
