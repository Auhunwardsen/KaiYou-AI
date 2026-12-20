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
