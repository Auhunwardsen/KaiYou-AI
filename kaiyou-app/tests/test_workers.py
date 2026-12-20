"""The free local sub-agents: read-only workers that write what they found into the shared HexStore."""
import os

import pytest

from kaiyou import hexstore, workers


class FakeStore:
    def __init__(self, texts=("electric cars are quiet", "solar panels get cheaper")):
        self.texts = list(texts)

    def list_items(self, limit=10):
        return [{"id": i + 1, "text": t} for i, t in enumerate(self.texts)][:limit]


class FakeBrain:
    def __init__(self, texts=("electric cars are quiet", "solar panels get cheaper")):
        self.store = FakeStore(texts)

    def ideas(self):
        return ["an idea"]

    def notes(self):
        return ["a note"]

    def todos(self):
        return []


@pytest.fixture()
def store(tmp_path):
    return hexstore.HexStore(str(tmp_path / "knowledge.hex"))


def test_index_writes_one_record_with_an_author(store):
    sup = workers.WorkerSupervisor(FakeBrain(), store=store, max_workers=1)
    try:
        row = sup.wait(sup.submit("index"), 5)
        assert row["status"] == "done" and row["notes"] == 2
        assert "agent:index:all" in store.keys()
        assert store.log(1)[0]["author"] == workers.WORKER_AUTHOR
        assert store.verify()[0] is True
    finally:
        sup.shutdown()


def test_gaps_lists_what_the_index_does_not_hold_yet(store):
    sup = workers.WorkerSupervisor(FakeBrain(), store=store, max_workers=1)
    try:
        before = sup.wait(sup.submit("gaps"), 5)
        assert before["summary"].startswith("2 of 2")
        sup.wait(sup.submit("index"), 5)
        after = sup.wait(sup.submit("gaps"), 5)
        assert after["summary"].startswith("0 of 2")
    finally:
        sup.shutdown()


def test_survey_counts_knowledge_and_the_shared_store(store):
    sup = workers.WorkerSupervisor(FakeBrain(), store=store, max_workers=1)
    try:
        row = sup.wait(sup.submit("survey"), 5)
        assert "knowledge 2" in row["summary"] and "idea 1" in row["summary"]
    finally:
        sup.shutdown()


def test_search_finds_a_topic_in_knowledge_and_the_shared_store(store):
    sup = workers.WorkerSupervisor(FakeBrain(), store=store, max_workers=1)
    try:
        row = sup.wait(sup.submit("search", "solar"), 5)
        assert row["status"] == "done" and row["notes"] >= 1
        assert "agent:search:solar" in store.keys()
    finally:
        sup.shutdown()


def test_a_busy_owner_makes_the_worker_fail_without_writing(store):
    sup = workers.WorkerSupervisor(FakeBrain(), store=store, busy=lambda: True, max_workers=1)
    try:
        row = sup.wait(sup.submit("index"), 5)
        assert row["status"] == "failed" and "busy" in row["error"]
        assert store.keys() == []
    finally:
        sup.shutdown()


def test_an_unknown_kind_is_refused(store):
    sup = workers.WorkerSupervisor(FakeBrain(), store=store, max_workers=1)
    try:
        with pytest.raises(ValueError):
            sup.submit("nope")
    finally:
        sup.shutdown()


def test_cancel_and_clear_keep_the_queue_bounded(store):
    sup = workers.WorkerSupervisor(FakeBrain(), store=store, max_workers=1)
    try:
        tid = sup.submit("index")
        sup.wait(tid, 5)
        assert sup.cancel("missing") is False
        sup.clear()
        assert sup.snapshot() == []
    finally:
        sup.shutdown()
