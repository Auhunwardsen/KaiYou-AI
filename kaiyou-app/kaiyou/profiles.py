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
        if child.get("KAIYOU_HOME"):
            home = Path(child["KAIYOU_HOME"]).absolute()
            child["KAIYOU_HOME"] = str(home)
            if not child.get("KAIYOU_FL_HOME"):
                child["KAIYOU_FL_HOME"] = str(home / "FL Companion")
        return child
    name = profile_name(selection)
    home = _profiles_root(env, create=True) / name
    _directory(home, create=True)
    fl_home = home / "FL Companion"
    for folder in (home / "data", fl_home):
        _directory(folder)
    child["KAIYOU_HOME"] = str(home)
    child["KAIYOU_FL_HOME"] = str(fl_home)
    return child


def main():
    import tkinter as tk
    from tkinter import ttk

    from kaiyou import theme, uikit, winplace, winstyle

    winplace.dpi_aware()
    root = tk.Tk()
    root.title("KaiYou Profiles")
    colors = theme.active()
    style = ttk.Style(root)
    style.theme_use("clam")
    style.configure("TFrame", background=colors["BG"])
    style.configure("TLabel", background=colors["BG"], foreground=colors["TEXT"])
    style.configure("TButton", background=colors["ICBG"], foreground=colors["TEXT"])
    style.map("TButton", background=[("active", colors["HOVER"])])
    style.configure("TCombobox", fieldbackground=colors["PANEL"], foreground=colors["TEXT"],
                    background=colors["PANEL2"], arrowcolor=colors["TEXT"])
    root.option_add("*TCombobox*Listbox.background", colors["PANEL"])
    root.option_add("*TCombobox*Listbox.foreground", colors["TEXT"])
    root.after(50, lambda: winstyle.apply(root, colors["BG"], colors["BORDER"], colors["TEXT"],
                                         dark=colors["MODE"] == "dark"))
    root.resizable(True, False)
    scale = winplace.ui_scale(root)
    root.minsize(round(390 * scale), round(160 * scale))
    panel = ttk.Frame(root, padding=round(theme.SPACE["lg"] * scale))
    panel.pack(fill="both", expand=True)
    value = tk.StringVar(value=EXISTING)
    ttk.Label(panel, text="Choose a profile or type a new name").pack(anchor="w")
    choice = ttk.Combobox(panel, textvariable=value, width=40)
    choice.pack(fill="x", pady=(6, 8))
    message = tk.StringVar()
    feedback = ttk.Label(panel, textvariable=message, wraplength=round(335 * scale))
    feedback.pack(fill="x")

    def launch(event=None):
        try:
            env = launch_environment(value.get(), os.environ)
            subprocess.Popen([sys.executable, "-m", "kaiyou.live_center"], env=env,
                             cwd=Path(__file__).resolve().parents[1])
        except (OSError, ValueError) as exc:
            message.set(str(exc))
        else:
            root.destroy()

    try:
        choice.configure(values=[EXISTING, *list_profiles(os.environ)])
    except (OSError, ValueError) as exc:
        message.set(str(exc))
    buttons = ttk.Frame(panel)
    buttons.pack(fill="x", pady=(round(theme.SPACE["md"] * scale), 0))
    open_button = ttk.Button(buttons, text="Open KaiYou", command=launch)
    cancel = ttk.Button(buttons, text="Cancel", command=root.destroy)
    uikit.pack_buttons(open_button, cancel, gap=round(theme.SPACE["sm"] * scale))
    cancel.bind("<Return>", lambda event: (root.destroy(), "break")[1])
    root.bind("<Return>", launch)
    root.bind("<Escape>", lambda event: root.destroy())
    choice.focus_set()
    choice.selection_range(0, "end")
    root.mainloop()


if __name__ == "__main__":
    main()
