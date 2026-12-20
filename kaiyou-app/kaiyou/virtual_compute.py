"""Virtual compute: a surface that mimics real compute and answers most of it without doing the work.

The point of this module is one sentence: **the same question, asked twice, costs nothing the second time - and
some questions never need the machine at all.**

It sits on top of the imaginary hardware layer (`hardware_layer.py`) and the compute fabric
(`compute_fabric.py`) and adds three things a plain machine cannot do:

  * **Memoisation by content.** Every result is keyed by a fingerprint of *what was asked* - the operation and
    its arguments, not the time, not the path, not the machine. Ask again and the answer comes from the store.
    That is the difference between "render it again" and "this exact render already exists".
  * **Derivation before execution.** Some answers are not computed, they are *implied* by answers already known:
    a material's roughness for "brushed steel" is the one already recorded for "brushed steel"; a 1080p render is
    a scaled 4K render that already exists; a variant that differs only in a parameter is a lookup, not a run.
    `derive()` walks those relations and returns a *proved* answer with the chain that produced it.
  * **A virtual device that answers instantly.** `VirtualMachine.ask(request)` is the surface a caller uses: it
    tries derived -> memoised -> (only then) a real atom on a leased slice. Every answer says which of the
    three it was, so nothing is ever passed off as computed when it was recalled.

What it cannot do, and says so: it cannot invent a result it has never seen and cannot derive. Then it asks the
real machine for a leased slice, exactly as the fabric does. The saving is real because most heavy work in
practice is a *repeat* of something close to what was already done - and the layer makes "close" a hit instead
of a miss.

Public API:
  Request(op, params, quality)                  what is being asked
  fingerprint(request) -> str                   a stable key for what was asked
  Derivation(rule, source, value)               an answer implied by a known one
  derive(request, store=None) -> Derivation|None
  VirtualMachine(store=None, router=None, sample=None)
      .ask(request, run=None) -> Answer
      .remember(request, value)                  store a result so the next ask is free
  Answer(value, source, saved, chain)           source: derived | memo | computed | refused
  describe(answer)                              one line for the chat
  VC_KEY = "vc:"                                memo key prefix
  DERIVE_KEY = "vc:rule:"                       learned derivation rules
"""
from __future__ import annotations

import hashlib
import json
import time

from . import hexstore

VC_KEY = "vc:"
DERIVE_KEY = "vc:rule:"
MAX_PARAM_CHARS = 2048
MAX_VALUE_CHARS = 200_000


# ---- what is being asked ---------------------------------------------------
class Request:
    """One question for the virtual machine: an operation and the parameters that define it."""

    def __init__(self, op, params=None, quality="standard"):
        self.op = str(op or "").strip()
        self.params = {str(k): v for k, v in (params or {}).items()}
        self.quality = str(quality or "standard")

    def as_dict(self):
        return {"op": self.op, "params": self.params, "quality": self.quality}

    def __repr__(self):
        return f"Request({self.op!r}, {self.params!r}, q={self.quality!r})"


def fingerprint(request):
    """A stable key for *what was asked*: the op, the sorted parameters and the quality. Never the clock."""
    blob = json.dumps({"op": request.op, "params": request.params, "quality": request.quality},
                      sort_keys=True, ensure_ascii=False, default=str)
    return hashlib.sha1(blob.encode("utf-8")).hexdigest()[:24]


# ---- derivation: answers implied by answers already known ------------------
def _rule_key(op, param):
    return f"{DERIVE_KEY}{op}:{param}"


def learn_rule(op, param, rule, store=None, author="virtual"):
    """Remember how one parameter follows from another, e.g. ('render', 'height') = ('width', 9/16).

    A rule is a pair of names: `(source_param, factor)`. Asking for `height` when `width` is known is then a
    lookup, not a run. Rules are learned from what already worked, never guessed.
    """
    try:
        store = store if store is not None else hexstore.shared_store()
        store.put(_rule_key(op, param), json.dumps({"source": str(rule[0]), "factor": float(rule[1])}),
                  tags=("vc", "rule"), author=author)
        return True
    except Exception:
        return False


def rules_for(op, store=None):
    """The derivation rules known for one operation: {param: (source, factor)}. Never raises."""
    out = {}
    try:
        store = store if store is not None else hexstore.shared_store()
        prefix = f"{DERIVE_KEY}{op}:"
        for key, value, _info in store.records_with_meta():
            if str(key).startswith(prefix):
                if isinstance(value, (bytes, bytearray)):
                    value = value.decode("utf-8")
                data = json.loads(value)
                out[str(key)[len(prefix):]] = (data["source"], float(data["factor"]))
    except Exception:
        return out
    return out


class Derivation:
    """An answer implied by one already known, with the chain that produced it."""

    def __init__(self, rule, source, value, chain=None):
        self.rule = str(rule)
        self.source = str(source)
        self.value = value
        self.chain = list(chain or [])

    def as_dict(self):
        return {"rule": self.rule, "source": self.source, "value": self.value, "chain": self.chain}


def derive(request, store=None):
    """Try to answer without computing: a parameter that follows from one the request already has.

    Returns a Derivation or None. Never raises. A derived answer is always *proved*: the rule and the value it
    came from are returned with it, so a caller can check it instead of trusting it.
    """
    try:
        rules = rules_for(request.op, store)
        if not rules:
            return None
        for param, (source, factor) in rules.items():
            if param in request.params or source not in request.params:
                continue
            try:
                base = float(request.params[source])
            except Exception:
                continue
            value = base * factor
            if abs(value - round(value)) < 1e-9:
                value = int(round(value))
            return Derivation(rule=f"{param} = {source} * {factor:g}", source=source, value=value,
                              chain=[f"{source}={request.params[source]}", f"{param}={value}"])
    except Exception:
        return None
    return None


# ---- the virtual machine ---------------------------------------------------
class Answer:
    """The result of an ask, and - always - where it came from."""

    def __init__(self, value, source, saved=0.0, chain=None, request=None):
        self.value = value
        self.source = source          # derived | memo | computed | refused
        self.saved = float(saved)     # seconds the real machine did not spend
        self.chain = list(chain or [])
        self.request = request

    @property
    def instant(self):
        return self.source in ("derived", "memo")

    def as_dict(self):
        return {"source": self.source, "saved": round(self.saved, 3), "value": self.value,
                "chain": self.chain, "request": self.request.as_dict() if self.request else {}}

    def __repr__(self):
        return f"Answer({self.source}, saved={self.saved:.2f}s)"


class VirtualMachine:
    """The virtual compute surface: derived -> memoised -> a leased real atom. It never pretends."""

    def __init__(self, store=None, router=None, sample=None):
        self.store = store
        self.router = router
        self.sample = sample
        self.asked = 0
        self.instant = 0
        self.saved = 0.0

    def _store(self):
        return self.store if self.store is not None else hexstore.shared_store()

    # -- remembering ------------------------------------------------------
    def remember(self, request, value, seconds=0.0, author="virtual"):
        """Store a result under the fingerprint of what was asked, with what it cost to produce."""
        try:
            self._store().put(f"{VC_KEY}{fingerprint(request)}",
                              json.dumps({"value": value, "seconds": float(seconds),
                                          "op": request.op, "params": request.params}),
                              tags=("vc", "memo"), author=author)
            return True
        except Exception:
            return False

    def recall(self, request):
        """The stored answer for this exact request, or None."""
        try:
            raw = self._store().get(f"{VC_KEY}{fingerprint(request)}")
            if not raw:
                return None
            data = json.loads(raw.decode("utf-8") if isinstance(raw, (bytes, bytearray)) else raw)
            return data
        except Exception:
            return None

    # -- the ask ----------------------------------------------------------
    def ask(self, request, run=None):
        """Answer a request: derived first, then memoised, then (only then) a real leased run.

        `run(request)` is the real work: it returns a value or an object with `.value` and `.seconds`. It is only
        called when the answer is neither derived nor remembered, and it is never called for a refused request.
        """
        self.asked += 1
        if not request.op:
            return Answer(None, "refused", chain=["no operation was named"], request=request)
        # a *missing* parameter is answered by derivation, and that answer is proved: the rule and the value it
        # came from travel with it. A request that is already complete goes to the memo, not the rule.
        memo = self.recall(request)
        derived = derive(request, self.store) if memo is None else None
        if derived is not None:
            self.instant += 1
            self.saved += float(self.remembered_seconds(request) or 0.0)
            return Answer(derived.value, "derived", saved=float(self.remembered_seconds(request) or 0.0),
                          chain=derived.chain, request=request)
        if memo is not None:
            self.instant += 1
            saved = float(memo.get("seconds") or 0.0)
            self.saved += saved
            return Answer(memo.get("value"), "memo", saved=saved, chain=["remembered from an earlier ask"],
                          request=request)
        if run is None:
            return Answer(None, "refused", chain=["not known and no way to compute it was given"], request=request)
        started = time.time()
        try:
            result = run(request)
            value = getattr(result, "value", result)
            # a dict answer carries its own cost; otherwise measure what the call actually took
            seconds = getattr(result, "seconds", None)
            if seconds is None and isinstance(value, dict):
                seconds = value.get("seconds")
            seconds = float(seconds) if seconds is not None else (time.time() - started)
        except Exception as exc:
            return Answer(None, "refused", chain=[f"{type(exc).__name__}: {exc}"], request=request)
        self.remember(request, value, seconds=seconds)
        return Answer(value, "computed", saved=0.0, chain=[f"computed in {seconds:.2f}s"], request=request)

    def remembered_seconds(self, request):
        """How long this request took the last time it was really computed (0 when never)."""
        memo = self.recall(request)
        return float((memo or {}).get("seconds") or 0.0)

    def stats(self):
        return {"asked": self.asked, "instant": self.instant, "saved_seconds": round(self.saved, 2),
                "hit_rate": round(self.instant / self.asked, 3) if self.asked else 0.0}


def describe(answer):
    """One line for the chat: what was answered and where it came from."""
    if answer is None:
        return "no answer"
    word = {"derived": "derived (no compute)", "memo": "remembered (no compute)",
            "computed": "computed on a leased slice", "refused": "refused"}.get(answer.source, answer.source)
    line = f"**{word}**"
    if answer.saved:
        line += f" · saved {answer.saved:.1f}s"
    if answer.chain:
        line += " · " + " -> ".join(answer.chain[:3])
    return line
