# Draft pull requests

Use this helper only for a separate review branch in the existing checkout. Routine work on [main](../NEXT_SESSION.md) skips it.

1. Commit the intended change. Run `python dev/git_workflow/work_pr.py` from the checkout root to preview against local `origin/main`.
2. When publishing is intended, use `python dev/git_workflow/work_pr.py --publish` with GitHub CLI signed in.
3. Check the returned draft URL and commit. If verification fails after a push, inspect the remote branch and PR before retrying.

The helper skips identical trees, reuses an existing draft and stops for a PR already open for review. It never merges.
Run `python -m pytest -q dev/git_workflow/test_work_pr.py` for focused checks.
