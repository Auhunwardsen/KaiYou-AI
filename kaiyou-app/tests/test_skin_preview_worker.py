"""Headless preview isolation and recovery."""
import queue
from unittest.mock import Mock

import pytest

from kaiyou import genclient
from kaiyou import skinstudio as studio


@pytest.fixture
def preview(tmp_path, monkeypatch):
    monkeypatch.setenv("KAIYOU_HOME", str(tmp_path))
    monkeypatch.setenv("KAIYOU_GEN_WORKER", "process")
    client = studio._PreviewClient(queue.Queue())
    try:
        yield client
    finally:
        client.close()


def test_start_failure_falls_back_once(preview, monkeypatch):
    start = Mock(side_effect=OSError("unavailable"))
    monkeypatch.setattr(genclient.WorkerClient, "start", start)
    preview.local.render = Mock(return_value="frame")
    assert preview.request({}) == preview.request({}) == "frame"
    start.assert_called_once()
    assert "local" in preview.messages.get_nowait()[1]


def test_hung_worker_releases_busy_without_local_replay(preview):
    preview.client = Mock()
    preview.client.request.side_effect = genclient.WorkerHung("timeout")
    preview.local.render = Mock()
    window = Mock(_alive=True, _req={"id": 1}, q=queue.Queue())

    def wake(timeout):
        if window._req is None:
            window._alive = False
    window._ev.wait.side_effect = wake

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(studio, "_PreviewClient", lambda messages: preview)
        studio.SkinStudio._worker(window)
    assert not window._busy
    assert "timeout" in window.q.get_nowait()[1]
    preview.local.render.assert_not_called()


@pytest.mark.skipif(studio.Image is None, reason="requires Pillow")
def test_process_restart(preview, tmp_path):
    req = dict(id=1, revision=0, size=64, doc=studio.sk.new_doc("test"), mesh=None,
               folder=str(tmp_path), view="color", wear=0, fast=True)
    frame = preview.request(req)[0][2]
    assert frame.size == (64, 64)
    preview.client.proc.kill()
    preview.client.proc.wait(timeout=10)
    assert preview.request(req)[0][2].tobytes() == frame.tobytes()
    assert preview.client.starts == 2


@pytest.mark.skipif(studio.sk.np is None or studio.Image is None, reason="requires numpy and Pillow")
def test_3d_scene_restored_after_restart(preview):
    mesh = studio.sk.prepare_mesh3d(dict(v=[(-1, -1, 0), (1, -1, 0), (0, 1, 0)], vt=[(0, 0)],
                                         tris=[(0, 1, 2, 0, 0, 0)]))
    tex = studio.sk.np.zeros((64, 64, 3), dtype="float32")
    req = dict(scene=(mesh, tex, None), yaw=0, pitch=0, w=120, h=90, pearl_scale=0, dragging=False)
    frame, _ = preview.request(req)
    assert frame.size == (120, 90)
    preview.client.proc.kill()
    preview.client.proc.wait(timeout=10)
    assert preview.request(req)[0].tobytes() == frame.tobytes()
