"""
Slash commands for FL Companion. Type them in the command bar (Ctrl+L) or the Assistant tab.

Each command gets (args, state) and returns text. `state` holds the current key / bpm / genre / mood
and the export folder. Heavy commands (/beat, /pack) run on a worker thread in the GUI.

Plugins: drop a .py file in Documents\\FL Companion\\plugins with
    COMMANDS = {"name": {"usage": "/name ...", "desc": "...", "run": lambda args, state: "text"}}
"""
import glob
import importlib.util
import json
import os
import random
import re
import shlex
import urllib.request
from datetime import datetime

import fl_help
import music_engine as me
import synth
from local_files import new_export_folder, write_export

AI_URL = "http://127.0.0.1:8765/api/ask"

GENRE_ALIASES = {g.lower().replace(" ", "").replace("-", ""): g for g in me.GENRES}
MOOD_ALIASES = {
    "dark": "Dark / Trap", "trap": "Dark / Trap", "sad": "Sad / Emotional", "emotional": "Sad / Emotional",
    "drill": "Drill", "rnb": "R&B / Neo-Soul", "r&b": "R&B / Neo-Soul", "soul": "R&B / Neo-Soul",
    "lofi": "Lo-fi / Chill", "chill": "Lo-fi / Chill", "pop": "Pop / Happy", "happy": "Pop / Happy",
    "epic": "Epic / Cinematic", "cinematic": "Epic / Cinematic", "phonk": "Phonk / Memphis",
}
GENRE_TO_MOOD = {"Trap": "Dark / Trap", "Drill": "Drill", "Boom Bap": "Sad / Emotional", "Lo-fi": "Lo-fi / Chill",
                 "House": "Pop / Happy", "Afrobeats": "Pop / Happy", "Rage": "Epic / Cinematic"}
GENRE_LEAD = {"Trap": "Bell", "Drill": "Pluck", "Boom Bap": "Keys", "Lo-fi": "Keys", "House": "Pluck",
              "Afrobeats": "Pluck", "Rage": "Lead"}

SOUND_CMDS = {"808": "808", "kick": "Kick", "snare": "Snare", "clap": "Clap", "hat": "Closed Hat", "ohat": "Open Hat",
              "perc": "Perc", "rim": "Rim", "pluck": "Pluck", "bell": "Bell", "keys": "Keys", "pad": "Pad",
              "reese": "Reese Bass", "sub": "Sub Bass", "lead": "Lead", "riser": "Riser", "impact": "Impact",
              "vinyl": "Vinyl Noise"}


def _safe(name):
    return re.sub(r"[^A-Za-z0-9 _.-]", "", name.replace("#", "s")).strip()


def _parse_note(tok):
    """'F#' / 'f#1' / 'Bb2' -> (pitch class, octave or None)."""
    m = re.fullmatch(r"([A-Ga-g])([#b]?)(-?\d)?", tok)
    if not m:
        return None
    name = m.group(1).upper() + (m.group(2) or "")
    flats = {"Db": "C#", "Eb": "D#", "Gb": "F#", "Ab": "G#", "Bb": "A#", "Cb": "B", "Fb": "E"}
    name = flats.get(name, name)
    if name == "E#":
        name = "F"
    if name == "B#":
        name = "C"
    return me.NOTES.index(name), (int(m.group(3)) if m.group(3) else None)


def parse_common(args, state):
    """Pull genre / key / bpm / mood words out of free text like 'drill F# 142 dark'."""
    out = {}
    for tok in shlex.split(args) if args else []:
        low = tok.lower().replace("-", "")
        if low.isdigit() and 40 <= int(low) <= 300:
            out["bpm"] = int(low)
        elif low.replace(" ", "") in GENRE_ALIASES:
            out["genre"] = GENRE_ALIASES[low.replace(" ", "")]
        elif low in MOOD_ALIASES:
            out["mood"] = MOOD_ALIASES[low]
        elif low in ("minor", "major"):
            out["quality"] = low
        else:
            n = _parse_note(tok)
            if n:
                out["key"], out["octave"] = me.NOTES[n[0]], n[1]
    return out


def export_dir(state):
    d = state.get("export_dir")
    os.makedirs(d, exist_ok=True)
    return d


# ---------------------------------------------------------------- the big one
def build_beat(state, genre=None, key=None, bpm=None, progress=None):
    """Make a complete starter kit: MIDI (chords, melody, 808, drums) + matching WAV sounds + arrangement."""
    genre = genre or state.get("genre", "Trap")
    key = key or state.get("key", "A")
    bpm = bpm or me.GENRES[genre][0]
    root = me.NOTES.index(key)
    mood = GENRE_TO_MOOD.get(genre, "Dark / Trap")
    seed = random.random()
    folder = new_export_folder(os.path.join(export_dir(state), _safe(f"Beat {datetime.now():%m-%d %H%M} {genre} {key} {bpm}bpm")))
    say = progress or (lambda m: None)

    say("Writing chords + melody...")
    prog = me.build_progression(root, mood, seed=seed)
    bpc = 2 if genre in ("Lo-fi", "Boom Bap", "R&B") else 1
    rhythm = "Stabs" if genre in ("House", "Afrobeats") else "Sustain"
    me.progression_to_midi(prog, bpm, bpc, False, rhythm).save(os.path.join(folder, "1 Chords.mid"))
    mel = me.generate_melody(root, prog["scale"], prog["voicings"], bpc, 0.65, seed=seed)
    me.melody_to_midi(mel, bpm).save(os.path.join(folder, "2 Melody.mid"))

    say("Programming drums + 808...")
    bars = len(prog["names"]) * bpc
    grid = me.drum_pattern(genre, bars, 0.6, seed=seed)
    swing = 0.35 if genre in ("Boom Bap", "Lo-fi") else 0.0
    me.drums_to_midi(grid, bpm, swing).save(os.path.join(folder, "3 Drums.mid"))

    # 808 / bass line: hits where the kick hits, following each chord's root
    bass = me.MidiFile(bpm, name="808")
    kicks = grid["Kick"]
    steps_per_chord = 16 * bpc
    for i, v in enumerate(kicks):
        if not v:
            continue
        chord_i = min(i // steps_per_chord, len(prog["bass"]) - 1)
        nxt = next((j for j in range(i + 1, len(kicks)) if kicks[j]), len(kicks))
        length = (nxt - i) * 0.25
        bass.add(i * 0.25, max(0.25, length * 0.95), prog["bass"][chord_i] - 12, 110)
    bass.save(os.path.join(folder, "4 808.mid"))

    say("Designing sounds (808, kick, snare, hats, lead, pad)...")
    sounds_dir = os.path.join(folder, "Sounds")
    lead = GENRE_LEAD.get(genre, "Bell")
    plan = [("808", 12 * 2 + root, f"808 ({key}).wav"), ("Kick", None, "Kick.wav"), ("Snare", None, "Snare.wav"),
            ("Clap", None, "Clap.wav"), ("Closed Hat", None, "Hat.wav"), ("Open Hat", None, "Open Hat.wav"),
            ("Perc", None, "Perc.wav"), (lead, 12 * 6 + root, f"{lead} ({key}).wav"),
            ("Pad", 12 * 4 + root, f"Pad ({key}).wav"), ("Riser", None, "Riser.wav"), ("Impact", None, "Impact.wav")]
    rnd = random.Random(seed)
    bufs = {}
    for kind, note, fname in plan:
        buf = synth.make(kind, note=note, decay=rnd.uniform(0.35, 0.7), tone=rnd.uniform(0.35, 0.7),
                         drive=rnd.uniform(0.15, 0.45), punch=rnd.uniform(0.4, 0.8), seed=rnd.random())
        synth.save_wav(buf, os.path.join(sounds_dir, fname))
        bufs[kind] = buf

    say("Rendering an audio preview of the whole beat...")
    preview_ok = False
    try:
        import render
        bass_notes = [(n[0] / bass.ppq, n[1] / bass.ppq, n[2]) for n in bass.notes]
        audio = render.render_beat(prog, grid, bass_notes, mel, bpm,
                                   {"kick": bufs.get("Kick"), "snare": bufs.get("Snare"), "clap": bufs.get("Clap"),
                                    "hat": bufs.get("Closed Hat"), "ohat": bufs.get("Open Hat"), "perc": bufs.get("Perc")},
                                   bpc, loops=2, progress=say)
        synth.save_wav(audio, os.path.join(folder, "0 Beat preview.wav"))
        preview_ok = True
    except Exception as e:  # the kit is still complete without the preview
        say(f"Preview skipped: {e}")

    preview_note = "Listen first: '0 Beat preview.wav' (a quick mix of everything below)" if preview_ok else "Audio preview unavailable. The MIDI and sounds are ready to use."
    plan_txt = (f"BEAT KIT - {genre}, {key} {prog['scale']}, {bpm} BPM\n"
                f"{preview_note}\n"
                f"Chords: {'  '.join(prog['names'])}   ({' - '.join(prog['romans'])}), {bpc} bar(s) each\n\n"
                "HOW TO USE IN FL STUDIO\n"
                f"1. Set FL's tempo to {bpm}.\n"
                "2. Drag each Sounds\\*.wav into the Channel Rack (808, kick, snare...).\n"
                "3. Drag '3 Drums.mid' onto the Kick channel's Piano Roll, then split notes to the right channels\n"
                "   (or drop the drum MIDI on an FPC / drum kit instrument - it uses standard GM drum notes).\n"
                f"4. Drag '4 808.mid' onto the 808 channel. The 808 sample is tuned to {key} - set its root note to {key}.\n"
                "5. Drag '1 Chords.mid' onto a pad/keys synth and '2 Melody.mid' onto the lead.\n"
                "6. Make a 1-pattern loop, then arrange it with the plan below.\n\n"
                "ARRANGEMENT\n" + fl_help.arrangement(genre, bpm))
    with open(os.path.join(folder, "README - Beat plan.txt"), "w", encoding="utf-8") as f:
        f.write(plan_txt)
    return folder, prog, plan_txt


def render_current(state, prog, grid, melody, bpm, bars_per_chord=1, progress=None):
    """/render: mix the current chords + melody + drums (+ an 808 that follows the kick) into a WAV preview."""
    import render
    rnd = random.Random(11)
    sounds = {k: synth.make(kind, decay=0.5, tone=0.5, drive=0.3, punch=0.6, seed=rnd.random())
              for k, kind in [("kick", "Kick"), ("snare", "Snare"), ("clap", "Clap"), ("hat", "Closed Hat"),
                              ("ohat", "Open Hat"), ("perc", "Perc")]}
    kicks = grid["Kick"] if grid else []
    steps_per_chord = 16 * bars_per_chord
    bass = []
    for i, v in enumerate(kicks):
        if v:
            ci = min(i // steps_per_chord, len(prog["bass"]) - 1)
            nxt = next((j for j in range(i + 1, len(kicks)) if kicks[j]), len(kicks))
            bass.append((i * 0.25, max(0.25, (nxt - i) * 0.25 * 0.95), prog["bass"][ci] - 12))
    if not grid:
        grid = {r: [0] * 16 for r in me.DRUM_ROWS}
    audio = render.render_beat(prog, grid, bass, melody or [], bpm, sounds, bars_per_chord, loops=2, progress=progress)
    path = os.path.join(export_dir(state), "Previews", _safe(f"Preview {datetime.now():%m-%d %H%M%S} {state.get('key')} {bpm}bpm.wav"))
    return write_export(path, synth.to_wav_bytes(audio))


def build_pack(state, key=None, count=2, progress=None):
    key = key or state.get("key", "A")
    root = me.NOTES.index(key)
    folder = new_export_folder(os.path.join(export_dir(state), _safe(f"Sample Pack {datetime.now():%m-%d %H%M} {key}")))
    rnd = random.Random()
    total = len(synth.SOUND_TYPES) * count
    done = 0
    for kind in synth.SOUND_TYPES:
        for v in range(count):
            note = None
            if kind in synth.TONAL:
                note = 12 * (synth.DEFAULT_OCTAVE.get(kind, 4) + 1) + root
            buf = synth.make(kind, note=note, decay=rnd.uniform(0.25, 0.8), tone=rnd.uniform(0.25, 0.8),
                             drive=rnd.uniform(0.1, 0.5), punch=rnd.uniform(0.3, 0.9), seed=rnd.random())
            sub = os.path.join(folder, kind + "s")
            tag = f" ({key})" if kind in synth.TONAL else ""
            synth.save_wav(buf, os.path.join(sub, f"{kind}{tag} {v + 1}.wav"))
            done += 1
            if progress:
                progress(f"Making sounds... {done}/{total}")
    return folder


def make_sound(state, kind, args):
    p = parse_common(args, state)
    note = None
    if kind in synth.TONAL:
        key = p.get("key", state.get("key", "A"))
        octv = p.get("octave")
        if octv is None:
            octv = synth.DEFAULT_OCTAVE.get(kind, 4)
        note = 12 * (octv + 1) + me.NOTES.index(key)
    rnd = random.Random()
    buf = synth.make(kind, note=note, decay=rnd.uniform(0.35, 0.7), tone=rnd.uniform(0.35, 0.7),
                     drive=rnd.uniform(0.15, 0.45), punch=rnd.uniform(0.4, 0.8), seed=rnd.random())
    label = f"{kind} {me.note_name(note) if note else ''}".strip()
    path = os.path.join(export_dir(state), "Sounds", _safe(f"{label} {datetime.now():%H%M%S}.wav"))
    return write_export(path, synth.to_wav_bytes(buf)), buf


# ---------------------------------------------------------------- ideas bank
def ideas_file(state):
    return os.path.join(os.path.dirname(export_dir(state)), "Ideas.md")


def save_idea(state, text):
    with open(ideas_file(state), "a", encoding="utf-8") as f:
        f.write(f"- [{datetime.now():%Y-%m-%d %H:%M}] ({state.get('key')} {state.get('bpm')}bpm) {text}\n")


def list_ideas(state, query=""):
    try:
        with open(ideas_file(state), encoding="utf-8") as f:
            lines = [l.rstrip() for l in f if l.strip()]
    except FileNotFoundError:
        return []
    if query:
        lines = [l for l in lines if query.lower() in l.lower()]
    return lines[-25:]


# ---------------------------------------------------------------- KaiYou bridge
def ask_kaiyou(question, context="", timeout=300):
    body = json.dumps({"question": question, "context": context, "source": "FL Companion"}).encode()
    req = urllib.request.Request(AI_URL, data=body, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode()).get("answer", "(no answer)")


def kaiyou_context(state):
    c = f"The user is producing in FL Studio right now. Key: {state.get('key')}, BPM: {state.get('bpm')}, genre: {state.get('genre')}."
    if state.get("chords"):
        c += f" Current chords: {state['chords']}."
    return c


# ---------------------------------------------------------------- plugins
_plugins = {}


def load_plugins(state):
    _plugins.clear()
    pdir = os.path.join(os.path.dirname(export_dir(state)), "plugins")
    os.makedirs(pdir, exist_ok=True)
    example = os.path.join(pdir, "example_plugin.py")
    if not os.path.exists(example):
        with open(example, "w", encoding="utf-8") as f:
            f.write(EXAMPLE_PLUGIN)
    errors = []
    for path in sorted(glob.glob(os.path.join(pdir, "*.py"))):
        try:
            spec = importlib.util.spec_from_file_location("flc_plugin_" + os.path.basename(path)[:-3], path)
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            for name, meta in getattr(mod, "COMMANDS", {}).items():
                _plugins[name.lower().lstrip("/")] = meta
        except Exception as e:
            errors.append(f"{os.path.basename(path)}: {e}")
    return errors


EXAMPLE_PLUGIN = '''"""Example FL Companion plugin. Copy this file, rename it, and add your own commands.
Each command gets (args, state). state has: key, bpm, genre, mood, chords, export_dir.
Return a string to show in the Assistant tab."""
import music_engine as me


def countoff(args, state):
    bpm = state.get("bpm", 140)
    return f"One beat at {bpm} BPM = {60000 / bpm:.1f} ms. One bar = {240 / bpm:.2f} s."


def relmajor(args, state):
    root = me.NOTES.index(state.get("key", "A"))
    return f"Relative major of {me.NOTES[root]} minor is {me.NOTES[(root + 3) % 12]} major."


COMMANDS = {
    "countoff": {"usage": "/countoff", "desc": "Beat and bar length at the current BPM", "run": countoff},
    "relmajor": {"usage": "/relmajor", "desc": "Relative major of the current key", "run": relmajor},
}
'''

# ---------------------------------------------------------------- registry
HELP = [
    ("Make", "/beat [genre] [key] [bpm]", "Full starter beat: chords, melody, 808, drums MIDI + matching sounds + arrangement"),
    ("Make", "/chords [mood] [key]", "New chord progression (dark, sad, drill, rnb, lofi, pop, epic, phonk)"),
    ("Make", "/melody", "Melody over the current chords"),
    ("Make", "/drums [genre]", "Drum pattern (trap, drill, boombap, lofi, house, afrobeats, rage)"),
    ("Make", "/808 [note]", "Tuned 808 one-shot, e.g. /808 F#1"),
    ("Make", "/kick /snare /clap /hat /ohat /perc /rim", "Drum one-shots, different every time"),
    ("Make", "/pluck /bell /keys /pad /lead /reese /sub [note]", "Melodic one-shots in your key"),
    ("Make", "/riser /impact /vinyl", "FX and texture"),
    ("Make", "/pack [key]", "Whole sample pack (2 of every sound) in your key"),
    ("Make", "/arp [up|down|bounce|random|stabs] [1/8|1/16]", "Arpeggio of the current chords (MIDI)"),
    ("Make", "/render", "Hear it: mix the current chords + melody + drums (+808) into a WAV preview"),
    ("Samples", "/samples scan <folder>", "Index a sample folder (once) - tags kicks, 808s, loops, keys, BPM"),
    ("Samples", "/samples find <words>", "Instant search, e.g. /samples find dark loop 140"),
    ("Samples", "/samples", "Library stats"),
    ("Samples", "/analyze <file.wav>", "Estimate BPM and key of a sample"),
    ("Ideas", "/idea [text]", "Random creative prompt, or save your own idea"),
    ("Ideas", "/ideas [search]", "Show your saved ideas"),
    ("Ideas", "/arrange [genre]", "Bar-by-bar song structure with timestamps"),
    ("Learn", "/fl <question>", "How to do something in FL Studio (offline; asks KaiYou if unsure)"),
    ("Learn", "/shortcuts", "FL Studio shortcuts"),
    ("Learn", "/mix", "Mixing checklist"),
    ("Learn", "/plugins-free", "Free plugins worth installing"),
    ("Learn", "/ask <question>", "Ask KaiYou, your personal AI"),
    ("Set", "/key <note> [minor|major]", "Set the key, e.g. /key F# minor"),
    ("Set", "/bpm <n>", "Set the tempo"),
    ("Set", "/genre <name>", "Set the genre"),
    ("Info", "/delay", "Delay & reverb times for the BPM"),
    ("Info", "/tune", "808 tuning + compatible keys"),
    ("Info", "/scale [name]", "Notes and chords of the current key"),
    ("App", "/open", "Open the exports folder"),
    ("App", "/plugins", "List / reload your plugin commands"),
    ("App", "/help", "This list"),
]


def help_text():
    lines, group = [], None
    for g, usage, desc in HELP:
        if g != group:
            lines.append(f"\n{g.upper()}")
            group = g
        lines.append(f"  {usage:<44} {desc}")
    if _plugins:
        lines.append("\nPLUGINS")
        for name, meta in sorted(_plugins.items()):
            lines.append(f"  {meta.get('usage', '/' + name):<44} {meta.get('desc', '')}")
    lines.append("\nTip: anything that isn't a /command goes to KaiYou (if running) or the FL help book.")
    return "\n".join(lines).strip()


def all_command_names():
    names = []
    for _, usage, _ in HELP:
        names += re.findall(r"/[\w-]+", usage)
    names += ["/" + n for n in _plugins]
    seen, out = set(), []
    for n in names:
        if n not in seen:
            seen.add(n)
            out.append(n)
    return out


def plugin_command(name):
    return _plugins.get(name)


def fl_answer(question):
    hits = fl_help.search(question)
    if not hits:
        return None
    best = hits[0]
    txt = f"{best[1].upper()}\n{best[2]}"
    if len(hits) > 1:
        txt += "\n\nRelated: " + " | ".join(h[1] for h in hits[1:])
    return txt, best[0]
