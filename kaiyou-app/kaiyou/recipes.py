"""Recipes: what worked once becomes a proven starting point, and only the parts that changed are adapted.

The idea, in one sentence: **a recipe is the exact sequence of steps that succeeded, saved with what it produced
and why, so asking for the same kind of thing again starts from something that already works.**

This is what makes the loop close. A plan runs (`workplan`), its steps succeed, and instead of forgetting the
sequence, `learn_from(plan)` saves it:

    {"name": "pbr-metal-material", "goal": "make a PBR metal material",
     "steps": [{"tool": "blender", "op": "make_material", "out": "metal.blend", "extra": {...}}],
     "reference": "Physically based rendering ...", "uses": 1, "created": ..., "last": ...}

Three things make it a recipe and not just a log:

  * **It is keyed by the goal, not by the exact wording.** `key(goal)` lower-cases, drops filler words and
    keeps the meaningful terms, so "make a PBR metal material" and "PBR metal material in Blender" find the
    same recipe.
  * **Adaptation is explicit.** `adapt(recipe, overrides)` returns a new step list with only the named fields
    replaced (`out=`, `extra.*`), and `plan_from(recipe, ...)` builds a `workplan.Plan` from it. Nothing is
    guessed: an override that names a field the recipe does not have is refused.
  * **It remembers how often it worked.** `uses` and `last` go up on every successful run, so the library
    can tell a proven recipe from a one-off, and `best(goal)` picks the proven one.

Safety: a recipe can only hold operations the Studio Bridge knows and preflights, so replaying one cannot do
anything a plan could not do. Recipes live in the shared HexStore (`recipe:<slug>`), are capped in size and
count, and are written only after a plan actually finished.

Public API:
  key(goal) -> slug
  learn_from(plan, store=None) -> Recipe | None      save (or bump) the recipe a finished plan proved
  find(goal, store=None) -> Recipe | None            the best recipe for a goal
  all_recipes(store=None) -> [Recipe]
  adapt(recipe, overrides=None) -> [Step]
  plan_from(recipe, title=None, overrides=None, store=None) -> workplan.Plan
  describe(recipe) -> str
"""
from __future__ import annotations

import json
import re
import time

from . import hexstore

PREFIX = "recipe:"
MAX_RECIPES = 200
MAX_STEPS = 24
MAX_TEXT = 400
FILLER = frozenset({
    "a", "an", "the", "make", "makes", "making", "create", "creates", "build", "builds", "generate", "new",
    "some", "for", "with", "of", "to", "in", "on", "and", "me", "my", "please", "using", "use", "into",
})


def key(goal):
    """A stable slug for a goal: meaningful words only, in order."""
    words = [w for w in re.findall(r"[a-z0-9]+", str(goal or "").lower()) if w not in FILLER]
    return "-".join(words[:6]) or "goal"


class Recipe:
    def __init__(self, name, goal, steps, reference="", uses=1, created=0.0, last=0.0, note=""):
        self.name = str(name)
        self.goal = str(goal)
        self.steps = list(steps)
        self.reference = str(reference)
        self.uses = int(uses)
        self.created = float(created or time.time())
        self.last = float(last or self.created)
        self.note = str(note)

    def as_dict(self):
        return {"name": self.name, "goal": self.goal, "steps": self.steps, "reference": self.reference,
                "uses": self.uses, "created": self.created, "last": self.last, "note": self.note}

    def __repr__(self):
        return f"Recipe({self.name!r}, {len(self.steps)} step(s), used {self.uses}x)"


def _store(store=None):
    return store if store is not None else hexstore.shared_store()


def _clip(text):
    text = " ".join(str(text or "").split())
    return text[:MAX_TEXT]


def _from_json(raw):
    data = json.loads(raw if isinstance(raw, str) else raw.decode("utf-8", "replace"))
    if not isinstance(data, dict):
        raise ValueError("not a recipe")
    steps = [s for s in data.get("steps") or [] if isinstance(s, dict) and s.get("tool") and s.get("op")]
    return Recipe(data.get("name") or key(data.get("goal")), data.get("goal") or "",
                  steps[:MAX_STEPS], data.get("reference") or "", data.get("uses") or 1,
                  data.get("created") or 0.0, data.get("last") or 0.0, data.get("note") or "")


def get(name, store=None):
    try:
        raw = _store(store).get(PREFIX + key(name))
        return _from_json(raw) if raw else None
    except Exception:
        return None


def all_recipes(store=None):
    out = []
    try:
        for k in _store(store).keys():
            if k.startswith(PREFIX):
                try:
                    out.append(_from_json(_store(store).get(k)))
                except Exception:
                    continue
    except Exception:
        return []
    out.sort(key=lambda r: (-r.uses, -r.last))
    return out


def find(goal, store=None):
    """The best recipe for this goal: the most-used one that matches, else the most recent."""
    name = key(goal)
    direct = get(name, store)
    if direct is not None:
        return direct
    wanted = set(name.split("-"))
    best, best_score = None, 0.0
    for recipe in all_recipes(store):
        have = set(key(recipe.goal).split("-")) | set(key(recipe.name).split("-"))
        if not have:
            continue
        overlap = len(wanted & have) / max(1, len(wanted))
        score = overlap * (1.0 + min(recipe.uses, 5) * 0.1)
        if overlap >= 0.6 and score > best_score:
            best, best_score = recipe, score
    return best


def _steps_of(plan):
    steps = []
    for step in getattr(plan, "steps", []) or []:
        steps.append({"tool": str(step.tool), "op": str(step.op), "out": str(step.out or ""),
                      "extra": dict(step.extra or {}), "grid": dict(getattr(step, "grid", {}) or {})})
    return steps[:MAX_STEPS]


def learn_from(plan, store=None):
    """Save (or bump) the recipe a finished plan proved. Returns the Recipe, or None if the plan did not finish."""
    if getattr(plan, "status", "") != "done":
        return None
    steps = _steps_of(plan)
    if not steps:
        return None
    from . import studio_bridge as SB
    for step in steps:                       # a recipe may only hold operations the Bridge knows
        if step["op"] not in SB.op_names(step["tool"]):
            return None
    name = key(getattr(plan, "title", "") or "plan")
    existing = get(name, store)
    reference = ""
    try:
        from . import references
        reference = " ".join(references.facts(getattr(plan, "title", ""), store=store, limit=2))
    except Exception:
        reference = ""
    now = time.time()
    recipe = Recipe(name=name, goal=getattr(plan, "title", "") or name, steps=steps,
                    reference=reference or (existing.reference if existing else ""),
                    uses=(existing.uses + 1 if existing else 1),
                    created=(existing.created if existing else now), last=now,
                    note=getattr(plan, "note", "") or "")
    try:
        _store(store).put(PREFIX + name, json.dumps(recipe.as_dict()), tags=("recipe",),
                          author="planner", note=f"recipe {name} ({recipe.uses}x)")
    except Exception:
        return None
    _trim(store)
    return recipe


def _trim(store=None):
    """Keep the library bounded: drop the least-used, oldest recipes past MAX_RECIPES."""
    try:
        recipes = all_recipes(store)
        for recipe in recipes[MAX_RECIPES:]:
            _store(store).remove(PREFIX + recipe.name)
    except Exception:
        pass


def adapt(recipe, overrides=None):
    """The recipe's steps with only the named fields replaced. Raises ValueError on an unknown field."""
    from . import workplan as W
    overrides = dict(overrides or {})
    known = {"out", "extra", "timeout"}
    unknown = set(overrides) - known
    if unknown:
        raise ValueError("a recipe has no field called " + ", ".join(sorted(unknown)))
    out = []
    for step in recipe.steps:
        extra = dict(step.get("extra") or {})
        if isinstance(overrides.get("extra"), dict):
            extra.update(overrides["extra"])
        out.append(W.Step(tool=step["tool"], op=step["op"],
                          out=str(overrides.get("out", step.get("out") or "")),
                          extra=extra, timeout=float(overrides.get("timeout", 900.0))))
    return out


def plan_from(recipe, title=None, overrides=None, store=None, check=True):
    """A ready plan built from a recipe, with the parts that changed replaced."""
    from . import workplan as W
    steps = adapt(recipe, overrides)
    return W.make_plan(title or recipe.goal or recipe.name, steps, check=check)


def forget(name, store=None):
    """Remove one recipe. Returns True when it was there, False when there was nothing to remove."""
    try:
        store = _store(store)
        full = PREFIX + key(name)
        if store.get(full) is None:
            return False
        store.remove(full)
        return store.get(full) is None
    except Exception:
        return False


def describe(recipe):
    rows = [f"**recipe {recipe.name}** · used {recipe.uses}x · {len(recipe.steps)} step(s)"]
    if recipe.goal:
        rows.append(f"goal: {recipe.goal}")
    for step in recipe.steps:
        rows.append(f"- {step['tool']} {step['op']}" + (f" -> {step['out']}" if step.get("out") else ""))
    if recipe.reference:
        rows.append(f"reference: {_clip(recipe.reference)[:200]}")
    return "\n".join(rows)


def describe_all(store=None):
    recipes = all_recipes(store)
    if not recipes:
        return "No recipes yet: finish a plan and KaiYou saves the sequence that worked."
    return "\n".join(f"- **{r.name}** · {len(r.steps)} step(s) · used {r.uses}x" for r in recipes[:20])
