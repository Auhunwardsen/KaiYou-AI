# Git workflow tools

Purpose: preview and publish a development branch as a draft pull request.
Entrypoint: `python dev/git_workflow/work_pr.py` from the checkout root.
Use `--publish` to push and create or reuse the draft.
Inputs include the current branch, its Git state and GitHub access through `gh`.
Outputs are a preview, a draft PR URL or an actionable error.
Run the focused tests with `python -m pytest dev/git_workflow/test_work_pr.py`.
