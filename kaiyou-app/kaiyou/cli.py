"""KaiYou without the window: run commands or questions from a terminal or a batch file.

    python -m kaiyou.cli "/pc"                          one command
    python -m kaiyou.cli "/export clip.mp4 youtube" "/export clip.mp4 shorts"
    python -m kaiyou.cli --file batch.txt               one command or question per line (# starts a comment)
    echo "/hardware" | python -m kaiyou.cli -           read lines from standard input
    python -m kaiyou.cli --list                         every command
    python -m kaiyou.cli --json "/pc"                   one JSON object per input (for scripts)

Everything works exactly as in the window, including the safety rules: a command that changes the PC only
describes what it would do until you run its "yes" form yourself (for example `/clean yes`). Plain questions
need Ollama running; commands that don't use the model work without it. Background learning does not start
in this mode, so it is safe to run from scheduled tasks. Exit code: 0 ok, 1 when any input failed, 2 bad usage.
"""
import argparse
import json
import sys


def _inputs(args):
    lines = list(args.items)
    if lines == ["-"]:
        lines = sys.stdin.read().splitlines()
    if args.file:
        with open(args.file, encoding="utf-8") as f:
            lines += f.read().splitlines()
    return [ln.strip() for ln in lines if ln.strip() and not ln.lstrip().startswith("#")]


def run(items, home=None, on_text=None):
    """Run each input through the service. Returns a list of {"input", "output", "ok"}."""
    from kaiyou.service import KaiYouService
    svc = KaiYouService(home, start_workers=False)
    results, conv = [], None
    try:
        for text in items:
            out, ok = [], True
            try:
                for ev in svc.chat(conv, text):
                    kind = ev.get("type")
                    if kind == "meta":
                        conv = ev.get("conv_id", conv)
                    elif kind == "token":
                        out.append(ev.get("text", ""))
                        if on_text:
                            on_text(ev.get("text", ""))
                    elif kind == "error":
                        ok = False
                        msg = "\n" + (ev.get("text") or "error")
                        out.append(msg)
                        if on_text:
                            on_text(msg)
            except Exception as e:  # never a traceback for the user
                ok = False
                msg = f"\n{type(e).__name__}: {e}"
                out.append(msg)
                if on_text:
                    on_text(msg)
            body = "".join(out).strip()
            if body.startswith(("Warning:", "Unknown command")) or "\nWarning: `/" in body:
                ok = False
            results.append({"input": text, "output": body, "ok": ok})
    finally:
        svc.shutdown()
    return results


def main(argv=None):
    ap = argparse.ArgumentParser(prog="python -m kaiyou.cli", description="Run KaiYou commands without the window.")
    ap.add_argument("items", nargs="*", help='commands or questions, e.g. "/pc"; "-" reads standard input')
    ap.add_argument("--file", "-f", help="text file with one command or question per line")
    ap.add_argument("--json", action="store_true", help="print one JSON object per input")
    ap.add_argument("--list", action="store_true", help="list every command and exit")
    args = ap.parse_args(argv)
    if args.list:
        from kaiyou.service import KaiYouService
        svc = KaiYouService(start_workers=False)
        try:
            for c in svc.commands():
                print(f"{c.get('usage') or '/' + c.get('name', '')}  -  {c.get('desc', '')}")
        finally:
            svc.shutdown()
        return 0
    try:
        items = _inputs(args)
    except (OSError, UnicodeError) as e:
        print(f"Couldn't read {args.file or 'standard input'}: {e}", file=sys.stderr)
        return 2
    if not items:
        ap.print_help()
        return 2
    stream = None if args.json or len(items) > 1 else (lambda t: (sys.stdout.write(t), sys.stdout.flush()))
    results = run(items, on_text=stream)
    for r in results:
        if args.json:
            print(json.dumps(r, ensure_ascii=False))
        elif stream is None:
            print(f"> {r['input']}\n{r['output']}\n")
        else:
            print()
    return 0 if all(r["ok"] for r in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
