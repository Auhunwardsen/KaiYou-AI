"""Storage: schema migration from the old layout, corruption recovery, FTS fallback, export/import, upkeep."""
import json
import os
import sqlite3
import threading

import pytest

from kaiyou import memory_io, store as store_mod
from kaiyou.store import Store, norm_text


def _v1_database(path, with_wal=False):
    """A database exactly as the previous release wrote it (no schema_version, no confidence/norm)."""
    db = sqlite3.connect(path)
    db.executescript(store_mod.SCHEMA)
    db.execute("INSERT INTO items(kind,text,meta,importance,hits,created,last_used) "
               "VALUES('memory','User plays the cello','{\"source\":\"user\"}',4,2,100.0,200.0)")
    db.execute("INSERT INTO items(kind,text,meta,importance,hits,created,last_used) "
               "VALUES('todo','Buy new strings','{}',3,0,100.0,100.0)")
    db.execute("INSERT INTO conversations(title,created,updated,summary) VALUES('Old chat',1,2,'sum')")
    db.execute("INSERT INTO messages(conv_id,role,content,ts) VALUES(1,'user','hello there',1)")
    db.execute("INSERT INTO chunks(path,idx,text,mtime) VALUES('/notes/a.md',0,'The quarterly budget review is on Friday',5)")
    db.execute("INSERT INTO kv VALUES('profile','Plays the cello')")
    db.execute("INSERT INTO preferences VALUES('editor','Editor','vim',1.0)")
    db.commit()
    db.close()


def test_migration_from_current_schema_keeps_all_data(tmp_path):
    path = str(tmp_path / "data" / "nova.db")
    os.makedirs(os.path.dirname(path))
    _v1_database(path)
    st = Store(path)
    assert st.migrated_from == 1 and st.schema_version() == store_mod.SCHEMA_VERSION
    items = {i["text"]: i for i in st.list_items()}
    assert set(items) == {"User plays the cello", "Buy new strings"}
    assert items["User plays the cello"]["hits"] == 2 and items["User plays the cello"]["confidence"] == 1.0
    assert st.find_exact("memory", "user plays the CELLO!")                      # norm backfilled
    assert st.get_conv(1)["summary"] == "sum" and st.get_messages(1)[0]["content"] == "hello there"
    assert st.kv_get("profile") == "Plays the cello" and st.preferences() == [("editor", "Editor", "vim")]
    assert st.keyword_search_items("cello")[0]["text"] == "User plays the cello"  # FTS filled by the migration
    assert st.keyword_search_chunks("budget review")[0]["path"] == "/notes/a.md"
    assert os.path.exists(path + ".pre-migration-v1.bak")
    st.close()
    # opening again does nothing more and keeps the data
    st = Store(path)
    assert st.migrated_from is None and len(st.list_items()) == 2
    st.close()


def test_fresh_database_is_at_latest_version(tmp_path):
    st = Store(str(tmp_path / "n.db"))
    assert st.schema_version() == store_mod.SCHEMA_VERSION and st.migrated_from is None
    assert st.db.execute("PRAGMA journal_mode").fetchone()[0] == "wal"
    st.close()


def test_corrupt_file_is_kept_and_rows_are_recovered(tmp_path):
    path = str(tmp_path / "n.db")
    st = Store(path)
    for i in range(300):
        st.add_item("memory", f"Fact number {i} about topic{i % 7}")
    st.close()
    # damage a few pages in the middle of the file
    size = os.path.getsize(path)
    with open(path, "r+b") as f:
        f.seek(size // 2)
        f.write(b"\xff" * 4096)
    st = Store(path)
    assert st.recovered_from and os.path.exists(st.recovered_from)
    assert st.db.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    n = len(st.list_items("memory", limit=1000))
    assert 0 < n <= 300
    st.add_item("memory", "New fact after recovery")                    # database is usable again
    assert st.keyword_search_items("recovery")
    st.close()


def test_file_that_is_not_a_database_is_replaced_not_fatal(tmp_path):
    path = str(tmp_path / "n.db")
    with open(path, "wb") as f:
        f.write(b"this is not sqlite" * 100)
    st = Store(path)
    assert st.recovered_from and open(st.recovered_from, "rb").read(4) == b"this"
    st.add_item("memory", "works again")
    assert len(st.list_items()) == 1
    st.close()


def test_keyword_search_works_without_fts5(tmp_path, monkeypatch):
    path = str(tmp_path / "n.db")
    st = Store(path)
    st.add_item("memory", "User keeps three cats")
    st._drop_fts()
    assert not st.has_fts
    assert st.keyword_search_items("how are my cats")[0]["text"] == "User keeps three cats"  # stemmed LIKE
    st.add_item("memory", "User likes tea")  # writes still work with the triggers gone
    st.close()
    st = Store(path)  # FTS comes back on the next start and indexes the rows made while it was off
    assert st.has_fts and st.keyword_search_items("tea")
    st.close()


def test_fts_stays_in_sync_on_update_and_delete(tmp_path):
    st = Store(str(tmp_path / "n.db"))
    rid = st.add_item("memory", "User lives in Berlin")
    st.update_item(rid, text="User lives in Lisbon")
    assert not st.keyword_search_items("Berlin") and st.keyword_search_items("Lisbon")
    st.delete_item(rid)
    assert not st.keyword_search_items("Lisbon")
    st.close()


def test_concurrent_writers_and_readers(tmp_path):
    st = Store(str(tmp_path / "n.db"))
    errors = []

    def writer(n):
        try:
            for i in range(40):
                st.add_item("memory", f"writer {n} fact {i}")
                st.keyword_search_items(f"writer {n}")
        except Exception as exc:  # pragma: no cover
            errors.append(exc)
    threads = [threading.Thread(target=writer, args=(n,)) for n in range(6)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert not errors and st.counts()["memory"] == 240
    st.close()


def test_export_import_round_trip_and_idempotent(tmp_path):
    a = Store(str(tmp_path / "a.db"))
    a.add_item("memory", "User plays the cello", importance=5, meta={"source": "user"})
    a.add_item("todo", "Buy new strings")
    a.save_preference("editor", "Editor", "vim")
    a.kv_set("profile", "Plays the cello")
    path, n = memory_io.export_file(a, str(tmp_path / "out" / "mem.json"))
    assert n == 2 and json.load(open(path))["format"] == "kaiyou-memory"
    b = Store(str(tmp_path / "b.db"))
    r = memory_io.import_file(b, path)
    assert r["added"] == 2 and r["preferences"] == 1
    assert {i["text"] for i in b.list_items()} == {"User plays the cello", "Buy new strings"}
    assert b.find_exact("memory", "User plays the cello")["importance"] == 5
    assert b.kv_get("profile") == "Plays the cello"
    again = memory_io.import_file(b, path)
    assert again["added"] == 0 and again["skipped"] == 2  # no duplicates
    a.close(); b.close()


def test_import_rejects_foreign_or_hostile_files(tmp_path):
    st = Store(str(tmp_path / "a.db"))
    with pytest.raises(ValueError):
        memory_io.import_data(st, {"format": "something else"})
    r = memory_io.import_data(st, {"format": "kaiyou-memory", "version": 1,
                                   "items": [{"kind": "evil", "text": "x"}, {"kind": "memory", "text": ""},
                                             "junk", {"kind": "memory", "text": "ok fact", "importance": "9999",
                                                      "created": "nan"}]})
    assert r["added"] == 1 and st.list_items()[0]["importance"] == 5
    st.close()


def test_import_rejects_malformed_collections_without_writing(tmp_path):
    st = Store(str(tmp_path / "n.db"))
    data = {"format": "kaiyou-memory", "version": 1, "items": [{"kind": "memory", "text": "new fact"}],
            "preferences": 123}
    with pytest.raises(ValueError, match="list of preferences"):
        memory_io.import_data(st, data)
    assert not st.list_items()
    st.close()


def test_import_rolls_back_on_a_write_failure(tmp_path):
    st = Store(str(tmp_path / "n.db"))
    st.add_item("memory", "existing fact")
    st.execute("CREATE TRIGGER reject_import BEFORE INSERT ON preferences BEGIN "
               "SELECT RAISE(ABORT, 'test write failure'); END")
    data = {"format": "kaiyou-memory", "version": 1, "items": [{"kind": "memory", "text": "new fact"}],
            "preferences": [{"key": "editor", "value": "vim"}]}
    with pytest.raises(sqlite3.IntegrityError, match="test write failure"):
        memory_io.import_data(st, data)
    assert [row["text"] for row in st.list_items()] == ["existing fact"]
    st.execute("DROP TRIGGER reject_import")
    assert memory_io.import_data(st, data)["added"] == 1
    st.close()


def test_maintain_caps_examples_and_compacts(tmp_path):
    st = Store(str(tmp_path / "a.db"))
    for i in range(Store.MAX_EXAMPLES + 20):
        st.add_item("example", f"example {i}")
    st.add_item("memory", "keep me")
    r = st.maintain()
    assert r["trimmed"] == 20 and st.counts()["example"] == Store.MAX_EXAMPLES and st.counts()["memory"] == 1
    st.close()


def test_size_cap_drops_oldest_reference_sources_only(tmp_path):
    st = Store(str(tmp_path / "a.db"))
    st.add_item("memory", "keep me")
    st.replace_file_chunks("/a/old.md", 1.0, ["x" * 900] * 400)
    st.replace_file_chunks("/a/new.md", 2.0, ["y" * 900] * 400)
    cap_mb = st.db_size() / 1048576 - 0.1
    r = st.maintain(max_mb=cap_mb)
    assert r["sources"] >= 1
    assert "/a/old.md" not in [p for p, _, _ in st.knowledge_sources()]
    assert st.counts()["memory"] == 1
    st.close()


def test_norm_text():
    assert norm_text("  User LIKES  tea!! ") == norm_text("user likes tea")


def test_tagged_vector_search_matches_untagged_filtering(tmp_path):
    st = Store(str(tmp_path / "a.db"))
    vecs = {"memory": [1, 0, 0, 0], "idea": [0.9, 0.1, 0, 0], "example": [0.95, 0, 0.1, 0]}
    ids = {k: st.add_item(k, f"{k} text", embedding=v) for k, v in vecs.items()}
    q = [1, 0, 0, 0]
    assert [i["id"] for i in st.search_items(q, kinds=["idea"], k=5)] == [ids["idea"]]
    got = {i["id"] for i in st.search_items(q, kinds=["idea", "memory"], k=5)}
    assert got == {ids["idea"], ids["memory"]}
    st.delete_item(ids["idea"])
    assert not st.search_items(q, kinds=["idea"], k=5)
    st.add_item("idea", "new idea", embedding=[1, 0, 0, 0])
    assert len(st.search_items(q, kinds=["idea"], k=5)) == 1
    st.close()


def test_embedding_identity_records_model_and_dim(tmp_path):
    st = Store(str(tmp_path / "n.db"))
    assert st.embedding_identity() == {} and st.embedding_dim() == 0
    assert st.embedding_is_current("nomic-embed-text") is False   # nothing recorded yet
    st.set_embedding_identity("nomic-embed-text", 768)
    ident = st.embedding_identity()
    assert ident["model"] == "nomic-embed-text" and ident["dim"] == 768
    assert st.embedding_is_current("nomic-embed-text") is True
    assert st.embedding_is_current("mxbai-embed-large") is False  # another model
    st.close()
    st = Store(str(tmp_path / "n.db"))                             # survives a reopen
    assert st.embedding_identity()["model"] == "nomic-embed-text"
    st.close()


def test_embedding_dim_is_measured_from_a_stored_vector(tmp_path):
    st = Store(str(tmp_path / "n.db"))
    st.add_item("memory", "User plays the cello", embedding=store_mod.normalize([0.5, 0.5, 0.5, 0.5]))
    assert st.embedding_dim() == 4
    st.set_embedding_identity("nomic-embed-text")                 # dim measured, not passed
    assert st.embedding_identity()["dim"] == 4
    assert st.embedding_is_current("nomic-embed-text") is True
    st.close()


def test_a_model_that_changed_size_is_not_current(tmp_path):
    st = Store(str(tmp_path / "n.db"))
    st.add_item("memory", "User plays the cello", embedding=store_mod.normalize([0.5, 0.5, 0.5, 0.5]))
    st.set_embedding_identity("nomic-embed-text", 768)            # said 768, vectors are 4 wide
    assert st.embedding_is_current("nomic-embed-text") is False
    st.close()
