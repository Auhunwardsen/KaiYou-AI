"""Slash-command dispatcher.

dispatch(text, ctx) returns a generator of text pieces, so long-running commands
(/learn, /decompile, /reflect, /model pull) stream progress into the chat.

Sources of commands, in priority order:
  1. Core commands in REGISTRY (this file).
  2. Built-in command modules (BUILTIN_MODULES), imported lazily and skipped if missing.
     Each exposes COMMANDS {name: {"usage","desc","group"}} and
     run(name, args) -> {"text", "needs_confirm", "confirm_cmd", ["llm_followup"]} or an iterator of str.
  3. Plugins from ~/KaiYou/plugins (see plugins.py).
"""
import ast
import difflib
import io
import importlib
import logging
import math
import os
import re
import threading
import time

from . import config, preferences
from .llm import Cancelled, OllamaError
from .plugins import PluginContext
from .store import USER_KINDS

log = logging.getLogger("kaiyou")
START_TIME = time.time()

BUILTIN_MODULES = ["kaiyou.pctools", "kaiyou.optimize", "kaiyou.journal", "kaiyou.safemode", "kaiyou.powertools", "kaiyou.music", "kaiyou.daily",
                   "kaiyou.labs", "kaiyou.export_presets", "kaiyou.diskcache", "kaiyou.skins", "kaiyou.create", "kaiyou.jobs", "kaiyou.model3d", "kaiyou.videogen", "kaiyou.learn", "kaiyou.craft", "kaiyou.absorb", "kaiyou.webmind", "kaiyou.explorer", "kaiyou.evolve", "kaiyou.selfrepair", "kaiyou.firstrun",
                   "kaiyou.approvals", "kaiyou.diagnostics", "kaiyou.manifest"]
RAW_FOLLOWUP = {"research", "web", "price", "learnweb"}  # modules that send a complete, source-grounded prompt
ALWAYS_ON = {"kaiyou.optimize", "kaiyou.journal", "kaiyou.evolve"}  # safety + maintenance can't be switched off
_DEFAULT_GROUPS = {"kaiyou.approvals": "Safety", "kaiyou.diagnostics": "Self", "kaiyou.manifest": "Self", "kaiyou.safemode": "Safety", "kaiyou.pctools": "PC", "kaiyou.optimize": "PC", "kaiyou.journal": "PC", "kaiyou.powertools": "Power tools",
                   "kaiyou.music": "Music", "kaiyou.daily": "Daily", "kaiyou.labs": "Labs",
                   "kaiyou.webmind": "Self", "kaiyou.evolve": "Self", "kaiyou.absorb": "Self", "kaiyou.craft": "Media", "kaiyou.export_presets": "Media", "kaiyou.diskcache": "Tools", "kaiyou.skins": "Media", "kaiyou.create": "Create", "kaiyou.jobs": "Create", "kaiyou.model3d": "Media", "kaiyou.videogen": "Media", "kaiyou.learn": "Self", "kaiyou.selfrepair": "Self"}


class Ctx(PluginContext):
    """Everything a command needs. `plugins` is the PluginManager (may be None)."""

    tier_gate = True      # False for the local CLI and for tests that run commands directly

    def __init__(self, cfg, store, llm, brain, plugins, conv_id=None, cancel=None, tier_gate=True):
        super().__init__(llm, store, brain, cfg, conv_id, cancel)
        self.plugins = plugins
        self.tier_gate = tier_gate


# ---------------------------------------------------------------- lazy modules
_mod_cache = {}
_import_retry_at = {}
_IMPORT_RETRY_SECONDS = 30


def _load(modname):
    """Cache successful imports and briefly back off after a missing dependency."""
    if modname in _mod_cache:
        return _mod_cache[modname]
    if modname in _import_retry_at and time.monotonic() < _import_retry_at[modname]:
        return None
    try:
        mod = importlib.import_module(modname)
    except ImportError as e:
        if getattr(e, "name", None) != modname:  # a missing dependency inside the module
            log.warning("%s could not import: %s", modname, e)
        mod = None
    except Exception:
        log.exception("%s failed to import", modname)
        mod = None
    if mod is None:
        _import_retry_at[modname] = time.monotonic() + _IMPORT_RETRY_SECONDS
    else:
        _mod_cache[modname] = mod
        _import_retry_at.pop(modname, None)
    return mod


def _decompiler():
    return _load("kaiyou.decompiler")


_disabled_cache = {"mtime": None, "val": set()}


def disabled_modules():
    """Modules switched off by /tune (read from config.json, cached by mtime)."""
    p = config.path("data", "config.json")
    try:
        mt = os.path.getmtime(p)
    except OSError:
        return set()
    if mt != _disabled_cache["mtime"]:
        try:
            import json as _json
            with open(p, encoding="utf-8") as f:
                _disabled_cache["val"] = {config.current_module(m) for m in _json.load(f).get("disabled_modules") or []} - ALWAYS_ON
        except Exception:
            _disabled_cache["val"] = set()
        _disabled_cache["mtime"] = mt
    return _disabled_cache["val"]


def _builtin_commands():
    """{name: (module, spec)} from all importable BUILTIN_MODULES (first module wins)."""
    out = {}
    off = disabled_modules()
    for modname in BUILTIN_MODULES:
        if modname in off:
            continue
        mod = _load(modname)
        cmds = getattr(mod, "COMMANDS", None) if mod else None
        if not isinstance(cmds, dict) or not callable(getattr(mod, "run", None)):
            continue
        for name, spec in cmds.items():
            name = str(name).lstrip("/").lower()
            if name not in REGISTRY and name not in out:
                spec = dict(spec) if isinstance(spec, dict) else {}
                spec.setdefault("group", _DEFAULT_GROUPS.get(modname, "Tools"))
                out[name] = (mod, spec)
    return out


_idle_threads = {}
_last_idle = [0.0]
IDLE_EVERY, IDLE_BUDGET = 600, 20.0


def run_builtin_idle(ctx, force=False):
    """Call on_idle(ctx) of every built-in module (from the learner's idle cycle).

    At most every 10 minutes, each in its own thread, waiting at most IDLE_BUDGET seconds overall.
    A non-empty string result becomes an alert (shown by /alerts and the GUI). Nothing here ever
    *acts* on the PC — alerts only suggest the command to run (which still needs "yes").
    """
    if not force and time.time() - _last_idle[0] < IDLE_EVERY:
        return
    from . import polite
    ok, why = polite.ok_to_work()
    if not ok and not force:
        ctx.brain.log_activity("polite", f"Background checks paused: {why}")
        return
    _last_idle[0] = time.time()
    started = []
    off = disabled_modules()
    for modname in BUILTIN_MODULES:
        if modname in off:
            continue
        mod = _load(modname)
        fn = getattr(mod, "on_idle", None) if mod else None
        if not callable(fn):
            continue
        prev = _idle_threads.get(modname)
        if prev is not None and prev.is_alive():
            continue

        def work(fn=fn, modname=modname):
            polite.background_thread(True)  # low CPU / disk / memory priority for this thread
            try:
                res = fn(_idle_ctx(ctx))
                src = modname.rsplit(".", 1)[-1]
                if isinstance(res, str) and res.strip():
                    ctx.store.add_alert(res.strip(), source=src)
                    ctx.brain.log_activity(src, res.strip()[:200])
                else:
                    ctx.brain.log_activity(src, "All good")
            except Exception:
                log.exception("%s.on_idle failed", modname)

        t = threading.Thread(target=work, name=f"idle-{modname}", daemon=True)
        _idle_threads[modname] = t
        t.start()
        started.append(t)
    deadline = time.time() + IDLE_BUDGET
    for t in started:
        t.join(max(0.0, deadline - time.time()))


# ---------------------------------------------------------------- helpers
def _bullets(items, numbered=False, show_id=True):
    out = []
    for i, it in enumerate(items, 1):
        mark = f"{i}." if numbered else "-"
        ident = f" `#{it['id']}`" if show_id else ""
        text = f"~~{it['text']}~~" if it.get("done") else it["text"]
        out.append(f"{mark} {text}{ident}")
    return "\n".join(out)


def _date(ts):
    return time.strftime("%b %d", time.localtime(ts or time.time()))


def _clean_path(args):
    return args.strip().strip('"').strip("'")


def _learn_options(args):
    """Extract /learn options without treating Windows path backslashes as escapes."""
    raw = args.strip()
    topic = None
    match = re.search(r"(?<!\S)--topic(?:=|\s+)(?:\"([^\"]*)\"|'([^']*)'|([^\s]+))(?=\s|$)", raw)
    if match:
        topic = next((value for value in match.groups() if value is not None), "").strip()
        raw = raw[:match.start()] + " " + raw[match.end():]
        if not topic or topic.startswith("--"):
            return "", None, False, "`--topic` needs a topic name."
    deep = bool(re.search(r"(?<!\S)--deep(?!\S)", raw))
    raw = re.sub(r"(?<!\S)--deep(?!\S)", " ", raw)
    if re.search(r"(?<!\S)--[A-Za-z][\w-]*", raw):
        return "", None, False, "Unknown `/learn` option. Use `--deep` or `--topic \"phrase\"`."
    return _clean_path(raw), topic, deep, None


def _oneline(text):
    return re.sub(r"\s+", " ", text)


def _cancelled(ctx):
    return ctx.cancel is not None and ctx.cancel.is_set()


# Commands that stop for an owner's approval before they run (permission tier 3). Empty on purpose:
# most tier-3 commands are ordinary tools the tests and the CLI expect to run at once. Add a name here
# when that command is one the owner should confirm first (see kaiyou/approvals.py, T-12).
GATED_TIERS = frozenset()


def _usage_of(name, ctx):
    entry = REGISTRY.get(name)
    if entry:
        return entry.get("usage", "")
    try:
        from . import capabilities
        reg = capabilities.get_registry(getattr(ctx, "plugins", None))
        cap = reg.get(name)
        return cap.usage if cap else ""
    except Exception:
        return ""


def _tier_gate(name, ctx):
    """One question before a gated tier-3 command runs. None means go ahead (or nothing to ask)."""
    if not name or name not in GATED_TIERS:
        return None
    if not getattr(ctx, "tier_gate", True):
        return None
    try:
        from . import approvals, capabilities
        reg = capabilities.get_registry(getattr(ctx, "plugins", None))
        if reg.tier_of(name) < 3 or approvals.approved(name):
            return None
        if approvals.asks_yes(_usage_of(name, ctx)):
            return approvals.confirm_prompt(name)
        return approvals.pending(name)
    except Exception:      # the gate never stops a command because the gate itself failed
        log.exception("tier gate failed")
        return None


# ---------------------------------------------------------------- registry
REGISTRY = {}   # name -> dict(usage, desc, group, fn)
ALIASES = {"h": "help", "?": "help", "mem": "memories", "rem": "remember", "td": "todos", "k": "knowledge",
           "dec": "decompile", "decomp": "decompile", "c": "calc", "s": "search", "models": "model"}
GROUP_ORDER = ["Chat", "Daily", "Memory", "Ideas & Notes", "Knowledge", "Research", "Music", "Media", "Create", "Files", "PC",
               "Safety", "Power tools", "Labs", "Games", "Study", "Self", "Tools", "AI Model", "Plugins"]


def command(name, usage, desc, group):
    def deco(fn):
        REGISTRY[name] = {"usage": usage, "desc": desc, "group": group, "fn": fn}
        return fn
    return deco


def list_commands(plugins=None):
    """[{"cmd","usage","desc","group"}] for /help, /api/commands and the GUI's autocomplete."""
    from . import capabilities
    caps, _problems = capabilities.collect(REGISTRY, _builtin_commands(), getattr(plugins, "commands", None), ALIASES,
                                           window=False)
    out = [c.as_listing() for c in caps]
    rank = {g: i for i, g in enumerate(GROUP_ORDER)}
    out.sort(key=lambda c: rank.get(c["group"], len(GROUP_ORDER) - 1.5))  # unknown groups before Plugins
    return out


def all_names(plugins=None):
    return [c["cmd"][1:] for c in list_commands(plugins)] + list(ALIASES)


def reserved_names():
    """Names plugins may not take over."""
    from .capabilities import WINDOW_NAMES
    return set(REGISTRY) | set(ALIASES) | set(WINDOW_NAMES) | set(_builtin_commands())


def parse(text):
    text = text.strip()
    if not text.startswith("/"):
        return None, text
    head, _, args = text[1:].partition(" ")
    if "\n" in head:  # "/note\nmulti-line"
        head, _, rest = head.partition("\n")
        args = rest + (" " + args if args else "")
    return head.lower(), args.strip()


def dispatch(text, ctx):
    """Run a slash command. Always yields strings; never raises except Cancelled. Usage is recorded for /tune."""
    name, args = parse(text)
    name = ALIASES.get(name, name)
    t0, ok = time.time(), True
    try:
        for piece in _dispatch(text, ctx):
            if isinstance(piece, str) and piece.startswith("\nWarning: `/"):
                ok = False
            yield piece
    finally:
        try:
            from . import evolve
            src = "core" if name in REGISTRY else ("plugin" if ctx.plugins is not None and name in ctx.plugins.commands
                                                   else "builtin")
            evolve.record_usage(name or "?", time.time() - t0, ok, src)
            from . import learn
            if name != "learned" or args.strip().lower() != "reset":
                learn.note("command", "run", ok, time.time() - t0, name=name or "?", kind=src)
        except Exception:
            pass


def _dispatch(text, ctx):
    name, args = parse(text)
    name = ALIASES.get(name, name)
    try:
        blocked = _tier_gate(name, ctx)
        if blocked:
            yield blocked
            return
        if name in REGISTRY:
            out = REGISTRY[name]["fn"](args, ctx)
        else:
            builtins = _builtin_commands()
            if name in builtins:
                out = _run_builtin(builtins[name][0], name, args, ctx)
            elif ctx.plugins is not None and name in ctx.plugins.commands:
                out = ctx.plugins.run(name, args, ctx)
            elif name == "timer":
                out = "`/timer` runs in the KaiYou window (it isn't available from other apps)."
            else:
                out = _unknown(name, ctx, args)
        if isinstance(out, str):
            yield out
        elif out is not None:
            yield from out
    except Cancelled:
        raise
    except OllamaError as e:
        yield f"\nWarning: {e}"
    except Exception as e:
        log.exception("command /%s failed", name)
        yield f"\nWarning: `/{name}` failed: {type(e).__name__}: {e}"


def _unknown(name, ctx, args=""):
    close = difflib.get_close_matches(name or "", all_names(ctx.plugins), n=3, cutoff=0.5)
    # Extra suggestions by meaning (kaiyou/intent.py). Only suggested, never run. Names above stay first.
    try:
        from . import capabilities, intent
        reg = capabilities.get_registry(ctx.plugins)
        for cap, _score in intent.suggestions(f"{name or ''} {args or ''}", reg, 3):
            if cap.name not in close and len(close) < 3:
                close.append(cap.name)
    except Exception:
        log.exception("intent suggestions failed")
    hint = (" Did you mean " + ", ".join(f"`/{c}`" for c in close) + "?") if close else ""
    return f"Unknown command `/{name}`.{hint} Type `/help` to see everything I can do."


def _idle_ctx(ctx):
    """A context of its own for one idle step (its own cancel token, no conversation).

    The idle cycle runs in a thread while the owner may be mid-answer in the same window; sharing the
    window's cancel token would let a cancel in chat stop a background step, and the reverse."""
    if threading.current_thread() is threading.main_thread():
        return ctx
    try:
        return Ctx(ctx.cfg, ctx.store, ctx.llm, ctx.brain, ctx.plugins, None, None)
    except Exception:
        log.exception("could not copy the context for an idle step")
        return ctx


def _explorer_svc(ctx):
    """What kaiyou.explorer needs: config, store, brain, llm, plugins and conv_id. None if any is missing.

    explorer may run in a background thread (the idle cycle), and a context that is busy streaming an
    answer must not be shared with it: that one gets a copy of its own with the same store, config and
    model, and no conversation or cancel token."""
    if any(getattr(ctx, a, None) is None for a in ("cfg", "store", "brain", "llm", "plugins")):
        return None
    if threading.current_thread() is not threading.main_thread():
        return _idle_ctx(ctx)
    return ctx


def _run_builtin(mod, name, args, ctx):
    """Run a built-in module command: dict result (pctools contract) or a streaming iterator."""
    if name == "research" and mod.__name__ == "kaiyou.powertools":
        res = mod.run(name, args, store=ctx.store)
    elif mod.__name__ == "kaiyou.explorer":
        res = mod.run(name, args, svc=_explorer_svc(ctx))
    else:
        res = mod.run(name, args)
        if name == "learnweb" and args.strip() == "now" and mod.__name__ == "kaiyou.webmind":
            from . import web_index
            web_index.refresh(ctx)
    if res is None:
        return
    if isinstance(res, str):
        yield res
        return
    if not isinstance(res, dict):  # generator / iterator: stream it
        for piece in res:
            if _cancelled(ctx):
                raise Cancelled()
            yield piece.get("text", "") if isinstance(piece, dict) else str(piece)
        return
    text = res.get("text", "")
    if res.get("needs_confirm") and res.get("confirm_cmd") and res["confirm_cmd"] not in text:
        text += f"\n\nType `{res['confirm_cmd']}` to go ahead."
    yield text
    follow = res.get("llm_followup")
    if follow and (res.get("followup_mode") == "raw" or name in RAW_FOLLOWUP):
        # The module wrote a complete prompt (e.g. "answer ONLY from these sources with [n] citations").
        yield "\n\n---\n"
        msgs = [{"role": "system", "content": ctx.brain.system_prompt(
                    {"memories": [], "examples": [], "corrections": [], "knowledge": []})},
                {"role": "user", "content": str(follow)[:16000]}]
        try:
            yield from ctx.llm.chat_stream(msgs, cancel=ctx.cancel)
        except OllamaError as e:
            yield f"(No AI summary: {e})"
        return
    if follow:
        yield "\n\n---\n"
        msgs = [{"role": "system", "content": ctx.brain.system_prompt(
                    {"memories": [], "examples": [], "corrections": [], "knowledge": []})},
                {"role": "user", "content": (
                    f"Here is the output of the /{name} tool:\n\n{str(text)[:10000]}\n\n"
                    f"Task: {str(follow)[:2000]}\nBe concise and concrete. Use only facts from the output.")}]
        try:
            yield from ctx.llm.chat_stream(msgs, cancel=ctx.cancel)
        except OllamaError as e:
            yield f"(No AI summary: {e})"


# ================================================================ Chat
@command("sources", "/sources", "Show file names and memory IDs supplied for the last chat answer", "Chat")
def cmd_sources(args, ctx):
    return ctx.brain.answer_sources(ctx.conv_id)


@command("help", "/help [command | words]", "Show all commands, grouped, or find one by plain words", "Chat")
def cmd_help(args, ctx):
    cmds = list_commands(ctx.plugins)
    if args:
        want = "/" + ALIASES.get(args.lstrip("/").lower(), args.lstrip("/").lower())
        for c in cmds:
            if c["cmd"] == want:
                return f"**{c['usage']}** — {c['desc']}"
        found = _find_by_words(args, ctx)
        if found:
            return found
        return _unknown(want[1:], ctx)
    out = ["# KaiYou commands", "Just type normally to chat. Commands start with `/`. "
           "Try `/help <words>` to find a command, for example `/help free up disk space`."]
    group = None
    for c in cmds:
        if c["group"] != group:
            group = c["group"]
            out.append(f"\n**{group}**")
        out.append(f"- `{c['usage']}` — {c['desc']}")
    return "\n".join(out)


_EFFECT_NOTE = {"read": " (only shows things)", "change": " (changes your KaiYou data)", "system": " (asks first)"}


def _cap_line(cap):
    return f"- `{cap.usage}` — {cap.description}{_EFFECT_NOTE.get(cap.effect, '')}"


def _find_by_words(words, ctx, intro="Nothing is called that, but these look closest (nothing was run):"):
    """Markdown list of capabilities matching plain words, or "" when none match."""
    from . import capabilities, intent
    found = intent.suggestions(words, capabilities.get_registry(ctx.plugins), 4)
    if not found:
        return ""
    return intro + "\n" + "\n".join(_cap_line(c) for c, _ in found)


def _hub_view(hub, args, ctx, lead):
    from . import capabilities
    if args.strip():
        found = _find_by_words(args, ctx, "Closest commands (nothing was run):")
        return found or f"No command matches that. {lead}"
    reg = capabilities.get_registry(ctx.plugins)
    members = sorted(reg.by_hub(hub), key=lambda c: c.name)
    return f"**{hub.capitalize()}** — {lead}\n" + "\n".join(_cap_line(c) for c in members)


@command("ask", "/ask [words]", "Questions and tasks: lists them, or finds the command for what you describe", "Chat")
def cmd_ask(args, ctx):
    return _hub_view("ask", args, ctx, "Just type normally to chat with me.")


@command("status", "/status [words]", "How things are: memory and activity, or find a status command by words", "Chat")
def cmd_status(args, ctx):
    if args.strip():
        return _hub_view("status", args, ctx, "Type `/status` alone for the summary.")

    def parts():
        yield from _dispatch("/stats", ctx)  # not dispatch: this counts as one use of /status
        yield "\n\n---\n\n"
        yield from _dispatch("/working", ctx)
        yield "\n\n" + _hub_view("status", "", ctx, "all status commands:")
    return parts()


@command("system", "/system [words]", "Your PC, apps and settings: lists them, or finds a command by words", "Chat")
def cmd_system(args, ctx):
    return _hub_view("system", args, ctx, "commands for your PC, apps, projects and settings.")


@command("new", "/new", "Start a fresh chat", "Chat")
def cmd_new(args, ctx):
    return "New chat started — what are we working on?"


@command("save", "/save [title]", "Save my last answer as a note", "Chat")
def cmd_save(args, ctx):
    if not ctx.conv_id:
        return "Nothing to save yet."
    for m in reversed(ctx.store.get_messages(ctx.conv_id, last=12)):
        if m["role"] == "assistant" and m["content"].strip():
            title = args or m["content"].strip().splitlines()[0][:80]
            rid, _ = ctx.brain.add_item("note", m["content"].strip(), meta={"title": title, "conv_id": ctx.conv_id})
            return f"Saved as note `#{rid}` — see `/notes`."
    return "There's no answer in this chat to save yet."


@command("alerts", "/alerts [dismiss <n|all>]", "Maintenance tips KaiYou noticed while you were away", "Chat")
def cmd_alerts(args, ctx):
    alerts = ctx.store.list_alerts()
    m = re.match(r"(?:dismiss|clear|x)\s*(\S*)", args, re.I)
    if m:
        target = m.group(1).lower()
        if target in ("", "all"):
            n = ctx.store.dismiss_alert(None)
            return f"Dismissed {n} alert(s)."
        target = target.lstrip("#")
        if target.isdigit():
            n = int(target)
            # accept list number (1..len) or the alert id
            aid = alerts[n - 1]["id"] if 1 <= n <= len(alerts) else n
            return "Dismissed." if ctx.store.dismiss_alert(aid) else "No such alert."
        return "Usage: `/alerts dismiss <number|all>`"
    if not alerts:
        return "No alerts — everything looks good."
    out = [f"**Alerts ({len(alerts)})** — I never change anything without your `yes`."]
    for i, a in enumerate(alerts, 1):
        src = f" _({a['source']}, {_date(a['created'])})_" if a["source"] else f" _({_date(a['created'])})_"
        out.append(f"{i}. {a['text']}{src}")
    out.append("\n_`/alerts dismiss <number|all>`_")
    return "\n".join(out)


@command("working", "/working", "What KaiYou is doing in the background + recent activity", "Chat")
def cmd_working(args, ctx):
    now = ctx.brain.working_on
    out = [f"**Right now:** {now}" if now else "**Right now:** idle"]
    acts = list(ctx.brain.activity)[-20:][::-1]
    if acts:
        out.append("\n**Recent background activity**")
        out += [f"- `{time.strftime('%H:%M', time.localtime(a['time']))}` [{a['source']}] {a['text']}" for a in acts]
    else:
        out.append("\nNo background activity yet — I learn while you're idle (after ~2 min).")
    return "\n".join(out)


# ================================================================ Memory
@command("teach", "/teach <preference> = <value>", "Save or replace a personal preference", "Memory")
def cmd_teach(args, ctx):
    if not args:
        return "Usage: `/teach response style = concise with examples`. Use `/preferences` to review saved preferences."
    name, sep, value = args.partition("=")
    if not sep:
        return cmd_remember(args, ctx)
    try:
        pref_key, label = preferences.key(name)
    except ValueError as exc:
        return str(exc)
    value = value.strip()
    if not 1 <= len(value) <= 400:
        return "Give the preference a value of 1 to 400 characters."
    ctx.store.save_preference(pref_key, label, value)
    return f"Saved preference **{label}**: {value}"


@command("preferences", "/preferences", "Review preferences saved with /teach", "Memory")
def cmd_preferences(args, ctx):
    if args:
        return "Use `/preferences` to list preferences, `/teach <name> = <value>` to edit, or `/forget preference <name>` to remove."
    rows = ctx.store.preferences()
    if not rows:
        return "No saved preferences yet. Try `/teach response style = concise with examples`."
    return "**Saved preferences**\n\n" + "\n".join(f"- **{label}**: {value}" for _, label, value in rows)


@command("remember", "/remember <fact>", "Teach me something about you", "Memory")
def cmd_remember(args, ctx):
    if not args:
        return "Usage: `/remember <fact>` — e.g. `/remember I use the Serum and Vital synths`"
    rid, created = ctx.brain.add_item("memory", args, importance=4, meta={"source": "user"})
    if created:
        return f"Got it — I'll remember: _{args}_ (`#{rid}`)"
    return f"I already knew that (`#{rid}`) — marked it as more important."


@command("forget", "/forget <what> | #id | preference <name> | all <kind> yes", "Remove a saved preference or memory", "Memory")
def cmd_forget(args, ctx):
    if not args:
        return "Use `/forget #12`, `/forget preference <name>`, or `/forget all <memories|ideas|notes|todos> yes`."
    if match := re.fullmatch(r"preference(?:\s+(.*))?", args, re.I):
        try:
            pref_key, label = preferences.key(match.group(1) or "")
        except ValueError:
            return "Use `/forget preference <name>`. See names in `/preferences`."
        if ctx.store.delete_preference(pref_key):
            return f"Removed preference **{label}**."
        return f"No saved preference named **{label}**."
    m = re.match(r"all\s+(\w+)(\s+yes)?$", args, re.I)
    if m:
        word = m.group(1).lower()
        kind = {"memories": "memory"}.get(word, word.rstrip("s"))
        if kind not in USER_KINDS + ("example", "correction"):
            return f"Unknown kind `{m.group(1)}` — use memories, ideas, notes or todos."
        n = ctx.store.counts().get(kind, 0)
        if not m.group(2):
            return f"Warning: This deletes **all {n} {kind} items** for good. Type `/forget all {word} yes` to confirm."
        ctx.store.delete_kind(kind)
        return f"Deleted {n} {kind} items."
    m = re.match(r"#?(\d+)$", args)
    if m:
        item = ctx.store.get_item(int(m.group(1)))
        if not item:
            return f"No item `#{m.group(1)}`."
    else:
        hits = ctx.brain.search_items(args, kinds=list(USER_KINDS), k=1, min_sim=0.6)
        if not hits:
            return "I couldn't find a close match. Try `/memories <words>` and then `/forget #id`."
        item = hits[0]
    ctx.store.delete_item(item["id"])
    return f"Forgot ({item['kind']}) `#{item['id']}`: _{item['text']}_"


@command("memory", "/memory [status|export [file]|import <file>|tidy|repair]", "Check, back up, move or tidy my memory", "Memory")
def cmd_memory(args, ctx):
    from . import memory_io
    return memory_io.run(args, ctx)


@command("memories", "/memories [search]", "List or search what I remember about you", "Memory")
def cmd_memories(args, ctx):
    if args:
        items = ctx.brain.search_items(args, kinds=["memory"], k=15)
        head = f"**Memories matching “{args}”**"
    else:
        items = ctx.store.list_items("memory", limit=40, order="top")
        head = f"**What I remember about you** ({ctx.store.counts()['memory']} total, most important first)"
    if not items:
        return "No matching memories." if args else "No memories yet — chat with me or use `/remember <fact>`."
    return head + "\n\n" + _bullets(items) + "\n\n_`/forget #id` to remove one._"


@command("profile", "/profile [refresh]", "Show (or rebuild) my summary of you", "Memory")
def cmd_profile(args, ctx):
    if args.lower().startswith("refresh"):
        yield "Rebuilding your profile…\n\n"
        text = ctx.brain.refresh_profile()
        yield text or "I don't have any memories yet to build a profile from."
        return
    text = ctx.store.kv_get("profile")
    if not text:
        yield "No profile yet — it builds itself once I've learned a few things. Try `/profile refresh`."
        return
    upd = ctx.store.kv_get("profile_updated")
    when = f" _(updated {_date(float(upd))})_" if upd else ""
    yield f"**Your profile**{when}\n\n{text}"


# ================================================================ Ideas & Notes
def _add(kind, emoji, args, ctx, usage):
    if not args:
        return f"Usage: `{usage}`"
    rid, created = ctx.brain.add_item(kind, args, meta={"source": "user"})
    if created:
        return f"{emoji} Saved {kind} `#{rid}`: _{args}_"
    return f"{emoji} You already have that {kind} (`#{rid}`) — bumped it up."


def _list(kind, args, ctx, title, empty):
    items = ctx.brain.search_items(args, kinds=[kind], k=20) if args else ctx.store.list_items(kind, limit=40)
    if not items:
        return f"No {kind}s matching “{args}”." if args else empty
    return f"**{title}**\n\n" + _bullets(items)


@command("idea", "/idea <text>", "Save an idea", "Ideas & Notes")
def cmd_idea(args, ctx):
    return _add("idea", "", args, ctx, "/idea <text>")


@command("ideas", "/ideas [search]", "List or search your ideas", "Ideas & Notes")
def cmd_ideas(args, ctx):
    return _list("idea", args, ctx, "Ideas", "No ideas saved yet — `/idea <text>` (I also catch them from chat).")


@command("note", "/note <text>", "Save a note", "Ideas & Notes")
def cmd_note(args, ctx):
    return _add("note", "", args, ctx, "/note <text>")


@command("notes", "/notes [search]", "List or search your notes", "Ideas & Notes")
def cmd_notes(args, ctx):
    return _list("note", args, ctx, "Notes", "No notes yet — `/note <text>` or `/save` an answer.")


def _open_todos(ctx):
    return sorted(ctx.store.list_items("todo", include_done=False, limit=200), key=lambda t: t["id"])


@command("todo", "/todo <task>", "Add a to-do", "Ideas & Notes")
def cmd_todo(args, ctx):
    return _add("todo", "", args, ctx, "/todo <task>")


@command("todos", "/todos", "Show your to-do list", "Ideas & Notes")
def cmd_todos(args, ctx):
    todos = _open_todos(ctx)
    done = [t for t in ctx.store.list_items("todo", limit=30) if t["done"]][:5]
    if not todos and not done:
        return "Your to-do list is empty. Add one with `/todo <task>`."
    out = ["**To-do**", _bullets(todos, numbered=True) if todos else "_All done!_ "]
    if done:
        out.append("\n**Recently done**\n" + _bullets(done))
    out.append("\n_`/done <number>` to tick one off._")
    return "\n".join(out)


@command("done", "/done <number|#id>", "Tick off a to-do", "Ideas & Notes")
def cmd_done(args, ctx):
    m = re.match(r"(#)?(\d+)$", args.strip())
    if not m:
        return "Usage: `/done 2` (number from `/todos`) or `/done #id`."
    if m.group(1):
        item = ctx.store.get_item(int(m.group(2)))
    else:
        todos = _open_todos(ctx)
        n = int(m.group(2))
        item = todos[n - 1] if 1 <= n <= len(todos) else None
    if not item or item["kind"] != "todo":
        return "No such to-do — check `/todos`."
    ctx.store.update_item(item["id"], done=True)
    return f"Done: ~~{item['text']}~~ — {len(_open_todos(ctx))} left."


# ================================================================ Knowledge
@command("search", "/search <query>", "Search memories, ideas, notes and learned files", "Knowledge")
def cmd_search(args, ctx):
    if not args:
        return "Usage: `/search <query>`"
    items = ctx.brain.search_items(args, kinds=list(USER_KINDS), k=8)
    chunks = ctx.brain.search_knowledge(args, k=5, min_sim=0.35)
    if not items and not chunks:
        return f"Nothing found for “{args}”."
    out = []
    if items:
        out.append("**From your memory**\n" + "\n".join(f"- ({i['kind']}) {i['text']} `#{i['id']}`" for i in items))
    if chunks:
        lines = [f"- **{os.path.basename(c['path'])}** — {_oneline(c['text'])[:220]}…" for c in chunks]
        out.append("**From your files**\n" + "\n".join(lines))
    return "\n\n".join(out)


@command("learn", '/learn [--deep] [--topic "phrase"] <folder or file>', "Read local files and build source-backed topic checks", "Knowledge")
def cmd_learn(args, ctx):
    from . import study, markdown_import
    if args and args.partition(" ")[0].casefold() in study.ACTIONS:
        yield study.run(ctx.store, args, ctx.conv_id)
        return
    path, topic, deep, option_error = _learn_options(args)
    if option_error:
        yield option_error + "\nUsage: `/learn [--deep] [--topic \"phrase\"] <file.md|file.txt>`"
        return
    if path and (os.path.splitext(path)[1].lower() in markdown_import.EXTENSIONS or topic or deep):
        root = ctx.brain.norm_path(path)
        if not os.path.isdir(root) or topic or deep:
            mode = "expanded " if deep else ""
            focus = f" focused on '{topic}'" if topic else ""
            yield f"Indexing note and building {mode}topic checks{focus}...\n"
            report = markdown_import.import_notes(ctx, [root], topic=topic, deep=deep)
            yield report
            if report.startswith("Imported 1 "):
                ctx.store.kv_set("study-session:" + str(ctx.conv_id), root)
                yield "\n\n" + study.run(ctx.store, "topics", ctx.conv_id)
                yield "\n\n" + study.run(ctx.store, "check", ctx.conv_id)
            return
    if not args:
        yield study.HELP + "\n"
        yield "Usage: `/learn [--deep] [--topic \"phrase\"] C:\\Users\\you\\Documents\\Notes.md` — `.md`, `.markdown` and `.txt` notes up to 32 MiB are fully indexed. `--deep` builds a larger bounded outline; `--topic` focuses checks on matching headings/passages while keeping the whole file searchable."
        yield "\nFor curated internet learning, use `/learnweb on yes`, add topics or HTTPS sources, then check `/learnweb status`."
        job = ctx.brain.job
        if job:
            yield f"\n\nLast job: `{job['path']}` — {job['state']} ({job['files_done']}/{job['files_total']} files)."
        return
    if not path:
        yield "Choose a file or folder after the `/learn` options."
        return
    ok, msg = ctx.brain.learn(path)
    if not ok:
        yield msg
        return
    root = msg
    if os.path.isdir(root):
        watch = ctx.cfg.get("watch_folders")
        if root not in watch:
            ctx.cfg.update({"watch_folders": watch + [root]})
    yield f"Learning from `{root}`…\n"
    job, last, last_t = ctx.brain.job, None, 0.0
    while job.get("state") == "running":
        if _cancelled(ctx):
            yield "\n(Still learning in the background — check `/knowledge`.)"
            return
        time.sleep(0.3)
        cur = (job["files_done"], job["files_total"])
        if cur != last and time.time() - last_t > 2:
            yield f"\n- {job['files_done']}/{job['files_total']} files, {job['chunks']} new chunks"
            last, last_t = cur, time.time()
    if job["state"] == "error":
        yield f"\nWarning: Stopped: {job['error']}"
        return
    secs = (job.get("finished") or time.time()) - job["started"]
    yield (f"\n\nDone in {secs:.0f}s — {job['files_total']} files "
           f"({job['skipped']} unchanged), {job['chunks']} new chunks. Ask me anything about them!")
    if job.get("error"):
        yield f"\nWarning: {job['error']}"
    if os.path.isdir(root):
        yield "\n_This folder is now watched: I pick up changes when KaiYou starts._"
    if not ctx.brain.embed_docs(["test"]):
        yield ("\n\nWarning: The embedding model isn't available, so I'm using keyword search for now. "
               f"Run `ollama pull {ctx.cfg.get('embed_model')}` for much better results.")


@command("knowledge", "/knowledge [remove <n|path>]", "What files I've learned (and forget some)", "Knowledge")
def cmd_knowledge(args, ctx):
    sources = ctx.store.knowledge_sources()
    m = re.match(r"(remove|forget|rm)\s+(.+)", args, re.I)
    if m:
        target = _clean_path(m.group(2))
        if target.isdigit() and 1 <= int(target) <= len(sources):
            target = sources[int(target) - 1][0]
        else:
            target = ctx.brain.norm_path(target)
        n = ctx.store.delete_source(target)
        watch = [w for w in ctx.cfg.get("watch_folders") if ctx.brain.norm_path(w) != target]
        ctx.cfg.update({"watch_folders": watch})
        return f"Forgot {n} chunks from `{target}`." if n else f"Nothing learned from `{target}`."
    out = []
    job = ctx.brain.job
    if job and job["state"] == "running":
        out.append(f"Learning `{job['path']}`: {job['files_done']}/{job['files_total']} files…")
    if not sources:
        out.append("I haven't learned any files yet. Try `/learn <folder>`.")
    else:
        out.append(f"**Learned {len(sources)} files ({sum(s[1] for s in sources)} chunks)**")
        for i, (path, n, _) in enumerate(sources[:60], 1):
            out.append(f"{i}. `{path}` — {n} chunks")
        if len(sources) > 60:
            out.append(f"…and {len(sources) - 60} more.")
    watch = ctx.cfg.get("watch_folders")
    if watch:
        out.append("\n**Watched folders** (rescanned at startup): " + ", ".join(f"`{w}`" for w in watch))
    out.append("\n_`/knowledge remove <number or folder>` to forget._")
    return "\n".join(out)


@command("reflect", "/reflect", "Patterns I notice + suggestions for you", "Knowledge")
def cmd_reflect(args, ctx):
    return ctx.brain.reflect(cancel=ctx.cancel)


@command("summarize", "/summarize <file>", "Summarize a document or code file", "Knowledge")
def cmd_summarize(args, ctx):
    from .brain import read_file_text
    path = _clean_path(args)
    if not path:
        yield "Usage: `/summarize C:\\path\\to\\file.pdf`"
        return
    path = ctx.brain.norm_path(path)
    if not os.path.isfile(path):
        yield f"Can't find `{path}`."
        return
    text = read_file_text(path).strip()
    if not text:
        yield "I couldn't read text from that file (binary? scanned PDF? For PDFs install `pypdf`)."
        return
    name = os.path.basename(path)
    sys_msg = {"role": "system", "content": "You summarize documents clearly: a one-line gist, then key points "
               "as bullets, then any action items. Be faithful to the text."}
    if len(text) <= 12000:
        yield f"**Summary of {name}**\n\n"
        yield from ctx.llm.chat_stream([sys_msg, {"role": "user", "content": text}], cancel=ctx.cancel)
        return
    parts = [text[i:i + 8000] for i in range(0, len(text), 8000)]
    note = ""
    if len(parts) > 12:  # keep it fast: sample evenly across a huge file
        step = len(parts) / 12
        parts = [parts[int(i * step)] for i in range(12)]
        note = " (sampled — the file is very long)"
    yield f"**Summary of {name}**{note}\n\n_Reading {len(parts)} parts…_\n\n"
    partials = []
    for i, part in enumerate(parts, 1):
        if _cancelled(ctx):
            raise Cancelled()
        partials.append(ctx.llm.chat([sys_msg, {"role": "user", "content": f"Part {i} of {len(parts)}:\n{part}"}]))
    yield from ctx.llm.chat_stream(
        [sys_msg, {"role": "user", "content": "Combine these partial summaries into one summary:\n\n"
                   + "\n\n".join(partials)}], cancel=ctx.cancel)


# ================================================================ Tools
def _delay(bpm, div=4):
    """ms length of a 1/div note at bpm (delay(120) -> 500 ms quarter note)."""
    return 240000.0 / (bpm * div)


_CALC_FUNCS = {k: getattr(math, k) for k in dir(math) if not k.startswith("_") and callable(getattr(math, k))}
_CALC_FUNCS.update({"abs": abs, "round": round, "min": min, "max": max, "delay": _delay,
                    "hz": lambda bpm, div=4: 1000.0 / _delay(bpm, div),
                    "st": lambda n: 2 ** (n / 12.0)})
_CALC_CONSTS = {"pi": math.pi, "e": math.e, "tau": math.tau, "inf": math.inf}
_BINOPS = {ast.Add: lambda a, b: a + b, ast.Sub: lambda a, b: a - b, ast.Mult: lambda a, b: a * b,
           ast.Div: lambda a, b: a / b, ast.FloorDiv: lambda a, b: a // b, ast.Mod: lambda a, b: a % b}


def safe_eval(expr):
    """Evaluate arithmetic safely (no names/attributes beyond math functions)."""
    expr = expr.replace("^", "**").replace("×", "*").replace("÷", "/").replace(",", "")
    tree = ast.parse(expr, mode="eval")

    def ev(node):
        if isinstance(node, ast.Expression):
            return ev(node.body)
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)) and not isinstance(node.value, bool):
            return node.value
        if isinstance(node, ast.Name) and node.id in _CALC_CONSTS:
            return _CALC_CONSTS[node.id]
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
            v = ev(node.operand)
            return v if isinstance(node.op, ast.UAdd) else -v
        if isinstance(node, ast.BinOp):
            a, b = ev(node.left), ev(node.right)
            if isinstance(node.op, ast.Pow):
                if abs(b) > 1000 or (abs(a) > 1e6 and abs(b) > 50):
                    raise ValueError("number too large")
                return a ** b
            if type(node.op) in _BINOPS:
                return _BINOPS[type(node.op)](a, b)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in _CALC_FUNCS:
            vals = [ev(a) for a in node.args]
            if node.func.id in ("factorial", "comb", "perm") and any(abs(v) > 1000 for v in vals):
                raise ValueError("number too large")
            return _CALC_FUNCS[node.func.id](*vals, **{k.arg: ev(k.value) for k in node.keywords})
        raise ValueError("only numbers, + - * / // % ^ and math functions are allowed")

    return ev(tree)


@command("calc", "/calc <expression>", "Calculator (math, delay(bpm,div), hz(bpm,div), st(semitones))", "Tools")
def cmd_calc(args, ctx):
    if not args:
        return ("Usage: `/calc 2^10 / 3`, `/calc sqrt(2)*440`, `/calc delay(140, 8)` (ms of a 1/8 note at 140 BPM), "
                "`/calc st(7)` (pitch ratio of +7 semitones)")
    try:
        val = safe_eval(args)
    except ZeroDivisionError:
        return "Can't divide by zero."
    except Exception as e:
        return f"Couldn't calculate that: {e}"
    if isinstance(val, float) and val.is_integer() and abs(val) < 1e15:
        val = int(val)
    elif isinstance(val, float):
        val = round(val, 10)
    return f"`{args}` = **{val}**"


@command("team", "/team run <roles> | <question> or /team status [id] or /team cancel <id>",
         "Queue read-only agent reviews and inspect results", "Tools")
def cmd_team(args, ctx):
    team = getattr(ctx, "team", None)
    yield team.command(args) if team else "Open KaiYou chat to use /team."


@command("studio", "/studio tools | ops <tool> | run <tool> <op> [out=<path>] | recent",
         "Detect Blender / Unreal / Godot / GIMP and drive them headless for models, PBR materials, renders",
         "Create")
def cmd_studio(args, ctx):
    """Studio Bridge: the agents' hands on other software (Blender, Unreal, Godot, GIMP, FFmpeg)."""
    from . import studio_bridge as SB
    parts = (args or "").strip().split(None, 2)
    action = parts[0].lower() if parts else "tools"
    rest = parts[1:] if len(parts) > 1 else []
    if action == "tools":
        yield SB.describe_tools()
        return
    if action == "ops":
        tool = rest[0].lower() if rest else ""
        if tool not in SB.TOOLS:
            yield f"**/studio**: pick a tool: {', '.join(sorted(SB.TOOLS))}."
            return
        lines = [f"**{SB.TOOLS[tool]['title']}** - {SB.TOOLS[tool]['what']}"]
        lines += [f"- `{op.name}` (tier {op.tier}): {op.what}" for op in SB.ops_for(tool)]
        yield "\n".join(lines)
        return
    if action == "run":
        if len(rest) < 2:
            yield "**/studio**: use `run <tool> <op> [out=<path>] [k=v ...]`."
            return
        tool, op = rest[0].lower(), rest[1].lower()
        extra = {}
        out = None
        for token in (rest[2].split() if len(rest) > 2 else []):
            if "=" in token:
                key, _, value = token.partition("=")
                if key.lower() == "out":
                    out = value
                else:
                    extra[key] = value
        problems = SB.preflight(tool, op)
        if problems:
            yield "**/studio**: " + "; ".join(problems)
            return
        script = SB.script_for(tool, op)
        if op != "version" and not script and "script" not in extra:
            yield (f"**/studio**: `{tool} {op}` needs a script. Give one with `script=<path>` "
                   f"or use an op KaiYou ships: {', '.join(sorted(k[1] for k in SB.SCRIPTS if k[0] == tool))}.")
            return
        if "script" in extra:
            try:
                with io.open(extra.pop("script"), encoding="utf-8") as f:
                    script = f.read()
            except Exception as exc:
                yield f"**/studio**: could not read the script ({type(exc).__name__})."
                return
        result = SB.run(tool, op, script=script, out=out, extra=extra)
        yield SB.describe_run(result) + ("\n" + result.output[-600:] if result.output and not result.ok else "")
        return
    if action == "recent":
        rows = SB.recent_runs()
        if not rows:
            yield "No studio runs recorded yet."
            return
        yield "\n".join(f"- {row.get('tool')} {row.get('op')}: {'ok' if row.get('ok') else 'failed'} "
                         f"({row.get('seconds', 0)}s)" for row in rows)
        return
    yield "**/studio**: use `tools`, `ops <tool>`, `run <tool> <op> [out=...]` or `recent`."


@command("slices", "/slices status", "One resource policy: who holds the one heavy slice, and what the policy decided", "Self")
def cmd_slices(args, ctx):
    """The one resource policy: one heavy job at a time, whoever asks (fabric, video, plan)."""
    from . import slices as S
    yield S.describe()
    snap = S.snapshot()
    if snap["holder"]:
        yield f"holding: `{snap['holder']}`"
    else:
        yield "nothing is holding the slice right now."


def _shared(ctx):
    """The shared HexStore. ctx.store is the chat database, which cannot hold these records."""
    from . import hexstore
    store = getattr(ctx, "store", None)
    return store if isinstance(store, hexstore.HexStore) else hexstore.shared_store()


@command("videoplan", "/videoplan <prompt> [seconds=3] [fps=24] [size=512] [seed=N]",
         "Plan a clip frame by frame and see its size and load. It makes no video: /makevideo does",
         "Media")
def cmd_videoplan(args, ctx):
    """A video is a job of atoms: ask first, then one frame per leased slice."""
    from . import video_plan as VP
    text = (args or "").strip()
    if not text:
        yield "**/videoplan**: give a prompt, e.g. `/videoplan a slow pan over a beach seconds=3 fps=24 size=512`."
        return
    words = text.split()
    nums = {}
    keep = []
    for token in words:
        key, _, value = token.partition("=")
        if key in ("seconds", "fps", "size", "seed", "width", "height") and value:
            try:
                nums[key] = int(float(value))
            except Exception:
                pass
        else:
            keep.append(token)
    prompt = " ".join(keep) or "a slow pan"
    size = nums.get("size", VP.DEFAULT_WIDTH)
    plan = VP.plan_video(prompt, seconds=nums.get("seconds", 3), fps=nums.get("fps", VP.DEFAULT_FPS),
                         width=nums.get("width", size), height=nums.get("height", size),
                         seed=nums.get("seed", 0))
    known = plan.cached(_shared(ctx))
    if known is not None:
        yield "**remembered (no compute)** · this exact clip was already made"
        yield VP.describe(plan)
        return
    yield VP.describe(plan)
    # The queue accepts one size. Never turn prompt text into an approval or a subcommand.
    words = plan.prompt.split()
    if (plan.width == plan.height and words and words[0].lower() not in ("confirm", "interpolate")
            and "`" not in plan.prompt and not any(w.startswith("motion=") for w in words)):
        yield (f"Plan only. To request a clip, run `/makevideo {plan.prompt} seconds={plan.seconds:g} "
               f"fps={plan.fps} size={plan.width} seed={plan.seed}`. The renderer may adjust settings.")
    else:
        yield "Plan only. Use `/makevideo <prompt>` separately. The renderer accepts a single size."


@command("work", "/work <op> [param=value ...] [atoms=<n>] | recent",
         "One entry point: derived or remembered first, otherwise atoms on leased slices, with the chain recorded",
         "Create")
def cmd_work(args, ctx):
    """One entry point for the whole stack: ask the virtual machine, fall to the fabric, record the chain."""
    from . import dispatch as D, virtual_compute as V
    text = (args or "").strip()
    words = text.split()
    head = words[0].lower() if words else "recent"
    if head == "recent":
        rows = D.recent(store=_shared(ctx), limit=5)
        if not rows:
            yield "**/work**: nothing has been asked yet."
            return
        for row in rows:
            yield f"- {row.get('source')} · {row.get('op')}" + (f" · saved {row.get('saved')}s"
                                                               if row.get("saved") else "")
        return
    op = words[0]
    params = {}
    atoms = 1
    for token in words[1:]:
        key, _, value = token.partition("=")
        if not key:
            continue
        if key == "atoms":
            try:
                atoms = max(1, int(float(value)))
            except Exception:
                pass
            continue
        try:
            params[key] = float(value)
        except Exception:
            params[key] = value
    chain = D.work(V.Request(op, params), run=None, atoms=atoms, store=_shared(ctx))
    yield D.describe(chain)
    if chain.value is not None:
        yield f"value: {chain.value}"


@command("virtual", "/virtual ask <op> [param=value ...] | rule <op> <param>=<source>*<factor> | stats",
         "Virtual compute: answer from what is derived or remembered before anything is computed",
         "Create")
def cmd_virtual(args, ctx):
    """Virtual compute: the same question asked twice costs nothing the second time."""
    from . import virtual_compute as V
    text = (args or "").strip()
    words = text.split()
    head = words[0].lower() if words else "stats"
    if head == "rule":
        if len(words) < 3 or "=" not in words[2] or "*" not in words[2]:
            yield "**/virtual rule**: `/virtual rule render height=width*0.5625`."
            return
        op, spec = words[1], words[2]
        param, _, expr = spec.partition("=")
        source, _, factor = expr.partition("*")
        try:
            ok = V.learn_rule(op, param, (source, float(factor)), store=_shared(ctx))
        except Exception as exc:
            yield f"**/virtual**: {type(exc).__name__}: {exc}"
            return
        yield (f"**learned**: for `{op}`, `{param}` follows from `{source}` x {factor}" if ok
               else "**/virtual**: the rule could not be stored")
        return
    if head == "ask":
        if len(words) < 2:
            yield "**/virtual ask**: name an operation, e.g. `/virtual ask render width=1920`."
            return
        params = {}
        for token in words[2:]:
            key, _, value = token.partition("=")
            if key:
                try:
                    params[key] = float(value)
                except Exception:
                    params[key] = value
        request = V.Request(words[1], params)
        vm = V.VirtualMachine(store=_shared(ctx))
        answer = vm.ask(request)
        yield V.describe(answer)
        if answer.value is not None:
            yield f"value: {answer.value}"
        return
    yield ("**/virtual**: `ask <op> [param=value ...]` answers from what is derived or remembered; "
           "`rule <op> <param>=<source>*<factor>` teaches a derivation; `stats` shows the hit rate.")


@command("fabric", "/fabric plan <label> atoms=<n> [ram=<mb>] [vram=<mb>] [seconds=<s>] | status",
         "The compute fabric: split a job into atoms, price them, place each on the cheapest tier, run one slice at a time",
         "Create")
def cmd_fabric(args, ctx):
    """The compute fabric: the expensive part is never done on the machine the owner is using."""
    from . import compute_fabric as F
    text = (args or "").strip()
    words = text.split()
    head = words[0].lower() if words else "status"
    if head == "status":
        rows = F.recent(store=_shared(ctx), limit=3)
        if not rows:
            yield "**/fabric**: no job has been split yet."
            return
        for row in rows:
            value = row.get("value")
            try:
                data = json.loads(value.decode("utf-8") if isinstance(value, (bytes, bytearray)) else value)
            except Exception:
                continue
            peak = data.get("peak") or {}
            total = data.get("total") or {}
            yield (f"- {total.get('atoms', '?')} atoms · peak {peak.get('ram_mb', '?')} MB RAM, "
                   f"{peak.get('vram_mb', '?')} MB VRAM, {peak.get('seconds', '?')}s")
        return
    if head == "plan":
        label = words[1] if len(words) > 1 else "work"
        nums = {}
        for token in words[2:]:
            key, _, value = token.partition("=")
            try:
                nums[key] = int(float(value))
            except Exception:
                continue
        atoms = max(1, nums.get("atoms", 1))
        work = {"label": label, "seconds": nums.get("seconds", 30 * atoms),
                "ram_mb": nums.get("ram", F.DEFAULT_ATOM_RAM_MB),
                "vram_mb": nums.get("vram", 0)}
        try:
            fab = F.Fabric(store=_shared(ctx))
            fab.plan(work, atoms=atoms)
        except Exception as exc:
            yield f"**/fabric**: {type(exc).__name__}: {exc}"
            return
        yield fab.describe()
        yield F.describe(fab.plan_)
        return
    yield "**/fabric**: `/fabric plan <label> atoms=<n> [ram=] [vram=] [seconds=]` splits a job; `/fabric status` shows the last."


@command("hw", "/hw status | lease <cores> [ram=<mb>] [vram=<mb>] [seconds=<s>] | routes",
         "Imaginary hardware: what the real machine can back now, rent a slice, and what the router decided",
         "Create")
def cmd_hw(args, ctx):
    """The imaginary hardware layer: a described slice, leased from the real machine, never faked."""
    from . import hardware_layer as HL
    text = (args or "").strip()
    words = text.split()
    head = words[0].lower() if words else "status"
    if head == "routes":
        rows = HL.recent_routes(store=_shared(ctx), limit=8)
        if not rows:
            yield "**/hw routes**: no slice has been leased yet."
            return
        for row in rows:
            dev = row.get("device") or {}
            yield (f"- {row.get('status')} · {row.get('route')} · {dev.get('cores', '?')} cores, "
                   f"{dev.get('ram_mb', '?')} MB RAM" + (f" · {row.get('reason')}" if row.get("reason") else ""))
        return
    if head == "lease":
        nums = {}
        rest = words[1:]
        cores = None
        for token in rest:
            if "=" in token:
                key, _, value = token.partition("=")
                try:
                    nums[key] = int(float(value))
                except Exception:
                    continue
            elif cores is None:
                try:
                    cores = int(float(token))
                except Exception:
                    continue
        if cores is None:
            yield "**/hw lease**: give the cores, e.g. `/hw lease 4 ram=6144 vram=4096 seconds=1800`."
            return
        device = HL.Device(cores=cores, ram_mb=nums.get("ram", HL.DEFAULT_RAM_MB),
                           vram_mb=nums.get("vram", 0), seconds=nums.get("seconds", HL.DEFAULT_SECONDS))
        lease_ = HL.lease(device, store=_shared(ctx), author="chat")
        yield HL.describe(lease_)
        if lease_.held:
            HL.release(lease_, store=_shared(ctx), author="chat")
            yield "The PC has room for this slice. Nothing stays reserved: each job rents its own slice when it runs."
        return
    info = HL.probe()
    biggest = info["biggest"]
    yield ("**imaginary hardware** — biggest slice this machine can back right now: "
           f"{biggest['cores']} cores, {biggest['ram_mb']} MB RAM, {biggest['vram_mb']} MB VRAM, "
           f"{biggest['seconds']}s" + (" · the owner is busy" if info["busy"] else "")
           + (" · on battery" if info["on_battery"] else ""))
    yield "`/hw lease <cores> [ram=] [vram=] [seconds=]` rents a slice; `/hw routes` shows the last decisions."


@command("quantum", "/quantum <param>=<v1>,<v2>,... | show",
         "Hold every candidate at once, let the evidence interfere, measure one (a superposition of options)",
         "Create")
def cmd_quantum(args, ctx):
    """Quantum choice: many candidates, interference, one measurement. Small, exact, and visible."""
    from . import quantum as Q
    text = (args or "").strip()
    if not text or text.lower() == "show":
        yield "**/quantum**: give a grid, e.g. `/quantum roughness=0.1,0.4,0.9 metallic=1.0`."
        return
    grid = {}
    for token in text.split():
        if "=" not in token:
            continue
        key, _, values = token.partition("=")
        grid[key] = [v for v in values.split(",") if v]
    if not grid:
        yield "**/quantum**: nothing to measure; give at least one `param=value,value`."
        return
    try:
        candidates = Q.vary({"tool": "blender", "op": "make_material", "extra": {}}, grid)
        space = Q.Space(candidates).interfere()
        result = space.collapse()
    except ValueError as exc:
        yield f"**/quantum**: {exc}"
        return
    rows = [f"**measured**: {result['winner']['label']}"]
    for row in result["table"]:
        rows.append(f"- {row['label']}: {row['probability'] * 100:.1f}% · cost {row['cost']:g}")
    yield "\n".join(rows)


@command("recipe", "/recipe list | show <name> | use <name> [out=<path>] | forget <name>",
         "Proven step sequences that worked once, ready to adapt and run again", "Create")
def cmd_recipe(args, ctx):
    """Recipes: what worked becomes a starting point; only what changed is replaced."""
    from . import recipes as R
    parts = (args or "").strip().split(None, 1)
    action = parts[0].lower() if parts else "list"
    rest = parts[1].strip() if len(parts) > 1 else ""
    if action == "list":
        yield R.describe_all()
        return
    if action == "show":
        rec = R.get(rest) if rest else None
        yield R.describe(rec) if rec else f"No recipe called {rest!r}."
        return
    if action == "forget":
        rec = R.get(rest) if rest else None
        if not rec:
            yield f"No recipe called {rest!r}."
            return
        yield ("Forgotten: " + rec.name) if R.forget(rec.name) else "Could not forget it."
        return
    if action == "use":
        name, _, overrides = rest.partition(" ")
        rec = R.get(name) if name else None
        if rec is None:
            yield f"No recipe called {name!r}. `/recipe list` shows the ones KaiYou has."
            return
        fields = {}
        for word in overrides.split():
            if word.startswith("out="):
                fields["out"] = word[4:]
        try:
            plan = R.plan_from(rec, overrides=fields or None)
        except ValueError as exc:
            yield f"**/recipe**: {exc}"
            return
        from . import workplan as W
        runner = W.shared(getattr(ctx, "brain", None))
        runner.submit(plan)
        yield f"Plan {plan.plan_id} queued from recipe {rec.name} ({len(plan.steps)} step(s)). `/plan status {plan.plan_id}`."
        return
    yield "**/recipe**: use `list`, `show <name>`, `use <name> [out=...]` or `forget <name>`."


@command("ref", "/ref <topic> | facts <topic> | sources [add <https url>]",
         "Look a technique up (PBR, Unreal materials, ...) and keep the source in the shared store",
         "Knowledge")
def cmd_ref(args, ctx):
    """References: research before acting. Polite (idle PC only), bounded, and cached in the shared store."""
    from . import references as R
    text = (args or "").strip()
    if not text:
        yield "**/ref**: give a topic, e.g. `/ref physically based rendering`."
        return
    action = text.split()[0].lower()
    if action == "sources":
        rest = text.split(None, 1)[1].strip() if len(text.split()) > 1 else ""
        if rest.lower().startswith("add "):
            ok, msg = R.remember_source(rest[4:].strip())
            yield f"**/ref sources**: {msg}."
            return
        rows = R.sources()
        yield ("Reference sources: " + ", ".join(rows)) if rows else "No extra reference sources yet."
        return
    if action == "facts":
        topic = text[5:].strip()
        rows = R.facts(topic)
        yield "\n".join(f"- {row}" for row in rows) if rows else f"Nothing stored about {topic!r} yet. Try `/ref {topic}`."
        return
    yield R.brief([text])


@command("plan", "/plan <title> | <tool>:<op> [out=path] ... | status [id] | pause|resume|stop <id>",
         "Run heavy creative work step by step, only when the machine has room (governed plan)", "Create")
def cmd_plan(args, ctx):
    """A governed work plan: steps run one at a time, each only when RAM/CPU/owner allow it."""
    from . import workplan as W
    runner = W.shared(getattr(ctx, "brain", None))
    text = (args or "").strip()
    if not text or text.split()[0].lower() == "status":
        parts = text.split()
        if len(parts) > 1:
            row = runner.status(parts[1])
            yield W.describe_plan(runner._plans[parts[1]]) if row and parts[1] in runner._plans \
                else f"No plan called {parts[1]}."
            return
        yield runner.describe()
        return
    action = text.split()[0].lower()
    if action in ("pause", "resume", "stop"):
        pid = text.split()[1] if len(text.split()) > 1 else ""
        ok = getattr(runner, action)(pid)
        yield (f"Plan {pid} {action}d." if ok else f"No plan {pid} that can be {action}d.")
        return
    # "title | tool:op out=path | tool:op ..."
    title, _, rest = text.partition("|")
    title = title.strip() or "plan"
    steps = []
    for chunk in rest.split("|") if rest else []:
        chunk = chunk.strip()
        if not chunk:
            continue
        words = chunk.split()
        tool, _, op = words[0].partition(":")
        if not op:
            yield f"**/plan**: each step is `<tool>:<op>`, got {words[0]!r}."
            return
        extra, out = {}, ""
        for word in words[1:]:
            if "=" in word:
                key, _, value = word.partition("=")
                if key == "out":
                    out = value
                else:
                    extra[key] = value
        steps.append(W.Step(tool=tool, op=op, out=out, extra=extra))
    if not steps:
        yield "**/plan**: add steps, e.g. `/plan metal PBR | blender:make_material out=metal.blend`."
        return
    try:
        plan = W.make_plan(title, steps)
    except ValueError as exc:
        yield f"**/plan**: {exc}"
        return
    runner.submit(plan)
    yield f"Plan {plan.plan_id} queued ({len(plan.steps)} step(s)). `/plan status {plan.plan_id}` follows it."


@command("workers", "/workers index|survey|gaps|digest [topic] | search <topic> | status [id] | cancel <id> | clear",
         "Run free local sub-agents that read, index and report into the shared store", "Tools")
def cmd_workers(args, ctx):
    """Free sub-agents: no model, no cost, read-only. They write what they find into the shared HexStore."""
    from . import workers as W
    brain = getattr(ctx, "brain", None)
    if brain is None:
        yield "Open KaiYou chat to use /workers."
        return
    busy = getattr(ctx, "busy", None)
    if busy is None:
        try:
            from . import polite
            busy = polite.user_busy
        except Exception:
            busy = None
    sup = W.shared(brain, busy=busy)
    parts = (args or "").strip().split(None, 1)
    action = parts[0].lower() if parts else "status"
    rest = parts[1].strip() if len(parts) > 1 else ""
    if action in W.KINDS:
        try:
            task_id = sup.submit(action, rest)
        except ValueError as exc:
            yield f"**/workers**: {exc}"
            return
        yield f"Worker {task_id} queued. `/workers status {task_id}` shows what it found."
        return
    if action == "status":
        if rest:
            row = sup.snapshot(rest)
            yield f"**{row['kind']}** · {row['status']} · {row['notes']} note(s)\n{row['summary'] or row['error']}" if row \
                else f"No worker called {rest}."
            return
        yield sup.describe()
        return
    if action == "cancel":
        yield "Cancelled." if rest and sup.cancel(rest) else "No queued or running worker with that id."
        return
    if action == "clear":
        yield f"Cleared finished reports ({sup.clear()} still queued or running)."
        return
    yield ("**/workers**: use " + " | ".join(f"`{k}`" for k in W.KINDS) +
           " or `status [id]`, `cancel <id>`, `clear`.")


@command("brief", "/brief [note.md]", "Read or list this chat's text references", "Knowledge")
def cmd_brief(args, ctx):
    from . import brief
    yield from brief.read(ctx, _clean_path(args))


@command("detach", "/detach", "Stop prioritizing this chat's references", "Knowledge")
def cmd_detach(args, ctx):
    ctx.store.execute("DELETE FROM chat_sources WHERE conv_id=?", (ctx.conv_id,))
    yield "Cleared chat references. Documents remain searchable in this profile's Knowledge index."


@command("decompile", "/decompile <file>", "Analyze/decompile a file (exe, dll, jar, pyc, apk, flp…)", "Tools")
def cmd_decompile(args, ctx):
    path = _clean_path(args)
    if not path:
        yield "Usage: `/decompile C:\\path\\to\\file.exe` — or drop a file onto the KaiYou window."
        return
    path = ctx.brain.norm_path(path)
    if not os.path.isfile(path):
        yield f"Can't find `{path}`."
        return
    dec = _decompiler()
    if dec is None or not hasattr(dec, "analyze"):
        yield "Warning: The decompiler module isn't installed (kaiyou/decompiler.py is missing)."
        return
    name = os.path.basename(path)
    safe = re.sub(r"[^\w.-]+", "_", name)[:80] or "file"
    out_dir = config.path("decompiled", safe)
    os.makedirs(out_dir, exist_ok=True)
    yield f"Analyzing **{name}**… (big files can take a while)\n\n"

    # Run the analysis in a thread so a Stop request is noticed while it works.
    box = {}

    def work():
        try:
            box["res"] = dec.analyze(path, out_dir)
        except Exception as e:  # analyze() shouldn't raise, but never trust that
            box["res"] = {"type": "unknown", "summary": f"Analysis failed: {e}", "report": f"Analysis failed: {e}"}

    worker = threading.Thread(target=work, name="kaiyou-decompile", daemon=True)
    worker.start()
    while worker.is_alive():
        worker.join(0.5)
        if _cancelled(ctx):
            yield "\n(Stopped waiting — the analysis keeps running in the background.)"
            return
    res = box.get("res") or {}
    report = res.get("report", "") or "(no report)"
    yield f"**Type:** {res.get('type', 'unknown')}\n\n{res.get('summary', '')}\n"
    if res.get("tools_used"):
        yield "\n**Tools used:** " + ", ".join(res["tools_used"]) + "\n"
    outputs = res.get("outputs") or []
    if outputs:
        yield "\n**Output:**\n" + "\n".join(f"- `{o}`" for o in outputs[:15]) + "\n"
    missing = res.get("missing_tools") or []
    if missing:
        yield "\n**Optional free tools for deeper results:**\n" + "\n".join(
            f"- **{m.get('name')}** — {m.get('why', '')}. Install: `{m.get('install', '')}`" for m in missing) + "\n"
    if ctx.conv_id:  # keep the report in the chat so follow-up questions work
        ctx.store.add_message(ctx.conv_id, "system", f"Analysis report for {name} ({path}):\n{report[:12000]}")
    try:
        ctx.brain.add_item("memory", f"User analyzed {name} ({res.get('type', 'file')}) with /decompile",
                           importance=2, meta={"source": "decompile", "path": path})
    except Exception:
        log.exception("could not save decompile memory")
    yield "\n---\n**What this means**\n\n"
    msgs = [{"role": "system", "content": (
                "You are a reverse-engineering expert helping the user understand a file they own. Explain plainly: "
                "what it is, what it does, notable functions/strings/resources/dependencies, any red flags "
                "(packing, suspicious APIs, network/persistence behaviour), and what they can do next with the "
                "decompiled output. Under 300 words. Only state what the report supports.")},
            {"role": "user", "content": report[:12000]}]
    try:
        yield from ctx.llm.chat_stream(msgs, cancel=ctx.cancel)
    except OllamaError as e:
        yield f"(Couldn't get an explanation: {e}. The full report is saved in `{out_dir}`.)"
    yield "\n\n_Ask me follow-up questions about this file anytime in this chat._"


@command("tools", "/tools", "Which free decompiler tools are installed", "Tools")
def cmd_tools(args, ctx):
    dec = _decompiler()
    if dec is None or not hasattr(dec, "tool_status"):
        return "The decompiler module isn't installed yet, so there are no tools to check."
    st = dec.tool_status()
    if isinstance(st, str):
        return st
    rows = st.items() if isinstance(st, dict) else enumerate(st)
    out = ["**Decompiler tools**"]
    for key, t in rows:
        if isinstance(t, dict):
            nm = t.get("name", key)
            ok = t.get("installed", t.get("found", t.get("ok")))
            line = f"- {'' if ok else ''} **{nm}**"
            if t.get("why") or t.get("desc"):
                line += f" — {t.get('why') or t.get('desc')}"
            if not ok and t.get("install"):
                line += f"\n  Install: `{t['install']}`"
            elif ok and t.get("path"):
                line += f" (`{t['path']}`)"
            out.append(line)
        else:
            out.append(f"- **{key}**: {t}")
    return "\n".join(out)


# ================================================================ AI Model
@command("model", "/model [name | pull <name> | setup | keepalive | opencode]", "List, switch or download models; /model setup picks a tool-calling model for this PC", "AI Model")
def cmd_model(args, ctx):
    sub = (args.split() or [""])[0].lower()
    if sub in ("setup", "keepalive", "opencode"):
        yield from _model_setup(sub, args, ctx)
        return
    m = re.match(r"pull\s+(\S+)", args, re.I)
    if m:
        name = m.group(1)
        yield f"Downloading **{name}**…\n"
        last_pct, last_status = -10, ""
        for p in ctx.llm.pull(name):
            if _cancelled(ctx):
                yield "\n(Stopped — run it again to resume.)"
                return
            status = p.get("status", "")
            if p.get("total"):
                pct = int(100 * p.get("completed", 0) / p["total"])
                if pct >= last_pct + 10:
                    yield f"\n- {status}: {pct}%"
                    last_pct = pct
            elif status != last_status:
                yield f"\n- {status}"
                last_status, last_pct = status, -10
        yield f"\n\nInstalled. Switch with `/model {name}`."
        return
    models = ctx.llm.list_models()
    if not args:
        active = ctx.cfg.active_model()
        lines = [f"- {'' if n in (active, active + ':latest') else ''}`{n}`" for n in models]
        yield (f"**Models installed** (active: `{active}`{' — lite mode' if ctx.cfg.get('lite') else ''})\n\n"
               + ("\n".join(lines) or "_none — run `/model setup`_")
               + "\n\n`/model <name>` to switch · `/model pull <name>` to download · `/lite` for the small model")
        return
    want = args.strip()
    match = next((n for n in models if n == want or n == want + ":latest"), None) or \
        next((n for n in models if n.startswith(want)), None)
    if not match:
        yield f"`{want}` isn't installed. Download it with `/model pull {want}`."
        return
    emb = ctx.cfg.get("embed_model")
    if match in (emb, emb + ":latest"):
        yield "That's the embedding model — pick a chat model."
        return
    old = ctx.cfg.active_model()
    ctx.cfg.update({"model": match, "lite": False})
    _unload_bg(ctx, old, keep=match)
    yield f"Now using **{match}** for chat."


def _model_setup(sub, args, ctx):
    from . import model_setup
    yes = args.strip().lower().endswith(" yes")
    rec = model_setup.recommend()
    if sub == "keepalive":
        if not yes:
            yield ("Sets OLLAMA_KEEP_ALIVE=10m for your Windows account so OpenCode and AnythingLLM do not reload "
                   "the model between steps but still free VRAM 10 minutes after use (good for gaming). KaiYou "
                   "also frees its own model at once for games and FL Studio. Type `/model keepalive yes` to go ahead (`/revert` undoes it).")
            return
        yield model_setup.set_keep_alive_env("10m")
        return
    if sub == "opencode":
        if not yes:
            yield ("Writes an OpenCode config that uses Ollama at "
                   f"{ctx.cfg.get('ollama_url')}/v1 with `{rec['variant']}`. Type `/model opencode yes`.")
            return
        yield model_setup.write_opencode_config(rec, ctx.cfg)
        return
    if not yes:
        yield model_setup.plan_text(rec, ctx.cfg)
        return
    if not ctx.llm.is_up(max_age=0):
        yield model_setup.INSTALL_HELP if not model_setup.ollama_installed() else \
            "Ollama is installed but not running. Start it from the Start menu, then run `/model setup yes` again."
        return
    if not ctx.llm.has_model(rec["base"]):
        yield f"Downloading **{rec['base']}** (several GB; you can keep using the PC)...\n"
        last = -10
        for p in ctx.llm.pull(rec["base"]):
            if _cancelled(ctx):
                yield "\n(Stopped. Run `/model setup yes` again to resume.)"
                return
            if p.get("total"):
                pct = int(100 * p.get("completed", 0) / p["total"])
                if pct >= last + 10:
                    yield f"\n- {p.get('status', '')}: {pct}%"
                    last = pct
    try:
        model_setup.create_variant(ctx.llm, rec["base"], rec["variant"], rec["num_ctx"])
    except Exception as e:
        yield f"\nCould not save the {rec['num_ctx'] // 1024}K variant ({e}). KaiYou will use `{rec['base']}` " \
              "and send the context size itself."
        rec = dict(rec, variant=rec["base"])
    old = ctx.cfg.active_model()
    model_setup.apply(rec, ctx.cfg)
    _unload_bg(ctx, old, keep=rec["variant"])
    yield (f"\n\nReady: KaiYou now chats with **{rec['variant']}** ({rec['num_ctx'] // 1024}K context, tools on). "
           f"Use the same model name in OpenCode (`/model opencode yes`) and AnythingLLM (pick Ollama, then "
           f"`{rec['variant']}`). Download `{rec['lite']}` with `/model pull {rec['lite']}` for `/lite` mode.")


@command("prompt", "/prompt [show | edit | add <line> | set <text> | improve | self on|off | history | revert [n]]",
         "View or change KaiYou's inner prompt (your Core rules plus its own learned Self notes)", "AI Model")
def cmd_prompt(args, ctx):
    from . import inner_prompt
    words = args.split(None, 1)
    sub = words[0].lower() if words else "show"
    rest = words[1].strip() if len(words) > 1 else ""
    if sub == "show":
        d = inner_prompt.load()
        notes = "\n".join(f"- {n}" for n in d["self_notes"]) or "_none yet - KaiYou adds these as it learns_"
        state = "on" if ctx.cfg.get("inner_prompt_self", True) else "off"
        return (f"**Core (yours)**\n\n{d['core'] or '_empty_'}\n\n**Self notes (KaiYou, self-updating {state})**"
                f"\n\n{notes}\n\nFile: `{inner_prompt.path()}`. `/prompt edit` opens it. Every change is kept; "
                "`/prompt revert` undoes the last one.")
    if sub == "edit":
        inner_prompt.load()
        try:
            if os.name == "nt":
                os.startfile(inner_prompt.path())  # noqa: S606 - opens the user's own text file in their editor
                return "Opened the inner prompt in your editor. Save the file and the next answer uses it."
        except OSError:
            pass
        return f"Edit `{inner_prompt.path()}` in any text editor; changes apply to the next answer."
    if sub == "add":
        if not rest:
            return "Usage: `/prompt add <one rule for KaiYou to always follow>`"
        core = inner_prompt.load()["core"]
        inner_prompt.save(core=(core + "\n" if core else "") + "- " + rest.lstrip("-* "), reason="add")
        return f"Added to your Core rules: {rest}"
    if sub == "set":
        if not rest:
            return "Usage: `/prompt set <full Core text>` (replaces your Core part; `/prompt revert` undoes it)"
        inner_prompt.save(core=rest, reason="set")
        return "Replaced your Core rules. `/prompt revert` brings the old ones back."
    if sub == "self":
        on = rest.lower() not in ("off", "0", "no", "false")
        ctx.cfg.update({"inner_prompt_self": on})
        return f"Self-updating notes are **{'on' if on else 'off'}**." + ("" if on else " Existing notes are ignored until you turn it back on.")
    if sub == "improve":
        try:
            changed, notes = inner_prompt.self_revise(ctx.llm, ctx.store)
        except OllamaError as e:
            return f"Needs the local model: {e}"
        if not changed:
            return "Nothing new to learn from yet (or the notes are already current)."
        ctx.brain.log_activity("learning", f"Updated my inner prompt self notes ({len(notes)} notes)")
        return "Updated my Self notes:\n\n" + "\n".join(f"- {n}" for n in notes) + "\n\n`/prompt revert` undoes it."
    if sub == "history":
        names = inner_prompt.history()[:10]
        return ("**Saved versions** (newest first)\n\n" + "\n".join(f"{i}. {n}" for i, n in enumerate(names, 1))
                + "\n\n`/prompt revert <n>` restores one.") if names else "No earlier versions yet."
    if sub == "revert":
        n = int(rest) if rest.isdigit() else 1
        name = inner_prompt.revert(n)
        return f"Restored the version saved as {name}." if name else "No saved version to restore."
    return "Usage: " + REGISTRY["prompt"]["usage"]


def _unload_bg(ctx, model, keep=None):
    if model and model != keep:
        threading.Thread(target=_safe, args=(ctx.llm.unload, model), daemon=True).start()


def _safe(fn, *a):
    try:
        fn(*a)
        return True
    except Exception:
        return False


@command("lite", "/lite", "Toggle the small fast model (saves VRAM while producing)", "AI Model")
def cmd_lite(args, ctx):
    old = ctx.cfg.active_model()
    lite = not ctx.cfg.get("lite")
    ctx.cfg.update({"lite": lite})
    new = ctx.cfg.active_model()
    _unload_bg(ctx, old, keep=new)
    note = "" if ctx.llm.has_model(new) else f"\n\nWarning: `{new}` isn't installed yet — `/model pull {new}`."
    if lite:
        return f"Lite mode **on** — using `{new}` (less VRAM, faster, a bit less smart).{note}"
    return f"Lite mode **off** — back to `{new}`.{note}"


@command("unload", "/unload", "Free GPU memory now (great before a music session)", "AI Model")
def cmd_unload(args, ctx):
    names = {ctx.cfg.get("model"), ctx.cfg.get("lite_model"), ctx.cfg.get("embed_model")}
    freed = [n for n in names if _safe(ctx.llm.unload, n)]
    if not freed:
        return "Nothing to unload (or Ollama isn't running)."
    return ("Freed VRAM — models unloaded. They reload automatically on your next message "
            "(the first reply takes a few extra seconds).")


@command("stats", "/stats", "Memory, knowledge and resource stats", "AI Model")
def cmd_stats(args, ctx):
    c = ctx.store.counts()
    convs = len(ctx.store.list_convs(1000000))
    rss = _rss_mb()
    upt = int(time.time() - START_TIME)
    lines = [
        "**KaiYou stats**",
        f"- Memories **{c['memory']}** · ideas **{c['idea']}** · notes **{c['note']}** · todos **{c['todo']}**",
        f"- Liked answers **{c['example']}** · corrections **{c['correction']}**",
        f"- Knowledge: **{len(ctx.store.knowledge_sources())}** files, **{c['chunks']}** chunks",
        f"- Chats **{convs}**, messages **{ctx.store.count_messages()}**",
        f"- Database {ctx.store.db_size() / 1e6:.1f} MB at `{ctx.store.path}`",
        f"- Model `{ctx.cfg.active_model()}`{' (lite)' if ctx.cfg.get('lite') else ''} · embeddings "
        f"`{ctx.cfg.get('embed_model')}` · Ollama {'running' if ctx.llm.is_up() else 'not running'}",
        f"- Learner: {'working' if ctx.brain.learning else 'idle'}, {ctx.brain.queue_size()} chats waiting",
        f"- Plugins: {len(ctx.plugins.commands) if ctx.plugins else 0} commands",
        f"- Uptime {upt // 3600}h {upt % 3600 // 60}m" + (f" · KaiYou RAM {rss:.0f} MB" if rss else ""),
    ]
    return "\n".join(lines)


def _rss_mb():
    """Resident memory of this process in MB (psutil, Win32 API or /proc)."""
    try:
        import psutil
        return psutil.Process().memory_info().rss / 1e6
    except Exception:
        pass
    try:
        if os.name == "nt":
            import ctypes
            from ctypes import wintypes

            class PMC(ctypes.Structure):
                _fields_ = [("cb", wintypes.DWORD), ("PageFaultCount", wintypes.DWORD)] + [
                    (n, ctypes.c_size_t) for n in ("PeakWorkingSetSize", "WorkingSetSize", "QuotaPeakPagedPoolUsage",
                                                   "QuotaPagedPoolUsage", "QuotaPeakNonPagedPoolUsage",
                                                   "QuotaNonPagedPoolUsage", "PagefileUsage", "PeakPagefileUsage")]
            k32 = ctypes.windll.kernel32
            k32.GetCurrentProcess.restype = wintypes.HANDLE
            k32.K32GetProcessMemoryInfo.argtypes = [wintypes.HANDLE, ctypes.POINTER(PMC), wintypes.DWORD]
            pmc = PMC()
            pmc.cb = ctypes.sizeof(PMC)
            if k32.K32GetProcessMemoryInfo(k32.GetCurrentProcess(), ctypes.byref(pmc), pmc.cb):
                return pmc.WorkingSetSize / 1e6
            return None
        with open("/proc/self/status") as f:
            for line in f:
                if line.startswith("VmRSS:"):
                    return int(line.split()[1]) / 1e3
    except Exception:
        return None
    return None


@command("export", "/export", "Export everything I know to a Markdown file (or: /export <video> [preset])", "AI Model")
def cmd_export(args, ctx):
    if (args or "").strip():  # "/export <file> [preset]" and "/export presets" are the video/audio export presets
        from kaiyou import export_presets
        return _run_builtin(export_presets, "export", args, ctx)
    os.makedirs(config.path("exports"), exist_ok=True)
    fn = config.path("exports", f"kaiyou_export_{time.strftime('%Y-%m-%d_%H%M%S')}.md")
    out = [f"# {ctx.cfg.get('name')} export — {time.strftime('%Y-%m-%d %H:%M')}\n"]
    profile = ctx.store.kv_get("profile")
    if profile:
        out.append("## Profile\n\n" + profile + "\n")
    for kind, title in (("memory", "Memories"), ("idea", "Ideas"), ("todo", "To-dos"), ("note", "Notes"),
                        ("correction", "Corrections"), ("example", "Liked answers")):
        items = ctx.store.list_items(kind, limit=10000000)
        if not items:
            continue
        out.append(f"## {title} ({len(items)})\n")
        for it in items:
            box = ("[x] " if it["done"] else "[ ] ") if kind == "todo" else ""
            text = it["text"].replace("\n", "\n  ")
            out.append(f"- {box}{text}  _(#{it['id']}, {_date(it['created'])})_")
        out.append("")
    sources = ctx.store.knowledge_sources()
    if sources:
        out.append(f"## Learned files ({len(sources)})\n")
        out.extend(f"- {p} ({n} chunks)" for p, n, _ in sources)
    with open(fn, "w", encoding="utf-8") as f:
        f.write("\n".join(out) + "\n")
    return f"Exported to `{fn}`"


# ================================================================ Plugins
@command("plugin", "/plugin list|install|update|remove|enable|disable|new|search|reload",
         "Manage plugins (install from GitHub / zip, with a safety scan)", "Plugins")
def cmd_plugin(args, ctx):
    if ctx.plugins is None:
        return "Plugins are disabled."
    ctx.plugins.reserved = reserved_names()
    return ctx.plugins.command(args, ctx)


@command("plugins", "/plugins [reload]", "List (or reload) your plugins", "Plugins")
def cmd_plugins(args, ctx):
    if ctx.plugins is None:
        return "Plugins are disabled."
    ctx.plugins.reserved = reserved_names()
    return ctx.plugins.command(args or "list", ctx)


# ================================================================ Self-management (/build /tune /update /usage /versions /selfcheck)
try:
    from . import evolve as _evolve
    _evolve.register(command)
except Exception:  # never let an optional module break the core
    log.exception("evolve commands failed to register")
try:
    from . import selfrepair as _selfrepair
    _selfrepair.register(command)
except Exception:
    log.exception("self-repair commands failed to register")
