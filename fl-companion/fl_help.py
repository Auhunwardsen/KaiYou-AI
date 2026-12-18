"""
Offline FL Studio know-how for FL Companion. /fl <question> searches this first;
if nothing matches well it asks KaiYou (your local AI) instead.
"""
import re

TOPICS = [
    ("Sidechain (kick ducks the 808/bass)", "sidechain duck pump compress kick 808 bass limiter",
     "1. Route the kick and the 808 to their own Mixer inserts (Channel settings > Mixer track).\n"
     "2. Select the KICK insert, then right-click the small arrow at the bottom of the 808 insert > 'Sidechain to this track'.\n"
     "3. On the 808 insert add Fruity Limiter > switch to COMP mode > set SIDECHAIN to the kick's insert number.\n"
     "4. Threshold down (around -20 dB), ratio 4:1+, fast attack, release 50-150 ms until it pumps right.\n"
     "Faster option: Kickstart / LFO Tool style volume ducking with Fruity Peak Controller or an automation clip."),
    ("808 glide / slide", "808 glide slide portamento porta legato bend",
     "1. Channel settings of the 808 > wrench tab (Misc functions) > Polyphony: enable MONO and PORTA.\n"
     "2. Set the SLIDE knob to taste (glide time).\n"
     "3. In the Piano Roll, overlap two notes slightly - the 808 glides between them.\n"
     "Alt: use slide notes (Piano Roll toolbar slide button) for per-note glides."),
    ("Tune an 808 / sample to the key", "tune 808 key root note pitch sample",
     "1. Find the 808's pitch: load it, look at the frequency in Wave Candy / Fruity Spectroman, or just play it against a piano.\n"
     "2. Channel settings > the keyboard at the bottom: right-click the matching key > 'Set root note'.\n"
     "3. Now the Piano Roll plays it in tune. Use /tools in Companion to see 808 frequencies for your key."),
    ("Hi-hat rolls", "hat hihat roll triplet 1/32 stutter",
     "Piano Roll: change the Snap (magnet icon) to 1/6 step or 1/3 step for triplet rolls, 1/4 step for 1/64s.\n"
     "Or draw a long note and use Tools > Chop to split it into a roll. Ramp velocity up across the roll.\n"
     "Quick way: Companion Drums tab, right-click a hat step to cycle 2/3/4 rolls, then Export MIDI."),
    ("Export stems / tracks", "export stems split tracks mixer wav render bounce",
     "File > Export > WAV file. In the render window check 'Split mixer tracks'.\n"
     "Every Mixer insert becomes its own WAV. Set 'Tail' to 'Leave remainder' so reverbs ring out."),
    ("Export a loop that loops cleanly", "loop export seamless wrap remainder",
     "File > Export > WAV, set Mode to Pattern (or select the loop range in the Playlist), and Tail: 'Wrap remainder'.\n"
     "Wrap folds the reverb tail back to the start so the loop is seamless."),
    ("Render to audio / consolidate", "consolidate render audio resample bounce freeze cpu",
     "Playlist: select the clip(s), right-click the clip menu > Consolidate this clip (or the Tools menu), or\n"
     "Mixer insert > Disk icon (arm) then File > Export with 'Split mixer tracks'.\n"
     "Rendering heavy synths to audio saves a lot of CPU."),
    ("Chop a sample", "chop sample slice slicex fruity slicer flip",
     "Option 1: Drag the sample into Slicex (Channel rack > + > Slicex). Slices map to keys - play them in the Piano Roll.\n"
     "Option 2: Fruity Slicer (simpler).\n"
     "Option 3: Put the audio in the Playlist and use the Slice tool (C) to cut, then rearrange."),
    ("Reverse a sample", "reverse sample backwards",
     "Channel settings (sampler) > Precomputed effects: check 'Reverse'. Or open in Edison and use the reverse tool."),
    ("Reverb and delay sends", "reverb delay send bus route return",
     "1. Put the reverb on an empty Mixer insert and set its WET to 100%.\n"
     "2. Select the source insert (e.g. the melody), left-click the small arrow at the bottom of the reverb insert to send to it.\n"
     "3. Turn the send knob on that arrow to set how much goes to the reverb. Use /tools for delay times."),
    ("Automation", "automation automate filter sweep knob",
     "Right-click any knob > 'Create automation clip'. The clip appears in the Playlist - drag points to shape it.\n"
     "Right-click a point to change curve type."),
    ("Record vocals", "record vocals microphone mic input arm",
     "1. Mixer: select an empty insert, choose your mic in the input dropdown (top-right of the Mixer).\n"
     "2. Arm the insert (record button at the bottom of the insert).\n"
     "3. Press the Record button on the transport, choose 'Audio', then Play.\n"
     "Use a buffer of about 128 samples for low latency while recording (Options > Audio settings)."),
    ("Autotune / pitch correction", "autotune tune vocals pitcher newtone pitch correct",
     "Real-time: Pitcher on the vocal insert - set the key, Speed high for the hard tuned sound.\n"
     "Manual: Newtone - drag the vocal in, correct notes by hand."),
    ("Humanize / randomize", "humanize randomize velocity groove swing",
     "Piano Roll > Tools > Randomize (Alt+R): randomize velocity and slight timing.\n"
     "Global swing: the SWING knob at the top of the Channel Rack."),
    ("Quantize", "quantize snap timing grid",
     "Piano Roll: select notes > Tools > Quick quantize (Ctrl+Q). Change the Snap (magnet) for the grid size."),
    ("Make a pattern unique", "unique pattern clone copy variation",
     "Playlist: click the clip's name > 'Make unique' to edit it without changing the other copies."),
    ("Gross Beat effects", "gross beat halftime half speed stutter tape stop",
     "Add Gross Beat to an insert, pick a preset (Half speed, Tape stop, Stutter).\n"
     "To switch presets per bar, automate the preset slot or use the mapping with the Piano Roll."),
    ("Make it louder (basic master)", "master mastering loud limiter maximus",
     "Master insert chain idea: Parametric EQ 2 (gentle cleanup) > Fruity Compressor (light glue) > Soundgoodizer or Maximus > Fruity Limiter (ceiling -0.3 dB).\n"
     "Aim for a clean mix first - gain staging solves most loudness problems."),
    ("Saturation / warmth", "saturation distortion warm grit drive",
     "Fruity Blood Overdrive, Fruity Fast Dist, Fruity Waveshaper or Soundgoodizer. On 808s: saturate, then EQ the fizz."),
    ("Stereo width", "stereo wide width pan spread",
     "Fruity Stereo Shaper or Fruity Stereo Enhancer. Keep kick/808/bass/lead vocal in mono, widen pads/hats/fx."),
    ("Fix CPU overload / crackles", "cpu crackle lag latency buffer underrun overload slow",
     "1. Options > Audio settings: use FL Studio ASIO, raise the buffer (512-1024 for mixing).\n"
     "2. Turn on 'Multithreaded generator processing' and 'Multithreaded mixer processing'.\n"
     "3. Tools > Macros > 'Switch smart disable for all plugins'.\n"
     "4. Render heavy synths to audio. 5. In KaiYou type /unload to free the GPU and /boost for a performance power plan."),
    ("Time signature / tempo changes", "time signature tempo change bpm automation",
     "Tempo: right-click the tempo display > automation, or Playlist > Time markers for signature changes."),
    ("Shortcuts", "shortcut hotkey keys keyboard",
     "Space play/stop - L switch pattern/song - F5 Playlist - F6 Channel Rack - F7 Piano Roll - F9 Mixer - F12 close windows\n"
     "Ctrl+S save - Ctrl+Shift+S save as - Ctrl+R export WAV - Ctrl+Z undo\n"
     "Piano Roll: Ctrl+B duplicate selection - Ctrl+Up/Down octave - Ctrl+Q quick quantize - Alt+R randomize\n"
     "Tools (Playlist/Piano Roll): P draw, B paint, D delete, T mute, C slice, E select, Z zoom"),
    ("Free plugins worth having", "free plugins vst synth effect download recommend",
     "Synths: Vital (wavetable, free tier), Surge XT (open-source), Dexed (open-source FM/DX7).\n"
     "Effects: Valhalla Supermassive (reverb/delay), Xfer OTT (multiband), TDR KaiYou (dynamic EQ), Kilohearts Essentials.\n"
     "Sampler instruments: Spitfire LABS, Decent Sampler.\n"
     "In FL: Options > Manage plugins > Find plugins after installing."),
    ("Arrangement structure", "arrange arrangement structure song layout hook verse intro",
     "Typical rap/trap: Intro 8 - Hook 16 - Verse 16 - Hook 16 - Verse 16 - Hook 16 - Outro 8.\n"
     "Make each section different: drop drums in the intro, add a counter-melody in the second hook, strip back for the bridge.\n"
     "Type /arrange in Companion for a bar-by-bar plan."),
]


def _tokens(s):
    return set(re.findall(r"[a-z0-9/]+", s.lower()))


def search(query, limit=3):
    q = _tokens(query)
    if not q:
        return []
    scored = []
    for title, kw, body in TOPICS:
        words = _tokens(title + " " + kw)
        score = len(q & words) * 2 + sum(1 for w in q for k in words if len(w) > 3 and (w in k or k in w))
        if score:
            scored.append((score, title, body))
    scored.sort(reverse=True)
    return scored[:limit]


ARRANGEMENTS = {
    "Trap": [("Intro", 8, "Melody only, filtered. Tag at bar 1."), ("Hook", 16, "Full drums + 808. Hat rolls every 4 bars."),
             ("Verse 1", 16, "Remove the main melody layer or the clap every other bar - leave room for vocals."),
             ("Hook", 16, "Same as hook 1 + an extra layer (counter-melody/choir)."),
             ("Verse 2", 16, "Switch the hi-hat pattern; 808 pattern variation."),
             ("Bridge", 8, "Drums out or half-time, reverse cymbal into the last hook."),
             ("Hook", 16, "Everything in."), ("Outro", 8, "Melody alone, fade or filter out.")],
    "Drill": [("Intro", 8, "Melody + sliding 808 teaser"), ("Hook", 16, "Full drill groove"), ("Verse", 16, "Sparser melody"),
              ("Hook", 16, "Full"), ("Verse", 16, "New percs, 808 pattern change"), ("Hook", 16, "Full"), ("Outro", 4, "Melody only")],
    "Boom Bap": [("Intro", 4, "Sample loop alone"), ("Verse", 16, "Drums + bass"), ("Hook", 8, "Add scratches / vocal chop"),
                 ("Verse", 16, "Variation"), ("Hook", 8, ""), ("Verse", 16, ""), ("Outro", 8, "Sample only")],
    "R&B": [("Intro", 4, "Keys/pad"), ("Verse", 16, "Soft drums"), ("Pre-hook", 8, "Build"), ("Hook", 16, "Full"),
            ("Verse", 16, ""), ("Pre-hook", 8, ""), ("Hook", 16, ""), ("Bridge", 8, "Key change or breakdown"), ("Hook", 16, ""), ("Outro", 8, "")],
    "House": [("Intro", 16, "Kick + hats, DJ friendly"), ("Build", 16, "Bass + percussion"), ("Breakdown", 16, "Pads/chords, no kick"),
              ("Drop", 32, "Full"), ("Break", 16, ""), ("Drop", 32, ""), ("Outro", 16, "DJ friendly")],
}


def arrangement(genre, bpm):
    key = genre if genre in ARRANGEMENTS else ("Trap" if genre in ("Rage", "Lo-fi", "Afrobeats") else "Trap")
    if genre == "Lo-fi":
        key = "Boom Bap"
    secs_per_bar = 240.0 / bpm
    lines, bar = [], 1
    for name, bars, tip in ARRANGEMENTS[key]:
        t = (bar - 1) * secs_per_bar
        lines.append(f"Bar {bar:>3}  {int(t // 60)}:{int(t % 60):02d}  {name:<10} {bars:>2} bars  {tip}")
        bar += bars
    total = (bar - 1) * secs_per_bar
    lines.append(f"\nTotal: {bar - 1} bars = {int(total // 60)}:{int(total % 60):02d} at {bpm} BPM")
    return "\n".join(lines)
