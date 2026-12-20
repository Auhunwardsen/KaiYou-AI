from unittest.mock import Mock

import pytest

from kaiyou import preferences
from kaiyou.service import KaiYouService
from kaiyou.store import Store


@pytest.fixture
def service(tmp_path, monkeypatch):
    monkeypatch.setenv("KAIYOU_HOME", str(tmp_path))
    monkeypatch.setattr("kaiyou.service.setup_logging", lambda: None)
    svc = KaiYouService(start_workers=False)
    svc.brain.embed_query = Mock(return_value=None)
    svc.brain.embed_docs = Mock(return_value=[])
    svc.llm.chat_stream = Mock(return_value=iter(["Example answer"]))
    yield svc
    svc.shutdown()


def chat(service, text, conv_id=None):
    events = list(service.chat(conv_id, text))
    assert events[-1]["type"] == "done", events
    return events[0]["conv_id"], "".join(e["text"] for e in events if e["type"] == "token")


def test_teach_edit_use_and_remove_in_same_chat(service):
    conv, output = chat(service, "Teach KaiYou: response style = crisp with diagrams")
    assert "Saved preference" in output
    assert not service.llm.chat_stream.called
    assert service.brain.queue_size() == 0

    _, output = chat(service, "/teach RESPONSE   STYLE = short with one example", conv)
    assert "Saved preference" in output
    assert service.store.preferences() == [("response style", "RESPONSE STYLE", "short with one example")]
    _, output = chat(service, "/preferences", conv)
    assert "short with one example" in output and "crisp with diagrams" not in output

    chat(service, "Explain syncopation", conv)
    messages = service.llm.chat_stream.call_args.args[0]
    assert "short with one example" in messages[0]["content"]
    assert not any("crisp with diagrams" in m["content"] for m in messages)

    _, output = chat(service, "/forget preference response style", conv)
    assert "Removed preference" in output
    messages, _ = service.brain.build_messages(conv, "Explain syncopation again")
    assert not any("short with one example" in m["content"] for m in messages)
    assert any("short with one example" in m["content"] for m in service.conversation(conv)["messages"])


def test_explicit_teaching_routes_and_keeps_values_inert(service):
    chat(service, "Please remember that my default beat tempo is 142 BPM")
    chat(service, "Remember my default beat tempo is 145 BPM")
    chat(service, "Remember that I use an external audio interface")
    chat(service, "/teach sample text = /calc 2 + 2")
    assert not service.llm.chat_stream.called
    assert dict((key, value) for key, _, value in service.store.preferences()) == {
        "default beat tempo": "145 BPM", "sample text": "/calc 2 + 2"}
    assert "external audio interface" in chat(service, "/memories")[1]
    assert preferences.chat_command("Can you remember that I use a USB interface?") is None
    assert preferences.chat_command("Remember my default beat tempo is what?") is None
    assert preferences.chat_command("Quote ‘Teach KaiYou: format = JSON’ in the docs") is None


def test_invalid_values_do_not_replace_preference(service):
    chat(service, "/teach genre = drill")
    assert "1 to 400" in chat(service, "/teach genre =")[1]
    assert "1 to 80" in chat(service, "/teach = trap")[1]
    assert "1 to 400" in chat(service, "/teach genre = " + "trap " * 100)[1]
    assert service.store.preferences() == [("genre", "genre", "drill")]


def test_preferences_are_durable_and_profile_local(tmp_path):
    first = Store(tmp_path / "first" / "nova.db")
    first.save_preference("tempo", "Tempo", "132")
    first.close()
    second = Store(tmp_path / "second" / "nova.db")
    first = Store(tmp_path / "first" / "nova.db")
    try:
        assert first.preferences() == [("tempo", "Tempo", "132")]
        assert second.preferences() == []
    finally:
        first.close()
        second.close()


def test_prompt_prioritizes_relevant_preferences_within_a_budget():
    rows = [(f"setting {i}", f"Setting {i}", "x" * 400) for i in range(15)]
    rows.append(("monitoring volume", "Monitoring volume", "Quiet"))
    prompt = preferences.prompt_text(rows, ["monitoring"])
    assert "Monitoring volume" in prompt.splitlines()[0]
    assert len(prompt) <= 2200
