# Features and evidence

**Built** means there is an implementation and a test. **Simulated** means a stand-in was used. **Partial** identifies an available subset. **Planned** and **Missing** indicate work outside the current product. Hardware reports describe the tested devices only.

## Knowledge, models and integration

| Capability | Status | Evidence or remaining work |
| --- | --- | --- |
| Local inference interface | Partial | `inference.py` defines the provider and `service.py` accepts one. The standard installation still uses Ollama. |
| Remove Ollama from the standard installation | Planned | Select and validate local chat and embedding support, migrate profiles, and test without Ollama installed. |
| NVIDIA Nemotron as a reasoning model | Evaluation pending | Compare model quality, tool accuracy, latency and memory before selecting defaults. |
| NOCA for unfamiliar applications | Planned evaluation | The [fixture](../dev/evaluations/noca/README.md) tests text layouts. A live agent has not been integrated. |
| Recall across sessions | Partial | Profile records, preferences and imported sources persist. `/sources` is session-scoped. Claim-level attribution remains open. |
| Reuse a verified procedure | Partial | HexStore and recipe records exist. Validate permissions and freshness before expanding automatic retrieval. |
| Native acceleration for Skin Studio | Experimental | The [Rust benchmark](../dev/evaluations/raster/README.md) compares raster output with NumPy outside the app. |
| Shared project assets | Partial | [Versioned contracts](reference/SHARED_CONTRACTS.md) have fixture tests. Live delivery and recovery across applications remain open. |

## Core

| Feature | Status | What is left |
| --- | --- | --- |
| Wide table headings remain visible while rows arrive | Built (simulated) | Check wrapping with real fonts and display scaling |
| Developer Git preview and draft publishing | Built (simulated) | Verify GitHub draft creation on an authorized publish |
| Release layout checks | Built (simulated) | `package.py --check-layout` checks source folders; `verify.py --layout <zip>` rejects nested workspaces and duplicate archive paths |
| Separate thread and generation child priorities | Built (simulated) | Profile under concurrent desktop load |
| KaiYou and FL Companion tinted icons | Built (simulated) | Check hover and theme changes on live high-DPI displays |
| Chat yields between batches of worker messages | Built (simulated) | Measure real input and redraw latency during long replies |
| One app for everything, with icons that open each tool | Built | |
| Undo for every PC change, `/revert` | Partial | Cleared caches are recorded but cannot be restored. `/optimize undo` works outside the undo log; other commands need an audit |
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
| Interface craft shared by every window (`skeletons.py`) | Partial | Skeleton loading bars, inline notice, toast, empty state, focus ring, hover state and reduced-motion check, all from theme colours; dashboard and chat adopt them (the chat list shows skeleton bars while its first load runs) |
| Shared, verified, versioned knowledge file (`hexstore.py`) | Partial | One file per profile (`data/hexstore.khs`): records as bytes, every write a new revision with a checksum in its log, file locked so parallel agents can append, bounded by a size and record limit, corrupt or missing file reads as empty. `put/get/remove/search/stats/verify/log/export/restore`, `shared_store()`. Used by diagnostics and agent_runtime/neural.py. Open handles refresh on file replacement. Restore preserves exported metadata. Lock recovery needs separate review |
| Permission tiers 0-3, one approval prompt per tier | Partial | Tiers derive from `effect` in the registry; `/approvals` records an owner's approval; the gate (`commands._tier_gate`) is wired but `GATED_TIERS` is empty, so no command asks yet (T-12) |
| Self-update with rollback, `/update` | Built | Real update from GitHub on a clean install |
| Light and dark theme, text size, accent colors | Built | |
| Menu bar built from the command registry | Partial | Works in the Hub, tested. Compare with the version on `work-menu` |
| Tray icon | Partial | Tested, Windows only |
| Collapsible right-hand panel | Partial | Hub details panel is resizable, remembers its state and shows selected chat/item details; other windows still need context-specific panels |
| Owned process shutdown | Built (simulated) | Check actual model lifetime and macOS behavior. Preserve independently started services |
| Works on any GPU or none | Built | Real AMD and Intel checks |

## Brain

| Feature | Status | What is left |
| --- | --- | --- |
| Chat with a local model, no credits | Built | |
| Learns from chats, files and corrections | Built | |
| Learns from the web at 1% of the connection | Built | Tune with real use |
| subYous, the focused learners, `/subyous` | Built | |
| Dashboard: see what it learns, set a topic and time | Built | Accept "learn X for 2 hours" in plain words |
| Agents that review together, `/team` | Built | Choose roles automatically |
| Fixes and builds itself in a testing copy | Simulated | Watch a real self-build that needs a retry |
| Removes what is not used, `/tune` | Partial | Switches modules off; does not uninstall plugins |
| Trust levels and "why did you say that" | Partial | Answers use and `/sources` shows you, file, learned or web. It does not link claims to facts |
| Undo for learned memory | Partial | Export and import only |
| Says when it is not sure | Simulated | For questions about the user's own information, English only. Try with a real model |
| Connected memory: related items linked and strengthened with use | Missing | See [AI.md](AI.md) |
| Stop learning at Hub exit | Built | Test a legacy profile on a second OS. The old tray setting is ignored. |
| Blackhole / HexBin integration | Built | Learns by itself in the idle Hub since 1.6 (before, only on request). Check that returning to an older ZIP version restores its content |

## Studios

| Feature | Status | What is left |
| --- | --- | --- |
| Video, photo and audio editor | Built | Test audio edits in the window |
| Timeline with several clips | Partial | `/video merge` only joins clips |
| Export presets and frame rates, any GPU encoder | Built | |
| Exact frame timing | Partial | Trim, GIF, frames and audio commands still use seconds |
| Video proxies for smooth editing | Missing | |
| Pictures, `/image` | Built | |
| Video from text, `/makevideo` | Simulated | Run a real model |
| 3D models through Blender, `/model3d` | Built | Stop a running render |
| Own lightweight Blender-like editor | Missing | Decide: simple viewer and editor, or Blender only |
| Generation queue and panel, `/jobs` | Built | |
| CS2 Skin Studio | Built | |
| CS2 pattern seed preview | Built | Material Generator has a Seed slider that re-renders the 2D/3D preview and four random-seed thumbnails to adopt; smoother per-vertex normals shade the 3D preview. The window polls more often during active preview work. Measure frame time separately from polling cadence |
| CS2 knives and gloves | Built | Import OBJ offers a recent-files menu and flags a mesh with no UVs in the model label and status line |
| FilmCraft and PhotoCraft patches | Partial | UI patches were never compiled |

## PC and tools

| Feature | Status | What is left |
| --- | --- | --- |
| Optimize and debloat with sources, `/optimize` | Built | |
| Fix Chrome | Built | |
| Find problems, `/doctor` | Built | |
| Sort downloads, backups, file tools | Built | |
| Decompiler, `/decompile` | Built | |
| Price checker, `/price` | Built | Results are unverified search snippets |
| Research with sources, `/research` | Built | Keep a library of saved sources |
| Coding help | Partial | Plain chat only; no command that reads a project |

## Music

| Feature | Status | What is left |
| --- | --- | --- |
| FL Companion opens with FL Studio | Built | Needs the installer's startup option |
| `/beat`, chords, melodies, drums, MIDI export | Built | |
| Sound generator, `/sound` | Partial | Works as a synth; needs a direct test |
| Music or sound from a description (AI model) | Missing | |

## Games

| Feature | Status | What is left |
| --- | --- | --- |
| Game maker, `/game` | Partial | Creates starter projects only |
| Game Studio with Unreal | Missing | Find installs, create and open projects. See the [master plan](reference/MASTER_PLAN.md) |

## Project

| Feature | Status | What is left |
| --- | --- | --- |
| Command center with live agent progress | Partial | Shows state and age, not percent. Workers must report |
| Docs that explain the project to other AIs | Built | This folder |

### Video plan handoff

`/videoplan` only estimates a clip. For compatible square plans it suggests a separate
`/makevideo` request with the prompt, duration, frame rate, size and seed. Review and send
that request yourself. The renderer can adjust settings and ask for confirmation.
Rectangular plans and prompts that look like renderer instructions get generic guidance.

The music rail button and `/flcompanion` open FL Companion. Bare `/studio` opens the Studio tab in chat. Use `/studio tools` to list tools.
