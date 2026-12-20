# How to work on it

See [Windows verification](WINDOWS.md) for the current grouped test commands and screenshot workflow.

## Environment
- Develop and test on Linux; the target is Windows 11. Many paths are Windows-specific and mocked in tests.
- `python3 -m pytest -q tests/` runs the suite (no tkinter needed).
- GUI tests and screenshots need tkinter and a virtual display: `xvfb-run -a /usr/bin/python3.12 -m pytest -q tests/test_gui.py tests/test_skins.py` (install pytest for that interpreter). Screenshots use ImageMagick `import`.
- Local LLM: Ollama (llama3.1:8b, lite llama3.2:3b, embeddings nomic-embed-text). Tests use `tests/mock_ollama.py` and `tests/fake_service.py`.
- Icons: `pip install cairocffi`, then `python3 dev/make_icons.py`.
- Run `python package.py` from the suite root to rebuild and verify the handoff ZIP in the parent directory. Use a clean checkout without private files.
- Fuzz idea: call every registered command with hostile arguments and require no exception.

## Add a feature
1. Create `kaiyou/yourmodule.py` with `COMMANDS` and `run()` (see file 01).
2. Add it to `BUILTIN_MODULES` and `_DEFAULT_GROUPS` in `kaiyou/commands.py`.
3. Anything that changes the PC: write to the journal, require `needs_confirm`.
4. Report outcomes with `learn.note(area, event, ok, seconds, **safe_keys)`.
5. Respect `polite` gating in any `on_idle`.
6. Test vendor-neutral: never assume NVIDIA.
7. No emojis; add icons via `dev/make_icons.py` if needed.
8. Add tests, run the full suite, run `evolve.validate_install()`.

## Pitfalls already hit
- A core command in `REGISTRY` shadows a module command of the same name (`/export`, `/video`). Hand off explicitly or rename.
- tkinter image labels ignore pack padding; use `pack_propagate(False)` and grid `minsize`.
- ttk Combobox needs explicit dark styling and Listbox `option_add`.
- Background tests failed when the machine was "busy" because on_idle is polite-gated; tests set the polite cache.
- Config keys not declared in `config.py` defaults and types get erased on the next settings save (this bit the `create` and `video_encoder` keys).
- Agents can hit usage limits mid-task; resume them with a message.
- Network from the sandbox is allowlisted; real web calls are blocked in tests.

## Source map for diagrams
See `diagrams/` for SVG versions of the architecture and command flow.
