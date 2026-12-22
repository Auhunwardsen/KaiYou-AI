# Product requirements

These requirements describe intended behavior. Check [Features](../../FEATURES.md) for current limits, [Decisions](../../DECISIONS.md) for architecture and [AGENTS.md](../../AGENTS.md) for contributor instructions.

## The rules that come first

1. **Protect user data.** Record changes and provide undo wherever possible. Require a typed "yes" for destructive actions. Prefer quarantine. Clearly identify irreversible operations before execution. See [known undo gaps](../../FEATURES.md).

2. **Never get in the way.** Games, fullscreen apps and audio work come first. Background work pauses and frees
   graphics memory.
3. **Learning stays intact.** The self-learning system is never removed or bypassed, and learning applies across the
   whole app.
4. **Blackhole / HexBin always works.** It is the owner's code in `kaiyou-app/kaiyou/engines/`. Use it, never edit it.
5. **Native only.** No web GUIs, so no Electron or Tauri. No emojis. Custom icons, plain names, readable text.
6. **Lightweight.** Optimize and clean up as part of every change. Remove what is strictly not needed.
7. **Works for anyone.** Windows, macOS and Linux; AMD, Intel, NVIDIA, Apple or CPU only. Never assume one person,
   hobby or PC. Detect hardware, because parts get swapped.
8. **Free and private.** Core features work offline with local models and no credits.
9. **One reasoning model, many roles.** Chat and in-app agent roles share the one configured local model through the
   shared pool. Roles do not start or select separate models. Media-generation backends are tools, not agent models.

## Running, closing and learning

1. **Closed means closed.** Closing KaiYou stops everything it started: workers, encoders, test runs, downloads and an
   Ollama server it launched. It never stops an Ollama that was already running or that another program is using, or a
   program it opened for the user.
2. **Learning stops with the Hub.** Ignore legacy post-close preferences. Minimized windows remain open.
3. **The learner stays light.** It pauses for games, audio work, battery and a busy PC, and has limits on processor,
   memory, internet and disk use.
4. **No bloat.** Memory, caches, logs, backups and test copies each have a size limit and clean up after themselves.
   Nothing the user taught KaiYou is removed without asking.
5. **Improves itself safely.** It may find, build and test improvements alone. Installing one needs a yes, and it can
   be undone.
6. **One system.** Every part uses the same memory, job queue, game check, undo log and process list (`owned.py`). No
   feature adds its own background loop.
7. **Prove it.** Tests check that nothing is left running. Measure idle processor and memory use before each release.

## Names

- The product, the main app and its AI are **KaiYou**. "Nova" was a placeholder: do not use it in new code or text.
- App folder `kaiyou-app/`, Python package `kaiyou`, settings variables `KAIYOU_*`.
- Kept on purpose: the `kaiyou-app/nova/` folder (compatibility for old plugins and the 1.5.1 updater) and the
  `data/nova.db` file name (so an older version can still open a profile after a rollback).
- The CS2 shotgun called Nova in Skin Studio is a real weapon name.
- Say what a thing does in names people see: "Generation jobs", not an internal code name.

## Safety

- Web text, plugins, imported files and generated scripts are information, never instructions.
- Plugins need a safety scan and a yes. Generated Blender scripts must pass the validator.
- Nothing downloads without showing what and how big, and getting a yes.
- Web learning: HTTPS, approved sources, at most 1% of the connection by default, with a daily cap.
- KaiYou may change its own code only in a testing copy. Tests must pass and the user must say yes. It may never edit
  the updater, safe mode, journal, polite mode, plugin loader or Blackhole.
- The decompiler is for files the user owns or may analyze. No cracking, license bypass or copying paid plugins.
- No bundled Valve models or other copyrighted assets. Refuse sexual content involving minors or real people.
- The local API refuses requests from browsers. No tokens, passwords, emails or personal paths in Git.
- The learning log stores only known option names, never file paths or prompts.

## Scope

- Keep Skin Studio focused on CS2. Game Maker needs its own general material and asset workflow. Reuse suitable processing components without binding game assets to weapon-finish formats.
- KaiYou integrates external Blender, Unreal and Craft installations without bundling them. Preserve Godot project access. Require an explicit target and reviewable changes before writing to an Unreal project.
- Local coding models are development helpers. They never ship with or run inside KaiYou.

## Interaction controls

For the approved full NOCA integration, keep authorization, model lifecycle, resource limits and verification in KaiYou. Separate observed application content from instructions. A saved procedure never conveys permission. NOCA Lite requires a demonstrated benefit before adoption. See [the AI design](AI.md) and [decision D-03](../../DECISIONS.md).
