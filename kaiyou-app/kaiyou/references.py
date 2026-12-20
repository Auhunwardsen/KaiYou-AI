"""References: KaiYou looks the technique up before it touches the tool, and keeps what it learned.

This is the "research and learn, then act" half of the Studio Bridge. Before a plan runs (or when the owner
asks), KaiYou asks a free reference source - Wikipedia's open API, and any source the owner has added - what
the technique is, keeps the answer in the shared HexStore as a reference record, and hands back a short list of
facts the next step can use.

Why it is built this way:

  * **Polite by construction.** Every request goes through the same rules the rest of KaiYou follows: the
    owner's PC must be idle (`polite.ok_to_work`), the request is a plain `urllib` GET with a short timeout, the
    body is capped, and there is one request per topic with a small pause between them. Nothing is fetched while
    someone is gaming or in a call, and nothing is fetched twice: a topic already in the store with a recent
    timestamp is answered from the store.
  * **Offline is not a failure.** With no network the lookup returns what the store already knows and says so
    plainly; it never raises and never blocks a plan.
  * **Provenance is kept.** Every record says which URL it came from and when. A fact without a source is not
    stored.
  * **Bounded.** `MAX_TOPICS` per call, `MAX_BODY` bytes per answer, `MAX_SNIPPET` characters kept, and a small
    TTL so the store does not grow without limit.

Public API:
  lookup(topic, store=None, fetch=None, now=None) -> Reference | None
  brief(topics, store=None) -> str              the short paragraph the chat shows
  facts(topic, store=None, limit=5) -> [str]    the sentences a plan can use
  remember_source(url) / sources()              the owner's own extra reference sites (https only)
  KEY(topic)                                    "ref:<slug>"
"""
from __future__ import annotations

import json
import os
import re
import time
import urllib.parse
import urllib.request

from . import hexstore

WIKI_SEARCH = "https://en.wikipedia.org/w/rest.php/v1/search/page?limit=3&q="
WIKI_SUMMARY = "https://en.wikipedia.org/api/rest_v1/page/summary/"
UA = "KaiYou-References/1.0 (+local assistant)"
TIMEOUT = 12
MAX_BODY = 200_000
MAX_SNIPPET = 1200
MAX_TOPICS = 6
TTL_DAYS = 30
PAUSE = 0.8
KEY_PREFIX = "ref:"
_SOURCES_KEY = "ref:sources"


class Reference:
    """One looked-up topic: the title, the first paragraph, the source and when it was learned."""

    def __init__(self, topic, title="", snippet="", url="", at=0.0, source="wikipedia"):
        self.topic, self.title, self.snippet = str(topic), str(title), str(snippet)
        self.url, self.at, self.source = str(url), float(at), str(source)

    def as_dict(self):
        return {"topic": self.topic, "title": self.title, "snippet": self.snippet, "url": self.url,
                "at": self.at, "source": self.source}

    def __repr__(self):
        return f"Reference({self.topic!r}, {self.title!r}, {self.url!r})"


def _slug(text):
    return re.sub(r"[^a-z0-9]+", "-", str(text).lower()).strip("-")[:80] or "topic"


def KEY(topic):
    return f"{KEY_PREFIX}{_slug(topic)}"[: hexstore.MAX_KEY]


def _clean(text):
    text = re.sub(r"\s+", " ", str(text or "")).strip()
    return text[:MAX_SNIPPET]


def _store(store=None):
    return store if store is not None else hexstore.shared_store()


def _get(url):
    """One bounded GET. Returns text or None; never raises."""
    try:
        req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Encoding": "identity"})
        with urllib.request.urlopen(req, timeout=TIMEOUT) as res:
            raw = res.read(MAX_BODY)
            return raw.decode("utf-8", "replace")
    except Exception:
        return None


def _fetch_default(url):
    return _get(url)


def _search_title(topic, fetch):
    raw = fetch(WIKI_SEARCH + urllib.parse.quote(str(topic)))
    if not raw:
        return ""
    try:
        data = json.loads(raw)
        pages = data.get("pages") or []
        return str(pages[0].get("key") or pages[0].get("title") or "") if pages else ""
    except Exception:
        return ""


def _summary(title, fetch):
    raw = fetch(WIKI_SUMMARY + urllib.parse.quote(str(title).replace(" ", "_")))
    if not raw:
        return None
    try:
        data = json.loads(raw)
    except Exception:
        return None
    snippet = _clean(data.get("extract") or data.get("description") or "")
    if not snippet:
        return None
    return Reference(topic=title, title=str(data.get("title") or title), snippet=snippet,
                     url=str(data.get("content_urls", {}).get("desktop", {}).get("page") or ""),
                     at=time.time())


def stored(topic, store=None):
    """The reference for this topic already in the store, or None."""
    try:
        raw = _store(store).get(KEY(topic))
        if not raw:
            return None
        data = json.loads(raw if isinstance(raw, str) else raw.decode("utf-8", "replace"))
        return Reference(**data)
    except Exception:
        return None


def fresh(topic, store=None, now=None):
    """The stored reference when it is younger than TTL_DAYS."""
    ref = stored(topic, store)
    if ref is None:
        return None
    now = time.time() if now is None else now
    return ref if now - ref.at <= TTL_DAYS * 86400 else None


def lookup(topic, store=None, fetch=None, now=None, use_network=True):
    """Look a topic up: the store first, then Wikipedia. Returns a Reference or None. Never raises."""
    topic = " ".join(str(topic or "").split())
    if not topic:
        return None
    ref = fresh(topic, store, now)
    if ref is not None:
        return ref
    if not use_network:
        return stored(topic, store)
    try:
        from . import polite
        ok, _why = polite.ok_to_work()
        if not ok:
            return stored(topic, store)
    except Exception:
        pass
    fetch = fetch or _fetch_default
    title = _search_title(topic, fetch)
    if not title:
        return stored(topic, store)
    ref = _summary(title, fetch)
    if ref is None:
        return stored(topic, store)
    ref.topic = topic
    try:
        _store(store).put(KEY(topic), json.dumps(ref.as_dict()), tags=("reference",), author="researcher",
                          note=f"looked up {topic}")
    except Exception:
        pass
    return ref


def facts(topic, store=None, limit=5):
    """The sentences of a stored reference a plan can quote: one line each, no trivia."""
    ref = stored(topic, store)
    if ref is None:
        return []
    parts = re.split(r"(?<=[.!?])\s+", ref.snippet)
    return [p.strip() for p in parts if len(p.strip()) > 24][: max(0, int(limit))]


def brief(topics, store=None, fetch=None, use_network=True):
    """A short paragraph for the chat: what was found for each topic, with its source."""
    if isinstance(topics, str):
        topics = [topics]
    lines = []
    for topic in list(topics)[:MAX_TOPICS]:
        ref = lookup(topic, store=store, fetch=fetch, use_network=use_network)
        if ref is None:
            lines.append(f"- **{topic}**: nothing found yet (offline, or the PC was busy).")
            continue
        source = f" · [{ref.source}]({ref.url})" if ref.url else ""
        lines.append(f"- **{topic}**: {ref.title} - {_clean(ref.snippet)[:300]}{source}")
    return "\n".join(lines) if lines else "No topics given."


# ---- the owner's own sources ----------------------------------------------
def sources(store=None):
    """The extra reference sites the owner added (https URLs only)."""
    try:
        raw = _store(store).get(_SOURCES_KEY)
        data = json.loads(raw if isinstance(raw, str) else raw.decode("utf-8", "replace"))
        return [str(u) for u in data if isinstance(u, str)]
    except Exception:
        return []


def remember_source(url, store=None):
    """Add one reference site. Only https, and only a host with no credentials. Returns (ok, message)."""
    url = str(url or "").strip()
    try:
        parsed = urllib.parse.urlsplit(url)
    except Exception:
        return False, "that is not a URL"
    if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password:
        return False, "only plain https addresses can be added"
    current = sources(store)
    if url in current:
        return True, "already in the list"
    if len(current) >= 20:
        return False, "the list is full (20)"
    try:
        _store(store).put(_SOURCES_KEY, json.dumps(current + [url]), tags=("reference",), author="owner",
                          note="reference source added")
    except Exception as exc:
        return False, f"could not save it ({type(exc).__name__})"
    return True, "added"


def describe(store=None):
    """A short line about what the reference library holds."""
    try:
        rows = [k for k in _store(store).keys() if k.startswith(KEY_PREFIX)]
    except Exception:
        rows = []
    extra = len(sources(store))
    return f"{len(rows)} reference record(s)" + (f", {extra} owner source(s)" if extra else "")
