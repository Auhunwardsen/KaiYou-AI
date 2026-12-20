"""Generate a built-in feature inventory without loading plugins or executing commands."""
from collections import defaultdict
import inspect
import json
import os
from pathlib import Path
import re
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
SHARED = {"studio": {"core", "window"}, "export": {"core", "kaiyou.export_presets"}}
HELPERS = {"kaiyou.evolve", "kaiyou.selfrepair"}


def conflicts(claims):
    return [f"/{name} claimed by {owners}" for name, owners in sorted(claims.items())
            if len(owners) != len(set(owners)) or
            (len(owners) > 1 and set(owners) != SHARED.get(name))]


def test_references():
    """Literal references are discovery hints, never a claim of test coverage."""
    refs = defaultdict(set)
    for path in (ROOT / "kaiyou-app/tests").glob("test_*.py"):
        for name in re.findall(r"(?<![\w.])/([a-z][a-z0-9_]*)\b", path.read_text(encoding="utf8")):
            refs[name].add(path.name)
    return refs


def build():
    from kaiyou import agent_tools, capabilities, commands, gui
    import module_map

    registry = capabilities.get_registry()
    problems = list(registry.problems)
    claims = defaultdict(list)
    for name in commands.REGISTRY:
        claims[name].append("core")
    for module in commands.BUILTIN_MODULES:
        mod = commands._load(module)
        entries = getattr(mod, "COMMANDS", {})
        if mod is None or (not entries and module not in HELPERS):
            problems.append(f"{module} missing or empty")
        if entries and not callable(getattr(mod, "run", None)):
            problems.append(f"{module}.run unavailable")
        for name in entries:
            claims[name.lstrip("/").lower()].append(module)
    local = [row["cmd"].lstrip("/") for row in gui.LOCAL_COMMANDS]
    if sorted(local) != sorted(capabilities.WINDOW_NAMES):
        problems.append("GUI and window registry disagree")
    for name in local:
        claims[name].append("window")
    problems.extend(conflicts(claims))
    rail = defaultdict(list)
    for icon, _, target in gui.KaiYouWindow.RAIL:
        route = target.removeprefix("type:")
        if route.startswith("/"):
            cap = registry.get(commands.parse(route)[0])
            if cap is None:
                problems.append(f"Unresolved rail target {route}")
            else:
                rail[cap.name].append(icon)
    graph = module_map.build()
    refs = test_references()
    features = {}
    for cap in registry:
        name = cap.name
        if cap.source == "core":
            fn = commands.REGISTRY[name].get("fn")
        elif cap.source == "window":
            fn = gui.KaiYouWindow.send
        else:
            fn = getattr(commands._load(cap.module), "run", None)
        handler = None
        if callable(fn):
            try:
                inspect.signature(fn).bind(None, None)
            except TypeError:
                problems.append(f"/{name} incompatible handler signature")
            handler = f"{fn.__module__}.{fn.__qualname__}"
        else:
            problems.append(f"/{name} has no callable handler")
        features[name] = dict(source=cap.source, handler=handler, claims=claims[name],
                              aliases=list(cap.aliases), hub=cap.hub, effect=cap.effect,
                              tier=cap.tier, gated=name in commands.GATED_TIERS,
                              window=name in local, rail=rail[name],
                              module=cap.module, agent_no_args=agent_tools.check_command(cap.cmd) is not None,
                              window_handler="kaiyou.gui.KaiYouWindow.send" if name in local else None,
                              test_mentions=sorted(refs[name]))
    for name in claims.keys() - features.keys():
        problems.append(f"/{name} declared but unavailable")
    return dict(schema=1, commands=features, problems=sorted(problems),
                modules=graph["modules"], static_import_cycles=graph["cycles"], function_copies=graph["copies"],
                no_static_importers=graph["not_imported"])


if __name__ == "__main__":
    sys.path.insert(0, str(ROOT / "kaiyou-app"))
    with tempfile.TemporaryDirectory(prefix="kaiyou-map-") as profile:
        os.environ["KAIYOU_HOME"] = profile
        report = build()
    print(json.dumps(report, indent=2, sort_keys=True))
    for problem in report["problems"]:
        print(problem, file=sys.stderr)
    sys.exit(int(bool(report["problems"] or report["static_import_cycles"])))
