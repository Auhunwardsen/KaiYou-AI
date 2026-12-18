"""SQLite storage + a small in-memory vector index.

* One connection (WAL) shared by all threads behind a lock.
* Embeddings are stored as L2-normalised float32 bytes, so cosine == dot product.
* Each vector table gets a lazily-loaded index (numpy if available, else pure Python),
  kept in sync incrementally on add/update/delete. Nothing is loaded until the first
  search, so idle memory stays low.
"""
import json
import math
import os
import re
import sqlite3
import threading
import time
from array import array

try:  # optional speed-up
    import numpy as _np
except Exception:  # pragma: no cover - exercised on machines without numpy
    _np = None

KINDS = ("memory", "idea", "note", "todo", "example", "correction")
USER_KINDS = ("memory", "idea", "note", "todo")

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


# ---------------------------------------------------------------- vectors
def normalize(vec) -> bytes:
    """float list -> L2-normalised float32 bytes."""
    n = math.sqrt(sum(x * x for x in vec)) or 1.0
    return array("f", (x / n for x in vec)).tobytes()


def _dot(a, b) -> float:
    return sum(x * y for x, y in zip(a, b))


class VecIndex:
    """All embeddings of one table, plus a tag per row (kind for items)."""

    def __init__(self, store, table, tag_col):
        self.store, self.table, self.tag_col = store, table, tag_col
        self.lock = threading.Lock()
        self.loaded = False
        self.dim = None
        self.ids, self.tags, self.rows = [], [], []  # rows: array('f') (pure python)
        self.mat = None                              # numpy matrix (when numpy present)
        self.pending = []                            # (id, tag, bytes) not yet in mat
        self.idset = set()                           # every id in ids + pending

    def reset(self):
        with self.lock:
            self.loaded, self.dim = False, None
            self.ids, self.tags, self.rows, self.mat, self.pending = [], [], [], None, []
            self.idset = set()

    def _load(self):
        cur = self.store.query(
            f"SELECT id, {self.tag_col}, embedding FROM {self.table} WHERE embedding IS NOT NULL")
        self.ids, self.tags, self.rows, self.mat, self.pending = [], [], [], None, []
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

    def _flush(self):
        if _np is None or not self.pending:
            return
        new = _np.frombuffer(b"".join(p[2] for p in self.pending), dtype=_np.float32).reshape(-1, self.dim)
        self.mat = new if self.mat is None else _np.vstack([self.mat, new])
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
                    mask = _np.fromiter((t in tags for t in self.tags), dtype=bool, count=len(self.tags))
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
class Store:
    def __init__(self, db_path):
        os.makedirs(os.path.dirname(db_path), exist_ok=True)
        self.path = db_path
        self.lock = threading.RLock()
        self.db = sqlite3.connect(db_path, check_same_thread=False, isolation_level=None)
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.execute("PRAGMA synchronous=NORMAL")
        self.db.execute("PRAGMA cache_size=-4000")  # ~4 MB page cache, keeps RAM low
        self.db.executescript(SCHEMA)
        study_columns = {r[1] for r in self.db.execute("PRAGMA table_info(study)")}
        if "shared" not in study_columns:
            self.db.execute("ALTER TABLE study ADD COLUMN shared TEXT")
        if "watching" not in study_columns:
            self.db.execute("ALTER TABLE study ADD COLUMN watching INTEGER NOT NULL DEFAULT 0")
        self.item_index = VecIndex(self, "items", "kind")
        self.chunk_index = VecIndex(self, "chunks", "path")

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
                "importance": r[5], "hits": r[6], "created": r[7], "last_used": r[8]}

    _ICOLS = "id,kind,text,meta,done,importance,hits,created,last_used"

    def add_item(self, kind, text, meta=None, importance=3, embedding=None):
        now = time.time()
        blob = normalize(embedding) if embedding else None
        rid, _ = self.execute(
            "INSERT INTO items(kind,text,meta,done,importance,hits,created,last_used,embedding) "
            "VALUES(?,?,?,0,?,0,?,?,?)",
            (kind, text, json.dumps(meta or {}), int(importance), now, now, blob))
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
            self.execute(f"UPDATE items SET hits=hits+1, last_used=? WHERE id IN ({marks})",
                         (time.time(), *ids))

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
            it["sim"], it["score"] = sim, sim + boost
            out.append(it)
        out.sort(key=lambda x: -x["score"])
        return out[:k]

    @staticmethod
    def keywords(q):
        words = [w for w in re.findall(r"[a-z0-9][a-z0-9_.+#-]*", q.lower()) if len(w) > 2 and w not in _STOP]
        return list(dict.fromkeys(words))[:8]

    def keyword_search_items(self, q, kinds=None, k=8):
        words = self.keywords(q)
        if not words:
            return []
        where = " OR ".join("LOWER(text) LIKE ?" for _ in words)
        args = [f"%{w}%" for w in words]
        sql = f"SELECT {self._ICOLS} FROM items WHERE ({where})"
        if kinds:
            sql += f" AND kind IN ({','.join('?' * len(kinds))})"
            args.extend(kinds)
        sql += " LIMIT 400"
        out = []
        for r in self.query(sql, tuple(args)):
            it = self._item(r)
            low = it["text"].lower()
            frac = sum(w in low for w in words) / len(words)
            it["sim"] = it["score"] = frac + 0.01 * it["importance"]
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
        where = " OR ".join("LOWER(text) LIKE ?" for _ in words)
        rows = self.query(f"SELECT id,path,idx,text FROM chunks WHERE {where} LIMIT 400",
                          tuple(f"%{w}%" for w in words))
        out = []
        for r in rows:
            low = r[3].lower()
            score = sum(w in low for w in words) / len(words)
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

    def db_size(self):
        total = 0
        for suffix in ("", "-wal", "-shm"):
            try:
                total += os.path.getsize(self.path + suffix)
            except OSError:
                pass
        return total
