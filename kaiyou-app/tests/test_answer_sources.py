from unittest.mock import Mock

import pytest

from kaiyou import commands
from kaiyou.brain import Brain
from kaiyou.llm import OllamaError
from kaiyou.store import Store


@pytest.fixture
def brain(tmp_path):
    store = Store(tmp_path / "nova.db")
    try:
        yield Brain({"name": "KaiYou", "personality": "", "embed_model": ""}, store, Mock())
    finally:
        store.close()


def sources(brain, cid):
    ctx = commands.Ctx(brain.cfg, brain.store, brain.llm, brain, None, cid)
    return "".join(commands.dispatch("/sources", ctx))


def test_sources_are_scoped_and_redacted(brain):
    cid = brain.store.create_conv("first")
    other = brain.store.create_conv("second")
    hit = {"path": r"private\folder\guide.md", "text": "secret"}
    brain.retrieve = Mock(return_value=dict(knowledge=[hit, hit], corrections=[], examples=[],
                                           memories=[dict(id=17, kind="note", text="hidden")]))
    brain._stream_answer = Mock(return_value=["answer"])
    assert "".join(brain.respond(cid, "question")) == "answer"
    result = sources(brain, cid)
    assert result.count("guide.md") == 1 and "Untrusted" in result and "#17" in result
    assert all(word not in result for word in ("private", "folder", "hidden", "secret"))
    assert "No recent answer" in sources(brain, other)
    brain.retrieve.assert_called_once()
    brain._stream_answer.assert_called_once()


def test_sources_follow_offline_answer(brain, tmp_path):
    cid = brain.store.create_conv("offline")
    brain.store.replace_file_chunks(str(tmp_path / "video.md"), 1, ["Enable NVENC encoding."])
    brain.llm.embed.side_effect = OllamaError("offline")
    brain.llm.chat_stream.side_effect = OllamaError("offline")
    list(brain.respond(cid, "NVENC encoding"))
    assert "video.md" in sources(brain, cid)
    brain.store.save_preference("tempo", "Tempo", "120 BPM")
    list(brain.respond(cid, "tempo"))
    assert "No file passages" in sources(brain, cid)
