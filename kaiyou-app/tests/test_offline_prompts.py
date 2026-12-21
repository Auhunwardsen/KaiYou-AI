import threading
from unittest.mock import Mock

import pytest

from kaiyou.brain import Brain
from kaiyou.llm import Cancelled, NOT_RUNNING, OllamaError
from kaiyou.store import Store


@pytest.fixture
def brain(tmp_path):
    store = Store(tmp_path / "nova.db")
    cfg = {"name": "KaiYou", "personality": "", "embed_model": ""}
    llm = Mock()
    llm.embed.side_effect = OllamaError(NOT_RUNNING)
    llm.chat_stream.side_effect = OllamaError(NOT_RUNNING)
    try:
        yield Brain(cfg, store, llm)
    finally:
        store.close()


def test_offline_prompt_returns_attributed_guide_excerpt(brain, tmp_path):
    brain.store.replace_file_chunks(
        str(tmp_path / "GPU_VIDEO.md"), 1,
        ["Enable NVENC encoding in the export settings."],
    )
    answer = "".join(brain.respond(None, "How do I enable NVENC encoding?"))
    assert NOT_RUNNING in answer
    assert "GPU_VIDEO.md" in answer
    assert "> Enable NVENC encoding in the export settings." in answer


def test_offline_prompt_returns_only_named_preferences(brain):
    brain.store.save_preference("beat tempo", "Beat tempo", "145 BPM")
    brain.store.save_preference("tempo", "Tempo", "120 BPM")
    brain.store.save_preference("genre", "Genre", "Drill")
    answer = "".join(brain.respond(None, "What is my beat tempo?"))
    assert "Beat tempo = 145 BPM" in answer
    assert "Drill" not in answer


def test_offline_ask_preserves_missing_model_status(brain):
    error = "Model 'local:latest' isn't installed — run:  ollama pull local:latest"
    brain.llm.chat.side_effect = OllamaError(error)
    brain.store.save_preference("beat tempo", "Beat tempo", "145 BPM")
    assert error in brain.ask("What is my beat tempo?", source="Companion")
    with pytest.raises(OllamaError, match="isn't installed"):
        brain.ask("How far away is Andromeda?")


def test_offline_fallback_does_not_replace_partial_model_answer(brain):
    def interrupted(*args, **kwargs):
        yield "Partial response"
        raise OllamaError(NOT_RUNNING)

    brain.store.save_preference("beat tempo", "Beat tempo", "145 BPM")
    brain.llm.chat_stream.side_effect = interrupted
    # A model's configured name is not the name of a saved preference.
    response = brain.respond(None, "What is my KaiYou beat tempo?")
    assert next(response) == "Partial response"
    with pytest.raises(OllamaError):
        next(response)


def test_cancelled_prompt_does_not_return_local_match(brain):
    brain.store.save_preference("beat tempo", "Beat tempo", "145 BPM")
    cancel = threading.Event()
    cancel.set()
    with pytest.raises(Cancelled):
        list(brain.respond(None, "What is my beat tempo?", cancel=cancel))
