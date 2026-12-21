from pathlib import Path

import pytest


APP = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize(
    ("action", "expected_command"),
    [
        ("setup", "-m pip install"),
        ("start", "-m kaiyou.app"),
        ("stop", "http://127.0.0.1:8765/api/shutdown"),
        ("uninstall", "http://127.0.0.1:8765/api/shutdown"),
    ],
)
def test_windows_launcher_keeps_provider_management_out_of_the_batch_file(action, expected_command):
    script = (APP / f"{action}_kaiyou.bat").read_text(encoding="utf-8").lower()
    commands = [
        line
        for source_line in script.splitlines()
        if (line := source_line.strip()) and not line.startswith(("rem ", "::", "echo"))
    ]
    assert any(expected_command in line for line in commands)
    for line in commands:
        assert all(token not in line for token in ("ollama", "11434", "setx")), line
