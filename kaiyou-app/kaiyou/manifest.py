"""The capability manifest: what KaiYou can do, readable by the chat model.

The model can only call the few read-only tools in agent_tools, so it does not know the rest of the app exists.
This module turns the one validated capability list (capabilities.py) into a short, plain-text catalogue that is
put in the chat's system prompt: what each command does, and what it is allowed to do without asking.

Safety is not decided here. Every line comes from capabilities.Capability (tier from effect, which is derived from
facts only); the manifest only reports it. Anything not proven safe is tier 3 and is described as needing the
owner's approval. A tier-0/1 command is described as something KaiYou may *suggest or offer to run*; it is never
permission to run it silently. Nothing here executes anything.

Public API:
  text(cfg=None, limit=60, tiers=(0, 1))  -> the prompt block (cached per profile, invalidated when the command set
                                             or the manifest version changes)
  rows(registry=None)                     -> [{"name", "usage", "group", "tier", "effect", "desc"}] for the whole
                                             app, for /manifest and tests
  summary(registry=None)                  -> one line of tier counts, for /manifest
  VERSION                                 -> bump when the wording of the prompt block changes
"""
from __future__ import annotations

import time

from . import config

VERSION = 1
MAX_LINE_CHARS = 120          # a description is cut to this many characters
MAX_BLOCK_CHARS = 2600        # the whole block never grows past this (keeps num_ctx for the conversation)
_CACHE = {"key": None, "text": "", "at": 0.0}
_CACHE_SECONDS = 300


def _registry():
    from .capabilities import get_registry
    return get_registry()


def rows(registry=None):
    """Every capability as a plain dict, in the registry's own order. Never raises."""
    reg = registry or _registry()
    out = []
    for cap in reg.capabilities:
        out.append({"name": cap.name, "usage": cap.usage, "group": cap.group, "tier": cap.tier,
                    "effect": cap.effect, "desc": " ".join(str(cap.description or "").split())[:MAX_LINE_CHARS]})
    return out


def summary(registry=None):
    """A one-line count per tier, e.g. for /manifest."""
    counts = {}
    for row in rows(registry):
        counts[row["tier"]] = counts.get(row["tier"], 0) + 1
    names = {0: "read", 1: "change", 2: "system", 3: "confirm"}
    return (f"{sum(counts.values())} commands: "
            + ", ".join(f"{counts.get(t, 0)} {names[t]}" for t in (0, 1, 2, 3)))


def _tier_word(tier):
    return {0: "read-only", 1: "changes KaiYou's own data", 2: "changes the PC or needs a typed yes",
            3: "needs the owner's approval"}.get(tier, "needs the owner's approval")


def _line(row):
    desc = row["desc"]
    if len(desc) > MAX_LINE_CHARS:
        desc = desc[: MAX_LINE_CHARS - 1] + "…"
    return f"- {row['usage']} ({_tier_word(row['tier'])}): {desc}"


def _block(limit, tiers):
    chosen = [r for r in rows() if r["tier"] in tiers]
    chosen.sort(key=lambda r: (r["tier"], r["group"], r["name"]))
    lines = ["Things KaiYou can already do on this PC (its slash commands). Offer one when it fits the user's "
             "request and say the command; do not claim to have run it unless a tool result shows that it ran.",
             "Read-only and own-data commands can be suggested freely. Anything else runs only after the owner "
             "types it or approves it; never say it has been done."]
    for row in chosen[:limit]:
        lines.append(_line(row))
    rest = len(chosen) - limit
    if rest > 0:
        lines.append(f"- … and {rest} more (the owner can type /manifest to see all of them)")
    lines.append(_studio_line())
    approved = _approved_line()
    if approved:
        lines.append(approved)
    block = "\n".join(lines)
    if len(block) > MAX_BLOCK_CHARS:
        block = block[: MAX_BLOCK_CHARS - 1].rsplit("\n", 1)[0] + "\n- … (/manifest lists the rest)"
    return block


def text(cfg=None, limit=60, tiers=(0, 1)):
    """The manifest block for the chat's system prompt. Empty string when it is switched off or unavailable."""
    try:
        cfg = cfg if cfg is not None else config.Config()
        if not cfg.get("capability_manifest", True):
            return ""
        key = (str(config.home()), int(limit), tuple(tiers), VERSION)
        now = time.time()
        if _CACHE["key"] == key and now - _CACHE["at"] < _CACHE_SECONDS:
            return _CACHE["text"]
        block = _block(int(limit), tuple(tiers))
        _CACHE.update(key=key, text=block, at=now)
        return block
    except Exception:  # the manifest must never break a chat
        return ""


def clear_cache():
    """Forget the cached block (used by tests and after a plugin install)."""
    _CACHE.update(key=None, text="", at=0.0)


def _studio_line():
    """What creative software is on this PC, so the model knows what it can ask the Studio Bridge to drive."""
    try:
        from . import studio_bridge
        found = [i for i in studio_bridge.detect_all(probe=False) if i.found]
        if not found:
            return ("Studio Bridge: no 3D/game tools found yet (Blender, Unreal, Godot, GIMP). "
                    "Say so rather than pretending to use one.")
        names = ", ".join(f"{i.title} at {i.path}" for i in found)
        return ("Studio Bridge (headless, via /studio run <tool> <op>): " + names +
                ". An operation is one of the tool's listed ops (/studio ops <tool>); the owner runs it or approves it.")
    except Exception:
        return ""


def _approved_line():
    """The owner's current tier-3 approvals, so the model can offer those too. Empty when there are none."""
    try:
        from . import approvals
        items = [name for name, _expires, _reason in approvals.listing()]
    except Exception:
        return ""
    if not items:
        return ""
    return "Approved by the owner right now: " + ", ".join("/" + n for n in items[:20])


# ------------------------------------------------------------------ /manifest
USAGE = "/manifest [group | tier | words]"


def _manifest_text(args):
    """Markdown catalogue of every command and what it is allowed to do. Reads only."""
    words = str(args or "").strip().lower()
    table = rows()
    if words:
        want_group = words.replace(" ", "")
        hits = [r for r in table if r["group"].lower().replace(" ", "") == want_group]
        if hits:
            table = hits
        elif words.isdigit():
            table = [r for r in table if r["tier"] == int(words)]
        else:
            terms = [t for t in words.split() if len(t) > 1]
            table = [r for r in table
                     if any(t in r["name"].lower() or t in r["desc"].lower() for t in terms)]
        if not table:
            return (f"Nothing in the manifest matches **{words}**. Try `/manifest` for the whole list, "
                    "`/manifest 3` for the commands that need approval, or a group name such as `/manifest PC`.")
    lines = ["# Capability manifest", summary() + " (tier 0 read, 1 own data, 2 system, 3 needs approval)", ""]
    group = None
    for row in sorted(table, key=lambda r: (r["group"], r["tier"], r["name"])):
        if row["group"] != group:
            group = row["group"]
            lines.append(f"\n**{group}**")
        lines.append(f"- `{row['usage']}` - tier {row['tier']} ({_tier_word(row['tier'])}): {row['desc']}")
    if not words:
        lines += ["", "The chat model is given the tier 0 and 1 commands automatically "
                      "(`/manifest` reads only; nothing here runs anything)."]
    return "\n".join(lines)


def run(args="", ctx=None):
    """Command entry point (COMMANDS['manifest']), same shape as other built-in modules."""
    try:
        return {"text": _manifest_text(args), "needs_confirm": False, "confirm_cmd": None}
    except Exception as exc:  # a catalogue must never break the chat
        return {"text": f"Could not build the manifest ({type(exc).__name__}).", "needs_confirm": False,
                "confirm_cmd": None}


COMMANDS = {
    "manifest": {"usage": USAGE, "group": "Self",
                 "desc": "Everything KaiYou can do, with the permission tier of each command (read-only)"},
}
