# KaiYou changelog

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
