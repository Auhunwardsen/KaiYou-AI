# Verified capabilities

This register covers the current implementation. **Built** indicates implemented behavior. **Simulated** indicates a test double or fixture. **Partial** identifies a working subset. Consult the [module and test map](docs/development/MODULE_REFERENCE.md) for focused checks. Hardware reports apply to the recorded equipment.

## What can I use today?

| Goal | Current path | Verification boundary |
| --- | --- | --- |
| Pick up a project | Select a profile, search with `/research local`, check `/preferences` and inspect `/sources` after chat | Indexed copies can age. A source list identifies supplied context. Verify a claim against the original file. |
| Get help from sub-agents | `/workers` inspects local information. `/team` schedules bounded model reviews. | Local reviews can advise. Project editing and deployment require separate tools and authorization. |
| Create something | Use Editor, Skin Studio or FL Companion, then inspect the saved output | A working preview or successful job status alone cannot establish export fidelity. |
| Observe work | Dashboard, World Tree, `/jobs` and the optional board | Each reports a different kind of activity. The development ledger is separate. |
| Try a new workflow | See [the roadmap](ROADMAP.md) and [decision record](DECISIONS.md) | Independent inference, live NOCA, universal cross-app delivery and production Rust rendering remain future work. |

See [first session](START%20HERE.md) for a model-free example and [runtime agents](kaiyou-app/docs/AGENT_RUNTIME.md) for review limits.

## Inference, knowledge and integration

| Capability | Scope | Verification and limits |
| --- | --- | --- |
| Inject a model provider | Partial | `test_owned.py` checks shared provider lifetime. The default setup still requires Ollama for generated chat. |
| Automatic guide selection | Built | `test_guide_workers.py` exercises the shared catalog policy. Only explicitly selected current user and application guides qualify. |
| Recall across sessions | Partial | `test_preferences.py` and `test_answer_sources.py` cover profile records and session references. References do not prove individual claims. |
| Shared outcomes | Partial | `test_hexstore.py` and `test_neural.py` cover versioned records and retrieval. Freshness and access checks remain open. |
| Shared project assets | Simulated | `test_shared_contracts.py` checks wire objects. Live delivery and recovery remain unverified. |

The [approved roadmap](ROADMAP.md) covers independent inference and live NOCA execution. Neither is available in this build. The [NOCA fixture](dev/evaluations/noca/README.md) checks four synthetic display cases only.

## Core

| Feature | Status | What is left |
| --- | --- | --- |
| Wide table headings remain visible while rows arrive | Built (simulated) | Check wrapping with real fonts and display scaling |
| Developer Git preview and draft publishing | Built (simulated) | Verify GitHub draft creation on an authorized publish |
| Release layout checks | Built (simulated) | `package.py --check-layout` checks source folders; `verify.py --layout <zip>` rejects nested workspaces and duplicate archive paths |
| Separate thread and generation child priorities | Built (simulated) | Profile under concurrent desktop load |
| KaiYou and FL Companion tinted icons | Built (simulated) | Check hover and theme changes on live high-DPI displays |
| Chat yields between batches of worker messages | Built (simulated) | Measure real input and redraw latency during long replies |
| Hub and application launchers | Built | `hub.py` and `hub_menu.py` expose available tools. Optional applications need their own installation. |
| Undo recorded changes, `/revert` | Partial | The journal can restore supported entries. Cache clearing can be permanent. `/optimize undo` uses a separate path. Inspect `/changes` first. |
| Custom plugins from Git, with a safety scan | Built | Direct test for the scanner |
| Web exploration: finds, reads and keeps web knowledge by itself (`/explore`) | Built | `explorer.py`: follows links from good pages, stricter relevance, refunds unused download allowance; runs on the idle cycle; budget shared with `bandwidth` |
| Learn from video and audio as text (`/learn <file>`, yt-dlp + faster-whisper, both optional) | Built | `media_text.py` + `readers.py`; pinned av below 17, real sizes in the setup text; the model is offered, not installed without a yes |
| Parser fuzz tests and golden visual parity tests | Built | `tests/test_parsers_fuzz.py` (ZIP, WAV, MP4, OBJ, glTF, JSON, store text; seeded, 61 cases) and PSNR/SSIM golden checks in `tests/test_export_presets.py`; run in CI's preflight job |
| One-click diagnostic bundle (`/diagnostics`) | Built | One ZIP: hardware, settings, recent timings and errors, log tail. Secrets and personal paths are redacted; nothing is sent anywhere |
| Embedding model versioning (`embedding_model_id` + size on every vector index) | Built | `store.embedding_identity` / `set_embedding_identity` / `embedding_is_current`; `brain.check_embed_model` clears and re-indexes when the model or its vector size changes. Background re-index is the existing wake path |
| Capability manifest the chat model can read (`/manifest`) | Built | `manifest.py`: every command with its permission tier; the tier 0/1 list goes in the chat's system prompt (`brain.system_prompt`, cached, `capability_manifest` setting), tier 0/1 commands and the owner's current tier-3 approvals are offered to the model, which is told not to claim it ran one. `/manifest` is itself read-only |
| World Tree tab: animated picture of KaiYou growing (learned, built, fixed, reverted) | Built (simulated) | `worldtree.py` builds the tree from the activity feed (deterministic per profile, capped at 240 events) and `dashboard.py` adds a World Tree tab drawing it on a native Canvas in theme colours; sways only while the tab is visible, stops on close. Headless: the data tests run; the canvas is exercised only where a display exists |
| Free local sub-agents (`/workers`) | Built | `workers.py`: read-only workers (index, survey, gaps, search, digest) run on up to 4 threads with no model call and no cost, write what they found into the shared HexStore under `agent:<kind>:<topic>`, and report one summary line; one busy gate, capped queue and capped notes |
| Governed work plans (`/plan`) | Built | `workplan.py`: a big job is a list of steps; a governor starts each step only when free RAM, CPU load, battery and the owner's activity allow it, breathes between steps, and can pause, resume or stop. A failed step fails the plan with the reason; a busy machine only makes it wait. Verified by hand; tests written (not run) |
| References (`/ref`) | Built | `references.py`: look a technique up (Wikipedia's open API), keep the source, the first paragraph and the time in the shared store as `ref:<slug>`, reuse it for 30 days, and hand a plan the sentences it can quote. Only when the PC is idle; offline returns what is stored and says so; only plain https sources can be added |
| Recipes (`/recipe`) | Built | `recipes.py`: when a plan finishes, its exact step list, the reference it used and how often it worked are saved as `recipe:<slug>`; `find()` matches the goal in different words, `adapt()` replaces only the named fields (out, extra, timeout) and refuses an unknown one, `plan_from()` turns it back into a runnable plan; bounded at 200 recipes |
| Quantum choice (`/quantum`, `quantum.py`) | Built | Hold every candidate of a step at once (a grid of values), give each an amplitude from its evidence and its cost, let candidates that agree reinforce and the loner damp (interference, normalised so total weight is kept), then measure one with a seeded draw; `workplan` measures a step's grid before running it and records the chosen value. Exact arithmetic, bounded at 64 candidates; a broken superposition falls back to the base values |
| Imaginary hardware (`/hw`, `hardware_layer.py`) | Built | A **Device** is a described slice (cores, RAM, VRAM, seconds); a **Lease** rents it from the real machine only after the governor and vramwatch say yes, and is held, released, deferred or refused with the number that is missing; a **Router** picks local-now -> local-deferred -> remote -> refused and never invents capacity; `apply_limits()` turns a slice into real arguments (`--threads`, `-noaudio`, `-nullrhi`) and a thread-capped environment. Attached to real jobs: `jobs.py` leases a slice at its heavy slot, records the route in the shared store (`/hw routes`, `/studio`) and hands the slice's thread caps to the generation worker for the job |
| Compute fabric (`/fabric`, `compute_fabric.py`) | Built | The algorithm: split a job into atoms, price each (remembered after the first run), place each on the cheapest tier that can hold it, run one slice per atom and give it back. Peak load is the largest atom, not the sum; a refused atom fails with its reason; a deferred one waits; an atom already done is skipped (reuse, not recompute) |
| Virtual compute (`/virtual`, `virtual_compute.py`) | Built | Answers before it computes: a learned derivation rule (`height = width * 0.5625`) answers a missing parameter with its chain and no run; a memo keyed by a fingerprint of what was asked (op + sorted params + quality) answers a repeat with the seconds it saved; only an unknown request reaches a real leased slice, and an unknown one with no way to compute is refused, never invented |
| One entry point (`/work`, `dispatch.py`) | Built | `work(request, run, atoms)` asks the virtual machine first (derived, then memo), falls to the compute fabric with a lease per atom, remembers what it computed, and returns a **Chain** that says what answered, what ran and what was saved; `/work recent` reads the last chains |
| Video planning (`/videoplan`) | Partial | The planner estimates frame work and can suggest a separate `/makevideo` command. Per-frame resume in the real renderer remains open. |
| Studio tab (`/studio`) | Built | The hub's Studio page and the `/studio` command: the tools KaiYou can drive (probed, never assumed), the slices it has leased, the plans it has run and the recipes it keeps - all read from the shared store, nothing started from the page |
| One resource policy (`/slices`, `slices.py`) | Built | One heavy job at a time, whoever asks: the fabric, the video plan and the governed plan all take the same slice before leasing, and a second request waits instead of failing. One place decides, so two parts cannot lease at once |
| The neural system's shared memory (`agent_runtime/neural.py`) | Built | Every task that ends is written into the shared HexStore the rest of KaiYou reads, a task holds the one heavy slice while it works and gives it back, and a held slice makes the next task wait instead of fail |
| Shared interface components | Partial | `skeletons.py` supplies controls used in chat and Dashboard. Verify live themes, reduced motion and 125% and 150% scaling before wider adoption. |
| Shared, verified, versioned knowledge file (`hexstore.py`) | Partial | One file per profile (`data/hexstore.khs`): records as bytes, every write a new revision with a checksum in its log, file locked so parallel agents can append, bounded by a size and record limit, corrupt or missing file reads as empty. `put/get/remove/search/stats/verify/log/export/restore`, `shared_store()`. Used by diagnostics and agent_runtime/neural.py. Open handles refresh on file replacement. Restore preserves exported metadata. Lock recovery needs separate review |
| Permission tiers and recorded approvals | Partial | `test_approvals.py` covers approval records. `GATED_TIERS` is empty in `commands.py`. Individual command confirmations are separate. |
| Self-update with rollback, `/update` | Built | Real update from GitHub on a clean install |
| Light and dark themes, text size and accent | Built | `theme.py` and `uikit.py` supply styling. Theme parity across windows still needs live checks. |
| Menu bar built from the command registry | Partial | Works in the Hub, tested. Compare with the version on `work-menu` |
| Tray icon | Partial | Tested, Windows only |
| Collapsible right-hand panel | Partial | Hub details panel is resizable, remembers its state and shows selected chat/item details; other windows still need context-specific panels |
| Owned process shutdown | Built (simulated) | Check actual model lifetime and macOS behavior. Preserve independently started services |
| Hardware detection and fallback | Partial | `hwprofile.py` and `hwenc.py` select paths by device and encoder. Availability depends on the task, driver, memory and installed tools. |

## Brain

| Feature | Status | What is left |
| --- | --- | --- |
| Local model chat | Built | The default provider needs a reachable Ollama server and installed model. Search and preferences remain usable without it. |
| Saved facts, preferences and indexed text | Built | Records and retrieval change. Model weights remain unchanged. Check `test_preferences.py` and `test_answer_sources.py`. |
| Optional web learning | Built | Web learning starts off for new profiles. Configured limits and current load affect transfers. |
| Focused learners, `/subyous` | Built | Topic learning is distinct from `/team` reviews and contributor agents. |
| Dashboard: see what it learns, set a topic and time | Built | Accept "learn X for 2 hours" in plain words |
| Agents that review together, `/team` | Built | Choose roles automatically |
| Fixes and builds itself in a testing copy | Simulated | Watch a real self-build that needs a retry |
| Removes what is not used, `/tune` | Partial | Switches modules off; does not uninstall plugins |
| Trust levels and "why did you say that" | Partial | Answers use and `/sources` shows you, file, learned or web. It does not link claims to facts |
| Undo for learned memory | Partial | Export and import only |
| Says when it is not sure | Simulated | For questions about the user's own information, English only. Try with a real model |
| Stop learning at Hub exit | Built | Test a legacy profile on a second OS. The old tray setting is ignored. |
| Blackhole inbox and HexBin snapshots | Built | `absorb.py` supports `/absorb`, `/recall`, `/capabilities` and `/recipes`. Media evidence depends on installed tools. Verify freshness before reuse. |

## Studios

| Feature | Status | What is left |
| --- | --- | --- |
| Video, photo and audio editor | Built | Test audio edits in the window |
| Timeline with several clips | Partial | `/video merge` only joins clips |
| Export presets and frame rates | Built | `test_export_presets.py` covers presets. A working hardware encoder depends on local FFmpeg and driver support. |
| Exact frame timing | Partial | Trim, GIF, frames and audio commands still use seconds |
| Image generation, `/image` | Built | Requires the optional generation environment and a compatible model. Check the output on the target device. |
| Video from text, `/makevideo` | Simulated | Run a real model |
| 3D models through Blender, `/model3d` | Built | Stop a running render |
| Generation queue and panel, `/jobs` | Built | `test_jobs.py` covers job handling. A single queue shared by every subsystem remains under evaluation. |
| Skin Studio preview and export | Built | `test_skins.py` covers preview recovery scenarios. Real device loss and interrupted writes remain open. The Rust benchmark is isolated. |
| CS2 pattern seed preview | Built | Material Generator has a Seed slider that re-renders the 2D/3D preview and four random-seed thumbnails to adopt; smoother per-vertex normals shade the 3D preview. The window polls more often during active preview work. Measure frame time separately from polling cadence |
| CS2 knives and gloves | Built | Import OBJ offers a recent-files menu and flags a mesh with no UVs in the model label and status line |
| FilmCraft and PhotoCraft patches | Partial | UI patches were never compiled |

## PC and tools

| Feature | Status | What is left |
| --- | --- | --- |
| PC optimization, `/optimize` | Built | Review the proposed change and recovery path before applying it. Platform support varies. |
| Chrome troubleshooting | Built | Use the supported PC tools for the selected system. Verify the outcome on the affected browser. |
| Diagnostics, `/doctor` | Built | Checks the current environment. A successful probe does not verify an entire workflow. |
| File organization and backups | Built | Use a disposable folder to verify destinations, collisions and recovery before changing originals. |
| File analysis, `/decompile` | Built | Optional analysis tools affect available output. Keep untrusted files isolated. |
| Price checker, `/price` | Built | Results are unverified search snippets |
| Research with sources, `/research` | Built | Keep a library of saved sources |
| Coding help | Partial | Plain chat only; no command that reads a project |

## Music

| Feature | Status | What is left |
| --- | --- | --- |
| FL Companion opens with FL Studio | Built | Needs the installer's startup option |
| `/beat`, chords, melodies, drums and MIDI export | Built | FL Companion creates local patterns and files. Check timing and playback in the target project. |
| Sound generator, `/sound` | Partial | Works as a synth; needs a direct test |

## Games

| Feature | Status | What is left |
| --- | --- | --- |
| Game Maker, `/game` | Partial | `labs.py` creates Godot 4 starters for a 2D platformer, top-down game or 3D project. Existing commands list and open projects. |
| Unreal Engine bridge | Partial | `studio_bridge.py` has detection and named operations. Only `make_material` has a bundled Unreal script. No verified end-to-end Unreal scene or build pipeline. |

The [Game Maker objectives](ROADMAP.md) cover asset generation, playable Unreal scenes and measured resource use. Blackhole compression and virtual compute reuse do not establish that two heavy jobs can safely run at once.

## Project

| Feature | Status | What is left |
| --- | --- | --- |
| Command center with live agent progress | Partial | Shows state and age, not percent. Workers must report |
| Project self-description | Built | The indexed self-guide includes a ledger snapshot. `test_guide_workers.py` checks retrieval and exclusion of the contributor handoff. |

### Video plan handoff

`/videoplan` only estimates a clip. For compatible square plans it suggests a separate
`/makevideo` request with the prompt, duration, frame rate, size and seed. Review and send
that request yourself. The renderer can adjust settings and ask for confirmation.
Rectangular plans and prompts that look like renderer instructions get generic guidance.

The music rail button and `/flcompanion` open FL Companion. Bare `/studio` opens the Studio tab in chat. Use `/studio tools` to list tools.
