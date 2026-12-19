"""Optional integration with the sibling KaiYou installation."""
import sys
from pathlib import Path


def record_midi(kind):
    if kind not in ("Chords", "Melody", "Drums", "Arp"):
        return
    suite = Path(__file__).resolve().parents[1] / "kaiyou-app"
    if not (suite / "kaiyou" / "learn.py").is_file():
        return
    if str(suite) not in sys.path:
        sys.path.append(str(suite))
    from kaiyou import learn
    learn.note("fl", "export", kind=kind)
