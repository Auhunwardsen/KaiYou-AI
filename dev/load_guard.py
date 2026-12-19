"""Lowers the local team's helper limit when the PC stays under high load. Works on any PC; NVIDIA cards add two checks.

How busy the graphics chip is does not count: a working local model always keeps it busy.
"""
import shutil
import subprocess
import sys
import time

NORMAL, REDUCED = 16, 10     # helpers per run, the handoff manager not counted (owner's limits)
EVERY, IN_A_ROW = 10, 3      # seconds between checks; this many high ones in a row count as high load
LIMITS = {"processor": 90, "memory": 92, "graphics memory": 97, "graphics temperature": 85}


def graphics():
    """{"graphics memory": percent, "graphics temperature": degrees} of the fullest NVIDIA card, or {}."""
    exe = shutil.which("nvidia-smi")
    if not exe:
        return {}
    try:
        out = subprocess.run([exe, "--query-gpu=memory.used,memory.total,temperature.gpu", "--format=csv,noheader,nounits"],
                             capture_output=True, text=True, timeout=5,
                             creationflags=0x08000000 if sys.platform == "win32" else 0).stdout
        cards = [[float(x) for x in line.split(",")] for line in out.splitlines() if line.strip()]
        return {"graphics memory": max(100 * c[0] / c[1] for c in cards), "graphics temperature": max(c[2] for c in cards)}
    except (OSError, ValueError, IndexError, ZeroDivisionError, subprocess.SubprocessError):
        return {}


def measure():
    try:
        import psutil
        now = {"processor": psutil.cpu_percent(), "memory": psutil.virtual_memory().percent}
    except Exception:
        now = {}
    return {**now, **graphics()}


class Guard:
    """Call check() often; it measures only every few seconds. Once lowered, the limit stays low until the run ends."""

    def __init__(self, measure=measure, clock=time.time):
        self.measure, self.clock, self.next, self.high, self.why = measure, clock, 0, {}, ""
        self.limit = NORMAL
        measure()  # the first processor reading is always 0

    def check(self):
        if self.limit == NORMAL and self.clock() >= self.next:
            self.next = self.clock() + EVERY
            for name, value in self.measure().items():
                self.high[name] = self.high.get(name, 0) + 1 if value >= LIMITS[name] else 0
                if self.high[name] >= IN_A_ROW:
                    unit = " degrees" if "temperature" in name else "%"
                    self.limit, self.why = REDUCED, f"high load: {name} {value:.0f}{unit}"
                    break
        return self.limit
