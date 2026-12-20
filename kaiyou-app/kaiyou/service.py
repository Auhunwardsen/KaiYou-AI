"""KaiYouService — the in-process facade the desktop GUI (and the tiny API server) call.

All methods are thread-safe. chat() is a generator yielding event dicts:
    {"type":"meta","conv_id":N} · {"type":"token","text":...} · {"type":"done","message_id":N}
    or {"type":"error","text":...}
"""
import logging
import logging.handlers
import os
import re
import shutil
import sys
import threading

from . import commands, config, firstrun, model_setup, preferences
from .brain import Brain
from .config import Config
from .llm import LLM, NOT_INSTALLED, Cancelled, OllamaError, _is_yes
from .plugins import PluginManager
from .store import USER_KINDS, Store

log = logging.getLogger("kaiyou")
MAX_IMPORT = 1024 ** 3  # 1 GB


def setup_logging():
    if getattr(log, "_kaiyou_setup", False):
        return
    log.setLevel(logging.INFO)
    try:
        h = logging.handlers.RotatingFileHandler(config.path("data", "kaiyou.log"), maxBytes=512 * 1024,
                                                 backupCount=2, encoding="utf-8")
        h.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(threadName)s: %(message)s"))
        log.addHandler(h)
    except OSError:
        pass
    if sys.stderr is not None and getattr(sys.stderr, "isatty", lambda: False)():
        sh = logging.StreamHandler()
        sh.setLevel(logging.WARNING)
        log.addHandler(sh)
    log.propagate = False
    log._kaiyou_setup = True


def _title(msg):
    line = msg.strip().splitlines()[0] if msg.strip() else "New chat"
    return line[:48] + ("…" if len(line) > 48 else "")


class KaiYouService:
    def __init__(self, home=None, start_workers=True):
        if home:
            os.environ["KAIYOU_HOME"] = home
        config.ensure_dirs()
        setup_logging()
        self.cfg = Config()
        self.store = Store(config.path("data", "nova.db"))
        self.llm = LLM(self.cfg)
        self.brain = Brain(self.cfg, self.store, self.llm)
        self.setup = firstrun.Setup(self.cfg, self.llm)
        self._pending_pull = ""   # model KaiYou offered to download; the next "yes" starts it
        self.plugins = PluginManager(reserved=commands.reserved_names())
        self.plugins.ctx_factory = lambda: self._ctx()
        from . import safemode
        safemode.install_hooks()
        self.safe_mode = safemode.begin() if start_workers else False
        if not self.safe_mode:
            try:
                self.plugins.load_all()
            except Exception:
                log.exception("plugin loading failed")
        self.brain.idle_hooks = [self.plugins.run_idle, lambda: commands.run_builtin_idle(self._ctx())]
        self.on_focus = None    # GUI sets: called (from an API thread) to raise the window
        self.on_quit = None     # GUI sets: called (from an API thread) when /api/shutdown is hit
        self._active = set()    # cancel events of in-flight chats
        self._lock = threading.Lock()
        from .agent_runtime.chat import Team
        self.team = Team(self.brain)
        self._closed = False
        if start_workers:
            self.brain.start()
            safemode.healthy_timer()

    def _ctx(self, conv_id=None, cancel=None):
        ctx = commands.Ctx(self.cfg, self.store, self.llm, self.brain, self.plugins, conv_id, cancel)
        ctx.team = self.team
        return ctx

    # ------------------------------------------------------------ status
    def status(self):
        c = self.store.counts()
        return {"ok": True, "ollama": self.llm.is_up(), "name": self.cfg.get("name"),
                "model": self.cfg.active_model(), "embed_model": self.cfg.get("embed_model"),
                "lite": self.cfg.get("lite"),
                "counts": {k: c.get(k, 0) for k in ("memory", "idea", "note", "todo", "chunks")},
                "learning": self.brain.learning, "alerts": len(self.store.list_alerts()),
                "working_on": self.brain.working_on}

    def needs_setup(self):
        """True once per session while the first-run profile was neither finished nor skipped.
        The window then sends "/setup" for the user. Never blocks: every step can be skipped."""
        return self.setup.should_offer()

    def friendly_error(self, e):
        """A short message for a model problem, with what to do next. Remembers an offered download."""
        kind = getattr(e, "kind", "")
        if kind == "not_running" and not model_setup.ollama_installed():
            return NOT_INSTALLED
        if kind == "model_missing":
            model = getattr(e, "model", "") or self.cfg.active_model()
            size = model_setup.size_gb(model)
            self._pending_pull = model
            return (f"The model '{model}' isn't installed yet. I can download it for you"
                    + (f" (about {size:g} GB)" if size else "") + ". Reply `yes` to download it, or type `/model setup` "
                    "to pick a model that fits this PC. Nothing is downloaded unless you say yes.")
        return str(e) or "The model did not answer. Try again."

    def _pull_pending(self, cancel):
        """The user said yes to the offered download."""
        model, self._pending_pull = self._pending_pull, ""
        yield f"Downloading **{model}**. You can keep using the PC.\n"
        last = -10
        try:
            for p in self.llm.pull(model):
                if cancel.is_set():
                    raise Cancelled()
                if p.get("total"):
                    pct = int(100 * p.get("completed", 0) / p["total"])
                    if pct >= last + 10:
                        yield f"\n- {p.get('status', '')}: {pct}%"
                        last = pct
        except OllamaError as e:
            yield "\n" + self.friendly_error(e)
            return
        yield "\n\nInstalled. Send your message again."

    def commands(self):
        return commands.list_commands(self.plugins)

    def activity(self, limit=100):
        """Background activity feed, newest first: [{"time","source","text"}]."""
        return list(self.brain.activity)[-limit:][::-1]

    def working_on(self):
        return self.brain.working_on

    # ------------------------------------------------------------ conversations
    def conversations(self):
        return self.store.list_convs()

    def conversation(self, conv_id):
        conv = self.store.get_conv(int(conv_id))
        if not conv:
            raise KeyError("conversation not found")
        msgs = [{"id": m["id"], "role": m["role"], "content": m["content"], "rating": m["rating"]}
                for m in self.store.get_messages(conv["id"]) if m["role"] in ("user", "assistant")]
        return {"id": conv["id"], "title": conv["title"], "messages": msgs}

    def delete_conversation(self, conv_id):
        self.store.delete_conv(int(conv_id))

    # ------------------------------------------------------------ chat
    def _foreground_answer(self, conv_id, msg, user_mid, cancel):
        with self.team.pool.foreground():
            if not cancel.is_set():
                yield from self.brain.respond(conv_id, msg, exclude_mid=user_mid, cancel=cancel)

    def chat(self, conv_id, message):
        msg = (message or "").strip()
        if not msg:
            yield {"type": "error", "text": "Empty message."}
            return
        cancel = threading.Event()
        with self._lock:
            closed = self._closed
            if not closed:
                self._active.add(cancel)
        if closed:
            yield {"type": "error", "text": "KaiYou is shutting down."}
            return
        gen = None
        try:
            command_text = msg if msg.startswith("/") else preferences.chat_command(msg)
            name = commands.parse(command_text)[0] if command_text else None
            name = commands.ALIASES.get(name, name)
            if name == "new":
                conv_id = self.store.create_conv("New chat")
                yield {"type": "meta", "conv_id": conv_id}
                text = "New chat started — what are we working on?"
                yield {"type": "token", "text": text}
                yield {"type": "done", "message_id": self.store.add_message(conv_id, "assistant", text)}
                return
            conv = self.store.get_conv(int(conv_id)) if conv_id else None
            if conv is None:
                conv_id = self.store.create_conv(_title(msg))
            else:
                conv_id = conv["id"]
                if conv["title"] == "New chat":
                    self.store.update_conv(conv_id, title=_title(msg))
            yield {"type": "meta", "conv_id": conv_id}
            user_mid = self.store.add_message(conv_id, "user", msg)
            setup_gen = None
            if self._pending_pull and not name:
                if _is_yes(msg):
                    setup_gen = self._pull_pending(cancel)
                else:
                    self._pending_pull = ""  # anything else means no
            if setup_gen is None and self.setup.wants(msg):
                setup_gen = self.setup.handle(msg, cancel)
            if setup_gen is not None:
                name = "setup"
                gen = setup_gen
            elif name:
                gen = commands.dispatch(command_text, self._ctx(conv_id, cancel))
            else:
                try:
                    from . import evolve
                    evolve.record_chat()
                except Exception:
                    pass
                gen = self._foreground_answer(conv_id, msg, user_mid, cancel)
            parts, stopped = [], False
            try:
                for piece in gen:
                    if cancel.is_set():
                        raise Cancelled()
                    if piece:
                        parts.append(piece)
                        yield {"type": "token", "text": piece}
            except Cancelled:
                stopped = True
                parts.append("\n\n_(stopped)_")
                yield {"type": "token", "text": "\n\n_(stopped)_"}
            except OllamaError as e:
                if parts:
                    cut = "\n\n_(the answer was cut off)_" if e.kind in ("cut", "timeout") else ""
                    self.store.add_message(conv_id, "assistant", "".join(parts) + cut)
                yield {"type": "error", "text": self.friendly_error(e)}
                return
            full = "".join(parts)
            if not full.strip() and not stopped and not name:
                yield {"type": "error", "text": "The model sent an empty answer. Try rephrasing, or switch to a "
                       "smaller model with /lite."}
                return
            for note in ([] if name else self._notices()):
                yield {"type": "token", "text": f"\n\n_({note})_"}
                full += f"\n\n_({note})_"
            mid = self.store.add_message(conv_id, "assistant", full)
            if not name and not stopped and full.strip():
                self.brain.queue_exchange(conv_id, msg, full)
            yield {"type": "done", "message_id": mid}
        except Exception as e:
            log.exception("chat failed")
            yield {"type": "error", "text": f"Something went wrong inside KaiYou ({type(e).__name__}). "
                   "Try again; details are in data/kaiyou.log."}
        finally:
            try:
                if gen is not None:
                    gen.close()
            except Exception:
                log.exception("chat cleanup failed")
            finally:
                with self._lock:
                    self._active.discard(cancel)

    def _notices(self):
        try:
            out = self.llm.pop_notices()
            return [str(n) for n in out] if isinstance(out, list) else []
        except Exception:
            return []

    def stop(self):
        """Cancel every in-flight generation ASAP."""
        with self._lock:
            for ev in self._active:
                ev.set()
        self.llm.cancel_all()

    def feedback(self, message_id, rating, note=""):
        self.brain.feedback(int(message_id), int(rating), note or "")

    # ------------------------------------------------------------ items
    @staticmethod
    def _pub(it):
        return {"id": it["id"], "kind": it["kind"], "text": it["text"], "done": bool(it["done"]),
                "created": it["created"]}

    def items(self, kind="", q=""):
        kinds = [kind] if kind in USER_KINDS else list(USER_KINDS)
        if q and q.strip():
            res = self.brain.search_items(q, kinds=kinds, k=50, min_sim=0.3)
        else:
            res = self.store.list_items(kinds, limit=1000)
        return [self._pub(i) for i in res]

    def add_item(self, kind, text):
        if kind not in USER_KINDS:
            raise ValueError(f"kind must be one of {', '.join(USER_KINDS)}")
        text = (text or "").strip()
        if not text:
            raise ValueError("text is empty")
        rid, created = self.brain.add_item(kind, text, importance=4 if kind == "memory" else 3,
                                           meta={"source": "user"})
        out = self._pub(self.store.get_item(rid))
        out["existing"] = not created
        return out

    def update_item(self, item_id, text=None, done=None):
        item = self.store.get_item(int(item_id))
        if not item:
            raise KeyError("item not found")
        if text is not None and text.strip() and text.strip() != item["text"]:
            self.brain.update_item_text(item["id"], text.strip())
        if done is not None:
            self.store.update_item(item["id"], done=bool(done))

    def delete_item(self, item_id):
        if not self.store.delete_item(int(item_id)):
            raise KeyError("item not found")

    # ------------------------------------------------------------ alerts
    def alerts(self):
        return [{"id": a["id"], "text": a["text"], "created": a["created"]} for a in self.store.list_alerts()]

    def dismiss_alert(self, alert_id):
        self.store.dismiss_alert(int(alert_id))

    # ------------------------------------------------------------ settings
    def settings(self):
        return self.cfg.as_dict()

    def update_settings(self, partial):
        old = self.cfg.as_dict()
        new = self.cfg.update(partial or {})
        if new["embed_model"] != old["embed_model"]:
            threading.Thread(target=self.brain.check_embed_model, daemon=True).start()
        added = [f for f in new["watch_folders"] if f not in old["watch_folders"]]
        if added:
            self.brain.rescan_folders(added)
        return new

    # ------------------------------------------------------------ files / other apps
    def import_file(self, src_path):
        """Copy a user-chosen file into ~/KaiYou/uploads (unique name). Returns the new path."""
        src = os.path.abspath(os.path.expanduser(str(src_path).strip().strip('"')))
        if not os.path.isfile(src):
            raise FileNotFoundError(src)
        if os.path.getsize(src) > MAX_IMPORT:
            raise ValueError("file is larger than 1 GB")
        name = re.sub(r'[<>:"/\\|?*\x00-\x1f]+', "_", os.path.basename(src)).strip(" .") or "file"
        base, ext = os.path.splitext(name)
        dest = config.path("uploads", name)
        n = 1
        while os.path.exists(dest):
            dest = config.path("uploads", f"{base}_{n}{ext}")
            n += 1
        shutil.copyfile(src, dest)
        return dest

    def ask(self, question, context="", source=""):
        return self.brain.ask(question, context or "", source or "")

    # ------------------------------------------------------------ shutdown
    def shutdown(self):
        with self._lock:
            if self._closed:
                return
            self._closed = True
        try:
            from . import safemode
            if self.safe_mode is not None:
                safemode.mark_healthy()
        except Exception:
            pass
        self.stop()
        self.team.close()
        self.brain.shutdown()
        if self.brain._worker is not None:
            self.brain._worker.join(timeout=2)
        try:
            if self.llm.is_up(max_age=0):
                loaded = self.llm.loaded_models()
                for name in (self.cfg.active_model(), self.cfg.get("embed_model")):
                    if name in loaded or f"{name}:latest" in loaded:
                        self.llm.unload(name)  # give the VRAM back (FL Studio etc.)
        except Exception:
            pass
        from . import owned
        owned.stop_ollama(self.llm.loaded_models)
        owned.stop_all()
        try:
            self.store.close()
            from . import learn
            learn.close()
        except Exception:
            pass
