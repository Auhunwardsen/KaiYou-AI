"""
Exact timebase: frame rates are fractions (fractions.Fraction), never floats.

NTSC rates are 24000/1001, 30000/1001, 60000/1001 ... Treating 29.97 as 30 drifts 108 frames in an hour, and
adding a rounded float frame duration over and over (`t += 0.033367`) drifts further the longer the file is. Here a
trim point becomes a frame NUMBER with integer arithmetic (floor(t * num / den + 1/2)), and a frame number
becomes a time again with one exact division, so the error never grows with the length of the file.
ffmpeg gets rates as "num/den" strings.
"""
import math
from fractions import Fraction

# Rates the video world actually uses: (frames per second numerator, denominator)
NTSC = (Fraction(24000, 1001), Fraction(30000, 1001), Fraction(48000, 1001), Fraction(60000, 1001),
        Fraction(120000, 1001))


def parse_rate(value):
    """'30000/1001', '29.97', 29.97, Fraction, int -> Fraction. A float or decimal within 0.006 fps of an NTSC rate
    snaps to that exact rate (ffprobe reports the fraction, but some tools round it to 29.97). None when invalid."""
    if value in (None, "", 0):
        return None
    try:
        if isinstance(value, Fraction):
            fr = value
        elif isinstance(value, str) and "/" in value:
            a, b = value.split("/", 1)
            fr = Fraction(int(a), int(b))
        elif isinstance(value, int):
            fr = Fraction(value)
        else:
            fr = Fraction(str(value).strip())
    except (ValueError, ZeroDivisionError, TypeError):
        return None
    if fr <= 0 or fr > 1000:
        return None
    if fr.denominator != 1:
        for n in NTSC:
            if abs(fr - n) < Fraction(6, 1000):
                return n
        fr = fr.limit_denominator(100000)
    return fr


def rate_str(rate):
    """Fraction -> ffmpeg rate string: '30', '30000/1001'."""
    rate = parse_rate(rate)
    if rate is None:
        return None
    return str(rate.numerator) if rate.denominator == 1 else f"{rate.numerator}/{rate.denominator}"


def _seconds(t):
    """Seconds as an exact Fraction. Floats are read as decimals rounded to microseconds (what sliders produce)."""
    if isinstance(t, Fraction):
        return t
    if isinstance(t, int):
        return Fraction(t)
    return Fraction(f"{float(t):.6f}")


def time_to_frame(t, rate, mode="round"):
    """Seconds -> frame number at `rate` with integer math. mode: round (nearest, half up), floor, ceil."""
    rate = parse_rate(rate)
    if rate is None:
        raise ValueError("unknown frame rate")
    x = _seconds(t) * rate
    if mode == "floor":
        return math.floor(x)
    if mode == "ceil":
        return math.ceil(x)
    return math.floor(x + Fraction(1, 2))


def frame_to_time(n, rate):
    """Frame number -> exact time in seconds (Fraction)."""
    rate = parse_rate(rate)
    if rate is None:
        raise ValueError("unknown frame rate")
    return Fraction(int(n)) / rate


def time_str(t, places=6):
    """Fraction/float seconds -> decimal string for ffmpeg (-ss / -t), computed from the exact value."""
    t = _seconds(t)
    scale = 10 ** places
    q = math.floor(t * scale + Fraction(1, 2))
    sign = "-" if q < 0 else ""
    q = abs(q)
    return f"{sign}{q // scale}.{q % scale:0{places}d}"


def snap_range(t_in, t_out, rate):
    """Snap an In/Out pair to whole frames. -> (frame_in, frame_out, start_seconds, length_seconds) with the times
    as exact Fractions. Always at least one frame long."""
    f_in = time_to_frame(t_in, rate)
    f_out = max(f_in + 1, time_to_frame(t_out, rate))
    return f_in, f_out, frame_to_time(f_in, rate), frame_to_time(f_out - f_in, rate)


def frame_count(duration, rate):
    """Frames in `duration` seconds (rounded to the nearest whole frame)."""
    return time_to_frame(duration, rate)


def timecode(t, rate):
    """Seconds -> 'HH:MM:SS:FF' (non-drop; for display)."""
    rate = parse_rate(rate) or Fraction(30)
    n = time_to_frame(t, rate)
    nominal = max(1, round(rate))
    ff = n % nominal
    s = n // nominal
    return f"{s // 3600:02d}:{s // 60 % 60:02d}:{s % 60:02d}:{ff:02d}"
