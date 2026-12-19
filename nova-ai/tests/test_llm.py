import pytest

from nova.llm import LLM, OllamaError


class Config:
    def get(self, key):
        return {"ollama_url": "http://127.0.0.1:11434", "num_ctx": 1024, "keep_alive": "5m"}[key]

    def active_model(self):
        return "test-model"


class Response:
    def __init__(self, lines):
        self.lines = lines
        self.closed = False

    def __iter__(self):
        return iter(self.lines)

    def close(self):
        self.closed = True


def test_chat_stream_requires_ollama_done_marker(monkeypatch):
    response = Response([
        b'{"message":{"content":"partial"}}\n',
        b'{"message":{"content":" answer"}}\n',
    ])
    llm = LLM(Config())
    monkeypatch.setattr(llm, "_open", lambda *args, **kwargs: response)

    stream = llm.chat_stream([{"role": "user", "content": "hello"}])
    assert next(stream) == "partial"
    assert next(stream) == " answer"
    with pytest.raises(OllamaError, match="ended before the answer was complete"):
        next(stream)
    assert response.closed


def test_chat_stream_accepts_done_marker(monkeypatch):
    response = Response([
        b'{"message":{"content":"complete"}}\n',
        b'{"done":true}\n',
    ])
    llm = LLM(Config())
    monkeypatch.setattr(llm, "_open", lambda *args, **kwargs: response)

    assert list(llm.chat_stream([{"role": "user", "content": "hello"}])) == ["complete"]
    assert response.closed