"""
KaiYou Editor - a lightweight native video / photo / audio editor window.

Open a file -> scrub with a frame preview + filmstrip -> set In/Out -> one-click actions.
All processing goes through powertools (the tested /video, /photo, /audiofx engine: ffmpeg, the GPU encoder
you have (NVENC, AMF or Quick Sync) when it works, automatic CPU fallback). Originals are never overwritten - results are saved next to
the source with a suffix. Previews are small PNGs made by ffmpeg in a temp folder; nothing heavy stays in RAM.
Open with /editor or the Editor icon.
"""
import os
import queue
import shutil
import subprocess
import sys
import tempfile
import threading
import tkinter as tk
from tkinter import filedialog, font as tkfont, ttk

from kaiyou import diskcache, editlog, powertools as pt, theme, timebase as tb, uikit, winplace
from kaiyou.embedded_tool import mount_frame

VIDEO_EXT = {".mp4", ".mov", ".mkv", ".webm", ".avi", ".m4v", ".gif"}
IMAGE_EXT = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tif", ".tiff"}
AUDIO_EXT = {".wav", ".mp3", ".flac", ".m4a", ".aif", ".aiff", ".ogg"}
NO_WINDOW = 0x08000000 if sys.platform == "win32" else 0
STRIP = 8
DRAFT_MS = 45      # while scrubbing: ask for a half-size frame this soon after the last move
SETTLE_MS = 350    # ... and snap back to full quality after this long without moving
RELEASE_MS = 120   # ... or this long after the mouse button is released


def fmt_t(s):
    s = max(0.0, float(s or 0))
    m, sec = divmod(s, 60)
    return f"{int(m)}:{sec:05.2f}"


# Export encoder choice: works with any GPU brand; "Auto" uses the Settings choice (default: best GPU found)
ENCODER_CHOICES = {"Auto (best GPU found)": None, "NVIDIA NVENC": "nvidia", "AMD AMF": "amd",
                   "Intel Quick Sync": "intel", "CPU (most compatible)": "cpu"}


class QuickEditor:
    _open = None

    @classmethod
    def show(cls, root, path=None):
        if cls._open is not None and cls._open.win.winfo_exists():
            cls._open.win.deiconify()
            cls._open.win.lift()
            if path:
                cls._open.load(path)
            return cls._open
        cls._open = cls(root, path)
        return cls._open

    @classmethod
    def mount(cls, parent, path=None):
        """Create an editor inside the supplied hub page."""
        return cls(parent.winfo_toplevel(), path, parent=parent)

    def __init__(self, root, path=None, *, parent=None):
        self.root = root
        self.colors = theme.active()
        self.scale = winplace.ui_scale(root)
        families = tkfont.families(root)
        self.ui_font = theme.pick_font(families, theme.UI_FONTS)
        self.mono_font = theme.pick_font(families, theme.MONO_FONTS, "TkFixedFont")
        self.q = queue.Queue()
        self.tmp = tempfile.mkdtemp(prefix="kaiyou_edit_")
        self.src, self.kind, self.dur = None, None, 0.0
        self.t_in, self.t_out, self.pos = 0.0, 0.0, 0.0
        self.busy = False
        self._imgs = {}
        self._seek_job = self._poll_job = self._style_job = self._settle_job = None
        self._closed = False
        self.rate = None                  # exact source frame rate (Fraction), None for photos/audio
        self.sess = None                  # edit journal for this file (crash recovery of the settings)
        self._pending_restore = None
        self._saved_export = {}           # last export-dialog settings (restored after a crash)
        self._req_id = self._shown_id = 0
        self._draft_busy = self._draft_again = False
        self._mtime_ns = 0
        if parent is None:
            w = self.win = tk.Toplevel(root, bg=self.colors["BG"])
            w.title("KaiYou - Editor")
            screen = (w.winfo_screenwidth(), w.winfo_screenheight())
            initial = tuple(min(self._px(size), limit) for size, limit in zip((1000, 720), screen))
            minimum = tuple(min(self._px(size), limit) for size, limit in zip((760, 560), screen))
            w.geometry(f"{initial[0]}x{initial[1]}")
            w.minsize(*minimum)
            w.protocol("WM_DELETE_WINDOW", self.close)
            w.bind("<Escape>", lambda e: self.close())
            try:
                from kaiyou import winstyle
                self._style_job = w.after(50, lambda: winstyle.apply(w, self.colors["BG"], self.colors["BORDER"], self.colors["TEXT"]))
            except Exception:
                pass
        else:
            w = self.win = mount_frame(parent, self.colors["BG"])
        self._build()
        w.bind("<Destroy>", self._on_destroy, add="+")
        uikit.accel(w, "o", lambda e: (self.pick(), "break")[1])
        for key, action in (("i", self.set_in), ("o", self.set_out)):
            w.bind(key, lambda e, run=action: self._trim_shortcut(e, run))
        self._poll()
        if path:
            self.load(path)

    # ------------------------------------------------------------ UI
    def _px(self, size):
        return round(size * self.scale)

    def _trim_shortcut(self, event, action):
        if not isinstance(event.widget, (tk.Entry, tk.Text, ttk.Entry)):
            action()
            return "break"

    def _btn(self, parent, text, cmd, accent=False):
        bg = self.colors["ACCENT" if accent else "ICBG"]
        fg = self.colors["ON_ACCENT" if accent else "TEXT"]
        hover = self.colors["ACCENT_HI" if accent else "HOVER"]
        b = tk.Button(parent, text=text, command=cmd, bg=bg, fg=fg, activebackground=hover,
                      activeforeground=fg, font=(self.ui_font, 9, "bold" if accent else "normal"),
                      padx=self._px(8), pady=self._px(4), cursor="hand2", relief="flat", bd=0,
                      highlightthickness=1, highlightbackground=parent.cget("bg"),
                      highlightcolor=self.colors["ACCENT"])
        b.bind("<Return>", lambda e: (b.invoke(), "break")[1])
        b.bind("<Enter>", lambda e: b.configure(bg=hover))
        b.bind("<Leave>", lambda e: b.configure(bg=bg))
        return b

    def _build(self):
        w = self.win
        st = ttk.Style(w)
        st.configure("Ed.Horizontal.TScale", troughcolor=self.colors["PANEL2"], background=self.colors["ACCENT"], bordercolor=self.colors["BORDER"],
                     lightcolor=self.colors["ACCENT"], darkcolor=self.colors["ACCENT"], sliderlength=14)
        top = tk.Frame(w, bg=self.colors["BG"])
        top.pack(fill="x", padx=14, pady=(12, 6))
        tk.Label(top, text="Editor", bg=self.colors["BG"], fg=self.colors["ACCENT"], font=(self.ui_font, 14, "bold")).pack(side="left")
        self._btn(top, uikit.tip("Open file...", "o"), self.pick, accent=True).pack(side="right")
        self._btn(top, "Play in default player", self.play).pack(side="right", padx=6)
        self.info = tk.Label(w, text="Open a video, photo or audio file to start.", bg=self.colors["BG"], fg=self.colors["MUTED"],
                             font=(self.ui_font, 9), anchor="w")
        self.info.pack(fill="x", padx=14)

        self.preview = tk.Label(w, bg=self.colors["PANEL2"], fg=self.colors["MUTED"], text="No file", font=(self.ui_font, 11), height=16)
        self.preview.pack(fill="both", expand=True, padx=14, pady=(8, 6))

        tl = tk.Frame(w, bg=self.colors["BG"])
        tl.pack(fill="x", padx=14)
        self.strip = tk.Canvas(tl, bg=self.colors["PANEL2"], height=self._px(74), highlightthickness=1, highlightbackground=self.colors["BORDER"])
        self.strip.pack(fill="x")
        self.strip.bind("<Button-1>", self._strip_click)
        self.strip.bind("<Configure>", lambda e: self._draw_strip())
        self.scrub = ttk.Scale(tl, from_=0, to=1, command=self._on_scrub, style="Ed.Horizontal.TScale")
        self.scrub.pack(fill="x", pady=(4, 0))
        self.scrub.bind("<ButtonRelease-1>", self._scrub_release, add="+")
        row = tk.Frame(tl, bg=self.colors["BG"])
        row.pack(fill="x", pady=4)
        self.pos_lbl = tk.Label(row, text="0:00.00", bg=self.colors["BG"], fg=self.colors["TEXT"], font=(self.mono_font, 10))
        self.pos_lbl.pack(side="left")
        self._btn(row, "Set In  [i]", self.set_in).pack(side="left", padx=(12, 4))
        self._btn(row, "Set Out  [o]", self.set_out).pack(side="left")
        self.range_lbl = tk.Label(row, text="", bg=self.colors["BG"], fg=self.colors["ACCENT"], font=(self.mono_font, 10))
        self.range_lbl.pack(side="left", padx=12)

        self.actions = tk.Frame(w, bg=self.colors["PANEL"])
        self.actions.pack(fill="x", padx=14, pady=(6, 4))
        self.log = tk.Text(w, bg=self.colors["PANEL2"], fg=self.colors["TEXT"], relief="flat", height=6, font=(self.mono_font, 9), wrap="word",
                           padx=8, pady=6, highlightthickness=1, highlightbackground=self.colors["BORDER"], state="disabled")
        self.log.tag_configure("link", foreground=self.colors["LINK"], underline=True)
        self.log.tag_bind("link", "<Button-1>", self._open_out)
        self.log.tag_bind("link", "<Enter>", lambda e: self.log.configure(cursor="hand2"))
        self.log.tag_bind("link", "<Leave>", lambda e: self.log.configure(cursor=""))
        self.log.pack(fill="x", padx=14, pady=(0, 12))
        self._last_out = None
        self._log_menu = tk.Menu(self.log, tearoff=False, bg=self.colors["PANEL2"], fg=self.colors["TEXT"])
        self._log_menu.add_command(label="Copy", accelerator=uikit.label("c"),
                                   command=lambda: self.log.event_generate("<<Copy>>"))
        self._log_menu.add_command(label="Open output location", command=self._open_out)
        uikit.bind_context(self.log, self._show_log_menu)

    def _show_log_menu(self, event):
        self._log_menu.entryconfigure(0, state="normal" if self.log.tag_ranges("sel") else "disabled")
        self._log_menu.entryconfigure(1, state="normal" if self._last_out else "disabled")
        try:
            self._log_menu.tk_popup(event.x_root, event.y_root)
        finally:
            self._log_menu.grab_release()
        return "break"

    def _set_actions(self):
        for c in self.actions.winfo_children():
            c.destroy()
        inner = tk.Frame(self.actions, bg=self.colors["PANEL"])
        inner.pack(fill="x", padx=theme.SPACE["md"], pady=theme.SPACE["sm"])
        # Hand off to a full editor from the Craft suite when it's installed (/craft install filmcraft|photocraft)
        try:
            from kaiyou import craft
            big = {"video": "filmcraft", "photo": "photocraft"}.get(self.kind)
            if big:
                nice = craft.APPS[big][0]
                if craft.installed(big):
                    self._btn(inner, f"Open in {nice} ↗", lambda: self._say(craft.open_app(big, self.src))).pack(side="right")
                else:
                    tk.Label(inner, text=f"Need more? /craft install {big}", bg=self.colors["PANEL"], fg=self.colors["MUTED"],
                             font=(self.ui_font, 8)).pack(side="right")
        except Exception:
            pass
        q = lambda s: f'"{self.src}"'  # noqa: E731
        if self.kind in ("video", "audio"):
            self._btn(inner, "Export…", self.open_export, True).pack(side="right", padx=(6, 0))
        if self.kind == "video":
            self.exact = tk.BooleanVar(value=True)
            self.exact.trace_add("write", lambda *a: self._note("exact", self.exact.get()))
            self._btn(inner, "Trim In→Out", lambda: self.run("video", f'trim {q(0)} {self.t_in:.3f} {self.t_out:.3f}'
                                                                + (" exact" if self.exact.get() else "")), True).pack(side="left")
            tk.Checkbutton(inner, text="frame-exact", variable=self.exact, bg=self.colors["PANEL"], fg=self.colors["MUTED"], selectcolor=self.colors["PANEL2"],
                           activebackground=self.colors["PANEL"], activeforeground=self.colors["TEXT"], highlightthickness=0,
                           bd=0).pack(side="left", padx=(2, 8))
            self.mb_var = tk.StringVar(value="25")
            self.mb = tk.Entry(inner, width=4, bg=self.colors["PANEL2"], fg=self.colors["TEXT"], insertbackground=self.colors["ACCENT"], relief="flat",
                               highlightthickness=1, highlightbackground=self.colors["BORDER"], textvariable=self.mb_var)
            self.mb_var.trace_add("write", lambda *a: self._note("mb", self.mb_var.get()))
            self._btn(inner, "Compress to", lambda: self.run("video", f"compress {q(0)} {self.mb.get().strip() or '25'}")).pack(side="left")
            self.mb.pack(side="left", padx=(4, 2), ipady=3)
            tk.Label(inner, text="MB", bg=self.colors["PANEL"], fg=self.colors["MUTED"]).pack(side="left", padx=(0, 8))
            self._btn(inner, "GIF (In→Out)", lambda: self.run("video", f"gif {q(0)} {self.t_in:.2f} "
                                                              f"{max(0.5, min(15, self.t_out - self.t_in)):.2f}")).pack(side="left", padx=2)
            self._btn(inner, "Extract audio", lambda: self.run("video", f"audio {q(0)} mp3")).pack(side="left", padx=2)
            self._btn(inner, "Mute", lambda: self.run("video", f"mute {q(0)}")).pack(side="left", padx=2)
            more = tk.Frame(self.actions, bg=self.colors["PANEL"])
            more.pack(fill="x", padx=theme.SPACE["md"], pady=(0, theme.SPACE["sm"]))
            for label, args in [("1080p", "resize {f} 1080"), ("720p", "resize {f} 720"), ("Speed 2x", "speed {f} 2"),
                                ("Slow 0.5x", "speed {f} 0.5"), ("Rotate 90°", "rotate {f} 90"),
                                ("To MP4", "convert {f} mp4"), ("To WebM", "convert {f} webm"),
                                ("Frames (1/s)", "frames {f} 1")]:
                self._btn(more, label, lambda a=args: self.run("video", a.format(f=q(0)))).pack(side="left", padx=2)
        elif self.kind == "photo":
            for label, args in [("Resize 1920", "resize {f} 1920"), ("Compress", "compress {f} 80"),
                                ("To WebP", "convert {f} webp"), ("To PNG", "convert {f} png"),
                                ("Strip GPS/metadata", "strip {f}"), ("Upscale 2x", "upscale {f} 2x"),
                                ("Grayscale", "grayscale {f}"), ("Sharpen", "sharpen {f}"), ("Rotate 90°", "rotate {f} 90")]:
                self._btn(inner, label, lambda a=args: self.run("photo", a.format(f=q(0))), label == "Compress").pack(side="left", padx=2)
        elif self.kind == "audio":
            self._btn(inner, "Normalize -14 LUFS", lambda: self.run("audiofx", f"normalize {q(0)} -14"), True).pack(side="left", padx=2)
            self._btn(inner, "Trim In→Out", lambda: self.run("audiofx", f"trim {q(0)} {self.t_in:.3f} {self.t_out:.3f}")).pack(side="left", padx=2)
            for label, args in [("Fade 0.5s in/out", "fade {f} 0.5 0.5"), ("Mono", "mono {f}"), ("To MP3", "convert {f} mp3"),
                                ("To WAV", "convert {f} wav"), ("Detect BPM", "bpm {f}"), ("Loudness info", "info {f}")]:
                self._btn(inner, label, lambda a=args: self.run("audiofx", a.format(f=q(0)))).pack(side="left", padx=2)

    # ------------------------------------------------------------ export panel (modern presets)
    def open_export(self):
        from kaiyou import export_presets as ep
        if not self.src:
            return
        win = tk.Toplevel(self.win)
        win.title("Export - KaiYou Editor")
        win.configure(bg=self.colors["PANEL"])
        win.transient(self.win.winfo_toplevel())
        win.resizable(False, False)
        try:
            from kaiyou import winstyle
            win.after(50, lambda: winstyle.apply(win, self.colors["PANEL"], self.colors["BORDER"], self.colors["TEXT"]))
        except Exception:
            pass
        st = ttk.Style(win)
        st.map("Editor.TCombobox", fieldbackground=[("readonly", self.colors["PANEL2"])], foreground=[("readonly", self.colors["TEXT"])],
               selectbackground=[("readonly", self.colors["PANEL2"])], selectforeground=[("readonly", self.colors["ACCENT"])])
        st.configure("Editor.TCombobox", fieldbackground=self.colors["PANEL2"], foreground=self.colors["TEXT"], background=self.colors["ICBG"], arrowcolor=self.colors["TEXT"])
        win.option_add("*TCombobox*Listbox.background", self.colors["PANEL2"])
        win.option_add("*TCombobox*Listbox.foreground", self.colors["TEXT"])
        body = tk.Frame(win, bg=self.colors["PANEL"])
        body.pack(fill="both", padx=16, pady=14)
        vars_ = {}
        rows = []
        video = self.kind == "video"

        def row(label, values, default, key, width=30):
            r = len(rows)
            tk.Label(body, text=label, bg=self.colors["PANEL"], fg=self.colors["MUTED"], font=(self.ui_font, 9), anchor="w").grid(row=r, column=0, sticky="w", pady=3)
            v = tk.StringVar(value=default)
            cb = ttk.Combobox(body, textvariable=v, values=values, state="readonly", width=width,
                              style="Editor.TCombobox")
            cb.grid(row=r, column=1, sticky="w", pady=3, padx=(10, 0))
            vars_[key] = v
            rows.append(cb)
            return v

        if video:
            from kaiyou import learn
            fav = learn.preferred("export", "preset", "YouTube 1080p", event="start")  # what you use most
            preset = row("Preset", list(ep.PRESETS) + ["Custom"], fav if fav in ep.PRESETS else "YouTube 1080p", "preset")
            row("Resolution", [n for n, _ in ep.RESOLUTIONS], "1080p 16:9", "res")
            row("Fit", ep.FITS, ep.FITS[0], "fit")
            row("Frame rate", [n for n, _ in ep.FRAME_RATES], "Source", "fps")
            row("Codec", ep.CODECS, ep.CODECS[0], "codec")
            row("Quality", ep.QUALITY, ep.QUALITY[0], "quality")
            r = len(rows)
            tk.Label(body, text="Size limit (MB)", bg=self.colors["PANEL"], fg=self.colors["MUTED"], font=(self.ui_font, 9)).grid(row=r, column=0, sticky="w", pady=3)
            size = tk.Entry(body, width=8, bg=self.colors["PANEL2"], fg=self.colors["TEXT"], insertbackground=self.colors["ACCENT"], relief="flat",
                            highlightthickness=1, highlightbackground=self.colors["BORDER"])
            size.insert(0, "19")
            size.grid(row=r, column=1, sticky="w", padx=(10, 0), pady=3)
            rows.append(size)
            row("Audio", ep.AUDIO, ep.AUDIO[0], "audio")
            row("Encoder", list(ENCODER_CHOICES), next(iter(ENCODER_CHOICES)), "encoder")
        else:
            preset = row("Format", list(ep.AUDIO_PRESETS), list(ep.AUDIO_PRESETS)[0], "preset")
        loud = tk.BooleanVar(value=False)
        rng = tk.BooleanVar(value=bool(self.dur and (self.t_in > 0.01 or self.t_out < self.dur - 0.01)))
        for text, var in [("Normalize audio to -14 LUFS (streaming loudness)", loud), ("Only export In → Out", rng)]:
            tk.Checkbutton(body, text=text, variable=var, bg=self.colors["PANEL"], fg=self.colors["TEXT"], selectcolor=self.colors["PANEL2"], activebackground=self.colors["PANEL"],
                           activeforeground=self.colors["TEXT"], highlightthickness=0, bd=0).grid(row=len(rows), column=0, columnspan=2,
                                                                                    sticky="w", pady=(6, 0))
            rows.append(None)
        info = tk.Label(body, text="", bg=self.colors["PANEL"], fg=self.colors["MUTED"], font=(self.ui_font, 8), justify="left", anchor="w", wraplength=380)
        info.grid(row=len(rows), column=0, columnspan=2, sticky="w", pady=(8, 0))
        rows.append(info)
        res_names = {v: n for n, v in ep.RESOLUTIONS}

        def apply_preset(*_):
            if not video:
                return
            p = ep.PRESETS.get(preset.get())
            if not p:
                return
            vars_["res"].set(res_names.get(p["res"], "Source"))
            vars_["fit"].set(p["fit"])
            vars_["codec"].set(p["codec"])
            vars_["quality"].set(p["quality"])
            vars_["audio"].set(p["audio"])
            vars_["fps"].set("Source")
            if p.get("size_mb"):
                size.delete(0, "end")
                size.insert(0, f"{p['size_mb']:g}")
            info.configure(text=(f"Frames capped at {p['fps_cap']} fps. " if p.get("fps_cap") else "") +
                           "Bitrates follow YouTube's published recommendations; NVENC is used when your GPU supports it.")
        preset.trace_add("write", apply_preset)
        apply_preset()

        def snapshot():
            d = {k: v.get() for k, v in vars_.items()}
            d.update(size=size.get() if video else "", loud=loud.get(), rng=rng.get())
            return d

        saved = self._saved_export or {}
        if saved:  # settings of the last (crashed or earlier) session for this file
            if saved.get("preset") in list(ep.PRESETS) + ["Custom"] + list(ep.AUDIO_PRESETS):
                preset.set(saved["preset"])
                apply_preset()
            for k, v in vars_.items():
                if k != "preset" and k in saved and isinstance(saved[k], str):
                    v.set(saved[k])
            if video and saved.get("size"):
                size.delete(0, "end")
                size.insert(0, str(saved["size"]))
            loud.set(bool(saved.get("loud", loud.get())))
            rng.set(bool(saved.get("rng", rng.get())))
        for var in list(vars_.values()) + [loud, rng]:
            var.trace_add("write", lambda *a: self._note("export", snapshot()))
        if video:
            size.bind("<KeyRelease>", lambda e: self._note("export", snapshot()))

        def settings():
            if not video:
                return None
            name = preset.get()
            base = dict(ep.PRESETS.get(name, {}))
            base.update(res=dict(ep.RESOLUTIONS).get(vars_["res"].get()), fit=vars_["fit"].get(),
                        codec=vars_["codec"].get(), quality=vars_["quality"].get(), audio=vars_["audio"].get(),
                        fps=dict(ep.FRAME_RATES).get(vars_["fps"].get()), label=name if name in ep.PRESETS else "custom",
                        encoder=ENCODER_CHOICES.get(vars_["encoder"].get()))
            try:
                base["size_mb"] = float(size.get())
            except ValueError:
                base["size_mb"] = 19.0
            if vars_["fps"].get() != "Source":
                base.pop("fps_cap", None)
            return base

        cancel = threading.Event()

        def go():
            s = settings()
            extra = {"loudnorm": loud.get()}
            if rng.get() and self.dur:
                extra["range"] = (self.t_in, self.t_out)
            if video:
                s.update(extra)
                args, out, length, notes = ep.build(self.src, s)
            else:
                args, out, length, notes = ep.build_audio(self.src, preset.get(), extra)
            win.destroy()
            self.busy = True
            try:
                from kaiyou import learn
                learn.note("export", "start", True, preset=preset.get(), kind="video" if video else "audio")
            except Exception:
                pass
            self._say(f"Export: {preset.get()}  ->  {os.path.basename(out)}")
            for n in notes:
                self._say("  · " + n)

            def work():
                for msg in ep.run_ffmpeg(args, out, length, cancel):
                    self.q.put(("log", msg))
                self.q.put(("done",))
            threading.Thread(target=work, daemon=True).start()

        btns = tk.Frame(win, bg=self.colors["PANEL"])
        btns.pack(fill="x", padx=16, pady=(0, 14))
        uikit.pack_buttons(self._btn(btns, "Export", go, accent=True),
                           self._btn(btns, "Cancel", win.destroy), gap=self._px(8))
        self._cancel_export = cancel
        win.bind("<Return>", lambda e: go())
        win.bind("<Escape>", lambda e: win.destroy())

    # ------------------------------------------------------------ file loading
    def pick(self):
        p = filedialog.askopenfilename(parent=self.win.winfo_toplevel(), title="Open media",
                                       filetypes=[("Media", " ".join("*" + e for e in sorted(VIDEO_EXT | IMAGE_EXT | AUDIO_EXT))),
                                                  ("All files", "*.*")])
        if p:
            self.load(p)

    def load(self, path):
        ext = os.path.splitext(path)[1].lower()
        self.kind = "video" if ext in VIDEO_EXT else "photo" if ext in IMAGE_EXT else "audio" if ext in AUDIO_EXT else None
        if not self.kind or not os.path.isfile(path):
            self._say(f"Can't edit {os.path.basename(path)} here (video, photo or audio files).")
            return
        if not pt._find_tool("ffmpeg"):
            self._say(pt.FFMPEG_HINT if hasattr(pt, "FFMPEG_HINT") else "ffmpeg is needed: winget install -e --id Gyan.FFmpeg")
            return
        self._end_session()
        self.src = path
        self.rate = None
        self._pending_restore = None
        try:
            self._pending_restore = editlog.restore_editor(path)
            if self._pending_restore is None:  # stale or unusable journal of an older session: discard
                try:
                    os.remove(editlog.session_path(path))
                except OSError:
                    pass
            self._mtime_ns = os.stat(path).st_mtime_ns
        except Exception:
            self._pending_restore = None
        self._say(f"Opened {os.path.basename(path)}")

        def work():
            meta = pt._probe(path)
            self.q.put(("meta", meta))
        threading.Thread(target=work, daemon=True).start()

    def _on_meta(self, meta):
        self.dur = float(meta.get("duration") or 0)
        self.t_in, self.t_out, self.pos = 0.0, self.dur, 0.0
        v = (meta.get("video") or [{}])[0] if isinstance(meta.get("video"), list) else (pt._vs(meta) or {})
        size = os.path.getsize(self.src) / 1e6
        bits = [os.path.basename(self.src), f"{size:.1f} MB"]
        if self.dur:
            bits.append(fmt_t(self.dur))
        if v.get("width"):
            bits.append(f"{v['width']}x{v['height']}")
        self.info.configure(text="  ·  ".join(bits), fg=self.colors["TEXT"])
        self.rate = tb.parse_rate(v.get("fps")) if self.kind == "video" else None
        self.scrub.configure(to=max(0.01, self.dur))
        self.scrub.set(0)
        self._set_actions()
        self._start_session()
        self._update_range()
        if self.kind == "photo":
            self._frame_async(0, preview=True)
            self.strip.delete("all")
        elif self.kind == "video":
            self._frame_async(0, preview=True)
            self._strip_async()
        else:
            self.preview.configure(image="", text=f"{os.path.basename(self.src)}\n{fmt_t(self.dur)}")
            self._wave_async()

    # ------------------------------------------------------------ edit journal (crash recovery of settings)
    def _start_session(self):
        """Open the journal for this file; if the last session crashed, restore its trim and export settings."""
        try:
            self.sess = editlog.EditorSession(self.src)
        except Exception:
            self.sess = None
            return
        pending, self._pending_restore = self._pending_restore, None
        if not pending:
            return
        state, info = pending
        state = editlog.clamp_state(state, self.dur)
        self.sess.state = dict(state)  # already in the journal file; widget changes below must not rewrite it
        self.t_in = float(state.get("t_in", self.t_in))
        self.t_out = float(state.get("t_out", self.t_out))
        self.pos = float(state.get("pos", 0.0))
        if hasattr(self, "exact") and "exact" in state:
            self.exact.set(bool(state["exact"]))
        if hasattr(self, "mb") and "mb" in state:
            self.mb.delete(0, "end")
            self.mb.insert(0, state["mb"])
        self._saved_export = dict(state.get("export") or {})
        self.scrub.set(self.pos)
        self.pos_lbl.configure(text=fmt_t(self.pos))
        msg = "Restored your last trim and export settings (the Editor closed unexpectedly)."
        if info["skipped"]:
            msg += f" Skipped {len(info['skipped'])} step(s) that could not be replayed."
        self._say(msg)

    def _note(self, key, value):
        if self.sess is not None:
            try:
                self.sess.set(key, value)
            except Exception:
                pass

    def _end_session(self):
        """Clean end (file closed or another opened): the journal is not needed any more."""
        if self.sess is not None:
            try:
                self.sess.finish()
            except Exception:
                pass
            self.sess = None

    # ------------------------------------------------------------ previews (ffmpeg -> small PNGs)
    def _ff(self, args, timeout=30):
        exe = pt._find_tool("ffmpeg")
        if not exe:
            raise FileNotFoundError("ffmpeg")
        return subprocess.run([exe, "-nostdin", "-v", "error", "-y"] + args, capture_output=True, timeout=timeout,
                              creationflags=NO_WINDOW)

    def _snap(self, t):
        """Playhead time snapped to a whole frame with exact fraction math (no drift on long files)."""
        if self.rate and self.kind == "video":
            return float(tb.frame_to_time(tb.time_to_frame(t, self.rate), self.rate))
        return t

    def _frame_key(self, t, w, h):
        fr = tb.time_to_frame(t, self.rate) if self.rate else int(round(t * 1000))
        return diskcache.make_key("editor-frame", os.path.abspath(self.src), self._mtime_ns, self.kind, fr, w, h)

    def _frame_png(self, t, w, h, name):
        """One preview PNG. Frames are cached on disk (keyed by file, frame number and size), so scrubbing back
        over frames already seen, or reopening the file, costs no ffmpeg run."""
        dc = diskcache.default()
        key = None
        if dc.enabled():
            key = self._frame_key(t, w, h)
            hit = dc.get_path("editor", key)
            if hit:
                return hit
        args = [] if self.kind == "photo" else ["-ss", tb.time_str(self._snap(t))]
        args += ["-i", self.src, "-vf", f"scale={w}:{h}:force_original_aspect_ratio=decrease"]
        out = self._render_png(args, name)
        if not out:
            return None
        if key:
            return dc.put_file("editor", key, out) or out
        return out

    def _render_png(self, args, name):
        """Publish only a fresh FFmpeg result. Retry a failed child once with one thread."""
        out = os.path.join(self.tmp, name)
        try:
            with tempfile.TemporaryDirectory(dir=self.tmp) as stage:
                for attempt in range(2):
                    if self._closed:
                        break
                    candidate = os.path.join(stage, f"{attempt}.png")
                    before = ["-threads", "1", "-filter_threads", "1", "-filter_complex_threads", "1"] if attempt else []
                    after = ["-threads", "1"] if attempt else []
                    result = self._ff(before + args + after + ["-frames:v", "1", candidate])
                    if getattr(result, 'returncode', 0) == 0 and os.path.isfile(candidate) and os.path.getsize(candidate):
                        os.replace(candidate, out)
                        return out
        except (OSError, subprocess.SubprocessError):
            # Missing tool, timeout or session closed during rendering. Keep the last good frame.
            pass
        return None

    def _preview_size(self, draft=False):
        w = max(320, self.preview.winfo_width() - 8)
        h = max(180, self.preview.winfo_height() - 8)
        return (max(160, w // 2), max(90, h // 2)) if draft else (w, h)

    def _frame_async(self, t, preview=True, draft=False):
        """Render a preview frame on a worker thread. draft=True makes a half-size frame (shown 2x) for use while
        the playhead moves; one draft at a time so ffmpeg processes never pile up."""
        if draft:
            if self._draft_busy:
                self._draft_again = True
                return
            self._draft_busy = True
        w, h = self._preview_size(draft)
        self._req_id += 1
        rid = self._req_id

        def work():
            try:
                p = self._frame_png(t, w, h, f"{'draft' if draft else 'preview'}_{int(t * 1000)}.png")
            except Exception:
                p = None
            self.q.put(("preview", p, t, rid, draft))
        threading.Thread(target=work, daemon=True).start()

    def _strip_async(self):
        def work():
            paths = []
            for i in range(STRIP):
                t = self.dur * (i + 0.5) / STRIP
                if self._closed:
                    break
                try:
                    path = self._frame_png(t, 120, 68, f"strip_{i}.png")
                except Exception:
                    path = None
                paths.append((t, path))
            self.q.put(("strip", paths))
        threading.Thread(target=work, daemon=True).start()

    def _wave_async(self):
        def work():
            args = ["-i", self.src, "-filter_complex", f"showwavespic=s=1200x68:colors={self.colors['ACCENT']}"]
            self.q.put(("wave", self._render_png(args, "wave.png")))
        threading.Thread(target=work, daemon=True).start()

    def _draw_strip(self):
        c = self.strip
        c.delete("marks")
        if not self.dur:
            return
        W = max(1, c.winfo_width())
        H = c.winfo_height()
        x_in, x_out, x_pos = (W * self.t_in / self.dur, W * self.t_out / self.dur, W * self.pos / self.dur)
        c.create_rectangle(0, 0, x_in, H, fill="#000000", stipple="gray50", outline="", tags="marks")
        c.create_rectangle(x_out, 0, W, H, fill="#000000", stipple="gray50", outline="", tags="marks")
        c.create_line(x_in, 0, x_in, H, fill=self.colors["ACCENT"], width=3, tags="marks")
        c.create_line(x_out, 0, x_out, H, fill=self.colors["ACCENT"], width=3, tags="marks")
        c.create_line(x_pos, 0, x_pos, H, fill="#ffffff", width=2, tags="marks")

    def _strip_click(self, e):
        if self.dur:
            t = self.dur * e.x / max(1, self.strip.winfo_width())
            self.scrub.set(t)
            self._on_scrub(t)

    def _on_scrub(self, v):
        self.pos = float(v)
        self.pos_lbl.configure(text=fmt_t(self.pos))
        self._draw_strip()
        if self.kind == "video":
            # Dynamic resolution: while the playhead moves show half-size drafts quickly; full quality returns
            # shortly after the last move or the mouse release.
            if self._seek_job:
                self.win.after_cancel(self._seek_job)
            self._seek_job = self.win.after(DRAFT_MS, self._draft_now)
            self._settle_in(SETTLE_MS)

    def _draft_now(self):
        self._seek_job = None
        self._frame_async(self.pos, draft=True)

    def _settle_in(self, ms):
        if self._settle_job:
            self.win.after_cancel(self._settle_job)
        self._settle_job = self.win.after(ms, self._settle)

    def _settle(self):
        """Playhead stopped: full-quality frame, and remember the position in the journal."""
        self._settle_job = None
        if self._seek_job:
            self.win.after_cancel(self._seek_job)
            self._seek_job = None
        self._frame_async(self.pos)
        self._note("pos", self.pos)

    def _scrub_release(self, _e=None):
        if self.kind == "video" and self.dur:
            self._settle_in(RELEASE_MS)

    def set_in(self):
        self.t_in = min(self._snap(self.pos), self.t_out - 0.05) if self.dur else 0
        self._update_range()
        self._note("t_in", self.t_in)

    def set_out(self):
        self.t_out = max(self._snap(self.pos), self.t_in + 0.05) if self.dur else 0
        self._update_range()
        self._note("t_out", self.t_out)

    def _update_range(self):
        if self.dur:
            self.range_lbl.configure(text=f"In {fmt_t(self.t_in)}  →  Out {fmt_t(self.t_out)}   "
                                          f"({fmt_t(self.t_out - self.t_in)})")
        self._draw_strip()

    # ------------------------------------------------------------ running edits
    def run(self, tool, args):
        if not self.src or self.busy:
            return
        self.busy = True
        self._say(f"/{tool} {args}")

        def work():
            try:
                res = pt.run(tool, args)
                if isinstance(res, dict):
                    self.q.put(("log", res.get("text", "")))
                else:
                    for piece in res:
                        self.q.put(("log", str(piece.get("text", "") if isinstance(piece, dict) else piece)))
            except Exception as e:
                self.q.put(("log", f"Error: {e}"))
            self.q.put(("done",))
        threading.Thread(target=work, daemon=True).start()

    def _say(self, text):
        self.log.configure(state="normal")
        self.log.insert("end", text.strip() + "\n")
        self.log.see("end")
        self.log.configure(state="disabled")

    def _log_result(self, text):
        clean = text.replace("**", "").replace("`", "")
        self.log.configure(state="normal")
        import re
        m = re.search(r"([A-Za-z]:\\[^\n]+?\.\w{2,4}|/[^\s\n]+?\.\w{2,4})(?=\s|$|\))", clean)
        if m and os.path.exists(m.group(1).strip()):
            pre, path = clean[:m.start()], m.group(1).strip()
            self.log.insert("end", pre)
            self.log.insert("end", path, "link")
            self.log.insert("end", clean[m.end():].rstrip() + "\n")
            self._last_out = path
        else:
            self.log.insert("end", clean.rstrip() + "\n")
        self.log.see("end")
        self.log.configure(state="disabled")

    def _open_out(self, e=None):
        if self._last_out:
            folder = os.path.dirname(self._last_out)
            try:
                if sys.platform == "win32":
                    subprocess.Popen(["explorer", "/select,", self._last_out])
                else:
                    subprocess.Popen(["xdg-open", folder], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            except Exception:
                pass

    def play(self):
        if self.src:
            try:
                if sys.platform == "win32":
                    os.startfile(self.src)  # noqa
                else:
                    subprocess.Popen(["xdg-open", self.src], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            except Exception:
                pass

    # ------------------------------------------------------------ queue
    def _poll(self):
        if not self.win.winfo_exists():
            return
        try:
            while True:
                msg = self.q.get_nowait()
                kind = msg[0]
                if kind == "meta":
                    self._on_meta(msg[1])
                elif kind == "preview":
                    rid, draft = (msg[3], msg[4]) if len(msg) > 4 else (self._req_id, False)
                    if draft:
                        self._draft_busy = False
                        if self._draft_again and self._seek_job is None:
                            self._draft_again = False
                            self._frame_async(self.pos, draft=True)
                        self._draft_again = False
                    if msg[1] and rid >= self._shown_id:
                        try:
                            img = tk.PhotoImage(file=msg[1])
                            if draft:
                                img = img.zoom(2)
                            self._imgs["preview"] = img
                            self.preview.configure(image=img, text="")
                            if not draft:
                                self._shown_id = rid
                        except tk.TclError:
                            pass  # a cache file removed while loading: the next frame will replace it
                elif kind == "strip":
                    self.strip.delete("all")
                    W = max(1, self.strip.winfo_width())
                    for i, (t, p) in enumerate(msg[1]):
                        if p:
                            try:
                                img = tk.PhotoImage(file=p)
                            except tk.TclError:
                                continue
                            self._imgs[f"s{i}"] = img
                            self.strip.create_image(W * i / STRIP + W / STRIP / 2, 37, image=img)
                    self._draw_strip()
                elif kind == "wave" and msg[1]:
                    try:
                        img = tk.PhotoImage(file=msg[1])
                    except tk.TclError:
                        continue
                    self._imgs["wave"] = img
                    self.strip.delete("all")
                    self.strip.create_image(0, 0, image=img, anchor="nw")
                    self._draw_strip()
                elif kind == "log":
                    if msg[1].strip():
                        self._log_result(msg[1])
                elif kind == "done":
                    self.busy = False
        except queue.Empty:
            pass
        self._poll_job = self.win.after(60 if self.busy else 150, self._poll)

    def _on_destroy(self, event):
        if event.widget is self.win:
            self._release()

    def _release(self):
        if self._closed:
            return
        self._closed = True
        if QuickEditor._open is self:
            QuickEditor._open = None
        for job in (self._seek_job, self._poll_job, self._style_job, self._settle_job):
            if job:
                self.win.after_cancel(job)
        self._end_session()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def close(self):
        if not self._closed:
            self._release()
            self.win.destroy()
