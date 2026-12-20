"""One entry point: ask the virtual machine, fall to the fabric, lease the slice, record the chain.

This is the piece that ties the layers together so nothing else has to know they exist:

    work(request, run)  ->  derived | remembered | computed | refused

The order is fixed and cheap-first:

  1. **Virtual compute** answers from a learned rule or a memo. No compute, no lease, no load.
  2. If it must be computed, the job is **cut into atoms** (compute_fabric) and **placed** on the cheapest tier
     that can hold it (hardware_layer). An atom no tier can hold is refused with its number.
  3. Each atom is run **inside its own leased slice**; the slice is given back afterwards.
  4. What was computed is remembered, so the next identical request is free.

Every call returns a `Chain` that says what happened, in order, with the seconds the machine did not spend.
Nothing here invents capacity or a result: a request that cannot be answered and cannot be computed is refused.

Public API:
  Chain(request, source, value, steps, saved)       the whole story of one call
  work(request, run=None, atoms=1, store=None, ...) -> Chain
  describe(chain)                                   one line for the chat
  CHAIN_KEY = "chain:"                              the record each call leaves
"""
from __future__ import annotations

import json
import time

from . import compute_fabric, hexstore, virtual_compute

CHAIN_KEY = "chain:"
MAX_STEPS = 12


class Chain:
    """The whole story of one call: what answered, what it cost, and what the machine did not spend."""

    def __init__(self, request, source="refused", value=None, steps=None, saved=0.0):
        self.request = request
        self.source = source
        self.value = value
        self.steps = list(steps or [])
        self.saved = float(saved)
        self.at = time.time()

    def add(self, step):
        if len(self.steps) < MAX_STEPS:
            self.steps.append(str(step))
        return self

    @property
    def instant(self):
        return self.source in ("derived", "memo")

    def as_dict(self):
        return {"op": getattr(self.request, "op", ""), "source": self.source, "saved": round(self.saved, 3),
                "steps": self.steps, "value": self.value, "at": round(self.at, 3)}

    def __str__(self):
        return f"{self.source}: " + " -> ".join(self.steps)


def work(request, run=None, atoms=1, store=None, sample=None, router=None, author="dispatch"):
    """Answer one request the cheapest way that can: derived, remembered, or computed on leased slices.

    `run(atom)` is the real work for one atom; it is only called when the answer is neither derived nor
    remembered. Returns a Chain; never raises.
    """
    store = store if store is not None else hexstore.shared_store()
    chain = Chain(request, source="refused")
    try:
        vm = virtual_compute.VirtualMachine(store=store)
        answer = vm.ask(request, run=None)
        if answer.source in ("derived", "memo"):
            chain.source = answer.source
            chain.value = answer.value
            chain.saved = answer.saved
            chain.add(virtual_compute.describe(answer))
            _record(chain, store, author)
            return chain
        if answer.source == "refused" and run is None:
            chain.add("not known and no way to compute it was given")
            _record(chain, store, author)
            return chain
    except Exception as exc:
        chain.add(f"virtual compute failed: {type(exc).__name__}: {exc}")
        if run is None:                      # nothing can do the work, so no atom may be reported as done
            _record(chain, store, author)
            return chain

    # it must be computed: cut the job into atoms and place each one on a tier that can hold it
    try:
        fab = compute_fabric.Fabric(router=router, store=store, sample=sample)
        work_desc = {"label": getattr(request, "op", "work") or "work", "seconds": 30.0 * max(1, int(atoms or 1)),
                     "ram_mb": compute_fabric.DEFAULT_ATOM_RAM_MB, "vram_mb": 0}
        fab.plan(work_desc, atoms=max(1, int(atoms or 1)))
        chain.add(f"split into {len(fab.atoms)} atom(s)")
        chain.add(compute_fabric.describe(fab.plan_))
        results = {}

        def run_atom(atom):
            result = run(atom)
            if not isinstance(result, bool) and result is not None:
                results[atom.data.get("atom", 0)] = getattr(result, "value", result)
            return result

        fab.run(run_atom)
        counts = fab.status()["counts"]
        chain.add("atoms: " + ", ".join(f"{n} {k}" for k, n in sorted(counts.items())))
        if fab.note:
            chain.add(fab.note)
        done = counts.get("done", 0)
        if done:
            chain.source = "computed" if done == len(fab.atoms) else "partial"
            chain.value = {"atoms_done": done, "atoms": len(fab.atoms)}
            if results:
                chain.value["results"] = [results.get(i) for i in range(len(fab.atoms))]
        if done and done == len(fab.atoms):  # a half finished job is not an answer to remember
            try:
                virtual_compute.VirtualMachine(store=store).remember(
                    request, chain.value, seconds=sum(a.seconds for a in fab.atoms))
            except Exception:
                pass
        elif not done:
            chain.source = "refused"
    except Exception as exc:
        chain.source = "refused"
        chain.add(f"compute failed: {type(exc).__name__}: {exc}")
    _record(chain, store, author)
    return chain


def _record(chain, store, author):
    try:
        store.put(f"{CHAIN_KEY}{hexstore.stamp(chain.at)}", json.dumps(chain.as_dict(), default=str),
                  tags=("dispatch", chain.source), author=author)
    except Exception:
        pass


def describe(chain):
    """One line for the chat."""
    if chain is None:
        return "no chain"
    word = {"derived": "derived", "memo": "remembered", "computed": "computed",
            "partial": "only partly computed", "refused": "refused"}.get(chain.source, chain.source)
    line = f"**{word}**"
    if chain.saved:
        line += f" · saved {chain.saved:.1f}s"
    if chain.steps:
        line += " · " + chain.steps[-1]
    return line


def recent(store=None, limit=5):
    """The last chains, newest first. Never raises."""
    out = []
    try:
        store = store if store is not None else hexstore.shared_store()
        for key, value, info in store.records_with_meta():
            if str(key).startswith(CHAIN_KEY):
                if isinstance(value, (bytes, bytearray)):
                    value = value.decode("utf-8")
                try:
                    out.append(json.loads(value))
                except Exception:
                    continue
    except Exception:
        return []
    out.sort(key=lambda r: r.get("at", 0.0), reverse=True)
    return out[:limit]
