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
    main_present = True
    fetch_supplies_main = True
    identical_trees = False
    drafts_after_push = None
    create_error = False
    gh_missing = False
    pr_checks = 0

    def __init__(self):
        self.calls = []
        self.drafts = []
        self.writes = []
        self.new_pr = None
        self.create_response = {"html_url": URL}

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
                self.drafts.append(draft())
                output = self.create_response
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
            if args[2:] == (f"{MAIN}^{{tree}}", f"{HEAD}^{{tree}}"):
                main_tree = "3" * 40
                head_tree = main_tree if self.identical_trees else "4" * 40
                output = f"{main_tree}\n{head_tree}"
            else:
                output = HEAD if args[-1] == "HEAD^{commit}" else MAIN
        elif args[1] == "cat-file":
            assert args[2:] == ("-e", f"{MAIN}^{{commit}}")
            code, output = (0 if self.main_present else 128), ""
        elif args[1] == "fetch":
            assert args[2:] == (
                "--no-tags", "--no-recurse-submodules", "--no-prune", "--no-prune-tags",
                "--no-write-fetch-head", "--refmap=", "origin", "refs/heads/main",
            )
            self.writes.append("fetch")
            self.main_present = self.fetch_supplies_main
            output = ""
        elif args[1] == "diff":
            assert f"{MAIN}...{HEAD}" in args
            code, output = self.diff_exit, ""
        elif args[1] == "log":
            output = "wip: Improve GUI event handling\nCover event order"
        elif args[1:4] == ("-c", "remote.origin.mirror=false", "push"):
            assert args[4:] == ("--no-follow-tags", "--recurse-submodules=no", "origin", f"{HEAD}:{REF}")
            self.writes.append("push")
            if self.drafts_after_push is not None:
                self.drafts = self.drafts_after_push
            else:
                for pr in self.drafts:
                    if pr["head"]["repo"]["full_name"] == work_pr.REPO:
                        pr["head"]["sha"] = HEAD
            output = ""
        else:
            raise AssertionError(args)
        return subprocess.CompletedProcess(args, code, output, "")


def draft(repo=work_pr.REPO, base="main", is_draft=True, sha=HEAD, url=URL, state="open"):
    return {
        "draft": is_draft,
        "state": state,
        "head": {"repo": {"full_name": repo}, "ref": BRANCH, "sha": sha},
        "base": {"ref": base},
        "html_url": url,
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
    commands.drafts = [draft(sha="5" * 40)]
    assert work_pr.main(["--publish"]) == 0
    assert commands.writes == ["push"]
    assert commands.pr_checks == 2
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


def test_publish_fetches_missing_main_before_comparison(commands):
    commands.main_present = False
    assert work_pr.main(["--publish"]) == 0
    assert commands.writes == ["fetch", "push", "create"]


def test_publish_stops_if_live_main_is_missing_after_fetch(commands, capsys):
    commands.main_present = commands.fetch_supplies_main = False
    assert work_pr.main(["--publish"]) == 1
    assert commands.writes == ["fetch"]
    assert "Could not verify main" in capsys.readouterr().err


@pytest.mark.parametrize("args", [[], ["--publish"]])
def test_squash_equivalent_tree_never_opens_a_redundant_draft(commands, capsys, args):
    commands.identical_trees = True
    assert work_pr.main(args) == 1
    assert commands.writes == []
    assert "tree already matches main" in capsys.readouterr().err
    assert not any(call[:2] == ("git", "diff") for call in commands.calls)


@pytest.mark.parametrize(
    "drafts,error",
    [
        ([], "no longer open"),
        ([draft(sha="5" * 40)], "expected " + HEAD[:12]),
        ([draft(url=URL.replace("/7", "/8"))], "Expected draft"),
        ([draft(is_draft=False)], "Pushing could trigger auto-merge"),
        ([draft(state="closed")], "no longer open"),
    ],
)
def test_publish_does_not_report_success_for_a_changed_draft(commands, capsys, drafts, error):
    commands.drafts = [draft()]
    commands.drafts_after_push = drafts
    assert work_pr.main(["--publish"]) == 1
    assert commands.writes == ["push"]
    result = capsys.readouterr()
    assert result.out == ""
    assert f"Pushed origin/{BRANCH}, but could not verify its draft PR" in result.err
    assert error in result.err


def test_publish_stops_before_push_when_head_repository_is_unknown(commands, capsys):
    commands.drafts = [draft(repo=None)]
    assert work_pr.main(["--publish"]) == 1
    assert commands.writes == []
    assert "head repository could not be verified" in capsys.readouterr().err


def test_publish_reports_malformed_creation_response_after_push(commands, capsys):
    commands.create_response = []
    assert work_pr.main(["--publish"]) == 1
    assert commands.writes == ["push", "create"]
    result = capsys.readouterr()
    assert result.out == ""
    assert f"Pushed origin/{BRANCH}, but could not verify its draft PR" in result.err
    assert "GitHub did not return a valid draft PR URL" in result.err
