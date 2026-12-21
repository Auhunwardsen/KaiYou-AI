"""Render a synthetic streaming table for offline NOCA visual review."""

import argparse
from pathlib import Path
import sys


HEADER = "| **Input file name** | Processed size |\n| --- | --- |"
FIRST_ROW = HEADER + "\n| sample-tone.wav | 12 MB |"
WIDE, NARROW = 52, 20
WIDE_HEADER = " Input file name   Processed size\n " + "\u2500" * 32 + "\n"
CASES = (
    ("Wide before first row", WIDE, HEADER, WIDE_HEADER + "\n"),
    ("Narrow before first row", NARROW, HEADER, "Input file name \u00b7 Processed size\n\n"),
    ("Wide after first row", WIDE, FIRST_ROW, WIDE_HEADER + " sample-tone.wav            12 MB\n\n"),
    ("Narrow after first row", NARROW, FIRST_ROW, "\u25b8 sample-tone.wav\nProcessed size: 12 MB\n\n"),
)


def render_cases(render_md):
    for label, width, markdown, expected in CASES:
        segments = render_md(markdown, width_chars=width)
        actual = "".join(text for text, _, _ in segments)
        if actual != expected:
            raise AssertionError(f"{label}\nexpected {expected!r}\nreceived {actual!r}")
        if any(action is not None for _, _, action in segments):
            raise AssertionError(f"{label} produced unexpected interactive metadata")
        yield label, width, segments


def show(cases):
    import tkinter as tk
    from tkinter import font, ttk

    root = tk.Tk()
    root.title("NOCA synthetic transcript fixture")
    root.configure(padx=14, pady=12)
    for row in (0, 1):
        root.rowconfigure(row, weight=1)
    for column in (0, 1):
        root.columnconfigure(column, weight=1)
    mono = font.nametofont("TkFixedFont")
    bold = mono.copy()
    bold.configure(weight="bold")
    for index, (label, width, segments) in enumerate(cases):
        row, column = divmod(index, 2)
        panel = ttk.LabelFrame(root, text=label, padding=(8, 6))
        panel.grid(row=row, column=column, sticky="nsew", padx=5, pady=5)
        preview = tk.Text(panel, height=7, width=width, wrap="word", font=mono, padx=6, pady=5,
                          takefocus=False)
        preview.pack(anchor="nw")
        preview.tag_configure("b", font=bold)
        preview.tag_configure("thead", font=bold)
        preview.tag_configure("tline", foreground="#71717a")
        preview.tag_configure("dim", foreground="#52525b")
        for text, tags, _ in segments:
            preview.insert("end", text, tags)
        preview.configure(state="disabled")
    root.mainloop()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="verify exact text without importing Tk")
    parser.add_argument("--repo-root", type=Path,
                        help="KaiYou checkout root when running a copy of this script outside the checkout")
    args = parser.parse_args()
    repo_root = args.repo_root or Path(__file__).resolve().parents[3]
    source_root = (repo_root / "kaiyou-app").resolve()
    if not (source_root / "kaiyou" / "ui" / "transcript.py").is_file():
        parser.error(f"KaiYou transcript source was not found under {source_root}")
    sys.path.insert(0, str(source_root))
    from kaiyou.ui.transcript import render_md

    cases = list(render_cases(render_md))
    if args.check:
        print(f"Verified exact rendered text and inert output for {len(cases)} synthetic cases.")
        return
    show(cases)


if __name__ == "__main__":
    main()
