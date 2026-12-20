"""
Music commands inside KaiYou - a bridge to FL Companion (same engine, one shared settings file).

KaiYou finds the FL Companion folder next to its own folder ("FL Companion" or "fl-companion"),
or wherever env FLC_DIR points. Everything is generated locally; no internet needed.

Contract: COMMANDS dict + run(name, args) -> {"text", "needs_confirm", "confirm_cmd", ["llm_followup"]}
"""
import json
import os
import subprocess
import sys

_HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_CANDIDATES = [os.environ.get("FLC_DIR", ""), os.path.join(os.path.dirname(_HERE), "FL Companion"),
               os.path.join(os.path.dirname(_HERE), "fl-companion"), os.path.join(_HERE, "FL Companion")]
FLC_DIR = next((d for d in _CANDIDATES if d and os.path.exists(os.path.join(d, "music_engine.py"))), None)
SETTINGS = os.path.join(os.path.expanduser("~"), "Documents", "FL Companion", "settings.json")
EXPORT_DIR = os.path.join(os.path.expanduser("~"), "Documents", "FL Companion", "Exports")

COMMANDS = {
    "beat": {"usage": "/beat [genre] [key] [bpm]", "desc": "Full starter beat kit: MIDI + matching sounds + arrangement", "group": "Music"},
    "chords": {"usage": "/chords [mood] [key]", "desc": "Chord progression + MIDI (dark, sad, drill, rnb, lofi, pop, epic, phonk)", "group": "Music"},
    "melody": {"usage": "/melody [mood] [key]", "desc": "Chords + a melody that follows them (MIDI)", "group": "Music"},
    "drums": {"usage": "/drums [genre] [bpm]", "desc": "Drum pattern MIDI (trap, drill, boombap, lofi, house, afrobeats, rage)", "group": "Music"},
    "sound": {"usage": "/sound <808|kick|snare|clap|hat|ohat|perc|rim|pluck|bell|keys|pad|lead|reese|sub|riser|impact|vinyl> [note]",
              "desc": "Design a one-shot WAV (tuned to your key)", "group": "Music"},
    "pack": {"usage": "/pack [key]", "desc": "Make a whole sample pack in your key", "group": "Music"},
    "fl": {"usage": "/fl <question>", "desc": "How to do something in FL Studio", "group": "Music"},
    "arrange": {"usage": "/arrange [genre] [bpm]", "desc": "Bar-by-bar song structure with timestamps", "group": "Music"},
    "flcompanion": {"usage": "/flcompanion", "desc": "Open the FL Companion window", "group": "Music"},
}


def _load():
    if not FLC_DIR:
        raise RuntimeError("FL Companion folder not found next to KaiYou. Put the 'FL Companion' folder beside the "
                           "'KaiYou' folder, or set the FLC_DIR environment variable.")
    if FLC_DIR not in sys.path:
        sys.path.insert(0, FLC_DIR)
    import commands as flc  # FL Companion's commands module
    import music_engine as me
    return flc, me


def _state(me):
    st = {"key": "A", "bpm": 140, "genre": "Trap", "mood": "Dark / Trap"}
    try:
        with open(SETTINGS, encoding="utf-8") as f:
            st.update({k: v for k, v in json.load(f).items() if k in st})
    except Exception:
        pass
    st["export_dir"] = EXPORT_DIR
    return st


def _ok(text, follow=None):
    d = {"text": text, "needs_confirm": False, "confirm_cmd": None}
    if follow:
        d["llm_followup"] = follow
    return d


def run(name, args=""):
    try:
        if name in ("flcompanion", "studio"):  # keep the legacy direct module call
            if not FLC_DIR or not os.path.isfile(os.path.join(FLC_DIR, "companion.pyw")):
                return _ok("FL Companion is unavailable. Check the fl-companion folder or FLC_DIR.")
            folder = os.path.abspath(FLC_DIR)
            exe = sys.executable
            if sys.platform == "win32":
                windowed = os.path.join(os.path.dirname(exe), "pythonw.exe")
                if os.path.isfile(windowed):
                    exe = windowed
            subprocess.Popen([exe, os.path.join(folder, "companion.pyw")], cwd=folder,
                             creationflags=0x08000000 if sys.platform == "win32" else 0)
            return _ok("Opening FL Companion...")
        flc, me = _load()
        st = _state(me)
        p = flc.parse_common(args or "", st)
        if name == "beat":
            genre = p.get("genre", st["genre"])
            key = p.get("key", st["key"])
            bpm = p.get("bpm", me.GENRES[genre][0])
            folder, prog, plan = flc.build_beat(st, genre, key, bpm)
            return _ok(f"**Beat kit ready:** `{folder}`\n\n```\n{plan}\n```")
        if name in ("chords", "melody"):
            mood = p.get("mood", st["mood"])
            key = p.get("key", st["key"])
            bpm = p.get("bpm", st["bpm"])
            prog = me.build_progression(me.NOTES.index(key), mood)
            tag = flc._safe(f"{key} {' '.join(prog['names'])}")
            path = flc.write_export(os.path.join(EXPORT_DIR, f"Chords {tag}.mid"),
                                    me.progression_to_midi(prog, bpm).to_bytes())
            text = (f"**{'  '.join(prog['names'])}**  ({' - '.join(prog['romans'])}, {key} {prog['scale']})\n"
                    f"Saved `{path}`")
            if name == "melody":
                mel = me.generate_melody(me.NOTES.index(key), prog["scale"], prog["voicings"])
                mpath = flc.write_export(os.path.join(EXPORT_DIR, f"Melody {tag}.mid"),
                                         me.melody_to_midi(mel, bpm).to_bytes())
                text += f"\nMelody: {' '.join(me.note_name(n) for _, _, n in mel[:24])}\nSaved `{mpath}`"
            return _ok(text)
        if name == "drums":
            genre = p.get("genre", st["genre"])
            bpm = p.get("bpm", me.GENRES[genre][0])
            grid = me.drum_pattern(genre, 2, 0.6)
            path = flc.write_export(os.path.join(EXPORT_DIR, flc._safe(f"Drums {genre} {bpm}bpm.mid")),
                                    me.drums_to_midi(grid, bpm).to_bytes())
            rows = "\n".join(f"{r[:6]:<7}" + "".join("x" if v == 1 else (str(v) if v else ".") for v in grid[r][:16])
                             for r in me.DRUM_ROWS)
            return _ok(f"```\n{rows}\n```\n{genre} at {bpm} BPM. Saved `{path}`")
        if name == "sound":
            parts = (args or "").split(None, 1)
            if not parts or parts[0].lower() not in flc.SOUND_CMDS:
                return _ok("Usage: " + COMMANDS["sound"]["usage"])
            path, _ = flc.make_sound(st, flc.SOUND_CMDS[parts[0].lower()], parts[1] if len(parts) > 1 else "")
            return _ok(f"Made `{path}`")
        if name == "pack":
            folder = flc.build_pack(st, p.get("key", st["key"]), 2)
            return _ok(f"Sample pack ready: `{folder}`")
        if name == "arrange":
            import fl_help
            return _ok("```\n" + fl_help.arrangement(p.get("genre", st["genre"]), p.get("bpm", st["bpm"])) + "\n```")
        if name == "fl":
            if not args:
                return _ok("Usage: /fl <question>, e.g. /fl sidechain")
            ans = flc.fl_answer(args)
            if ans and ans[1] >= 3:
                return _ok(ans[0])
            base = ans[0] if ans else "Nothing in the built-in FL guide matched exactly."
            return _ok(base, follow=f"The user asked how to do this in FL Studio: '{args}'. Give clear, accurate "
                                    "step-by-step instructions for FL Studio 2024/2025. If unsure of a menu name, say so.")
        return _ok(f"Unknown music command /{name}")
    except Exception as e:
        return _ok(f"Music error: {e}")
