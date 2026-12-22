# KaiYou contributor instructions

This is the single repository policy for coding agents. Follow explicit owner directions for the current task. The application behavior requirements live in [Product rules](docs/architecture/PRODUCT_RULES.md).

## Start with the checkout

- Use the single `KaiYou-AI` checkout. On the owner's Windows machine it is `D:\Austin\Projects\KaiYou\KaiYou-AI`. The parent is a workspace container. Never remove the checkout or create secondary worktrees.
- Work on `main` for this phase. Do not synchronize `Kai-v1`, remove branches or publish a release without owner direction. Preserve existing edits. Never force-push.
- Read the [handoff](.audit/agent-handoff.md), [source map](.audit/repo-map.md), [documentation index](docs/README.md) and relevant category guides before edits. Inspect `git status -sb`. If the map is absent or code structure changes, run `python .audit/build_map.py`.
- Skip `archive/`, `releases/`, `release-candidates/`, `test-runtime/`, `node_modules/`, `.venv/` and `.git/` when scanning. Stop confirmed duplicate KaiYou bots before tests or moves. Keep user sessions and unrelated processes intact.
- In PowerShell use executable names directly. Run source, tests, verification and Git commands inside the canonical checkout.

## Work and review

- Keep application feature work paused until the owner resumes it. Use [TODO](TODO.md) for active order and the [ledger](task_ledger.json) for status. Do one item at a time. Record evidence, update the queue and commit passing work. After three failed attempts isolate the failing change and record the blocker. Preserve unrelated edits.
- Run sequential explore and general agents for the inspect, fix and verify loop, up to five passes. Omit model overrides and keep reports under 150 words. Respect the 10 GB development GPU budget. Verify delegated claims.
- Keep boundaries small and organized by feature. Review mixed-responsibility files over 300 lines for separation. Provide a short README for new subsystems. Keep platform adapters and cross-language contracts explicit. Measure representative workloads before introducing native code. See [language choices](docs/architecture/LANGUAGE.md).
- Preserve profile isolation, private data, approval gates and the vendored Blackhole engine. Never execute analysis fixtures. Use disposable profiles. Avoid unrelated rewrites, downloads or changes to the live desktop.
- Preserve removed material on `retired` first. Add a dated inventory entry, store collisions under a new snapshot path, and verify the GitHub objects before removal from `main`. Never overwrite earlier snapshots or merge retirement history back into active development.

## Documentation and verification

- Update relevant authorities and tests in the same commit. Classify documents in [the catalog](docs/catalog.json) and link them from a maintained guide. Automatic indexing is opt-in for current user and application guides only. Keep research, history, generated reports and future architecture out of automatic recall.
- Run focused tests from the [test guide](docs/development/HOW_TO_WORK.md). Broaden coverage for core failures, packaging, CI or an explicit request. Check `python dev/validate_repo.py`, `python dev/check_command_inputs.py`, `python package.py --check-layout` and `python verify.py`. Regenerate changed membership with `python dev/update_manifest.py` only after checking tracked and untracked paths. The local hook refreshes existing hashes.
- Before a commit or handoff, update [the shared log](.audit/agent-handoff.md) with files, decisions, verification, next item and blockers. Keep it under 120 lines. Consolidate read-only agent findings there. Keep machine-generated session reports private.
- Review `git diff --cached --check`. Commit only scoped changes and push the requested branch. After pushing `main` use `gh run list --repo Auhunwardsen/KaiYou-AI --branch main --limit 3` and `gh run watch <run-id> --repo Auhunwardsen/KaiYou-AI --exit-status` for the matching SHA. Diagnose errors with `gh run view <run-id> --log-failed`. Check all jobs, including allowed failures, and finish with clean Git status.
