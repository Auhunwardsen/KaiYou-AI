# KaiYou desktop guide

[First session](../START%20HERE.md) · [Knowledge](docs/MARKDOWN.md) · [Team reviews](docs/AGENT_RUNTIME.md) · [Creative tools](docs/CREATE.md) · [Command reference](#command-reference) · [Troubleshooting](#troubleshooting)

This folder contains the desktop app and its classic launcher. On Windows, open **KaiYou Hub.bat** in the parent folder for named profiles. The classic window can use a different data home. Check the [profile guide](../docs/user/PROFILES.md) before switching.

File search and preferences work locally without a model. Generated answers currently use Ollama. Web lookups, optional web learning and downloads use the network. See the [AI design](../docs/architecture/AI.md) for planned changes.

## Pick a workflow

- **Find evidence.** Use `/research local <topic>` for indexed text, `/recall <topic>` for Blackhole inbox evidence and `/sources` for context supplied to the latest normal answer.
- **Ask for a review.** Compare [local workers and model-backed roles](docs/AGENT_RUNTIME.md). A suggestion is separate from an authorized change.
- **Create and inspect.** Use `/videoplan` to estimate a clip, `/makevideo` to request generation and `/video` to operate on an existing file. Check `/jobs` and inspect the output.
- **Check project direction.** [Current capabilities](../FEATURES.md) describe this checkout. Full NOCA computer interaction and independent inference are [planned](../ROADMAP.md).

## Game projects today

Use `/game list` to inspect starter projects. `/game new` creates a Godot 4 starter. `/studio tools` checks for external applications and `/studio ops unreal` lists defined Unreal operations. The only bundled Unreal script is for material creation. The planned [Hub redesign and Game Maker workspace](../ROADMAP.md) are still pending.

## Live Command Center

Type /center or press Ctrl+D. The dashboard shows current work, worker reports and recent events. Open What I learned for local export preferences. See [the suite guide](../START%20HERE.md) for worker reporting and screenshots.

---

## Install

1. Follow the [platform setup](../START%20HERE.md). The Windows source installer checks for Python 3.10+ and Tk, installs psutil, NumPy, Pillow, mido and requests, and offers tools such as FFmpeg and Tesseract.
2. For the classic app use `start_kaiyou.bat` on Windows or `python3 -m kaiyou.app` from this folder. For generated replies, install and start Ollama separately.

   **First run:** KaiYou offers a short chat setup (`/setup`). It asks for an optional name, interests and tone,
   looks at your hardware, and picks a model size that fits. It tells you what would be downloaded and how big
   it is, and downloads nothing until you answer `yes`. Every question can be skipped, and you can run
   `/setup` again or change one item with `/setup name <x>`, `/setup interests <x>`, `/setup tone <x>`.
3. Talk to it, click the icons on the left, or type **`/`** to see every command.

`stop_kaiyou.bat` requests shutdown of the classic app. It leaves external model servers running. Manual start: `pyw -m kaiyou.app`.
Headless (no window): `python -m kaiyou.server`.

---

See the [changelog](../CHANGELOG.md) for release history.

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

### Export panel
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
- **Retrieval.** Relevant memories, passages and corrections can inform normal chat. Check `/sources` to see which references were supplied. Confirm important facts against the source.
- **Background web learning.** New profiles start with this off. Check `/learnweb status`. If enabled, idle learning uses a configurable bandwidth share and daily cap. Pages are untrusted references. Use `/learnweb off yes` to disable the background learner. Explicit online requests and update checks are separate.

- **Blackhole.** Inbox processing checks storage integrity. That check cannot establish whether a document is true.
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
- Check the preview and confirmation text before running a command such as `/clean yes`. Keep a backup of important files.
- `/changes` lists the change journal. `/revert` and `/revert <id>` can undo supported entries. A recorded cache clear cannot restore deleted cache contents. See [known limits](../FEATURES.md).
- Review quarantined files before using `/quarantine empty yes`. Emptying quarantine is permanent.

- Plugins: `/plugin install owner/repo` shows the files and a **safety scan** first; removal goes to `.trash`.
  Note: plugins run code with your permissions. Only install from sources you trust.
- **`uninstall_kaiyou.bat`**: requests shutdown of KaiYou and removes its shortcuts. It asks before undoing journaled PC changes
  or deleting KaiYou data. Your Ollama installation, settings and shared models stay available.

## Privacy
- Use the [profile guide](../docs/user/PROFILES.md) to locate Hub data. The classic app defaults to `~/KaiYou`. Setting `KAIYOU_HOME` selects a folder without moving existing files.
- The AI runs locally. Network activity can include model downloads, commands you run (`/research`, `/web`,
  `/price`, `/craft`, `/update`, `/speedtest`…) and capped web learning (switch off: `/learnweb off yes`).
- The local API for FL Companion listens on **127.0.0.1:8765** only and refuses requests from web pages.
- `/activity` (app-usage tracker) is **off by default**, records app names only, and stays on your PC.

## Performance
- Check `/hardware` on your own machine. Model size, context length and concurrent jobs affect memory use. The current defaults are `qwen3.5:9b` and `qwen3.5:4b` in lite mode. Use `/model setup` to preview a choice.

---

## Command reference

Use `/help <command>` to check the installed version. This list covers 149 service commands and six desktop commands. Plugins can add more. Square brackets indicate optional arguments. Review confirmation prompts before running actions that change files or settings.

[Chat](#chat) · [Daily](#daily) · [Memory](#memory) · [Ideas & Notes](#ideas--notes) · [Knowledge](#knowledge) · [Research](#research) · [Music](#music) · [Media](#media) · [Create](#create) · [Files](#files) · [PC](#pc) · [Safety](#safety) · [Games](#games) · [Study](#study) · [Self](#self) · [Tools](#tools) · [AI Model](#ai-model) · [Plugins](#plugins)

### Chat

- `/alerts [dismiss <n|all>]` — Maintenance tips KaiYou noticed while you were away
- `/ask [words]` — Questions and tasks: lists them, or finds the command for what you describe
- `/help [command | words]` — Show all commands, grouped, or find one by plain words
- `/new` — Start a fresh chat
- `/save [title]` — Save my last answer as a note
- `/sources` — Show file names and memory IDs supplied for the last chat answer
- `/status [words]` — How things are: memory and activity, or find a status command by words
- `/system [words]` — Your PC, apps and settings: lists them, or finds a command by words
- `/working` — What KaiYou is doing in the background + recent activity

### Daily

- `/go <name> | /go add <name> <app/folder/url>... | /go list | /go remove <name>` — Launch sets - open several apps/folders with one command (e.g. /go studio)
- `/remind <when> <text>  (in 20m, at 7pm, tomorrow 9am) | /remind list | /remind clear <n>` — Reminders that pop up in KaiYou
- `/today` — Daily brief: todos, reminders, alerts, price drops, studio time, recent changes

### Memory

- `/forget <what> | #id | preference <name> | all <kind> yes` — Remove a saved preference or memory
- `/memories [search]` — List or search what I remember about you
- `/memory [status|export [file]|import <file>|tidy|repair]` — Check, back up, move or tidy my memory
- `/preferences` — Review preferences saved with /teach
- `/profile [refresh]` — Show (or rebuild) my summary of you
- `/remember <fact>` — Teach me something about you
- `/teach <preference> = <value>` — Save or replace a personal preference

### Ideas & Notes

- `/done <number|#id>` — Tick off a to-do
- `/idea <text>` — Save an idea
- `/ideas [search]` — List or search your ideas
- `/note <text>` — Save a note
- `/notes [search]` — List or search your notes
- `/todo <task>` — Add a to-do
- `/todos` — Show your to-do list

### Knowledge

- `/brief [note.md]` — Read or list this chat's text references
- `/detach` — Stop prioritizing this chat's references
- `/knowledge [remove <n|path>]` — What files I've learned (and forget some)
- `/learn [--deep] [--topic "phrase"] <folder or file>` — Read local files and build source-backed topic checks
- `/ref <topic> | facts <topic> | sources [add <https url>]` — Look a technique up (PBR, Unreal materials, ...) and keep the source in the shared store
- `/reflect` — Patterns I notice + suggestions for you
- `/search <query>` — Search memories, ideas, notes and learned files
- `/summarize <file>` — Summarize a document or code file

### Research

- `/price <product>` — Quick price snapshot from search results (unverified)
- `/prices [check]` — Tracked prices: now / lowest / first
- `/research [local] <topic>` — Research the web or search indexed Markdown with local citations
- `/track <url> [target price]` — Track a product page's price; alerts on drops
- `/untrack <n>` — Stop tracking price #n
- `/web <url>` — Read a web page and summarize it

### Music

- `/arrange [genre] [bpm]` — Bar-by-bar song structure with timestamps
- `/beat [genre] [key] [bpm]` — Full starter beat kit: MIDI + matching sounds + arrangement
- `/chords [mood] [key]` — Chord progression + MIDI (dark, sad, drill, rnb, lofi, pop, epic, phonk)
- `/cover <title> [by <artist>] [dark|neon|minimal|grain] [seed=N]` — Original 3000x3000 cover art (+ JPG + YouTube thumbnail)
- `/delaytime <bpm>` — Delay/reverb/LFO times in ms and Hz for every note value at a BPM
- `/drums [genre] [bpm]` — Drum pattern MIDI (trap, drill, boombap, lofi, house, afrobeats, rage)
- `/fl <question>` — How to do something in FL Studio
- `/flcompanion` — Open the FL Companion window
- `/flpbackup [list] [<projects folder>] [keep=N]` — Versioned zip backup of all your FL Studio .flp projects (read-only on your files)
- `/loudness <file> [reference file]` — Measure LUFS / true peak / LRA, or compare your mix to a reference
- `/master <file.wav> [-14]` — Quick reference master (clean low end, glue, loudness to target, -1 dBTP) - never overwrites
- `/melody [mood] [key]` — Chords + a melody that follows them (MIDI)
- `/pack [key]` — Make a whole sample pack in your key
- `/release [title]` — Release checklist + metadata sheet (cover, WAV, ISRC/UPC, splits, pitching)
- `/sound <808|kick|snare|clap|hat|ohat|perc|rim|pluck|bell|keys|pad|lead|reese|sub|riser|impact|vinyl> [note]` — Design a one-shot WAV (tuned to your key)
- `/splitsheet "<title>" <name:percent[:role]>...  (names: use _ for spaces)` — Split sheet with signature lines (percentages must total 100)
- `/typebeat <artist> [x <artist>] [bpm] [key] [drill|trap|...] [prod=YourName]` — YouTube type-beat upload kit: titles, description, 500-char tags, hashtags, beat name

### Media

- `/audiofx <info|normalize|convert|trim|fade|mono|bpm> <file> [options]` — Audio files: loudness (LUFS) info, normalize to -14, convert, trim, fade, BPM
- `/blender [info|render <file.blend> [frame|start-end] [png|mp4]]` — Render a .blend headless (no Blender window)
- `/craft [list|install <app>|update [app|all]|open <app> [file]|rollback <app>|remove <app>|cli <app> <args>] [yes]` — Install, update and open ArtCraft's free creative apps (FilmCraft video, PhotoCraft photo...)
- `/editor [file]` **Desktop** — Editor window: trim, compress, export presets, GIF, audio and photo edits with previews
- `/makevideo <prompt or image path> [seconds=3] [fps=24] [size=512] [motion=zoom_in] [seed=N]  |  /makevideo interpolate <clip> [fps=30]` — Make a short video from a still image or a prompt, locally, no credits
- `/model3d <description>  |  /model3d run <script.py>` — Describe a 3D model; Blender builds it and gives you a preview PNG, .glb and .obj
- `/photo <info|resize|crop|convert|compress|rotate|flip|grayscale|sharpen|brighten|upscale|strip|watermark> <file|folder> [options]` — Edit photos (a folder = batch). `strip` removes GPS/EXIF losslessly
- `/skin new <name> [1024|2048|4096] | /skin list | /skin export <name> [style] | /skin camo <name> [seed] | /skin help` — Skin Studio - make CS2 weapon skins (layers, camo patterns, UV islands, TGA export)
- `/skinstudio [image]` **Desktop** — CS2 Skin Studio window: design original weapon finishes and export Workshop-ready TGAs
- `/video <info|trim|convert|compress|audio|mute|speed|resize|gif|frames|merge|reverse|crop|rotate> <file> [options]` — Edit videos fast (GPU NVENC when available): trim, compress to size, gif, merge...
- `/videoplan <prompt> [seconds=3] [fps=24] [size=512] [seed=N]` — Estimate a clip and review any suggested render command

### Create

- `/create setup [yes] | settings [set <key> <value> | profile <name> | reset] | unload` — Set up, tune or unload local picture and video generation
- `/fabric plan <label> atoms=<n> [ram=<mb>] [vram=<mb>] [seconds=<s>] | status` — The compute fabric: split a job into atoms, price them, place each on the cheapest tier, run one slice at a time
- `/hardware [refresh]` — Your CPU, RAM and GPU, and the generation profile KaiYou picked
- `/hw status | lease <cores> [ram=<mb>] [vram=<mb>] [seconds=<s>] | routes` — Imaginary hardware: what the real machine can back now, rent a slice, and what the router decided
- `/image <prompt> [--size 1024] [--steps 1] [--seed 7] [--drafts 4] [--no-refine] | /image pick <n>` — Make a picture locally (fast drafts, then the best one refined)
- `/jobs [pause|resume|cancel <id> | priority <id> high|normal|low | clear]` — Show and control the picture, video and 3D job queue
- `/plan <title> | <tool>:<op> [out=path] ... | status [id] | pause|resume|stop <id>` — Run heavy creative work step by step, only when the machine has room (governed plan)
- `/quantum <param>=<v1>,<v2>,... | show` — Compare weighted candidate values using a simulated selection step
- `/recipe list | show <name> | use <name> [out=<path>] | forget <name>` — Proven step sequences that worked once, ready to adapt and run again
- `/studio tools | ops <tool> | run <tool> <op> [out=<path>] | recent` — Detect Blender / Unreal / Godot / GIMP and inspect named operations. Available scripts vary by tool. Detection alone does not verify a production workflow.
- `/virtual ask <op> [param=value ...] | rule <op> <param>=<source>*<factor> | stats` — Virtual compute: answer from what is derived or remembered before anything is computed
- `/work <op> [param=value ...] [atoms=<n>] | recent` — One entry point: derived or remembered first, otherwise atoms on leased slices, with the chain recorded

### Files

- `/autosort [on|off|now] [yes]` — Auto-sort finished Downloads while you're idle (off by default)
- `/backup [now|list|add <folder>|remove <folder>]` — Zip KaiYou's memory (+ your folders); keeps 7, daily auto-backup
- `/dupes <folder> [yes]` — Find duplicate files; move extras to quarantine (never deletes)
- `/organize <folder> [yes]` — Sort loose files into Images, Video, Audio, Documents... (undo: /revert)
- `/quarantine [empty yes]` — Show or empty the duplicates quarantine

### PC

- `/audio` — Audio devices and ASIO drivers (Windows), with FL Studio tips
- `/big [path]` — Largest folders and files (8 s scan)
- `/boost [yes]` — Music session mode: free RAM/VRAM tips + High performance plan
- `/clean [yes]` — Preview, then clear old temp files and crash dumps
- `/dns [bench] | /dns set <cloudflare|google|quad9> [yes] | /dns reset [yes]` — Benchmark DNS servers and review the proposed change
- `/doctor [repair [yes]]` — Find problems: crashes, blue screens, failing drives, broken drivers, pending restarts
- `/find <name>` — Find files in Desktop, Documents, Downloads, Music...
- `/gpu` — GPU load, temps, VRAM and which apps use it
- `/kill <name|pid> [yes]` — Close a stuck app (asks first)
- `/net` — Local IP, router, internet ping and DNS check
- `/open <app|path|url>` — Open an app (FL Studio too), a folder, a file, settings or a site
- `/optimize [gaming|music|apply|debloat|chrome|watch|undo|myths] [yes]` — Scan your PC and suggest tweaks that are proven by benchmarks
- `/pc` — CPU, RAM, GPU, disks and top apps at a glance
- `/power [list|balanced|high|ultimate] [yes]` — Show or switch the power plan
- `/shadercache [clear [yes]]` — Inspect GPU shader cache sizes and review clearing options
- `/speedtest [history]` — Internet speed: download, upload, latency (~35 MB of data)
- `/startup` — Apps that start with Windows
- `/sysinfo` — Windows version, CPU, RAM, GPU, driver, board
- `/top [n] [cpu]` — Biggest processes by RAM (or CPU)
- `/updates` — App updates available through winget (never installs)

### Safety

- `/approvals [list | approve <name> [minutes] | revoke <name> | revoke all]` — Commands that are not proven safe (tier 3) and need your approval before they run
- `/changes` — List journal entries and inspect available undo options
- `/restorepoint [yes]` — Create a Windows System Restore point (admin prompt)
- `/revert [last|all|<id>] [yes]` — Undo supported journal entries
- `/safemode [on|off]` — Show or change safe mode (starts without plugins after a crash)

### Games

- `/game new <2d-platformer|top-down|3d-starter> <name> | /game list | /game open <name>` — Make a ready-to-play Godot 4 game project (F5 to play)

### Study

- `/cite <doi|url> | /cite list` — APA 7 + IEEE citations from a DOI or web page
- `/focus [25|50] [music|study|...] | /focus stop | /focus stats` — Focus sessions with stats and streaks (use /timer 25m alongside)
- `/units <value> <unit> to <unit>   e.g. /units 30 psi to kPa` — Engineering unit converter (SI prefixes, temperature, torque, data...)

### Self

- `/absorb [now|status|tidy [yes]|restore <name>]` — Absorb your KaiYou inbox into verified long-term memory
- `/activity [on|off|today|week|clear yes]` — Optional local app-usage tracker (off by default, app names only)
- `/build <idea>` — KaiYou writes a new command for itself (tested + safety-scanned, you approve)
- `/capabilities` — Tools, GPU and resource policy Blackhole discovered on this PC
- `/center` **Desktop** — Live Command Center
- `/dashboard` **Desktop** — Learning Dashboard: see what KaiYou is learning, focus it on a topic for a set time
- `/diagnostics [folder]` — Write one ZIP with hardware, timings and errors (secrets and paths removed)
- `/explore [status|now|setup [yes]]` — What KaiYou is finding out on the web by itself, and why
- `/learned [reset]` — What KaiYou has learned from using the app (defaults, failures it avoids, slow spots)
- `/learnweb [status|now|focus <topic> for 2h|focus stop|on yes|off yes|topic add <t>|source add <https url>]` — Manage optional web learning, source choices and bandwidth limits
- `/manifest [group | tier | words]` — Inspect registered capabilities and their permission tiers
- `/recall <query>` — Search everything KaiYou has absorbed (files, OCR, media evidence)
- `/recipes` — Verified tool recipes KaiYou learned for your hardware
- `/rollback <n> yes` — Go back to an earlier version of KaiYou
- `/selfbuild <what KaiYou should add or change in itself>` — Queue a self-build goal; KaiYou builds and tests it in a testing version
- `/selfcheck` — KaiYou checks and repairs itself (runs daily on its own)
- `/selfrepair [now | show <id> | try <id> | apply <id> yes | discard <id> | on | off]` — KaiYou fixes and improves its own code in a testing version; you approve before it reaches the app
- `/slices status` — One resource policy: who holds the one heavy slice, and what the policy decided
- `/subyous` — The focused mini-learners and what each has learned
- `/tree` **Desktop** — World Tree: the animated picture of KaiYou growing (what it learned, built, fixed, reverted)
- `/tune [apply yes]` — Self-tune: switch off what you never use, fit AI memory to your habits
- `/update [yes]` — Update plugins, AI models and the app (backup + rollback)
- `/usage` — Which commands you use, how often, how fast
- `/versions [save]` — KaiYou's saved versions of itself (made before every self-change)

### Tools

- `/cache  ·  /cache clear [area]` — Show or clear the render and preview cache (Skin Studio layers, Editor frames)
- `/calc <expression>` — Calculator (math, delay(bpm,div), hz(bpm,div), st(semitones))
- `/decompile <file>` — Analyze/decompile a file (exe, dll, jar, pyc, apk, flp…)
- `/panel` **Desktop** — Show or hide the details panel
- `/team run <roles> | <question> or /team status [id] or /team cancel <id>` — Queue local read-only reviews or inspect and cancel a plan
- `/timer <minutes>` — Countdown timer in the KaiYou window
- `/tools` — Which free decompiler tools are installed
- `/workers index|survey|gaps|digest [topic] | search <topic> | status [id] | cancel <id> | clear` — Run bounded local tasks that read knowledge and save summaries in HexStore

### AI Model

- `/export` — Export knowledge as Markdown or use a video file and preset for media export
- `/lite` — Toggle the small fast model (saves VRAM while producing)
- `/model [name | pull <name> | setup | keepalive | opencode]` — List, switch or download models; /model setup picks a tool-calling model for this PC
- `/prompt [show | edit | add <line> | set <text> | improve | self on|off | history | revert [n]]` — View or change KaiYou's inner prompt (your Core rules plus its own learned Self notes)
- `/setup [skip | show | name <x> | interests <x> | tone <x>]` — First-run setup: your name and interests, and a model that fits this PC
- `/stats` — Memory, knowledge and resource stats
- `/unload` — Ask the model server to release the loaded model

### Plugins

- `/plugin list|install|update|remove|enable|disable|new|search|reload` — Manage plugins (install from GitHub / zip, with a safety scan)
- `/plugins [reload]` — List (or reload) your plugins

### Aliases

`/h` → `/help` · `/?` → `/help` · `/mem` → `/memories` · `/rem` → `/remember` · `/td` → `/todos` · `/k` → `/knowledge` · `/dec` → `/decompile` · `/decomp` → `/decompile` · `/c` → `/calc` · `/s` → `/search` · `/models` → `/model`

See [Extending KaiYou](docs/EXTENDING.md) to build a plugin in a test profile.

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

[Core modules](kaiyou/README.md)
