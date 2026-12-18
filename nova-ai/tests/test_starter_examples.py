import shutil
from pathlib import Path
from nova.service import NovaService


def test_optional_user_plugin_and_markdown_sample(tmp_path, monkeypatch):
    monkeypatch.setenv("NOVA_HOME", str(tmp_path))
    monkeypatch.setattr("nova.service.setup_logging", lambda: None)
    samples = Path(__file__).resolve().parents[2] / "Samples"
    svc = NovaService(start_workers=False)
    def ask(question):
        return "".join(e["text"] for e in svc.chat(None, question) if e["type"] == "token")
    try:
        shutil.copyfile(samples/"Extensions"/"bartime.py", tmp_path/"plugins"/"bartime.py")
        ask("/plugin reload")
        assert "16.00 seconds" in ask("/bartime 120 8")
        assert "Enter tempo" in ask("/bartime 0 8")
        from nova.markdown_import import import_notes
        import_notes(svc, [samples/"Research notes.md"])
        answer = ask("/research local pocketgroove")
        assert "142 BPM" in answer and "Research notes" in answer
    finally:
        svc.shutdown()
