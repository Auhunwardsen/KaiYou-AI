"""
Music engine for FL Companion - pure Python, no dependencies.
Chords, progressions, melodies, drum patterns and a tiny MIDI file writer.
Every exported .mid can be dragged straight into FL Studio's Playlist,
Channel Rack or Piano Roll.
"""
import random
import struct

NOTES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
FLAT_NAMES = {"C#": "Db", "D#": "Eb", "F#": "Gb", "G#": "Ab", "A#": "Bb"}

SCALES = {
    "Natural Minor": [0, 2, 3, 5, 7, 8, 10],
    "Major": [0, 2, 4, 5, 7, 9, 11],
    "Harmonic Minor": [0, 2, 3, 5, 7, 8, 11],
    "Melodic Minor": [0, 2, 3, 5, 7, 9, 11],
    "Dorian": [0, 2, 3, 5, 7, 9, 10],
    "Phrygian": [0, 1, 3, 5, 7, 8, 10],
    "Lydian": [0, 2, 4, 6, 7, 9, 11],
    "Mixolydian": [0, 2, 4, 5, 7, 9, 10],
    "Minor Pentatonic": [0, 3, 5, 7, 10],
    "Major Pentatonic": [0, 2, 4, 7, 9],
    "Blues": [0, 3, 5, 6, 7, 10],
}

# mood -> (scale, use 7th chords, list of progressions as 0-based scale degrees)
MOODS = {
    "Dark / Trap": ("Natural Minor", False, [[0, 5, 2, 6], [0, 3, 5, 4], [0, 5, 3, 4], [0, 0, 5, 6], [0, 6, 5, 6]]),
    "Sad / Emotional": ("Natural Minor", True, [[0, 5, 2, 6], [5, 6, 0, 0], [0, 3, 6, 2], [3, 0, 5, 6]]),
    "Drill": ("Harmonic Minor", False, [[0, 5, 4, 0], [0, 3, 4, 4], [0, 5, 0, 4], [0, 1, 4, 0]]),
    "R&B / Neo-Soul": ("Major", True, [[1, 4, 0, 0], [3, 2, 1, 0], [0, 5, 1, 4], [3, 4, 2, 5]]),
    "Lo-fi / Chill": ("Major", True, [[3, 2, 1, 0], [1, 4, 0, 5], [3, 4, 2, 5], [0, 2, 3, 3]]),
    "Pop / Happy": ("Major", False, [[0, 4, 5, 3], [0, 5, 3, 4], [3, 0, 4, 5], [5, 3, 0, 4]]),
    "Epic / Cinematic": ("Natural Minor", False, [[0, 5, 2, 6], [0, 6, 5, 6], [5, 3, 0, 6], [0, 2, 6, 5]]),
    "Phonk / Memphis": ("Phrygian", False, [[0, 1, 0, 6], [0, 0, 1, 6], [0, 5, 1, 0]]),
}

ROMAN = ["I", "II", "III", "IV", "V", "VI", "VII"]


def note_name(midi, flats=False):
    n = NOTES[midi % 12]
    if flats:
        n = FLAT_NAMES.get(n, n)
    return f"{n}{midi // 12 - 1}"


def note_freq(midi):
    return 440.0 * 2 ** ((midi - 69) / 12)


def scale_notes(root, scale):
    return [(root + i) % 12 for i in SCALES[scale]]


def chord_quality(intervals):
    """intervals: semitones from chord root, sorted (e.g. [0,4,7])."""
    s = tuple(intervals)
    table = {
        (0, 4, 7): "", (0, 3, 7): "m", (0, 3, 6): "dim", (0, 4, 8): "aug",
        (0, 4, 7, 11): "maj7", (0, 3, 7, 10): "m7", (0, 4, 7, 10): "7",
        (0, 3, 6, 10): "m7b5", (0, 3, 6, 9): "dim7", (0, 3, 7, 11): "mMaj7",
        (0, 4, 8, 11): "maj7#5",
    }
    return table.get(s, "?")


def diatonic_chord(root, scale, degree, sevenths=False):
    """Return (name, roman, pitch-classes-as-semitones-above-key) for a scale degree."""
    steps = SCALES[scale]
    if len(steps) != 7:
        raise ValueError("Chords need a 7-note scale")
    idx = [degree, degree + 2, degree + 4] + ([degree + 6] if sevenths else [])
    semis = []
    for i in idx:
        semis.append(steps[i % 7] + 12 * (i // 7))
    base = semis[0]
    intervals = [s - base for s in semis]
    q = chord_quality(intervals)
    chord_root = (root + base) % 12
    name = NOTES[chord_root] + q
    rn = ROMAN[degree]
    if q.startswith("m") and not q.startswith("maj"):
        rn = rn.lower()
    if q == "m7b5":
        return name, rn.lower() + "ø7", semis
    if "dim" in q:
        rn = rn.lower() + "°"
    if q in ("7", "m7", "mMaj7", "dim7"):
        rn += "7"
    elif q == "maj7":
        rn += "maj7"
    return name, rn, semis


def all_diatonic(root, scale, sevenths=False):
    if len(SCALES[scale]) != 7:
        return []
    return [diatonic_chord(root, scale, d, sevenths) for d in range(7)]


def _voice_lead(chords_semis, key_root, octave=4):
    """Pick inversions so each chord moves as little as possible. Returns lists of MIDI notes."""
    base = 12 * (octave + 1) + key_root
    out = []
    prev_center = None
    for semis in chords_semis:
        notes = [base + s for s in semis]
        candidates = []
        n = len(notes)
        for inv in range(n):
            v = sorted(notes[inv:] + [x + 12 for x in notes[:inv]])
            for shift in (-12, 0, 12):
                candidates.append([x + shift for x in v])
        if prev_center is None:
            choice = sorted(notes)
        else:
            choice = min(candidates, key=lambda v: abs(sum(v) / len(v) - prev_center))
        # keep in a playable range
        while min(choice) < 48:
            choice = [x + 12 for x in choice]
        while max(choice) > 84:
            choice = [x - 12 for x in choice]
        prev_center = sum(choice) / len(choice)
        out.append(choice)
    return out


def build_progression(key_root, mood, seed=None, sevenths=None, scale_override=None):
    scale, mood_7ths, progs = MOODS[mood]
    if scale_override and len(SCALES[scale_override]) == 7:
        scale = scale_override
    use7 = mood_7ths if sevenths is None else sevenths
    rng = random.Random(seed)
    degrees = rng.choice(progs)
    chords = [diatonic_chord(key_root, scale, d, use7) for d in degrees]
    voiced = _voice_lead([c[2] for c in chords], key_root)
    return {
        "scale": scale,
        "degrees": degrees,
        "names": [c[0] for c in chords],
        "romans": [c[1] for c in chords],
        "voicings": voiced,
        "bass": [12 * 3 + (key_root + c[2][0]) % 12 for c in chords],  # octave 2
    }


def generate_melody(key_root, scale, chord_voicings, bars_per_chord=1, density=0.6, seed=None):
    """Chord-aware melody. Returns list of (start_beat, length_beats, midi_note)."""
    rng = random.Random(seed)
    pcs = scale_notes(key_root, scale)
    pool = sorted(n for n in range(60, 85) if n % 12 in pcs)
    rhythms = [
        [0, 0.75, 1.5, 2, 3], [0, 0.5, 1, 2.5, 3, 3.5], [0, 1.5, 2, 2.75, 3.5],
        [0, 0.5, 1.5, 2, 2.5, 3.5], [0.5, 1, 2, 3, 3.25, 3.5],
    ]
    notes = []
    cur = rng.choice(pool[len(pool) // 3: 2 * len(pool) // 3])
    beat = 0.0
    for voicing in chord_voicings:
        chord_pcs = {n % 12 for n in voicing}
        for _ in range(bars_per_chord):
            rhythm = rng.choice(rhythms)
            for i, r in enumerate(rhythm):
                if i > 0 and rng.random() > density + 0.3:
                    continue
                strong = r in (0, 2)
                if strong:
                    targets = [n for n in pool if n % 12 in chord_pcs] or pool
                    cur = min(targets, key=lambda n: abs(n - cur) + rng.random() * 3)
                else:
                    idx = pool.index(min(pool, key=lambda n: abs(n - cur)))
                    step = rng.choice([-2, -1, -1, 1, 1, 2, 0])
                    idx = max(0, min(len(pool) - 1, idx + step))
                    cur = pool[idx]
                nxt = rhythm[i + 1] if i + 1 < len(rhythm) else 4
                length = max(0.25, min(nxt - r, 1.5) * rng.choice([0.9, 1.0, 0.5]))
                notes.append((beat + r, round(length, 3), cur))
            beat += 4
    return notes


# ---------------------------------------------------------------- drums
DRUM_ROWS = ["Kick", "Snare", "Clap", "Closed Hat", "Open Hat", "Perc"]
DRUM_MIDI = {"Kick": 36, "Snare": 38, "Clap": 39, "Closed Hat": 42, "Open Hat": 46, "Perc": 37}

GENRES = {
    # name: (suggested bpm, base pattern per row as 16-step strings; for hats digit = roll count)
    "Trap": (145, {
        "Kick":       "x......x..x.....",
        "Snare":      "................",
        "Clap":       "........x.......",
        "Closed Hat": "x.x.x.x.x.x.x.x.",
        "Open Hat":   "................",
        "Perc":       "................",
    }),
    "Drill": (142, {
        "Kick":       "x.........x.....",
        "Snare":      "........x....x..",
        "Clap":       "................",
        "Closed Hat": "x..x..x.x..x..x.",
        "Open Hat":   "................",
        "Perc":       "...x.......x....",
    }),
    "Boom Bap": (90, {
        "Kick":       "x......x..x.....",
        "Snare":      "....x.......x...",
        "Clap":       "................",
        "Closed Hat": "x.x.x.x.x.x.x.x.",
        "Open Hat":   "..............x.",
        "Perc":       "................",
    }),
    "Lo-fi": (82, {
        "Kick":       "x.....x...x.....",
        "Snare":      "....x.......x...",
        "Clap":       "................",
        "Closed Hat": "x.x.x.x.x.x.x.x.",
        "Open Hat":   "................",
        "Perc":       ".........x......",
    }),
    "House": (124, {
        "Kick":       "x...x...x...x...",
        "Snare":      "................",
        "Clap":       "....x.......x...",
        "Closed Hat": "x.x.x.x.x.x.x.x.",
        "Open Hat":   "..x...x...x...x.",
        "Perc":       "................",
    }),
    "Afrobeats": (105, {
        "Kick":       "x..x..x...x..x..",
        "Snare":      "...x......x..x..",
        "Clap":       "....x.......x...",
        "Closed Hat": "x.xxx.xxx.xxx.xx",
        "Open Hat":   "................",
        "Perc":       "..x..x....x..x..",
    }),
    "Rage": (160, {
        "Kick":       "x.....x.x.......",
        "Snare":      "........x.......",
        "Clap":       "........x.......",
        "Closed Hat": "x.x.x.x.x.x.x.x.",
        "Open Hat":   "................",
        "Perc":       "................",
    }),
}


def drum_pattern(genre, bars=2, variation=0.5, seed=None):
    """Return dict row -> list of ints (0 = off, 1 = hit, 2-4 = roll count) for bars*16 steps."""
    rng = random.Random(seed)
    _, base = GENRES[genre]
    grid = {}
    for row in DRUM_ROWS:
        steps = []
        for b in range(bars):
            for i, ch in enumerate(base[row]):
                v = 1 if ch == "x" else 0
                if row == "Kick" and v == 0 and i % 2 == 0 and rng.random() < 0.12 * variation:
                    v = 1
                if row == "Kick" and v == 1 and i != 0 and rng.random() < 0.15 * variation:
                    v = 0
                if row == "Closed Hat" and genre in ("Trap", "Drill", "Rage") and v == 1 and rng.random() < 0.28 * variation:
                    v = rng.choice([2, 3, 3, 4])
                if row == "Closed Hat" and genre in ("Trap", "Rage") and v == 0 and rng.random() < 0.15 * variation:
                    v = 1
                if row == "Open Hat" and v == 0 and i in (6, 14) and b == bars - 1 and rng.random() < 0.3 * variation:
                    v = 1
                if row == "Perc" and v == 0 and rng.random() < 0.06 * variation:
                    v = 1
                if row in ("Snare", "Clap") and b == bars - 1 and i in (14, 15) and rng.random() < 0.25 * variation:
                    v = 1  # pickup / fill
                steps.append(v)
        grid[row] = steps
    return grid


# ---------------------------------------------------------------- MIDI writer
def _vlq(n):
    out = [n & 0x7F]
    n >>= 7
    while n:
        out.append((n & 0x7F) | 0x80)
        n >>= 7
    return bytes(reversed(out))


class MidiFile:
    """Minimal type-0 MIDI writer. Beats are quarter notes."""

    def __init__(self, bpm=140, ppq=96, name="FL Companion"):
        self.bpm, self.ppq, self.name = bpm, ppq, name
        self.notes = []

    def add(self, start_beat, length_beats, pitch, velocity=100, channel=0):
        s = int(round(start_beat * self.ppq))
        d = max(1, int(round(length_beats * self.ppq)))
        self.notes.append((s, d, max(0, min(127, int(pitch))), max(1, min(127, int(velocity))), channel))

    def to_bytes(self):
        ev = []
        tempo = int(60_000_000 / self.bpm)
        name = self.name.encode("ascii", "ignore")[:60]
        ev.append((0, 0, b"\xff\x03" + _vlq(len(name)) + name))
        ev.append((0, 0, b"\xff\x51\x03" + tempo.to_bytes(3, "big")))
        ev.append((0, 0, b"\xff\x58\x04\x04\x02\x18\x08"))
        for s, d, p, v, c in self.notes:
            ev.append((s, 2, bytes([0x90 | c, p, v])))
            ev.append((s + d, 1, bytes([0x80 | c, p, 0])))
        ev.sort(key=lambda e: (e[0], e[1]))
        track, last = bytearray(), 0
        for t, _, data in ev:
            track += _vlq(t - last) + data
            last = t
        track += b"\x00\xff\x2f\x00"
        return b"MThd" + struct.pack(">IHHH", 6, 0, 1, self.ppq) + b"MTrk" + struct.pack(">I", len(track)) + bytes(track)

    def save(self, path):
        with open(path, "wb") as f:
            f.write(self.to_bytes())
        return path


def progression_to_midi(prog, bpm, bars_per_chord=1, with_bass=True, rhythm="Sustain"):
    m = MidiFile(bpm, name="Chords")
    beat = 0.0
    for voicing, bass in zip(prog["voicings"], prog["bass"]):
        length = 4.0 * bars_per_chord
        if rhythm == "Sustain":
            hits = [(0, length)]
        elif rhythm == "Stabs":
            hits = [(i * 1.0, 0.4) for i in range(int(length))]
        else:  # Syncopated
            pat = [(0, 1.25), (1.5, 0.75), (2.5, 1.0), (3.5, 0.5)]
            hits = [(b * 4 + s, l) for b in range(bars_per_chord) for s, l in pat]
        for st, ln in hits:
            for n in voicing:
                m.add(beat + st, ln, n, 90)
        if with_bass:
            m.add(beat, length, bass, 100)
        beat += length
    return m


def melody_to_midi(notes, bpm):
    m = MidiFile(bpm, name="Melody")
    for s, l, n in notes:
        m.add(s, l, n, 96)
    return m


def drums_to_midi(grid, bpm, swing=0.0):
    m = MidiFile(bpm, name="Drums")
    step = 0.25
    for row, steps in grid.items():
        pitch = DRUM_MIDI[row]
        for i, v in enumerate(steps):
            if not v:
                continue
            start = i * step
            if swing and i % 2 == 1:
                start += step * swing * 0.5
            if v == 1:
                vel = 110 if i % 4 == 0 else 92
                m.add(start, step * 0.9, pitch, vel, 9)
            else:
                sub = step / v
                for k in range(v):
                    m.add(start + k * sub, sub * 0.9, pitch, 70 + int(30 * k / max(1, v - 1)), 9)
    return m


# ---------------------------------------------------------------- tools
def delay_times(bpm):
    q = 60000.0 / bpm
    rows = []
    for label, mult in [("1/1", 4), ("1/2", 2), ("1/4", 1), ("1/8", 0.5), ("1/16", 0.25), ("1/32", 0.125)]:
        rows.append((label, q * mult, q * mult * 1.5, q * mult * 2 / 3))
    return rows  # (note, straight ms, dotted ms, triplet ms)


def camelot(root, minor):
    major_keys = ["B", "F#", "C#", "G#", "D#", "A#", "F", "C", "G", "D", "A", "E"]
    minor_keys = ["G#", "D#", "A#", "F", "C", "G", "D", "A", "E", "B", "F#", "C#"]
    name = NOTES[root]
    if minor:
        return f"{minor_keys.index(name) + 1}A"
    return f"{major_keys.index(name) + 1}B"


def relative_key(root, minor):
    return ((root + 3) % 12, False) if minor else ((root - 3) % 12, True)


def tuning_808(root):
    """808 root notes in the octaves producers actually use."""
    out = []
    for octave in (0, 1, 2):
        midi = 12 * (octave + 1) + root
        out.append((note_name(midi), round(note_freq(midi), 2)))
    return out


CREATIVE_PROMPTS = [
    "Reverse your main melody, then layer it quietly under the original.",
    "Mute your drums for the first 8 bars and let the melody breathe.",
    "Pitch your melody sample down 12 semitones and slow it with Fruity Granulizer.",
    "Make the hook drop out on the last bar before the chorus - silence hits hard.",
    "Add a counter-melody that only plays on the off-beats.",
    "Run your chords through Gross Beat with a half-speed preset for the bridge.",
    "Use only 3 sounds for the next 16 bars. Limits = creativity.",
    "Slide your 808 into the next note on the last 1/8 of every 2nd bar.",
    "Resample your whole loop to audio, chop it in Slicex, rearrange the slices.",
    "Change the key for the bridge - try the relative major/minor.",
    "Add a vinyl crackle or room-tone layer at -30 dB for texture.",
    "Sidechain the pad to the kick with Fruity Limiter so the groove pumps.",
    "Copy the melody to a new channel, put it an octave up with a pluck sound at 40% volume.",
    "Try a triplet hi-hat pattern for one bar every 4 bars.",
    "Automate a low-pass filter opening over the 8-bar intro.",
    "Bounce the beat to audio and listen on your phone speaker - fix what you hear.",
]

MIX_CHECKLIST = [
    "Gain stage: every channel peaking around -6 dB before effects",
    "Kick and 808 not clashing (sidechain or EQ carve)",
    "High-pass everything that isn't kick/808/bass (around 100-150 Hz)",
    "Cut muddy 200-500 Hz on pads and melodies",
    "Vocals/lead sit on top - check in mono",
    "Panning: hats/percs spread, kick/808/snare/vocal centered",
    "Reverb and delay on sends, not inserts",
    "Master: headroom of about -6 dB before mastering",
    "Reference against a song you like at the same loudness",
    "Take a break, then listen on headphones, car and phone",
]


# ---------------------------------------------------------------- arpeggiator
ARP_MODES = ["Up", "Down", "Bounce", "Random", "Chord stabs"]


def arpeggiate(voicings, bpm, mode="Up", rate=0.25, bars_per_chord=1, octaves=1, seed=None):
    """Turn chord voicings into an arpeggio. rate in beats (0.25 = 1/16, 0.5 = 1/8)."""
    rng = random.Random(seed)
    m = MidiFile(bpm, name="Arp")
    beat = 0.0
    for v in voicings:
        notes = sorted(v) + [n + 12 * o for o in range(1, octaves) for n in sorted(v)]
        if mode == "Down":
            seq = list(reversed(notes))
        elif mode == "Bounce":
            seq = notes + list(reversed(notes[1:-1]))
        else:
            seq = notes
        steps = int(4 * bars_per_chord / rate)
        for i in range(steps):
            t = beat + i * rate
            if mode == "Chord stabs":
                if i % 2 == 0:
                    for n in notes:
                        m.add(t, rate * 0.8, n, 85)
                continue
            n = rng.choice(notes) if mode == "Random" else seq[i % len(seq)]
            vel = 100 if i % 4 == 0 else 78
            m.add(t, rate * 0.9, n, vel)
        beat += 4 * bars_per_chord
    return m
