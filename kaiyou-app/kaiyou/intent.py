"""Match plain words to a capability. Pure: no model, no network, no side effects, standard library only.

route(text, capabilities) returns the best Route (with up to 3 alternatives) or None. It only ever *suggests*: a
Route never runs anything. auto_runnable is True only for a clear, unambiguous match of a capability whose effect is
proven "read"; "change", "system" and "unknown" are never auto_runnable.

Scoring: every word of the question is looked up in the capability's name and aliases (strong), its description,
usage words, group and hub (weaker). Rare words count more than common ones. A near-miss spelling of a command name
(difflib, the same idea the unknown-command answer has always used) also counts.
"""
import difflib
import math
import re
from dataclasses import dataclass
from functools import lru_cache

MIN_SCORE = 0.34
MIN_ALT_RATIO = 0.5      # an alternative must score at least half of the best
AMBIGUOUS_RATIO = 0.85   # a runner-up this close to the best makes the answer ambiguous
CLEAR_SCORE = 0.60

_WORD = re.compile(r"[a-z0-9]+")
_STOP = frozenset("""a an and are as at be by can do does for from get how i if in into is it its me my of on or
please so that the then this to up us use want we what when where which with you your would could should show tell""".split())
# Everyday words mapped to the word the command descriptions use.
_SYN = {"slow": "optimize", "faster": "optimize",
        "speed": "optimize", "cleanup": "clean", "tidy": "clean", "free": "clean", "space": "disks", "storage": "disks", "full": "disks", "remove": "delete", "erase": "delete", "undo": "revert",
        "song": "music", "track": "music", "reminder": "remind", "task": "todo", "tasks": "todo",
        "picture": "image", "photo": "image", "pic": "image", "movie": "video", "bug": "repair", "broken": "repair",
        "fix": "repair", "wifi": "net", "internet": "net", "network": "net", "disk": "disks", "drive": "disks",
        "backup": "backup", "save": "save", "forget": "forget", "diagnose": "doctor", "health": "status"}
_W_NAME, _W_DESC, _W_META = 3.0, 1.6, 0.6
_PER_WORD = 2.0   # most one question word can add; a name hit and a rare description hit both come close


def words(text):
    """Lower-case content words of a text, lightly stemmed, synonyms mapped, stop words dropped."""
    out = []
    for w in _WORD.findall(str(text or "").lower()):
        if w in _STOP:
            continue
        w = _SYN.get(w, w)
        out.append(_stem(w))
    return out


def _stem(w):
    for suf in ("ing", "ers", "er", "es", "ed", "s"):
        if len(w) > len(suf) + 2 and w.endswith(suf):
            return w[:-len(suf)]
    return w


@dataclass(frozen=True)
class Route:
    capability: object
    score: float
    alternatives: tuple = ()   # up to 3 of (Capability, score), best first
    ambiguous: bool = False

    @property
    def auto_runnable(self):
        """True only when it is safe to run without asking: proven read-only, clear and not ambiguous."""
        return (self.capability.effect == "read" and not self.ambiguous and self.score >= CLEAR_SCORE)


@lru_cache(maxsize=8)
def _index(caps):
    """Per-capability word weights and the rarity of each word. caps is a tuple of Capability (hashable)."""
    docs, df = [], {}
    for c in caps:
        w = {}

        def put(text, weight):
            for t in words(text):
                if w.get(t, 0) < weight:
                    w[t] = weight
        put(c.name.replace("-", " ").replace("_", " "), _W_NAME)
        for a in c.aliases:
            put(a, _W_NAME)
        put(c.description, _W_DESC)
        put(re.sub(r"[\[\]<>|/]", " ", c.usage), _W_META)
        put(c.group, _W_META)
        put(c.hub, _W_META)
        docs.append(w)
        for t in w:
            df[t] = df.get(t, 0) + 1
    n = max(len(caps), 2)
    idf = {t: 0.4 + 0.6 * (math.log(n / d) / math.log(n)) for t, d in df.items()}
    names = {i: tuple(words(c.name)) + tuple(words(" ".join(c.aliases))) for i, c in enumerate(caps)}
    return docs, idf, names


def _score(qwords, doc, idf, names):
    total = 0.0
    for q in qwords:
        best = doc.get(q, 0.0) * idf.get(q, 1.0)
        if best < _W_NAME * 0.5 and len(q) >= 4:   # a likely typo of the command name
            for nm in names:
                if len(nm) >= 4 and abs(len(nm) - len(q)) <= 2 and difflib.SequenceMatcher(None, q, nm).ratio() >= 0.8:
                    best = max(best, _W_NAME * 0.8)
        total += min(best, _PER_WORD)
    return min(1.0, total / (_PER_WORD * len(qwords)))


def route(text, capabilities, limit=3):
    """Best capability for plain text: Route(capability, score 0..1, alternatives, ambiguous), or None.

    capabilities is any iterable of Capability (for example a Registry). Never runs anything.
    """
    caps = tuple(capabilities)
    qwords = list(dict.fromkeys(words(text)))  # a repeated word (or two with one meaning) counts once
    if not caps or not qwords:
        return None
    docs, idf, names = _index(caps)
    one = str(text or "").strip().lstrip("/").lower().split()
    exact = one[0] if len(one) == 1 else ""   # a lone word that is a command name or alias is a certain match
    scored, exact_hit = [], None
    for i, c in enumerate(caps):
        s = _score(qwords, docs[i], idf, names[i])
        if exact and (exact == c.name or exact in c.aliases):
            s, exact_hit = 1.0, i
        elif exact:
            s = min(s, 0.99)   # the command that is spelled exactly always ranks first
        if s >= MIN_SCORE:
            scored.append((s, i))
    if not scored:
        return None
    scored.sort(key=lambda p: (-p[0], p[1]))
    best_s, best_i = scored[0]
    alts = tuple((caps[i], round(s, 3)) for s, i in scored[1:1 + max(0, limit)] if s >= MIN_ALT_RATIO * best_s)
    ambiguous = bool(alts) and exact_hit != best_i and alts[0][1] >= AMBIGUOUS_RATIO * best_s
    return Route(caps[best_i], round(best_s, 3), alts, ambiguous)


def suggestions(text, capabilities, limit=3):
    """The best matches as a flat list of (Capability, score), including the top one. [] when nothing matches."""
    r = route(text, capabilities, limit=max(0, limit - 1))
    return [] if r is None else [(r.capability, r.score)] + list(r.alternatives)
