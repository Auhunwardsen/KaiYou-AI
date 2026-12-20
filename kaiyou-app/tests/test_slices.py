"""One resource policy: one heavy job at a time, whoever asks."""
import threading

import pytest

from kaiyou import slices as S


@pytest.fixture(autouse=True)
def _clean():
    S.reset()
    yield
    S.reset()


def test_one_slice_at_a_time():
    first = S.acquire("fabric:atom-1")
    assert first is not None and first.held
    assert S.acquire("video:frame-0") is None          # somebody else already holds it
    assert S.busy() == "fabric:atom-1"


def test_releasing_hands_the_slice_on():
    first = S.acquire("fabric:atom-1")
    assert S.release(first) is True
    assert S.busy() is None
    second = S.acquire("video:frame-0")
    assert second is not None and second.held


def test_releasing_twice_is_harmless():
    first = S.acquire("x")
    assert S.release(first) is True
    assert S.release(first) is False
    assert S.release(None) is False


def test_the_snapshot_counts_grants_and_refusals():
    a = S.acquire("a")
    S.acquire("b")
    S.release(a)
    snap = S.snapshot()
    assert snap["granted"] == 1 and snap["waits"] == 1 and snap["refused"] == 1
    assert "granted" in S.describe()


def test_waiting_for_the_slice_returns_when_the_holder_lets_go():
    holder = S.acquire("long job")
    got = {}

    def waiter():
        got["ticket"] = S.wait_for("next job", timeout=5.0)

    thread = threading.Thread(target=waiter, daemon=True)
    thread.start()
    thread.join(0.2)
    assert "ticket" not in got                 # still held
    S.release(holder)
    thread.join(5.0)
    assert got.get("ticket") is not None and got["ticket"].held
    S.release(got["ticket"])


def test_an_old_ticket_never_frees_someone_elses_slice():
    old = S.acquire("old")
    S.reset()
    new = S.acquire("new")
    assert S.release(old) is False
    assert S.busy() == "new"
    assert S.release(new) is True


def test_pictures_and_video_stand_in_the_same_line(tmp_path, monkeypatch):
    monkeypatch.setenv("KAIYOU_HOME", str(tmp_path))
    from kaiyou import jobs
    queue = jobs.JobQueue(busy_fn=lambda: None)
    queue.poll = 0.01
    holder = S.acquire("plan:p1")
    seen = []

    def work():
        seen.append(S.busy())
        yield "made"

    run = queue.submit_run("image", "a cat", "/image a cat", work)
    assert "plan:p1 is using the PC" in next(run)
    assert seen == []
    S.release(holder)
    assert list(run) == ["made"]
    assert seen == ["job:1"] and S.busy() is None


def test_a_waiting_job_can_be_cancelled_and_a_failed_one_frees_the_slice(tmp_path, monkeypatch):
    monkeypatch.setenv("KAIYOU_HOME", str(tmp_path))
    from kaiyou import jobs
    queue = jobs.JobQueue(busy_fn=lambda: None)
    queue.poll = 0.01
    holder = S.acquire("plan:p1")
    run = queue.submit_run("image", "a cat", "/image a cat", lambda: "made")
    next(run)
    queue.cancel_job(1)
    assert "cancelled" in "".join(run) and S.busy() == "plan:p1"
    S.release(holder)

    def broken():
        raise RuntimeError("no model")
    with pytest.raises(RuntimeError):
        list(queue.submit_run("image", "a dog", "/image a dog", broken))
    assert S.busy() is None
