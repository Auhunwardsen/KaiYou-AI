"""
KaiYou Labs - extra tools for a producer / engineering student.

Music:  /typebeat /cover /master /loudness /release /splitsheet /delaytime /flpbackup
Games:  /game   (scaffolds a ready-to-run Godot 4 project)
PC:     /dns /shadercache /speedtest
Study:  /units /cite /focus

Rules this module follows (same as the rest of KaiYou):
  * Standard library only for required paths. Pillow / numpy / ffmpeg are optional and degrade gracefully.
  * Never overwrites your files. Outputs go next to the source with a new name, or to ~/KaiYou/exports.
  * Anything that changes the PC (DNS servers, moving shader caches) previews first, only acts on "yes",
    and is recorded in the change journal so /revert puts it back.
  * Network only when you run a command that needs it (/cite, /speedtest, /dns bench). Nothing in the background.

Contract: COMMANDS dict + run(name, args) -> {"text","needs_confirm","confirm_cmd",["llm_followup"]}; on_idle(ctx).
"""
import json
import math
import os
import random
import re
import shutil
import socket
import statistics
import struct
import subprocess
import sys
import threading
import time
import urllib.parse
import urllib.request
import zlib
from datetime import date, datetime, timedelta

from kaiyou.replies import reply as _r

IS_WIN = sys.platform == "win32"
NO_WINDOW = 0x08000000 if IS_WIN else 0
UA = "KaiYou/1.0 (local personal assistant)"

COMMANDS = {
    "typebeat": {"usage": "/typebeat <artist> [x <artist>] [bpm] [key] [drill|trap|...] [prod=YourName]",
                 "desc": "YouTube type-beat upload kit: titles, description, 500-char tags, hashtags, beat name", "group": "Music"},
    "cover": {"usage": "/cover <title> [by <artist>] [dark|neon|minimal|grain] [seed=N]",
              "desc": "Original 3000x3000 cover art (+ JPG + YouTube thumbnail)", "group": "Music"},
    "master": {"usage": "/master <file.wav> [-14]",
               "desc": "Quick reference master (clean low end, glue, loudness to target, -1 dBTP) - never overwrites", "group": "Music"},
    "loudness": {"usage": "/loudness <file> [reference file]",
                 "desc": "Measure LUFS / true peak / LRA, or compare your mix to a reference", "group": "Music"},
    "release": {"usage": "/release [title]", "desc": "Release checklist + metadata sheet (cover, WAV, ISRC/UPC, splits, pitching)",
                "group": "Music"},
    "splitsheet": {"usage": "/splitsheet \"<title>\" <name:percent[:role]>...  (names: use _ for spaces)",
                   "desc": "Split sheet with signature lines (percentages must total 100)", "group": "Music"},
    "delaytime": {"usage": "/delaytime <bpm>", "desc": "Delay/reverb/LFO times in ms and Hz for every note value at a BPM",
                  "group": "Music"},
    "flpbackup": {"usage": "/flpbackup [list] [<projects folder>] [keep=N]",
                  "desc": "Versioned zip backup of all your FL Studio .flp projects (read-only on your files)", "group": "Music"},
    "game": {"usage": "/game new <2d-platformer|top-down|3d-starter> <name> | /game list | /game open <name>",
             "desc": "Make a ready-to-play Godot 4 game project (F5 to play)", "group": "Games"},
    "dns": {"usage": "/dns [bench] | /dns set <cloudflare|google|quad9> [yes] | /dns reset [yes]",
            "desc": "Benchmark DNS servers; switch to the fastest (undoable)", "group": "PC"},
    "shadercache": {"usage": "/shadercache [clear [yes]]",
                    "desc": "GPU shader cache sizes; clear them to fix stutter after driver updates (undoable)", "group": "PC"},
    "speedtest": {"usage": "/speedtest [history]", "desc": "Internet speed: download, upload, latency (~35 MB of data)",
                  "group": "PC"},
    "units": {"usage": "/units <value> <unit> to <unit>   e.g. /units 30 psi to kPa",
              "desc": "Engineering unit converter (SI prefixes, temperature, torque, data...)", "group": "Study"},
    "cite": {"usage": "/cite <doi|url> | /cite list", "desc": "APA 7 + IEEE citations from a DOI or web page", "group": "Study"},
    "focus": {"usage": "/focus [25|50] [music|study|...] | /focus stop | /focus stats",
              "desc": "Focus sessions with stats and streaks (use /timer 25m alongside)", "group": "Study"},
}


# ================================================================== helpers
def _home():
    try:
        from kaiyou import config
        return config.home()
    except Exception:
        return os.environ.get("KAIYOU_HOME") or os.path.join(os.path.expanduser("~"), "KaiYou")


def _dir(*parts):
    d = os.path.join(_home(), *parts)
    os.makedirs(d, exist_ok=True)
    return d


def _confirm(text, cmd):
    return {"text": text, "needs_confirm": True, "confirm_cmd": cmd}


def _yes(args):
    """('rest of args', True) if the args end with the word yes."""
    a = (args or "").strip()
    if re.search(r"(^|\s)yes$", a, re.I):
        return a[:-3].strip(), True
    return a, False


def _jload(name, default):
    try:
        with open(os.path.join(_home(), "data", name), encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return default


def _jsave(name, obj):
    d = _dir("data")
    tmp = os.path.join(d, name + ".tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, indent=1)
    os.replace(tmp, os.path.join(d, name))


def _slug(s, n=48):
    s = re.sub(r"[^\w\- ]+", "", s or "", flags=re.U).strip().replace(" ", "_")
    return (s[:n] or "untitled")


def _unique(path):
    """Never overwrite: path, path_2, path_3..."""
    if not os.path.exists(path):
        return path
    base, ext = os.path.splitext(path)
    i = 2
    while os.path.exists(f"{base}_{i}{ext}"):
        i += 1
    return f"{base}_{i}{ext}"


def _human(n):
    n = float(n)
    for u in ("B", "KB", "MB", "GB", "TB"):
        if abs(n) < 1024 or u == "TB":
            return f"{n:.0f} {u}" if u == "B" else f"{n:.1f} {u}"
        n /= 1024


def _split_paths(args):
    """Paths from args: quoted strings, else greedy longest-existing-path matching (handles spaces)."""
    s = (args or "").strip()
    if not s:
        return []
    if '"' in s or "'" in s:
        return [a or b or c for a, b, c in re.findall(r'"([^"]+)"|\'([^\']+)\'|(\S+)', s)]
    toks, out, i = s.split(), [], 0
    while i < len(toks):
        for j in range(len(toks), i, -1):
            cand = " ".join(toks[i:j])
            if os.path.exists(os.path.expanduser(cand)):
                out.append(cand)
                i = j
                break
        else:
            out.append(toks[i])
            i += 1
    return out


def _open_folder(path):
    # Background self-repair and test subprocesses can write previews but
    # must never send the temporary directory to the desktop shell.
    if os.environ.get("KAIYOU_HEADLESS_TESTS") == "1" or os.environ.get("KAIYOU_TEST_SESSION") == "1":
        return False
    try:
        if IS_WIN:
            os.startfile(path)  # noqa
            return True
    except Exception:
        pass
    return False


# ================================================================== /typebeat
NAME_ADJ = ["Cold", "Frozen", "Dark", "Hollow", "Silent", "Toxic", "Midnight", "Phantom", "Crimson", "Ghost", "Grim",
            "Black", "Wicked", "Broken", "Lost", "Heavy", "Sinister", "Lonely", "Faded", "Bitter", "Haunted", "Numb",
            "Shadow", "Venom", "Iced", "Smoked", "Late", "Empty", "Restless", "Violet", "Static", "Burning", "Silver",
            "Neon", "Cursed", "Endless", "Velvet", "Hidden", "Fallen", "Savage"]
NAME_NOUN = ["Nights", "Smoke", "Trenches", "Ice", "Diamonds", "Shadows", "Pressure", "Demons", "Rain", "Sirens",
             "Streets", "Winter", "Ashes", "Visions", "Echoes", "Hearts", "Thoughts", "Opps", "Tunnels", "Mirrors",
             "Angels", "Wolves", "Dreams", "Secrets", "Lights", "Waves", "Souls", "Glass", "Fog", "Season", "Blocks",
             "Ghosts", "Roses", "Chains", "Memories", "Moonlight", "Paranoia", "Bloodline", "Skyline", "Habits"]
NAME_SOLO = ["Sirens", "Antidote", "Blackout", "Overdrive", "Vendetta", "Paranoia", "Nightshift", "Afterlife",
             "Frostbite", "Eclipse", "Hysteria", "Gravity", "Lockdown", "Mirage", "Monsoon", "Purgatory", "Static",
             "Tundra", "Undertow", "Voltage", "Wraith", "Zero", "Insomnia", "Obsidian", "Phantom", "Relapse"]
STYLES = {"trap": "Trap", "drill": "Drill", "dark": "Dark Trap", "melodic": "Melodic Trap", "rage": "Rage",
          "plugg": "Plugg", "pluggnb": "PluggnB", "rnb": "R&B", "detroit": "Detroit", "jersey": "Jersey Club",
          "ukdrill": "UK Drill", "nydrill": "NY Drill", "boombap": "Boom Bap", "lofi": "Lofi", "sample": "Sample",
          "emo": "Emo Trap", "phonk": "Phonk", "hard": "Hard Trap", "sad": "Sad Trap"}
_KEY_RE = re.compile(r"([A-Ga-g])(#|b|♯|♭)?(m|min|minor|maj|major)?$")


def beat_name(rnd=None):
    rnd = rnd or random.Random()
    if rnd.random() < 0.3:
        return rnd.choice(NAME_SOLO)
    return f"{rnd.choice(NAME_ADJ)} {rnd.choice(NAME_NOUN)}"


def _norm_key(note, acc, q):
    acc = {"♯": "#", "♭": "b"}.get(acc or "", acc or "")
    minor = (q or "").lower() in ("m", "min", "minor")
    return note.upper() + acc + ("m" if minor else "")


def parse_typebeat(args):
    toks = (args or "").split()
    bpm = key = style = prod = None
    rest = []
    for t in toks:
        if t.lower().startswith("prod="):
            prod = t[5:].replace("_", " ")
        else:
            rest.append(t)
    toks = rest
    while len(toks) > 1:
        t, tl = toks[-1], toks[-1].lower()
        m = re.fullmatch(r"(\d{2,3})(bpm)?", tl)
        if m and bpm is None and 50 <= int(m.group(1)) <= 220:
            bpm = int(m.group(1)); toks.pop(); continue
        if tl == "bpm":
            toks.pop(); continue
        if tl in ("minor", "min", "major", "maj") and key is None and len(toks) > 2:
            m2 = _KEY_RE.fullmatch(toks[-2])
            if m2 and not m2.group(3):
                key = _norm_key(m2.group(1), m2.group(2), tl); toks.pop(); toks.pop(); continue
        m3 = _KEY_RE.fullmatch(t)
        if m3 and key is None and (m3.group(2) or m3.group(3)):   # a bare letter could be part of a name (Cardi B)
            key = _norm_key(*m3.groups()); toks.pop(); continue
        if tl.replace(" ", "") in STYLES and style is None:
            style = STYLES[tl]; toks.pop(); continue
        break
    raw = " ".join(toks)
    artists = [a.strip() for a in re.split(r"\s+(?:x|X|vs\.?)\s+|\s*[&,+/]\s*", raw) if a.strip()]
    artists = [a.title() if a.islower() else a for a in artists]
    return {"artists": artists[:3], "bpm": bpm, "key": key, "style": style or "Trap", "prod": prod}


def tag_chars(tags):
    """Characters the tags use in YouTube Studio's 500-char box: multi-word tags count their quotes, plus commas."""
    if not tags:
        return 0
    return sum(len(t) + (2 if " " in t else 0) for t in tags) + (len(tags) - 1)


def build_tags(artists, style, bpm=None, key=None, prod=None, year=None, limit=500, max_tags=30):
    year = year or datetime.now().year
    st = style.lower()
    cands = []
    joined = " x ".join(a.lower() for a in artists)
    if len(artists) > 1:
        cands.append(f"{joined} type beat")
    for a in artists:                      # the searches that matter most come first
        a = a.lower()
        cands += [f"{a} type beat", f"free {a} type beat", f"{a} type beat {year}"]
    short = [f"{st} beat", f"{st} type beat", "type beat", "free type beat", f"type beat {year}", "free beat",
             "rap beat", "beats", "instrumental", "dark beat", "hard beat", f"{st} instrumental", "free beats",
             "rap instrumental", "hip hop beat", f"hard {st} beat", f"dark {st} beat", f"free {st} type beat",
             f"{st} {year}", "type beats", "beat 2026".replace("2026", str(year))]
    if bpm:
        short.append(f"{bpm} bpm")
    if key:
        short.append(f"{key} beat")
    if prod:
        short.append(f"prod {prod.lower()}")
    cands += short
    for a in artists:
        a = a.lower()
        cands += [f"{a} instrumental", f"{a} beat", f"{a} {st} type beat"]
    if len(artists) > 1:
        cands.append(f"free {joined} type beat")
    cands += ["hip hop instrumental", "free for profit beat", "beat with hook space"]
    out, seen = [], set()
    for t in cands:
        t = re.sub(r"\s+", " ", t).strip()
        if t in seen or len(t) > 100:
            continue
        if tag_chars(out + [t]) > limit:
            continue
        out.append(t)
        seen.add(t)
        if len(out) >= max_tags:
            break
    return out


def typebeat(args, rnd=None):
    p = parse_typebeat(args)
    if not p["artists"]:
        return _r("Usage: `/typebeat Lil Durk x Future 140 C#m drill prod=YourName`\n"
                  "Gives you 5 titles, a description, 30 tags under YouTube's 500-character limit, 3 hashtags and a beat name.")
    rnd = rnd or random.Random()
    name = beat_name(rnd)
    year = datetime.now().year
    arts = " x ".join(p["artists"])
    style = p["style"]
    prod = p["prod"] or "YourName"
    bk = " | ".join(x for x in [f"{p['bpm']} BPM" if p["bpm"] else "", p["key"] or ""] if x)
    titles = [
        f'[FREE] {arts} Type Beat - "{name}"',
        f'{arts} Type Beat {year} - "{name}" | {style} Beat',
        f'(FREE) {arts} Type Beat "{name}" (prod. {prod})',
        f'[FREE] {p["artists"][0]} Type Beat {year} - "{name}" [{style} Instrumental]',
        f'{arts} Type Beat - "{name}"' + (f" | {bk}" if bk else f" | Free {style} Beat"),
    ]
    titles = [t if len(t) <= 100 else t[:97] + "..." for t in titles]
    tags = build_tags(p["artists"], style, p["bpm"], p["key"], p["prod"], year)
    hashtags = ["#" + re.sub(r"\W", "", p["artists"][0]) + "TypeBeat", "#TypeBeat", "#" + re.sub(r"\W", "", style) + "Beat"]
    desc = "\n".join([
        f'"{name}" - {arts} Type Beat (prod. {prod})',
        "",
        "Purchase / lease (instant delivery): [your BeatStars / Airbit link]",
        f"FREE for non-profit use only - credit (prod. {prod}) in your title. Buy a lease to release on streaming.",
        "",
        f"BPM: {p['bpm'] or '___'}  |  Key: {p['key'] or '___'}",
        "",
        f"Produced by {prod}",
        "Contact / customs: [your email]",
        "Instagram: [@yourhandle]",
        "",
        "Subscribe + turn on notifications for new beats.",
        "",
        " ".join(hashtags),
    ])
    nchars = tag_chars(tags)
    text = [f"## Type beat kit - \"{name}\"", f"**Artists:** {arts} · **Style:** {style}" +
            (f" · **{bk}**" if bk else ""), "", "### Titles (YouTube limit 100 chars)"]
    text += [f"{i}. `{t}` ({len(t)})" for i, t in enumerate(titles, 1)]
    text += ["", "### Description", "```", desc, "```",
             f"### Tags - {len(tags)} tags, **{nchars}/500** characters (counted like YouTube Studio: quotes on multi-word tags + commas)",
             "```", ", ".join(tags), "```", "### Hashtags (YouTube shows the first 3 above the title)",
             " ".join(hashtags), "",
             "Tip: put the artist name first in the title and the first tag - that is what people search."]
    try:
        out = os.path.join(_dir("exports", "typebeat"), _slug(f"{name}_{arts}") + ".txt")
        out = _unique(out)
        with open(out, "w", encoding="utf-8") as f:
            f.write("TITLES\n" + "\n".join(titles) + "\n\nDESCRIPTION\n" + desc + "\n\nTAGS\n" + ", ".join(tags) +
                    "\n\nHASHTAGS\n" + " ".join(hashtags) + "\n")
        text.append(f"\nSaved for copy/paste: `{out}`  ·  Cover art: `/cover {name} dark`")
    except OSError:
        pass
    return _r("\n".join(text), llm_followup=(
        f"Beat: {style} type beat in the style of {arts}" + (f", {bk}" if bk else "") + f". Current name: \"{name}\".\n"
        "Write 5 alternative original beat names (1-3 words each, dark/moody trap/drill vibe, no real song titles), "
        "one per line, then one short tip for the thumbnail."))


# ================================================================== /cover
COVER_STYLES = ("dark", "neon", "minimal", "grain")
FONTS_HEAVY = [r"C:\Windows\Fonts\ariblk.ttf", r"C:\Windows\Fonts\impact.ttf", r"C:\Windows\Fonts\segoeuib.ttf",
               r"C:\Windows\Fonts\arialbd.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
               "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf", "/Library/Fonts/Arial Bold.ttf"]
FONTS_LIGHT = [r"C:\Windows\Fonts\segoeui.ttf", r"C:\Windows\Fonts\arial.ttf",
               "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
               "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf"]
PALETTES = {
    "dark": [((6, 5, 9), (38, 6, 14), (130, 12, 28)), ((4, 4, 10), (28, 10, 48), (120, 50, 170)),
             ((3, 7, 12), (10, 36, 64), (110, 190, 245)), ((5, 5, 5), (30, 30, 34), (150, 150, 160))],
    "neon": [((5, 3, 18), (22, 6, 48), (60, 10, 90)), ((2, 6, 16), (6, 26, 52), (10, 60, 90))],
    "minimal": [((236, 232, 224), (226, 220, 210), (214, 206, 194)), ((20, 22, 26), (28, 30, 36), (36, 38, 46)),
                ((220, 230, 236), (205, 220, 230), (190, 208, 222))],
    "grain": [((24, 14, 10), (150, 70, 34), (246, 196, 132)), ((10, 20, 24), (40, 90, 96), (232, 180, 120)),
              ((18, 10, 20), (120, 50, 80), (240, 170, 150))],
}
ACCENTS = [(255, 40, 200), (0, 235, 255), (130, 255, 90), (255, 210, 40), (255, 70, 60), (160, 110, 255)]


def parse_cover(args):
    s = (args or "").strip()
    style, seed = "dark", None
    m = re.search(r"(?:^|\s)seed=(\d+)", s)
    if m:
        seed = int(m.group(1)); s = (s[:m.start()] + s[m.end():]).strip()
    m = re.search(r"(?:^|\s)(dark|neon|minimal|grain)$", s, re.I)
    if m:
        style = m.group(1).lower(); s = s[:m.start()].strip()
    quoted = re.findall(r'"([^"]+)"', s)
    if quoted:
        title, artist = quoted[0], (quoted[1] if len(quoted) > 1 else "")
    elif re.search(r"\s+by\s+", s, re.I):
        title, artist = re.split(r"\s+by\s+", s, maxsplit=1, flags=re.I)
    elif " | " in s or " - " in s:
        title, artist = re.split(r"\s+[|-]\s+", s, maxsplit=1)
    else:
        title, artist = s, ""
    return title.strip(), artist.strip(), style, seed


def _font(paths, size):
    from PIL import ImageFont
    for p in paths:
        if os.path.exists(p):
            try:
                return ImageFont.truetype(p, size)
            except Exception:
                continue
    try:
        return ImageFont.load_default(size=size)      # Pillow >= 10.1 ships a scalable default font
    except TypeError:
        return ImageFont.load_default()


def _wrap(words, n):
    """Split words into n lines with balanced character counts."""
    if n <= 1 or len(words) <= 1:
        return [" ".join(words)]
    n = min(n, len(words))
    total = sum(len(w) for w in words) + len(words) - 1
    target, lines, cur = total / n, [], []
    for w in words:
        if cur and len(" ".join(cur + [w])) > target * 1.15 and len(lines) < n - 1:
            lines.append(" ".join(cur)); cur = [w]
        else:
            cur.append(w)
    lines.append(" ".join(cur))
    return lines


def _fit_text(draw, text, paths, max_w, max_h, max_size):
    """Best (font, lines, size) for text inside max_w x max_h, trying 1-3 lines."""
    words = text.split() or [text]
    best = None
    for n in (1, 2, 3):
        lines = _wrap(words, n)
        f100 = _font(paths, 100)
        widths = [draw.textbbox((0, 0), ln, font=f100)[2] for ln in lines]
        size = int(100 * max_w / max(1, max(widths)))
        size = min(size, max_size, int(max_h / (len(lines) * 1.12)))
        if best is None or size > best[2] * 1.12:
            best = (None, lines, size)
    _, lines, size = best
    return _font(paths, max(size, 24)), lines, max(size, 24)


def _cover_pillow(title, artist, style, seed, S=3000):
    from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageOps
    rnd = random.Random(seed)
    c0, c1, c2 = rnd.choice(PALETTES[style])
    accent = rnd.choice(ACCENTS)

    def soft(mask, radius):          # blur at 1/4 size: same look, ~16x less work
        q = S // 4
        return mask.resize((q, q), Image.BILINEAR).filter(ImageFilter.GaussianBlur(radius / 4)).resize((S, S), Image.BILINEAR)

    # gradient background (rotated small gradient, upscaled - fast and smooth)
    lg = Image.linear_gradient("L").resize((384, 384)).rotate(rnd.choice([0, 30, 45, 135, 160, 200, 315]),
                                                                resample=Image.BICUBIC, fillcolor=128)
    lg = lg.crop((64, 64, 320, 320)).resize((S, S), Image.BICUBIC)
    img = ImageOps.colorize(lg, black=c0, white=c2, mid=c1)
    # off-centre radial glow
    rg = ImageOps.invert(Image.radial_gradient("L")).resize((512, 512))
    ox, oy = rnd.randint(-120, 120), rnd.randint(-120, 120)
    rg = rg.crop((128 + ox, 128 + oy, 384 + ox, 384 + oy)).resize((S, S), Image.BICUBIC)
    glow_col = c2 if style != "neon" else accent
    img = Image.composite(Image.new("RGB", (S, S), glow_col), img, rg.point(lambda v: int(v * {"minimal": 0.15, "neon": 0.16}.get(style, 0.35))))

    shapes = Image.new("L", (S, S), 0)
    d = ImageDraw.Draw(shapes)
    if style == "dark":
        cx, cy, r = rnd.randint(900, 2100), rnd.randint(700, 1500), rnd.randint(500, 1000)
        for k in range(rnd.randint(1, 3)):
            rr = r - k * 90
            d.ellipse((cx - rr, cy - rr, cx + rr, cy + rr), outline=255, width=14 - k * 3)
        for _ in range(rnd.randint(2, 5)):
            x = rnd.randint(-500, S)
            d.line((x, 0, x + rnd.randint(400, 1400), S), fill=90, width=4)
        smoke = Image.new("L", (S // 4, S // 4), 0)
        sd = ImageDraw.Draw(smoke)
        for _ in range(9):
            x, y, rr = rnd.randint(0, S // 4), rnd.randint(0, S // 4), rnd.randint(60, 220)
            sd.ellipse((x - rr, y - rr, x + rr, y + rr), fill=rnd.randint(25, 70))
        smoke = smoke.filter(ImageFilter.GaussianBlur(60)).resize((S, S), Image.BILINEAR)
        img = ImageChops.screen(img, Image.merge("RGB", [smoke.point(lambda v, c=c: v * c // 255) for c in c2]))
        img = Image.composite(Image.new("RGB", (S, S), (235, 235, 240)), img, shapes.point(lambda v: v * 3 // 4))
    elif style == "neon":
        cols = rnd.sample(ACCENTS, 3)
        for i, col in enumerate(cols):
            lay = Image.new("L", (S, S), 0)
            ld = ImageDraw.Draw(lay)
            kind = rnd.choice(["circle", "tri", "rect", "line"])
            cx, cy, r = rnd.randint(700, 2300), rnd.randint(600, 1700), rnd.randint(350, 900)
            if kind == "circle":
                ld.ellipse((cx - r, cy - r, cx + r, cy + r), outline=255, width=22)
            elif kind == "tri":
                ld.polygon([(cx, cy - r), (cx - r, cy + r * 0.8), (cx + r, cy + r * 0.8)], outline=255, width=22)
            elif kind == "rect":
                ld.rectangle((cx - r, cy - r * 0.6, cx + r, cy + r * 0.6), outline=255, width=22)
            else:
                ld.line((0, cy, S, cy + rnd.randint(-600, 600)), fill=255, width=18)
            glow = soft(lay, 70)
            img = Image.composite(Image.new("RGB", (S, S), col), img, glow)
            img = Image.composite(Image.new("RGB", (S, S), tuple(min(255, v + 120) for v in col)), img, lay)
        # floor grid
        gd = ImageDraw.Draw(shapes)
        for k in range(12):
            y = int(S * 0.72 + (k ** 1.7) * 9)
            gd.line((0, y, S, y), fill=70, width=3)
        for k in range(-12, 13):
            gd.line((S // 2 + k * 60, int(S * 0.72), S // 2 + k * 420, S), fill=70, width=3)
        img = Image.composite(Image.new("RGB", (S, S), cols[0]), img, shapes)
    elif style == "minimal":
        cx, cy, r = rnd.randint(900, 2100), rnd.randint(800, 1600), rnd.randint(450, 850)
        kind = rnd.choice(["circle", "half", "square"])
        if kind == "circle":
            d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=255)
        elif kind == "half":
            d.pieslice((cx - r, cy - r, cx + r, cy + r), 180, 360, fill=255)
        else:
            d.rectangle((cx - r * 0.8, cy - r * 0.8, cx + r * 0.8, cy + r * 0.8), fill=255)
        img = Image.composite(Image.new("RGB", (S, S), rnd.choice([(230, 70, 50), (30, 60, 200), (240, 180, 30), (20, 20, 24)])),
                              img, shapes)
    else:  # grain: big soft sun + lifted film blacks
        cx, cy, r = rnd.randint(1000, 2000), rnd.randint(900, 1500), rnd.randint(500, 800)
        d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=255)
        img = Image.composite(Image.new("RGB", (S, S), tuple(min(255, v + 40) for v in c2)), img, soft(shapes, 30))
        img = img.point(lambda v: int(22 + v * 0.86))

    # vignette
    vig = Image.radial_gradient("L").resize((S, S), Image.BICUBIC).point(lambda v: max(0, v - 110) * (1.4 if style != "minimal" else 0.4))
    img = Image.composite(Image.new("RGB", (S, S), (0, 0, 0)), img, vig.point(lambda v: min(255, int(v))))

    # text
    draw = ImageDraw.Draw(img)
    light_bg = style == "minimal" and sum(c0) > 380
    fg = (18, 18, 22) if light_bg else (246, 244, 240)
    t = title.upper() if style in ("dark", "neon") else title
    if style == "minimal":
        font, lines, size = _fit_text(draw, t, FONTS_HEAVY, S * 0.55, S * 0.16, 190)
        x, y = int(S * 0.07), int(S * 0.80)
    else:
        font, lines, size = _fit_text(draw, t, FONTS_HEAVY, S * 0.84, S * 0.36, 520)
        x = None
        y = int(S * (0.60 if style == "dark" else 0.40 if style == "neon" else 0.12))
        if style == "dark":
            y = min(y, int(S * 0.90 - len(lines) * size * 1.12))
    mask = Image.new("L", (S, S), 0)
    md = ImageDraw.Draw(mask)
    yy = y
    pos = []
    for ln in lines:
        w = md.textbbox((0, 0), ln, font=font)[2]
        xx = x if x is not None else (S - w) // 2
        pos.append((xx, yy, ln))
        md.text((xx, yy), ln, font=font, fill=255)
        yy += int(size * 1.12)
    if style == "neon":
        img = Image.composite(Image.new("RGB", (S, S), accent), img, soft(mask, 60))
    elif not light_bg:
        shadow = soft(mask, 40).point(lambda v: int(v * 0.8))
        img = Image.composite(Image.new("RGB", (S, S), (0, 0, 0)), img, shadow)
    img = Image.composite(Image.new("RGB", (S, S), fg), img, mask)
    if artist:
        draw = ImageDraw.Draw(img)
        af = _font(FONTS_LIGHT, max(80, min(150, int(size * 0.4))))
        a = artist.upper() if style != "minimal" else artist
        aw = draw.textbbox((0, 0), a, font=af)[2]
        ax = x if x is not None else (S - aw) // 2
        draw.text((ax, yy + int(size * 0.15)), a, font=af, fill=fg if style != "neon" else accent)

    # film grain (zero-mean, monochrome)
    sigma = {"dark": 14, "neon": 9, "minimal": 5, "grain": 26}[style]
    n = Image.effect_noise((S, S), sigma)
    img = ImageChops.add(img, Image.merge("RGB", (n, n, n)), 1.0, -128)
    return img


def _png_gradient(path, w, h, stops):
    """Pure-python PNG writer: vertical gradient through the colour stops (no Pillow needed)."""
    def colour(t):
        seg = min(int(t * (len(stops) - 1)), len(stops) - 2)
        lt = t * (len(stops) - 1) - seg
        a, b = stops[seg], stops[seg + 1]
        return bytes(int(a[i] + (b[i] - a[i]) * lt) for i in range(3))

    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xffffffff)

    comp = zlib.compressobj(6)
    parts = []
    for y in range(h):
        parts.append(comp.compress(b"\x00" + colour(y / max(1, h - 1)) * w))
    parts.append(comp.flush())
    with open(path, "wb") as f:
        f.write(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)) +
                chunk(b"IDAT", b"".join(parts)) + chunk(b"IEND", b""))


def png_size(path):
    with open(path, "rb") as f:
        head = f.read(24)
    if head[:8] != b"\x89PNG\r\n\x1a\n":
        return None
    return struct.unpack(">II", head[16:24])


def cover(args):
    title, artist, style, seed = parse_cover(args)
    if not title:
        return _r("Usage: `/cover Cold Nights by KaiYou dark` (styles: dark, neon, minimal, grain; add `seed=7` for a "
                  "different variation). Makes an original 3000x3000 cover - the size distributors ask for.")
    if seed is None:
        seed = zlib.crc32(f"{title}|{artist}|{style}".encode())
    out_dir = _dir("exports", "covers")
    base = _slug(title) + f"_{style}" + (f"_{seed}" if "seed=" in (args or "") else "")
    png = _unique(os.path.join(out_dir, base + ".png"))
    t0 = time.time()
    try:
        from PIL import Image
    except ImportError:
        _png_gradient(png, 3000, 3000, [c for c in random.Random(seed).choice(PALETTES[style])])
        return _r(f"Made a 3000x3000 gradient background: `{png}`\n\nPillow isn't installed, so no text or shapes. "
                  "Run `pip install pillow` and `/cover` again for full artwork.")
    img = _cover_pillow(title, artist, style, seed)
    img.save(png, compress_level=6)
    jpg = os.path.splitext(png)[0] + ".jpg"
    img.save(jpg, quality=95, subsampling=0)
    # 1280x720 YouTube thumbnail: blurred cover fill + sharp cover in the middle
    from PIL import ImageFilter, ImageEnhance
    bg = img.resize((1280, 1280), Image.BILINEAR).crop((0, 280, 1280, 1000)).filter(ImageFilter.GaussianBlur(24))
    bg = ImageEnhance.Brightness(bg).enhance(0.55)
    bg.paste(img.resize((660, 660), Image.LANCZOS), (310, 30))
    thumb = os.path.splitext(png)[0] + "_yt.jpg"
    bg.save(thumb, quality=92)
    _open_folder(out_dir)
    return _r(f"## Cover - {title}" + (f" · {artist}" if artist else "") + f" ({style})\n"
              f"- **PNG 3000x3000** (distributors): `{png}` ({_human(os.path.getsize(png))})\n"
              f"- **JPG 3000x3000** (use this if a site limits file size): `{jpg}` ({_human(os.path.getsize(jpg))})\n"
              f"- **YouTube thumbnail 1280x720**: `{thumb}`\n\n"
              f"Made in {time.time() - t0:.1f}s, 100% original (procedural - no copyrighted images). "
              f"Different look: `/cover {title} {style} seed={seed % 997 + 1}`. Stores reject covers with URLs, social "
              "handles or store logos - this one has none.")


# ================================================================== ffmpeg: /loudness /master
def _ffmpeg():
    exe = shutil.which("ffmpeg")
    if exe:
        return exe
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        return None


NO_FFMPEG = ("ffmpeg isn't installed. Install it (free): `winget install Gyan.FFmpeg` then restart KaiYou - "
             "or `pip install imageio-ffmpeg`.")


def _ff(args, timeout=900):
    p = subprocess.run([_ffmpeg(), "-hide_banner", "-nostats"] + args, capture_output=True, text=True,
                       errors="replace", timeout=timeout, creationflags=NO_WINDOW)
    return p.returncode, p.stderr


def _loudnorm_blocks(stderr):
    """{instance_name: json_dict} from loudnorm print_format=json output."""
    out = {}
    for m in re.finditer(r"\[(?:Parsed_)?loudnorm(?:@(\w+)|_\d+) @ [^\]]*\]\s*(\{[^{}]*\})", stderr):
        try:
            out[m.group(1) or "default"] = json.loads(m.group(2))
        except ValueError:
            pass
    return out


def _f(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return float("-inf")


def measure(path):
    """{'i','tp','lra','thresh'} via ffmpeg loudnorm (EBU R128 / ITU-R BS.1770). Raises RuntimeError."""
    code, err = _ff(["-i", path, "-af", "loudnorm=print_format=json", "-f", "null", "-"])
    blocks = _loudnorm_blocks(err)
    if not blocks:
        tail = err.strip().splitlines()[-1:] or ["unknown error"]
        raise RuntimeError(f"ffmpeg couldn't read the file ({tail[0][:200]})")
    b = next(iter(blocks.values()))
    return {"i": _f(b["input_i"]), "tp": _f(b["input_tp"]), "lra": _f(b["input_lra"]), "thresh": _f(b["input_thresh"])}


def _fmt_m(m):
    return f"**{m['i']:.1f} LUFS** integrated · true peak **{m['tp']:.1f} dBTP** · LRA {m['lra']:.1f} LU"


def _loud_notes(m):
    notes = []
    if m["tp"] > -1.0:
        notes.append("True peak is above -1 dBTP - lossy encoding (MP3/AAC/Opus) can clip; leave ~1 dB headroom.")
    if m["i"] > -9:
        notes.append("Very loud (hotter than -9 LUFS). Streaming services that normalize will turn it down; "
                     "check the drums still punch.")
    elif m["i"] < -18:
        notes.append("Quiet for a finished master - fine for a mix you're sending to mastering.")
    return notes


def loudness(args):
    if not _ffmpeg():
        return _r(NO_FFMPEG)
    paths = [os.path.expanduser(p) for p in _split_paths(args)]
    if not paths:
        return _r("Usage: `/loudness my_beat.wav` or `/loudness my_mix.wav reference.wav` (compare to a song you like).")
    for p in paths[:2]:
        if not os.path.isfile(p):
            return _r(f"File not found: `{p}`  (put paths with spaces in quotes)")
    try:
        a = measure(paths[0])
        if len(paths) == 1:
            lines = [f"## Loudness - {os.path.basename(paths[0])}", _fmt_m(a)] + [f"- {n}" for n in _loud_notes(a)]
            lines.append("\nFor reference: many streaming services play back around -14 LUFS (Spotify's default "
                         "normalization level), so louder masters get turned down to match. `/master` makes a quick "
                         "reference master.")
            return _r("\n".join(lines))
        b = measure(paths[1])
    except (RuntimeError, subprocess.TimeoutExpired) as e:
        return _r(f"Couldn't measure: {e}")
    di, dlra = a["i"] - b["i"], a["lra"] - b["lra"]
    word = "louder" if di > 0 else "quieter"
    lines = ["## Your mix vs reference",
             f"| | Integrated | True peak | LRA |\n|---|---|---|---|\n"
             f"| {os.path.basename(paths[0])} | {a['i']:.1f} LUFS | {a['tp']:.1f} dBTP | {a['lra']:.1f} LU |\n"
             f"| {os.path.basename(paths[1])} | {b['i']:.1f} LUFS | {b['tp']:.1f} dBTP | {b['lra']:.1f} LU |",
             f"\nYours is **{abs(di):.1f} dB {word}** than the reference" + (" (basically matched)." if abs(di) < 0.5 else ".")]
    if dlra > 2:
        lines.append(f"Your mix is more dynamic (+{dlra:.1f} LU range) - the reference is more compressed/limited.")
    elif dlra < -2:
        lines.append(f"Your mix is more squashed ({dlra:.1f} LU less range) than the reference.")
    lines.append("**Compare by ear at matched loudness:** turn the louder one down by "
                 f"{abs(di):.1f} dB in FL's mixer, otherwise louder always sounds 'better'.")
    lines += [f"- {n}" for n in _loud_notes(a)]
    return _r("\n".join(lines))


def master(args):
    if not _ffmpeg():
        return _r(NO_FFMPEG)
    s = (args or "").strip()
    target = -14.0
    m = re.search(r"\s+(?:lufs\s*)?(-\d{1,2}(?:\.\d+)?)\s*(?:lufs)?$", s, re.I)
    if m:
        target = float(m.group(1)); s = s[:m.start()].strip()
    paths = _split_paths(s)
    if not paths:
        return _r("Usage: `/master \"C:\\Beats\\my beat.wav\" -14`  (target LUFS, default -14).\n"
                  "Makes `<name>_master.wav` next to your file - your original is never touched.")
    src = os.path.expanduser(" ".join(paths) if len(paths) > 1 and not os.path.exists(paths[0]) else paths[0])
    if not os.path.isfile(src):
        return _r(f"File not found: `{src}`")
    if not -24 <= target <= -6:
        return _r("Pick a target between -24 and -6 LUFS (-14 is a safe streaming level, -9 to -7 is 'loud trap').")
    t0 = time.time()
    out = None
    chain = "highpass=f=25:poles=2,acompressor=threshold=-18dB:ratio=2:attack=20:release=250:knee=4"
    try:
        # pass 1: measure the original and the cleaned/glued version in ONE decode
        code, err = _ff(["-i", src, "-filter_complex",
                         f"[0:a]asplit=2[r][c];[r]loudnorm@raw=print_format=json[o1];[c]{chain},loudnorm@chain=print_format=json[o2]",
                         "-map", "[o1]", "-f", "null", "-", "-map", "[o2]", "-f", "null", "-"])
        blocks = _loudnorm_blocks(err)
        if "raw" not in blocks or "chain" not in blocks:
            return _r("ffmpeg couldn't read that file:\n```\n" + "\n".join(err.strip().splitlines()[-4:]) + "\n```")
        before = {"i": _f(blocks["raw"]["input_i"]), "tp": _f(blocks["raw"]["input_tp"]), "lra": _f(blocks["raw"]["input_lra"])}
        ci = _f(blocks["chain"]["input_i"])
        if ci < -70:
            return _r("That file is (almost) silent - nothing to master.")
        sr = re.search(r"Audio: [^,]+, (\d+) Hz", err)
        sr = sr.group(1) if sr else "44100"
        gain, limit_db = target - ci, -1.5
        out = _unique(os.path.splitext(src)[0] + "_master.wav")
        tmp = out + ".part.wav"
        after = None
        for _attempt in range(3):   # render -> verify -> (rarely) correct and re-render
            af = (f"{chain},volume={gain:.2f}dB,"
                  f"alimiter=limit={10 ** (limit_db / 20):.4f}:attack=5:release=60:level=disabled,aresample={sr}")
            code, err = _ff(["-y", "-i", src, "-af", af, "-c:a", "pcm_s24le", "-ar", sr, tmp])
            if code != 0 or not os.path.exists(tmp):
                return _r("Render failed:\n```\n" + "\n".join(err.strip().splitlines()[-4:]) + "\n```")
            after = measure(tmp)
            ok_tp, ok_i = after["tp"] <= -0.95, abs(after["i"] - target) <= 0.6
            if ok_tp and ok_i:
                break
            if not ok_tp:
                limit_db -= (after["tp"] + 1.0) + 0.15
            if not ok_i:
                gain = min(gain + (target - after["i"]) * 1.3, target - ci + 12)   # never push more than +12 dB into the limiter
        os.replace(tmp, out)
    except subprocess.TimeoutExpired:
        return _r("ffmpeg took too long (over 15 min) - is the file very long?")
    except RuntimeError as e:
        return _r(f"Couldn't master: {e}")
    finally:
        try:
            if out and os.path.exists(out + ".part.wav"):
                os.remove(out + ".part.wav")
        except Exception:
            pass
    lines = [f"## Reference master - {os.path.basename(out)}",
             "| | Integrated | True peak | LRA |\n|---|---|---|---|\n"
             f"| Before | {before['i']:.1f} LUFS | {before['tp']:.1f} dBTP | {before['lra']:.1f} LU |\n"
             f"| After | {after['i']:.1f} LUFS | {after['tp']:.1f} dBTP | {after['lra']:.1f} LU |",
             f"\nChain: 25 Hz high-pass (rumble) → 2:1 glue compression → +{gain:.1f} dB → limiter → 24-bit WAV "
             f"({time.time() - t0:.0f}s). Saved next to your file: `{out}` (original untouched).",
             "\nThis is a **reference master** - good for YouTube uploads, sending to artists and checking how "
             "your mix holds up loud. It doesn't replace a real mastering engineer (EQ balance, stereo, "
             "per-song decisions)."]
    if after["i"] < target - 0.6:
        lines.append(f"Note: it stopped at {after['i']:.1f} LUFS instead of {target:g} - going louder would just crush "
                     "the transients. For louder masters, tighten the low end / clip the drums in the mix first.")
    if after["lra"] < 3 and before["lra"] > 6:
        lines.append("Heads up: dynamics dropped a lot - if it sounds squashed try `/master <file> -16`.")
    return _r("\n".join(lines))


# ================================================================== /release /splitsheet
def _next_friday(d):
    return d + timedelta(days=(4 - d.weekday()) % 7)


def release(args, today=None):
    title = (args or "").strip().strip('"') or "Untitled"
    today = today or date.today()
    rel = _next_friday(today + timedelta(days=28))
    pitch_by, submit_by = rel - timedelta(days=7), rel - timedelta(days=21)
    cover_note = "- [ ] Cover art 3000x3000 px, JPG/PNG, RGB - no URLs, social handles, prices or store logos (`/cover`)"
    covers = os.path.join(_home(), "exports", "covers")
    if os.path.isdir(covers):
        hits = [f for f in os.listdir(covers) if f.lower().startswith(_slug(title).lower()) and f.endswith(".png")]
        for h in hits:
            try:
                if png_size(os.path.join(covers, h)) == (3000, 3000):
                    cover_note = f"- [x] Cover art 3000x3000 found: `{os.path.join(covers, h)}`"
                    break
            except OSError:
                pass
    md = f"""# Release plan - {title}

## Dates (suggested)
- Release day: **{rel:%A %b %d, %Y}** (Friday is the usual global release day)
- Upload to your distributor by: **{submit_by:%b %d}** (submitting 2-4 weeks early is common practice so stores have time to review and deliver)
- Spotify for Artists editorial pitch by: **{pitch_by:%b %d}** (Spotify asks for at least 7 days before release so the song can reach followers' Release Radar)

## Checklist
{cover_note}
- [ ] Final master WAV, 16- or 24-bit, 44.1 kHz or higher, no clipping (`/loudness file.wav`, `/master` for a reference)
- [ ] Clean / explicit version decided; explicit flag set correctly
- [ ] Song title, artist names and featured artists spelled exactly the same everywhere (stores reject mismatches)
- [ ] Split sheet signed by everyone (`/splitsheet "{title}" You:50 Producer:50`)
- [ ] Samples cleared / loops licensed (keep the license PDFs)
- [ ] Beat lease or exclusive contract in hand if the beat isn't yours
- [ ] ISRC: one per recording - most distributors assign it for free, or get your own from your country's ISRC agency
- [ ] UPC: one per release - usually assigned by the distributor
- [ ] Register the song with your PRO (BMI / ASCAP / SESAC in the US) and set up publishing admin
- [ ] Register the sound recording with SoundExchange (US digital radio royalties)
- [ ] Pre-save link + 3 short-form clips (15-30 s) ready before release day
- [ ] Lyrics submitted (Musixmatch / your distributor) and Canvas video (Spotify) if you have one

## Metadata sheet
| Field | Value |
|---|---|
| Title | {title} |
| Primary artist | |
| Featured artist(s) | |
| Producer(s) | |
| Songwriter(s) (legal names) | |
| Genre / sub-genre | Hip-Hop/Rap / |
| Explicit | yes / no |
| Language | English |
| BPM / key | |
| ISRC | |
| UPC | |
| Label / copyright line | (P) {today.year} |
| Release date | {rel:%Y-%m-%d} |
"""
    path = _unique(os.path.join(_dir("exports", "releases"), _slug(title) + "_release.md"))
    with open(path, "w", encoding="utf-8") as f:
        f.write(md)
    return _r(md + f"\nSaved: `{path}`", llm_followup=(
        f"Release plan for the song \"{title}\" (release day {rel:%b %d}). Suggest a simple 4-week rollout "
        "(one line per week: content to post, who to send it to). Keep it realistic for an independent producer."))


def parse_splits(args):
    """-> (title, [(name, pct, role)]) ; raises ValueError with a friendly message."""
    s = (args or "").strip()
    m = re.match(r'"([^"]+)"\s*(.*)$', s)
    if m:
        title, rest = m.group(1), m.group(2)
    elif "|" in s:
        title, rest = [x.strip() for x in s.split("|", 1)]
    else:
        toks = s.split()
        i = next((k for k, t in enumerate(toks) if ":" in t), len(toks))
        title, rest = " ".join(toks[:i]), " ".join(toks[i:])
    people = []
    for tok in re.split(r"[,\s]+", rest.strip()):
        if not tok:
            continue
        parts = tok.split(":")
        if len(parts) < 2:
            raise ValueError(f"`{tok}` should look like name:percent (e.g. Kai_You:50)")
        try:
            pct = float(parts[1].rstrip("%"))
        except ValueError:
            raise ValueError(f"`{parts[1]}` isn't a percentage")
        if pct <= 0:
            raise ValueError(f"{parts[0]} has {pct}% - every share must be above 0")
        people.append((parts[0].replace("_", " "), pct, (parts[2].replace("_", " ") if len(parts) > 2 else "Writer")))
    if not title:
        raise ValueError("Missing the song title")
    if not people:
        raise ValueError("Add at least one person: name:percent")
    total = sum(p for _, p, _ in people)
    if abs(total - 100) > 0.01:
        raise ValueError(f"Shares add up to {total:g}%, they must total exactly 100%")
    return title, people


def splitsheet(args, today=None):
    try:
        title, people = parse_splits(args)
    except ValueError as e:
        return _r(f"{e}.\n\nUsage: `/splitsheet \"Cold Nights\" Kai_You:50:Producer Big_Mike:30:Writer Jay:20:Writer` "
                  "(underscores become spaces).")
    today = today or date.today()
    rows = "\n".join(f"| {n} | {r} | {p:g}% | | | |" for n, p, r in people)
    sigs = "\n\n".join(f"{n} ({p:g}%)\nSignature: ______________________   Date: ____________" for n, p, _ in people)
    md = f"""# Split sheet - "{title}"

Date: {today:%B %d, %Y}

This agreement records the songwriting (composition / publishing) ownership shares of the song above.
All parties agree the shares below are correct.

| Name (legal) | Role | Share | PRO (BMI/ASCAP/...) | IPI/CAE # | Publisher |
|---|---|---|---|---|---|
{rows}
| **Total** | | **100%** | | | |

Master recording ownership (if different): ______________________________

## Signatures

{sigs}
"""
    path = _unique(os.path.join(_dir("exports", "splits"), _slug(title) + "_splitsheet.md"))
    with open(path, "w", encoding="utf-8") as f:
        f.write(md)
    return _r(md + f"\nSaved: `{path}` - print it or open it in Word, everyone signs before release.\n"
              "This is a simple template, not legal advice.")


# ================================================================== /delaytime
def delaytime(args):
    m = re.search(r"\d+(?:\.\d+)?", args or "")
    if not m:
        return _r("Usage: `/delaytime 140` - delay, reverb pre-delay and LFO times for every note value.")
    bpm = float(m.group(0))
    if not 20 <= bpm <= 400:
        return _r("BPM should be between 20 and 400.")
    beat = 60000.0 / bpm
    rows = []
    for label, beats in [("1/1", 4), ("1/2", 2), ("1/4", 1), ("1/8", 0.5), ("1/16", 0.25), ("1/32", 0.125), ("1/64", 0.0625)]:
        ms = beat * beats
        rows.append(f"| {label} | {ms:.1f} | {ms * 1.5:.1f} | {ms * 2 / 3:.1f} | {1000 / ms:.2f} Hz |")
    return _r(f"## {bpm:g} BPM\n| Note | Straight (ms) | Dotted (ms) | Triplet (ms) | LFO rate |\n|---|---|---|---|---|\n"
              + "\n".join(rows) +
              f"\n\nReverb pre-delay: 1/64 ≈ {beat / 16:.0f} ms or 1/32 ≈ {beat / 8:.0f} ms keeps vocals upfront. "
              f"Reverb decay that breathes with the groove: 1/2 note ≈ {beat * 2 / 1000:.2f} s. "
              f"Compressor release in time: 1/16 ≈ {beat / 4:.0f} ms. One bar = {beat * 4 / 1000:.3f} s.")


# ================================================================== /game  (Godot 4 project scaffolder)
GODOT_HINT = ("Godot 4 is free and open source (~100 MB, no account, no royalties). Install: "
              "`winget install -e --id GodotEngine.GodotEngine` (verify the id with `winget search godot`) "
              "or download from https://godotengine.org/download")
TEMPLATES = {"2d-platformer": "2D platformer - run, jump (coyote time + jump buffer), coins, respawn",
             "top-down": "Top-down 2D - 8-way movement in an arena with walls and coins",
             "3d-starter": "3D third-person - mouse look, WASD, jump, sky, sun with shadows, boxes to climb"}
_KEYS = {"A": 65, "D": 68, "W": 87, "S": 83, "SPACE": 32, "LEFT": 4194319, "UP": 4194320, "RIGHT": 4194321, "DOWN": 4194322}


def _key_event(code):
    return ('Object(InputEventKey,"resource_local_to_scene":false,"resource_name":"","device":-1,"window_id":0,'
            '"alt_pressed":false,"shift_pressed":false,"ctrl_pressed":false,"meta_pressed":false,"pressed":false,'
            f'"keycode":0,"physical_keycode":{code},"key_label":0,"unicode":0,"echo":false,"script":null)')


def _action(name, keys):
    evs = ",\n".join(_key_event(_KEYS[k]) for k in keys)
    return f'{name}={{\n"deadzone": 0.5,\n"events": [{evs}\n]\n}}\n'


def _project_godot(name, three_d):
    acts = [("move_left", ["A", "LEFT"]), ("move_right", ["D", "RIGHT"]), ("move_up", ["W", "UP"]),
            ("move_down", ["S", "DOWN"]), ("jump", ["SPACE"])]
    render = ('config/features=PackedStringArray("4.2", "Forward Plus")' if three_d else
              'config/features=PackedStringArray("4.2", "GL Compatibility")')
    extra = "" if three_d else ('\n[rendering]\n\nrenderer/rendering_method="gl_compatibility"\n'
                                'renderer/rendering_method.mobile="gl_compatibility"\n'
                                'environment/defaults/default_clear_color=Color(0.07, 0.07, 0.1, 1)\n')
    return (f"""; Engine configuration file.
; Made by KaiYou /game - open this folder in Godot 4 and press F5.

config_version=5

[application]

config/name="{name}"
run/main_scene="res://main.tscn"
{render}

[display]

window/size/viewport_width=1280
window/size/viewport_height=720
window/stretch/mode="canvas_items"

[input]

""" + "\n".join(_action(n, k) for n, k in acts) + extra)


PLATFORMER_GD = """extends CharacterBody2D
## Platformer player. Tweak the numbers in the Inspector while the game runs.

@export var speed := 320.0
@export var acceleration := 2600.0
@export var jump_velocity := -560.0
@export var coyote_time := 0.1     # can still jump this long after walking off a ledge
@export var jump_buffer := 0.12    # a jump pressed just before landing still counts

var gravity: float = ProjectSettings.get_setting("physics/2d/default_gravity")
var coins := 0
var _coyote := 0.0
var _buffer := 0.0
var _spawn := Vector2.ZERO


func _ready() -> void:
\t_spawn = global_position


func _physics_process(delta: float) -> void:
\tif is_on_floor():
\t\t_coyote = coyote_time
\telse:
\t\tvelocity.y += gravity * delta
\t\t_coyote -= delta

\t_buffer -= delta
\tif Input.is_action_just_pressed("jump"):
\t\t_buffer = jump_buffer
\tif _buffer > 0.0 and _coyote > 0.0:
\t\tvelocity.y = jump_velocity
\t\t_buffer = 0.0
\t\t_coyote = 0.0
\tif Input.is_action_just_released("jump") and velocity.y < 0.0:
\t\tvelocity.y *= 0.5   # short tap = small hop

\tvar dir := Input.get_axis("move_left", "move_right")
\tvelocity.x = move_toward(velocity.x, dir * speed, acceleration * delta)
\tmove_and_slide()

\tif global_position.y > 1400.0:   # fell off the world
\t\tglobal_position = _spawn
\t\tvelocity = Vector2.ZERO


func add_coin() -> void:
\tcoins += 1
\tprint("Coins: ", coins)
"""

TOPDOWN_GD = """extends CharacterBody2D
## Top-down player: 8-way movement with smooth acceleration.

@export var speed := 280.0
@export var acceleration := 2200.0
var coins := 0


func _physics_process(delta: float) -> void:
\tvar dir := Input.get_vector("move_left", "move_right", "move_up", "move_down")
\tvelocity = velocity.move_toward(dir * speed, acceleration * delta)
\tmove_and_slide()


func add_coin() -> void:
\tcoins += 1
\tprint("Coins: ", coins)
"""

COIN_GD = """extends Area2D
## Coin: disappears when the player touches it.


func _ready() -> void:
\tbody_entered.connect(_on_body_entered)


func _on_body_entered(body: Node2D) -> void:
\tif body.has_method("add_coin"):
\t\tbody.call("add_coin")
\t\tqueue_free()
"""

PLAYER3D_GD = """extends CharacterBody3D
## Third-person player: WASD/arrows to move, Space to jump, mouse to look, Esc frees the mouse, click to grab it.

@export var speed := 6.0
@export var jump_velocity := 5.5
@export var mouse_sensitivity := 0.003

var gravity: float = ProjectSettings.get_setting("physics/3d/default_gravity")
@onready var pivot: Node3D = $Pivot


func _ready() -> void:
\tInput.mouse_mode = Input.MOUSE_MODE_CAPTURED


func _unhandled_input(event: InputEvent) -> void:
\tvar motion := event as InputEventMouseMotion
\tif motion and Input.mouse_mode == Input.MOUSE_MODE_CAPTURED:
\t\trotate_y(-motion.relative.x * mouse_sensitivity)
\t\tpivot.rotate_x(-motion.relative.y * mouse_sensitivity)
\t\tpivot.rotation.x = clamp(pivot.rotation.x, -1.2, 0.5)
\tvar click := event as InputEventMouseButton
\tif click and click.pressed:
\t\tInput.mouse_mode = Input.MOUSE_MODE_CAPTURED
\tif event.is_action_pressed("ui_cancel"):
\t\tInput.mouse_mode = Input.MOUSE_MODE_VISIBLE


func _physics_process(delta: float) -> void:
\tif not is_on_floor():
\t\tvelocity.y -= gravity * delta
\tif Input.is_action_just_pressed("jump") and is_on_floor():
\t\tvelocity.y = jump_velocity

\tvar input := Input.get_vector("move_left", "move_right", "move_up", "move_down")
\tvar direction := (transform.basis * Vector3(input.x, 0.0, input.y)).normalized()
\tif direction:
\t\tvelocity.x = direction.x * speed
\t\tvelocity.z = direction.z * speed
\telse:
\t\tvelocity.x = move_toward(velocity.x, 0.0, speed)
\t\tvelocity.z = move_toward(velocity.z, 0.0, speed)
\tmove_and_slide()

\tif global_position.y < -30.0:
\t\tglobal_position = Vector3(0, 2, 0)
\t\tvelocity = Vector3.ZERO
"""


def _scene_2d(kind):
    """Text .tscn (format=3) for the 2D templates."""
    if kind == "2d-platformer":
        solids = [("Ground", (640, 620), (1800, 60)), ("Step1", (420, 470), (220, 30)), ("Step2", (760, 380), (220, 30)),
                  ("Step3", (1100, 290), (220, 30)), ("Ledge", (1500, 470), (300, 30)), ("WallL", (-280, 300), (40, 700))]
        coins = [(420, 420), (760, 330), (1100, 240), (1500, 420), (1700, 570)]
        player_pos = (120, 540)
    else:
        solids = [("WallTop", (640, 20), (1280, 40)), ("WallBottom", (640, 700), (1280, 40)),
                  ("WallLeft", (20, 360), (40, 720)), ("WallRight", (1260, 360), (40, 720)),
                  ("Block1", (400, 260), (120, 120)), ("Block2", (880, 460), (160, 80)), ("Block3", (900, 180), (60, 200))]
        coins = [(200, 120), (1100, 120), (640, 360), (220, 600), (1120, 620)]
        player_pos = (640, 560)
    subs, nodes = [], []
    sizes = sorted({s for _, _, s in solids})
    sid = {s: f"RectangleShape2D_{i}" for i, s in enumerate(sizes)}
    for s, i in sid.items():
        subs.append(f'[sub_resource type="RectangleShape2D" id="{i}"]\nsize = Vector2({s[0]}, {s[1]})\n')
    subs.append('[sub_resource type="RectangleShape2D" id="RectangleShape2D_player"]\nsize = Vector2(32, 48)\n')
    subs.append('[sub_resource type="CircleShape2D" id="CircleShape2D_coin"]\nradius = 14.0\n')
    nodes.append('[node name="Main" type="Node2D"]\n')
    for name, (x, y), (w, h) in solids:
        nodes.append(f'[node name="{name}" type="StaticBody2D" parent="."]\nposition = Vector2({x}, {y})\n')
        nodes.append(f'[node name="Look" type="ColorRect" parent="{name}"]\noffset_left = {-w / 2}\noffset_top = {-h / 2}\n'
                     f'offset_right = {w / 2}\noffset_bottom = {h / 2}\ncolor = Color(0.22, 0.24, 0.32, 1)\n')
        nodes.append(f'[node name="Shape" type="CollisionShape2D" parent="{name}"]\nshape = SubResource("{sid[(w, h)]}")\n')
    for i, (x, y) in enumerate(coins, 1):
        nodes.append(f'[node name="Coin{i}" type="Area2D" parent="."]\nposition = Vector2({x}, {y})\nscript = ExtResource("2_coin")\n')
        nodes.append(f'[node name="Look" type="ColorRect" parent="Coin{i}"]\noffset_left = -10.0\noffset_top = -10.0\n'
                     'offset_right = 10.0\noffset_bottom = 10.0\ncolor = Color(1, 0.82, 0.2, 1)\n')
        nodes.append(f'[node name="Shape" type="CollisionShape2D" parent="Coin{i}"]\nshape = SubResource("CircleShape2D_coin")\n')
    nodes.append(f'[node name="Player" type="CharacterBody2D" parent="."]\nposition = Vector2({player_pos[0]}, {player_pos[1]})\n'
                 + ("motion_mode = 1\n" if kind == "top-down" else "") + 'script = ExtResource("1_player")\n')
    nodes.append('[node name="Look" type="ColorRect" parent="Player"]\noffset_left = -16.0\noffset_top = -24.0\n'
                 'offset_right = 16.0\noffset_bottom = 24.0\ncolor = Color(0.35, 0.85, 1, 1)\n')
    nodes.append('[node name="Shape" type="CollisionShape2D" parent="Player"]\nshape = SubResource("RectangleShape2D_player")\n')
    if kind == "2d-platformer":
        nodes.append('[node name="Camera2D" type="Camera2D" parent="Player"]\nposition_smoothing_enabled = true\n')
    else:
        nodes.append('[node name="Camera2D" type="Camera2D" parent="."]\nposition = Vector2(640, 360)\n')
    nodes.append('[node name="Help" type="Label" parent="."]\noffset_left = 60.0\noffset_top = 60.0\noffset_right = 700.0\n'
                 'offset_bottom = 100.0\ntext = "' + ("A/D or arrows to move, Space to jump - grab the coins"
                                                       if kind == "2d-platformer" else "WASD / arrows to move - grab the coins") + '"\n')
    ext = ['[ext_resource type="Script" path="res://player.gd" id="1_player"]\n',
           '[ext_resource type="Script" path="res://coin.gd" id="2_coin"]\n']
    head = f"[gd_scene load_steps={len(ext) + len(subs) + 1} format=3]\n"
    return "\n".join([head] + ext + subs + nodes)


def _scene_3d():
    subs = ['[sub_resource type="ProceduralSkyMaterial" id="Sky_mat"]\nsky_top_color = Color(0.25, 0.45, 0.8, 1)\n'
            'sky_horizon_color = Color(0.7, 0.75, 0.85, 1)\n',
            '[sub_resource type="Sky" id="Sky_1"]\nsky_material = SubResource("Sky_mat")\n',
            '[sub_resource type="Environment" id="Env_1"]\nbackground_mode = 2\nsky = SubResource("Sky_1")\n'
            'tonemap_mode = 2\nssao_enabled = true\nglow_enabled = true\n',
            '[sub_resource type="BoxMesh" id="Mesh_floor"]\nsize = Vector3(60, 1, 60)\n',
            '[sub_resource type="BoxShape3D" id="Shape_floor"]\nsize = Vector3(60, 1, 60)\n',
            '[sub_resource type="BoxMesh" id="Mesh_box"]\nsize = Vector3(2, 2, 2)\n',
            '[sub_resource type="BoxShape3D" id="Shape_box"]\nsize = Vector3(2, 2, 2)\n',
            '[sub_resource type="CapsuleMesh" id="Mesh_player"]\n',
            '[sub_resource type="CapsuleShape3D" id="Shape_player"]\n']
    nodes = ['[node name="Main" type="Node3D"]\n',
             '[node name="WorldEnvironment" type="WorldEnvironment" parent="."]\nenvironment = SubResource("Env_1")\n',
             '[node name="Sun" type="DirectionalLight3D" parent="."]\n'
             'transform = Transform3D(1, 0, 0, 0, 0.643, -0.766, 0, 0.766, 0.643, 0, 10, 0)\nshadow_enabled = true\n',
             '[node name="Floor" type="StaticBody3D" parent="."]\ntransform = Transform3D(1, 0, 0, 0, 1, 0, 0, 0, 1, 0, -0.5, 0)\n',
             '[node name="Mesh" type="MeshInstance3D" parent="Floor"]\nmesh = SubResource("Mesh_floor")\n',
             '[node name="Shape" type="CollisionShape3D" parent="Floor"]\nshape = SubResource("Shape_floor")\n']
    for i, (x, y, z) in enumerate([(4, 1, -4), (7, 2, -7), (10, 3, -10), (-6, 1, -3), (-6, 1, 3)], 1):
        nodes += [f'[node name="Box{i}" type="StaticBody3D" parent="."]\ntransform = Transform3D(1, 0, 0, 0, 1, 0, 0, 0, 1, {x}, {y}, {z})\n',
                  f'[node name="Mesh" type="MeshInstance3D" parent="Box{i}"]\nmesh = SubResource("Mesh_box")\n',
                  f'[node name="Shape" type="CollisionShape3D" parent="Box{i}"]\nshape = SubResource("Shape_box")\n']
    nodes += ['[node name="Player" type="CharacterBody3D" parent="."]\ntransform = Transform3D(1, 0, 0, 0, 1, 0, 0, 0, 1, 0, 2, 0)\n'
              'script = ExtResource("1_player")\n',
              '[node name="Mesh" type="MeshInstance3D" parent="Player"]\nmesh = SubResource("Mesh_player")\n',
              '[node name="Shape" type="CollisionShape3D" parent="Player"]\nshape = SubResource("Shape_player")\n',
              '[node name="Pivot" type="Node3D" parent="Player"]\ntransform = Transform3D(1, 0, 0, 0, 1, 0, 0, 0, 1, 0, 1.2, 0)\n',
              '[node name="Camera3D" type="Camera3D" parent="Player/Pivot"]\n'
              'transform = Transform3D(1, 0, 0, 0, 1, 0, 0, 0, 1, 0, 0.8, 5)\ncurrent = true\n']
    ext = ['[ext_resource type="Script" path="res://player.gd" id="1_player"]\n']
    head = f"[gd_scene load_steps={len(ext) + len(subs) + 1} format=3]\n"
    return "\n".join([head] + ext + subs + nodes)


def _find_godot():
    for n in ("godot", "godot4", "Godot", "godot.exe"):
        p = shutil.which(n)
        if p:
            return p
    if IS_WIN:
        import glob
        la = os.environ.get("LOCALAPPDATA", "")
        pats = [os.path.join(la, "Microsoft", "WinGet", "Packages", "GodotEngine*", "**", "Godot*.exe"),
                os.path.join(la, "Microsoft", "WinGet", "Links", "godot*.exe"),
                r"C:\Program Files\Godot*\Godot*.exe"]
        for pat in pats:
            hits = [h for h in glob.glob(pat, recursive=True) if "console" not in h.lower()]
            if hits:
                return sorted(hits)[-1]
    return None


def game(args):
    games = os.path.join(_home(), "exports", "games")
    a = (args or "").split()
    if not a:
        return _r("## /game - make your own game\nKaiYou scaffolds a complete, runnable **Godot 4** project "
                  "(player, camera, level, controls) - open it and press **F5** to play, then build on it.\n\n" +
                  "\n".join(f"- `/game new {k} MyGame` - {v}" for k, v in TEMPLATES.items()) +
                  f"\n\n{GODOT_HINT}\n\nGodot found: " + (f"`{_find_godot()}`" if _find_godot() else "not yet"))
    if a[0] == "list":
        ps = sorted(d for d in os.listdir(games) if os.path.isfile(os.path.join(games, d, "project.godot"))) \
            if os.path.isdir(games) else []
        return _r("## Your games\n" + ("\n".join(f"- {p}  (`/game open {p}`)" for p in ps) if ps else
                                       "None yet - `/game new 2d-platformer MyGame`"))
    if a[0] == "open" and len(a) > 1:
        d = os.path.join(games, _slug(" ".join(a[1:])))
        if not os.path.isfile(os.path.join(d, "project.godot")):
            return _r(f"No game called {a[1]}. `/game list`")
        g = _find_godot()
        if g:
            subprocess.Popen([g, "--path", d, "-e"], creationflags=NO_WINDOW,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return _r(f"Opening **{a[1]}** in Godot - press F5 to play.")
        _open_folder(d)
        return _r(f"Godot isn't installed yet. {GODOT_HINT}\nThen in Godot: Import > `{d}\\project.godot`.")
    if a[0] != "new" or len(a) < 3 or a[1] not in TEMPLATES:
        return _r("Usage: `/game new <2d-platformer|top-down|3d-starter> <name>`")
    kind, name = a[1], " ".join(a[2:])
    d = os.path.join(games, _slug(name))
    if os.path.exists(d):
        return _r(f"`{d}` already exists - pick another name (KaiYou never overwrites your work).")
    os.makedirs(d)
    three = kind == "3d-starter"
    files = {"project.godot": _project_godot(name, three),
             "main.tscn": _scene_3d() if three else _scene_2d(kind),
             "player.gd": PLAYER3D_GD if three else (PLATFORMER_GD if kind == "2d-platformer" else TOPDOWN_GD),
             ".gitignore": ".godot/\n*.import\nexport/\n",
             "README.md": f"""# {name}

Made with KaiYou `/game new {kind}` - {TEMPLATES[kind]}.

## Play it
1. Install Godot 4 (free): `winget install -e --id GodotEngine.GodotEngine` or https://godotengine.org/download
2. Open Godot > **Import** > pick this folder's `project.godot`.
3. Press **F5**. (First open takes a few seconds while Godot imports.)

## Controls
WASD / arrow keys to move, Space to jump{', mouse to look, Esc frees the mouse' if three else ''}.
Change keys: Project > Project Settings > Input Map.

## Next steps
- Click **Player** and tweak speed / jump in the Inspector (the `@export` values) - try it while the game runs.
- Swap the coloured boxes for art: drag a PNG onto a `Sprite2D` (2D) or a `.glb` model (3D) into the scene.
- Add sound: an `AudioStreamPlayer` node + your own beats exported from FL Studio (WAV/OGG).
- Make it a real level: duplicate platforms with Ctrl+D, or use a TileMap (2D) / CSG shapes (3D).
- Export to a Windows .exe: Project > Export > Add Windows preset (download export templates once).
- Learn: https://docs.godotengine.org/en/stable/getting_started/step_by_step/index.html
""",
             }
    if not three:
        files["coin.gd"] = COIN_GD
    for fn, content in files.items():
        with open(os.path.join(d, fn), "w", encoding="utf-8", newline="\n") as f:
            f.write(content)
    g = _find_godot()
    return _r(f"## {name} - {TEMPLATES[kind]}\nCreated `{d}` ({len(files)} files).\n\n" +
              (f"Open it: `/game open {_slug(name)}` then press **F5**." if g else
               f"Next: {GODOT_HINT}\nThen Import `{d}` and press **F5**.") +
              "\n\nDelete the folder any time to remove it - nothing else on your PC was touched.",
              llm_followup=(f"The user just created a {TEMPLATES[kind]} game called \"{name}\" in Godot 4 with GDScript. "
                            "Suggest 3 small, fun features to add next, each with the exact Godot node/function to use."))


# ================================================================== /dns
DNS_PROVIDERS = {"cloudflare": ("1.1.1.1", "1.0.0.1"), "google": ("8.8.8.8", "8.8.4.4"), "quad9": ("9.9.9.9", "149.112.112.112")}
DNS_DOMAINS = ["google.com", "youtube.com", "amazon.com", "wikipedia.org", "reddit.com", "github.com", "discord.com",
               "twitch.tv", "spotify.com", "steampowered.com"]


def dns_query_packet(domain, qid):
    """Standard recursive A-record query (RFC 1035) built by hand - no dependencies."""
    q = b"".join(bytes([len(p)]) + p.encode("idna") for p in domain.strip(".").split(".")) + b"\x00"
    return struct.pack(">HHHHHH", qid, 0x0100, 1, 0, 0, 0) + q + struct.pack(">HH", 1, 1)


def _skip_name(data, off):
    jumps = 0
    while True:
        if off >= len(data):
            raise ValueError("truncated name")
        n = data[off]
        if n == 0:
            return off + 1
        if n & 0xC0 == 0xC0:          # compression pointer: name ends here
            return off + 2
        off += 1 + n
        jumps += 1
        if jumps > 128:
            raise ValueError("name loop")


def dns_parse(data, qid):
    """-> (rcode, [ipv4 strings]). Raises ValueError for a malformed / mismatched reply."""
    if len(data) < 12:
        raise ValueError("short reply")
    rid, flags, qd, an, _ns, _ar = struct.unpack(">HHHHHH", data[:12])
    if rid != qid:
        raise ValueError("id mismatch")
    if not flags & 0x8000:
        raise ValueError("not a response")
    off = 12
    for _ in range(qd):
        off = _skip_name(data, off) + 4
    ips = []
    for _ in range(an):
        off = _skip_name(data, off)
        rtype, _cls, _ttl, rdlen = struct.unpack(">HHIH", data[off:off + 10])
        off += 10
        if rtype == 1 and rdlen == 4:
            ips.append(socket.inet_ntoa(data[off:off + 4]))
        off += rdlen
    return flags & 0x000F, ips


def dns_time(server, domain, timeout=1.0, port=53):
    """-> (milliseconds, ips) or (None, error text)."""
    qid = random.randint(1, 0xFFFF)
    pkt = dns_query_packet(domain, qid)
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.settimeout(timeout)
        t0 = time.perf_counter()
        s.sendto(pkt, (server, port))
        while True:
            data, _ = s.recvfrom(2048)
            try:
                rcode, ips = dns_parse(data, qid)
            except ValueError:
                if time.perf_counter() - t0 > timeout:
                    return None, "timeout"
                continue
            ms = (time.perf_counter() - t0) * 1000
            if rcode != 0:
                return None, f"rcode {rcode}"
            return ms, ips
    except socket.timeout:
        return None, "timeout"
    except OSError as e:
        return None, str(e)[:60]
    finally:
        s.close()


def _pct(vals, p):
    v = sorted(vals)
    return v[min(len(v) - 1, max(0, math.ceil(p / 100 * len(v)) - 1))]


def dns_bench(servers, domains=None, port=53, timeout=1.0):
    """servers {label: ip} -> {label: {"ip","median","p90","fails","n"}} (resolvers tested in parallel)."""
    domains = domains or DNS_DOMAINS
    res = {}

    def work(label, ip):
        times, fails = [], 0
        for d in domains:
            ms, _ = dns_time(ip, d, timeout, port)
            if ms is None:
                fails += 1
            else:
                times.append(ms)
        res[label] = {"ip": ip, "times": times, "fails": fails, "n": len(domains),
                      "median": statistics.median(times) if times else None, "p90": _pct(times, 90) if times else None}

    ts = [threading.Thread(target=work, args=(k, v), daemon=True) for k, v in servers.items()]
    for t in ts:
        t.start()
    for t in ts:
        t.join(timeout * len(domains) + 5)
    return res


def _ps(cmd, timeout=15):
    try:
        p = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", cmd], capture_output=True,
                           text=True, timeout=timeout, creationflags=NO_WINDOW)
        return p.stdout.strip()
    except Exception:
        return ""


def active_dns():
    """{"idx","alias","servers":[...],"static":bool} for the adapter that carries the default route; None if unknown."""
    if IS_WIN:
        out = _ps(
            "$r = Get-NetRoute -DestinationPrefix 0.0.0.0/0 -ErrorAction SilentlyContinue | "
            "Sort-Object RouteMetric,InterfaceMetric | Select-Object -First 1; if (-not $r) { exit }; "
            "$a = Get-NetAdapter -InterfaceIndex $r.InterfaceIndex; "
            "$d = (Get-DnsClientServerAddress -InterfaceIndex $r.InterfaceIndex -AddressFamily IPv4).ServerAddresses; "
            "$s = (Get-ItemProperty \"HKLM:\\SYSTEM\\CurrentControlSet\\Services\\Tcpip\\Parameters\\Interfaces\\$($a.InterfaceGuid)\" "
            "-Name NameServer -ErrorAction SilentlyContinue).NameServer; "
            "[pscustomobject]@{idx=$r.InterfaceIndex; alias=$a.Name; servers=@($d); static=\"$s\"} | ConvertTo-Json -Compress")
        try:
            j = json.loads(out)
            servers = j.get("servers") or []
            servers = [servers] if isinstance(servers, str) else servers
            return {"idx": int(j["idx"]), "alias": j.get("alias") or "?", "servers": [x for x in servers if _ipv4(x)],
                    "static": bool((j.get("static") or "").strip())}
        except Exception:
            return None
    try:
        with open("/etc/resolv.conf", encoding="utf-8") as f:
            servers = [ln.split()[1] for ln in f if ln.startswith("nameserver") and len(ln.split()) > 1]
        return {"idx": None, "alias": "system", "servers": [x for x in servers if _ipv4(x)], "static": False}
    except OSError:
        return None


def _ipv4(x):
    try:
        import ipaddress
        return isinstance(ipaddress.ip_address(str(x)), ipaddress.IPv4Address)
    except ValueError:
        return False


def _elevated_ps(script):
    """Run a PowerShell script elevated (UAC prompt). Returns True if Windows launched it."""
    import base64
    import ctypes
    b64 = base64.b64encode(script.encode("utf-16-le")).decode()
    rc = ctypes.windll.shell32.ShellExecuteW(None, "runas", "powershell.exe",
                                             f"-NoProfile -WindowStyle Hidden -EncodedCommand {b64}", None, 0)
    return rc > 32


def _elevated_undo_cmd(script):
    import base64
    b64 = base64.b64encode(script.encode("utf-16-le")).decode()
    return ["powershell", "-NoProfile", "-Command",
            f"Start-Process powershell -Verb RunAs -WindowStyle Hidden -ArgumentList '-NoProfile -EncodedCommand {b64}'"]


def _dns_restore_script(info):
    if info["static"] and info["servers"]:
        lst = ",".join(f"'{s}'" for s in info["servers"] if _ipv4(s))
        return f"Set-DnsClientServerAddress -InterfaceIndex {int(info['idx'])} -ServerAddresses ({lst}); Clear-DnsClientCache"
    return f"Set-DnsClientServerAddress -InterfaceIndex {int(info['idx'])} -ResetServerAddresses; Clear-DnsClientCache"


def dns(args):
    rest, yes = _yes(args)
    a = rest.lower().split()
    if a and a[0] in ("set", "reset"):
        if a[0] == "set" and (len(a) < 2 or a[1] not in DNS_PROVIDERS):
            return _r("Usage: `/dns set cloudflare|google|quad9` - run `/dns` first to see which is fastest for you.")
        if not IS_WIN:
            return _r("Changing DNS from KaiYou is Windows-only. On Linux use your network manager (or /etc/resolv.conf).")
        info = active_dns()
        if not info or not info.get("idx"):
            return _r("Couldn't find your active network adapter.")
        cur = ", ".join(info["servers"]) or "none"
        mode = "set by you" if info["static"] else "automatic (from your router)"
        if a[0] == "set":
            new = DNS_PROVIDERS[a[1]]
            script = (f"Set-DnsClientServerAddress -InterfaceIndex {int(info['idx'])} -ServerAddresses "
                      f"('{new[0]}','{new[1]}'); Clear-DnsClientCache")
            what = f"DNS on **{info['alias']}** → {a[1].title()} ({new[0]}, {new[1]})"
        else:
            script = f"Set-DnsClientServerAddress -InterfaceIndex {int(info['idx'])} -ResetServerAddresses; Clear-DnsClientCache"
            what = f"DNS on **{info['alias']}** → automatic (router/ISP)"
        if not yes:
            return _confirm(f"Will change {what}.\nCurrently: {cur} ({mode}).\nWindows will ask for admin permission. "
                            "`/revert` puts the old servers back.", f"/dns {' '.join(a[:2])} yes")
        if not _elevated_ps(script):
            return _r("Windows didn't run it (the admin prompt was cancelled?). Nothing changed.")
        from kaiyou import journal
        jid = journal.record("dns", f"{what.replace('**', '')} (was {cur}, {mode})",
                             {"type": "command", "cmd": _elevated_undo_cmd(_dns_restore_script(info))})
        return _r(f"Done - {what} (approve the Windows prompt if it's waiting). Undo any time: `/revert {jid}` "
                  "(asks for admin again).")
    # benchmark (default)
    info = active_dns()
    servers = {}
    for i, ip in enumerate((info or {}).get("servers", [])[:2]):
        if ip not in {x for v in DNS_PROVIDERS.values() for x in v}:
            servers[f"Current #{i + 1}"] = ip
    for k, v in DNS_PROVIDERS.items():
        servers[k.title()] = v[0]
    res = dns_bench(servers)
    rows = []
    for k in servers:
        r = res.get(k) or {"ip": servers[k], "median": None, "p90": None, "fails": len(DNS_DOMAINS), "n": len(DNS_DOMAINS)}
        med = f"{r['median']:.0f} ms" if r["median"] is not None else "-"
        p90 = f"{r['p90']:.0f} ms" if r["p90"] is not None else "-"
        rows.append(f"| {k} | {r['ip']} | {med} | {p90} | {r['fails']}/{r['n']} |")
    ok = {k: v for k, v in res.items() if v["median"] is not None and v["fails"] <= 2}
    text = ["## DNS benchmark (10 popular sites each)", "| Resolver | IP | Median | 90th pct | Failed |",
            "|---|---|---|---|---|"] + rows
    if info:
        text.append(f"\nYour adapter **{info['alias']}** uses: {', '.join(info['servers']) or 'unknown'} "
                    f"({'set manually' if info['static'] else 'automatic'}).")
    cur = [v for k, v in ok.items() if k.startswith("Current")]
    pub = {k: v for k, v in ok.items() if not k.startswith("Current")}
    if pub:
        best_k = min(pub, key=lambda k: pub[k]["median"])
        best = pub[best_k]
        base = min((c["median"] for c in cur), default=None)
        if base is None:
            text.append(f"\nFastest public resolver here: **{best_k}** ({best['median']:.0f} ms).")
        elif base - best["median"] > 15:
            text.append(f"\n**{best_k} is {base - best['median']:.0f} ms faster** per lookup than your current DNS. "
                        f"Switch with `/dns set {best_k.lower()}` (undoable with /revert).")
        else:
            text.append("\nYour current DNS is within 15 ms of the best - **no need to change anything.**")
    text.append("DNS speed only affects how fast a site *starts* loading - not download speed or game ping.")
    return _r("\n".join(text))


# ================================================================== /shadercache
def shader_dirs():
    out = []
    la = os.environ.get("LOCALAPPDATA")
    if la:
        low = os.path.join(os.path.dirname(la), "LocalLow")
        out += [("NVIDIA DirectX", os.path.join(la, "NVIDIA", "DXCache")),
                ("NVIDIA OpenGL/Vulkan", os.path.join(la, "NVIDIA", "GLCache")),
                ("NVIDIA DirectX (new drivers)", os.path.join(low, "NVIDIA", "PerDriverVersion", "DXCache")),
                ("NVIDIA OpenGL/Vulkan (new drivers)", os.path.join(low, "NVIDIA", "PerDriverVersion", "GLCache")),
                ("Windows DirectX", os.path.join(la, "D3DSCache")),
                ("AMD DirectX", os.path.join(la, "AMD", "DxCache")), ("AMD DX12", os.path.join(la, "AMD", "DxcCache")),
                ("AMD Vulkan", os.path.join(la, "AMD", "VkCache")), ("Intel", os.path.join(la, "Intel", "ShaderCache"))]
    if not IS_WIN:
        h = os.path.expanduser("~")
        out += [("NVIDIA GL (Linux)", os.path.join(h, ".cache", "nvidia", "GLCache")),
                ("NVIDIA compute (Linux)", os.path.join(h, ".nv", "ComputeCache")),
                ("Mesa (Linux)", os.path.join(h, ".cache", "mesa_shader_cache"))]
    return [(lbl, p) for lbl, p in out if os.path.isdir(p)]


def _tree_size(p, budget=5.0):
    total, n, t0 = 0, 0, time.time()
    for root, _dirs, files in os.walk(p):
        for f in files:
            try:
                total += os.path.getsize(os.path.join(root, f))
                n += 1
            except OSError:
                pass
        if time.time() - t0 > budget:
            break
    return total, n


def shadercache(args):
    rest, yes = _yes(args)
    dirs = shader_dirs()
    sizes = [(lbl, p) + _tree_size(p) for lbl, p in dirs]
    total = sum(s[2] for s in sizes)
    if not sizes:
        return _r("No GPU shader caches found on this PC (nothing to do).")
    table = "\n".join(f"- **{lbl}**: {_human(sz)} ({n} files) `{p}`" for lbl, p, sz, n in sizes)
    why = ("Shader caches hold compiled shaders so games don't stutter compiling them again. Clearing helps with "
           "stutter, glitches or crashes **after a GPU driver update** or a corrupted cache. Downside: each game "
           "recompiles once (a bit of stutter / longer first load), then it's smooth again.")
    if not rest.lower().startswith("clear"):
        return _r(f"## GPU shader caches - {_human(total)}\n{table}\n\n{why}\n\n`/shadercache clear` to reset them.")
    if not yes:
        return _confirm(f"## Clear shader caches ({_human(total)})\n{table}\n\n{why}\n\n**Close your games and "
                        "launchers first.** Files are moved to `~/KaiYou/quarantine` (not deleted) so `/revert` can put "
                        "them back; `/quarantine empty yes` frees the space for good.", "/shadercache clear yes")
    qroot = _dir("quarantine", "shadercache-" + time.strftime("%Y%m%d-%H%M%S"))
    pairs, moved, locked = [], 0, 0
    for lbl, p, _sz, _n in sizes:
        dest = os.path.join(qroot, _slug(lbl))
        for name in os.listdir(p):
            src, dst = os.path.join(p, name), os.path.join(dest, name)
            try:
                os.makedirs(dest, exist_ok=True)
                shutil.move(src, dst)
                pairs.append([dst, src])
                moved += _tree_size(dst)[0] if os.path.isdir(dst) else os.path.getsize(dst)
            except (OSError, shutil.Error):
                locked += 1           # in use by a running game/driver - skip it
    if pairs:
        from kaiyou import journal
        jid = journal.record("shadercache", f"Cleared GPU shader caches ({_human(moved)} moved to quarantine)",
                             {"type": "moves", "pairs": pairs})
        msg = (f"Cleared {_human(moved)} of shader cache. Games will rebuild what they need on next launch. "
               f"Undo: `/revert {jid}` · Free the space: `/quarantine empty yes`.")
    else:
        msg = "Nothing could be moved."
    if locked:
        msg += f"\n{locked} item(s) were in use (a game or the driver has them open) and were skipped - close games and retry."
    return _r(msg)


# ================================================================== /units
_PFX = {"Y": 1e24, "Z": 1e21, "E": 1e18, "P": 1e15, "T": 1e12, "G": 1e9, "M": 1e6, "k": 1e3, "h": 1e2, "da": 1e1,
        "d": 1e-1, "c": 1e-2, "m": 1e-3, "u": 1e-6, "n": 1e-9, "p": 1e-12, "f": 1e-15}
_BIN = {"Ki": 2 ** 10, "Mi": 2 ** 20, "Gi": 2 ** 30, "Ti": 2 ** 40, "Pi": 2 ** 50}
_FTLBF = 1.3558179483314004
UNITS = {
    "length": {"m": 1, "in": 0.0254, "inch": 0.0254, "inches": 0.0254, '"': 0.0254, "ft": 0.3048, "foot": 0.3048,
               "feet": 0.3048, "'": 0.3048, "yd": 0.9144, "mi": 1609.344, "mile": 1609.344, "miles": 1609.344,
               "nmi": 1852, "mil": 2.54e-5, "thou": 2.54e-5, "angstrom": 1e-10, "Å": 1e-10},
    "mass": {"g": 1e-3, "t": 1000, "tonne": 1000, "lb": 0.45359237, "lbm": 0.45359237, "lbs": 0.45359237,
             "oz": 0.028349523125, "ton": 907.18474, "slug": 14.59390294, "st": 6.35029318},
    "force": {"N": 1, "lbf": 4.4482216152605, "kip": 4448.2216152605, "kgf": 9.80665, "dyn": 1e-5, "ozf": 0.27801385},
    "pressure": {"Pa": 1, "bar": 1e5, "atm": 101325, "psi": 6894.757293168361, "ksi": 6894757.293168361,
                 "torr": 101325 / 760, "mmHg": 133.322387415, "inHg": 3386.389, "psf": 47.88025898, "inH2O": 249.08891},
    "energy": {"J": 1, "cal": 4.184, "Cal": 4184, "Wh": 3600, "eV": 1.602176634e-19, "BTU": 1055.05585262,
               "Btu": 1055.05585262, "erg": 1e-7, "ftlbf": _FTLBF, "lbfft": _FTLBF, "Nm": 1, "therm": 105505585.262},
    "power": {"W": 1, "hp": 745.6998715822702, "PS": 735.49875, "BTU/h": 0.29307107017, "Btu/h": 0.29307107017,
              "BTU/hr": 0.29307107017, "ftlbf/s": _FTLBF},
    "speed": {"m/s": 1, "km/h": 1 / 3.6, "kph": 1 / 3.6, "kmh": 1 / 3.6, "mph": 0.44704, "ft/s": 0.3048,
              "knot": 1852 / 3600, "knots": 1852 / 3600, "kn": 1852 / 3600, "kt": 1852 / 3600, "in/s": 0.0254},
    "time": {"s": 1, "sec": 1, "min": 60, "h": 3600, "hr": 3600, "hour": 3600, "hours": 3600, "day": 86400,
             "days": 86400, "week": 604800, "yr": 31557600, "year": 31557600},
    "data": {"B": 1, "byte": 1, "bytes": 1, "b": 0.125, "bit": 0.125, "bits": 0.125, "KB": 1000, "Kb": 125},
    "datarate": {"B/s": 1, "Bps": 1, "bps": 0.125, "b/s": 0.125},
    "frequency": {"Hz": 1, "rpm": 1 / 60, "rps": 1, "rad/s": 1 / (2 * math.pi)},
    "torque": {"Nm": 1, "ftlbf": _FTLBF, "lbfft": _FTLBF, "inlbf": 0.1129848290276167, "lbfin": 0.1129848290276167,
               "ozfin": 0.00706155181, "kgfm": 9.80665, "kgfcm": 0.0980665},
    "area": {"m2": 1, "ft2": 0.09290304, "sqft": 0.09290304, "in2": 0.00064516, "sqin": 0.00064516,
             "yd2": 0.83612736, "acre": 4046.8564224, "acres": 4046.8564224, "ac": 4046.8564224, "ha": 1e4,
             "hectare": 1e4, "mi2": 2589988.110336, "sqmi": 2589988.110336},
    "volume": {"m3": 1, "L": 1e-3, "l": 1e-3, "liter": 1e-3, "litre": 1e-3, "cc": 1e-6, "in3": 1.6387064e-5,
               "cuin": 1.6387064e-5, "ft3": 0.028316846592, "cuft": 0.028316846592, "gal": 3.785411784e-3,
               "impgal": 4.54609e-3, "qt": 9.46352946e-4, "pt": 4.73176473e-4, "cup": 2.365882365e-4,
               "floz": 2.95735295625e-5, "tbsp": 1.478676478125e-5, "tsp": 4.92892159375e-6, "bbl": 0.158987294928},
}
_PREFIXABLE = {"length": {"m": 1}, "mass": {"g": 1}, "force": {"N": 1}, "pressure": {"Pa": 1, "bar": 1},
               "energy": {"J": 1, "Wh": 1, "eV": 1, "cal": 1}, "power": {"W": 1}, "frequency": {"Hz": 1},
               "time": {"s": 1}, "data": {"B": 1, "b": 1, "bit": 1}, "datarate": {"bps": 1, "B/s": 1, "b/s": 1, "Bps": 1},
               "torque": {"Nm": 1}, "area": {"m2": 2}, "volume": {"m3": 3, "L": 1, "l": 1}}
_BINARY_OK = {"data", "datarate"}
TEMPS = {"c": "C", "celsius": "C", "f": "F", "fahrenheit": "F", "k": "K", "kelvin": "K", "r": "R", "rankine": "R"}


def _norm_unit(u):
    u = u.strip().replace("µ", "u").replace("μ", "u").replace("²", "2").replace("³", "3").replace("^", "")
    u = re.sub(r"(?<=[A-Za-z])\.(?=[A-Za-z])", "", u)
    u = re.sub(r"[\s·*\-]", "", u)
    u = re.sub(r"^sq(?=[a-z])", "sq", u)
    return u


def unit_lookup(u):
    """-> {dim: factor_to_SI} for a unit string, or {'temperature': 'C'|'F'|'K'|'R'}."""
    raw = _norm_unit(u)
    t = raw.replace("°", "")
    t = t[3:] if t.lower().startswith("deg") else t
    if t.lower() in TEMPS and (raw.startswith("°") or t in ("C", "F", "K", "R", "c", "f") or len(t) > 1):
        return {"temperature": TEMPS[t.lower()]}
    raw = raw.replace("°", "")
    hits = {dim: tab[raw] for dim, tab in UNITS.items() if raw in tab}
    if hits:
        return hits
    for dim, bases in _PREFIXABLE.items():
        for base, power in bases.items():
            if raw.endswith(base) and len(raw) > len(base):
                p = raw[:-len(base)]
                f = UNITS[dim][base]
                if p in _PFX:
                    hits[dim] = f * _PFX[p] ** power
                elif p in _BIN and dim in _BINARY_OK:
                    hits[dim] = f * _BIN[p]
    if hits:
        return hits
    low = raw.lower()
    cands = {}
    for dim, tab in UNITS.items():
        for k, v in tab.items():
            if k.lower() == low:
                cands.setdefault(dim, set()).add(v)
    if cands and all(len(v) == 1 for v in cands.values()):
        return {d: next(iter(v)) for d, v in cands.items()}
    return {}


def _to_k(v, u):
    return {"C": v + 273.15, "F": (v - 32) * 5 / 9 + 273.15, "K": v, "R": v * 5 / 9}[u]


def _from_k(k, u):
    return {"C": k - 273.15, "F": (k - 273.15) * 9 / 5 + 32, "K": k, "R": k * 9 / 5}[u]


def convert(value, frm, to):
    """-> (result, dimension). Raises ValueError with a friendly message."""
    a, b = unit_lookup(frm), unit_lookup(to)
    if not a:
        raise ValueError(f"I don't know the unit '{frm}'")
    if not b:
        raise ValueError(f"I don't know the unit '{to}'")
    if "temperature" in a and "temperature" in b:
        return _from_k(_to_k(value, a["temperature"]), b["temperature"]), "temperature"
    common = [d for d in a if d in b and d != "temperature"]
    if not common:
        raise ValueError(f"Can't convert {', '.join(a)} ({frm}) to {', '.join(b)} ({to})")
    d = "torque" if "torque" in common and ("torque" in a and len(a) == 1 or "torque" in b and len(b) == 1) else common[0]
    return value * a[d] / b[d], d


def _num(v):
    if v == 0:
        return "0"
    if 1e-4 <= abs(v) < 1e12:
        s = format(v, ",.6g")
        return s
    return format(v, ".6e")


def units(args):
    s = (args or "").strip()
    m = re.match(r"^\s*([-+]?[\d,]*\.?\d+(?:e[-+]?\d+)?)\s*(.+?)\s+(?:to|in|into|->|=>|as)\s+(.+?)\s*$", s, re.I)
    if not m:
        m2 = re.match(r"^\s*([-+]?[\d,]*\.?\d+(?:e[-+]?\d+)?)\s*(.+?)\s*$", s, re.I)
        if m2:
            v, u = float(m2.group(1).replace(",", "")), m2.group(2)
            dims = unit_lookup(u)
            if dims:
                dim = next(iter(dims))
                if dim == "temperature":
                    outs = [f"{_num(convert(v, u, t)[0])} °{t}" if t != "K" else f"{_num(convert(v, u, t)[0])} K"
                            for t in ("C", "F", "K")]
                else:
                    outs = []
                    for k in list(UNITS[dim])[:10]:
                        try:
                            outs.append(f"{_num(convert(v, u, k)[0])} {k}")
                        except ValueError:
                            pass
                return _r(f"**{_num(v)} {u}** = " + " · ".join(outs))
        return _r("Usage: `/units 30 psi to kPa` · `/units 212 F to C` · `/units 50 Nm to lbf·ft` · `/units 1 TB to GiB` · "
                  "`/units 120 km/h to mph`. SI prefixes work on everything (kN, MPa, mm, GHz, kWh, µs...).")
    v, frm, to = float(m.group(1).replace(",", "")), m.group(2), m.group(3)
    try:
        out, dim = convert(v, frm, to)
    except ValueError as e:
        return _r(f"{e}. Try `/units` for examples.")
    extra = ""
    if dim != "temperature":
        one, _ = convert(1, frm, to)
        extra = f"\n1 {frm} = {_num(one)} {to}  ({dim})"
    elif abs(v) < 1e9:
        extra = "\n(temperature - offsets handled, not just the scale)"
    if dim == "data" and re.search(r"[KMGT]B$", frm) and re.search(r"[KMGT]iB$", to):
        extra += "\nDrive makers use GB (1000³ bytes); Windows shows GiB (1024³) but labels it 'GB' - that's the 'missing' space."
    return _r(f"**{_num(v)} {frm} = {_num(out)} {to}**{extra}")


# ================================================================== /cite
_MONTHS = ["Jan.", "Feb.", "Mar.", "Apr.", "May", "Jun.", "Jul.", "Aug.", "Sep.", "Oct.", "Nov.", "Dec."]
_MONTHS_FULL = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October",
                "November", "December"]


def _http_get(url, timeout=12, limit=600_000, accept="*/*"):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": accept})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        data = r.read(limit)
        charset = r.headers.get_content_charset() if hasattr(r, "headers") and r.headers else None
    return data.decode(charset or "utf-8", errors="replace")


def _initials(given):
    parts = re.split(r"[\s]+", (given or "").strip())
    out = []
    for p in parts:
        if not p:
            continue
        sub = [x for x in p.split("-") if x]
        out.append("-".join(x[0].upper() + "." for x in sub))
    return " ".join(out)


def _date_parts(msg):
    for k in ("published-print", "published-online", "issued", "published", "created"):
        dp = (msg.get(k) or {}).get("date-parts")
        if dp and dp[0] and dp[0][0]:
            return dp[0]
    return []


def format_crossref(msg):
    """Crossref 'message' -> (apa, ieee)."""
    title = re.sub(r"\s+", " ", (msg.get("title") or ["Untitled"])[0]).strip()
    title = re.sub(r"<[^>]+>", "", title)
    authors = [a for a in msg.get("author", []) if a.get("family") or a.get("name")]
    journal = (msg.get("container-title") or [""])[0]
    short = (msg.get("short-container-title") or [journal])[0] or journal
    vol, issue, pages = msg.get("volume"), msg.get("issue"), (msg.get("page") or "").replace("-", "–")
    doi = msg.get("DOI", "")
    dp = _date_parts(msg)
    year = str(dp[0]) if dp else "n.d."
    typ = msg.get("type", "journal-article")
    publisher = msg.get("publisher", "")

    # APA 7
    def apa_name(a):
        return a["name"] if a.get("name") and not a.get("family") else f"{a['family']}, {_initials(a.get('given'))}".strip(", ")
    names = [apa_name(a) for a in authors]
    if len(names) > 20:
        names = names[:19] + ["..."] + [names[-1]]
    if not names:
        apa_auth = ""
    elif len(names) == 1:
        apa_auth = names[0]
    else:
        apa_auth = ", ".join(names[:-1]) + (", " if names[-2] != "..." else " ") + "& " + names[-1]
    apa_auth = apa_auth.replace("..., & ", "... ")
    url = f"https://doi.org/{doi}" if doi else msg.get("URL", "")
    t_end = "" if title.endswith(("?", "!", ".")) else "."
    if typ in ("book", "monograph", "edited-book"):
        apa = f"{apa_auth} ({year}). *{title}*{t_end} {publisher}. {url}".strip()
    else:
        src = f"*{journal}*" if journal else ""
        if vol:
            src += f", *{vol}*" + (f"({issue})" if issue else "")
        if pages:
            src += f", {pages}"
        apa = f"{apa_auth} ({year}). {title}{t_end} {src}. {url}".replace(" . ", " ").strip()
    if not apa_auth:
        apa = apa.lstrip()

    # IEEE
    def ieee_name(a):
        return a["name"] if a.get("name") and not a.get("family") else f"{_initials(a.get('given'))} {a['family']}".strip()
    inames = [ieee_name(a) for a in authors]
    if len(inames) > 6:
        ia = inames[0] + " *et al.*"
    elif len(inames) > 2:
        ia = ", ".join(inames[:-1]) + ", and " + inames[-1]
    else:
        ia = " and ".join(inames)
    when = (f"{_MONTHS[dp[1] - 1]} " if len(dp) > 1 and 1 <= dp[1] <= 12 else "") + (str(dp[0]) if dp else "")
    if typ in ("book", "monograph", "edited-book"):
        ieee = f"{ia}, *{title}*. {publisher}, {year}" + (f", doi: {doi}." if doi else ".")
    else:
        bits = [f'{ia}, "{title}," *{short}*' if ia else f'"{title}," *{short}*']
        if typ == "proceedings-article":
            bits = [f'{ia}, "{title}," in *{journal}*']
        if vol:
            bits.append(f"vol. {vol}")
        if issue:
            bits.append(f"no. {issue}")
        if pages:
            bits.append(("pp. " if "–" in pages else "p. ") + pages)
        if when:
            bits.append(when)
        ieee = ", ".join(bits) + (f", doi: {doi}." if doi else ".")
    return apa, ieee


class _Meta:
    def __init__(self):
        self.meta, self.title = {}, ""


def parse_html_meta(html):
    from html.parser import HTMLParser
    res = _Meta()

    class P(HTMLParser):
        in_title = False

        def handle_starttag(self, tag, attrs):
            a = {k.lower(): (v or "") for k, v in attrs}
            if tag == "meta":
                key = (a.get("property") or a.get("name") or a.get("itemprop") or "").lower()
                if key and a.get("content") and key not in res.meta:
                    res.meta[key] = a["content"].strip()
            elif tag == "title":
                self.in_title = True

        def handle_endtag(self, tag):
            if tag == "title":
                self.in_title = False

        def handle_data(self, data):
            if self.in_title and len(res.title) < 300:
                res.title += data

    try:
        P().feed(html)
    except Exception:
        pass
    return res.meta, re.sub(r"\s+", " ", res.title).strip()


def format_web(url, meta, title, accessed=None):
    accessed = accessed or date.today()
    t = meta.get("citation_title") or meta.get("og:title") or meta.get("twitter:title") or title or url
    site = meta.get("og:site_name") or urllib.parse.urlparse(url).netloc.replace("www.", "")
    author = meta.get("citation_author") or meta.get("author") or meta.get("article:author") or ""
    if author.startswith("http"):
        author = ""
    raw_date = (meta.get("citation_publication_date") or meta.get("article:published_time") or meta.get("date") or
                meta.get("dc.date") or meta.get("datepublished") or "")
    d = None
    m = re.match(r"(\d{4})[-/](\d{1,2})(?:[-/](\d{1,2}))?", raw_date)
    if m:
        d = (int(m.group(1)), int(m.group(2)), int(m.group(3) or 0))
    if d:
        apa_date = f"{d[0]}, {_MONTHS_FULL[d[1] - 1]}" + (f" {d[2]}" if d[2] else "") if 1 <= d[1] <= 12 else str(d[0])
    else:
        apa_date = "n.d."
    if author:
        parts = author.split()
        apa_a = f"{parts[-1]}, {_initials(' '.join(parts[:-1]))}" if len(parts) > 1 else author
        ieee_a = f"{_initials(' '.join(parts[:-1]))} {parts[-1]}" if len(parts) > 1 else author
    else:
        apa_a, ieee_a = site, site
    apa = (f"{apa_a} ({apa_date}). *{t}*. {site}. {url}" if author else f"{site}. ({apa_date}). *{t}*. {url}")
    acc = f"{_MONTHS[accessed.month - 1]} {accessed.day}, {accessed.year}"
    ieee = f'{ieee_a}, "{t}," {site}. Accessed: {acc}. [Online]. Available: {url}'
    return apa, ieee


def cite(args):
    s = (args or "").strip()
    bib = os.path.join(_home(), "exports", "citations.md")
    if s.lower() == "list":
        try:
            with open(bib, encoding="utf-8") as f:
                return _r("## Your citations\n" + f.read()[-8000:] + f"\n\nFile: `{bib}`")
        except OSError:
            return _r("No citations saved yet. `/cite 10.1109/5.771073`")
    if not s:
        return _r("Usage: `/cite 10.1038/nature14539` or `/cite https://doi.org/...` or `/cite <any web page URL>`. "
                  "Gives APA 7 and IEEE, and keeps a running list (`/cite list`).")
    doi_m = re.search(r"(10\.\d{4,9}/[^\s\"<>]+)", s)
    try:
        if doi_m:
            doi = doi_m.group(1).rstrip(".,;)")
            data = json.loads(_http_get("https://api.crossref.org/works/" + urllib.parse.quote(doi, safe="/()._-;:"),
                                        accept="application/json"))
            apa, ieee = format_crossref(data["message"])
            src = f"DOI {doi} (Crossref)"
        elif re.match(r"https?://", s):
            html = _http_get(s, limit=400_000, accept="text/html")
            meta, title = parse_html_meta(html)
            if meta.get("citation_doi"):
                return cite(meta["citation_doi"])
            apa, ieee = format_web(s, meta, title)
            src = s
        else:
            return _r("That doesn't look like a DOI (10.xxxx/...) or a URL.")
    except (urllib.error.URLError, socket.timeout, TimeoutError, ConnectionError) as e:
        reason = getattr(e, "reason", e)
        if isinstance(e, urllib.error.HTTPError) and e.code == 404:
            return _r("Crossref doesn't know that DOI - check it for typos (DOIs from some publishers are registered "
                      "with DataCite instead; try the doi.org URL).")
        return _r(f"Couldn't reach the internet ({reason}). Citations need one lookup online.\n\nTemplate meanwhile:\n"
                  "- APA: Author, A. A. (Year). Title of the article. *Journal*, *vol*(issue), pages. https://doi.org/...\n"
                  "- IEEE: A. A. Author, \"Title,\" *Abbrev. Journal*, vol. x, no. x, pp. xx–xx, Mon. Year, doi: ...")
    except (ValueError, KeyError) as e:
        return _r(f"Got an unexpected reply for that lookup ({e}).")
    try:
        os.makedirs(os.path.dirname(bib), exist_ok=True)
        with open(bib, "a", encoding="utf-8") as f:
            f.write(f"- APA: {apa}\n  IEEE: {ieee}\n")
    except OSError:
        pass
    return _r(f"## Citation - {src}\n**APA 7**\n> {apa}\n\n**IEEE**\n> {ieee}\n\n"
              "Check capitalization against your style guide (APA uses sentence case for article titles). "
              f"Saved to `{bib}` (`/cite list`).")


# ================================================================== /speedtest
SPEED_HOST = "speed.cloudflare.com"


def _tcp_latency(host, n=5):
    ip = socket.gethostbyname(host)
    times = []
    for _ in range(n):
        t0 = time.perf_counter()
        try:
            c = socket.create_connection((ip, 443), timeout=3)
            times.append((time.perf_counter() - t0) * 1000)
            c.close()
        except OSError:
            pass
    return times


def _download(total=25_000_000, streams=4):
    per = total // streams
    marks = []

    def work():
        try:
            with urllib.request.urlopen(urllib.request.Request(
                    f"https://{SPEED_HOST}/__down?bytes={per}", headers={"User-Agent": UA}), timeout=30) as r:
                got, first = 0, None
                while got < per + 65536:
                    chunk = r.read(262144)
                    if not chunk:
                        break
                    if first is None:
                        first = time.perf_counter()
                    got += len(chunk)
                marks.append((first or time.perf_counter(), time.perf_counter(), got))
        except Exception:
            pass

    ts = [threading.Thread(target=work, daemon=True) for _ in range(streams)]
    for t in ts:
        t.start()
    for t in ts:
        t.join(60)
    if not marks:
        return None, 0
    got = sum(m[2] for m in marks)
    secs = max(m[1] for m in marks) - min(m[0] for m in marks)
    return (got * 8 / max(secs, 1e-3) / 1e6), got


def _upload(total=10_000_000, streams=2):
    per = total // streams
    body = b"0" * per
    marks = []

    def work():
        try:
            req = urllib.request.Request(f"https://{SPEED_HOST}/__up", data=body, method="POST",
                                         headers={"User-Agent": UA, "Content-Type": "application/octet-stream"})
            t0 = time.perf_counter()
            with urllib.request.urlopen(req, timeout=60) as r:
                r.read(1024)
            marks.append((t0, time.perf_counter(), per))
        except Exception:
            pass

    ts = [threading.Thread(target=work, daemon=True) for _ in range(streams)]
    for t in ts:
        t.start()
    for t in ts:
        t.join(90)
    if not marks:
        return None, 0
    sent = sum(m[2] for m in marks)
    secs = max(m[1] for m in marks) - min(m[0] for m in marks)
    return (sent * 8 / max(secs, 1e-3) / 1e6), sent


def speedtest(args):
    hist = _jload("speedtest.json", [])
    if (args or "").strip().lower() == "history":
        if not hist:
            return _r("No speed tests yet - run `/speedtest`.")
        rows = [f"| {datetime.fromtimestamp(h['time']).strftime('%b %d %H:%M')} | {h.get('down') or 0:.0f} | "
                f"{h.get('up') or 0:.0f} | {h.get('ping') or 0:.0f} |" for h in hist[-15:]]
        return _r("## Speed test history\n| When | Down Mbps | Up Mbps | Ping ms |\n|---|---|---|---|\n" + "\n".join(rows))
    try:
        lat = _tcp_latency(SPEED_HOST)
    except OSError as e:
        return _r(f"No internet connection ({e}).")
    down, dbytes = _download()
    up, ubytes = _upload()
    if down is None and up is None:
        return _r("Couldn't reach the Cloudflare speed test server (offline, or blocked by a firewall/VPN?).")
    ping = statistics.median(lat) if lat else None
    jitter = statistics.mean(abs(a - b) for a, b in zip(lat, lat[1:])) if len(lat) > 1 else None
    rec = {"time": time.time(), "down": down, "up": up, "ping": ping, "jitter": jitter}
    hist = (hist + [rec])[-50:]
    _jsave("speedtest.json", hist)
    lines = ["## Speed test (Cloudflare)",
             f"- **Download:** {down:.0f} Mbps" if down else "- Download: failed",
             f"- **Upload:** {up:.0f} Mbps" if up else "- Upload: failed",
             (f"- **Latency:** {ping:.0f} ms" + (f" (jitter {jitter:.1f} ms)" if jitter is not None else "")) if ping else "- Latency: n/a",
             f"\nUsed {(dbytes + ubytes) / 1e6:.0f} MB of data. Latency = TCP connect time to the nearest Cloudflare server."]
    if down:
        lines.append(f"A 1 GB game update takes about {8000 / down / 60:.1f} min at this speed; "
                     f"a 50 MB sample pack about {400 / down:.0f} s.")
    if len(hist) >= 4 and down:
        avg = statistics.mean(h["down"] for h in hist[:-1] if h.get("down"))
        if down < avg * 0.6:
            lines.append(f"**Slower than your usual ~{avg:.0f} Mbps** - try a wired connection, pause downloads/cloud sync, "
                         "or restart the router.")
    lines.append("`/speedtest history` shows past results.")
    return _r("\n".join(lines))


# ================================================================== /focus
def _focus_load():
    d = _jload("focus.json", {})
    return {"active": d.get("active"), "sessions": d.get("sessions", [])}


def _focus_end(st, now, auto=False):
    a = st["active"]
    mins = (now - a["start"]) / 60
    if auto:
        mins = min(mins, a["planned"])
    rec = {"start": a["start"], "end": now, "minutes": round(max(0.0, mins), 1), "type": a["type"], "planned": a["planned"]}
    if rec["minutes"] >= 1:
        st["sessions"].append(rec)
    st["active"] = None
    return rec


def focus_stats(sessions, now=None):
    now = now or time.time()
    today = datetime.fromtimestamp(now).date()
    week_start = today - timedelta(days=6)
    t, w = {}, {}
    days = set()
    for s in sessions:
        d = datetime.fromtimestamp(s["start"]).date()
        days.add(d)
        if d == today:
            t[s["type"]] = t.get(s["type"], 0) + s["minutes"]
        if week_start <= d <= today:
            w[s["type"]] = w.get(s["type"], 0) + s["minutes"]
    streak, d = 0, today if today in days else today - timedelta(days=1)
    while d in days:
        streak += 1
        d -= timedelta(days=1)
    return {"today": t, "week": w, "streak": streak}


def focus(args, now=None):
    now = now or time.time()
    st = _focus_load()
    a = (args or "").lower().split()
    if a[:1] == ["stop"] or a[:1] == ["done"]:
        if not st["active"]:
            return _r("No focus session running. `/focus 25 music` starts one.")
        rec = _focus_end(st, now)
        _jsave("focus.json", st)
        return _r(f"Logged **{rec['minutes']:.0f} min** of {rec['type']}." + (" (Under a minute - not counted.)" if rec["minutes"] < 1 else "")
                  + " Take a 5-minute break. `/focus stats` for your totals.")
    if a[:1] == ["stats"]:
        s = focus_stats(st["sessions"], now)
        fmt = lambda d: ", ".join(f"{k} {v:.0f} min" for k, v in sorted(d.items(), key=lambda x: -x[1])) or "nothing yet"
        tot_w = sum(s["week"].values())
        return _r(f"## Focus\n- **Today:** {fmt(s['today'])}\n- **Last 7 days:** {fmt(s['week'])} "
                  f"(total {tot_w / 60:.1f} h)\n- **Streak:** {s['streak']} day(s) in a row\n"
                  f"- Sessions logged: {len(st['sessions'])}")
    if st["active"]:
        act = st["active"]
        el = (now - act["start"]) / 60
        if el >= act["planned"]:
            rec = _focus_end(st, now, auto=True)
            _jsave("focus.json", st)
            if not a:
                return _r(f"Your {rec['type']} session finished - logged {rec['minutes']:.0f} min. Start another: `/focus`")
        else:
            return _r(f"**{act['type']}** session: {el:.0f} of {act['planned']} min done ({act['planned'] - el:.0f} left). "
                      "`/focus stop` to end early.")
    planned = next((int(x) for x in a if x.isdigit()), 25)
    planned = max(5, min(planned, 180))
    kind = next((x for x in a if not x.isdigit()), "study")[:24]
    st["active"] = {"start": now, "planned": planned, "type": kind}
    _jsave("focus.json", st)
    return _r(f"Focus on **{kind}** for **{planned} min** - started {datetime.fromtimestamp(now).strftime('%I:%M %p')}.\n"
              f"Run `/timer {planned}m` for a beep at the end. Phone away, one tab, go. `/focus stop` when you're done.")


# ================================================================== /flpbackup
def _fl_project_dirs():
    docs = os.path.join(os.path.expanduser("~"), "Documents")
    cands = [os.path.join(docs, "Image-Line", "FL Studio", "Projects"),
             os.path.join(docs, "Image-Line", "Data", "FL Studio", "Projects")]
    return [c for c in cands if os.path.isdir(c)]


def _flp_files(roots, cap=20000):
    out = []
    for root in roots:
        for dp, dirs, files in os.walk(root):
            dirs[:] = [d for d in dirs if d.lower() not in ("backup", "backups")]   # FL's own autosaves
            for f in files:
                if f.lower().endswith(".flp"):
                    p = os.path.join(dp, f)
                    try:
                        st = os.stat(p)
                    except OSError:
                        continue
                    if st.st_size < 200 * 1024 * 1024:
                        out.append((p, os.path.relpath(p, root), st.st_size, st.st_mtime, root))
                if len(out) >= cap:
                    return out
    return out


def flpbackup(args):
    import zipfile
    a = (args or "").strip()
    bdir = _dir("backups", "flp")
    state = _jload("flpbackup.json", {})
    keep = None
    m = re.search(r"keep=(\d+)", a)
    if m:
        keep = int(m.group(1)); a = (a[:m.start()] + a[m.end():]).strip()
    zips = sorted(f for f in os.listdir(bdir) if f.startswith("flp-") and f.endswith(".zip"))
    if a.lower() == "list":
        if not zips:
            return _r("No FLP backups yet - `/flpbackup`.")
        tot = sum(os.path.getsize(os.path.join(bdir, z)) for z in zips)
        return _r(f"## FLP backups ({len(zips)}, {_human(tot)})\n" + "\n".join(
            f"- {z} ({_human(os.path.getsize(os.path.join(bdir, z)))})" for z in zips[-15:]) +
                  f"\n\nFolder: `{bdir}` - open a zip and drag the .flp back into FL Studio to restore.")
    roots = [os.path.expanduser(p) for p in _split_paths(a)] if a else (state.get("roots") or _fl_project_dirs())
    roots = [r for r in roots if os.path.isdir(r)]
    if not roots:
        return _r("Couldn't find your FL Studio projects folder. Tell me where: `/flpbackup \"D:\\Music\\Projects\"`")
    files = _flp_files(roots)
    if not files:
        return _r(f"No .flp files found in {', '.join(roots)}.")
    sig = zlib.crc32(json.dumps(sorted((f[1], f[2], int(f[3])) for f in files)).encode())
    if sig == state.get("sig") and zips:
        return _r(f"Nothing changed since your last backup ({zips[-1]}) - {len(files)} projects are safe.")
    name = _unique(os.path.join(bdir, "flp-" + time.strftime("%Y%m%d-%H%M%S") + ".zip"))
    with zipfile.ZipFile(name + ".part", "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        for p, rel, _sz, mt, root in files:
            try:
                z.write(p, os.path.join(os.path.basename(root.rstrip("\\/")) or "Projects", rel))
            except OSError:
                pass
    os.replace(name + ".part", name)
    state.update({"sig": sig, "roots": roots, "last": time.time()})
    _jsave("flpbackup.json", state)
    removed = []
    if keep:
        zips = sorted(f for f in os.listdir(bdir) if f.startswith("flp-") and f.endswith(".zip"))
        for old in zips[:-keep]:
            try:
                os.remove(os.path.join(bdir, old))
                removed.append(old)
            except OSError:
                pass
    newest = max(files, key=lambda f: f[3])
    return _r(f"Backed up **{len(files)} FL projects** → `{name}` ({_human(os.path.getsize(name))}).\n"
              f"Newest: {os.path.basename(newest[0])} ({datetime.fromtimestamp(newest[3]).strftime('%b %d %H:%M')}). "
              "Your project files were only read, never changed."
              + (f"\nRemoved {len(removed)} older backup(s) (keep={keep})." if removed else "")
              + "\nSamples aren't included - for a fully portable copy use FL's File > Export > Zipped loop package.")


# ================================================================== idle + dispatch
def on_idle(ctx=None):
    try:
        from kaiyou import polite
        ok, _why = polite.ok_to_work()
        if not ok:
            return None
    except Exception:
        pass
    alerts = []
    try:
        st = _focus_load()
        a = st["active"]
        if a and time.time() - a["start"] >= a["planned"] * 60:
            rec = _focus_end(st, time.time(), auto=True)
            _jsave("focus.json", st)
            alerts.append(f"Focus session done - {rec['minutes']:.0f} min of {rec['type']} logged. Take a 5-minute break.")
    except Exception:
        pass
    try:
        state = _jload("flpbackup.json", {})
        if time.time() - state.get("checked", 0) > 6 * 3600:
            state["checked"] = time.time()
            roots = state.get("roots") or _fl_project_dirs()
            files = _flp_files(roots, cap=5000) if roots else []
            changed = [f for f in files if f[3] > state.get("last", 0)]
            if changed and time.time() - state.get("nagged", 0) > 86400:
                state["nagged"] = time.time()
                alerts.append(f"{len(changed)} FL project(s) changed since your last backup - `/flpbackup` saves "
                              "versioned copies in a few seconds.")
            _jsave("flpbackup.json", state)
    except Exception:
        pass
    return " ".join(alerts) or None


_HANDLERS = {"typebeat": typebeat, "cover": cover, "master": master, "loudness": loudness, "release": release,
             "splitsheet": splitsheet, "delaytime": delaytime, "flpbackup": flpbackup, "game": game, "dns": dns,
             "shadercache": shadercache, "speedtest": speedtest, "units": units, "cite": cite, "focus": focus}


def run(name, args=""):
    fn = _HANDLERS.get((name or "").lstrip("/").lower())
    if not fn:
        return _r(f"Unknown command /{name}")
    try:
        res = fn(args or "")
        return res if isinstance(res, dict) else _r(str(res))
    except Exception as e:
        return _r(f"/{name} hit an error: {type(e).__name__}: {e}")
