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
