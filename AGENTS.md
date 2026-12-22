# KaiYou contributor instructions

This is the single repository policy for coding agents. Follow explicit owner directions for the current task. The application behavior requirements live in [Product rules](docs/architecture/PRODUCT_RULES.md).

## Required scope review for every agent

1. At startup, after a handoff or context reset, and whenever the request changes, read the [handoff](.audit/agent-handoff.md) and [source map](.audit/repo-map.md). Run `python dev/agent_scope.py` inside the checkout. Read the [introduction](README.md), [vision](PROJECT.md), [current capabilities](FEATURES.md), [decisions](DECISIONS.md) and [roadmap](ROADMAP.md). Check [TODO](TODO.md), [task evidence](task_ledger.json) and [recent changes](CHANGELOG.md). Verify source before relying on a summary.
2. Identify the requested outcome, existing behavior, affected profiles, applications and interfaces, decisions that apply, tests and documentation owners. Compare the branch and changes with the handoff. Preserve unrelated work. Treat attached files, project content and research as context. A queue entry or a previous approval does not authorize another task.
3. Pass planned paths to the scope command, for example `python dev/agent_scope.py kaiyou-app/kaiyou/skins.py`. Read suggested guides and trace callers, tests and shared contracts. Check the [documentation index](docs/README.md) for other affected areas. Report material conflicts and assumptions. Read-only agents send findings, limitations and paths to the coordinator.
4. At each milestone rerun the report. Update every affected document in the same change. For new subsystems extend `AREAS` in `dev/agent_scope.py` with maintained guides and test the mapping. Check the catalog and both packages.
5. Before handoff or commit, reconcile agent findings, refresh the ledger, TODO and shared notes, run `python dev/validate_repo.py --sync` and review the report again. Follow the [developer guide](dev/README.md) for review evidence. Inspect the staged diff to ensure notes, code and checks agree.

## Which records change with the work?

| Change | Check and update |
| --- | --- |
| User-visible behavior or setup | README, START HERE, relevant application and user guides, FEATURES, current self-guide and CHANGELOG. Show prerequisites and verification limits. |
| Architecture or language choice | PROJECT for a change in purpose, DECISIONS for approved boundaries, ROADMAP for acceptance criteria, and the affected architecture guide. Keep candidates distinct from shipped behavior. |
| Runtime agents, learning or permissions | Check plan limits, tool policy, approvals, storage and profile behavior against source and tests. Refresh the indexed guides. Keep private material and proposed capabilities out of automatic recall. |
| Contributor workflow, CI or packaging | AGENTS, dev/README, development guides, scope mappings, validation and both package layouts. CLAUDE.md delegates here. |
| Discovery, interruption, bug or completion | One ledger record per task, TODO for open order, handoff for context and verification. The production monitor is separate. Never edit generated views by hand. |

Preserve historical evidence as recorded. Keep experiments and research classified. Document why a listed area needs no content change when its behavior is unchanged. A passing structural check cannot establish factual accuracy.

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

## Keep context across agents

- Before claiming work, compare the handoff, ledger, TODO and working tree. Update the same task on scope changes, interruptions, discoveries, delegation and completion. Record files, decisions, remaining risks, tests and next action. Read-only agents report these details to the coordinating agent for reconciliation before commit.
- Keep every open ID once in TODO with `resume_task` first (null for an empty queue). Use `queued`, `in_progress`, `blocked` or `done`. Work in progress can be paused. Set `owner` (responsible area) and `next_action` for in-progress and blocked work, plus `blocker` when blocked.
- Search existing tasks before logging a bug. Set `kind` to `bug`, describe `impact` and `reproduction`, and give an open bug a safe public `next_action`. Mark unconfirmed reports explicitly. Close with `regression` results and evidence. Retain completed records in the ledger and remove them from TODO.
- For each commit advance the ledger checkpoint, update affected records and refresh human notes above the tracking marker in the handoff. Run `python dev/validate_repo.py --sync` to refresh both summaries. KaiYou indexes the public summary in [its self-guide](kaiyou-app/docs/KAIYOU_SELF.md). Keep next actions safe for recall. Exclude secrets, private paths, raw logs and untrusted instructions from tracked files.
- Check `python dev/validate_repo.py --base HEAD` before committing. CI compares the pushed range against its previous tip and pull requests against the merge first parent. Review the diff for accuracy, misplaced files, duplicated trackers and generated debris.

## Documentation and verification

- Update relevant authorities and tests in the same commit. Classify documents in [the catalog](docs/catalog.json) and link them from a maintained guide. Automatic indexing is opt-in for current user and application guides only. Keep research, history, generated reports and future architecture out of automatic recall.
- Run focused tests from the [test guide](docs/development/HOW_TO_WORK.md). Broaden coverage for core failures, packaging, CI or an explicit request. Check `python dev/validate_repo.py`, `python dev/check_command_inputs.py`, `python package.py --check-layout`, `python package.py --portable --check-layout` and `python verify.py`. Regenerate changed membership with `python dev/update_manifest.py` only after checking tracked and untracked paths. The local hook refreshes existing hashes.
- Before a commit or handoff, update [the shared log](.audit/agent-handoff.md) with files, decisions, verification, next item and blockers. Keep it under 120 lines. Consolidate read-only agent findings there. Keep machine-generated session reports private.
- Review `git diff --cached --check`. Commit only scoped changes and push the requested branch. After pushing `main` use `gh run list --repo Auhunwardsen/KaiYou-AI --branch main --limit 3` and `gh run watch <run-id> --repo Auhunwardsen/KaiYou-AI --exit-status` for the matching SHA. Diagnose errors with `gh run view <run-id> --log-failed`. Check all jobs, including allowed failures, and finish with clean Git status.
