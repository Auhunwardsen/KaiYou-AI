# KaiYou changelog

## Unreleased

- Recorded the Hub-wide redesign, command simplification, application layouts, Game Maker inside the Hub, Unreal scene verification and Blackhole resource experiments as pending objectives. Existing Godot commands are unchanged.

- Separated Windows GUI tests from background service tests and added a required Tk startup check.

- Refreshed the project overview, vision, capability register, roadmap and user guides around current workflows, installation requirements and verification limits. Distinguished runtime reviews, local workers, development agents and the operational board.
- Corrected the documented plan limit, web-learning default, model tool permissions and self-repair boundaries. Added project context and more guide mappings to contributor scope reports. CI reviews the full pushed range.

- Expanded the language guide with application-level experiments and clarified where upstream Craft patches use Rust.

- Added a read-only contributor scope report and automated documentation review checks for changes across subsystems.

- Mapped subsystem languages and integration boundaries. Recorded the Rust pixel selection comparison and added Windows CI parity checks. Clarified that full NOCA is the integration target and Lite is optional.

- Added checkpoint checks for agent handoffs, unfinished work and bug records. KaiYou’s indexed self-guide now includes the current project checkpoint. Fixed validation when the last task closes.

- Consolidated the project authorities at the repository root and grouped supporting documents by purpose. Preserved the original layout and unmerged branch tips on [retired](https://github.com/Auhunwardsen/KaiYou-AI/blob/retired/RETIREMENT.md).
- Consolidated evaluation scripts under `dev/evaluations`. Kept T-18 for the implemented resource policy and assigned T-43 to the queued unified job queue.
- Restricted automatic guide indexing and seeding to current, selected guides. Added repository and package validation.
- Recorded the decision to retire Ollama and integrate NOCA using independent inference. The runtime has not switched.


- The app is called KaiYou everywhere. The folder `nova-ai` is now `kaiyou-app`, the package `nova` is now `kaiyou`, and
  settings variables start with `KAIYOU_`. Plugins that import `nova`, `NOVA_*` variables, saved settings, backups and
  undo entries from older versions keep working. The database keeps its file name, `nova.db`, so a rollback can open it.
  Update shortcuts that point into `nova-ai`.
- Closing KaiYou now stops the Ollama server if KaiYou started it and no other program has a model loaded. Before, that
  server kept running. Generation workers, encoders, decompilers and self-test runs are stopped too (`owned.py`).
- The Hub now lets Blackhole absorb new inbox files by itself when the PC is free. Since 1.3 it only did so on request.
  The work stops when a game or audio program starts, and text in the inbox can be used in chat answers.
- New switch, off by default: View > Keep learning after closing (Windows). A small learner stays in the tray and offers
  Open, Pause and Quit.
- If KaiYou crashes or is ended by force, its helper processes end too. An Ollama server it had started is recognized at
  the next start and stopped on the next normal close.
- Fixed the tray icon being removed twice when the Hub closes, and a Skin Studio 3D timer that outlived its window.
- Answers mark what they use as you, file, learned or web, in that order of trust, and web pages no longer take the place
  of your own files. `/sources` shows the level. When you ask about your own information and nothing is saved, KaiYou is
  told to say so instead of guessing.
- `/clean` and the browser cache clear are listed in `/changes` and say beforehand that they cannot be undone.
- One `docs` folder replaces `AI_HANDOFF`, `NEXT_STEPS.md` and `DEVELOPMENT_PLAN.md`. Old reports are in `docs/history`,
  which KaiYou no longer indexes as facts about itself.

- Added /sources for the previous answer. A real local model returned the synthetic reference code and the command reported its file name without exposing the path. Malformed tool calls are refused. The agent executor validates a batch before invoking any tool.
- Skin Studio isolates 2D and 3D previews with startup fallback. On one 512 px synthetic document, a first frame took 12.06 ms locally and 276.05 ms in an isolated process. Median of six warm frames was 1.93 ms locally and 4.09 ms isolated. Pixels matched. This adds crash containment at a startup cost. Set NOVA_GEN_WORKER=inprocess to select local rendering.
- Editor retries failed FFmpeg frame output once with one thread and preserves the previous result. A silent 320x180 FFmpeg frame survived a missing-input check.

- Automated cover tests leave Explorer closed. Timer tests verify the expiry message without playing sound or raising the window. The test harness intercepts shell file opens, browser launches, Windows sound and widget bells.
- CI now includes installation checks, malformed command routing, Linux virtual-display tests, focused Windows coverage and downloadable reports.

- Added a native generation jobs window. Job commands can be restored to a draft without starting a new job.
- Fixed a Windows recovery test that kept a journal handle open after simulated process exit. Skin Studio now reports failed journal resets. Fixed Linux monitor path handling and portable GPS test data.

- Added /team with local review roles and synthesis, persisted status and cancellation. Three roles returned 42 for 17 + 25 with qwen3.5:4b on Windows.
- Added versioned shared project, asset and event definitions. The fixtures cover exchange across descriptors. Cross-app adoption is pending.
- Protected changes of focus during learning and retry after malformed search responses.
- Ran dev/evaluations/answer_eval.py twice with local qwen3.5:4b. Baseline and indexed scores were 4/6 and 5/6, then 3/6 and 4/6. Grounded cases rose from 0/2 to 2/2 both times. Strict formatting and invalid-tool handling varied. First responses took 16.1 and 4.8 seconds in the two runs. These are observations on a small synthetic set.


- Updates, plugins and Craft apps share one strict ZIP unpacker and https-only downloader. Archives with unsafe paths or links are refused before anything is written, the updater has an unpacked size limit, and a failed download leaves no partial file.
- Background work also pauses while Windows battery saver is on.
- Windows overlays such as Task View no longer count as a fullscreen app, so they no longer pause background work.
- Windows: a damaged learning database is now set aside and replaced. Before, the file was still open, Windows refused the rename and learning silently stopped recording.
- The default keep-alive is 10 minutes (was still 30 on new profiles), so VRAM is free sooner for games.
- Skin Studio: layer opacity uses a lookup table and the canvas checkerboard builds one row and repeats it. The result is pixel-identical.

- Light theme and a System / Dark / Light setting (shown after a restart). Dark stays the default look. Editor, Dashboard and Skin Studio are still dark only.
- The sidebar can be dragged wider or narrower and remembers its width. A window saved on a monitor that is gone moves back on screen. Small windows keep Settings and the message box usable.
- Shortcuts use Cmd on macOS and Ctrl elsewhere and are shown in tooltips. Ctrl/Cmd+Shift+P opens the command palette. Dialog buttons follow each system's order.
- `/help <words>` finds commands from plain words and only suggests them. New `/ask`, `/status` and `/system`. Existing commands work as before.
- Agent engine: task order, limits, cancel, loop protection and waiting while the owner is busy, with read-only tools only. Built (mocked), not connected to the app yet.
- Skin Studio: 3D preview about 30% faster with identical output, smaller drag frames on slow PCs, nothing rendered while the window is hidden, faster UV lines. Finish patterns are made about 3 to 9 times faster.
- The check for whether background work may run no longer blocks for 0.4 seconds each time.
- Battery use is also detected on macOS and Linux, and fullscreen apps on Linux with X11. Tested with sample data only.
- Self-repair runs the tests of changed modules first, and the full test suite still decides. The Workshop archive is checked only when it changes.

## 1.5.1 (Dec 19, 2026): stability and reliability pass

- New profiles keep background web learning off until explicitly enabled. Existing saved choices are preserved.
- Worker-report parsing isolates corrupt, oversized, stale, or non-file inputs; stream cleanup releases active chat state, and shutdown rejects newly submitted chats.
- Project Monitor.bat opens a small native read-only view of the existing task board without launching Ollama, a profile, or learning workers. It polls the local snapshot and retains the last successful view during read errors. The Hub's existing project view and optional browser board remain available.
- Generation queue recovers usable job records from malformed snapshots, pins persistence to the original profile, saves priority changes immediately and preserves terminal outcomes when a result stream closes. CLI reports malformed input instead of crashing.
- Memory import validates the exported collection shapes and rolls back a failed database merge rather than retaining the partial import.
- FL Companion preserves earlier MIDI, audio, beat and sample-pack exports under unique names, switches project notes safely, uses atomic local settings/notes writes, and closes its watcher gracefully; the built-in music command bridge also protects repeated MIDI exports.
- Command Center reports independent worker sources and unavailable data more clearly, and can continue after a failed refresh.
- Release ZIP names derive from the package version. Verification now checks malformed manifests, duplicate/escaping paths, modified files, and local desktop dependencies separately.

## 1.5.0 (Dec 19, 2026): blueprint Phase A
**Crash-proof AI jobs**
- Picture and video models run in a separate worker process. A GPU driver crash, out-of-memory kill or hang stops
  the job, not KaiYou: you get a plain message and the next job starts a fresh worker. A watchdog stops a worker
  that sends no progress for 15 minutes; the model stays loaded between jobs and unloads after 10 idle minutes.
- One job queue for pictures, video and 3D (`/jobs`, `/jobs pause|resume|cancel|priority <id>`), polite waiting,
  and a "not run" list after a restart (nothing re-runs by itself).
- VRAM watchdog: reads free graphics memory (NVIDIA, AMD, Intel, Apple where readable) and steps down instead of
  failing (half precision, tiling, CPU offload, smaller size). After a real out-of-memory error it retries once one
  step down and remembers what worked.

**Your work survives a crash**
- Skin Studio keeps an append-only edit journal per project. After a crash it offers to replay the unsaved edits;
  a step that can't be replayed is skipped and named. The Editor restores your trim and export settings.
- Disk cache for rendered layers, maps and preview frames (`/cache`, `cache_max_mb`): a 2048 px Skin Studio
  composite went from about 670 ms to about 36 ms on reopen, an Editor preview frame from 339 ms to a cache hit.
- Exact frame rates (29.97 is 30000/1001) and frame-number trims in the Editor and `/export`, so long exports
  don't drift. The Editor preview shows half-size drafts while scrubbing, then the full frame.

**Batch work without the window**
- `python -m nova.cli "/pc"`, `--file batch.txt`, `--json`, standard input. Same yes rule as the window.

**KaiYou knows itself**
- `docs/KAIYOU_SELF.md` (rules, concepts, features, what is planned) is indexed with the other guides, and the
  default inner prompt tells KaiYou to use it and to say what is built, untested or only planned.

Tests: 622 passed. Fuzz: 112 commands x 10 hostile inputs, 0 crashes. All GPU-crash and out-of-memory paths are
simulated; none has been tried on a real GPU yet.

## 1.4.0 (Dec 19, 2026)
**Works for anyone, on any PC**
- Neutral defaults: nothing assumes one person's name, hobbies, software or graphics card. Optional "About you"
  (name, interests, answer style) in Settings and in the first-run chat setup (`/setup`, skippable).
- First run detects the hardware, picks a model size that fits (NVIDIA, AMD, Intel, Apple or CPU only) and shows
  what would download before anything does.
- Startup and imports work on Windows, macOS and Linux; Windows-only tools say so instead of failing.
- Welcome screen and quick buttons are general (PC health, pictures, ideas, optimizations, teach KaiYou about you).

**Replies that always work or explain why**
- Clear messages when Ollama is not running or not installed, a model is missing (download offered, only after
  yes), a model takes too long, memory runs out (falls back to the lite model), a reply is cut off or empty.
- Very long conversations are trimmed to fit the model instead of failing. Stop works while a model is loading.

**Self-update that works**
- Git installs: the repo root above `nova-ai/` is found (before, the update check looked in the wrong folder and
  never ran). Local edits or a diverged branch block the update with an explanation instead of being overwritten.
- ZIP installs: `/update` gets the newest GitHub release (`update_source` setting), checks its SHA-256 when the
  release lists one, self-tests the new version before and after copying it, moves removed files aside instead of
  deleting them, and rolls back on any failure. `/revert` restores the backup. A daily idle check only tells you.

**Stability**
- Safe mode: if KaiYou crashes while starting, the next start skips plugins and says so; it clears after two
  clean runs (`/safemode`, `/safemode off|on`). Errors in background threads are logged instead of vanishing.
- Fuzz test: 110 commands x 10 hostile inputs, 0 crashes. `/web` no longer treats a plain word as a website.
- Self-repair may not rewrite the updater or safe mode.

**Speed**
- Skin Studio 3D preview: 30% faster per frame (one integer depth sort instead of two float sorts).
- Language review (`AI_HANDOFF/LANGUAGE.md`): the app stays Python; the slow parts already run in native code.

**Memory and storage**
- Recall works without the embedding model: a stemmed keyword index (SQLite FTS5, with a LIKE fallback) ranks
  saved facts and reference passages, and the old strict 50 percent word gate no longer hides a fact that matches the
  one rare word in a question.
- Duplicates are caught by normalised text and near-identical wording even with no embeddings.
- Corrections ("actually ...", "I moved ...") replace the contradicted fact; "forget ..." removes it at once.
- Facts the learner picked up on its own fade when unused for months and are tidied away; facts you typed never fade.
- Exchanges the model could not learn from (Ollama down) are retried after a minute and survive a crash.
- Storage: schema version table with forward migrations and a copy of the old file before the first one,
  integrity check at start with automatic recovery (the bad file is kept), busy timeout, size cap
  (`memory_max_mb`), daily tidy, `/memory export|import|status|tidy|repair`.
- Faster: tagged vector search no longer loops over every row (8.3 ms to 0.02 ms for the mask at 200k rows);
  listing ZIP members in the Blackhole memory no longer scans every stored file (62 ms to 0.004 ms at 1M files).
- Learning prompts and the web starter topics no longer assume one user's hobbies or software.

## 1.3.1 candidate (Dec 18, 2026)
**Self-repair and self-build**
- KaiYou fixes errors it hits, builds goals you queue with `/selfbuild <goal>` and improves its weakest command. All of this happens in a testing version, a private copy of the app. The test suite must pass before anything is offered. `/selfrepair show`, `try` and `apply <id> yes` let you review, try and apply it. Applying is backed up, checked at start, rolled back automatically on failure and undone with `/revert`. Every attempt is saved as a lesson.
- When its tests fail, it sees the failure (including a new test that cannot import, and edits that were rejected) and gets 2 more tries.

**Gaming comes first**
- Borderless-windowed games are now detected, not only exclusive fullscreen.
- If a game, fullscreen video or FL Studio starts during a self-build, KaiYou stops it at once (including its test run), frees the GPU and tries again later.
- Keep-alive is now 10 minutes instead of forever, so Ollama frees VRAM soon after use even when KaiYou is closed.
- A model answer in progress is stopped too, not only the tests.

**Works the same on any PC**
- GPU load is read for AMD, Intel and NVIDIA (Windows' own GPU counters, nvidia-smi, or Linux sysfs), so "GPU busy" pauses work on every card.
- FL Studio, Ableton, Logic, Reaper, Bitwig and other audio apps are detected on Windows, macOS and Linux.
- `/gpu` and `/pc` show any vendor's GPU, not only NVIDIA. Texts no longer assume a specific graphics card.

**Skin Studio**
- Much smoother: panning and zooming draws at most one frame per screen refresh and reuses a cached UV wireframe (about 70 ms down to 4 ms per frame on a 59k-triangle weapon). Orbiting the 3D view skips back-facing triangles while you drag, which halves the work; the frame when you let go is exact.
- Material Generator (Finish panel, or `/skin material <name> <type>`): chrome, polished gold, brushed metal, candy metallic, metal flake, pearlescent, iridescent / oil slick, anodized, gloss and matte paint, worn rust and carbon fiber. Each adds editable base color, roughness, metal, pearlescent and height layers, with color, gloss, metal, pearl, flake, scale and seed controls and a live 3D preview.
- The 3D preview now shows the material: glossy highlights from roughness, tinted metal reflections and the pearlescent color shift, and the weapon fills the frame.
- Pearlescent Scale setting, previewed in 3D and listed in the export notes so it can be copied into Workshop Tools.

**Smaller and cleaner**
- The portable download drops unused Python parts (IDE, installers, demos, C test modules) and large example media, and now includes pytest so self-repair can test its changes on every PC.
- Output the tests write again on every run is no longer stored or shipped. Self-build testing copies are a few MB.
- A self-build must now bring a test for what it adds; otherwise it retries and is not offered.

**Local agent, inner prompt, tools**
- `/model setup`: picks a tool-calling model for your GPU (qwen3.5:9b with a 32K context on 10 GB cards) and saves one shared `-agent` variant for KaiYou, OpenCode and AnythingLLM. `/model keepalive yes` and `/model opencode yes` are revertible. New-install defaults are qwen3.5:9b and qwen3.5:4b.
- `/prompt`: your Core rules plus KaiYou's own Self notes, which update once a day from what it learns. Every version is kept, and `/prompt revert` undoes changes.
- Tool calling: tool-capable models can search memory and notes and read todos, hardware info and safe read-only commands while answering. There is a cap of 4 rounds. Models without tool support fall back automatically.
- KaiYou frees its model's VRAM when a game, FL Studio or a busy GPU needs it.
- Faster and safer GPU work: inference_mode, bf16 only where native, VAE slicing and tiling under 12 GB, VRAM released after every video run, and an optional torch.compile setting.
- Fixes: Windows "Access is denied" on settings saves, a polite-check cache that ignored its options, one broken and two stale tests. Timing settings are now read per instance.


## 1.2.0 (Dec 18, 2026)
**New look: no emojis, readable, customizable**
- **Custom icon set** drawn for KaiYou (45 line icons, crisp at any size) replaces every emoji in the rail, header and buttons. Chat replies and tool output are emoji-free too.
- **New app icons** for KaiYou and FL Companion (taskbar and window).
- **Settings > Appearance**: text and UI size (90-150%, applies instantly) and accent color (7 choices). FL Companion has the same options, plus an exports folder.
- **Clearer names**: Editor (was Quick Editor), Learning Dashboard, Skin Studio, Create, FL Companion; rail tooltips say what each part does.
- Small text bumped to at least 9 pt in FL Companion.

**Create, 3D and self-learning**
- `/image`: local image generation with no credits, "draft then refine" to use less GPU. `/hardware` picks a profile for NVIDIA, AMD, Intel, Apple or CPU and re-checks after you change parts. `/create setup` installs only after you say yes and is revertible.
- `/makevideo` (local video) and `/model3d` (safety-checked Blender scripts, exports .glb/.obj). `/export <file> [preset]` for YouTube, Shorts, Discord 20/50 MB and more.
- `/learned`: the app notes which presets, encoders and tools work on your PC and prefers them next time; an option that fails 3 times in a row is avoided. Stores no paths or prompts. `/learned reset` clears it.

**Works on any hardware**
- **Video exports use whatever GPU you have**: NVIDIA NVENC, AMD AMF or Intel Quick Sync, each confirmed with a real test encode. It is re-checked every start, so a new graphics card just works. It falls back to the CPU automatically if a GPU encode fails.
- **Settings > Hardware**: choose Auto, NVIDIA, AMD, Intel or CPU only, and see which encoders actually work.
- GPU AV1 export is used where supported (RTX 40, Radeon RX 7000, Intel Arc); otherwise CPU.

**Editor**
- **Export panel** (Export... button): up-to-date presets for YouTube 1080p/1440p/4K, Shorts/TikTok/Reels 9:16, Instagram 1:1 and 4:5, X, Discord (free 20 MB / Nitro Basic 50 MB), Master, ProRes 422 HQ editing intermediate and small HEVC share files.
  - Exact frame rates (23.976 / 29.97 / 59.94), resolutions, fit/fill/stretch, H.264 / HEVC / AV1 / ProRes, quality or size target, audio formats, encoder choice.
  - Optional -14 LUFS loudness normalize, In to Out range export, live progress, never overwrites.
- **/export** chat command with the same presets.

**Skin Studio (CS2)**: rail icon or /skinstudio. Layers, camo/pattern generators, UV islands from your weapon .obj, wear preview, 3D view, Workshop-ready TGA export, settings (sizes, autosave, preview quality for low-end PCs, naming pattern). Original art only; no Valve assets bundled.

**Craft apps**: TextureCraft (3D texture painting) added to /craft.

**Fixed**
- Two background-job tests no longer fail when the PC is busy.
- Skin Studio blank canvas on open, broken sliders.

## 1.1.0 (Dec 18, 2026)
**New**
- **Icon rail** on the left: one click opens Chat, Learning Dashboard, Quick Editor, FL Companion, Craft apps, PC Doctor, Optimize, Cleanup, Sort Downloads, Absorb inbox, Research, Changes (undo) and Settings.
- **Learning Dashboard** (📊, Ctrl+D): see what KaiYou is learning live, and focus it on a topic for a set time (15 min to 8 h).
- **Quick Editor** (🎬, Ctrl+E): video, photo and audio edits with a frame preview, filmstrip and In/Out markers. Uses NVENC on your RTX 3080 when it works, and never overwrites the original.
- **Craft Studio** (`/craft`): installs, updates and opens ArtCraft's open-source apps (FilmCraft, PhotoCraft, LightCraft, VectorCraft, EffectCraft, AniCraft, DesignCraft). Uses the portable builds, checks each download's SHA-256 before use, keeps the previous version for rollback, and every step is undoable.
- **Blackhole engine built in** (your concept, unmodified in `nova/engines/blackhole`):
  - `/absorb` and `/recall`: deduplicated, integrity-checked long-term memory for everything in the inbox.
  - OCR and metadata evidence from images and video.
  - Verified recipes for this PC (`/recipes`, `/capabilities`).
- **Always-on web learning** (`/learnweb`, `/subyous`): built on your HexBin Learner. It uses 1% of your connection, has a daily cap, accepts HTTPS from approved sources only, skips unchanged pages, and pauses while you game or use FL Studio.
- **Self-management**:
  - `/build` (KaiYou writes its own commands, sandbox-tested, you approve)
  - `/tune` (switches off what you never use)
  - `/update` (plugins, models, Craft apps, the app itself; self-tested with auto-rollback)
  - `/versions` and `/rollback`
  - `/selfcheck` (runs daily and repairs KaiYou's own problems)
- **Labs**: `/typebeat`, `/cover`, `/master`, `/loudness`, `/release`, `/splitsheet`, `/delaytime`, `/flpbackup`, `/game` (Godot 4 starter projects), `/dns`, `/shadercache`, `/speedtest`, `/units`, `/cite`, `/focus`.
- **Media, files and web**: `/video`, `/photo`, `/audiofx`, `/blender`, `/organize`, `/dupes`, `/autosort` (Downloads), `/backup`, `/research`, `/web`, `/price`, `/track`, `/activity`.
- **PC**: `/doctor` (crashes, blue screens, failing drives, broken drivers, pending restarts; `/doctor repair` runs DISM + SFC), `/optimize` (benchmark-backed tweaks, debloat, Chrome check, watchdog, myths).
- **Daily**: `/today`, `/go` launch sets, `/remind`.

**Fixes from the Blackhole verification report**
- Going back to an earlier version of a ZIP no longer errors.
- Images and video inside ZIPs are now analyzed.
- `/absorb tidy` moves an absorbed original out of the inbox only after a byte-for-byte restore check (undoable). `/absorb restore` brings any file back.
- Blender experiments: an untimed warm-up, then CPU/OPTIX/CUDA/EEVEE trials. The fastest verified setup is promoted through the engine's own rule.
- Self-updates are validated in a separate process and rolled back automatically if they fail.

**Faster and lighter**
- Idle memory went from about 95 MB to about 53 MB: heavy Blackhole cycles run in a short-lived low-priority process, and no background work runs at launch.
- Background work runs at Windows background priority and pauses while games are fullscreen, FL Studio is open, the CPU is busy or the PC is on battery.
- Web learning memory rolls over monthly, so saves stay fast.
- Windows 11 dark title bars, the Segoe UI Variable font and a cleaner palette, at no extra resource cost.

**Safety**
- Every change to your PC is listed in `/changes` and undoable with `/revert`.
- Websites can't send commands to KaiYou: the local API refuses browser origins.

## 1.0.0
First release: chat with local AI via Ollama, self-learning memory, notes/ideas/todos, decompiler, PC tools, plugins, music bridge to FL Companion.
