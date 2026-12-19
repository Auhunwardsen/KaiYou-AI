# Module reference (generated from source)

Run from `nova-ai/`. Line counts are approximate.

| Module | Lines | Purpose |
|---|---|---|
| `nova/__init__.py` | 3 | KaiYou — a free, offline, self-learning personal AI that runs on your PC via Ollama. |
| `nova/absorb.py` | 587 | KaiYou x Blackhole - the user's own bounded, verified learning engine (nova/engines/blackhole, unmodified). |
| `nova/app.py` | 86 | Desktop entry point:  pyw -m nova.app |
| `nova/brain.py` | 893 | KaiYou's brain: retrieval-augmented chat + self-learning. |
| `nova/commands.py` | 1063 | Slash-command dispatcher. |
| `nova/config.py` | 153 | Settings + data folders. |
| `nova/craft.py` | 415 | Craft Studio - KaiYou installs, updates and drives ArtCraft's open-source creative apps |
| `nova/create.py` | 953 | Create - local, credit-free picture generation for KaiYou, plus setup/settings for all generation. |
| `nova/daily.py` | 298 | Daily helpers: /today brief, /go launch sets, /remind reminders. |
| `nova/dashboard.py` | 364 | KaiYou Learning Dashboard - a native window (tkinter) that shows what KaiYou is learning, live, |
| `nova/decompiler.py` | 3943 | KaiYou decompiler / file analyzer. |
| `nova/editor.py` | 576 | KaiYou Editor - a lightweight native video / photo / audio editor window. |
| `nova/evolve.py` | 826 | Self-management for KaiYou: it builds new features, tunes itself, removes what you don't use, and updates. |
| `nova/export_presets.py` | 352 | Modern export presets for the KaiYou Editor (and the /export command). |
| `nova/gui.py` | 2370 | KaiYou desktop window: a native tkinter/ttk GUI (stdlib only, no web UI). |
| `nova/hwenc.py` | 150 | Hardware video encoders for any GPU brand: NVIDIA (NVENC), AMD (AMF), Intel (Quick Sync), or the CPU. |
| `nova/hwprofile.py` | 729 | Hardware profile - what this PC can run, for picture / video / 3D generation (and anything else that wants to know). |
| `nova/icons.py` | 111 | KaiYou's own line icons (no emoji fonts needed). |
| `nova/journal.py` | 175 | Change journal - every change KaiYou makes to your PC is recorded here so it can be undone. |
| `nova/labs.py` | 2359 | KaiYou Labs - extra tools for a producer / engineering student. |
| `nova/learn.py` | 177 | KaiYou's app-wide learning layer: every part of the app reports what happened, KaiYou learns from it. |
| `nova/llm.py` | 208 | Tiny Ollama client (standard library only). |
| `nova/model3d.py` | 427 | /model3d - KaiYou writes a Blender (bpy) script, we validate it, run Blender headless, and hand back a preview |
| `nova/music.py` | 127 | Music commands inside KaiYou - a bridge to FL Companion (same engine, one shared settings file). |
| `nova/optimize.py` | 855 | /optimize - evidence-based PC optimization for KaiYou. |
| `nova/pctools.py` | 1679 | KaiYou PC tools: fast, lightweight Windows helpers behind /pc, /top, /gpu, ... |
| `nova/plugins.py` | 903 | Plugins: add your own slash commands, or install them from Git / zip with a safety scan. |
| `nova/polite.py` | 147 | "Polite" background work: KaiYou's learning/maintenance never gets in the way of using the PC. |
| `nova/powertools.py` | 2705 | Power tools for KaiYou - media editing (video/photo/audio via ffmpeg + optional Pillow), safe file |
| `nova/server.py` | 220 | Tiny localhost JSON API so other apps (FL Companion) can talk to KaiYou. |
| `nova/service.py` | 290 | NovaService — the in-process facade the desktop GUI (and the tiny API server) call. |
| `nova/skins.py` | 1324 | KaiYou Skin Studio engine - a lightweight CS2 weapon-finish texture maker. |
| `nova/skinstudio.py` | 1672 | KaiYou Skin Studio - a lightweight native CS2 weapon-skin maker window (engine: nova/skins.py). |
| `nova/store.py` | 542 | SQLite storage + a small in-memory vector index. |
| `nova/videogen.py` | 455 | /makevideo - short local video generation. No credits, no cloud, any GPU vendor (or none). |
| `nova/webmind.py` | 432 | KaiYou's always-learning web mind - the "subYous". |
| `nova/winstyle.py` | 52 | Windows 11 window polish for tkinter - zero runtime cost (one API call per window). |

## Other code
- `nova/engines/blackhole/`: the user's Blackhole/HexBin engine, unmodified.
- `nova/agent_runtime/`: structure-only logical roles, task/context contracts, and future executor/model-pool/supervisor interfaces; not an autonomous runtime.
- `nova/assets/`: icons.bin (45 line icons), kaiyou and flcompanion .ico/.png.
- `tests/`: one test file per area; `fake_service.py` and `mock_ollama.py` are test doubles.
- `docs/`: CREATE.md, MODEL3D.md, SKIN_STUDIO.md.
- `fl-companion/companion.pyw`: the whole FL Companion app (one file) plus icons.py.
- `dev/make_icons.py`: draws the icon set and app logos.
