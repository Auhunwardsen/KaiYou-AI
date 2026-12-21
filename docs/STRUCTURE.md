# Structure

## Workspace and release copies

`KaiYou-AI` is the main checkout. `KaiYou-stability-work` is a linked Git worktree for
`work-stability-audit`. These folders share Git history and keep separate working files.
PR #26 merged through 5d013b3 into main at b2b1034. The next two UI commits start the next batch.
`origin/main` records the last fetched GitHub main. `development` is the older integration line
and was already contained in main at this checkpoint. Keep related changes on one work branch.
A push updates the existing open PR for that branch. A merged PR is closed, so later work needs a new one.
Use `git worktree list` and compare branch history and uncommitted edits before retiring any copy.
Keep profile data, archives, runtimes and release outputs outside source reconciliation.
Both local 1.5.1 candidate ZIPs (Live Handoff and Windows Portable) contain `nova-ai/nova/`.
Treat them as historical. Check replacement ZIPs with `python verify.py --layout <zip>` before use.

## Hierarchy

KaiYou is the main component. Everything else is a part of it or a helper it talks to.

```mermaid
flowchart TD
  K[KaiYou<br/>app and AI] --> C[Core<br/>chat, commands, safety, storage]
  K --> B[Brain<br/>memory, learning, agents]
  K --> S[Studios<br/>media, 3D, Skin Studio, generation]
  K --> P[PC and tools<br/>health, files, research, plugins]
  K --> M[Music<br/>beats, sounds]
  M -.optional helper.-> F[FL Companion]
  S -.drives.-> X[Blender, Craft apps,<br/>later Unreal]
  B -.uses.-> O[Ollama local models]
  B --> H[Blackhole / HexBin]
```

## Areas

Files are in `kaiyou-app/kaiyou/` unless a path is given. New work goes in the area it belongs to.

| Area | What it owns | Main files |
| --- | --- | --- |
| Core: window | Hub, chat window, menus, theme, icons | `hub.py`, `hub_menu.py`, `hub_desktop.py`, `live_center.py`, `gui.py`, `ui/event_pump.py`, `ui/transcript.py`, `activity_panel.py`, `theme.py`, `uikit.py`, `icons.py`, `winplace.py`, `winstyle.py`, `profiles.py` |
| Core: commands | Every feature is a command; one registry feeds help, menus and routing | `commands.py`, `capabilities.py`, `intent.py`, `service.py`, `server.py`, `cli.py`, `plugins.py` |
| Core: safety | Undo, crash recovery, game and audio checks, safe downloads | `journal.py`, `safemode.py`, `polite.py`, `owned.py`, `safe_archive.py`, `updater.py` |
| Core: storage | Settings, database, caches, shared formats | `config.py`, `store.py`, `memory_io.py`, `diskcache.py`, `shared_contracts.py` |
| Brain | Chat, memory, learning, agents, self-repair. See [AI.md](AI.md) | `brain.py`, `llm.py`, `learn.py`, `absorb.py`, `webmind.py`, `web_index.py`, `study*.py`, `agent_tools.py`, `agent_runtime/`, `evolve.py`, `selfrepair.py`, `engines/` |
| Studio: media | Video, photo and audio editing, export | `editor.py`, `editlog.py`, `export_presets.py`, `timebase.py`, `hwenc.py`, media commands in `powertools.py` |
| Studio: generation | Pictures, video, 3D models, the job queue | `create.py`, `videogen.py`, `model3d.py`, `jobs.py`, `job_panel.py`, `genclient.py`, `genworker.py`, `hwprofile.py`, `vramwatch.py` |
| Studio: CS2 skins | Skin Studio | `skinstudio.py`, `skins.py`, `finish_library.py`, `weapon_library.py`, `valve_models.py` |
| Studio: hardware | The imaginary hardware layer, the compute fabric that runs a job atom by atom, and the virtual compute surface that answers before computing | `hardware_layer.py`, `compute_fabric.py`, `virtual_compute.py`, `dispatch.py`, `video_plan.py`, `slices.py` |
| Studio: other software | The studio loop: research, governed plans, quantum choice, recipes, the headless bridge to Blender/Unreal/Godot/GIMP/FFmpeg, the shared store, free workers | `references.py`, `workplan.py`, `quantum.py`, `recipes.py`, `studio_bridge.py`, `hexstore.py`, `workers.py`, `manifest.py` |
| PC and tools | Health, optimization, files, research, decompiler, daily tools | `pctools.py`, `optimize.py`, `powertools.py`, `decompiler.py`, `labs.py`, `daily.py`, `craft.py` |
| Music | Beat kits and sounds; the FL Studio helper | `music.py`, `fl-companion/` |

## Repository

| Folder | Purpose |
| --- | --- |
| `kaiyou-app/` | The app: package `kaiyou/`, `tests/`, user guides in `docs/`, installers |
| `kaiyou-app/nova/` | Old package name, kept only so older plugins and installs work. Add nothing here |
| `fl-companion/` | FL Studio helper. Also runs alone |
| `docs/` | Rules, structure, plans (this folder). `reference/guides/` holds the Word reference documents |
| `dev/` | Development tools. Not part of the app |
| `project-board/` | Live progress board and its data |
| `Craft Patches/` | Optional patches for FilmCraft and PhotoCraft. UI patches were never compiled |
| `archive/legacy/nova-ai/` | Old Nova placeholder menu module and test, kept for reference. Not part of the app; `kaiyou-app/nova/` remains the compatibility shim |
| `Samples/`, `Screenshots/` | Example files and pictures |

Outside Git: `../test-runtime/` (Python for tests and packaging), `../release-candidates/` (built ZIPs),
`../archive/logs/classic/` (old local test logs) and the user's
data in `%LOCALAPPDATA%/KaiYou/Live`, `%LOCALAPPDATA%/KaiYou/Profiles/<name>` or `~/KaiYou`.

## Branches

| Branch | Meaning |
| --- | --- |
| `main` | What users get. `/update` reads it |
| `development` | Finished work that passed the tests. The active 1.6 line; can be ahead of `main` |
| `work-*` | One piece of unfinished work each. See ROADMAP.md for what is in them |

`work-links` is merged (T-10, checkpoint 11): explorer, media_text and readers are in `development` now.
The rest of the `work-*` branches are WIP snapshots; `work-fl`, `work-hub`, `work-system`, `work-tools`
and `work-ui-layout` still hold code no other branch has (T-11 decides what to keep).

## Working copies

One folder, one checkout: `KaiYou-AI/`. Branches are just branches; switch them in place.

```
git switch development
git switch main
git switch work-links
```

There are no extra worktrees. `KaiYou-next/` and `work/` were removed; their branches are still in
`git branch` and on GitHub.

## Adding a feature

1. Choose the area above. Use an existing module unless the feature is clearly its own thing.
2. Expose it as a command: `COMMANDS` plus `run()`, and register the module in `commands.py`. Menus, help and routing
   pick it up from the registry.
3. Use `journal` for changes to the PC, `polite` before background work, `jobs` for heavy generation, `owned.track` for a helper process and `learn` to
   record what worked.
4. Add a test, then update FEATURES.md and `kaiyou-app/docs/KAIYOU_SELF.md`.

More: [architecture](reference/ARCHITECTURE.md), [how to work on it](reference/HOW_TO_WORK.md),
[module map](../dev/MODULE_MAP.md), [data and operations](reference/OPERATIONS.md).

- `reference/WHITE_PAPER_IMAGINARY_HARDWARE.md` - the white paper for the layer: ask before
  computing, imaginary hardware, compute fabric, the one entry point and the video worked example.

## Command connectivity

Run `python dev/feature_map.py > .audit/feature-map.json` from the checkout root.
The report joins built-in registrations, aliases, handler signatures, window routes, rail shortcuts,
permission metadata, no-argument model access, test mentions and module dependencies.
The preflight job publishes it as the feature-map artifact and rejects unexpected overlapping names,
missing handlers, unknown rail targets and load-time import cycles. Bare /studio opens the Studio
tab while /studio tools reaches core commands. /export delegates media arguments to export_presets.
Static mentions do not prove coverage. Dynamically loaded entrypoints may have no static importer.
The report does not run plugins, execute commands or inspect live profiles.
