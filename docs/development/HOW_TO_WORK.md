# Test and extend KaiYou

Work inside the single source checkout on `main`. Read [AGENTS.md](../../AGENTS.md) and the [session checklist](../../dev/README.md) first. Use an isolated test profile. Keep real profiles, desktop automation and downloads out of automated tests.

## Set up and check the checkout

Use Python 3.12 with Tk in an activated development environment. From the repository root, install test dependencies once with `python -m pip install -r .github/requirements-ci.txt`. Check that no duplicate KaiYou processes are running.

```sh
python dev/agent_scope.py
python verify.py
python dev/validate_repo.py
python dev/check_command_inputs.py
python dev/feature_map.py
python package.py --check-layout
python package.py --portable --check-layout
```

For app tests, change into `kaiyou-app` so Python can import the package. Select tests that cover the change. For example, to check memory and model access without downloading weights, run the following.

```sh
cd kaiyou-app
python -m pytest -q -p no:cacheprovider tests/test_preferences.py tests/test_answer_sources.py tests/test_owned.py
```

For a changed file list, stage the intended files and review all untracked paths before running `python dev/update_manifest.py`. The repository validator checks manifest membership. The hook only refreshes existing entries.

Before committing, run `python dev/validate_repo.py --base HEAD` against the staged and working changes. Check the actual staged diff separately. See [scope and documentation review](../../dev/README.md) for the rules.

Use [evaluation fixtures](../../dev/evaluations/README.md) for reproducible comparisons. The [local model guide](../user/LOCAL_AGENT.md) covers a live installation. A passing mock test cannot establish model quality or actual VRAM use.

## CI and release evidence

The [workflow](https://github.com/Auhunwardsen/KaiYou-AI/blob/main/.github/workflows/ci.yml) checks installation, the manifest, command handling, UI links and targeted regressions. Pushes to `main` and `Kai-v1` and pull requests targeting either branch select full coverage.

- Linux uses a virtual display and runs the app, project board and developer tests on Python 3.12, 3.13 and 3.14. The 3.14 job is allowed to fail. Inspect its result separately.
- Windows checks exact Rust raster parity against NumPy and requires a working Tk installation. Each selected desktop case must run without skipping in its own fresh interpreter and profile before the service and background suite. Check the per-case desktop reports and the service JUnit report. macOS runs a headless smoke suite. Both use Python 3.12.
- For a Linux reproduction from `kaiyou-app` with a disposable `KAIYOU_HOME` and Xvfb installed, run `xvfb-run -a python -m pytest -q -p no:cacheprovider tests ../project-board ../dev` when full coverage is warranted.

Use [operations](OPERATIONS.md) for packaging and [device reports](../evidence/ON_DEVICE.md) for measured coverage. CI does not install the full generation stack, publish releases or synchronize branches.

## Add a feature
1. Create `kaiyou/yourmodule.py` with `COMMANDS` and `run()` (see the [extension guide](../../kaiyou-app/docs/EXTENDING.md)).
2. Add it to `BUILTIN_MODULES` and `_DEFAULT_GROUPS` in `kaiyou/commands.py`.
3. Anything that changes the PC: write to the journal, require `needs_confirm`.
4. Report outcomes with `learn.note(area, event, ok, seconds, **safe_keys)`.
5. Respect `polite` gating in any `on_idle`.
6. Test vendor-neutral: never assume NVIDIA.
7. No emojis; add icons via `kaiyou-app/dev/make_icons.py` from the repository root if needed.
8. Add focused tests and verify the installation with `evolve.validate_install()`.

## Pitfalls already hit
- A core command in `REGISTRY` shadows a module command of the same name (`/export`, `/video`). Hand off explicitly or rename.
- tkinter image labels ignore pack padding; use `pack_propagate(False)` and grid `minsize`.
- ttk Combobox needs explicit dark styling and Listbox `option_add`.
- Background tests failed when the machine was "busy" because on_idle is polite-gated; tests set the polite cache.
- Config keys not declared in `config.py` defaults and types get erased on the next settings save (this bit the `create` and `video_encoder` keys).
- A successful job may contain skipped display tests. Check skip reasons before claiming GUI coverage.

See [Architecture](../architecture/ARCHITECTURE.md) for the command flow.
