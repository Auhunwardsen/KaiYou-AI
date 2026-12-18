"""
Beat audio renderer for FL Companion - turns a /beat kit into a listenable WAV preview (pure Python).

Mixes the kit's own drum one-shots on the drum grid, a real 808 per bass note (tuned, with length to the next hit),
keys chords and a pluck melody, then soft-limits the mix. 44.1 kHz / 16-bit mono.
Rendering ~8 bars takes a few seconds on one core; it runs on a background thread in the app.
"""
import array
import math

import synth

SR = synth.SR


def _place(mix, buf, start_s, gain=1.0):
    i0 = int(start_s * SR)
    if i0 >= len(mix):
        return
    n = min(len(buf), len(mix) - i0)
    for i in range(n):
        mix[i0 + i] += buf[i] * gain


def render_beat(prog, grid, bass_notes, melody, bpm, sounds, bars_per_chord=1, loops=2, progress=None):
    """
    prog: music_engine progression dict (voicings) · grid: drum grid {row: [steps]} · bass_notes: [(beat, len, midi)]
    melody: [(beat, len, midi)] · sounds: {"kick": buf, "snare": buf, "clap": buf, "hat": buf, "ohat": buf, "perc": buf}
    Returns a float buffer (call synth.save_wav).
    """
    spb = 60.0 / bpm
    beats = len(prog["voicings"]) * 4 * bars_per_chord
    total = beats * spb * loops + 1.5
    mix = array.array("f", bytes(4 * int(total * SR)))
    say = progress or (lambda m: None)

    # drums: one-shots on the 16th grid (rolls subdivide the step)
    say("Rendering drums...")
    rows = {"Kick": ("kick", 1.0), "Snare": ("snare", 0.8), "Clap": ("clap", 0.75), "Closed Hat": ("hat", 0.35),
            "Open Hat": ("ohat", 0.35), "Perc": ("perc", 0.4)}
    steps = len(grid["Kick"])
    step_s = spb / 4
    for loop in range(loops):
        off = loop * beats * spb
        for row, (key, g) in rows.items():
            buf = sounds.get(key)
            if not buf:
                continue
            for s in range(min(steps, beats * 4)):
                v = grid[row][s]
                if not v:
                    continue
                t = off + s * step_s
                if v == 1:
                    _place(mix, buf, t, g * (1.0 if s % 4 == 0 else 0.85))
                else:
                    for k in range(v):
                        _place(mix, buf[: int(step_s / v * SR)], t + k * step_s / v, g * (0.55 + 0.45 * k / max(1, v - 1)))
    # 808: synthesized per note so pitch and length follow the bassline
    say("Rendering 808...")
    cache = {}
    for loop in range(loops):
        off = loop * beats * spb
        for beat, length, note in bass_notes:
            key = (note, round(length, 2))
            if key not in cache:
                cache[key] = synth.eight08(note, max(0.2, min(2.0, length * spb + 0.05)), 0.5, 0.35, seed=1)
            _place(mix, cache[key], off + beat * spb, 0.7)
    # chords: soft electric keys, re-struck each bar
    say("Rendering chords...")
    ccache = {}
    for loop in range(loops):
        off = loop * beats * spb
        for ci, voicing in enumerate(prog["voicings"]):
            for b in range(bars_per_chord):
                t = off + (ci * bars_per_chord + b) * 4 * spb
                for n in voicing:
                    if n not in ccache:
                        k = synth.keys(n, 0.6, 0.35, seed=n)
                        ccache[n] = k[: int(4 * spb * SR)]
                    _place(mix, ccache[n], t, 0.16)
    # melody: plucks
    say("Rendering melody...")
    mcache = {}
    for loop in range(loops):
        off = loop * beats * spb
        for beat, length, note in melody:
            if note not in mcache:
                mcache[note] = synth.pluck(note, 0.45, 0.55, seed=note)
            _place(mix, mcache[note][: int(max(0.15, length * spb + 0.25) * SR)], off + beat * spb, 0.3)
    # level the mix by its RMS (about -14 LUFS for a typical beat), then a gentle soft limiter on the peaks only
    say("Mixing...")
    n = len(mix) or 1
    rms = math.sqrt(sum(x * x for x in mix) / n) or 1e-9
    g = 0.26 / rms
    for i in range(n):
        y = mix[i] * g
        a = abs(y)
        if a > 0.7:  # linear below -3 dBFS, smoothly curved above, never past 0.97
            y = math.copysign(0.7 + 0.27 * math.tanh((a - 0.7) / 0.27), y)
        mix[i] = y
    synth._fade_out(mix, 400)
    return mix
