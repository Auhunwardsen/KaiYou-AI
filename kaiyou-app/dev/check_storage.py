"""Read-only storage health check. Reports counts, never document bodies."""
import os
from pathlib import Path
import sqlite3
import sys
from contextlib import closing

engine = Path(__file__).resolve().parents[1]/"kaiyou"/"engines"/"blackhole"
sys.path.insert(0, str(engine))
import autonomous
import hexbin


def inspect(home):
    for name in ("nova.db", "learn.sqlite"):
        path = home/"data"/name
        if path.is_file():
            with closing(sqlite3.connect(path.as_uri()+"?mode=ro", uri=True)) as db:
                if db.execute("PRAGMA quick_check").fetchall() != [("ok",)]:
                    raise ValueError(f"Integrity error in {name}")
                print(name, "OK")
    folder = home/"blackhole"
    path = folder/"memory.hxm"
    if path.is_file():
        # Avoid the engine constructor's schema setup on existing files.
        with closing(sqlite3.connect(path.as_uri()+"?mode=ro", uri=True)) as db:
            db.execute("BEGIN")
            memory = object.__new__(autonomous.Memory)
            memory.db, memory.path = db, path
            print("Blackhole", memory.audit())
    else:
        print("Blackhole has no archive yet.")
    archives = records = 0
    for path in folder.glob("web-*.hxb"):
        memory = hexbin.Memory(path, budget=32*1024**2, logical_limit=48*1024**2)
        records += len(memory.docs)
        archives += 1
        memory.close()
    print("HexBin web archives parsed", archives, "records", records)


if __name__ == "__main__":
    default = Path(os.getenv("LOCALAPPDATA") or Path.home())/"KaiYou"/"Live"
    home = Path(os.environ.get("KAIYOU_HOME") or default).resolve()
    if not home.is_dir():
        sys.exit("Profile not found. Choose an existing profile with KAIYOU_HOME.")
    inspect(home)
