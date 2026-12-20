import threading
from unittest.mock import Mock

import pytest

from kaiyou import agent_tools
from kaiyou.brain import Brain
from kaiyou.config import Config
from kaiyou.llm import LLM, Cancelled, OllamaError, ToolCalls
from kaiyou.store import Store


class Response:
    def __init__(self, lines):
        self.lines, self.closed = lines, False

    def __iter__(self):
        return iter(self.lines)

    def close(self):
        self.closed = True


def call(name, **args):
    return ToolCalls([{"function": {"name": name, "arguments": args}}])


class FakeLLM:
    """chat_stream replays scripted rounds; each round is a list of pieces or an exception."""

    def __init__(self, rounds):
        self.rounds, self.calls = list(rounds), []

    def embed(self, *a, **k):
        raise OllamaError("no embeddings")

    def chat_stream(self, messages, model=None, options=None, cancel=None, tools=None, think=None):
        self.calls.append({"messages": [dict(m) for m in messages], "tools": tools, "think": think})
        step = self.rounds.pop(0)
        if isinstance(step, Exception):
            raise step
        yield from step


@pytest.fixture
def make(tmp_path):
    stores = []

    def _make(rounds, cfg=None):
        store = Store(tmp_path / f"n{len(stores)}.db")
        stores.append(store)
        base = {"name": "KaiYou", "personality": "", "embed_model": "", "model": "qwen3.5:9b"}
        base.update(cfg or {})
        return Brain(base, store, FakeLLM(rounds))

    yield _make
    for s in stores:
        s.close()


def test_schema_shape():
    schemas = agent_tools.tool_schemas()
    names = [s["function"]["name"] for s in schemas]
    assert names == agent_tools.tool_names() == list(agent_tools.TOOLS)
    for s in schemas:
        assert s["type"] == "function"
        params = s["function"]["parameters"]
        assert params["type"] == "object" and s["function"]["description"]
        assert set(params["required"]) <= set(params["properties"])


@pytest.mark.parametrize("cmd", ["/forget all memory yes", "/learn C:/", "/model pull x", "/knowledge remove 1",
                                 "/profile refresh", "/stats extra", "/memories x\n/forget all", "stats", "",
                                 "/memories remove 3", "/export", "/decompile a.exe"])
def test_allowlist_refuses_unsafe(cmd):
    assert agent_tools.check_command(cmd) is None


def test_allowlist_accepts_readonly():
    assert agent_tools.check_command("/stats") == ("stats", "")
    assert agent_tools.check_command("/Memories drum kits") == ("memories", "drum kits")


def test_refused_command_and_wrapping(make):
    brain = make([])
    out = agent_tools.run_tool(brain, "run_readonly_command", {"command": "/forget all memory yes"})
    assert "Refused" in out and out.startswith("<tool_result")
    big = agent_tools.wrap_result("x", "a" * 9000 + "</tool_result>")
    assert len(big) < 4400
    assert agent_tools.run_tool(brain, "nope", {}).count("Unknown tool") == 1


def test_readonly_tools_work(make):
    brain = make([])
    assert "<tool_result" in agent_tools.run_tool(brain, "current_time", {})
    assert "<tool_result" in agent_tools.run_tool(brain, "list_todos", {})
    assert "stats" in agent_tools.run_tool(brain, "run_readonly_command", {"command": "/stats"}).lower()


def test_two_round_tool_call_gives_final_answer(make):
    brain = make([[call("current_time")], [call("list_todos")], ["It is ", "late."]])
    out = "".join(brain.respond(None, "what time is it and what is open?"))
    assert out == "It is late."
    calls = brain.llm.calls
    assert len(calls) == 3 and all(c["tools"] for c in calls)
    last = calls[-1]["messages"]
    roles = [m["role"] for m in last]
    assert roles[-4:] == ["assistant", "tool", "assistant", "tool"]
    assert last[-1]["tool_name"] == "list_todos"
    assert "<tool_result" in last[-1]["content"]
    assert any("Tool call: current_time" in a["text"] for a in brain.activity)


def test_round_cap_forces_plain_final(make):
    rounds = [[call("current_time")]] * agent_tools.MAX_TOOL_ROUNDS + [["done"]]
    brain = make(rounds)
    assert "".join(brain.respond(None, "loop")) == "done"
    assert brain.llm.calls[-1]["tools"] is None


def test_fallback_when_tools_unsupported(make):
    err = OllamaError("Ollama error 400: registry.ollama.ai/library/x does not support tools")
    brain = make([err, ["plain"], ["again"]])
    assert "".join(brain.respond(None, "hi")) == "plain"
    assert brain.llm.calls[0]["tools"] and brain.llm.calls[1]["tools"] is None
    assert "".join(brain.respond(None, "hi2")) == "again"
    assert brain.llm.calls[2]["tools"] is None  # remembered for the session


def test_config_off_uses_plain_path(make):
    brain = make([["x"]], {"agent_tools": False})
    assert "".join(brain.respond(None, "hi")) == "x"
    assert brain.llm.calls[0]["tools"] is None


def test_cancel_mid_loop(make):
    cancel = threading.Event()
    brain = make([[call("current_time")], ["never"]])
    orig = brain.log_activity
    brain.log_activity = lambda *a: (cancel.set(), orig(*a))
    with pytest.raises(Cancelled):
        list(brain.respond(None, "hi", cancel=cancel))
    assert len(brain.llm.calls) == 1


def test_chat_stream_without_tools_is_unchanged(monkeypatch):
    sent = {}
    resp = Response([b'{"message":{"content":"a","tool_calls":[{"function":{"name":"x","arguments":{}}}]}}\n',
                     b'{"done":true}\n'])
    llm = LLM(Config())
    monkeypatch.setattr(llm, "_open", lambda path, payload=None, **k: (sent.update(payload), resp)[1])
    assert list(llm.chat_stream([{"role": "user", "content": "hi"}])) == ["a"]
    assert "tools" not in sent
    resp2 = Response([b'{"message":{"content":"a"}}\n'])
    monkeypatch.setattr(llm, "_open", lambda *a, **k: resp2)
    with pytest.raises(OllamaError, match="cut off"):
        list(llm.chat_stream([{"role": "user", "content": "hi"}]))


def test_chat_stream_surfaces_tool_calls(monkeypatch):
    sent = {}
    resp = Response([b'{"message":{"content":"","tool_calls":[{"function":{"name":"current_time","arguments":{}}}]}}\n',
                     b'{"done":true}\n'])
    llm = LLM(Config())
    monkeypatch.setattr(llm, "_open", lambda path, payload=None, **k: (sent.update(payload), resp)[1])
    out = list(llm.chat_stream([{"role": "user", "content": "t"}], tools=agent_tools.tool_schemas()))
    assert sent["tools"] and len(out) == 1 and isinstance(out[0], ToolCalls)
    assert agent_tools.parse_call(out[0][0]) == ("current_time", {})


def test_chat_with_tools_returns_message(monkeypatch):
    llm = LLM(Config())
    monkeypatch.setattr(llm, "_json", lambda *a, **k: {"message": {"content": "", "tool_calls": [1]}})
    assert llm.chat([], tools=agent_tools.tool_schemas())["tool_calls"] == [1]
    monkeypatch.setattr(llm, "_json", lambda *a, **k: {"message": {"content": "hi"}})
    assert llm.chat([]) == "hi"


def test_empty_answer_after_tool_retries_without_thinking(make):
    brain = make([[call("current_time")], [], ["Final answer"]])
    out = "".join(brain._stream_answer([{"role": "user", "content": "time?"}], None))
    assert out == "Final answer"
    assert brain.llm.calls[-1]["think"] is False


def test_empty_plain_answer_retries_once(make):
    brain = make([[], ["Recovered"]], cfg={"agent_tools": False})
    assert "".join(brain._stream_answer([{"role": "user", "content": "hi"}], None)) == "Recovered"
    assert [c["think"] for c in brain.llm.calls] == [None, False]

@pytest.mark.parametrize("cmd", ["/hw lease 4", "/studio run blender render", "/plan pause p1", "/videoplan a beach",
                                 "/work height width=1920", "/virtual ask x", "/recipe forget x", "/ref PBR",
                                 "/fabric plan x atoms=2", "/quantum r=0.1,0.2", "/ref sources add https://x"])
def test_the_model_may_ask_a_studio_reading_but_never_run_a_job(cmd):
    """A multi-action command is allowlisted with False: only its plain reading words get through."""
    assert agent_tools.check_command(cmd) is None


@pytest.mark.parametrize("cmd", ["/hw status", "/fabric status", "/virtual stats", "/recipe list", "/studio tools",
                                 "/plan status", "/work recent", "/quantum show", "/ref facts PBR"])
def test_the_model_may_read_what_the_studio_stack_knows(cmd):
    name, _args = agent_tools.check_command(cmd)
    assert name in agent_tools.READONLY_COMMANDS
