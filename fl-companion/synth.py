"""
Sound designer for FL Companion - makes real one-shot WAV samples in pure Python.
44.1 kHz / 16-bit mono, drag-and-drop ready for FL Studio.

Every call is randomized a little (seed) so /kick five times = five different kicks.
"""
import array
import math
import os
import random
import struct
import sys

SR = 44100
TWO_PI = 2 * math.pi

SOUND_TYPES = ["808", "Kick", "Snare", "Clap", "Closed Hat", "Open Hat", "Perc", "Rim",
               "Pluck", "Bell", "Keys", "Pad", "Reese Bass", "Sub Bass", "Lead", "Riser", "Impact", "Vinyl Noise"]
TONAL = {"808", "Pluck", "Bell", "Keys", "Pad", "Reese Bass", "Sub Bass", "Lead"}


def midi_to_hz(n):
    return 440.0 * 2 ** ((n - 69) / 12)


# ------------------------------------------------------------- helpers
def _buf(seconds):
    return array.array("f", bytes(4 * int(seconds * SR)))


def _softclip(x, drive):
    if drive <= 0:
        return x
    g = 1 + drive * 8
    return math.tanh(x * g) / math.tanh(g)


def _onepole_lp(buf, cutoff):
    a = 1 - math.exp(-TWO_PI * cutoff / SR)
    y = 0.0
    for i in range(len(buf)):
        y += a * (buf[i] - y)
        buf[i] = y


def _onepole_hp(buf, cutoff):
    a = 1 - math.exp(-TWO_PI * cutoff / SR)
    y = 0.0
    for i in range(len(buf)):
        y += a * (buf[i] - y)
        buf[i] = buf[i] - y


def _svf_lp_sweep(buf, cut_start, cut_end, res=0.3):
    """Resonant state-variable low-pass with exponential cutoff sweep."""
    n = len(buf)
    low = band = 0.0
    q = 1.0 - min(0.95, res)
    ratio = (cut_end / cut_start) ** (1 / max(1, n))
    cut = cut_start
    for i in range(n):
        f = 2 * math.sin(math.pi * min(cut, SR / 6) / SR)
        low += f * band
        high = buf[i] - low - q * band
        band += f * high
        buf[i] = low
        cut *= ratio


def _normalize(buf, peak=0.95):
    m = max((abs(x) for x in buf), default=0.0)
    if m > 0:
        g = peak / m
        for i in range(len(buf)):
            buf[i] *= g


def _fade_out(buf, ms=8):
    n = min(len(buf), int(SR * ms / 1000))
    L = len(buf)
    for i in range(n):
        buf[L - n + i] *= 1 - i / n


def _trim_silence(buf, thresh=0.0008):
    end = len(buf)
    while end > 1000 and abs(buf[end - 1]) < thresh:
        end -= 1
    return buf[:end]


def to_wav_bytes(buf):
    pcm = array.array("h", (int(max(-1.0, min(1.0, x)) * 32767) for x in buf))
    if sys.byteorder == "big":
        pcm.byteswap()
    data = pcm.tobytes()
    return (b"RIFF" + struct.pack("<I", 36 + len(data)) + b"WAVEfmt " +
            struct.pack("<IHHIIHH", 16, 1, 1, SR, SR * 2, 2, 16) + b"data" + struct.pack("<I", len(data)) + data)


def save_wav(buf, path):
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "wb") as f:
        f.write(to_wav_bytes(buf))
    return path


# ------------------------------------------------------------- drums
def kick(punch=0.6, decay=0.5, drive=0.3, tone=0.5, seed=None):
    r = random.Random(seed)
    length = 0.25 + decay * 0.6
    b = _buf(length)
    f_end = 42 + tone * 25 + r.uniform(-3, 3)
    f_start = 180 + punch * 200 + r.uniform(-20, 20)
    sweep = 25 + punch * 35
    amp_dec = 9 - decay * 6
    ph = 0.0
    for i in range(len(b)):
        t = i / SR
        f = f_end + (f_start - f_end) * math.exp(-t * sweep)
        ph += TWO_PI * f / SR
        v = math.sin(ph) * math.exp(-t * amp_dec)
        if i < 220:  # click
            v += (r.random() * 2 - 1) * (1 - i / 220) * 0.5 * punch
        b[i] = _softclip(v, drive)
    _normalize(b)
    _fade_out(b)
    return b


def eight08(note=33, length=1.6, punch=0.5, drive=0.35, glide_to=None, seed=None):
    """Classic 808: sine + pitch punch + saturation. note = MIDI (33 = A1)."""
    r = random.Random(seed)
    b = _buf(length)
    f0 = midi_to_hz(note) * (1 + r.uniform(-0.002, 0.002))
    f_glide = midi_to_hz(glide_to) if glide_to else None
    ph = 0.0
    n = len(b)
    rel = 1.6 / length
    for i in range(n):
        t = i / SR
        f = f0 * (1 + (1.6 + punch * 2) * math.exp(-t * 38))
        if f_glide and t > length * 0.45:
            k = min(1.0, (t - length * 0.45) / 0.08)
            f = f * (1 - k) + f_glide * k
        ph += TWO_PI * f / SR
        env = math.exp(-t * rel * 1.4) * min(1.0, i / 40)
        v = math.sin(ph) + 0.08 * math.sin(2 * ph)
        b[i] = _softclip(v * env, drive)
    _normalize(b)
    _fade_out(b, 30)
    return b


def snare(tone=0.5, decay=0.4, snappy=0.6, drive=0.2, seed=None):
    r = random.Random(seed)
    b = _buf(0.15 + decay * 0.45)
    noise = _buf(len(b) / SR)
    for i in range(len(noise)):
        noise[i] = r.random() * 2 - 1
    _onepole_hp(noise, 900 + tone * 1500)
    _onepole_lp(noise, 7000 + tone * 5000)
    f = 160 + tone * 90 + r.uniform(-10, 10)
    nd = 28 - decay * 18
    for i in range(len(b)):
        t = i / SR
        body = math.sin(TWO_PI * f * t * (1 + 0.5 * math.exp(-t * 60))) * math.exp(-t * 30)
        b[i] = _softclip(body * (1 - snappy * 0.5) + noise[i] * math.exp(-t * nd) * (0.5 + snappy), drive)
    _normalize(b)
    _fade_out(b)
    return b


def clap(spread=0.5, decay=0.4, tone=0.5, seed=None):
    r = random.Random(seed)
    b = _buf(0.12 + decay * 0.5)
    for i in range(len(b)):
        b[i] = r.random() * 2 - 1
    _onepole_hp(b, 800 + tone * 800)
    _onepole_lp(b, 3500 + tone * 4000)
    offsets = [0, int((0.008 + spread * 0.01) * SR), int((0.017 + spread * 0.02) * SR), int((0.026 + spread * 0.03) * SR)]
    tail_start = offsets[-1]
    td = 22 - decay * 14
    for i in range(len(b)):
        if i < tail_start:
            env = 0.0
            for o in offsets[:-1]:
                if i >= o:
                    env = max(env, math.exp(-(i - o) / SR * 140))
        else:
            env = math.exp(-(i - tail_start) / SR * td)
        b[i] *= env
    _normalize(b)
    _fade_out(b)
    return b


def hat(open_=False, decay=0.4, tone=0.5, seed=None):
    r = random.Random(seed)
    length = (0.25 + decay * 0.6) if open_ else (0.04 + decay * 0.12)
    b = _buf(length)
    # 808-style: 6 detuned square oscillators + noise
    freqs = [205.3, 304.4, 369.6, 522.7, 540.0, 800.0]
    mult = 1.0 + tone * 0.6 + r.uniform(-0.03, 0.03)
    phs = [r.random() for _ in freqs]
    incs = [f * mult / SR for f in freqs]
    dec = (6 - decay * 3) if open_ else (60 - decay * 35)
    for i in range(len(b)):
        s = 0.0
        for k in range(6):
            phs[k] += incs[k]
            s += 1.0 if (phs[k] % 1.0) < 0.5 else -1.0
        b[i] = (s / 6 * 0.6 + (r.random() * 2 - 1) * 0.5) * math.exp(-i / SR * dec)
    _onepole_hp(b, 6000 + tone * 2500)
    _onepole_hp(b, 5000)
    _normalize(b)
    _fade_out(b, 4)
    return b


def perc(tone=0.5, decay=0.3, seed=None):
    r = random.Random(seed)
    b = _buf(0.08 + decay * 0.3)
    f = 300 + tone * 900 + r.uniform(-50, 50)
    for i in range(len(b)):
        t = i / SR
        b[i] = (math.sin(TWO_PI * f * t * (1 + 0.3 * math.exp(-t * 80))) * 0.8 +
                math.sin(TWO_PI * f * 1.48 * t) * 0.3) * math.exp(-t * (40 - decay * 25))
    _normalize(b)
    _fade_out(b)
    return b


def rim(tone=0.5, seed=None):
    r = random.Random(seed)
    b = _buf(0.08)
    f = 1650 + tone * 600
    for i in range(len(b)):
        t = i / SR
        b[i] = (math.sin(TWO_PI * f * t) * 0.7 + math.sin(TWO_PI * 450 * t) * 0.5 +
                (r.random() * 2 - 1) * 0.3 * math.exp(-t * 300)) * math.exp(-t * 70)
    _onepole_hp(b, 300)
    _normalize(b)
    return b


# ------------------------------------------------------------- tonal
def pluck(note=60, decay=0.5, tone=0.5, seed=None):
    """Karplus-Strong plucked string."""
    r = random.Random(seed)
    length = 0.5 + decay * 1.8
    b = _buf(length)
    period = max(2, int(SR / midi_to_hz(note)))
    line = array.array("f", (r.random() * 2 - 1 for _ in range(period)))
    damp = 0.990 + decay * 0.0095
    bright = 0.3 + tone * 0.65
    idx = 0
    prev = 0.0
    for i in range(len(b)):
        cur = line[idx]
        nxt = line[(idx + 1) % period]
        avg = (cur * bright + nxt * (1 - bright) * 0.5 + prev * (1 - bright) * 0.5) * damp
        prev = cur
        line[idx] = avg
        b[i] = cur
        idx = (idx + 1) % period
    _onepole_hp(b, 40)
    _normalize(b)
    _fade_out(b, 20)
    return _trim_silence(b)


def bell(note=72, decay=0.6, tone=0.5, seed=None):
    """FM bell (ratio 3.5)."""
    r = random.Random(seed)
    length = 1.0 + decay * 3
    b = _buf(length)
    fc = midi_to_hz(note)
    ratio = 3.5 + r.choice([0, 0, 0.01, -0.01])
    idx0 = 2 + tone * 6
    dec = 3.5 - decay * 2.5
    for i in range(len(b)):
        t = i / SR
        env = math.exp(-t * dec) * min(1.0, i / 30)
        mod = math.sin(TWO_PI * fc * ratio * t) * idx0 * math.exp(-t * dec * 1.5)
        b[i] = math.sin(TWO_PI * fc * t + mod) * env
    _normalize(b)
    _fade_out(b, 30)
    return b


def keys(note=60, decay=0.5, tone=0.5, seed=None):
    """Electric-piano style: FM ratio 1 with a tine 'bark'."""
    length = 1.0 + decay * 2
    b = _buf(length)
    fc = midi_to_hz(note)
    dec = 2.6 - decay * 1.8
    for i in range(len(b)):
        t = i / SR
        mi = (0.6 + tone * 2.2) * math.exp(-t * 6)
        env = math.exp(-t * dec) * min(1.0, i / 60)
        b[i] = (math.sin(TWO_PI * fc * t + mi * math.sin(TWO_PI * fc * t)) +
                0.15 * math.sin(TWO_PI * fc * 14 * t) * math.exp(-t * 40)) * env
    _normalize(b)
    _fade_out(b, 30)
    return b


def _saw_voices(freqs, length, detune_cents=12, voices=3, seed=None):
    r = random.Random(seed)
    b = _buf(length)
    oscs = []
    for f in freqs:
        for v in range(voices):
            d = (v - (voices - 1) / 2) * detune_cents / max(1, voices - 1) * 2
            oscs.append([r.random(), f * 2 ** (d / 1200) / SR])
    norm = 1.0 / len(oscs)
    for i in range(len(b)):
        s = 0.0
        for o in oscs:
            o[0] += o[1]
            if o[0] >= 1.0:
                o[0] -= 1.0
            s += 2 * o[0] - 1
        b[i] = s * norm
    return b


def pad(note=57, chord=(0, 3, 7, 10), length=4.0, attack=0.5, tone=0.5, seed=None):
    freqs = [midi_to_hz(note + c) for c in chord]
    b = _saw_voices(freqs, length, 14, 3, seed)
    _svf_lp_sweep(b, 400 + tone * 600, 1200 + tone * 3000, 0.2)
    a = int(attack * 1.5 * SR) + 1
    rel = int(0.8 * SR)
    n = len(b)
    for i in range(n):
        env = min(1.0, i / a)
        if i > n - rel:
            env *= (n - i) / rel
        b[i] *= env
    _normalize(b, 0.85)
    return b


def reese(note=33, length=2.0, tone=0.5, drive=0.3, seed=None):
    f = midi_to_hz(note)
    b = _saw_voices([f], length, 28, 2, seed)
    sub = midi_to_hz(note)
    for i in range(len(b)):
        b[i] = _softclip(b[i] * 0.7 + 0.5 * math.sin(TWO_PI * sub * i / SR), drive)
    _svf_lp_sweep(b, 300 + tone * 900, 250 + tone * 700, 0.4)
    n = len(b)
    for i in range(min(200, n)):
        b[i] *= i / 200
    _normalize(b)
    _fade_out(b, 40)
    return b


def sub_bass(note=33, length=1.5, drive=0.1, seed=None):
    b = _buf(length)
    f = midi_to_hz(note)
    for i in range(len(b)):
        b[i] = _softclip(math.sin(TWO_PI * f * i / SR) * min(1.0, i / 100), drive)
    _normalize(b)
    _fade_out(b, 40)
    return b


def lead(note=72, length=1.2, tone=0.6, seed=None):
    f = midi_to_hz(note)
    b = _saw_voices([f, f * 2], length, 18, 3, seed)
    _svf_lp_sweep(b, 3000 + tone * 4000, 1200 + tone * 3000, 0.35)
    n = len(b)
    for i in range(n):
        t = i / SR
        vib = 1.0 + 0.004 * math.sin(TWO_PI * 5.5 * t) * min(1.0, t * 2)
        b[i] *= min(1.0, i / 300) * vib
    _normalize(b)
    _fade_out(b, 60)
    return b


def riser(length=4.0, tone=0.5, seed=None):
    r = random.Random(seed)
    b = _buf(length)
    n = len(b)
    ph = 0.0
    for i in range(n):
        k = i / n
        f = 200 * 2 ** (k * 3.5)
        ph += TWO_PI * f / SR
        b[i] = ((r.random() * 2 - 1) * 0.6 + math.sin(ph) * 0.3) * (k ** 1.8)
    _svf_lp_sweep(b, 300, 9000 + tone * 6000, 0.5)
    _normalize(b)
    _fade_out(b, 15)
    return b


def impact(decay=0.6, drive=0.3, seed=None):
    r = random.Random(seed)
    length = 1.5 + decay * 3
    b = _buf(length)
    ph = 0.0
    nlp = 0.0
    for i in range(len(b)):
        t = i / SR
        f = 35 + 120 * math.exp(-t * 12)
        ph += TWO_PI * f / SR
        nlp += 0.05 * ((r.random() * 2 - 1) - nlp)
        b[i] = _softclip(math.sin(ph) * math.exp(-t * (2.2 - decay * 1.5)) +
                         nlp * 3 * math.exp(-t * 4), drive)
    _normalize(b)
    _fade_out(b, 50)
    return b


def vinyl(length=4.0, amount=0.5, seed=None):
    r = random.Random(seed)
    b = _buf(length)
    lp = 0.0
    for i in range(len(b)):
        lp += 0.08 * ((r.random() * 2 - 1) - lp)
        v = lp * 0.25
        if r.random() < 0.00025 * (0.5 + amount):
            v += r.choice([-1, 1]) * r.uniform(0.4, 1.0)
        b[i] = v
    _onepole_hp(b, 200)
    _normalize(b, 0.5)
    return b


# ------------------------------------------------------------- dispatcher
def make(kind, note=None, decay=0.5, tone=0.5, drive=0.3, punch=0.5, seed=None):
    """Make one sound. note = MIDI number for tonal sounds. Returns float buffer."""
    k = kind.lower()
    if k == "808":
        return eight08(note or 33, 0.8 + decay * 2.2, punch, drive, seed=seed)
    if k == "kick":
        return kick(punch, decay, drive, tone, seed)
    if k == "snare":
        return snare(tone, decay, 0.4 + punch * 0.6, drive * 0.6, seed)
    if k == "clap":
        return clap(0.3 + punch * 0.5, decay, tone, seed)
    if k in ("closed hat", "hat", "hihat"):
        return hat(False, decay, tone, seed)
    if k in ("open hat", "ohat"):
        return hat(True, decay, tone, seed)
    if k == "perc":
        return perc(tone, decay, seed)
    if k == "rim":
        return rim(tone, seed)
    if k == "pluck":
        return pluck(note or 60, decay, tone, seed)
    if k == "bell":
        return bell(note or 72, decay, tone, seed)
    if k == "keys":
        return keys(note or 60, decay, tone, seed)
    if k == "pad":
        return pad(note or 57, (0, 3, 7, 10), 2.5 + decay * 3, 0.3 + punch * 0.4, tone, seed)
    if k in ("reese bass", "reese"):
        return reese(note or 33, 1.0 + decay * 2, tone, drive, seed)
    if k in ("sub bass", "sub"):
        return sub_bass(note or 33, 0.8 + decay * 1.5, drive * 0.4, seed)
    if k == "lead":
        return lead(note or 72, 0.6 + decay * 1.5, tone, seed)
    if k == "riser":
        return riser(2.0 + decay * 4, tone, seed)
    if k == "impact":
        return impact(decay, drive, seed)
    if k in ("vinyl noise", "vinyl"):
        return vinyl(2.0 + decay * 6, tone, seed)
    raise ValueError(f"Unknown sound type: {kind}")


DEFAULT_OCTAVE = {"808": 1, "Sub Bass": 1, "Reese Bass": 1, "Pad": 3, "Pluck": 4, "Keys": 4, "Bell": 5, "Lead": 5}
