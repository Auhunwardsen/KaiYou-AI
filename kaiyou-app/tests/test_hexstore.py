"""HexStore: one verified, versioned, shared knowledge file. Headless, no models, no network."""
import os

import pytest

from kaiyou import hexstore


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("KAIYOU_HOME", str(tmp_path))
    hexstore.forget_cache()
    yield tmp_path
    hexstore.forget_cache()


def _store(tmp_path, name="k.khs", **kw):
    return hexstore.HexStore(os.path.join(str(tmp_path), name), **kw)


def test_put_get_and_revisions(tmp_path):
    s = _store(tmp_path)
    assert s.rev == 0 and s.stats()["records"] == 0
    assert s.put("a", "one", tags=["greet"], author="agent-1") == 1
    assert s.put("b", "two", author="agent-2") == 2
    assert s.put("a", "one", author="agent-1") == 2          # unchanged content: no new revision
    assert s.get("a") == b"one" and s.get("b") == b"two" and s.get("nope") is None
    assert s.keys() == ["a", "b"]
    log = s.log()
    assert [h["rev"] for h in log] == [1, 2]
    assert log[0]["author"] == "agent-1" and log[0]["added"] == 1 and log[0]["records"] == 1
    assert log[0]["bytes"] > 0 and len(log[0]["sha"]) == 64


def test_reload_reads_the_same_records(tmp_path):
    s = _store(tmp_path)
    s.put("a", "one")
    s.put("b", "two")
    again = _store(tmp_path)
    assert again.rev == 2 and again.keys() == ["a", "b"] and again.get("b") == b"two"


@pytest.mark.parametrize(
    "read,added,removed",
    [
        pytest.param(lambda s: s.get("b"), b"new", None, id="get"),
        pytest.param(lambda s: s.keys(), ["a", "b"], ["a"], id="keys"),
        pytest.param(
            lambda s: [(key, info["tags"]) for key, _value, info in s.records_with_meta()],
            [("a", []), ("b", ["fresh"])], [("a", [])], id="records",
        ),
        pytest.param(lambda s: [row["key"] for row in s.search("fresh")], ["b"], [], id="search"),
        pytest.param(lambda s: (s.stats()["rev"], s.stats()["records"]), (2, 2), (3, 1), id="stats"),
        pytest.param(lambda s: [row["rev"] for row in s.log()], [1, 2], [1, 2, 3], id="log"),
    ],
)
def test_each_cached_read_observes_another_handles_commit(tmp_path, read, added, removed):
    writer = _store(tmp_path)
    writer.put("a", "one")
    reader = _store(tmp_path)

    writer.put("b", "new", tags=["fresh"])
    assert read(reader) == added
    writer.remove("b")
    assert read(reader) == removed


def test_unchanged_file_uses_cached_records_after_load_and_write(tmp_path, monkeypatch):
    writer = _store(tmp_path)
    writer.put("a", "one")
    reader = _store(tmp_path)
    real_unpack = hexstore._unpack
    unpacked = []

    def count_unpack(blob):
        unpacked.append(blob)
        return real_unpack(blob)

    monkeypatch.setattr(hexstore, "_unpack", count_unpack)
    assert reader.get("a") == writer.get("a") == b"one"
    assert unpacked == []

    writer.put("b", "two")
    assert len(unpacked) == 1  # writes always reload before committing
    assert reader.get("b") == b"two"
    assert reader.keys() == ["a", "b"]
    assert reader.stats()["rev"] == 2
    assert len(unpacked) == 2


def test_read_signature_identifies_the_open_file_when_path_is_replaced(tmp_path, monkeypatch):
    reader = _store(tmp_path)
    writer = _store(tmp_path)
    writer.put("a", "first")
    replacement = tmp_path / "replacement.khs"
    replacement.write_bytes(hexstore._pack([("a", b"other")], writer.meta, writer.rev))
    stamp = os.stat(writer.path)
    os.utime(replacement, ns=(stamp.st_atime_ns, stamp.st_mtime_ns))
    assert replacement.stat().st_size == stamp.st_size

    unpack = hexstore._unpack
    replaced = False

    def replace_after_read(blob):
        nonlocal replaced
        snapshot = unpack(blob)
        if not replaced:
            os.replace(replacement, writer.path)
            replaced = True
        return snapshot

    monkeypatch.setattr(hexstore, "_unpack", replace_after_read)
    assert reader.get("a") == b"first"
    assert reader.get("a") == b"other"


def test_cached_read_retries_when_a_changed_file_is_temporarily_unreadable(tmp_path, monkeypatch):
    import builtins

    writer = _store(tmp_path)
    writer.put("a", "one")
    reader = _store(tmp_path)
    writer.put("b", "two")
    real_open = builtins.open

    def locked(path, *args, **kwargs):
        if str(path) == reader.path:
            raise PermissionError("in use")
        return real_open(path, *args, **kwargs)

    with monkeypatch.context() as restricted:
        restricted.setattr(builtins, "open", locked)
        assert reader.get("b") is None
        assert "could not read" in reader.load_note

    assert reader.get("b") == b"two"
    assert reader.load_note == ""


def test_cached_read_distinguishes_disappearance_and_recreation(tmp_path):
    writer = _store(tmp_path)
    writer.put("a", "one")
    reader = _store(tmp_path)

    os.unlink(writer.path)
    assert reader.keys() == []
    writer.put("b", "two")
    assert reader.keys() == ["b"]


def test_verify_detects_damage_and_never_crashes(tmp_path):
    s = _store(tmp_path)
    s.put("a", "one")
    ok, msg = s.verify()
    assert ok and "revision 1" in msg
    with open(s.path, "rb") as f:
        blob = bytearray(f.read())
    blob[-40] ^= 0xFF                                        # flip one byte of the record table
    with open(s.path, "wb") as f:
        f.write(bytes(blob))
    damaged = _store(tmp_path)
    assert damaged.rev == 0 and damaged.records == {}        # reads as empty, never an error
    assert damaged.load_note and "not valid" in damaged.load_note
    assert damaged.verify()[0] is False
    assert damaged.put("c", "three") == 1                    # and can be written again


def test_missing_file_is_an_empty_store(tmp_path):
    s = _store(tmp_path, "nothing.khs")
    assert s.stats()["rev"] == 0 and s.verify() == (True, "the store is empty (no file yet)")
    assert s.search("anything") == [] and s.log() == []


def test_budget_and_record_limit_are_refused_not_written(tmp_path):
    s = _store(tmp_path, budget_bytes=4000)
    s.put("a", "x" * 100)
    with pytest.raises(hexstore.StoreError):
        s.put("b", "y" * 40000)
    assert s.keys() == ["a"] and s.rev == 1                  # the refused write changed nothing
    small = _store(tmp_path, "few.khs", max_records=1)
    small.put("a", "1")
    with pytest.raises(hexstore.StoreError):
        small.put("b", "2")
    assert small.keys() == ["a"]


def test_bad_keys_and_values_are_refused(tmp_path):
    s = _store(tmp_path)
    with pytest.raises(hexstore.StoreError):
        s.put("", "v")
    with pytest.raises(hexstore.StoreError):
        s.put("k", b"z" * (hexstore.MAX_VALUE + 1))
    assert s.rev == 0


def test_search_matches_words_tags_and_key(tmp_path):
    s = _store(tmp_path)
    s.put("drums", "kick and snare pattern", tags=["music"])
    s.put("mix", "sidechain the bass to the kick", tags=["music"])
    assert [r["key"] for r in s.search("sidechain kick")][0] == "mix"
    assert s.search("music")                                     # a tag matches too
    assert s.search("nothing-like-this") == []
    assert s.search("") == []
    assert len(s.search("music", limit=1)) == 1


def test_remove_and_restore_from_an_exported_copy(tmp_path):
    s = _store(tmp_path)
    s.put("a", "one", tags=["t"], author="agent-1")
    s.put("b", "two", author="agent-2")
    copy = s.export(os.path.join(str(tmp_path), "backup.khs"))
    assert os.path.exists(copy)
    s.put("a", "changed", author="agent-1")
    s.remove("b", author="agent-2")
    s.put("c", "temporary")
    assert s.keys() == ["a", "c"] and s.get("a") == b"changed"
    assert s.restore(copy, author="owner") == 6
    assert s.keys() == ["a", "b"] and s.get("a") == b"one"
    assert s.search("t")[0]["tags"] == ["t"]
    last = s.log()[-1]
    assert (last["added"], last["removed"]) == (1, 1)
    assert s.restore(copy) == 6                               # already that: no new revision
    assert s.verify()[0] is True
    with pytest.raises(hexstore.StoreError):
        s.restore(os.path.join(str(tmp_path), "missing.khs"))


def test_restore_reapplies_metadata_to_unchanged_values(tmp_path):
    s = _store(tmp_path)
    s.put("a", "one", tags=["original"], author="agent", note="source")
    copy = s.export(tmp_path / "backup.khs")
    original = s.records_with_meta()
    s.put("a", "different")
    s.put("a", "one", tags=["updated"])

    assert s.restore(copy, author="owner") == 4
    assert s.records_with_meta() == original
    assert [entry["rev"] for entry in s.log()] == [1, 2, 3, 4]
    last = s.log()[-1]
    assert (last["author"], last["added"], last["removed"]) == ("owner", 0, 0)
    assert s.restore(copy) == 4


def test_shared_store_is_one_per_profile(home):
    a = hexstore.shared_store()
    b = hexstore.shared_store()
    assert a is b
    assert os.path.dirname(a.path) == os.path.join(str(home), "data")
    assert a.put("k", "v") >= 1
    hexstore.forget_cache()
    assert hexstore.shared_store().get("k") == b"v"


def test_binary_values_round_trip(tmp_path):
    s = _store(tmp_path)
    blob = bytes(range(256)) * 4
    s.put("bin", blob)
    assert _store(tmp_path).get("bin") == blob
    assert isinstance(s.get("bin"), bytes)


def test_lock_file_is_cleaned_up(tmp_path):
    s = _store(tmp_path)
    s.put("a", "one")
    assert not os.path.exists(s.path + ".lock")


def test_a_stale_lock_is_broken_not_waited_out(tmp_path):
    s = _store(tmp_path)
    s.put("a", "one")
    stale = s.path + ".lock"
    with open(stale, "w") as f:
        f.write("")                                          # a lock left behind by a dead process
    os.utime(stale, (0, 0))                                  # old enough to be broken
    assert s.put("b", "two") == 2
    assert not os.path.exists(stale)


def test_a_store_that_cannot_be_read_right_now_is_not_replaced(tmp_path, monkeypatch):
    import builtins
    import pytest
    store = _store(tmp_path)
    store.put("a", "one")
    real = builtins.open

    def locked(path, *args, **kwargs):
        if str(path) == store.path:
            raise PermissionError("in use")
        return real(path, *args, **kwargs)
    monkeypatch.setattr(builtins, "open", locked)
    with pytest.raises(hexstore.StoreError):
        store.put("b", "two")
    monkeypatch.setattr(builtins, "open", real)
    store.put("b", "two")
    assert store.keys() == ["a", "b"] and not store.load_note


def test_a_damaged_store_is_kept_for_rescue(tmp_path):
    import os
    store = _store(tmp_path)
    store.put("a", "one")
    with open(store.path, "ab") as f:
        f.write(b"x")
    store.put("b", "two")
    assert [n for n in os.listdir(tmp_path) if ".damaged-" in n]


def test_logs_keep_only_the_newest(tmp_path, monkeypatch):
    monkeypatch.setitem(hexstore.LOG_LIMITS, "chain:", 3)
    store = _store(tmp_path)
    store.put("recipe:keep", "x")
    for i in range(6):
        store.put(f"chain:{i}", str(i))
    assert store.keys() == ["chain:3", "chain:4", "chain:5", "recipe:keep"]
