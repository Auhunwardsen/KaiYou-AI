"""Give one small coding task to a local model and get back a tested diff for review.

The model works in a throwaway copy of the app; this script never changes the real source.
A reviewer (a person or a stronger model) reads the short report instead of writing the code.

Development only: KaiYou itself never imports or runs this, and it is not packaged.

    python dev/local_worker.py --task "Vectorize _field with numpy" \
        --file kaiyou/finish_library.py:74 --tests tests/test_skins.py --check my_check.py

--file   path under kaiyou-app, optionally with the line the change is near (repeatable)
--tests  existing tests to run in the copy (repeatable; default: the whole suite)
--check  a pytest file the model is never shown, so it cannot write code just to satisfy it
--model  any installed Ollama model (nothing is downloaded)

Exit code: 0 ready for review, 1 not ready, 2 stopped because a game or audio app is running.
"""
import argparse
import difflib
import functools
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time

import worker_status

APP = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "kaiyou-app")


def parse_file(text):
    rel, _, line = text.rpartition(":")
    return (rel, int(line)) if rel and line.isdigit() else (text, None)


def run_checks(stage, tests, check, timeout, stop_check):
    """(ok, summary, detail) of the chosen tests inside the copy, headless and at low priority."""
    from kaiyou import selfrepair
    targets = list(tests) or ["tests"]
    if check:
        shutil.copy(check, os.path.join(stage, "tests", "test_reviewer_check.py"))
        targets.append("tests/test_reviewer_check.py")
    env = dict(os.environ, KAIYOU_HEADLESS_TESTS="1", PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1")
    proc = subprocess.Popen([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "-rfE", *targets],
                            cwd=stage, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                            encoding="utf-8", errors="replace",
                            creationflags=selfrepair.NO_WINDOW | selfrepair.BELOW_NORMAL)
    deadline = time.time() + timeout
    while True:
        try:
            out, _ = proc.communicate(timeout=3)
            break
        except subprocess.TimeoutExpired:
            why = stop_check()
            if why or time.time() > deadline:
                selfrepair._kill_tree(proc)
                if why:
                    raise selfrepair._Stopped(why) from None
                return False, "tests timed out", ""
    lines = out.strip().splitlines()
    return proc.returncode == 0, lines[-1] if lines else "no output", out[-3000:]


def diff(stage, changed):
    out = []
    for rel in changed:
        old = os.path.join(APP, rel)
        before = open(old, encoding="utf-8").read().splitlines() if os.path.exists(old) else []
        after = open(os.path.join(stage, rel), encoding="utf-8").read().splitlines()
        out += difflib.unified_diff(before, after, "a/" + rel, "b/" + rel, lineterm="")
    return "\n".join(out)


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--task", required=True)
    p.add_argument("--file", action="append", required=True)
    p.add_argument("--tests", action="append", default=[])
    p.add_argument("--check")
    p.add_argument("--model", default="qwen3.5-9b-agent")
    p.add_argument("--ctx", type=int, default=32768)
    p.add_argument("--think", action="store_true", help="let the model reason first (much slower)")
    p.add_argument("--tries", type=int, default=2)
    p.add_argument("--timeout", type=int, default=600)
    p.add_argument("--out", help="write the diff to this file")
    args = p.parse_args(argv)
    check = os.path.abspath(args.check) if args.check else None

    home = tempfile.mkdtemp(prefix="kaiyou_worker_")
    os.environ["KAIYOU_HOME"] = home  # own empty profile: the user's memories and settings are never touched
    sys.path.insert(0, APP)
    llm = None
    run = worker_status.Run(args.task, args.model, args.tries)
    try:
        from kaiyou import selfrepair
        from kaiyou.config import Config
        from kaiyou.llm import LLM
        cfg = Config()
        cfg.set("model", args.model)
        cfg.set("num_ctx", args.ctx)
        llm = LLM(cfg)
        if not args.think:  # long hidden reasoning often used the whole context and returned nothing
            llm.chat_stream = functools.partial(llm.chat_stream, think=False)
        files = [parse_file(f) for f in args.file]

        def stop_check():
            return run.beat() or selfrepair._user_busy()

        report = {"model": args.model, "ready": False, "tries": []}
        task = args.task
        for n in range(1, args.tries + 1):
            run.update(**{"try": n, "step": "Copying the app"})
            stage = selfrepair.make_stage(f"worker{n}")  # fresh copy per try
            code = "\n\n".join(selfrepair._excerpt(stage, rel, line) for rel, line in files)
            started = time.time()
            why = stop_check()
            if why:
                raise selfrepair._Stopped(why)
            run.update(step="Writing code")
            summary, edits = selfrepair.ask_patch(llm, task, code, stop_check=stop_check)
            wrote = round(time.time() - started, 1)
            changed, problems = selfrepair.apply_edits(stage, edits)
            run.update(step="Testing")
            ok, result, detail = (run_checks(stage, args.tests, check, args.timeout, stop_check) if changed
                                  else (False, "no usable edit", ""))
            ready = ok and not problems
            report["tries"].append({"try": n, "model_seconds": wrote, "summary": summary, "changed": changed,
                                    "problems": problems, "tests": result})
            if ready:
                break
            task = (f"{args.task}\n\nYour previous attempt failed. NOT applied: {problems or 'nothing'}. "
                    f"Tests: {result}\n{detail[-1800:]}")
        report["ready"] = ready
        text = diff(stage, changed)
        if args.out and text:
            with open(args.out, "w", encoding="utf-8", newline="\n") as f:
                f.write(text + "\n")
        run.finish("ready" if ready else "failed", result, text)
        print(json.dumps(report, indent=1))
        print(text or "(no diff)")
        return 0 if ready else 1
    except BaseException as err:
        stopped = type(err).__name__ in ("_Stopped", "KeyboardInterrupt")
        run.finish("stopped" if stopped else "failed", str(err)[:200] or type(err).__name__)
        if not stopped:
            raise
        print(f"Stopped: {err}")
        return 2
    finally:
        if llm is not None:
            try:
                llm.unload(args.model)  # never leave VRAM occupied for a game
            except Exception:
                pass
        shutil.rmtree(home, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
