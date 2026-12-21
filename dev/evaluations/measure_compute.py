"""Measure the invented layer's own promises: memo, derivation, peak load, resume.

Small and honest: it runs the real modules, prints a table, and writes the same numbers to
dev/evaluations/compute_quality.json so another agent can diff two runs instead of re-measuring.

From the repository root: python dev/evaluations/measure_compute.py
"""
import json
import os
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
APP = os.path.join(os.path.dirname(os.path.dirname(HERE)), "kaiyou-app")
if APP not in sys.path:
    sys.path.insert(0, APP)

from kaiyou import hexstore, slices, video_plan, virtual_compute   # noqa: E402
from kaiyou.compute_fabric import Atom, Fabric                     # noqa: E402


def measure_memo(store):
    vm = virtual_compute.VirtualMachine(store=store)
    req = virtual_compute.Request("render_still", {"width": 1920, "height": 1080}, quality="standard")

    def work(request):
        time.sleep(0.05)                     # stand-in for a real render: a fixed, visible cost
        return {"file": "still.png", "seconds": 0.05}

    t0 = time.perf_counter()
    first = vm.ask(req, run=work)
    t1 = time.perf_counter()
    second = vm.ask(req, run=work)
    t2 = time.perf_counter()
    return {"first_source": first.source, "first_seconds": round(t1 - t0, 4),
            "second_source": second.source, "second_seconds": round(t2 - t1, 6),
            "saved_seconds": round(second.saved, 4),
            "memo_hit": second.source == "memo" and second.saved > 0}


def measure_derived(store):
    vm = virtual_compute.VirtualMachine(store=store)
    # one real answer is remembered, then a rule says a later question is implied by it
    known = virtual_compute.Request("roughness", {"finish": "brushed_steel"})
    vm.remember(known, 0.35, seconds=0.0)          # one real answer, remembered
    virtual_compute.learn_rule("roughness", "finish", {"rule": "same_finish", "value": 0.35}, store=store)
    req = virtual_compute.Request("roughness", {"finish": "brushed_steel"})
    hit = virtual_compute.derive(req, store=store)
    answer = vm.ask(req, run=None)
    return {"found": bool(hit), "value": getattr(hit, "value", None),
            "ask_source": answer.source, "saved_seconds": round(answer.saved, 4)}


def measure_peak_load(store):
    fabric = Fabric(store=store)
    fabric.plan({"label": "tiles", "seconds": 400, "ram_mb": 4096}, atoms=4)
    peak = fabric.peak()
    return {"atoms": len(fabric.atoms), "total_seconds": fabric.total()["seconds"],
            "peak_seconds": peak["seconds"], "peak_ram_mb": peak["ram_mb"],
            "peak_is_one_atom": peak["seconds"] * 4 == fabric.total()["seconds"]}


def measure_resume(store):
    slices.reset()
    rendered = []

    def render_frame(frame):
        rendered.append(frame.index)
        return True                      # the renderer says: this frame is done

    plan = video_plan.plan_video("measure", seconds=1.0, fps=8, width=64, height=64)
    total = len(plan.frames)
    video_plan.render(plan, render_frame, store=store, sample=None)
    first = len(rendered)
    stop_at = max(1, total // 2)
    # a clip stopped halfway: the frames already done are marked, the rest are still to make
    partial = video_plan.plan_video("measure", seconds=1.0, fps=8, width=64, height=64, seed=1)
    for frame in partial.frames[:stop_at]:
        frame.status = "done"
    resumed_from = partial.resume_from()
    rendered.clear()
    video_plan.render(partial, render_frame, store=store, sample=None)
    return {"frames_total": total, "rendered_full": first, "stopped_at": stop_at,
            "resume_from": resumed_from, "rendered_after_resume": len(rendered),
            "resume_correct": resumed_from == stop_at and len(rendered) == total - stop_at}


def main():
    rows = {}
    for name, fn in (("memo", measure_memo), ("derived", measure_derived),
                     ("peak_load", measure_peak_load), ("resume", measure_resume)):
        try:
            with tempfile.TemporaryDirectory(prefix="kaiyou-measure-") as scratch:
                store = hexstore.HexStore(os.path.join(scratch, "measure.hex"))
                rows[name] = fn(store)
        except Exception as exc:                     # a measurement that cannot run is reported, never faked
            rows[name] = {"error": f"{type(exc).__name__}: {exc}"}
    print(json.dumps(rows, indent=2, default=str))
    out = os.path.join(HERE, "compute_quality.json")
    with open(out, "w", encoding="utf-8") as f:
        json.dump({"measured_at": time.time(), "results": rows}, f, indent=2, default=str)
    print("wrote", out)


if __name__ == "__main__":
    main()
