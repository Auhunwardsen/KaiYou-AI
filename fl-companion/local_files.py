"""File writes for FL Companion's local profile and exports."""
import os
import tempfile
from pathlib import Path


def replace_text(path, text):
    """Keep the last complete copy if writing or replacing the file fails."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    stream = tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False)
    temporary = Path(stream.name)
    try:
        with stream:
            stream.write(text)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def _available_names(path):
    yield path
    number = 2
    while True:
        yield path.with_name(f"{path.stem} ({number}){path.suffix}")
        number += 1


def new_export_folder(path):
    for candidate in _available_names(Path(path)):
        try:
            candidate.mkdir()
        except FileExistsError:
            continue
        return str(candidate)


def write_export(path, payload):
    """Save to a fresh path even when two exports pick the same filename."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    for candidate in _available_names(path):
        try:
            stream = candidate.open("xb")
        except FileExistsError:
            continue
        try:
            with stream:
                stream.write(payload)
        except OSError:
            candidate.unlink(missing_ok=True)
            raise
        return str(candidate)
