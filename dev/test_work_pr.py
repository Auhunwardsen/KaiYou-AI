"""Exercise the draft PR workflow without writing Git refs or calling GitHub."""

import json
import subprocess

import pytest

import work_pr


HEAD = "1" * 40
MAIN = "2" * 40
BRANCH = "feature/gui"
REF = f"refs/heads/{BRANCH}"
URL = f"https://github.com/{work_pr.REPO}/pull/7"


class Commands:
    ref = REF
    dirty = ""
    push_url = f"git@github.com:{work_pr.REPO}.git"
    protected_branches = None
    rules = None
    diff_exit = 1
    create_error = False
    gh_missing = False
    pr_checks = 0

    def __init__(self):
        self.calls = []
        self.drafts = []
        self.writes = []
        self.new_pr = None

    def __call__(self, args, *, input, **options):
        self.calls.append(args)
        if args[0] == "gh":
            if self.gh_missing:
                raise FileNotFoundError("gh")
            assert args[1:4] == ("api", "--hostname", "github.com")
            endpoint = args[6].removeprefix(f"repos/{work_pr.REPO}/")
            if endpoint == "branches":
                output = [self.protected_branches or []]
            elif endpoint == "rules/branches/feature%2Fgui":
                output = [self.rules or []]
            elif endpoint == "git/ref/heads/main":
                output = {"object": {"sha": MAIN}}
            elif endpoint == "pulls" and args[5] == "GET":
                self.pr_checks += 1
                assert f"head={work_pr.OWNER}:{BRANCH}" in args
                output = [self.drafts]
            elif endpoint == "pulls" and args[5] == "POST":
                self.writes.append("create")
                self.new_pr = json.loads(input)
                if self.create_error:
                    self.drafts.append(draft())
                    return subprocess.CompletedProcess(args, 1, "", "already exists")
                output = {"html_url": URL}
            else:
                raise AssertionError(args)
            return subprocess.CompletedProcess(args, 0, json.dumps(output), "")

        assert args[0] == "git"
        code = 0
        if args[1] == "symbolic-ref":
            output = self.ref
            code = 0 if self.ref else 1
        elif args[1] == "status":
            output = self.dirty
        elif args[1:3] == ("remote", "get-url"):
            output = self.push_url if "--push" in args else f"https://github.com/{work_pr.REPO}.git"
        elif args[1] == "rev-parse":
            output = HEAD if args[-1] == "HEAD^{commit}" else MAIN
        elif args[1] == "cat-file":
            output = ""
        elif args[1] == "diff":
            assert f"{MAIN}...{HEAD}" in args
            code, output = self.diff_exit, ""
        elif args[1] == "log":
            output = "wip: Improve GUI event handling\nCover event order"
        elif args[1:4] == ("-c", "remote.origin.mirror=false", "push"):
            assert args[4:] == ("--no-follow-tags", "--recurse-submodules=no", "origin", f"{HEAD}:{REF}")
            self.writes.append("push")
            output = ""
        else:
            raise AssertionError(args)
        return subprocess.CompletedProcess(args, code, output, "")


def draft(repo=work_pr.REPO, base="main", is_draft=True):
    return {
        "draft": is_draft,
        "head": {"repo": {"full_name": repo}, "ref": BRANCH},
        "base": {"ref": base},
        "html_url": URL,
    }


@pytest.fixture
def commands(monkeypatch):
    commands = Commands()
    monkeypatch.setattr(work_pr.subprocess, "run", commands)
    return commands


def test_preview_is_offline_and_explains_the_draft(commands, capsys):
    assert work_pr.main([]) == 0
    assert commands.writes == []
    assert all(args[0] == "git" for args in commands.calls)
    output = capsys.readouterr().out
    assert f"origin/{BRANCH}" in output
    assert "Improve GUI event handling" in output
    assert "- Cover event order" in output


@pytest.mark.parametrize(
    "setting,value,error",
    [
        ("dirty", "?? notes.txt", "working tree changes"),
        ("ref", "", "Check out a feature branch"),
        ("ref", "refs/heads/main", "reserved"),
        ("push_url", "https://github.com/example/KaiYou-AI", "GitHub push URL"),
        ("push_url", f"https://github.com/{work_pr.REPO}\nhttps://github.com/{work_pr.REPO}", "exactly one"),
        ("protected_branches", [{"name": BRANCH}], "protected on GitHub"),
        ("rules", [{"type": "creation"}], "protected on GitHub"),
        ("diff_exit", 0, "no changes"),
        ("gh_missing", True, "Install gh"),
    ],
)
def test_publish_preflight_failure_writes_nothing(commands, capsys, setting, value, error):
    setattr(commands, setting, value)
    assert work_pr.main(["--publish"]) == 1
    assert error in capsys.readouterr().err
    assert commands.writes == []


def test_publish_creates_same_repo_draft_despite_same_named_fork_branch(commands):
    commands.drafts = [draft(repo="someone/KaiYou-AI")]
    assert work_pr.main(["--publish", "--title", "Budget GUI callbacks"]) == 0
    assert commands.writes == ["push", "create"]
    assert commands.new_pr == {
        "head": BRANCH, "base": "main", "draft": True, "title": "Budget GUI callbacks",
        "body": "## Changes\n\n- wip: Improve GUI event handling\n- Cover event order",
    }


def test_publish_reuses_existing_draft(commands, capsys):
    commands.drafts = [draft()]
    assert work_pr.main(["--publish"]) == 0
    assert commands.writes == ["push"]
    assert URL in capsys.readouterr().out


@pytest.mark.parametrize("pr", [draft(base="develop"), draft(is_draft=False)])
def test_publish_stops_before_push_when_another_pr_already_uses_the_branch(commands, capsys, pr):
    commands.drafts = [pr]
    assert work_pr.main(["--publish"]) == 1
    assert commands.writes == []
    message = capsys.readouterr().err
    assert URL in message
    if not pr["draft"]:
        assert "Pushing could trigger auto-merge" in message


def test_publish_reuses_a_draft_created_concurrently(commands):
    commands.create_error = True
    assert work_pr.main(["--publish"]) == 0
    assert commands.writes == ["push", "create"]
    assert commands.pr_checks == 2
