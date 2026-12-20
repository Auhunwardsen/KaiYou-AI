"""One validated list of everything KaiYou can do (the capability registry).

commands.py still owns the command tables (core REGISTRY, built-in modules, plugins, ALIASES). This module only
describes them in one uniform, frozen form, checks them and reports problems. It imports nothing from the app at
load time (standard library only), so it adds no startup cost; the data is handed in by commands.py.

effect says what a capability can do, and is only ever derived from facts in the source:
  "read"    only shows things (it is on agent_tools.READONLY_COMMANDS, which the chat model may already run)
  "change"  changes KaiYou's own data (reviewed list below)
  "system"  changes the PC, or its usage asks for a typed "yes"
  "unknown" not proven: treat it as NOT safe
hub is one of the six hubs of the plan: ask, learn, model, status, system, help.
"""
import re
from dataclasses import dataclass

HUBS = ("ask", "learn", "model", "status", "system", "help")
SOURCES = ("core", "builtin", "plugin", "window")
EFFECTS = ("read", "change", "system", "unknown")

# Permission tiers 0-3 (v5 engineering standards, T-12). Derived from facts only, never declared by a plugin.
#   0  read      shows things, changes nothing (safe to auto-run)
#   1  change    changes KaiYou's own data (memory, notes, settings)
#   2  system    changes the PC, or its usage asks for a typed "yes"
#   3  confirm   must be approved by the owner before it runs (unknown, or a plugin)
TIERS = (0, 1, 2, 3)
TIER_NAMES = {0: "read", 1: "change", 2: "system", 3: "confirm"}
KNOWN_GROUPS = ("Chat", "Daily", "Memory", "Ideas & Notes", "Knowledge", "Research", "Music", "Media", "Create", "Files",
                "PC", "Safety", "Power tools", "Labs", "Games", "Study", "Self", "Tools", "AI Model", "Plugins")

_NAME_RE = re.compile(r"^[a-z][a-z0-9_-]{0,39}$")
_ALIAS_RE = re.compile(r"^(?:[a-z][a-z0-9_-]{0,39}|\?)$")
_YES_RE = re.compile(r"(?<![\w-])yes(?![\w-])", re.I)

# Commands whose whole purpose is to save something to KaiYou's own data (read from their usage and description).
CHANGES_OWN_DATA = frozenset({"teach", "remember", "idea", "note", "todo", "done", "save"})

# Commands that only change KaiYou's own safety state (approvals for tier-3 commands); they never touch the PC.
SAFETY_OWN_DATA = frozenset({"approvals"})

# Window-only commands (handled by the KaiYou window, gui.LOCAL_COMMANDS). "timer" is also in the /help list.
WINDOW_COMMANDS = (
    ("timer", "/timer <minutes>", "Countdown timer in the KaiYou window", "Tools"),
    ("editor", "/editor [file]", "Editor window: trim, compress, export presets, GIF, audio and photo edits with previews", "Media"),
    ("skinstudio", "/skinstudio [image]", "CS2 Skin Studio window: design original weapon finishes and export Workshop-ready TGAs", "Media"),
    ("center", "/center", "Live Command Center", "Self"),
    ("dashboard", "/dashboard", "Learning Dashboard: see what KaiYou is learning, focus it on a topic for a set time", "Self"),
    ("tree", "/tree", "World Tree: the animated picture of KaiYou growing (what it learned, built, fixed, reverted)", "Self"),
    ("studio", "/studio", "Studio tab: the tools KaiYou can drive, the slices it leased, its plans and recipes", "Self"),
    ("panel", "/panel", "Show or hide the details panel", "Tools"),
)
WINDOW_NAMES = frozenset(command[0] for command in WINDOW_COMMANDS)
LISTED_WINDOW = frozenset({"timer"})  # window commands that list_commands() has always included

_GROUP_HUB = {"Chat": "ask", "Daily": "ask", "Research": "ask", "Memory": "learn", "Ideas & Notes": "learn",
              "Knowledge": "learn", "Study": "learn", "AI Model": "model", "Self": "learn"}
_NAME_HUB = {
    "help": "help", "tools": "help", "capabilities": "help",
    "stats": "status", "working": "status", "alerts": "status", "usage": "status", "activity": "status",
    "pc": "status", "top": "status", "gpu": "status", "sysinfo": "status", "net": "status", "startup": "status",
    "audio": "status", "speedtest": "status", "hardware": "status", "jobs": "status", "changes": "status",
    "center": "status", "dashboard": "status", "doctor": "status", "selfcheck": "status",
    "build": "model", "tune": "model", "update": "model", "versions": "model", "rollback": "model",
    "selfrepair": "model", "selfbuild": "model", "setup": "model", "export": "system",
}


@dataclass(frozen=True)
class Capability:
    name: str
    usage: str
    description: str
    group: str
    source: str            # core | builtin | plugin | window
    module: str = ""
    aliases: tuple = ()
    effect: str = "unknown"
    hub: str = "system"
    tier: int = 3          # 0 read, 1 change, 2 system, 3 confirm; see TIERS

    @property
    def cmd(self):
        return "/" + self.name

    def as_listing(self):
        """The dict shape list_commands() has always returned."""
        return {"cmd": "/" + self.name, "usage": self.usage, "desc": self.description, "group": self.group}


def hub_of(name, group):
    return _NAME_HUB.get(name) or _GROUP_HUB.get(group) or "system"


def effect_of(name, usage=""):
    """Derive the effect from facts only; anything not proven is "unknown"."""
    if _YES_RE.search(usage or ""):
        return "system"  # the command asks for a typed "yes" before it acts
    try:
        from .agent_tools import READONLY_COMMANDS
        if name in READONLY_COMMANDS:
            return "read"
    except Exception:  # never let a missing fact make something look safe
        pass
    if name in CHANGES_OWN_DATA or name in SAFETY_OWN_DATA:
        return "change"
    if name in ("studio", "workers", "ref", "plan", "recipe", "quantum", "hw", "fabric", "virtual", "work",
                "videoplan", "slices"):
        # the studio stack: it acts only on what it is given and records what it did. Commands the chat model
        # may call are already read-only (they are on agent_tools.READONLY_COMMANDS), so they never reach here.
        return "change"
    return "unknown"


def tier_of(effect):
    """Permission tier for an effect. Anything not proven safe is tier 3 (confirm)."""
    return {"read": 0, "change": 1, "system": 2}.get(effect, 3)


def needs_approval(capability):
    """True when the capability must be approved by the owner before it runs (tier 3)."""
    return getattr(capability, "tier", 3) >= 3


def _cap(name, usage, desc, group, source, module):
    eff = effect_of(name, usage)
    return Capability(name, usage, desc, group, source, module, (), eff, hub_of(name, group), tier_of(eff))


def collect(core, builtins, plugins, aliases, window=True):
    """Build the capabilities in the order list_commands() has always used.

    core: {name: {"usage","desc","group","fn"}}; builtins: {name: (module, spec)}; plugins: {name: spec} or None;
    aliases: {alias: name}. A plugin entry that is not usable is skipped; it never raises.
    Returns (tuple of Capability, [problem text]).
    """
    problems, out, names = [], [], set()

    def add(name, usage, desc, group, source, module):
        out.append(_cap(name, usage, desc, group, source, module))
        names.add(name)

    for n, c in core.items():
        add(n, c["usage"], c["desc"], c["group"], "core", getattr(c.get("fn"), "__module__", "") or "")
    for n, (mod, spec) in builtins.items():
        add(n, spec.get("usage") or "/" + n, spec.get("desc", ""), spec["group"], "builtin", getattr(mod, "__name__", ""))
    for n, usage, desc, group in WINDOW_COMMANDS:
        if n not in names and (window or n in LISTED_WINDOW):
            add(n, usage, desc, group, "window", "kaiyou.gui")
    for n, c in sorted((plugins or {}).items()):
        try:
            if not isinstance(c, dict) or not _NAME_RE.match(str(n)):
                raise ValueError("not a command entry or a bad name")
            if n in names or n in WINDOW_NAMES:
                continue  # a plugin never replaces a command that exists (same as before)
            out.append(_cap(n, str(c.get("usage") or "/" + n), str(c.get("desc") or ""), "Plugins", "plugin",
                            "plugin:" + str(c.get("plugin", "?"))))
            names.add(n)
        except Exception as e:
            problems.append(f"plugin command {n!r} skipped: {e}")
    by_target = {}
    for a, target in (aliases or {}).items():
        by_target.setdefault(target, []).append(a)
    out = [Capability(c.name, c.usage, c.description, c.group, c.source, c.module,
                      tuple(by_target.get(c.name, ())), c.effect, c.hub, c.tier) for c in out]
    problems.extend(validate(out, aliases))
    return tuple(out), problems


def validate(caps, aliases=None):
    """Problems in a list of capabilities and aliases, as plain sentences. Empty list means all fine."""
    problems, seen = [], {}
    for c in caps:
        label = f"/{c.name} ({c.source})"
        if not _NAME_RE.match(c.name):
            problems.append(f"{label}: name must be lower case letters, digits, - or _")
        if c.name in seen:
            problems.append(f"{label}: duplicate of the {seen[c.name]} command")
        seen.setdefault(c.name, c.source)
        if not c.usage.strip():
            problems.append(f"{label}: missing usage")
        if not c.description.strip():
            problems.append(f"{label}: missing description")
        if c.group not in KNOWN_GROUPS:
            problems.append(f"{label}: unknown group {c.group!r}")
        if c.effect not in EFFECTS:
            problems.append(f"{label}: bad effect {c.effect!r}")
        if c.hub not in HUBS:
            problems.append(f"{label}: bad hub {c.hub!r}")
        if c.tier not in TIERS:
            problems.append(f"{label}: bad tier {c.tier!r}")
        if c.source not in SOURCES:
            problems.append(f"{label}: bad source {c.source!r}")
    for a, target in (aliases or {}).items():
        if not _ALIAS_RE.match(str(a)):
            problems.append(f"alias {a!r}: bad name")
        if target not in seen:
            problems.append(f"alias {a!r}: points to /{target}, which does not exist")
        if a in seen:
            problems.append(f"alias {a!r}: shadows the /{a} command")
    return problems


class Registry:
    """The capabilities plus lookups. Build it with get_registry()."""

    def __init__(self, caps, problems, aliases):
        self.capabilities = tuple(caps)
        self.problems = list(problems)
        self.aliases = dict(aliases)
        self._by_name = {c.name: c for c in self.capabilities}

    def get(self, name):
        """Capability for a command name or alias (with or without the slash), else None."""
        n = str(name or "").lstrip("/").lower()
        return self._by_name.get(self.aliases.get(n, n))

    def by_hub(self, hub):
        return [c for c in self.capabilities if c.hub == hub]

    def by_tier(self, tier):
        return [c for c in self.capabilities if c.tier == tier]

    def tier_of(self, name):
        """Tier of a command name or alias (3 when unknown: never assume it is safe)."""
        c = self.get(name)
        return c.tier if c is not None else 3

    def needs_approval(self, name):
        return self.tier_of(name) >= 3

    def __iter__(self):
        return iter(self.capabilities)

    def __len__(self):
        return len(self.capabilities)


def get_registry(plugins=None, window=True):
    """Registry of everything available right now (honours /tune disabled modules; imports nothing new)."""
    from . import commands as C
    caps, problems = collect(C.REGISTRY, C._builtin_commands(), getattr(plugins, "commands", None), C.ALIASES, window)
    return Registry(caps, problems, C.ALIASES)
