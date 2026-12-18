"""Optional desktop launcher for separate local KaiYou profiles."""
import os
from pathlib import Path
import re
import stat
import subprocess
import sys


EXISTING = "(Existing KaiYou profile)"
PROFILE_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9 _-]{0,47}\Z")
RESERVED_NAMES = {"con", "prn", "aux", "nul"} | {f"{prefix}{n}" for prefix in ("com", "lpt") for n in range(1, 10)}


def profile_name(name):
    clean = name.strip()
    if not PROFILE_NAME.fullmatch(clean) or clean.lower() in RESERVED_NAMES:
        raise ValueError("Use up to 48 ASCII letters, numbers, spaces, underscores or hyphens. Start with a letter or number.")
    return clean.lower()


def _directory(path, create=False):
    if create:
        path.mkdir(exist_ok=True)
    try:
        info = path.lstat()
    except FileNotFoundError:
        return False
    if not stat.S_ISDIR(info.st_mode) or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
        raise ValueError(f"Choose a regular profile folder. This path is a link or a file: {path}")
    return True


def _profiles_root(env, create=False):
    base = Path(env.get("LOCALAPPDATA") or Path.home()).absolute()
    parent = base / "KaiYou"
    root = parent / "Profiles"
    if _directory(parent, create):
        _directory(root, create)
    return root


def list_profiles(env):
    root = _profiles_root(env)
    if not root.is_dir():
        return []
    names = []
    for candidate in root.iterdir():
        try:
            if profile_name(candidate.name) == candidate.name and _directory(candidate):
                names.append(candidate.name)
        except (OSError, ValueError):
            continue
    return sorted(names)


def launch_environment(selection, env):
    child = dict(env)
    if selection == EXISTING:
        if child.get("NOVA_HOME"):
            home = Path(child["NOVA_HOME"]).absolute()
            child["NOVA_HOME"] = str(home)
            if not child.get("KAIYOU_FL_HOME"):
                child["KAIYOU_FL_HOME"] = str(home / "FL Companion")
        return child
    name = profile_name(selection)
    home = _profiles_root(env, create=True) / name
    _directory(home, create=True)
    fl_home = home / "FL Companion"
    for folder in (home / "data", fl_home):
        _directory(folder)
    child["NOVA_HOME"] = str(home)
    child["KAIYOU_FL_HOME"] = str(fl_home)
    return child


def main():
    import tkinter as tk
    from tkinter import ttk

    root = tk.Tk()
    root.title("KaiYou Profiles")
    root.resizable(True, False)
    root.minsize(390, 160)
    panel = ttk.Frame(root, padding=18)
    panel.pack(fill="both", expand=True)
    value = tk.StringVar(value=EXISTING)
    ttk.Label(panel, text="Choose a profile or type a new name").pack(anchor="w")
    choice = ttk.Combobox(panel, textvariable=value, width=40)
    choice.pack(fill="x", pady=(6, 8))
    message = tk.StringVar()
    feedback = ttk.Label(panel, textvariable=message, wraplength=335)
    feedback.pack(fill="x")

    def launch(event=None):
        try:
            env = launch_environment(value.get(), os.environ)
            subprocess.Popen([sys.executable, "-m", "nova.live_center"], env=env,
                             cwd=Path(__file__).resolve().parents[1])
        except (OSError, ValueError) as exc:
            message.set(str(exc))
        else:
            root.destroy()

    try:
        choice.configure(values=[EXISTING, *list_profiles(os.environ)])
    except (OSError, ValueError) as exc:
        message.set(str(exc))
    ttk.Button(panel, text="Open KaiYou", command=launch).pack(anchor="e", pady=(10, 0))
    root.bind("<Return>", launch)
    root.bind("<Escape>", lambda event: root.destroy())
    choice.focus_set()
    choice.selection_range(0, "end")
    root.mainloop()


if __name__ == "__main__":
    main()
