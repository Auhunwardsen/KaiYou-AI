"""World Tree: one animated picture of KaiYou growing - what it learned, built, fixed and reverted.

The idea: KaiYou is always changing (a note learned, a page read, a self-build applied, a change reverted), so the
tree should change with it. This module has two halves, and only the first one is pure math so it can be tested
without a window:

  build(activity, seed, ...)  -> a tree as plain data: a trunk, limbs, twigs and leaves. Deterministic for the
                                same activity and seed, so the same profile always draws the same tree.
  WorldTreeView               -> a tkinter Canvas that draws that tree, grows new twigs when new activity
                                arrives, sways while the tab is visible and stops all animation when it is not.

Rules it follows (docs/RULES.md): native tkinter only, colours from `theme.active()` (never a hex of its own),
no busy loop (a slow `after` tick that stops when the tab is hidden or the window is closed), and it only reads
data - it never changes anything.
"""
from __future__ import annotations

import hashlib
import math
import random
import time

# What a source of activity means for the tree: its colour role, how much it grows and whether it sways.
# (role is a theme key, weight is how many leaves a single event may add)
SOURCES = {
    "learn": {"label": "Learned", "role": "LINK", "weight": 3},
    "study": {"label": "Studied", "role": "LINK", "weight": 2},
    "web": {"label": "Web", "role": "LINK", "weight": 2},
    "explorer": {"label": "Explored", "role": "LINK", "weight": 2},
    "absorb": {"label": "Absorbed", "role": "GOOD", "weight": 2},
    "blackhole": {"label": "Absorbed", "role": "GOOD", "weight": 2},
    "selfrepair": {"label": "Repaired itself", "role": "GOOD", "weight": 4},
    "selfbuild": {"label": "Built itself", "role": "GOOD", "weight": 4},
    "evolve": {"label": "Improved itself", "role": "GOOD", "weight": 3},
    "optimize": {"label": "Optimized", "role": "ACCENT", "weight": 2},
    "jobs": {"label": "Made something", "role": "ACCENT", "weight": 3},
    "revert": {"label": "Reverted", "role": "BAD", "weight": 1},
    "polite": {"label": "Waited", "role": "MUTED", "weight": 0},
}
DEFAULT_SOURCE = {"label": "Activity", "role": "MUTED", "weight": 1}
MAX_EVENTS = 240          # how many activity entries shape the tree
MAX_DEPTH = 5             # trunk -> limb -> branch -> twig -> leaf stem
SEED_LEAVES = 26          # a brand new profile still has a small tree, not a stick


def _rand(seed, *parts):
    """A deterministic random stream for one part of the tree (same input, same tree, every run)."""
    h = hashlib.sha256(("%s|%s" % (seed, "|".join(str(p) for p in parts))).encode("utf-8")).digest()
    return random.Random(int.from_bytes(h[:8], "little"))


def _norm_source(source):
    s = str(source or "").strip().lower()
    for key in SOURCES:
        if key in s:
            return key
    return "activity"


def _bucket(entry):
    """(source key, text) for one activity entry, tolerating dicts or (time, source, text) tuples."""
    if isinstance(entry, dict):
        return _norm_source(entry.get("source")), str(entry.get("text") or "")
    if isinstance(entry, (list, tuple)) and len(entry) >= 3:
        return _norm_source(entry[1]), str(entry[2] or "")
    return "activity", str(entry or "")


def summarise(activity, limit=MAX_EVENTS):
    """Counts per source and a short list of what happened, newest last. Pure."""
    counts = {}
    events = []
    for entry in list(activity or [])[-limit:]:
        key, text = _bucket(entry)
        counts[key] = counts.get(key, 0) + 1
        events.append({"source": key, "text": text[:120]})
    return {"events": events, "counts": counts, "total": len(events)}


def _segment(x0, y0, angle, length, width):
    x1 = x0 + math.cos(angle) * length
    y1 = y0 + math.sin(angle) * length
    return {"x0": round(x0, 2), "y0": round(y0, 2), "x1": round(x1, 2), "y1": round(y1, 2),
            "w": max(1, round(width, 2)), "angle": angle}


def _grow(node, depth, rng, budget):
    """Grow one node's children. Returns the number of leaves added."""
    if depth <= 0 or budget[0] <= 0:
        return 0
    if depth == 1:                      # the last level is a twig, not a fork: it ends in leaves
        leaves = 0
        for i in range(rng.randint(2, 4)):
            if budget[0] <= 0:
                break
            angle = node["angle"] + (rng.random() - 0.5) * 0.9
            seg = _segment(node["x1"], node["y1"], angle, node["length"] * 0.45, 1.0)
            seg.update({"angle": angle, "length": node["length"] * 0.45, "width": 1.0,
                        "depth": node["depth"] + 1, "leaf": True, "role": node["role"], "children": []})
            node["children"].append(seg)
            budget[0] -= 1
            leaves += 1
        return leaves
    leaves = 0
    children = rng.randint(2, 3)
    spread = 0.62 + rng.random() * 0.28
    for i in range(children):
        if budget[0] <= 0:
            break
        frac = (i + 0.5) / children - 0.5
        angle = node["angle"] + frac * spread * 2 + (rng.random() - 0.5) * 0.16
        length = node["length"] * (0.62 + rng.random() * 0.16)
        width = node["width"] * 0.66
        seg = _segment(node["x1"], node["y1"], angle, length, width)
        seg.update({"angle": angle, "length": length, "width": width, "depth": node["depth"] + 1})
        seg["leaf"] = depth == 1
        seg["role"] = node["role"]
        seg["children"] = []
        budget[0] -= 1
        if seg["leaf"]:
            leaves += 1
        else:
            node.setdefault("children", []).append(seg)
            leaves += _grow(seg, depth - 1, rng, budget)
    return leaves


def build(activity=None, seed="kaiyou", width=900.0, height=600.0):
    """A tree as plain data: {"trunk": [...], "leaves": n, "counts": {...}, "events": [...]}.

    Deterministic for the same `activity` and `seed`. More activity means more leaves and thicker limbs, up to
    MAX_EVENTS, so the tree stops growing instead of becoming noise.
    """
    info = summarise(activity)
    total = info["total"]
    rng = _rand(seed)
    base_x, base_y = width * 0.5, height - 6.0
    trunk_len = height * 0.30
    trunk = {"angle": -math.pi / 2, "length": trunk_len, "width": 16.0}
    seg = _segment(base_x, base_y, trunk["angle"], trunk_len, trunk["width"])
    seg.update({"angle": trunk["angle"], "length": trunk_len, "width": trunk["width"], "depth": 0, "role": "MUTED",
                "children": []})

    # the tree gets bigger with what KaiYou has done, but never bigger than MAX_EVENTS worth
    budget = [SEED_LEAVES + min(MAX_EVENTS, total) * 2]
    depth = min(MAX_DEPTH, 2 + (1 if total > 4 else 0) + (1 if total > 20 else 0) + (1 if total > 60 else 0))
    _grow(seg, depth, rng, budget)
    _colour_leaves(seg, info["counts"], rng)
    leaves = sum(1 for _ in _leaves(seg))  # twigs carry the leaves
    return {"trunk": seg, "leaves": leaves, "counts": info["counts"], "events": info["events"],
            "total": total, "seed": seed, "width": width, "height": height}


def _colour_leaves(trunk, counts, rng):
    """Give each leaf the source of one real event, in proportion to what happened, so the colours are true.

    Sources that add no growth (weight 0, like "polite" waiting) never get a leaf. With no activity every leaf
    stays the neutral colour.
    """
    pool = []
    for key, n in sorted(counts.items()):
        if SOURCES.get(key, DEFAULT_SOURCE)["weight"] > 0:
            pool.extend([key] * n)
    if not pool:
        return
    rng.shuffle(pool)
    for i, leaf in enumerate(_leaves(trunk)):
        key = pool[i % len(pool)]
        leaf["source"] = key
        leaf["role"] = SOURCES.get(key, DEFAULT_SOURCE)["role"]


def _leaves(seg):
    if seg.get("leaf"):
        yield seg
    for child in seg.get("children") or []:
        yield from _leaves(child)


def all_segments(seg):
    """Every segment of the tree, trunk first."""
    yield seg
    for child in seg.get("children") or []:
        yield from all_segments(child)


def limb_count(tree):
    return sum(1 for _ in all_segments(tree.get("trunk") or {}))


def branch_summary(tree, limit=8):
    """Short text for the tab's status line: what the tree is made of right now."""
    counts = tree.get("counts") or {}
    parts = []
    for key, n in sorted(counts.items(), key=lambda kv: -kv[1]):
        parts.append(f"{SOURCES.get(key, DEFAULT_SOURCE)['label']} {n}")
    line = "  ·  ".join(parts[:limit]) if parts else "Nothing learned yet - the tree grows as KaiYou works"
    return f"{tree.get('leaves', 0)} leaves  ·  {limb_count(tree)} limbs  ·  {line}"


def role_colour(role, colors):
    """The theme colour for a role name, with a safe fallback (never a hard-coded hex)."""
    return colors.get(role) or colors.get("TEXT") or "#888888"


def leaf_positions(tree):
    """Where the leaves are, so a caller can find what a click landed near."""
    return [{"x": seg["x1"], "y": seg["y1"], "role": seg.get("role", "MUTED"),
             "source": seg.get("source", "activity"),
             "depth": seg.get("depth", 0)} for seg in _leaves(tree.get("trunk") or {})]


class WorldTreeView:
    """The animated tab. Owns one Canvas; draws from a tree dict; never blocks and never changes data."""

    TICK_MS = 80            # slow on purpose: a gentle sway, not a game loop
    SWAY = 0.012

    def __init__(self, parent, colors, font_family, width=900, height=560, seed="kaiyou"):
        import tkinter as tk
        self.tk = tk
        self.colors = colors
        self.font = font_family
        self.width, self.height = width, height
        self.seed = seed
        self.tree = build([], seed=seed, width=width, height=height)
        self.canvas = tk.Canvas(parent, bg=colors["BG"], highlightthickness=0, width=width, height=height)
        self.canvas.pack(fill="both", expand=True)
        self._visible = True
        self._after_id = None
        self._phase = 0.0
        self._activity_mark = None
        self._activity = []
        self._note = ""
        self._status = self.canvas.create_text(
            16, 16, anchor="nw", fill=colors.get("MUTED", colors["TEXT"]), font=(font_family, 10), text="")
        self.canvas.bind("<Configure>", self._on_resize)
        self.canvas.bind("<Button-1>", self._on_click)
        self.canvas.bind("<Visibility>", lambda e: self.start())
        self.canvas.bind("<Map>", lambda e: self.start())
        self.canvas.bind("<Unmap>", lambda e: self.stop())
        self.redraw()

    # ---------------------------------------------------------------- data
    def set_activity(self, activity):
        """Take the newest activity feed. Only rebuilds when the feed actually changed."""
        last = (activity or [{}])[-1]
        mark = len(activity or []), (last.get("text") if isinstance(last, dict) else str(last))
        if mark == self._activity_mark:
            return False
        self._activity_mark = mark
        self._activity = list(activity or [])
        self._note = ""
        self.tree = build(activity, seed=self.seed, width=self.width, height=self.height)
        self.redraw()
        return True

    def stop(self):
        """Stop all animation (tab hidden or window closed). Safe to call twice."""
        self._visible = False
        if self._after_id is not None:
            try:
                self.canvas.after_cancel(self._after_id)
            except Exception:
                pass
            self._after_id = None

    def start(self):
        """Resume the gentle sway while the tab is visible."""
        self._visible = True
        if self._after_id is None:
            try:
                self._after_id = self.canvas.after(self.TICK_MS, self._tick)
            except self.tk.TclError:          # the canvas is already gone (window closing)
                self._visible = False

    def destroy(self):
        self.stop()
        try:
            self.canvas.destroy()
        except Exception:
            pass

    # ---------------------------------------------------------------- drawing
    def _on_resize(self, event):
        if abs(event.width - self.width) < 24 and abs(event.height - self.height) < 24:
            return
        self.width, self.height = max(320, event.width), max(240, event.height)
        self.tree = build(self._activity, seed=self.seed, width=self.width, height=self.height)
        self.redraw()

    def redraw(self):
        c = self.canvas
        c.delete("tree")
        tree = self.tree
        sway = math.sin(self._phase) * self.SWAY
        self._draw_segment(tree["trunk"], sway, 0)
        line = branch_summary(tree)
        c.itemconfigure(self._status, text=f"{self._note}  ·  {line}" if self._note else line)
        c.tag_lower("tree")

    def _draw_segment(self, seg, sway, depth):
        # deeper segments sway more: the trunk stays planted, twigs move
        bend = sway * (depth + 1) * 0.6
        x0, y0 = seg["x0"], seg["y0"]
        x1 = seg["x1"] + bend * 60.0
        y1 = seg["y1"] + abs(bend) * 8.0
        role = seg.get("role") or "MUTED"
        colour = role_colour(role, self.colors)
        if seg.get("leaf"):
            r = 2.6 + (seg.get("depth", 1) % 3) * 0.7
            self.canvas.create_oval(x1 - r, y1 - r, x1 + r, y1 + r, fill=colour, outline="",
                                    tags=("tree", "leaf", role))
        else:
            self.canvas.create_line(x0, y0, x1, y1, fill=colour, width=max(1, seg["w"]),
                                    capstyle="round", tags=("tree", "limb", role))
        for child in seg.get("children") or []:
            self._draw_segment(child, sway, depth + 1)

    # ---------------------------------------------------------------- animation
    def _tick(self):
        self._after_id = None
        if not self._visible:
            return
        try:
            if not self.canvas.winfo_viewable():      # tab hidden or window minimized: no sway until mapped again
                return
            self._phase += 0.09
            self.redraw()
            self._after_id = self.canvas.after(self.TICK_MS, self._tick)
        except Exception:
            self._after_id = None

    # ---------------------------------------------------------------- interaction
    def _on_click(self, event):
        """Report the nearest leaf's role in the status line; never opens anything or changes state."""
        best, best_d = None, 1e9
        for leaf in leaf_positions(self.tree):
            d = (leaf["x"] - event.x) ** 2 + (leaf["y"] - event.y) ** 2
            if d < best_d:
                best, best_d = leaf, d
        if best is None or best_d > 40 * 40:
            return
        self._note = SOURCES.get(best.get("source"), DEFAULT_SOURCE)["label"]
        self.redraw()
