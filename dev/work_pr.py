"""Preview or publish a draft PR for the current KaiYou feature branch."""

import argparse
import json
import re
import subprocess
import sys
from urllib.parse import quote

REPO = "Auhunwardsen/KaiYou-AI"
OWNER = REPO.split("/")[0]
BASE = "main"
BRANCH_PREFIX = "refs/heads/"
RESERVED = {"main", "master", "develop", "development", "production", "staging", "release"}
ORIGIN = re.compile(
    r"(?:https://github\.com/|ssh://git@github\.com/|git@github\.com:)"
    + re.escape(REPO)
    + r"(?:\.git)?/?",
    re.IGNORECASE,
)


class WorkflowError(Exception):
    pass


def run(*args, input_text=None, allowed=(0,)):
    try:
        result = subprocess.run(
            args, input=input_text, capture_output=True, text=True, encoding="utf-8", errors="replace",
        )
    except FileNotFoundError as exc:
        raise WorkflowError(f"Install {args[0]} and make it available on PATH.") from exc
    if result.returncode not in allowed:
        detail = result.stderr.strip() or f"exit code {result.returncode}"
        raise WorkflowError(f"{args[0]} failed ({detail}).")
    return result


def git(*args):
    return run("git", *args).stdout.strip()


def github(endpoint, *args, method="GET", payload=None):
    result = run(
        "gh", "api", "--hostname", "github.com", "--method", method, f"repos/{REPO}/{endpoint}", *args,
        input_text=json.dumps(payload) if payload is not None else None,
    )
    try:
        return json.loads(result.stdout)
    except ValueError as exc:
        raise WorkflowError("GitHub returned invalid JSON.") from exc


def github_pages(endpoint, *args):
    pages = github(endpoint, "--paginate", "--slurp", *args)
    if not isinstance(pages, list) or any(not isinstance(page, list) for page in pages):
        raise WorkflowError("GitHub returned an unexpected paginated response.")
    return pages


def validate_origin():
    for kind, flag in (("fetch", ()), ("push", ("--push",))):
        urls = git("remote", "get-url", "--all", *flag, "origin").splitlines()
        if len(urls) != 1 or not ORIGIN.fullmatch(urls[0]):
            raise WorkflowError(f"origin must have exactly one GitHub {kind} URL for {REPO}.")


def draft_url(pr):
    url = pr.get("html_url") if isinstance(pr, dict) else None
    if not isinstance(url, str) or not re.fullmatch(
        rf"https://github\.com/{re.escape(REPO)}/pull/[1-9][0-9]*", url, re.IGNORECASE,
    ):
        raise WorkflowError("GitHub did not return a valid draft PR URL.")
    return url


def open_draft(branch, expected_sha=None):
    pages = github_pages("pulls", "-f", "state=open", "-f", f"head={OWNER}:{branch}")
    matches = []
    for page in pages:
        for pr in page:
            head = pr["head"]
            if head["ref"] != branch:
                continue
            repo = head["repo"]
            name = repo.get("full_name") if isinstance(repo, dict) else None
            if not isinstance(name, str) or not name:
                raise WorkflowError("GitHub returned an open PR whose head repository could not be verified.")
            if name.casefold() == REPO.casefold():
                matches.append(pr)

    if not matches:
        return None
    if len(matches) != 1:
        raise WorkflowError(f"Several open PRs already use {branch}. Resolve them on GitHub before publishing.")

    pr = matches[0]
    url = draft_url(pr)
    if pr.get("state") != "open":
        raise WorkflowError(f"{url} is no longer open.")
    if pr["draft"] is not True:
        raise WorkflowError(f"{url} is open and has left draft. Pushing could trigger auto-merge.")
    if pr["base"]["ref"] != BASE:
        raise WorkflowError(f"{url} targets {pr['base']['ref']}. Resolve it on GitHub before publishing.")
    sha = pr["head"].get("sha")
    if not isinstance(sha, str) or not re.fullmatch(r"[0-9a-f]{40}", sha):
        raise WorkflowError(f"GitHub did not return a valid head commit for {url}.")
    if expected_sha is not None and sha != expected_sha:
        raise WorkflowError(f"{url} points to {sha[:12]}, expected {expected_sha[:12]}.")
    return url


def require_draft(branch, head, expected_url):
    url = open_draft(branch, expected_sha=head)
    if url is None:
        raise WorkflowError(f"Expected draft {expected_url} is no longer open for {branch}.")
    if url.casefold() != expected_url.casefold():
        raise WorkflowError(f"Expected draft {expected_url}, found {url} for {branch}.")
    return url


def protected(branch):
    pages = github_pages("branches", "-F", "protected=true")
    if any(item["name"] == branch for page in pages for item in page):
        return True
    pages = github_pages(f"rules/branches/{quote(branch, safe='')}")
    return any(
        rule["type"] in {"creation", "update", "pull_request"} for page in pages for rule in page
    )


def workflow(publish, title):
    ref = run("git", "symbolic-ref", "--quiet", "HEAD", allowed=(0, 1)).stdout.strip()
    if not ref.startswith(BRANCH_PREFIX):
        raise WorkflowError("Check out a feature branch before running this command.")
    branch = ref.removeprefix(BRANCH_PREFIX)
    if branch.casefold().split("/", 1)[0] in RESERVED:
        raise WorkflowError(f"{branch} is reserved. Check out a feature branch.")
    if git("status", "--porcelain=v1", "--untracked-files=normal", "--ignore-submodules=none"):
        raise WorkflowError("Commit or set aside working tree changes before running this command.")
    validate_origin()
    head = git("rev-parse", "--verify", "HEAD^{commit}")

    if publish:
        if protected(branch):
            raise WorkflowError(f"{branch} is protected on GitHub.")
        main = github(f"git/ref/heads/{BASE}")["object"]["sha"]
        if not isinstance(main, str) or not re.fullmatch(r"[0-9a-f]{40}", main):
            raise WorkflowError("GitHub returned an invalid commit for main.")
        commit = f"{main}^{{commit}}"
        if run("git", "cat-file", "-e", commit, allowed=(0, 1, 128)).returncode:
            git(
                "fetch", "--no-tags", "--no-recurse-submodules", "--no-prune", "--no-prune-tags",
                "--no-write-fetch-head", "--refmap=", "origin", f"{BRANCH_PREFIX}{BASE}",
            )
            if run("git", "cat-file", "-e", commit, allowed=(0, 1, 128)).returncode:
                raise WorkflowError(f"Could not verify {BASE} at {main[:12]} after fetching. Retry to read the live base.")
    else:
        main = git("rev-parse", "--verify", f"refs/remotes/origin/{BASE}^{{commit}}")

    main_tree, head_tree = git("rev-parse", f"{main}^{{tree}}", f"{head}^{{tree}}").splitlines()
    if main_tree == head_tree:
        raise WorkflowError(f"{branch} has no changes to propose. Its tree already matches {BASE}.")

    diff = run(
        "git", "diff", "--quiet", "--no-ext-diff", "--ignore-submodules=none", f"{main}...{head}", "--", allowed=(0, 1),
    )
    if diff.returncode == 0:
        raise WorkflowError(f"{branch} has no changes to propose against {BASE}.")

    subjects = git("log", "--max-count=5", "--format=%s", f"{main}..{head}").splitlines()
    if title is None:
        title = subjects[0].removeprefix("wip:").strip() or branch
    title = title.strip()
    if not title or len(title) > 256:
        raise WorkflowError("The PR title must contain 1 to 256 characters.")
    body = "## Changes\n\n" + "\n".join(f"- {subject}" for subject in subjects)

    if not publish:
        print(f"Dry run against local origin/{BASE}")
        print(f"Would push {head[:12]} to origin/{branch} and create or reuse a draft PR to {BASE}.")
        print(f"\n{title}\n\n{body}")
        return

    existing = open_draft(branch)
    git("-c", "remote.origin.mirror=false", "push", "--no-follow-tags", "--recurse-submodules=no", "origin", f"{head}:{ref}")
    try:
        if existing:
            print(f"Updated branch for draft {require_draft(branch, head, existing)}")
            return

        payload = {"head": branch, "base": BASE, "draft": True, "title": title, "body": body}
        try:
            created = github("pulls", "--input", "-", method="POST", payload=payload)
        except WorkflowError:
            # A concurrent run may have opened the draft after our preflight.
            concurrent = open_draft(branch, expected_sha=head)
            if concurrent is None:
                raise
            print(f"Updated branch for draft {concurrent}")
            return
        print(f"Created draft {require_draft(branch, head, draft_url(created))}")
    except (WorkflowError, KeyError, TypeError) as exc:
        raise WorkflowError(f"Pushed origin/{branch}, but could not verify its draft PR. {exc}") from exc


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--publish", action="store_true", help="Push the branch and create or reuse a draft PR.")
    parser.add_argument("--title", help="Override the most recent commit subject for a new draft PR.")
    args = parser.parse_args(argv)
    try:
        workflow(args.publish, args.title)
    except (WorkflowError, ValueError, KeyError, TypeError) as exc:
        print(f"work_pr: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
