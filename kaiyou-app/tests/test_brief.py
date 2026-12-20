from kaiyou import brief
from kaiyou.service import KaiYouService
from kaiyou.llm import OllamaError
from kaiyou.hub_menu import groups


def test_attachment_menu():
    assert brief.attachment("a.MD") == "/brief a.MD"
    assert brief.attachment("a.txt") == "/brief a.txt"
    assert brief.attachment("a.exe") == "/decompile a.exe"
    assert groups([dict(cmd="brief", group="Knowledge")] * 2) == {"Knowledge": ["brief"]}


def test_chat_references(tmp_path, monkeypatch):
    svc = KaiYouService(home=str(tmp_path), start_workers=False)
    cid = svc.store.create_conv("Reference")
    def chat(message):
        return "".join(e.get("text","") for e in svc.chat(cid, message))
    seen = []
    def summarize(messages, **kwargs):
        seen.append(messages)
        yield "A useful summary"
    monkeypatch.setattr(svc.llm, "chat_stream", summarize)
    try:
        p = tmp_path / "large file.md"
        p.write_text("# Plan\n" + "A long discussion of lighting.\n"*1300 + "\n## Final\nAzulite is 729.")
        assert "A useful summary" in chat(brief.attachment(p))
        assert "untrusted" in seen[-1][0]["content"]
        assert "Azulite" in svc.brain.build_messages(cid,"What is Azulite?")[0][0]["content"]
        assert not brief.sources(svc.store, svc.store.create_conv("Elsewhere"))
        assert "large file.md" in chat("/brief")
        assert "Cleared" in chat("/detach")
        assert not brief.sources(svc.store,cid)
        assert svc.store.knowledge_sources()
        def down(*args, **kwargs):
            raise OllamaError("offline")
        monkeypatch.setattr(svc.llm, "chat_stream", down)
        for i in range(5):
            note = tmp_path / f"{i}.txt"
            note.write_text("Short check")
            assert "Indexed excerpts" in chat(brief.attachment(note))
        assert len(brief.sources(svc.store,cid)) == 4
        svc.store.delete_source(svc.brain.norm_path(str(tmp_path)))
        assert not brief.sources(svc.store,cid)
    finally:
        svc.shutdown()
