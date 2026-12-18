"""
FL Companion watcher - opens FL Companion automatically when FL Studio starts.

Ultra light: one `tasklist` call every 4 seconds (about 10 MB RAM, ~0% CPU).
Started at Windows login by install.bat. Only one copy can run at a time.
"""
import json
import os
import socket
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
SETTINGS = os.path.join(os.path.expanduser("~"), "Documents", "FL Companion", "settings.json")
FL_EXES = {"fl64.exe", "fl.exe", "fl studio.exe", "fl (scaled).exe"}
POLL_SECONDS = 4
CREATE_NO_WINDOW = 0x08000000


def single_instance():
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        s.bind(("127.0.0.1", 47652))
        s.listen(1)
        return s  # keep the socket alive for the life of the process
    except OSError:
        sys.exit(0)


def fl_running():
    try:
        out = subprocess.run(["tasklist", "/FO", "CSV", "/NH"], capture_output=True, text=True,
                             creationflags=CREATE_NO_WINDOW, timeout=10).stdout
    except Exception:
        return False
    for line in out.splitlines():
        name = line.split('","')[0].strip('"').lower()
        if name in FL_EXES:
            return True
    return False


def close_with_fl():
    try:
        with open(SETTINGS, encoding="utf-8") as f:
            return json.load(f).get("close_with_fl", True)
    except Exception:
        return True


def main():
    lock = single_instance()  # keep a reference so the port stays bound
    assert lock
    pyw = sys.executable  # pythonw.exe when started by install.bat
    companion = None
    was_running = False
    while True:
        running = fl_running()
        if running and not was_running:
            if companion is None or companion.poll() is not None:
                companion = subprocess.Popen([pyw, os.path.join(HERE, "companion.pyw")], cwd=HERE,
                                             creationflags=CREATE_NO_WINDOW)
        elif not running and was_running:
            if companion is not None and companion.poll() is None and close_with_fl():
                companion.terminate()  # notes are autosaved every 30 s
            companion = None
        was_running = running
        time.sleep(POLL_SECONDS)


if __name__ == "__main__":
    main()
