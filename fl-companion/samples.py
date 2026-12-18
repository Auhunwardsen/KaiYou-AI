"""
Sample library for FL Companion: index your sample folders once, then search instantly.
Index = one small JSON file. Tags come from folder + file names (kick, 808, loop, vocal...),
key and BPM are read from names like "Dark Loop Fm 140bpm.wav". /analyze estimates BPM (and key with numpy).
"""
import json
import math
import os
import re
import struct
import time
import wave

AUDIO_EXT = {".wav", ".aif", ".aiff", ".flac", ".mp3", ".ogg"}
TAGS = {
    "kick": ["kick", "kik", "bd"], "808": ["808"], "snare": ["snare", "snr"], "clap": ["clap"],
    "hat": ["hat", "hh", "hihat", "hi-hat"], "open hat": ["open hat", "openhat", "oh "], "perc": ["perc", "rim", "shaker", "tom"],
    "cymbal": ["crash", "cymbal", "ride"], "fx": ["fx", "riser", "impact", "sweep", "downlifter", "uplifter", "whoosh"],
    "vocal": ["vocal", "vox", "chant", "adlib", "ad-lib"], "loop": ["loop"], "melody": ["melody", "mel ", "lead", "pluck"],
    "bass": ["bass", "sub"], "pad": ["pad", "atmos", "ambient"], "piano": ["piano", "keys", "rhodes"], "guitar": ["guitar", "gtr"],
    "one-shot": ["one shot", "oneshot", "one-shot", "shot"],
}
MOOD_WORDS = ["dark", "sad", "happy", "hard", "chill", "lofi", "lo-fi", "trap", "drill", "rnb", "r&b", "soul", "jazz",
              "ambient", "evil", "emotional", "bounce", "rage", "phonk", "afro"]
KEY_RE = re.compile(r"(?<![A-Za-z])([A-G])(#|b|♯|♭)?\s?(maj|min|m|major|minor)?(?![A-Za-z])")
BPM_RE = re.compile(r"(\d{2,3})\s?bpm|bpm\s?(\d{2,3})", re.I)


def _index_path(data_dir):
    return os.path.join(data_dir, "sample_index.json")


def load_index(data_dir):
    try:
        with open(_index_path(data_dir), encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {"folders": [], "files": []}


def parse_name(path):
    low = path.lower().replace("_", " ").replace("-", " ")
    tags = [t for t, words in TAGS.items() if any(w in low for w in words)]
    moods = [w for w in MOOD_WORDS if w in low]
    name = os.path.splitext(os.path.basename(path))[0].replace("_", " ")
    bpm = None
    m = BPM_RE.search(name)
    if m:
        bpm = int(m.group(1) or m.group(2))
    key = None
    for km in KEY_RE.finditer(name):
        if km.group(3) or km.group(2):  # need an accidental or quality to avoid matching random capitals
            acc = {"♯": "#", "♭": "b"}.get(km.group(2) or "", km.group(2) or "")
            q = "m" if (km.group(3) or "").lower() in ("m", "min", "minor") else ""
            key = km.group(1) + acc + q
    return {"tags": tags, "moods": moods, "bpm": bpm, "key": key}


def scan(folder, data_dir, progress=None, time_budget=120):
    idx = load_index(data_dir)
    folder = os.path.abspath(folder)
    if folder not in idx["folders"]:
        idx["folders"].append(folder)
    known = {f["path"] for f in idx["files"]}
    added, t0 = 0, time.time()
    for root, dirs, files in os.walk(folder):
        dirs[:] = [d for d in dirs if not d.startswith(".")]
        for fn in files:
            if os.path.splitext(fn)[1].lower() not in AUDIO_EXT:
                continue
            p = os.path.join(root, fn)
            if p in known:
                continue
            rel = os.path.relpath(p, folder)
            info = parse_name(rel)
            try:
                info["size"] = os.path.getsize(p)
            except OSError:
                continue
            info["path"] = p
            idx["files"].append(info)
            added += 1
            if progress and added % 500 == 0:
                progress(f"Indexed {added} samples...")
        if time.time() - t0 > time_budget:
            break
    idx["files"] = [f for f in idx["files"] if os.path.exists(f["path"])]  # drop deleted files
    os.makedirs(data_dir, exist_ok=True)
    with open(_index_path(data_dir), "w", encoding="utf-8") as f:
        json.dump(idx, f)
    return added, len(idx["files"])


def search(query, data_dir, limit=25):
    idx = load_index(data_dir)
    words = [w for w in re.split(r"\s+", query.lower().strip()) if w]
    bpm = next((int(w.replace("bpm", "")) for w in words if w.replace("bpm", "").isdigit()), None)
    out = []
    for f in idx["files"]:
        hay = (f["path"].lower() + " " + " ".join(f["tags"]) + " " + (f.get("key") or "").lower())
        score = sum(2 if w in f["tags"] else 1 for w in words if not w.replace("bpm", "").isdigit() and w in hay)
        if bpm and f.get("bpm"):
            if abs(f["bpm"] - bpm) <= 3 or abs(f["bpm"] * 2 - bpm) <= 3 or abs(f["bpm"] - bpm * 2) <= 3:
                score += 2
            else:
                continue
        if score and score >= len([w for w in words if not w.replace("bpm", "").isdigit()]):
            out.append((score, f))
    out.sort(key=lambda x: (-x[0], x[1]["path"]))
    return [f for _, f in out[:limit]], len(idx["files"])


def stats(data_dir):
    idx = load_index(data_dir)
    counts = {}
    for f in idx["files"]:
        for t in f["tags"] or ["untagged"]:
            counts[t] = counts.get(t, 0) + 1
    return idx["folders"], len(idx["files"]), sorted(counts.items(), key=lambda x: -x[1])


# ---------------------------------------------------------------- BPM / key estimate
def _read_wav_mono(path, max_seconds=30, target_sr=11025):
    with wave.open(path, "rb") as w:
        sr, ch, sw, n = w.getframerate(), w.getnchannels(), w.getsampwidth(), w.getnframes()
        n = min(n, int(sr * max_seconds))
        raw = w.readframes(n)
    if sw == 2:
        vals = struct.unpack("<%dh" % (len(raw) // 2), raw)
        scale = 32768.0
    elif sw == 3:
        vals = [int.from_bytes(raw[i:i + 3], "little", signed=True) for i in range(0, len(raw), 3)]
        scale = 8388608.0
    elif sw == 4:
        vals = struct.unpack("<%di" % (len(raw) // 4), raw)
        scale = 2147483648.0
    else:
        vals = [b - 128 for b in raw]
        scale = 128.0
    mono = [sum(vals[i:i + ch]) / (ch * scale) for i in range(0, len(vals) - ch + 1, ch)]
    step = max(1, sr // target_sr)
    return mono[::step], sr / step


def estimate_bpm(path):
    x, sr = _read_wav_mono(path)
    hop = int(sr / 100)  # 100 frames/s energy envelope
    env = []
    for i in range(0, len(x) - hop, hop):
        env.append(math.sqrt(sum(v * v for v in x[i:i + hop]) / hop))
    if len(env) < 300:
        return None
    onset = [max(0.0, env[i] - env[i - 1]) for i in range(1, len(env))]
    mean = sum(onset) / len(onset)
    onset = [o - mean for o in onset]
    best, best_lag = -1e9, None
    for bpm in range(70, 181):
        lag = 6000.0 / bpm  # frames per beat at 100 fps
        score = 0.0
        for mult in (1, 2, 4):
            L = int(round(lag * mult))
            if L < len(onset):
                score += sum(onset[i] * onset[i + L] for i in range(0, len(onset) - L, 2)) / mult
        if score > best:
            best, best_lag = score, bpm
    return best_lag


KRUMHANSL_MAJ = [6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88]
KRUMHANSL_MIN = [6.33, 2.68, 3.52, 5.38, 2.60, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17]


def estimate_key(path):
    """Chroma + Krumhansl-Schmuckler key profiles. Needs numpy (skipped if missing)."""
    try:
        import numpy as np
    except ImportError:
        return None
    x, sr = _read_wav_mono(path, 45)
    x = np.asarray(x, dtype=np.float32)
    n = 8192
    if len(x) < n:
        return None
    chroma = np.zeros(12)
    freqs = np.fft.rfftfreq(n, 1 / sr)
    valid = (freqs > 55) & (freqs < 2000)
    pcs = (np.round(12 * np.log2(freqs[valid] / 440.0)) + 9).astype(int) % 12
    win = np.hanning(n)
    for i in range(0, len(x) - n, n // 2):
        mag = np.abs(np.fft.rfft(x[i:i + n] * win))[valid]
        np.add.at(chroma, pcs, mag)
    names = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
    best = None
    for r in range(12):
        for prof, q in ((KRUMHANSL_MAJ, ""), (KRUMHANSL_MIN, "m")):
            c = np.corrcoef(chroma, np.roll(prof, r))[0, 1]
            if best is None or c > best[0]:
                best = (c, names[r] + q)
    return best[1]
