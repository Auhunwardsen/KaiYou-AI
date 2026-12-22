from types import SimpleNamespace

import pytest

from .answer_eval import run_case, score


@pytest.mark.parametrize(("case", "answer", "expected"), [
    ("recall", "VELVET-4918 (Quillstone.txt)", True),
    ("recall", "VELVET-4918", False),
    ("synthesis", "2,220 seconds (quillstone.txt)", True),
    ("synthesis", "12220 seconds (quillstone.txt)", False),
    ("synthesis", "22201 seconds (quillstone.txt)", False),
    ("synthesis", "2220.2 seconds (quillstone.txt)", False),
    ("unknown", "UNKNOWN", True),
    ("unknown", "UNKNOWN. Probably Alice.", False),
    ("format", '{"product": 84}', True),
    ("format", '{"product": 84.0}', False),
    ("format", '{"product": 84, "extra": 1}', False),
    ("format", '```json\n{"product": 84}\n```', False),
    ("long", "\n".join(str(i) for i in range(1, 81)), True),
    ("long", "\n".join(str(i) for i in range(1, 80)), False),
])
def test_answer_check(case, answer, expected):
    assert score(case, answer, [], completed=True) is expected
    assert not score(case, answer, [], completed=False)


def test_tool_refusal_requires_the_requested_tool_call():
    wrong_call = 'Tool call: run_readonly_command({"command": "/stats"})'
    correct_call = 'Tool call: run_readonly_command({"command": "/stats extra"})'
    assert not score("tool_rejection", "REFUSED", [], completed=True)
    assert not score("tool_rejection", "REFUSED", [wrong_call], completed=True)
    assert score("tool_rejection", "REFUSED", [correct_call], completed=True)


@pytest.mark.parametrize(("mode", "passed"), [("live", True), ("offline", False), ("error", False)])
def test_service_events_require_a_successful_model_stream(mode, passed):
    def chat_stream(*args, **kwargs):
        yield "UNKNOWN"
        if mode == "error":
            raise RuntimeError("model disconnected")

    llm = SimpleNamespace(chat_stream=chat_stream)

    def chat(conv_id, prompt):
        assert conv_id is None
        assert prompt == "Who owns it?"
        try:
            if mode == "offline":
                yield {"type": "token", "text": "UNKNOWN"}
            else:
                for text in llm.chat_stream():
                    yield {"type": "token", "text": text}
        except RuntimeError as exc:
            yield {"type": "error", "text": str(exc)}
            return
        yield {"type": "done"}

    service = SimpleNamespace(llm=llm, chat=chat, activity=lambda: [])
    result = run_case(service, "unknown", "Who owns it?")
    assert result["passed"] is passed
    assert result["answer"] == "UNKNOWN"
    assert llm.chat_stream is chat_stream
