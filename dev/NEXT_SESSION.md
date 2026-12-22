# Working on KaiYou

## Start in the source checkout

1. Use `D:/Austin/Projects/KaiYou/KaiYou-AI` on the owner's PC. The parent directory holds workspace tools.
   Use the same checkout for all Git commands, tests and edits. Secondary worktrees are retired.
2. Read the [shared handoff](../.audit/agent-handoff.md), [source map](../.audit/repo-map.md)
   and [project instructions](../AGENTS.md). Check `git status -sb` and `git log -3 --oneline`.
   Preserve other people's edits and inspect unexpected changes before proceeding.
3. The current working branch is `main`. Use `git fetch origin` to check for upstream changes.
   If clean and behind, use `git pull --ff-only`. Investigate divergent history before integrating.
   `Kai-v1` is a separate branch. A push to one branch does not update the other.
4. Follow the current owner request. For queued work, consult [TODO](../TODO.md),
   the [roadmap](../docs/ROADMAP.md) and the [numbered task ledger](task_ledger.json).
   The [AI design](../docs/AI.md) distinguishes planned changes from the running application.

## Verify one change at a time

Run tests that exercise the change. For example, run the following from the checkout root
to check both evaluation scripts without a running model server.

```powershell
python -m pytest -q dev/test_answer_eval.py dev/evaluations/test_answer_eval.py
```

For app tests, run from `kaiyou-app` so Python can import `kaiyou`, then return to the checkout root.
Check for duplicate KaiYou processes before testing and use a disposable profile for live checks.
Record skipped platforms or hardware checks explicitly.

Update the relevant guides, task evidence and shared handoff. Regenerate the source map with
`python .audit/build_map.py` after structural changes. Review the diff before refreshing checksums.
The local pre-commit hook refreshes existing manifest entries. If verification needs a refresh
before committing, run `python .audit/update_manifest.py` and review `SHA256SUMS.txt`.
Check new and removed paths separately. Run `python verify.py` and `git diff --cached --check`
before publishing. Never force-push.

## Check the published commit

After pushing to `main`, find the run matching `git rev-parse HEAD`.

```powershell
gh run list --repo Auhunwardsen/KaiYou-AI --branch main --limit 3 --json databaseId,headSha,status,conclusion
```

Use `gh run watch <run-id> --repo Auhunwardsen/KaiYou-AI --exit-status` with that run's numeric ID.
For failures, inspect `gh run view <run-id> --log-failed`. Check the individual jobs and finish with
`git status -sb`. The [CI workflow](../.github/workflows/ci.yml) defines platform coverage.
A green run verifies that commit. It does not publish a release.

## Earlier integration evidence

Checkpoint 11 integrated the explorer, media text and reader modules in commits `820bea9`
and `f7c7f98`. The December 2026 CI repairs at `ca0eecd` and `357d20e` covered manifest
integrity, evaluation test discovery and chat title sizing. Use the current diff to assess any
remaining branch patches. Separate ancestry alone cannot establish whether a patch is missing.
