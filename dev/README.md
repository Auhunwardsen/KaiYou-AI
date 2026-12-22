# Developing KaiYou

Work on `main` inside the single `KaiYou-AI` checkout. Follow [AGENTS.md](../AGENTS.md) and read the [shared handoff](../.audit/agent-handoff.md).
The [project docs](../docs/README.md) describe the product. This directory contains developer tools and evidence.

## Automatic scope and documentation review

Run `python dev/agent_scope.py` from the repository root. It reads local Git state, the latest handoff, TODO and the ledger without changing files. Add planned paths to preview affected documentation. The default comparison includes staged, unstaged and nonignored untracked files relative to HEAD. Use `--base HEAD^1` to review the latest commit.

For each affected code area, `python dev/validate_repo.py --base HEAD` checks for a change to at least one listed guide. Full review follows [AGENTS.md](../AGENTS.md). The first matching path rule wins. Unknown source paths default to application review. Add more specific rules as the repository grows. Markdown edits and generated summaries do not trigger extra review areas.

If a check only refactors code and guide content remains correct, add a fresh line under Changes in the handoff with the reported area and a concrete reason. For example, `- Reviewed skins - Renamed a private helper. Preview controls and export formats are unchanged.` An old line cannot satisfy a new review. Validate after staging and inspect the actual diff. This check detects missing reviews but cannot determine whether a change is accurately described.

Full Windows CI builds the [Rust raster pilot](evaluations/raster/README.md) with standard MSVC linkage. Local LLVM-only builds use the separate minimal runtime command. Both must match the same NumPy outputs.

## Where to look

| Question | Starting point |
| --- | --- |
| What changed most recently? | [Shared handoff](../.audit/agent-handoff.md) and the Git log |
| What work is planned? | [Roadmap](../ROADMAP.md) and [TODO](../TODO.md) |
| What evidence supports a numbered task? | [Task ledger](../task_ledger.json). Check the referenced code and tests before relying on older entries. |
| Which modules and commands connect? | [Source map](../.audit/repo-map.md) and `python dev/feature_map.py` |
| How can I compare implementations? | [Evaluation instructions](evaluations/README.md) for answer scoring, transcript layout, rasterization and compute costs |
| How do I publish an optional review branch? | [Draft PR helper](git_workflow/README.md) |

## Developer tools and privacy

The [local coding experiments](../docs/evidence/LOCAL_MODELS.md) used a separate development environment.
The old assignment runner assumes a second checkout. Leave that workflow retired.
The app's own [runtime agents](../kaiyou-app/docs/AGENT_RUNTIME.md) have a different purpose and lifecycle.

`python dev/claude_monitor.py` opens a native viewer for local Claude Code logs.
It depends on a private log format and may show prompts, file names and results.
The ignored `dev/LIVE_HANDOFF.md` report can contain private session text.
Keep generated reports, profiles, model weights and credentials out of commits.

## Session checklist

1. Check the current branch, upstream and working tree. Review the shared handoff, active task and evidence before editing.
2. Run `python -m pytest -q dev/evaluations/test_answer_eval.py` for scoring changes. Run app tests from `kaiyou-app` as described in the [test guide](../docs/development/HOW_TO_WORK.md).
3. Stage the intended paths so package selection and validation see new files. Run `python dev/validate_repo.py` and the checks in [AGENTS.md](../AGENTS.md). Record test limits and confirm the matching GitHub Actions run.

The [retirement inventory](https://github.com/Auhunwardsen/KaiYou-AI/blob/retired/RETIREMENT.md) maps original paths and unmerged tips to their preserved revisions.
