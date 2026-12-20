"""Ask a local model to draft one standalone piece of code. Prints the answer; never edits a file.

    python dev/ask_local.py "Write a Python function ..." [--model qwen3.5-9b-agent]

For changes to the app itself use local_worker.py, which also tests them. Development only, not packaged. Shown in
the Claude monitor; stops for games and audio apps, and frees graphics memory at the end.
"""
import argparse
import json
import os
import re
import sys
import urllib.request

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "kaiyou-app"))
import worker_status  # noqa: E402

URL = "http://127.0.0.1:11434/api/"


def post(path, body, timeout=600):
    req = urllib.request.Request(URL + path, json.dumps(body).encode(), {"Content-Type": "application/json"})
    return urllib.request.urlopen(req, timeout=timeout)


def code_only(text):
    blocks = re.findall(r"```[a-z]*\n(.*?)```", text, re.S)
    return "\n\n".join(b.strip() for b in blocks) if blocks else text.strip()


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("prompt")
    p.add_argument("--model", default="qwen3.5-9b-agent")
    args = p.parse_args()
    from kaiyou import polite
    run = worker_status.Run(args.prompt, args.model, 1)
    body = {"model": args.model, "stream": True, "think": False, "keep_alive": "1m", "options": {"temperature": 0.1},
            "messages": [{"role": "user", "content": args.prompt + "\nReply with only the code in one code block."}]}
    text, why, last = "", run.beat() or polite.user_busy(), 0
    try:
        if not why:
            run.update(step="Writing code")
            with post("chat", body) as r:
                for line in r:
                    text += (json.loads(line).get("message") or {}).get("content", "")
                    if len(text) - last > 200:
                        last, why = len(text), run.beat() or polite.user_busy()
                        if why:
                            break
    except (OSError, ValueError) as err:
        run.finish("failed", str(err)[:200])
        print(f"Failed: {err}")
        return 1
    finally:
        try:
            post("generate", {"model": args.model, "keep_alive": 0}, 30).close()
        except OSError:
            pass
    run.finish("stopped" if why else "ready", why or "Draft written, waiting for review", code_only(text))
    print(f"Stopped: {why}" if why else code_only(text))
    return 2 if why else 0


if __name__ == "__main__":
    sys.exit(main())
