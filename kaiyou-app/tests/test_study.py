import os
from kaiyou import study
from kaiyou.service import KaiYouService
from kaiyou.markdown_import import import_notes


def test_study_cycle_and_watch(tmp_path, monkeypatch):
    monkeypatch.setenv("KAIYOU_HOME", str(tmp_path/"home"))
    monkeypatch.setattr("kaiyou.service.setup_logging", lambda: None)
    p = tmp_path/"Course notes.md"
    p.write_text("# Audio\n## /learn Tempo\nQ: Preferred tempo?\nA: 142 BPM\n", encoding="utf8")
    svc = KaiYouService(start_workers=False)
    cid = svc.store.create_conv("Study")
    def chat(text):
        return "".join(e["text"] for e in svc.chat(cid, "/learn "+text) if e["type"]=="token")
    try:
        start = chat(str(p))
        assert "Preferred tempo?" in start and "Audio > Tempo" in start, start
        assert "142 BPM" not in start
        assert "Different" in chat("answer 135")
        assert "Tempo" in chat("review")
        assert "Knowledge check" in chat("check 1")
        assert "Correct" in chat("answer 142 bpm")
        assert "1/1 correct" in chat("topics")
        assert "Watching" in chat("watch")
        import_notes(svc, [p])
        assert "1/1 correct" in chat("topics")
        svc.shutdown()
        svc = KaiYouService(start_workers=False)
        assert "1/1 correct" in chat("topic 1")
        p.write_text("## Piano\nQ: Key?\nA: Minor", encoding="utf8")
        os.utime(p, (1800000000, 1800000000))
        study.refresh_watched(svc)
        assert "0/1 correct" in chat("topics")
        assert "Piano" in study.run(svc.store, "book 1")
        assert "Stopped" in chat("unwatch")
        p.write_text("## Updated\nQ: Scale?\nA: Major", encoding="utf8")
        study.refresh_watched(svc)
        assert "Piano" in chat("topics")
        svc.store.delete_source(str(p))
        assert not svc.store.query("SELECT path FROM study")
        assert "Import Markdown or text notes" in chat("topics")
    finally:
        svc.shutdown()


def test_shared_team_persistence_pause_and_refresh(tmp_path, monkeypatch):
    monkeypatch.setenv("KAIYOU_HOME", str(tmp_path/"profile"))
    monkeypatch.setattr("kaiyou.service.setup_logging", lambda: None)
    p = tmp_path/"notebook.md"
    p.write_text("## Bass\nGroove defines the rhythm of bass patterns.\n## Drums\nGroove connects every percussion pattern.", encoding="utf8")
    svc = KaiYouService(start_workers=False)
    try:
        import_notes(svc, [p])
        store = svc.store
        store.kv_set("hub_layout", '{"Local learners":"Paused"}')
        assert "paused" in study.run(store, "team")
        store.kv_set("hub_layout", '{"Local learners":"20 slots"}')
        report = study.run(store, "team")
        assert "2 local jobs" in report and "Compare topic 2 on groove" in report
        assert "Compare topic 1 on groove" in study.run(store, "shared", "another")
        import_notes(svc, [p])
        assert "Saved shared notes" in study.run(store, "team")
        p.write_text("## New material\nSound design involves multiple layers.", encoding="utf8")
        import_notes(svc, [p])
        assert "Choose Run team" in study.run(store, "shared")
        assert "New material" in study.run(store, "team")
        store.delete_source(str(p))
        assert "Import Markdown" in study.run(store, "shared")
    finally:
        svc.shutdown()
