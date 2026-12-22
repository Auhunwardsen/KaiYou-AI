# FL Companion 1.2

A small helper window that opens next to FL Studio. It makes chords, melodies, drums, 808s and full beat kits, and answers FL Studio questions. It only uses the Python that's already on your PC, with no installs and no internet. It uses about 25 MB of RAM and ~0% CPU when idle. `/beat` and `/render` make audio previews you can hear right away.

## Where the work lives

FL Companion creates music locally. The Hub can open a profile-scoped workspace with its own settings and exports. Check the [profile guide](../docs/user/PROFILES.md) when moving between the standalone helper and the Hub. The shared asset contract has been tested with example MIDI records. Confirm the actual file and playback in FL Studio before relying on a handoff.

## Optional KaiYou learning

Keep the sibling kaiyou-app directory to share successful MIDI export categories with the local /learned dashboard. The event contains the part type, time and outcome. It excludes project names, notes, paths and MIDI contents. Companion works independently if that directory is absent.

## Setup (once)
1. Install Python 3.10+ from python.org and tick **"Add python.exe to PATH"**.
2. Double-click **install.bat** and pick how it should open:
   - **Auto**: opens whenever FL Studio starts. A tiny watcher checks every 4 seconds and uses about 10 MB of RAM.
   - **Shortcut**: a desktop icon "FL Studio + Companion". Nothing runs in the background.
3. In FL Studio, add `Documents\FL Companion\Exports` under Options > File settings > Browser extra search folders. Everything you make then shows up in FL's Browser, ready to drag in.

To remove it, run **uninstall.bat**. Your sounds and notes stay where they are.

## Commands (type in the top bar, Ctrl+L)
| Command | What it does |
|---|---|
| `/beat trap A 145` | Full starter beat: chords, melody, 808 and drum MIDI, matching sounds, an arrangement plan **and a mixed audio preview** (`0 Beat preview.wav`) that plays right away |
| `/render` | Hear your current idea: mixes the chords + melody + drums (+ an 808 that follows the kick) into a WAV preview |
| `/chords dark F#` | Chord progression + MIDI (dark, sad, drill, rnb, lofi, pop, epic, phonk) |
| `/melody` | Melody that follows your chords |
| `/arp bounce 1/16` | Arpeggio of the current chords as MIDI (up, down, bounce, random, stabs · 1/8 or 1/16) |
| `/drums drill` | Drum pattern MIDI (trap, drill, boombap, lofi, house, afrobeats, rage) |
| `/808 F#1` `/kick` `/snare` `/clap` `/hat` `/pluck` `/pad` ... | Sound design: unique WAV one-shots, tuned to your key |
| `/pack` | Whole sample pack in your key |
| `/samples scan D:\Samples` | Index your sample folder once: tags kicks, 808s, loops, keys and BPM |
| `/samples find dark loop 140` · `/samples` | Instant search · library stats |
| `/analyze loop.wav` | Estimate the BPM and key of a sample |
| `/idea` · `/idea <text>` · `/ideas` | Creative prompt / save an idea / your idea bank |
| `/arrange drill 142` | Bar-by-bar song structure with timestamps |
| `/fl sidechain` | How to do it in FL Studio (offline guide; asks KaiYou if it doesn't know) |
| `/ask <question>` | Ask KaiYou, your personal AI |
| `/shortcuts` `/mix` `/plugins-free` | Shortcuts, mix checklist, free plugins worth getting |
| `/key C# minor` `/bpm 150` `/genre drill` | Settings |
| `/delay` `/tune` `/scale` | Delay times, 808 tuning, notes and chords of the key |
| `/open` · `/plugins` · `/help` | Exports folder · your plugin commands · everything |

Anything you type that isn't a command goes to **KaiYou**, your personal AI, if it's running.
Everything you make lands in `Documents\FL Companion\Exports` (open it with `/open`).

## Look and settings
Dark, modern and light on resources: KaiYou's charcoal + orange palette, Segoe UI Variable on Windows 11,
a dark title bar that matches the window, and the same styling as KaiYou so the two feel like one suite.
It stays on top of FL Studio by default (untick **Pin** to change that) and remembers its size and place.

## Tabs
Assistant · Sounds (sound designer with sliders and waveform) · Chords · Melody (piano-roll view) · Drums (clickable step grid with hat rolls) · Tools (tap tempo, delay times, 808 tuning, Camelot keys) · Session (timer, auto-saved notes, idea button, mix checklist)

## Plugins
Drop `.py` files in `Documents\FL Companion\plugins`. There's an example inside. Each plugin adds `/commands`, and `/plugins` reloads them.

## Changelog
**1.1:** `/beat` now also renders a mixed audio preview (about -14 LUFS) and plays it. New `/render` to hear your current chords, melody and drums. New `/arp`, `/samples`, `/analyze`. New look with a Windows 11 dark title bar. Fixed two threading bugs ("Ask KaiYou" and render).

**1.2:** New app icon (taskbar and window), no-emoji icon set shared with KaiYou, small text raised to at least 9 pt.
Settings has text size, accent color (same choices as KaiYou) and an exports folder. Text size applies after reopening.
Nothing about your PC hardware is needed: FL Companion only uses Python.

[KaiYou app](../kaiyou-app/README.md)
