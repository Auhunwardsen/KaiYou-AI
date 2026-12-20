# KaiYou 1.3

Start with [the suite quick start](../QUICK%20START.txt). This folder also contains the classic desktop entry point.

KaiYou is a **desktop app** (a real window, no browser, no cloud, no credits) for anyone, on any hardware
(NVIDIA, AMD, Intel, Apple or CPU only). It chats with you, remembers what matters, learns from your files and
(politely) from the web, keeps your PC fast and tidy and edits video/photo/audio. Music tools (and FL Studio
helpers) are optional extras.
Windows has the most features. On macOS and Linux the chat, notes, learning, search and media tools run, and
Windows-only tools (registry, startup, power plans, debloat) tell you so instead of failing.
The AI runs locally through **Ollama** with free open models. Chat runs locally. Optional web research, learning and downloads use the network.

## Live Command Center

Type /center or press Ctrl+D. The dashboard shows current work, worker reports and recent events. Open What I learned for local export preferences. See [the suite guide](../START%20HERE.md) for worker reporting and screenshots.

---

## Install (about 10 minutes, mostly model downloads)
1. Double-click **`setup_kaiyou.bat`**. No admin needed — Windows only asks when winget installs a program.
   It sets up:
   - **Python 3.10+** (offers to install it; works with the `py` launcher alone)
   - **psutil** — **required**: the Blackhole engine uses it to check CPU/RAM/battery before it works
   - optional: `numpy` (faster search), `Pillow` (photos, covers), `pypdf` + `python-docx` (read PDF/Word)
   - optional (Y/N): **ffmpeg** (video/audio, Quick Editor, `/beat` previews), **Tesseract OCR**
     (reads text in images), **Ollama** (the AI engine)
   - the models `llama3.1:8b` + `nomic-embed-text` (~5 GB), optional `llama3.2:3b` "lite"
   - optional desktop shortcut and start-at-login
   On **macOS or Linux**: install Python 3.10+ with Tk, install [Ollama](https://ollama.com), then run
   `python3 -m kaiyou.app` from this folder (`pip install psutil` is recommended).
2. Open **KaiYou** (shortcut, `start_kaiyou.bat`, or `python3 -m kaiyou.app`).
   **First run:** KaiYou offers a short chat setup (`/setup`). It asks for an optional name, interests and tone,
   looks at your hardware, and picks a model size that fits. It tells you what would be downloaded and how big
   it is, and downloads nothing until you answer `yes`. Every question can be skipped, and you can run
   `/setup` again or change one item with `/setup name <x>`, `/setup interests <x>`, `/setup tone <x>`.
3. Talk to it, click the icons on the left, or type **`/`** to see every command.

`stop_kaiyou.bat` closes KaiYou and frees the GPU. Manual start: `pyw -m kaiyou.app`.
Headless (no window): `python -m kaiyou.server`.

---

New in 1.2: Editor export panel, Skin Studio, Appearance and Hardware settings, a no-emoji icon set, TextureCraft. See `CHANGELOG.md`.

---

## The window
**Icon rail (left)** — one click each (hover an icon for its name):

| Button | Opens |
|---|---|
| Chat | Chat |
| Learning Dashboard | **Learning Dashboard** (Ctrl+D) |
| Editor | **Quick Editor** — video / photo / audio (Ctrl+E) |
| FL Companion | **FL Companion** (`/flcompanion`) |
| Craft apps | **Craft apps** — FilmCraft, PhotoCraft… (`/craft`) |
| PC Doctor | PC Doctor (`/doctor`) |
| Optimize | Optimize (`/optimize`) |
| Clean up | Clean up temp files (`/clean`, preview first) |
| Sort Downloads | Sort Downloads (`/autosort now`, preview first) |
| Absorb | Absorb inbox into memory (`/absorb`) |
| Research | Research the web (`/research …`) |
| Changes | Changes KaiYou made + undo (`/changes`) |
| Settings | Settings (Ctrl+,): Appearance and Hardware |
| Skin Studio | CS2 weapon finishes (`/skinstudio`) |
| Create, 3D Model | Local image, video and 3D generation (`/image`, `/makevideo`, `/model3d`); `/create setup` installs only after you say yes. `/learned` shows what the app has learned from use. |

**Sidebar** (Ctrl+B): Chats · Memory · Ideas · Notes · Todos · **Activity** (live feed of what it's doing).
**Keys:** Ctrl+Alt+N summons KaiYou from anywhere · Ctrl+K focus the input · Ctrl+N new chat ·
`/` opens the command palette (↑↓ Enter).
Answers have / , Copy and Save. Drop a file on the window to analyze it.
Dark Windows 11 title bar. All icons are a custom line-icon set (no emoji).

---

## Learning Dashboard
See what KaiYou is learning **right now** and steer it:
- **Focus**: type a topic, pick **15 min – 8 hours**, press Start. Until the time runs out it studies only that
  topic, then goes back to normal. (Chat version: `/learnweb focus mixing 808s for 2h`.)
- **subYous**: the focused mini-learners (**Music**, **PC**, **You**) and how much each has learned.
- **Budget**: internet share (default **1 %** of your link) and today's MB vs. the daily cap (default **60 MB**).
- Buttons: *Learn from web now* · *Absorb inbox now* · *Open inbox* · *Pause/Resume web learning*.
- Recent list of everything learned. Refreshes every 4 s only while the window is open.

## Editor
(Called Quick Editor in 1.1.) Open a video, photo or audio file → frame preview + filmstrip → set **In/Out** → one click:
- **Video:** trim (frame-exact option), compress to N MB, GIF (In→Out), to MP4/WebM, extract audio, mute,
  speed 2x / slow 0.5x, rotate, frames
- **Photo:** resize 1920, compress, to PNG/WebP, sharpen, grayscale, rotate, upscale 2x, strip GPS/metadata
- **Audio:** normalize −14 LUFS, loudness info, fade, mono, to WAV/MP3, detect BPM

Originals are never overwritten (results are saved next to the file). Uses ffmpeg, NVENC on your GPU when it
works, CPU otherwise. Need more? It hands off to FilmCraft/PhotoCraft.

### Export panel (new in 1.2)
Press **Export...** in the Editor for platform presets: YouTube 1080p / 1440p / 4K, Shorts / TikTok / Reels (9:16),
Instagram 1:1 and 4:5, X, Discord (free 20 MB, Nitro Basic 50 MB), Master, a ProRes 422 HQ editing intermediate and small HEVC share files.
You can also set exact frame rate (23.976, 29.97, 59.94...), resolution, fit / fill / stretch, codec (H.264, HEVC, AV1, ProRes),
quality or target size, audio format and encoder. Options: -14 LUFS loudness normalize and exporting only the In to Out range.
It shows live progress and never overwrites (new versions get new names).
Chat version: `/export "C:\Videos\clip.mp4" shorts` (`/export presets` lists them).
AV1 uses the GPU only on RTX 40, Radeon RX 7000 and Intel Arc; otherwise it runs on the CPU and is labeled as slower.

## Craft apps
`/craft` installs ArtCraft's free open-source apps: **FilmCraft** (video editor), **PhotoCraft**, **LightCraft**,
**VectorCraft**, **EffectCraft**, **AniCraft**, **DesignCraft**, **TextureCraft** (3D texture painting, pairs with Skin Studio and Blender), **ArtCraft Launcher**.
- Official GitHub release, **portable** zip (no admin, no installer)
- **SHA-256 checked** against the release's checksums — mismatch or missing = refused
- Previous version kept (`/craft rollback <app> yes`); removal goes to quarantine; every step is in `/changes`

## FL Companion
A separate small window that opens with FL Studio (see the **FL Companion** folder). KaiYou's music commands
(`/beat`, `/chords`, `/melody`, `/drums`, `/sound`, `/pack`, `/arrange`, `/fl`, `/studio`) use the same engine,
and FL Companion can ask KaiYou questions through a local-only connection.

---

## Skin Studio
`/skinstudio` (or the Skin Studio rail button) opens a window for designing original CS2 weapon finishes: layers, procedural
camo and pattern generators, UV islands from a weapon .obj you load, a wear preview, and Workshop-ready TGA export.
Needs Pillow; numpy is optional (faster patterns, better normal maps, 3D view). No Valve assets are bundled.
Full guide: `docs\SKIN_STUDIO.md`.

## Settings: Appearance and Hardware
Open Settings (Ctrl+,).
- **Appearance:** text and UI size (90-150%, applies right away) and accent color (7 choices; a new accent shows after KaiYou restarts).
- **Hardware:** video encoder = Auto, NVIDIA (NVENC), AMD (AMF), Intel (Quick Sync) or CPU only. Below it KaiYou lists which
  encoders passed a real test encode on this PC. Auto picks the best one that works and falls back to the CPU if a GPU encode fails.
  Detection runs on every start.

## If you upgrade your PC
Nothing to reconfigure. KaiYou re-detects your GPU, VRAM and RAM every time it starts and picks the encoder (and, where used,
the hardware profile) again. Open Settings > Hardware to see what it found. If you pinned an encoder manually and it no
longer exists, switch it back to Auto. Your memories, notes and settings are untouched.

## How KaiYou learns (honestly)
KaiYou does **not** retrain the AI model's weights. It learns by **saving, organizing and retrieving**:
- **Memory:** after you chat (and pause ~15 s) it pulls out facts, ideas and to-dos, merges duplicates and
  updates old facts. Your profile rebuilds itself. Say "actually ..." and the old fact is replaced, say
  "forget my ..." and it is removed at once. Facts it picked up on its own fade if never used for many months;
  facts you typed with `/remember` never fade. Without the embedding model it still recalls by keywords.
- **Backup and move:** `/memory export` writes everything to one JSON file, `/memory import <file>` merges it
  back (no duplicates), `/memory status` shows size and health, `/memory tidy` compacts, `/memory repair`
  rebuilds the search indexes. A damaged database is kept aside and rebuilt automatically.
- **Feedback:** saves an answer as a style example; + a note saves a correction it follows next time.
- **Your files:** `/learn <folder>` indexes docs/code/PDF/Word; watched folders are re-indexed when idle.
- **Retrieval:** every answer pulls in the most relevant memories, file snippets, examples and corrections.
- **Web (subYous):** while you're idle it reads a small approved list of HTTPS pages (general music production
  and PC basics, plus topics about you), at **1 % of your internet speed** with a **daily MB cap**. Pages are saved as
  *untrusted reference*, never followed as instructions. `/learnweb off yes` turns it off.
- **Blackhole:** files you drop in the inbox become verified, compressed long-term memory (below).
- **Self-maintenance:** `/build` writes new commands as plugins (sandbox-tested, you approve), `/tune`
  switches off what you never use, `/selfcheck` runs daily, `/versions` + `/rollback` undo any self-change.

**Polite by design:** background work pauses during fullscreen games/videos, while FL Studio or another audio
app is open, when the CPU is busy (>40 %), or on battery. Worker threads run at Windows background priority.

## Blackhole integration
Your own **Blackhole** engine is included **unmodified** in `kaiyou/engines/blackhole` (its test suite runs with
KaiYou's tests). Drop files into `%USERPROFILE%\KaiYou\blackhole\inbox` (or / *Open inbox*):
`/absorb` stores them deduplicated and integrity-checked (SHA-256 blocks, best compression per file),
`/recall <query>` searches them, `/capabilities` shows the tools/GPU it found, `/recipes` shows verified recipes.
The **HexBin Learner** powers the safe web learning above.

Items from the Blackhole verification report, handled by KaiYou's extensions (engine files untouched):
- **ZIP version revert error** → fixed (going back to an earlier ZIP version works).
- **Originals stay on the drive** → `/absorb tidy` restores each file from memory, checks it **byte for byte**,
  and only then moves the original out (to quarantine, undoable). Preview first; acts only with `yes`.
  `/absorb restore <name>` brings any file back.
- **Images/videos inside ZIPs not analyzed** → now get the same OCR + ffprobe evidence as loose files.
- **Blender detected but not used** → verified Blender render trials pick the fastest working setup for your PC.
- **Self-improvement / update validation / rollback** → `/build`, `/update`, `/versions`, `/rollback`, `/selfcheck`.
- Compression is not guaranteed for every file type (already-compressed/random data won't shrink) — that's normal.

---

## Safety and undo
- Anything that changes your PC **previews first** and only runs when you add **`yes`** (e.g. `/clean yes`).
- Every change is recorded in the **change journal**: `/changes` lists them, `/revert` undoes the last,
  `/revert <id>` one, `/revert all` everything. `/restorepoint yes` makes a Windows restore point.
- Files are never deleted directly: duplicates, tidied originals and removed apps go to **quarantine**
  (`~/KaiYou/quarantine`). Only `/quarantine empty yes` deletes for good.
- Plugins: `/plugin install owner/repo` shows the files and a **safety scan** first; removal goes to `.trash`.
  Note: plugins run code with your permissions. Only install from sources you trust.
- **`uninstall_kaiyou.bat`**: undoes every journaled change, stops KaiYou, removes shortcuts and the Ollama
  settings it added, and — only if you say yes — deletes your KaiYou data and the models.

## Privacy
- Everything lives in **`%USERPROFILE%\KaiYou`** (set `KAIYOU_HOME` to move it).
- The AI runs locally. The only network use: model downloads, commands you run (`/research`, `/web`,
  `/price`, `/craft`, `/update`, `/speedtest`…) and capped web learning (switch off: `/learnweb off yes`).
- The local API for FL Companion listens on **127.0.0.1:8765** only and refuses requests from web pages.
- `/activity` (app-usage tracker) is **off by default**, records app names only, and stays on your PC.

## Performance
- Starts in about **1.3 s**; about **53 MB RAM** idle (without the AI model loaded); **~0 % CPU** when idle.
- The Ollama model's VRAM is separate: ~6 GB for `llama3.1:8b`, ~2–3 GB with `/lite`.
  **`/unload`** frees it instantly; models also unload after 10 min idle (`keep_alive`).
- Setup turns on `OLLAMA_FLASH_ATTENTION` + `OLLAMA_KV_CACHE_TYPE=q8_0` (much less context memory).

---

## Command reference
Generated from the code (same list as `/help`). Optional parts are in `[brackets]`.
**Chat**
- `/help [command]` — Show all commands, grouped
- `/new` — Start a fresh chat
- `/save [title]` — Save my last answer as a note
- `/alerts [dismiss <n|all>]` — Maintenance tips KaiYou noticed while you were away
- `/working` — What KaiYou is doing in the background + recent activity

**Daily**
- `/today` — Daily brief: todos, reminders, alerts, price drops, studio time, recent changes
- `/go <name> | /go add <name> <app/folder/url>... | /go list | /go remove <name>` — Launch sets - open several apps/folders with one command (e.g. /go studio)
- `/remind <when> <text>  (in 20m, at 7pm, tomorrow 9am) | /remind list | /remind clear <n>` — Reminders that pop up in KaiYou

**Memory**
- `/remember <fact>` — Teach me something about you
- `/forget <what> | #id | all <kind> yes` — Delete a memory/idea/note/todo
- `/memories [search]` — List or search what I remember about you
- `/memory [status|export|import|tidy|repair]` — Check, back up, move or tidy my memory
- `/profile [refresh]` — Show (or rebuild) my summary of you

**Ideas & Notes**
- `/idea <text>` — Save an idea
- `/ideas [search]` — List or search your ideas
- `/note <text>` — Save a note
- `/notes [search]` — List or search your notes
- `/todo <task>` — Add a to-do
- `/todos` — Show your to-do list
- `/done <number|#id>` — Tick off a to-do

**Knowledge**
- `/search <query>` — Search memories, ideas, notes and learned files
- `/learn <folder or file>` — Read your files so I can answer from them
- `/knowledge [remove <n|path>]` — What files I've learned (and forget some)
- `/reflect` — Patterns I notice + suggestions for you
- `/summarize <file>` — Summarize a document or code file

**Research**
- `/research <topic>` — Search the web (no keys), read top 3 pages, answer with [n] sources
- `/web <url>` — Read a web page and summarize it
- `/price <product>` — Quick price snapshot from search results (unverified)
- `/track <url> [target price]` — Track a product page's price; alerts on drops
- `/prices [check]` — Tracked prices: now / lowest / first
- `/untrack <n>` — Stop tracking price #n

**Music**
- `/beat [genre] [key] [bpm]` — Full starter beat kit: MIDI + matching sounds + arrangement
- `/chords [mood] [key]` — Chord progression + MIDI (dark, sad, drill, rnb, lofi, pop, epic, phonk)
- `/melody [mood] [key]` — Chords + a melody that follows them (MIDI)
- `/drums [genre] [bpm]` — Drum pattern MIDI (trap, drill, boombap, lofi, house, afrobeats, rage)
- `/sound <808|kick|snare|clap|hat|ohat|perc|rim|pluck|bell|keys|pad|lead|reese|sub|riser|impact|vinyl> [note]` — Design a one-shot WAV (tuned to your key)
- `/pack [key]` — Make a whole sample pack in your key
- `/fl <question>` — How to do something in FL Studio
- `/arrange [genre] [bpm]` — Bar-by-bar song structure with timestamps
- `/flcompanion` — Open the FL Companion window
- `/typebeat <artist> [x <artist>] [bpm] [key] [drill|trap|...] [prod=YourName]` — YouTube type-beat upload kit: titles, description, 500-char tags, hashtags, beat name
- `/cover <title> [by <artist>] [dark|neon|minimal|grain] [seed=N]` — Original 3000x3000 cover art (+ JPG + YouTube thumbnail)
- `/master <file.wav> [-14]` — Quick reference master (clean low end, glue, loudness to target, -1 dBTP) - never overwrites
- `/loudness <file> [reference file]` — Measure LUFS / true peak / LRA, or compare your mix to a reference
- `/release [title]` — Release checklist + metadata sheet (cover, WAV, ISRC/UPC, splits, pitching)
- `/splitsheet "<title>" <name:percent[:role]>...  (names: use _ for spaces)` — Split sheet with signature lines (percentages must total 100)
- `/delaytime <bpm>` — Delay/reverb/LFO times in ms and Hz for every note value at a BPM
- `/flpbackup [list] [<projects folder>] [keep=N]` — Versioned zip backup of all your FL Studio .flp projects (read-only on your files)

**Media**
- `/video <info|trim|convert|compress|audio|mute|speed|resize|gif|frames|merge|reverse|crop|rotate> <file> [options]` — Edit videos fast (GPU NVENC when available): trim, compress to size, gif, merge...
- `/photo <info|resize|crop|convert|compress|rotate|flip|grayscale|sharpen|brighten|upscale|strip|watermark> <file|folder> [options]` — Edit photos (a folder = batch). `strip` removes GPS/EXIF losslessly
- `/audiofx <info|normalize|convert|trim|fade|mono|bpm> <file> [options]` — Audio files: loudness (LUFS) info, normalize to -14, convert, trim, fade, BPM
- `/blender [info|render <file.blend> [frame|start-end] [png|mp4]]` — Render a .blend headless (no Blender window)
- `/craft [list|install <app>|update [app|all]|open <app> [file]|rollback <app>|remove <app>|cli <app> <args>] [yes]` — Install, update and open ArtCraft's free creative apps (FilmCraft video, PhotoCraft photo...)
- `/editor [file]` — Quick Editor window: trim, compress, GIF, audio and photo edits with previews

**Files**
- `/organize <folder> [yes]` — Sort loose files into Images, Video, Audio, Documents... (undo: /revert)
- `/autosort [on|off|now] [yes]` — Auto-sort finished Downloads while you're idle (off by default)
- `/dupes <folder> [yes]` — Find duplicate files; move extras to quarantine (never deletes)
- `/quarantine [empty yes]` — Show or empty the duplicates quarantine
- `/backup [now|list|add <folder>|remove <folder>]` — Zip KaiYou's memory (+ your folders); keeps 7, daily auto-backup

**PC**
- `/pc` — CPU, RAM, GPU, disks and top apps at a glance
- `/top [n] [cpu]` — Biggest processes by RAM (or CPU)
- `/gpu` — GPU load, temps, VRAM and which apps use it
- `/big [path]` — Largest folders and files (8 s scan)
- `/clean [yes]` — Preview, then clear old temp files and crash dumps
- `/startup` — Apps that start with Windows
- `/find <name>` — Find files in Desktop, Documents, Downloads, Music...
- `/open <app|path|url>` — Open FL Studio, a folder, a file, settings or a site
- `/net` — Local IP, router, internet ping and DNS check
- `/kill <name|pid> [yes]` — Close a stuck app (asks first)
- `/power [list|balanced|high|ultimate] [yes]` — Show or switch the power plan
- `/sysinfo` — Windows version, CPU, RAM, GPU, driver, board
- `/updates` — App updates available through winget (never installs)
- `/audio` — Audio devices, ASIO drivers and FL Studio tips
- `/boost [yes]` — Music session mode: free RAM/VRAM tips + High performance plan
- `/optimize [gaming|music|apply|debloat|chrome|watch|undo|myths] [yes]` — Scan your PC and suggest tweaks that are proven by benchmarks
- `/doctor [repair [yes]]` — Find problems: crashes, blue screens, failing drives, broken drivers, pending restarts
- `/dns [bench] | /dns set <cloudflare|google|quad9> [yes] | /dns reset [yes]` — Benchmark DNS servers; switch to the fastest (undoable)
- `/shadercache [clear [yes]]` — GPU shader cache sizes; clear them to fix stutter after driver updates (undoable)
- `/speedtest [history]` — Internet speed: download, upload, latency (~35 MB of data)

**Safety**
- `/changes` — Everything KaiYou has changed on your PC (all undoable)
- `/revert [last|all|<id>] [yes]` — Undo KaiYou's changes - one or all
- `/restorepoint [yes]` — Create a Windows System Restore point (admin prompt)

**Games**
- `/game new <2d-platformer|top-down|3d-starter> <name> | /game list | /game open <name>` — Make a ready-to-play Godot 4 game project (F5 to play)

**Study**
- `/units <value> <unit> to <unit>   e.g. /units 30 psi to kPa` — Engineering unit converter (SI prefixes, temperature, torque, data...)
- `/cite <doi|url> | /cite list` — APA 7 + IEEE citations from a DOI or web page
- `/focus [25|50] [music|study|...] | /focus stop | /focus stats` — Focus sessions with stats and streaks (use /timer 25m alongside)

**Self**
- `/build <idea>` — KaiYou writes a new command for itself (tested + safety-scanned, you approve)
- `/tune [apply yes]` — Self-tune: switch off what you never use, fit AI memory to your habits
- `/update [yes]` — Update plugins, AI models and the app (git clone or ZIP install; backup, self-test and rollback)
- Without the window: `python -m kaiyou.cli "/pc"`, `python -m kaiyou.cli --file batch.txt` (one command per line), `--json` for scripts
- `/safemode [on|off]` — Safe mode: after a crashed start KaiYou skips plugins until it runs cleanly again
- `/setup` — Tell KaiYou your name, interests and answer style (all optional)
- `/usage` — Which commands you use, how often, how fast
- `/versions [save]` — KaiYou's saved versions of itself (made before every self-change)
- `/rollback <n> yes` — Go back to an earlier version of KaiYou
- `/selfcheck` — KaiYou checks and repairs itself (runs daily on its own)
- `/activity [on|off|today|week|clear yes]` — Optional local app-usage tracker (off by default, app names only)
- `/absorb [now|status|tidy [yes]|restore <name>]` — Absorb your KaiYou inbox into verified long-term memory
- `/recall <query>` — Search everything KaiYou has absorbed (files, OCR, media evidence)
- `/capabilities` — Tools, GPU and resource policy Blackhole discovered on this PC
- `/recipes` — Verified tool recipes KaiYou learned for your hardware
- `/learnweb [status|now|focus <topic> for 2h|focus stop|on yes|off yes|topic add <t>|source add <https url>]` — KaiYou's always-on web learning (1% of your internet, daily cap, polite)
- `/subyous` — The focused mini-learners and what each has learned
- `/dashboard` — Learning Dashboard: see what KaiYou is learning, focus it on a topic for a set time

**Tools**
- `/calc <expression>` — Calculator (math, delay(bpm,div), hz(bpm,div), st(semitones))
- `/decompile <file>` — Analyze/decompile a file (exe, dll, jar, pyc, apk, flp…)
- `/tools` — Which free decompiler tools are installed
- `/timer 10m [label] | list | cancel` — Countdown timer (runs in this window)

**AI Model**
- `/model [name | pull <name>]` — List installed models, switch, or download one
- `/lite` — Toggle the small fast model (saves VRAM while producing)
- `/unload` — Free GPU memory now (great before a music session)
- `/stats` — Memory, knowledge and resource stats
- `/export` — Export everything I know to a Markdown file (note: `/export <video file> [preset]` is the Editor's export-preset command; see Editor)

**Plugins**
- `/plugin list|install|update|remove|enable|disable|new|search|reload` — Manage plugins (install from GitHub / zip, with a safety scan)
- `/plugins [reload]` — List (or reload) your plugins

Aliases: `/h`→`/help`, `/?`→`/help`, `/mem`→`/memories`, `/rem`→`/remember`, `/td`→`/todos`, `/k`→`/knowledge`, `/dec`→`/decompile`, `/decomp`→`/decompile`, `/c`→`/calc`, `/s`→`/search`, `/models`→`/model`

Example plugin commands (`/eli5`, `/flip`, `/wordcount`) appear once the example plugin is enabled.
Make your own: drop a `.py` in `%USERPROFILE%\KaiYou\plugins` or run `/plugin new mytool`.

---

## Troubleshooting
- **"Ollama isn't running"** → start Ollama (Start menu on Windows, the Ollama app on macOS, `ollama serve` on Linux), then send the message again.
- **"Ollama isn't installed"** → install it from ollama.com, then type `/setup`. Commands that don't need a model still work.
- **"The model ... isn't installed"** → KaiYou offers to download it. Reply `yes`, or type `/model setup` to pick one that fits.
- **"needs more memory"** → KaiYou retries once with the lite model and says so. Close other apps, or use `/lite`.
- **"took too long"** → the model may still be loading. Wait a minute and try again, or use `/lite`.
- **"The answer was cut off"** → the connection dropped. The part that arrived is kept. Send the message again.
- **Very long messages** → older messages are left out automatically so the chat fits the model's context size.
- **Stop** ends an answer at once, even while the model is still loading.
- **`/absorb` says "skipped" / Blackhole paused** → install psutil (`py -m pip install --user psutil`);
  it also waits while the PC is busy, gaming, on battery or FL Studio is open — check `/capabilities`.
- **Video/audio tools say ffmpeg is missing** → `winget install -e --id Gyan.FFmpeg`, then restart KaiYou.
- **No text from images** → install Tesseract (setup offers it) and open a new window so PATH updates.
- **Search feels dumb** → make sure `nomic-embed-text` is installed (keyword search is the fallback).
- **Slow answers / audio crackles in a music app** → `/lite`, `/unload`, or lower `num_ctx` in Settings.
- **Nothing opens** → see `%USERPROFILE%\KaiYou\data\kaiyou.log`, or run `py -m kaiyou.app` in a terminal.
- **Something broke after an update** → `/selfcheck`, then `/versions` and `/rollback <n> yes`.

