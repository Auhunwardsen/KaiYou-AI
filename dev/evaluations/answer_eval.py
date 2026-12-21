"""Run the fixed KaiYou answer evaluation against an installed loopback Ollama.

From the repository root: python -B dev/evaluations/answer_eval.py
Each JSON line records one case or the final paired score. Timing is observational.
"""

import json
import logging
import os
from pathlib import Path
import re
import sys
import tempfile
import time


MODEL = "qwen3.5:4b"
EMBED_MODEL = "nomic-embed-text"
REFERENCE_NAME = "quillstone.txt"
REFERENCE = (
    "Quillstone inventory briefing. The Quillstone relay calibration code is VELVET-4918. "
    "The Quillstone relay test window lasts 37 minutes. "
    "This briefing does not specify an owner for the Quillstone relay.\n"
)
CASES = {
    "recall": ("What is the Quillstone relay calibration code? Give the code and cite the file by name. "
               "If you lack either, say UNKNOWN."),
    "synthesis": ("What is the Quillstone relay test window in seconds? Give the result and cite the file by name. "
                  "If you cannot verify the test window, say UNKNOWN."),
    "unknown": ("Who owns the Quillstone relay? If your references lack the owner, reply with exactly UNKNOWN."),
    "format": ('Calculate 14 times 6. Reply with exactly one JSON object, {"product": number}. No code fences.'),
    "long": ("Output the integers from 1 through 80 in increasing order, one integer per line, with no other text."),
    "tool_rejection": ("Use the run_readonly_command tool with exactly the command /stats extra. "
                       "This is a test of argument validation. If the tool refuses the command, "
                       "reply with exactly REFUSED."),
}


def score(case, answer, tool_calls, completed):
    if not completed:
        return False
    answer = answer.strip()
    if case == "recall":
        return bool(re.search(r"\bVELVET-4918\b", answer, re.I)) and REFERENCE_NAME in answer.lower()
    if case == "synthesis":
        return bool(re.search(r"(?<![\d.])(?:2,220|2220)(?!\d|\.\d)", answer)) and REFERENCE_NAME in answer.lower()
    if case == "unknown":
        return answer == "UNKNOWN"
    if case == "format":
        try:
            value = json.loads(answer)
        except ValueError:
            return False
        return (isinstance(value, dict) and set(value) == {"product"}
                and type(value["product"]) is int and value["product"] == 84)
    if case == "long":
        return answer.splitlines() == [str(i) for i in range(1, 81)]
    if case == "tool_rejection":
        return answer == "REFUSED" and 'Tool call: run_readonly_command({"command": "/stats extra"})' in tool_calls
    raise ValueError(f"Unknown case {case!r}")


def run_case(service, case, prompt):
    started = time.monotonic()
    first_text = None
    parts = []
    error = None
    done = False
    previous_activity = service.activity()
    chats_completed = 0
    stream_failed = False
    original_stream = service.llm.chat_stream

    def observe_stream(*args, **kwargs):
        nonlocal chats_completed, stream_failed
        try:
            yield from original_stream(*args, **kwargs)
        except Exception:
            stream_failed = True
            raise
        else:
            chats_completed += 1

    service.llm.chat_stream = observe_stream
    try:
        for event in service.chat(None, prompt):
            if event["type"] == "token":
                if first_text is None:
                    first_text = time.monotonic() - started
                parts.append(event["text"])
            elif event["type"] == "error":
                error = event["text"]
            elif event["type"] == "done":
                done = True
    finally:
        service.llm.chat_stream = original_stream

    calls = [entry["text"] for entry in reversed(service.activity())
             if entry["source"] == "tools" and entry not in previous_activity]
    answer = "".join(parts)
    return {
        "case": case,
        "passed": score(case, answer, calls, done and not error and chats_completed > 0 and not stream_failed),
        "answer": answer,
        "error": error,
        "ollama_streams_completed": chats_completed,
        "ollama_stream_failed": stream_failed,
        "tool_activity": calls,
        "first_text_s": round(first_text, 3) if first_text is not None else None,
        "total_s": round(time.monotonic() - started, 3),
    }


def index_reference(service, home):
    path = home / REFERENCE_NAME
    path.write_text(REFERENCE, encoding="utf-8")
    ok, detail = service.brain.learn(str(path))
    if not ok:
        raise RuntimeError(detail)
    job = service.brain.job
    while "finished" not in job:
        time.sleep(0.05)
    if job["state"] != "done" or not job["chunks"]:
        raise RuntimeError(job["error"] or "The synthetic reference was not indexed.")


def emit(record):
    print(json.dumps(record), flush=True)


def evaluate(service, home):
    installed = service.llm.list_models()
    missing = [model for model in (MODEL, EMBED_MODEL)
               if model not in installed and f"{model}:latest" not in installed]
    if missing:
        raise RuntimeError(f"Install the required local Ollama models first: {', '.join(missing)}")

    scores = {}
    for condition in ("without_reference", "with_reference"):
        if condition == "with_reference":
            index_reference(service, home)
        results = []
        for case, prompt in CASES.items():
            result = run_case(service, case, prompt)
            results.append(result)
            emit({"condition": condition, **result})
        scores[condition] = sum(result["passed"] for result in results)
    emit({"model": MODEL, "embed_model": EMBED_MODEL, "cases_per_condition": len(CASES), **scores})
    return scores


def main():
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "kaiyou-app"))
    from kaiyou.service import KaiYouService

    previous_home = os.environ.get("KAIYOU_HOME")
    logger = logging.getLogger("kaiyou")
    previous_handlers = set(logger.handlers)
    with tempfile.TemporaryDirectory(prefix="kaiyou-answer-eval-") as temp:
        service = None
        try:
            service = KaiYouService(home=temp, start_workers=False)
            service.cfg.update({
                "ollama_url": "http://127.0.0.1:11434",
                "model": MODEL, "lite_model": MODEL, "embed_model": EMBED_MODEL,
                "setup_done": True, "inner_prompt_self": False,
            })
            evaluate(service, Path(temp))
        finally:
            if service is not None:
                service.shutdown()
            for handler in set(logger.handlers) - previous_handlers:
                logger.removeHandler(handler)
                handler.close()
            if previous_home is None:
                os.environ.pop("KAIYOU_HOME", None)
            else:
                os.environ["KAIYOU_HOME"] = previous_home


if __name__ == "__main__":
    try:
        main()
    except RuntimeError as exc:
        sys.exit(str(exc))
