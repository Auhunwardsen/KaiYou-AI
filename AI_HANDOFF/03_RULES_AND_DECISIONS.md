# Standing rules and decisions

## User's standing rules (never drop these)
- Optimization and cleanup are always a main concept to follow.
- Every change must be easy to revert; cleanup after install must be super easy.
- Always work with Blackhole / HexBin.
- Keep it reasonable, no rush, organized.
- No web GUIs. Native desktop only.
- The self-learning AI system always stays intact; learning should reach every part of the app.
- No emojis anywhere in the apps. Custom icons, good models, easy naming.
- Improve legibility, quality, readability and naming of both apps.
- Customization and settings everywhere.
- Follow the desktop UI rules in `UI_RULES.md` for every window.
- Local coding models are development helpers only. They never run with KaiYou (`dev/LOCAL_MODELS.md`).
- Hardware flexibility: AMD, Intel, NVIDIA, CPU only. The user may swap parts.
- Use sub-agents; if agents are idle, they should help higher-quality agents.
- The AI must not interfere with normal PC use (polite gating: pause for fullscreen, audio apps, CPU over 40%, battery).

## Safety decisions already made
- Every PC change is journaled and revertible. Destructive actions need the user to type "yes". Quarantine, don't delete.
- Plugins from git need a safety scan and an explicit yes.
- Decompiler only for files the user owns or may analyze. No cracking, no license bypass.
- Web learning: HTTPS only, approved sources, treated as untrusted reference (never instructions), 1% bandwidth plus a daily cap.
- The local JSON API refuses browser origins (HTTP 403).
- Generated Blender scripts are untrusted and must pass an AST validator.
- Image/video generation refuses sexual content involving minors or real people.
- Models and heavy packages are never downloaded without a confirm.
- The learning layer stores only whitelisted keys (preset, encoder, vendor, codec, res, fps, size, quality, profile, model, engine, style, tool, reason, kind, scale, accent, backend, mode, steps, name). No file paths, no prompts. An option that fails 3 times in a row is avoided, unless the user forced it.
- A forced GPU vendor that is not present falls back to CPU.

## Things deliberately declined
- Decompiling third-party paid plugins to copy them into the user's apps.
- Bundling Valve models or UV templates or any copyrighted assets. CS2 skins are original art; the user supplies their own weapon model.
- Reproducing copyrighted work. Licenses for each generation model are listed in `kaiyou-app/docs/CREATE.md`.

## Design choices worth knowing
- Python standard library first (tkinter/ttk, sqlite3, urllib, ctypes/winreg). Optional: numpy, Pillow, psutil (required for the Blackhole policy), ffmpeg, Tesseract, cairocffi (dev only, for icons).
- Icons are drawn once by `dev/make_icons.py` (45 line icons) and packed into `kaiyou/assets/icons.bin`; `kaiyou/icons.py` tints them at runtime.
- Video encoder choice is confirmed by a real 2-frame test encode, not by guessing from the GPU name.
- Windows 11 look: DWM title bar styling, Segoe UI Variable fonts.
- Blackhole files are the user's own code, vendored unmodified.
