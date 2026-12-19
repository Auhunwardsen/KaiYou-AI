import json
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from kaiyou.live_center import _HubPlacement, _load_placement


@pytest.mark.parametrize("window", ["{}", "broken", "null", '{"geometry": 1}'])
def test_hub_placement_uses_legacy_size(window):
    store = {"hub_window": window, "hub_size": "1250x700"}
    assert _load_placement(SimpleNamespace(kv_get=store.get), "1300x840", [(0, 0, 1600, 900)],
                           (805, 650)) == ("1250x700", False)


def test_hub_placement_recovers_from_disconnected_monitor():
    saved = json.dumps({"geometry": "1300x840+-1500+20", "maximized": True})
    store = SimpleNamespace(kv_get={"hub_window": saved}.get)
    assert _load_placement(store, "1300x840", [(-1600, 0, 1600, 900), (0, 0, 1600, 900)],
                           (805, 650)) == ("1300x840+-1500+20", True)
    assert _load_placement(store, "1300x840", [(0, 0, 1600, 900)],
                           (805, 650)) == ("1300x840+0+20", True)


def test_hub_placement_keeps_normal_bounds_while_maximized(monkeypatch):
    monkeypatch.setattr("kaiyou.winplace.monitor_work_areas", lambda _win: [(0, 0, 2000, 1000)])
    store = SimpleNamespace(kv_get={}.get, kv_set=Mock())
    win = Mock()
    win.state.return_value = "normal"
    win.attributes.return_value = False
    win.geometry.return_value = "1300x840+250+50"
    win.winfo_x.return_value = 250
    win.winfo_y.return_value = 50
    placement = _HubPlacement(SimpleNamespace(win=win, svc=SimpleNamespace(store=store), px=lambda value: value))
    placement.capture()
    win.state.return_value = "zoomed"
    win.geometry.return_value = "2000x1000+0+0"
    placement.capture()
    win.state.return_value = "iconic"
    placement.save()
    key, value = store.kv_set.call_args.args
    assert key == "hub_window"
    assert json.loads(value) == {"geometry": "1300x840+250+50", "maximized": True}


def test_hub_placement_records_monitor_move_while_maximized(monkeypatch):
    monitors = [(-2000, 0, 2000, 1000), (0, 0, 2000, 1000)]
    monkeypatch.setattr("kaiyou.winplace.monitor_work_areas", lambda _win: monitors)
    store = SimpleNamespace(kv_get={}.get, kv_set=Mock())
    win = Mock()
    win.state.return_value = "normal"
    win.attributes.return_value = False
    win.geometry.return_value = "1300x840+250+50"
    win.minsize.return_value = (805, 650)
    placement = _HubPlacement(SimpleNamespace(win=win, svc=SimpleNamespace(store=store), px=lambda value: value))
    placement.capture()
    win.state.return_value = "zoomed"
    win.geometry.return_value = "2000x1000+-2000+0"
    placement.save()
    _, value = store.kv_set.call_args.args
    assert json.loads(value) == {"geometry": "1300x840+-1750+50", "maximized": True}
