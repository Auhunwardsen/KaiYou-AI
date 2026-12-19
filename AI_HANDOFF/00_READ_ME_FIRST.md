# KaiYou Suite: handoff for other AIs

Start with ../START HERE.md and WINDOWS.md for the current live handoff. The numbered notes document the 1.2.0 baseline and subsequent changes.

## What this project is
A personal software suite built for one user: a music producer (FL Studio) and engineering student with a Windows 11 gaming PC (i7-13700K, RTX 3080, 32 GB RAM). The user can change parts later (AMD, Intel, NVIDIA), so nothing may assume one vendor.

Two apps, built by Claude with many sub-agents:

1. **KaiYou** (folder `nova-ai/`, Python package `nova`). The main platform. A native desktop app (tkinter, no web GUI) with a local, self-learning AI that needs no cloud credits. It talks to a local Ollama model for chat and has one place for: coding help, video/photo/audio editor, research, price checker, Chrome fixer, Windows debloat and optimization, file organizing, backups, a decompiler, git plugins with a risk scan, generation (images, video, 3D), a CS2 skin maker (Skin Studio), a learning dashboard, and self-update/repair.
2. **FL Companion** (folder `fl-companion/`, file `companion.pyw`). A small, fast helper that opens automatically when FL Studio starts: sounds, ideas, FL help, slash commands (/beat etc.).

Add-ons: patches for the user's open-source "Craft" apps (FilmCraft, PhotoCraft; folder `Craft Patches/`), a native Live Command Center (/center), and the user's own Blackhole/HexBin learning engine, vendored unmodified at `nova-ai/nova/engines/blackhole`.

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
| `03_RULES_AND_DECISIONS.md` | Standing rules, safety choices, things deliberately declined |
| `04_MODULE_REFERENCE.md` | Every Python module: purpose and size |
| `05_HOW_TO_WORK_ON_IT.md` | Test setup, command contract, how to add a feature, pitfalls |
| `06_GLOSSARY.md` | Names used in the project |
| `diagrams/*.svg` | The same diagrams as pictures |

## Folder map of the zip
- `nova-ai/` KaiYou source, tests, docs, installers
- `fl-companion/` FL Companion source
- `Craft Patches/` git patches for FilmCraft and PhotoCraft (UI patches not compiled)
- `nova-ai/nova/center.py` worker reports for the native dashboard
- `nova-ai/dev/` helper scripts and screenshot capture. Root package.py builds the ZIP.
- `Screenshots/` screenshots of the apps
- `AI_HANDOFF/` this folder
