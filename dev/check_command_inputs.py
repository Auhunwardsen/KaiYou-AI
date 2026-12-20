"""Check shipped slash-command parsing and registry lookup with malformed arguments.

Run from the repository root with python -B dev/check_command_inputs.py.
Command handlers are never called and third-party plugins are never loaded.
"""

import os
from pathlib import Path
import sys
import tempfile
from unittest.mock import patch


CASES = (
    ("missing argument", "", ""),
    ("whitespace only", " \t\n ", ""),
    ("unclosed quote", ' "unfinished', '"unfinished'),
    ("missing option value", " --unknown=", "--unknown="),
    ("invalid number", " -12.3.4", "-12.3.4"),
    ("oversized number", " " + "9" * 4096, "9" * 4096),
    ("NUL character", " before\0after", "before\0after"),
    ("Unicode argument", " 字e\u0301", "字e\u0301"),
    ("multiline argument", "\nfirst\nsecond line", "first\nsecond line"),
    ("nested slash", " /other-command", "/other-command"),
)


def check():
    from kaiyou import capabilities, commands

    registry = capabilities.get_registry()
    failures = list(registry.problems)
    for module in commands.BUILTIN_MODULES:
        if commands._load(module) is None:
            failures.append(f"Could not import built-in command module {module}")

    names = set(commands.REGISTRY) | set(commands._builtin_commands())
    names.update(name for name, *_ in capabilities.WINDOW_COMMANDS)
    routes = {name: name for name in names}
    routes.update(commands.ALIASES)
    for name, target in sorted(routes.items()):
        for label, suffix, expected_args in CASES:
            text = f"  /{name.upper()}{suffix}  "
            try:
                parsed_name, args = commands.parse(text)
                if (parsed_name, args) != (name, expected_args):
                    failures.append(f"/{name} ({label}): unexpected parse result")
                    continue
                capability = registry.get(parsed_name)
                if capability is None or capability.name != target:
                    failures.append(f"/{name} ({label}): expected route to /{target}")
            except Exception as exc:
                failures.append(f"/{name} ({label}): {type(exc).__name__}: {exc}")

    for failure in failures:
        print(failure, file=sys.stderr)
    print(f"{len(names)} commands, {len(commands.ALIASES)} aliases, "
          f"{len(routes) * len(CASES)} parse and lookup cases, {len(failures)} failures")
    return int(bool(failures))


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "kaiyou-app"))
    with tempfile.TemporaryDirectory(prefix="kaiyou-command-check-") as profile:
        with patch.dict(os.environ, KAIYOU_HOME=profile):
            sys.exit(check())