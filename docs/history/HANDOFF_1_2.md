# KaiYou Suite: handoff for other AIs

Start with ../START HERE.md and WINDOWS.md for the current live handoff. The numbered notes document the 1.2.0 baseline and subsequent changes.

## What this project is
A personal software suite for anyone, on any hardware (NVIDIA, AMD, Intel, Apple or CPU only) and on Windows,
macOS or Linux. Windows has the most features. It was first built for one user, a music producer and engineering
student with a Windows 11 gaming PC (i7-13700K, RTX 3080, 32 GB RAM). That PC is one test machine: measured
results in these notes are labelled as such and are not requirements. Code and defaults must not assume a person,
a hobby, a vendor or a GPU size. The user profile (name, interests, tone) is set in first-run `/setup`.

Two apps, built by Claude with many sub-agents:

1. **KaiYou** (folder `kaiyou-app/`, Python package `kaiyou`). The main platform. A native desktop app (tkinter, no web GUI) with a local, self-learning AI that needs no cloud credits. It talks to a local Ollama model for chat and has one place for: coding help, video/photo/audio editor, research, price checker, Chrome fixer, Windows debloat and optimization, file organizing, backups, a decompiler, git plugins with a risk scan, generation (images, video, 3D), a CS2 skin maker (Skin Studio), a learning dashboard, and self-update/repair.
2. **FL Companion** (folder `fl-companion/`, file `companion.pyw`). An optional small helper that opens automatically when FL Studio starts: sounds, ideas, FL help, slash commands (/beat etc.).

Add-ons: patches for the user's open-source "Craft" apps (FilmCraft, PhotoCraft; folder `Craft Patches/`), a native Live Command Center (/center), and the user's own Blackhole/HexBin learning engine, vendored unmodified at `kaiyou-app/kaiyou/engines/blackhole`.

## The five rules that beat everything else
1. Optimization and cleanup are always a main concept.
2. Every change to the PC must be easy to revert (journal plus `/revert`). Nothing destructive without the user typing "yes". Quarantine instead of delete.
3. Always keep working with Blackhole / HexBin.
4. No web GUIs. No emojis anywhere in the apps. Custom icons, easy names.
5. The self-learning AI system always stays intact, and learning should apply everywhere in the app.

Full list with reasons: `03_RULES_AND_DECISIONS.md`.

## Files in this handoff
| File | What it covers |
|---|---|
| `SELF_REPAIR.md` | Self-repair and self-build loop: testing version, judge rules, apply and revert |
| `LOCAL_AGENT.md` | Model setup (qwen3.5, 32K context), inner prompt, tool calling, latest performance pass |
| `01_ARCHITECTURE.md` | Layers, how a command runs, module map, with diagrams |
| `02_STATUS_AND_TODO.md` | Done, untested, not done, and ideas |
| `UI_RULES.md` | Desktop layout and polish rules, what exists, what is missing, build order |
| `03_RULES_AND_DECISIONS.md` | Standing rules, safety choices, things deliberately declined |
| `04_MODULE_REFERENCE.md` | Every Python module: purpose and size |
| `05_HOW_TO_WORK_ON_IT.md` | Test setup, command contract, how to add a feature, pitfalls |
| `06_GLOSSARY.md` | Names used in the project |
| `diagrams/*.svg` | The same diagrams as pictures |

## Folder map of the zip
- `kaiyou-app/` KaiYou source, tests, docs, installers
- `fl-companion/` FL Companion source
- `Craft Patches/` git patches for FilmCraft and PhotoCraft (UI patches not compiled)
- `kaiyou-app/kaiyou/center.py` worker reports for the native dashboard
- `kaiyou-app/dev/` helper scripts and screenshot capture. Root package.py builds the ZIP.
- `Screenshots/` screenshots of the apps
- `AI_HANDOFF/` this folder
