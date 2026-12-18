"""Compare note pitches and relative start positions from a Piano roll MIDI export."""
from pathlib import Path
import sys
import mido

SAMPLE = Path(__file__).resolve().parents[2] / "Samples" / "Companion 142 BPM" / "2 Melody.mid"


def notes(path):
    if Path(path).stat().st_size > 8_000_000:
        raise ValueError("Please export a single pattern under 8 MB.")
    song = mido.MidiFile(path)
    if song.ticks_per_beat <= 0 or song.type == 2:
        raise ValueError("Use a type 0 or 1 MIDI file with beat timing.")
    ticks = 0
    result = []
    for msg in mido.merge_tracks(song.tracks):
        ticks += msg.time
        if msg.type == "note_on" and msg.velocity:
            result.append((msg.note, ticks / song.ticks_per_beat))
    if not result:
        raise ValueError("No notes found. Export just the melody pattern.")
    return [(pitch, beat-result[0][1]) for pitch, beat in result]


def check(path):
    reference, actual = notes(SAMPLE), notes(path)
    if len(reference) != len(actual):
        raise ValueError(f"Expected {len(reference)} note starts, found {len(actual)}.")
    for index, ((p, t), (q, u)) in enumerate(zip(reference, actual), 1):
        if p != q or abs(t-u) > 1/48:
            raise ValueError(f"Note {index} expected pitch {p} at beat {t:.3f}, found {q} at {u:.3f}.")
    print(f"Matched all {len(actual)} pitches and relative starts. This checks MIDI data only.")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("Drag a MIDI export from the Piano roll onto Compare melody.bat.")
    try:
        check(sys.argv[1])
    except (OSError, ValueError, EOFError, KeyError) as exc:
        sys.exit(f"Unable to confirm this file. {exc}")
