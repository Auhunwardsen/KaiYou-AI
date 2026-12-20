# Module reference (generated from source)

Run from `kaiyou-app/`. Line counts are approximate.

| Module | Lines | Purpose |
|---|---|---|
| `kaiyou/__init__.py` | 3 | KaiYou — a free, offline, self-learning personal AI that runs on your PC via Ollama. |
| `kaiyou/absorb.py` | 587 | KaiYou x Blackhole - the user's own bounded, verified learning engine (kaiyou/engines/blackhole, unmodified). |
| `kaiyou/app.py` | 86 | Desktop entry point:  pyw -m kaiyou.app |
| `kaiyou/brain.py` | 893 | KaiYou's brain: retrieval-augmented chat + self-learning. |
| `kaiyou/commands.py` | 1063 | Slash-command dispatcher. |
| `kaiyou/config.py` | 153 | Settings + data folders. |
| `kaiyou/craft.py` | 415 | Craft Studio - KaiYou installs, updates and drives ArtCraft's open-source creative apps |
| `kaiyou/create.py` | 953 | Create - local, credit-free picture generation for KaiYou, plus setup/settings for all generation. |
| `kaiyou/daily.py` | 298 | Daily helpers: /today brief, /go launch sets, /remind reminders. |
| `kaiyou/dashboard.py` | 364 | KaiYou Learning Dashboard - a native window (tkinter) that shows what KaiYou is learning, live, |
| `kaiyou/decompiler.py` | 3943 | KaiYou decompiler / file analyzer. |
| `kaiyou/editor.py` | 576 | KaiYou Editor - a lightweight native video / photo / audio editor window. |
| `kaiyou/evolve.py` | 826 | Self-management for KaiYou: it builds new features, tunes itself, removes what you don't use, and updates. |
| `kaiyou/export_presets.py` | 352 | Modern export presets for the KaiYou Editor (and the /export command). |
| `kaiyou/gui.py` | 2370 | KaiYou desktop window: a native tkinter/ttk GUI (stdlib only, no web UI). |
| `kaiyou/hwenc.py` | 150 | Hardware video encoders for any GPU brand: NVIDIA (NVENC), AMD (AMF), Intel (Quick Sync), or the CPU. |
| `kaiyou/hwprofile.py` | 729 | Hardware profile - what this PC can run, for picture / video / 3D generation (and anything else that wants to know). |
| `kaiyou/icons.py` | 111 | KaiYou's own line icons (no emoji fonts needed). |
| `kaiyou/journal.py` | 175 | Change journal - every change KaiYou makes to your PC is recorded here so it can be undone. |
| `kaiyou/labs.py` | 2359 | KaiYou Labs - extra tools for a producer / engineering student. |
| `kaiyou/learn.py` | 177 | KaiYou's app-wide learning layer: every part of the app reports what happened, KaiYou learns from it. |
| `kaiyou/llm.py` | 208 | Tiny Ollama client (standard library only). |
| `kaiyou/model3d.py` | 427 | /model3d - KaiYou writes a Blender (bpy) script, we validate it, run Blender headless, and hand back a preview |
| `kaiyou/music.py` | 127 | Music commands inside KaiYou - a bridge to FL Companion (same engine, one shared settings file). |
| `kaiyou/optimize.py` | 855 | /optimize - evidence-based PC optimization for KaiYou. |
| `kaiyou/pctools.py` | 1679 | KaiYou PC tools: fast, lightweight Windows helpers behind /pc, /top, /gpu, ... |
| `kaiyou/plugins.py` | 903 | Plugins: add your own slash commands, or install them from Git / zip with a safety scan. |
| `kaiyou/polite.py` | 147 | "Polite" background work: KaiYou's learning/maintenance never gets in the way of using the PC. |
| `kaiyou/powertools.py` | 2705 | Power tools for KaiYou - media editing (video/photo/audio via ffmpeg + optional Pillow), safe file |
| `kaiyou/server.py` | 220 | Tiny localhost JSON API so other apps (FL Companion) can talk to KaiYou. |
| `kaiyou/service.py` | 290 | KaiYouService — the in-process facade the desktop GUI (and the tiny API server) call. |
| `kaiyou/skins.py` | 1324 | KaiYou Skin Studio engine - a lightweight CS2 weapon-finish texture maker. |
| `kaiyou/skinstudio.py` | 1672 | KaiYou Skin Studio - a lightweight native CS2 weapon-skin maker window (engine: kaiyou/skins.py). |
| `kaiyou/store.py` | 542 | SQLite storage + a small in-memory vector index. |
| `kaiyou/videogen.py` | 455 | /makevideo - short local video generation. No credits, no cloud, any GPU vendor (or none). |
| `kaiyou/webmind.py` | 432 | KaiYou's always-learning web mind - the "subYous". |
| `kaiyou/winstyle.py` | 52 | Windows 11 window polish for tkinter - zero runtime cost (one API call per window). |

## Other code
- `kaiyou/engines/blackhole/`: the user's Blackhole/HexBin engine, unmodified.
- `kaiyou/agent_runtime/`: bounded `/team` supervisor and logical roles sharing one configured local model; read-only capabilities, validated task budgets, dependencies, cancellation, and durable status. No automatic planner or write access.
- `kaiyou/assets/`: icons.bin (45 line icons), kaiyou and flcompanion .ico/.png.
- `tests/`: one test file per area; `fake_service.py` and `mock_ollama.py` are test doubles.
- `docs/`: CREATE.md, MODEL3D.md, SKIN_STUDIO.md.
- `fl-companion/companion.pyw`: the whole FL Companion app (one file) plus icons.py.
- `dev/make_icons.py`: draws the icon set and app logos.
