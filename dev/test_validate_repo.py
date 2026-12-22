"""Negative controls for repository policy. No writes to the working tree."""
import json
import pytest
import validate_repo as check


def test_task_identity_and_queue():
    todo = "- [ ] T-18 Queue"
    task = dict(task_id="T-18", status="queued", objective="Queue", evidence="Awaiting tests")
    ledger = dict(resume_task="T-18", tasks=[task])
    assert not check.ledger_errors(ledger, todo)
    assert check.ledger_errors(ledger, todo + "\n" + todo)
    assert check.ledger_errors(ledger, "- [ ] T-09 Other")
    ledger["tasks"].append(dict(task, status="done"))
    assert any("duplicate" in msg for msg in check.ledger_errors(ledger, todo))


def test_catalog_rejects_duplicate_keys_and_unsafe_indexing():
    with pytest.raises(ValueError, match="duplicate"):
        json.loads('{"x":1,"x":2}', object_pairs_hook=check.unique)
    docs = {p: dict(category="development", status="current") for p in check.DOC_EXTRAS}
    docs["docs/user/G.md"] = dict(category="user", status="current", index="Guide")
    assert not check.catalog_errors(set(docs), docs)
    assert check.catalog_errors(set(docs) | {"unknown.md"}, docs)
    docs["docs/user/G.md"]["status"] = "approved"
    assert any("unsafe" in msg for msg in check.catalog_errors(set(docs), docs))


def test_orphans_missing_targets_and_anchors():
    texts = {"README.md": "[Guide](docs/my%20guide.md#setup)", "docs/my guide.md": "# Setup"}
    assert not check.link_errors(texts, set(texts), texts)
    texts["README.md"] = "[Missing](bad.md)"
    errors = check.link_errors(texts, set(texts), texts)
    assert any("orphan" in msg for msg in errors)
    assert any("missing reference" in msg for msg in errors)
    texts["README.md"] = "[Broken](docs/my%20guide.md#missing)"
    assert any("heading" in msg for msg in check.link_errors(texts, set(texts), texts))


def test_near_and_exact_duplicates():
    text = " ".join(f"item{i}" for i in range(100))
    assert check.duplicate_errors({"a.md": text, "b.md": text.upper()})
    assert check.duplicate_errors({"a.md": text, "b.md": text + " extra"})
    assert not check.duplicate_errors({"a.md": text, "b.md": "A different guide"})


def test_package_must_include_guides_and_exclude_private_reports():
    contents = check.AUTHORITIES | {"docs/catalog.json", "docs/README.md", "QUICK START.txt",
                                    "kaiyou-app/kaiyou/guide_catalog.py", "kaiyou-app/kaiyou/seed_guides.py",
                                    "kaiyou-app/kaiyou/guide_index.py"}
    assert not check.package_errors(contents, set(), True)
    assert check.package_errors(contents, {"docs/user/MISSING.md"}, True)
    assert check.package_errors(contents | {"dev/LIVE_HANDOFF.md"}, set(), True)
    assert check.package_errors(contents | {"dev/evaluations/tool.py"}, set(), True)


def test_completed_queue():
    task = dict(task_id="T-10", status="done", objective="Verify", evidence="Passed")
    ledger = dict(resume_task=None, tasks=[task])
    assert not check.ledger_errors(ledger, "")
    assert check.ledger_errors(dict(ledger, resume_task="T-10"), "")


def test_bug_lifecycle_and_public_summary():
    task = dict(task_id="T-10", status="blocked", kind="bug", objective="Fix", evidence="private trace",
                owner="UI", impact="lost view", reproduction="private steps", blocker="private log",
                next_action="Check scaling.")
    ledger = dict(checkpoint=2, resume_task="T-10", tasks=[task])
    todo = "- [ ] T-10 Fix"
    assert not check.ledger_errors(ledger, todo)
    for field in ("owner", "impact", "reproduction", "blocker", "next_action"):
        assert check.ledger_errors(dict(ledger, tasks=[dict(task, **{field: " "})]), todo)
    snapshot = check.summary(ledger)
    assert "private" not in snapshot
    assert "### Open bugs\n\n- T-10" in snapshot and "### Blocked work\n\n- T-10" in snapshot
    ledger["resume_task"] = None
    task["status"] = "done"
    assert check.ledger_errors(ledger, "")
    task["regression"] = "Scaling test passed"
    assert not check.ledger_errors(ledger, "")
    assert "T-10" not in check.summary(ledger)


def test_checkpoint_needs_task_and_human_update():
    old = dict(checkpoint=1, tasks=[dict(task_id="T-10", evidence="Started")])
    new = dict(checkpoint=2, tasks=[dict(task_id="T-10", evidence="Tested")])
    assert not check.progress_errors(new, "updated", old, "old")
    assert check.progress_errors(dict(new, checkpoint=1), "updated", old, "old")
    assert check.progress_errors(dict(old, checkpoint=2), "updated", old, "old")
    assert check.progress_errors(dict(new, tasks=[]), "updated", old, "old")
    assert check.progress_errors(new, "same" + check.START + "new", old, "same" + check.START)


def test_sync_both_views(tmp_path, monkeypatch):
    monkeypatch.setattr(check, "ROOT", tmp_path)
    ledger = dict(checkpoint=1, resume_task=None, tasks=[])
    def read(name):
        return (tmp_path / name).read_text(encoding="utf8")
    for name in (check.HANDOFF, check.GUIDE):
        path = tmp_path / name
        path.parent.mkdir(parents=True)
        path.write_text("## Context\na\n## Changes\nb\n## Verification\nc\n" +
                        check.START + check.END + "\nKeep this.", encoding="utf8")
    assert len(check.tracking_errors(ledger, read, False, None)) == 2
    assert not check.tracking_errors(ledger, read, True, None)
    assert not check.tracking_errors(ledger, read, False, None)
    assert read(check.GUIDE).endswith("Keep this.")
    assert "checkpoint 1" in read(check.HANDOFF)


def test_scope_routes_changes_and_requires_review_per_area():
    scope = check.agent_scope
    paths = {"kaiyou-app/kaiyou/skins.py", "project-board/board.js", "project-board/README.md",
             ".audit/agent-handoff.md", "kaiyou-app/docs/KAIYOU_SELF.md", "SHA256SUMS.txt"}
    assert set(scope.areas(paths)) == {"skins", "board"}
    assert len(scope.review_errors(paths, "", "")) == 1
    note = "- Reviewed skins - Private helper rename only."
    assert not scope.review_errors(paths, note, "")
    assert scope.review_errors(paths, note, note)
    assert scope.review_errors(paths, "- Reviewed skins - ", "")
    assert not scope.review_errors(paths | {"kaiyou-app/docs/SKIN_STUDIO.md"}, "", "")


def test_scope_growth_and_derived_files():
    scope = check.agent_scope
    assert not scope.areas(scope.DERIVED | {"TODO.md", "README.md"})
    assert set(scope.areas({"new/module.py", "new/fast.rs", "dev/evaluations/raster/raster.rs",
                            "kaiyou-app/tests/test_guide_workers.py"})) == {
        "application", "languages", "raster", "knowledge"}


@pytest.mark.parametrize("source, guide", [
    ("model3d.py", "kaiyou-app/docs/MODEL3D.md"),
    ("selfrepair.py", "docs/user/SELF_REPAIR.md"),
    ("profiles.py", "docs/user/PROFILES.md"),
    ("commands.py", "kaiyou-app/README.md"),
    ("shared_contracts.py", "docs/architecture/SHARED_CONTRACTS.md"),
    ("markdown_import.py", "kaiyou-app/docs/MARKDOWN.md"),
    ("agent_tools.py", "kaiyou-app/docs/AGENT_RUNTIME.md"),
    ("absorb.py", "docs/architecture/LEARNING_STORAGE.md"),
])
def test_scope_points_to_maintained_guide(source, guide):
    scope = check.agent_scope
    paths = {"kaiyou-app/kaiyou/" + source}
    assert scope.review_errors(paths, "", "")
    assert not scope.review_errors(paths | {guide}, "", "")


def test_startup_reads_current_authorities():
    def read(name):
        return (check.ROOT / name).read_text(encoding="utf8")

    brief = check.agent_scope.project_brief(read)
    assert len(brief) == 5
    for name in ("README.md", "FEATURES.md", "PROJECT.md", "DECISIONS.md", "ROADMAP.md"):
        assert any(name in line for line in brief)
        with pytest.raises(ValueError, match=name):
            check.agent_scope.project_brief(lambda path: "" if path == name else read(path))


def test_review_guides_match_runtime_plan_limit():
    import re
    from kaiyou.agent_runtime.validation import MAX_TASKS_PER_PLAN

    for guide in ("AGENT_RUNTIME.md", "KAIYOU_SELF.md"):
        text = (check.ROOT / "kaiyou-app/docs" / guide).read_text(encoding="utf8")
        limits = re.findall(r"(\d+)(?:-task (?:creation|per-plan) limit| unfinished tasks| tasks created per plan)", text)
        assert limits and {int(value) for value in limits} == {MAX_TASKS_PER_PLAN}


def test_guide_edits_suggest_companion_docs_without_triggering_another_review():
    scope = check.agent_scope
    paths = {"docs/user/PROFILES.md"}
    assert dict(scope.related_guides(paths))["profiles"] == ["kaiyou-app/README.md"]
    assert not scope.review_errors(paths, "", "")


def test_documented_web_learning_default():
    from kaiyou.config import DEFAULTS
    state = "on" if DEFAULTS["web_learning"] else "off"
    for name in ("README.md", "docs/architecture/LEARNING_STORAGE.md"):
        text = (check.ROOT / name).read_text(encoding="utf8").lower()
        assert f"web learning starts {state} in a new profile" in text
