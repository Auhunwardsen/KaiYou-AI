"""SQLite storage + a small in-memory vector index.

* One connection (WAL) shared by all threads behind a lock. WAL mode, a busy timeout, and an
  integrity check at start: a damaged file is kept as `nova.db.corrupt-<time>` and the rows that can still
  be read are copied into a fresh database (indexes are rebuilt from the rows).
* A `schema_version` table plus forward migrations (`MIGRATIONS`); a copy of the old file is kept before the
  first migration of an existing database. Nothing is ever dropped by a migration.
* Keyword search uses SQLite FTS5 (stemmed, ranked) when this Python has it, else a LIKE scan, so retrieval
  still works when the embedding model is missing.
* Embeddings are stored as L2-normalised float32 bytes, so cosine == dot product.
* Each vector table gets a lazily-loaded index (numpy if available, else pure Python),
  kept in sync incrementally on add/update/delete. Nothing is loaded until the first
  search, so idle memory stays low.
"""
import json
import logging
import math
import os
import re
import sqlite3
import threading
import time
import unicodedata
from array import array

try:  # optional speed-up
    import numpy as _np
except Exception:  # pragma: no cover - exercised on machines without numpy
    _np = None

log = logging.getLogger("kaiyou")

KINDS = ("memory", "idea", "note", "todo", "example", "correction")
USER_KINDS = ("memory", "idea", "note", "todo")

SCHEMA_VERSION = 2
# Baseline (version 1) tables. Later changes are forward migrations in MIGRATIONS, never edits to this text.
SCHEMA = """
CREATE TABLE IF NOT EXISTS conversations(
    id INTEGER PRIMARY KEY, title TEXT, created REAL, updated REAL, summary TEXT DEFAULT '');
CREATE TABLE IF NOT EXISTS messages(
    id INTEGER PRIMARY KEY, conv_id INTEGER, role TEXT, content TEXT, ts REAL,
    rating INTEGER DEFAULT 0, note TEXT DEFAULT '');
CREATE INDEX IF NOT EXISTS ix_messages_conv ON messages(conv_id, id);
CREATE TABLE IF NOT EXISTS items(
    id INTEGER PRIMARY KEY, kind TEXT, text TEXT, meta TEXT DEFAULT '{}', done INTEGER DEFAULT 0,
    importance INTEGER DEFAULT 3, hits INTEGER DEFAULT 0, created REAL, last_used REAL,
    embedding BLOB);
CREATE INDEX IF NOT EXISTS ix_items_kind ON items(kind);
CREATE TABLE IF NOT EXISTS chunks(
    id INTEGER PRIMARY KEY, path TEXT, idx INTEGER, text TEXT, mtime REAL, embedding BLOB);
CREATE INDEX IF NOT EXISTS ix_chunks_path ON chunks(path);
CREATE TABLE IF NOT EXISTS chat_sources(
    conv_id INTEGER NOT NULL, path TEXT NOT NULL, PRIMARY KEY(conv_id,path));
CREATE TABLE IF NOT EXISTS kv(key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS preferences(
    key TEXT PRIMARY KEY, label TEXT NOT NULL, value TEXT NOT NULL, updated REAL NOT NULL);
CREATE TABLE IF NOT EXISTS study(
    path TEXT PRIMARY KEY, digest TEXT NOT NULL, outline TEXT NOT NULL,
    progress TEXT NOT NULL DEFAULT '{}', opened REAL NOT NULL, shared TEXT, watching INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS alerts(
    id INTEGER PRIMARY KEY, text TEXT, source TEXT, created REAL, dismissed INTEGER DEFAULT 0);
"""

_STOP = set("""a an the and or but if then than to of in on at for with from by is are was were be been
being do does did have has had i me my you your it its this that these those what which who how why
when where can could would should will just about into not no yes so as up out get got please tell""".split())


# ---------------------------------------------------------------- text helpers
_WORD = re.compile(r"[a-z0-9][a-z0-9_.+#-]*")


def stem(word):
    """Very small stemmer (plural / -ing / -ed) so "cats" matches "cat". Stable and dependency free."""
    w = word
    if len(w) > 4 and w.endswith("ies"):
        return w[:-3] + "y"
    for suffix in ("ing", "ed", "es", "s"):
        if len(w) > len(suffix) + 2 and w.endswith(suffix):
            return w[: -len(suffix)]
    return w


def tokens(text):
    """Lower-case content words of a text, stemmed (stop words and one/two letter words removed)."""
    return [stem(w.strip(".+#-_")) or w for w in _WORD.findall((text or "").lower())
            if len(w) > 2 and w not in _STOP]


def norm_text(text):
    """Canonical form for exact duplicate detection: case, accents, punctuation and spacing do not matter."""
    t = unicodedata.normalize("NFKC", text or "").casefold()
    return " ".join(re.findall(r"\w+", t))


def jaccard(a, b):
    a, b = set(a), set(b)
    return len(a & b) / len(a | b) if a and b else 0.0


# ---------------------------------------------------------------- vectors
def normalize(vec) -> bytes:
    """float list -> L2-normalised float32 bytes."""
    n = math.sqrt(sum(x * x for x in vec)) or 1.0
    return array("f", (x / n for x in vec)).tobytes()


def _dot(a, b) -> float:
    return sum(x * y for x, y in zip(a, b))


class VecIndex:
    """All embeddings of one table, plus a tag per row (kind for items, path for chunks).

    With numpy every tag gets a small integer code kept in a parallel int32 array, so a tagged search is one
    matrix product plus one vectorised mask (no Python loop over the rows). The codes are appended as rows are
    added and compacted together with the matrix when rows are removed.
    """

    def __init__(self, store, table, tag_col):
        self.store, self.table, self.tag_col = store, table, tag_col
        self.lock = threading.Lock()
        self.loaded = False
        self.dim = None
        self.ids, self.tags, self.rows = [], [], []  # rows: array('f') (pure python)
        self.mat = None                              # numpy matrix (when numpy present)
        self.codes = None                            # numpy int32 tag code per matrix row
        self.code_of = {}                            # tag -> int code
        self.pending = []                            # (id, tag, bytes) not yet in mat
        self.idset = set()                           # every id in ids + pending

    def reset(self):
        with self.lock:
            self.loaded, self.dim = False, None
            self.ids, self.tags, self.rows, self.mat, self.pending = [], [], [], None, []
            self.codes, self.code_of = None, {}
            self.idset = set()

    def _load(self):
        cur = self.store.query(
            f"SELECT id, {self.tag_col}, embedding FROM {self.table} WHERE embedding IS NOT NULL")
        self.ids, self.tags, self.rows, self.mat, self.pending = [], [], [], None, []
        self.codes, self.code_of = None, {}
        self.idset, self.dim = set(), None
        for rid, tag, blob in cur:
            self._append(rid, tag, blob)
        self.loaded = True

    def _append(self, rid, tag, blob):
        d = len(blob) // 4
        if self.dim is None:
            self.dim = d
        if d != self.dim:
            return  # stale vector from another embed model; re-embedded later
        self.idset.add(rid)
        if _np is not None:
            self.pending.append((rid, tag, blob))
        else:
            self.ids.append(rid)
            self.tags.append(tag)
            self.rows.append(array("f", blob))

    def _code(self, tag):
        code = self.code_of.get(tag)
        if code is None:
            code = self.code_of[tag] = len(self.code_of)
        return code

    def _flush(self):
        if _np is None or not self.pending:
            return
        new = _np.frombuffer(b"".join(p[2] for p in self.pending), dtype=_np.float32).reshape(-1, self.dim)
        new_codes = _np.fromiter((self._code(p[1]) for p in self.pending), dtype=_np.int32,
                                 count=len(self.pending))
        self.mat = new if self.mat is None else _np.vstack([self.mat, new])
        self.codes = new_codes if self.codes is None else _np.concatenate([self.codes, new_codes])
        self.ids.extend(p[0] for p in self.pending)
        self.tags.extend(p[1] for p in self.pending)
        self.pending = []

    def add(self, rid, tag, blob):
        with self.lock:
            if self.loaded:
                self._remove({rid})
                self._append(rid, tag, blob)

    def remove(self, rids):
        with self.lock:
            if self.loaded:
                self._remove(set(rids))

    def _remove(self, rids):
        rids = rids & self.idset
        if not rids:
            return
        self.idset -= rids
        self.pending = [p for p in self.pending if p[0] not in rids]
        if not any(r in rids for r in self.ids):
            return
        keep = [i for i, r in enumerate(self.ids) if r not in rids]
        self.ids = [self.ids[i] for i in keep]
        self.tags = [self.tags[i] for i in keep]
        if _np is not None and self.mat is not None:
            self.mat = self.mat[keep] if keep else None
            self.codes = self.codes[keep] if keep else None
        else:
            self.rows = [self.rows[i] for i in keep]

    def search(self, qblob, limit, tags=None):
        """Return [(id, cosine)] best first, optionally only rows whose tag is in `tags`."""
        with self.lock:
            if not self.loaded:
                self._load()
            self._flush()
            if not self.ids or self.dim != len(qblob) // 4:
                return []
            if _np is not None:
                q = _np.frombuffer(qblob, dtype=_np.float32)
                sims = self.mat @ q
                if tags is not None:
                    wanted = [self.code_of[t] for t in tags if t in self.code_of]
                    if not wanted:
                        return []
                    if len(wanted) == 1:
                        mask = self.codes == wanted[0]
                    else:
                        mask = _np.isin(self.codes, wanted)
                    sims = _np.where(mask, sims, -2.0)
                n = min(limit, len(sims))
                top = _np.argpartition(-sims, n - 1)[:n]
                top = top[_np.argsort(-sims[top])]
                return [(self.ids[i], float(sims[i])) for i in top if sims[i] > -1.5]
            q = array("f", qblob)
            scored = [(self.ids[i], _dot(q, r)) for i, r in enumerate(self.rows)
                      if tags is None or self.tags[i] in tags]
            scored.sort(key=lambda x: -x[1])
            return scored[:limit]


# ---------------------------------------------------------------- store
TRUST_LEVELS = ("you", "file", "learned", "web")  # strongest first
WEB_MARK = "UNTRUSTED WEB REFERENCE"


def trust_level(entry):
    """How far to trust a retrieved item or file chunk: you, file, learned or web.

    Derived only from stored data: an item's meta source, a chunk's path (web inbox folder) and its web marker.
    """
    if "path" in entry:  # file chunk
        path = str(entry.get("path") or "").replace("\\", "/").lower()
        if str(entry.get("text") or "").startswith(WEB_MARK) or "/inbox/web/" in path:
            return "web"
        return "file"
    meta = entry.get("meta") or {}
    source = str(meta.get("source") or "").lower()
    if source == "web" or meta.get("web"):
        return "web"
    if source in ("decompile", "file", "absorb"):
        return "file"
    if source == "user" and not meta.get("auto"):
        return "you"
    return "learned"  # unknown origin, for example a saved answer: never presented as the user's own words


def trust_rank(entry):
    return TRUST_LEVELS.index(trust_level(entry))


def _migrate_v2(db):
    """Version 2: confidence + normalised text on items (fading, exact duplicate detection, corrections)."""
    cols = {r[1] for r in db.execute("PRAGMA table_info(items)")}
    if "confidence" not in cols:
        db.execute("ALTER TABLE items ADD COLUMN confidence REAL NOT NULL DEFAULT 1.0")
    if "norm" not in cols:
        db.execute("ALTER TABLE items ADD COLUMN norm TEXT")
    for rid, text in db.execute("SELECT id, text FROM items").fetchall():
        db.execute("UPDATE items SET norm=? WHERE id=?", (norm_text(text), rid))
    db.execute("CREATE INDEX IF NOT EXISTS ix_items_norm ON items(kind, norm)")
    # "what still needs a vector" lookups no longer scan the whole table
    db.execute("CREATE INDEX IF NOT EXISTS ix_items_noembed ON items(id) WHERE embedding IS NULL")
    db.execute("CREATE INDEX IF NOT EXISTS ix_chunks_noembed ON chunks(id) WHERE embedding IS NULL")


MIGRATIONS = {2: _migrate_v2}


class Store:
    def __init__(self, db_path):
        os.makedirs(os.path.dirname(db_path), exist_ok=True)
        self.path = db_path
        self.lock = threading.RLock()
        self.recovered_from = None   # path of the damaged copy if the file had to be rebuilt this start
        self.migrated_from = None    # schema version found on disk when migrations ran this start
        self.has_fts = False
        self.db = self._connect()
        if not self._healthy():
            self._recover()
        self._migrate()
        self._ensure_fts()
        self.item_index = VecIndex(self, "items", "kind")
        self.chunk_index = VecIndex(self, "chunks", "path")

    # -- open / check / recover ---------------------------------------
    def _connect(self):
        db = sqlite3.connect(self.path, check_same_thread=False, isolation_level=None, timeout=10)
        try:
            db.execute("PRAGMA busy_timeout=10000")
            db.execute("PRAGMA foreign_keys=ON")
            db.execute("PRAGMA journal_mode=WAL")
            db.execute("PRAGMA synchronous=NORMAL")
            db.execute("PRAGMA cache_size=-4000")  # ~4 MB page cache, keeps RAM low
        except sqlite3.DatabaseError:
            pass  # a file that is not a database is caught by _healthy()
        return db

    def _healthy(self):
        """PRAGMA integrity_check (quick_check for very large files, where the full check takes minutes)."""
        try:
            big = os.path.getsize(self.path) > 512 * 1024 * 1024
            rows = self.db.execute("PRAGMA quick_check" if big else "PRAGMA integrity_check").fetchall()
            return len(rows) == 1 and rows[0][0] == "ok"
        except sqlite3.DatabaseError as exc:
            log.warning("database check failed: %s", exc)
            return False

    def _recover(self):
        """Keep the damaged file, start a fresh database and copy back every row that can still be read."""
        stamp = time.strftime("%Y%m%d-%H%M%S")
        bad = f"{self.path}.corrupt-{stamp}"
        try:
            self.db.close()
        except sqlite3.Error:
            pass
        for suffix in ("-wal", "-shm"):
            if os.path.exists(self.path + suffix):
                try:
                    os.replace(self.path + suffix, bad + suffix)
                except OSError:
                    pass
        os.replace(self.path, bad)
        self.recovered_from = bad
        self.db = self._connect()
        self.db.executescript(SCHEMA)
        self._add_study_columns()
        copied = 0
        try:
            old = sqlite3.connect(f"file:{bad}?mode=ro", uri=True)
        except sqlite3.Error:
            old = None
        if old is not None:
            for table in ("conversations", "messages", "items", "chunks", "kv", "preferences", "study", "alerts"):
                copied += self._salvage_table(old, table)
            old.close()
        log.warning("database was damaged; kept %s and recovered %d rows", bad, copied)

    def _salvage_table(self, old, table):
        try:
            have = [r[1] for r in old.execute(f"PRAGMA table_info({table})")]
            want = [r[1] for r in self.db.execute(f"PRAGMA table_info({table})")]
            cols = [c for c in want if c in have]
            if not cols:
                return 0
            marks = ",".join("?" * len(cols))
            sql = f"INSERT OR IGNORE INTO {table}({','.join(cols)}) VALUES({marks})"
            n = 0
            cur = old.execute(f"SELECT {','.join(cols)} FROM {table}")
            self.db.execute("BEGIN")
            try:
                while True:
                    try:
                        row = cur.fetchone()
                    except sqlite3.DatabaseError:
                        break  # the rest of this table is unreadable
                    if row is None:
                        break
                    try:
                        self.db.execute(sql, row)
                        n += 1
                    except sqlite3.Error:
                        continue
            finally:
                self.db.execute("COMMIT")
            return n
        except sqlite3.Error as exc:
            log.warning("could not salvage table %s: %s", table, exc)
            return 0

    # -- schema versions ------------------------------------------------
    def _add_study_columns(self):
        study_columns = {r[1] for r in self.db.execute("PRAGMA table_info(study)")}
        if "shared" not in study_columns:
            self.db.execute("ALTER TABLE study ADD COLUMN shared TEXT")
        if "watching" not in study_columns:
            self.db.execute("ALTER TABLE study ADD COLUMN watching INTEGER NOT NULL DEFAULT 0")

    def schema_version(self):
        try:
            rows = self.db.execute("SELECT MAX(version) FROM schema_version").fetchall()
        except sqlite3.Error:
            return 0
        return int(rows[0][0] or 0)

    def _migrate(self):
        existing = bool(self.db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='items'").fetchall())
        self.db.execute("CREATE TABLE IF NOT EXISTS schema_version(version INTEGER NOT NULL, applied REAL NOT NULL)")
        current = self.schema_version()
        if current == 0 and existing:
            current = 1  # a database made before version tracking: exactly the version-1 layout
        if current >= SCHEMA_VERSION and existing:
            self.db.executescript(SCHEMA)  # idempotent; recreates any table that went missing
            self._add_study_columns()
            return
        if existing and current < SCHEMA_VERSION:
            self._backup_before_migration(current)
            self.migrated_from = current
        self.db.executescript(SCHEMA)
        self._add_study_columns()
        for version in range(max(current, 1) + 1, SCHEMA_VERSION + 1):
            self.db.execute("BEGIN IMMEDIATE")
            try:
                MIGRATIONS[version](self.db)
                self.db.execute("INSERT INTO schema_version(version, applied) VALUES(?,?)", (version, time.time()))
                self.db.execute("COMMIT")
            except Exception:
                self.db.execute("ROLLBACK")
                raise
        if self.schema_version() < SCHEMA_VERSION:
            self.db.execute("INSERT INTO schema_version(version, applied) VALUES(?,?)",
                            (SCHEMA_VERSION, time.time()))

    def _backup_before_migration(self, version):
        """Copy the database with SQLite's online backup before changing its layout (kept: the newest one)."""
        target = f"{self.path}.pre-migration-v{version}.bak"
        try:
            dest = sqlite3.connect(target)
            try:
                self.db.backup(dest)
            finally:
                dest.close()
        except (sqlite3.Error, OSError) as exc:
            log.warning("could not back up before migration: %s", exc)

    # -- full text index -----------------------------------------------
    def _ensure_fts(self):
        """FTS5 mirrors of items.text and chunks.text, kept in sync by triggers. Optional: without FTS5 in this
        Python, keyword search falls back to LIKE and the triggers are removed so writes never fail."""
        try:
            have = {r[0] for r in self.db.execute("SELECT name FROM sqlite_master WHERE name IN ('items_fts','chunks_fts')")}
            if have == {"items_fts", "chunks_fts"}:
                self.db.execute("SELECT count(*) FROM items_fts WHERE items_fts MATCH 'x'").fetchall()
                self.has_fts = True
                return
            for table in ("items", "chunks"):
                self._create_fts(table)
            self.has_fts = True
        except sqlite3.Error as exc:
            log.info("FTS5 unavailable (%s); keyword search uses LIKE", exc)
            self._drop_fts()

    def _create_fts(self, table):
        fts = table + "_fts"
        self.db.execute("BEGIN IMMEDIATE")
        try:
            self.db.execute(f"DROP TABLE IF EXISTS {fts}")
            self.db.execute(f"CREATE VIRTUAL TABLE {fts} USING fts5(text, content='{table}', content_rowid='id', "
                            "tokenize='porter unicode61')")
            for trig in ("ai", "ad", "au"):
                self.db.execute(f"DROP TRIGGER IF EXISTS {table}_{trig}")
            self.db.execute(f"CREATE TRIGGER {table}_ai AFTER INSERT ON {table} BEGIN "
                            f"INSERT INTO {fts}(rowid,text) VALUES(new.id,new.text); END")
            self.db.execute(f"CREATE TRIGGER {table}_ad AFTER DELETE ON {table} BEGIN "
                            f"INSERT INTO {fts}({fts},rowid,text) VALUES('delete',old.id,old.text); END")
            self.db.execute(f"CREATE TRIGGER {table}_au AFTER UPDATE OF text ON {table} BEGIN "
                            f"INSERT INTO {fts}({fts},rowid,text) VALUES('delete',old.id,old.text); "
                            f"INSERT INTO {fts}(rowid,text) VALUES(new.id,new.text); END")
            self.db.execute(f"INSERT INTO {fts}({fts}) VALUES('rebuild')")
            self.db.execute("COMMIT")
        except Exception:
            self.db.execute("ROLLBACK")
            raise

    def _drop_fts(self):
        self.has_fts = False
        for table in ("items", "chunks"):
            for trig in ("ai", "ad", "au"):
                try:
                    self.db.execute(f"DROP TRIGGER IF EXISTS {table}_{trig}")
                except sqlite3.Error:
                    pass
            try:
                self.db.execute(f"DROP TABLE IF EXISTS {table}_fts")
            except sqlite3.Error:
                pass

    def rebuild_indexes(self):
        """Rebuild every derived index from the source rows (used after recovery and by /memory repair)."""
        with self.lock:
            if self.has_fts:
                try:
                    for table in ("items", "chunks"):
                        self.db.execute(f"INSERT INTO {table}_fts({table}_fts) VALUES('rebuild')")
                except sqlite3.Error:
                    self._drop_fts()
                    self._ensure_fts()
            self.db.execute("REINDEX")
            for row in self.db.execute("SELECT id, text FROM items WHERE norm IS NULL").fetchall():
                self.db.execute("UPDATE items SET norm=? WHERE id=?", (norm_text(row[1]), row[0]))
        self.item_index.reset()
        self.chunk_index.reset()

    # -- low level ----------------------------------------------------
    def query(self, sql, args=()):
        with self.lock:
            return self.db.execute(sql, args).fetchall()

    def execute(self, sql, args=()):
        with self.lock:
            cur = self.db.execute(sql, args)
            return cur.lastrowid, cur.rowcount

    def close(self):
        with self.lock:
            try:
                self.db.execute("PRAGMA wal_checkpoint(TRUNCATE)")
            except sqlite3.Error:
                pass
            self.db.close()

    # -- kv -----------------------------------------------------------
    def kv_get(self, key, default=None):
        rows = self.query("SELECT value FROM kv WHERE key=?", (key,))
        return rows[0][0] if rows else default

    def kv_set(self, key, value):
        self.execute("INSERT INTO kv(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                     (key, str(value)))

    def save_preference(self, key, label, value):
        self.execute("INSERT INTO preferences(key,label,value,updated) VALUES(?,?,?,?) "
                     "ON CONFLICT(key) DO UPDATE SET label=excluded.label, value=excluded.value, updated=excluded.updated",
                     (key, label, value, time.time()))

    def preference(self, key):
        """Read a single saved preference by its normalized key."""
        rows = self.query("SELECT label,value FROM preferences WHERE key=?", (key,))
        return rows[0] if rows else None

    def preferences(self):
        return self.query("SELECT key,label,value FROM preferences ORDER BY updated DESC,key")

    def delete_preference(self, key):
        return self.execute("DELETE FROM preferences WHERE key=?", (key,))[1] > 0

    # -- alerts (proactive maintenance tips from idle jobs) -----------
    def add_alert(self, text, source=""):
        """Add an alert unless the same text is already active. Returns id or None."""
        if self.query("SELECT 1 FROM alerts WHERE text=? AND dismissed=0", (text,)):
            return None
        rid, _ = self.execute("INSERT INTO alerts(text,source,created) VALUES(?,?,?)", (text, source, time.time()))
        return rid

    def list_alerts(self):
        rows = self.query("SELECT id,text,created,source FROM alerts WHERE dismissed=0 ORDER BY id DESC")
        return [{"id": r[0], "text": r[1], "created": r[2], "source": r[3] or ""} for r in rows]

    def dismiss_alert(self, alert_id=None):
        """Dismiss one alert, or all when alert_id is None."""
        if alert_id is None:
            _, n = self.execute("UPDATE alerts SET dismissed=1 WHERE dismissed=0")
        else:
            _, n = self.execute("UPDATE alerts SET dismissed=1 WHERE id=?", (alert_id,))
        return n

    # -- conversations ------------------------------------------------
    def create_conv(self, title="New chat"):
        now = time.time()
        rid, _ = self.execute("INSERT INTO conversations(title,created,updated,summary) VALUES(?,?,?,'')",
                              (title, now, now))
        return rid

    def get_conv(self, conv_id):
        rows = self.query("SELECT id,title,created,updated,summary FROM conversations WHERE id=?", (conv_id,))
        if not rows:
            return None
        r = rows[0]
        return {"id": r[0], "title": r[1], "created": r[2], "updated": r[3], "summary": r[4] or ""}

    def list_convs(self, limit=500):
        rows = self.query("SELECT id,title,updated FROM conversations ORDER BY updated DESC LIMIT ?", (limit,))
        return [{"id": r[0], "title": r[1], "updated": r[2]} for r in rows]

    def update_conv(self, conv_id, title=None, summary=None):
        if title is not None:
            self.execute("UPDATE conversations SET title=? WHERE id=?", (title, conv_id))
        if summary is not None:
            self.execute("UPDATE conversations SET summary=? WHERE id=?", (summary, conv_id))

    def delete_conv(self, conv_id):
        with self.lock:
            self.db.execute("DELETE FROM messages WHERE conv_id=?", (conv_id,))
            self.db.execute("DELETE FROM chat_sources WHERE conv_id=?", (conv_id,))
            self.db.execute("DELETE FROM conversations WHERE id=?", (conv_id,))

    def add_message(self, conv_id, role, content):
        now = time.time()
        with self.lock:
            rid = self.db.execute("INSERT INTO messages(conv_id,role,content,ts) VALUES(?,?,?,?)",
                                  (conv_id, role, content, now)).lastrowid
            self.db.execute("UPDATE conversations SET updated=? WHERE id=?", (now, conv_id))
        return rid

    def get_messages(self, conv_id, last=None):
        if last:
            rows = self.query("SELECT id,role,content,rating,ts FROM messages WHERE conv_id=? "
                              "ORDER BY id DESC LIMIT ?", (conv_id, last))[::-1]
        else:
            rows = self.query("SELECT id,role,content,rating,ts FROM messages WHERE conv_id=? ORDER BY id",
                              (conv_id,))
        return [{"id": r[0], "role": r[1], "content": r[2], "rating": r[3] or 0, "ts": r[4]} for r in rows]

    def count_messages(self, conv_id=None):
        if conv_id is None:
            return self.query("SELECT COUNT(*) FROM messages")[0][0]
        return self.query("SELECT COUNT(*) FROM messages WHERE conv_id=?", (conv_id,))[0][0]

    def get_message(self, mid):
        rows = self.query("SELECT id,conv_id,role,content,rating,note FROM messages WHERE id=?", (mid,))
        if not rows:
            return None
        r = rows[0]
        return {"id": r[0], "conv_id": r[1], "role": r[2], "content": r[3], "rating": r[4], "note": r[5]}

    def prev_user_message(self, conv_id, before_id):
        rows = self.query("SELECT content FROM messages WHERE conv_id=? AND id<? AND role='user' "
                          "ORDER BY id DESC LIMIT 1", (conv_id, before_id))
        return rows[0][0] if rows else ""

    def set_rating(self, mid, rating, note=""):
        self.execute("UPDATE messages SET rating=?, note=? WHERE id=?", (rating, note or "", mid))

    # -- items --------------------------------------------------------
    @staticmethod
    def _item(r):
        try:
            meta = json.loads(r[3] or "{}")
        except ValueError:
            meta = {}
        return {"id": r[0], "kind": r[1], "text": r[2], "meta": meta, "done": bool(r[4]),
                "importance": r[5], "hits": r[6], "created": r[7], "last_used": r[8],
                "confidence": r[9] if len(r) > 9 and r[9] is not None else 1.0}

    _ICOLS = "id,kind,text,meta,done,importance,hits,created,last_used,confidence"

    # How fast learned facts fade when they are never used again (days, scaled by importance).
    HALF_LIFE_DAYS = 150.0
    FORGET_BELOW = 0.12

    @classmethod
    def strength(cls, item, now=None):
        """0..1: how much to trust an item now. Facts the user typed themselves (/remember, /todo ...) never
        fade; facts the learner picked up on its own lose strength the longer they go unused and unreinforced."""
        meta = item.get("meta") or {}
        if not (meta.get("source") in ("auto", "reflect") or meta.get("auto")):
            return 1.0
        now = now or time.time()
        age_days = max(0.0, (now - (item.get("last_used") or item.get("created") or now)) / 86400)
        half = max(30.0, cls.HALF_LIFE_DAYS * (1 + 0.5 * ((item.get("importance") or 3) - 3)))
        return max(0.0, min(1.0, item.get("confidence", 1.0))) * 0.5 ** (age_days / half)

    def add_item(self, kind, text, meta=None, importance=3, embedding=None):
        now = time.time()
        if embedding is None:
            blob = None
        elif isinstance(embedding, (bytes, bytearray, memoryview)):
            blob = bytes(embedding)      # already float32 bytes from an embedder
        else:
            blob = normalize(embedding)
        rid, _ = self.execute(
            "INSERT INTO items(kind,text,meta,done,importance,hits,created,last_used,embedding,confidence,norm) "
            "VALUES(?,?,?,0,?,0,?,?,?,1.0,?)",
            (kind, text, json.dumps(meta or {}), int(importance), now, now, blob, norm_text(text)))
        if blob:
            self.item_index.add(rid, kind, blob)
        return rid

    def get_item(self, item_id):
        rows = self.query(f"SELECT {self._ICOLS} FROM items WHERE id=?", (item_id,))
        return self._item(rows[0]) if rows else None

    def get_items(self, ids):
        if not ids:
            return {}
        marks = ",".join("?" * len(ids))
        rows = self.query(f"SELECT {self._ICOLS} FROM items WHERE id IN ({marks})", tuple(ids))
        return {r[0]: self._item(r) for r in rows}

    def update_item(self, item_id, text=None, done=None, importance=None, meta=None, embedding=None,
                    clear_embedding=False):
        sets, args = [], []
        if text is not None:
            sets.append("text=?"); args.append(text)
            sets.append("norm=?"); args.append(norm_text(text))
        if done is not None:
            sets.append("done=?"); args.append(1 if done else 0)
        if importance is not None:
            sets.append("importance=?"); args.append(int(importance))
        if meta is not None:
            sets.append("meta=?"); args.append(json.dumps(meta))
        blob = normalize(embedding) if embedding else None
        if blob:
            sets.append("embedding=?"); args.append(blob)
        elif clear_embedding:
            sets.append("embedding=NULL")
        if not sets:
            return False
        args.append(item_id)
        _, n = self.execute(f"UPDATE items SET {', '.join(sets)} WHERE id=?", tuple(args))
        if blob:
            item = self.get_item(item_id)
            if item:
                self.item_index.add(item_id, item["kind"], blob)
        elif clear_embedding:
            self.item_index.remove([item_id])
        return n > 0

    def delete_item(self, item_id):
        _, n = self.execute("DELETE FROM items WHERE id=?", (item_id,))
        self.item_index.remove([item_id])
        return n > 0

    def delete_kind(self, kind):
        ids = [r[0] for r in self.query("SELECT id FROM items WHERE kind=?", (kind,))]
        self.execute("DELETE FROM items WHERE kind=?", (kind,))
        self.item_index.remove(ids)
        return len(ids)

    def touch_items(self, ids):
        if ids:
            marks = ",".join("?" * len(ids))
            # Using or re-confirming a fact also restores some trust in it (see strength()).
            self.execute(f"UPDATE items SET hits=hits+1, last_used=?, confidence=MIN(1.0, confidence+0.1) "
                         f"WHERE id IN ({marks})", (time.time(), *ids))

    def find_exact(self, kind, text):
        """An open item of this kind whose normalised text is identical (case, punctuation, spacing ignored)."""
        rows = self.query(f"SELECT {self._ICOLS} FROM items WHERE kind=? AND norm=? AND done=0 LIMIT 1",
                          (kind, norm_text(text)))
        return self._item(rows[0]) if rows else None

    def list_items(self, kind=None, include_done=True, limit=500, order="recent"):
        where, args = [], []
        if kind:
            kinds = [kind] if isinstance(kind, str) else list(kind)
            where.append(f"kind IN ({','.join('?' * len(kinds))})"); args.extend(kinds)
        if not include_done:
            where.append("done=0")
        sql = f"SELECT {self._ICOLS} FROM items"
        if where:
            sql += " WHERE " + " AND ".join(where)
        sql += (" ORDER BY importance DESC, hits DESC, id DESC" if order == "top" else " ORDER BY id DESC")
        sql += " LIMIT ?"
        args.append(limit)
        return [self._item(r) for r in self.query(sql, tuple(args))]

    def counts(self):
        out = {k: 0 for k in KINDS}
        for kind, n in self.query("SELECT kind, COUNT(*) FROM items GROUP BY kind"):
            out[kind] = n
        out["chunks"] = self.query("SELECT COUNT(*) FROM chunks")[0][0]
        return out

    def search_items(self, qvec, kinds=None, k=8, min_sim=0.3):
        """Vector search with small boosts for hits / importance / recency."""
        if not qvec:
            return []
        hits = self.item_index.search(normalize(qvec), limit=max(k * 4, 20),
                                      tags=set(kinds) if kinds else None)
        hits = [(i, s) for i, s in hits if s >= min_sim]
        rows = self.get_items([i for i, _ in hits])
        now = time.time()
        out = []
        for rid, sim in hits:
            it = rows.get(rid)
            if not it:
                continue
            age_days = (now - (it["last_used"] or it["created"] or now)) / 86400
            boost = (0.04 * min(1.0, math.log1p(it["hits"]) / 3)
                     + 0.015 * (it["importance"] - 3)
                     + 0.03 * math.exp(-age_days / 90))
            it["strength"] = self.strength(it, now)
            it["sim"], it["score"] = sim, (sim + boost) * (0.6 + 0.4 * it["strength"])
            out.append(it)
        out.sort(key=lambda x: -x["score"])
        return out[:k]

    @staticmethod
    def keywords(q):
        words = [w for w in _WORD.findall(q.lower()) if len(w) > 2 and w not in _STOP]
        return list(dict.fromkeys(words))[:8]

    @staticmethod
    def _fts_query(words):
        """FTS5 MATCH string: any of the words (quoted, so punctuation cannot break the syntax)."""
        parts = []
        for w in words:
            pieces = re.findall(r"[a-z0-9]+", w)
            if pieces:
                parts.append('"' + " ".join(pieces) + '"')
        return " OR ".join(parts)

    def _candidates(self, table, words, kinds, limit):
        """Rows of `table` containing any of the words: ranked by FTS5 bm25 when available, else a LIKE scan."""
        cols = self._ICOLS if table == "items" else "id,path,idx,text"
        stems = [stem(w) for w in words]
        if self.has_fts:
            q = self._fts_query(words)
            if q:
                join = "i." if table == "items" else "c."
                sql = (f"SELECT {', '.join(join + c.strip() for c in cols.split(','))} FROM {table}_fts f "
                       f"JOIN {table} {join[0]} ON {join[0]}.id=f.rowid WHERE {table}_fts MATCH ?")
                args = [q]
                if kinds and table == "items":
                    sql += f" AND i.kind IN ({','.join('?' * len(kinds))})"
                    args.extend(kinds)
                sql += f" ORDER BY bm25({table}_fts) LIMIT ?"
                args.append(limit)
                try:
                    rows = self.query(sql, tuple(args))
                    if rows or table == "items":
                        return rows
                except sqlite3.Error as exc:
                    log.info("FTS query failed (%s); using LIKE", exc)
        where = " OR ".join("LOWER(text) LIKE ?" for _ in stems)
        sql = f"SELECT {cols} FROM {table} WHERE ({where})"
        args = [f"%{w}%" for w in stems]
        if kinds and table == "items":
            sql += f" AND kind IN ({','.join('?' * len(kinds))})"
            args.extend(kinds)
        sql += " LIMIT ?"
        args.append(max(limit, 400))
        return self.query(sql, tuple(args))

    def _doc_freq(self, table, stems_):
        total = max(1, self.query(f"SELECT COUNT(*) FROM {table}")[0][0])
        freq = {}
        for st in stems_:
            if self.has_fts:
                try:
                    freq[st] = self.query(f"SELECT COUNT(*) FROM {table}_fts WHERE {table}_fts MATCH ?",
                                          (self._fts_query([st]),))[0][0]
                    continue
                except sqlite3.Error:
                    pass
            freq[st] = self.query(f"SELECT COUNT(*) FROM {table} WHERE LOWER(text) LIKE ?", (f"%{st}%",))[0][0]
        return total, freq

    def keyword_search_items(self, q, kinds=None, k=8):
        """Ranked keyword search that works with no embedding model. `match` (0..1) is the share of the query's
        informative words found in the item, rarer words counting more (IDF); `score` adds a small importance
        boost and the fade of unused facts."""
        words = self.keywords(q)
        if not words:
            return []
        qstems = list(dict.fromkeys(stem(w) for w in words))
        total, freq = self._doc_freq("items", qstems)
        idf = {st: math.log(1 + total / (1 + n)) for st, n in freq.items() if n > 0}
        if not idf:
            return []
        denom = sum(idf.values())
        now = time.time()
        out = []
        for r in self._candidates("items", words, kinds, 200):
            it = self._item(r)
            have = set(tokens(it["text"]))
            match = sum(idf[st] for st in idf if st in have or any(h.startswith(st) for h in have if len(st) > 3))
            it["match"] = match / denom if denom else 0.0
            it["strength"] = self.strength(it, now)
            it["sim"] = it["match"]
            it["score"] = (it["match"] + 0.01 * it["importance"]) * (0.6 + 0.4 * it["strength"])
            out.append(it)
        out.sort(key=lambda x: -x["score"])
        return out[:k]

    def items_missing_embedding(self, limit=64):
        rows = self.query("SELECT id, text, kind, meta FROM items WHERE embedding IS NULL LIMIT ?", (limit,))
        return rows

    # -- knowledge chunks ---------------------------------------------
    def file_mtime(self, path):
        rows = self.query("SELECT mtime FROM chunks WHERE path=? LIMIT 1", (path,))
        return rows[0][0] if rows else None

    def replace_file_chunks(self, path, mtime, chunks, embeddings=None, study=None):
        """Replace all chunks of one file. embeddings: list (same length) or None."""
        old = [r[0] for r in self.query("SELECT id FROM chunks WHERE path=?", (path,))]
        new = []
        with self.lock:
            self.db.execute("BEGIN")
            try:
                self.db.execute("DELETE FROM chunks WHERE path=?", (path,))
                for i, text in enumerate(chunks):
                    blob = normalize(embeddings[i]) if embeddings and embeddings[i] else None
                    rid = self.db.execute("INSERT INTO chunks(path,idx,text,mtime,embedding) VALUES(?,?,?,?,?)",
                                          (path, i, text, mtime, blob)).lastrowid
                    if blob:
                        new.append((rid, blob))
                if study is not None:
                    digest, outline = study
                    self.db.execute("""INSERT INTO study(path,digest,outline,opened) VALUES (?,?,?,?)
                        ON CONFLICT(path) DO UPDATE SET outline=excluded.outline, opened=excluded.opened,
                        progress=CASE WHEN study.digest=excluded.digest THEN study.progress ELSE '{}' END,
                        shared=CASE WHEN study.digest=excluded.digest THEN study.shared ELSE NULL END,
                        digest=excluded.digest""", (path, digest, json.dumps(outline, ensure_ascii=False), time.time()))
                else:
                    self.db.execute("DELETE FROM study WHERE path=?", (path,))
                self.db.execute("COMMIT")
            except Exception:
                self.db.execute("ROLLBACK")
                raise
        self.chunk_index.remove(old)
        for rid, blob in new:
            self.chunk_index.add(rid, path, blob)

    def delete_source(self, path_prefix):
        """Forget a file, or every file under a folder."""
        # Match a literal path or its children, never adjacent names or SQL wildcard characters.
        directory = path_prefix.rstrip("\\/") + os.sep
        where = "path=? OR substr(path,1,?)=?"
        params = (path_prefix, len(directory), directory)
        with self.lock:
            ids = [r[0] for r in self.query("SELECT id FROM chunks WHERE " + where, params)]
            self.execute("DELETE FROM chat_sources WHERE " + where, params)
            self.execute("DELETE FROM chunks WHERE " + where, params)
            self.execute("DELETE FROM kv WHERE key LIKE 'study-session:%' AND value IN (SELECT path FROM study WHERE " + where + ")", params)
            self.execute("DELETE FROM study WHERE " + where, params)
        self.chunk_index.remove(ids)
        return len(ids)

    def knowledge_sources(self):
        return self.query("SELECT path, COUNT(*), MAX(mtime) FROM chunks GROUP BY path ORDER BY path")

    def _chunk_rows(self, ids):
        if not ids:
            return {}
        marks = ",".join("?" * len(ids))
        return {r[0]: {"id": r[0], "path": r[1], "idx": r[2], "text": r[3]}
                for r in self.query(f"SELECT id,path,idx,text FROM chunks WHERE id IN ({marks})", tuple(ids))}

    def search_chunks(self, qvec, k=4, min_sim=0.4):
        if not qvec:
            return []
        hits = [(i, s) for i, s in self.chunk_index.search(normalize(qvec), limit=k) if s >= min_sim]
        rows = self._chunk_rows([i for i, _ in hits])
        out = []
        for rid, sim in hits:
            if rid in rows:
                rows[rid]["score"] = sim
                out.append(rows[rid])
        return out

    def keyword_search_chunks(self, q, k=4):
        words = self.keywords(q)
        if not words:
            return []
        stems_ = [stem(w) for w in words]
        out = []
        for r in self._candidates("chunks", words, None, max(k * 4, 50)):
            low = r[3].lower()
            score = sum(w in low for w in stems_) / len(stems_)
            out.append({"id": r[0], "path": r[1], "idx": r[2], "text": r[3], "score": score})
        out.sort(key=lambda x: -x["score"])
        return out[:k]

    def chunks_missing_embedding(self, limit=64):
        return self.query("SELECT id, path, text FROM chunks WHERE embedding IS NULL LIMIT ?", (limit,))

    def set_chunk_embeddings(self, pairs):
        """pairs: [(chunk_id, path, vec)]"""
        for rid, path, vec in pairs:
            blob = normalize(vec)
            self.execute("UPDATE chunks SET embedding=? WHERE id=?", (blob, rid))
            self.chunk_index.add(rid, path, blob)

    def clear_embeddings(self):
        """Used when the embedding model changes: vectors are re-made in the background."""
        self.execute("UPDATE items SET embedding=NULL")
        self.execute("UPDATE chunks SET embedding=NULL")
        self.item_index.reset()
        self.chunk_index.reset()

    # -- embedding model identity (T-14) --------------------------------
    def embedding_identity(self):
        """What made the vectors that are stored: {model, dim, at}. {} when nothing is recorded."""
        raw = self.kv_get("embedding_identity")
        if not raw:
            return {}
        try:
            data = json.loads(raw)
        except (TypeError, ValueError):
            return {}
        return data if isinstance(data, dict) else {}

    def set_embedding_identity(self, model, dim=None, at=None):
        """Record which embedding model (and vector size) produced the stored vectors.

        A change here means every stored vector is stale: callers clear them (see brain.check_embed_model)
        and the background re-index rebuilds them. The model name is stored as given; the dimension is
        measured from a stored vector when not supplied, so a model that silently changes size is caught."""
        if dim is None:
            dim = self.embedding_dim()
        data = {"model": str(model or ""), "dim": int(dim or 0), "at": float(at or time.time())}
        self.kv_set("embedding_identity", json.dumps(data, sort_keys=True))
        return data

    def embedding_dim(self):
        """Vector size actually stored (from any non-empty vector), or 0 when there is none yet."""
        for table in ("items", "chunks"):
            row = self.query(f"SELECT embedding FROM {table} WHERE embedding IS NOT NULL AND length(embedding)>0 LIMIT 1")
            if row:
                return len(row[0][0]) // 4
        return 0

    def embedding_is_current(self, model):
        """True when the stored vectors were made by `model` at the current vector size."""
        ident = self.embedding_identity()
        if not ident or ident.get("model") != str(model or ""):
            return False
        dim = self.embedding_dim()
        return not dim or not ident.get("dim") or int(ident["dim"]) == dim

    # -- upkeep ---------------------------------------------------------
    MAX_EXAMPLES = 300
    MAX_CORRECTIONS = 300

    def maintain(self, max_mb=0):
        """Keep the database bounded without touching anything the user wrote. Returns a report dict.

        * learner-made facts whose strength has faded below FORGET_BELOW (unused for months) are removed;
        * liked answers and corrections keep the newest MAX_* entries;
        * dismissed alerts older than 30 days go;
        * if the file is still over `max_mb` (0 = no cap), the oldest indexed reference files are dropped (they
          can be re-learned from disk; chats, memories and preferences are never evicted);
        * the WAL is folded back and free pages are returned to the OS when worth it."""
        report = {"faded": 0, "trimmed": 0, "alerts": 0, "sources": 0, "vacuumed": False}
        now = time.time()
        faded = []
        for r in self.query(f"SELECT {self._ICOLS} FROM items WHERE kind IN ('memory','idea','note') AND done=0"):
            it = self._item(r)
            if it["importance"] <= 3 and self.strength(it, now) < self.FORGET_BELOW:
                faded.append(it["id"])
        for rid in faded:
            self.delete_item(rid)
        report["faded"] = len(faded)
        for kind, cap in (("example", self.MAX_EXAMPLES), ("correction", self.MAX_CORRECTIONS)):
            ids = [r[0] for r in self.query("SELECT id FROM items WHERE kind=? ORDER BY id DESC LIMIT -1 OFFSET ?",
                                            (kind, cap))]
            for rid in ids:
                self.delete_item(rid)
            report["trimmed"] += len(ids)
        _, report["alerts"] = self.execute("DELETE FROM alerts WHERE dismissed=1 AND created<?", (now - 30 * 86400,))
        if max_mb and max_mb > 0:
            cap = int(max_mb) * 1024 * 1024
            for path, _n, _m in sorted(self.knowledge_sources(), key=lambda r: r[2] or 0):
                if self.db_size() <= cap:
                    break
                self.delete_source(path)
                report["sources"] += 1
                with self.lock:
                    self.db.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        with self.lock:
            try:
                pages = self.db.execute("PRAGMA page_count").fetchone()[0]
                free = self.db.execute("PRAGMA freelist_count").fetchone()[0]
                if pages and free / pages > 0.25 and free > 256:
                    self.db.execute("VACUUM")
                    report["vacuumed"] = True
                self.db.execute("PRAGMA wal_checkpoint(TRUNCATE)")
            except sqlite3.Error as exc:
                log.info("compaction skipped: %s", exc)
        return report

    def status(self):
        """Small summary for /memory status."""
        return {"path": self.path, "size": self.db_size(), "schema": self.schema_version(),
                "fts": self.has_fts, "counts": self.counts(), "recovered_from": self.recovered_from,
                "migrated_from": self.migrated_from}

    def db_size(self):
        total = 0
        for suffix in ("", "-wal", "-shm"):
            try:
                total += os.path.getsize(self.path + suffix)
            except OSError:
                pass
        return total
