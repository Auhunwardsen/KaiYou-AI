from nova import polite


def test_user_busy_reports_fullscreen_and_audio(monkeypatch):
    monkeypatch.setattr(polite, "_notification_state", lambda: 5)
    monkeypatch.setattr(polite, "fullscreen_app", lambda: "game.exe")
    assert "game.exe is fullscreen" == polite.user_busy()
    monkeypatch.setattr(polite, "fullscreen_app", lambda: None)
    monkeypatch.setattr(polite, "running_audio_app", lambda: "fl64.exe")
    assert "fl64.exe" in polite.user_busy() and "audio" in polite.user_busy()
    monkeypatch.setattr(polite, "running_audio_app", lambda: None)
    assert polite.user_busy() is None
    monkeypatch.setattr(polite, "_notification_state", lambda: 3)
    assert "game" in polite.user_busy()


def test_ok_to_work_waits_for_borderless_game(monkeypatch):
    monkeypatch.setattr(polite, "_notification_state", lambda: 5)
    monkeypatch.setattr(polite, "fullscreen_app", lambda: "game.exe")
    polite._cache["t"] = 0
    ok, why = polite.ok_to_work(cache_seconds=0)
    assert not ok and "game.exe is fullscreen" in why
    polite._cache["t"] = 0


def test_fullscreen_app_is_safe_to_call():
    assert polite.fullscreen_app() is None or isinstance(polite.fullscreen_app(), str)
