"""End to end proof of the learning loop: chat turn -> extracted -> stored -> retrieved -> in the prompt."""
import os
import sys
import time

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))

import mock_ollama  # noqa: E402

from kaiyou.brain import Brain  # noqa: E402
from kaiyou.config import Config  # noqa: E402
from kaiyou.llm import OllamaError  # noqa: E402
from kaiyou.store import Store  # noqa: E402


class ScriptedLLM:
    """Stands in for Ollama: scripted learner answers, deterministic embeddings (or none)."""

    def __init__(self, ops_for=None, embeddings=True):
        self.ops_for = ops_for or (lambda prompt: [])
        self.embeddings = embeddings
        self.chats = []

    def is_up(self, max_age=5.0):
        return True

    def embed(self, texts, model=None):
        if not self.embeddings:
            raise OllamaError('model "nomic-embed-text" not found')
        return [mock_ollama.fake_embed(t) for t in texts]

    def chat(self, messages, model=None, format=None, options=None, timeout=600, tools=None):
        self.chats.append(messages)
        if format == "json":
            return '{"operations": %s}' % __import__("json").dumps(self.ops_for(messages[-1]["content"]))
        return "ok"

    def chat_stream(self, messages, **kw):
        self.chats.append(messages)
        yield "ok"

    def unload(self, model=None):
        pass


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("KAIYOU_HOME", str(tmp_path))
    cfg = Config()
    store = Store(str(tmp_path / "data" / "nova.db"))
    made = []

    def build(llm):
        b = Brain(cfg, store, llm)
        b.delay = 0.0
        made.append(b)
        return b
    yield cfg, store, build
    for b in made:
        b.shutdown()
    store.close()


def _learn_turn(brain, text, reply="Sure."):
    brain.queue_exchange(None, text, reply)
    brain._process_queue()


def _system_prompt(msgs):
    return msgs[0]["content"]


@pytest.mark.parametrize("embeddings", [True, False])
def test_fact_is_learned_stored_retrieved_and_injected(env, embeddings):
    cfg, store, build = env
    llm = ScriptedLLM(lambda p: [{"op": "add", "kind": "memory", "importance": 4,
                                  "text": "User keeps three cats named Miso, Tofu and Nori"}]
                      if "cats" in p else [], embeddings=embeddings)
    brain = build(llm)
    _learn_turn(brain, "my three cats are called Miso, Tofu and Nori")
    facts = store.list_items("memory")
    assert [f["text"] for f in facts] == ["User keeps three cats named Miso, Tofu and Nori"]
    # a later, related question
    msgs, used = brain.build_messages(None, "what are my cats called again?")
    prompt = _system_prompt(msgs)
    assert "Miso, Tofu and Nori" in prompt
    assert used == [facts[0]["id"]]


def test_unrelated_question_does_not_inject_the_fact(env):
    cfg, store, build = env
    brain = build(ScriptedLLM(embeddings=False))
    brain.add_item("memory", "User keeps three cats named Miso, Tofu and Nori")
    msgs, _ = brain.build_messages(None, "how do I convert a pdf to docx")
    assert "Miso" not in _system_prompt(msgs)


def test_learning_survives_embed_model_missing_then_embeds_later(env):
    cfg, store, build = env
    llm = ScriptedLLM(lambda p: [{"op": "add", "kind": "memory", "text": "User prefers dark themes in editors"}],
                      embeddings=False)
    brain = build(llm)
    _learn_turn(brain, "I always use dark themes in my editors")
    assert len(store.items_missing_embedding()) == 1
    llm.embeddings = True
    brain._embed_fail_until = 0
    brain._reembed_missing()
    assert store.items_missing_embedding() == []


def test_exact_duplicate_is_reinforced_not_duplicated_without_embeddings(env):
    cfg, store, build = env
    brain = build(ScriptedLLM(embeddings=False))
    a, created = brain.add_item("memory", "User likes green tea")
    b, created2 = brain.add_item("memory", "user likes green tea.")
    assert created and not created2 and a == b
    assert len(store.list_items("memory")) == 1


def test_learner_failure_keeps_exchange_queued_and_worker_recovers(env):
    cfg, store, build = env
    state = {"fail": True}

    def ops(p):
        if state["fail"]:
            raise OllamaError("down")
        return [{"op": "add", "kind": "memory", "text": "User studies mechanical engineering"}]
    brain = build(ScriptedLLM(ops))
    brain.queue_exchange(None, "I study mechanical engineering", "Nice")
    brain._process_queue()
    assert brain.queue_size() == 1 and store.list_items("memory") == []
    state["fail"] = False
    brain._process_queue()
    assert brain.queue_size() == 0 and len(store.list_items("memory")) == 1


def test_background_thread_runs_the_loop(env):
    cfg, store, build = env
    llm = ScriptedLLM(lambda p: [{"op": "add", "kind": "memory", "text": "User lives in a small apartment"}])
    brain = build(llm)
    brain.idle_after = 3600
    brain.start()
    brain.queue_exchange(None, "I live in a small apartment", "ok")
    deadline = time.time() + 10
    while time.time() < deadline and not store.list_items("memory"):
        time.sleep(0.1)
    assert store.list_items("memory"), "background learner never stored the fact"


# ---------------------------------------------------------------- corrections and forgetting
def test_correction_replaces_the_old_fact_instead_of_duplicating(env):
    cfg, store, build = env
    brain = build(ScriptedLLM(lambda p: [{"op": "add", "kind": "memory", "text": "User's favorite color is green"}]))
    brain.add_item("memory", "User's favorite color is blue", meta={"source": "auto"})
    brain.add_item("memory", "User owns a bicycle", meta={"source": "auto"})
    _learn_turn(brain, "Actually my favorite color is green")
    texts = sorted(i["text"] for i in store.list_items("memory"))
    assert texts == ["User owns a bicycle", "User's favorite color is green"]


def test_without_a_correction_cue_both_facts_stay(env):
    cfg, store, build = env
    brain = build(ScriptedLLM(lambda p: [{"op": "add", "kind": "memory", "text": "User's second favorite color is green"}]))
    brain.add_item("memory", "User's favorite color is blue")
    _learn_turn(brain, "My second favorite color is green")
    assert len(store.list_items("memory")) == 2


def test_update_op_on_a_shown_item_replaces_text(env):
    cfg, store, build = env
    brain = build(ScriptedLLM(embeddings=False))
    rid, _ = brain.add_item("memory", "User lives in Berlin")
    brain.llm.ops_for = lambda p: [{"op": "update", "id": rid, "text": "User lives in Lisbon"}]
    _learn_turn(brain, "I live in Lisbon now, not Berlin")
    assert [i["text"] for i in store.list_items("memory")] == ["User lives in Lisbon"]
    assert store.find_exact("memory", "user lives in lisbon.")  # norm column follows the update
    assert store.find_exact("memory", "User lives in Berlin") is None


@pytest.mark.parametrize("embeddings", [True, False])
def test_forget_request_removes_the_matching_fact_without_the_model(env, embeddings):
    cfg, store, build = env
    llm = ScriptedLLM(lambda p: pytest.fail("the model must not be needed to forget"), embeddings=embeddings)
    brain = build(llm)
    brain.add_item("memory", "User's favorite color is blue")
    brain.add_item("memory", "User owns a bicycle")
    brain.queue_exchange(None, "please forget my favorite color", "ok")
    assert [i["text"] for i in store.list_items("memory")] == ["User owns a bicycle"]
    assert brain.queue_size() == 0  # not queued for the learner either


def test_forget_request_with_no_match_changes_nothing(env):
    cfg, store, build = env
    brain = build(ScriptedLLM(embeddings=False))
    brain.add_item("memory", "User owns a bicycle")
    brain.queue_exchange(None, "forget quantum chromodynamics", "ok")
    assert len(store.list_items("memory")) == 1


# ---------------------------------------------------------------- fading
def test_unused_learned_facts_fade_but_user_facts_do_not(env):
    cfg, store, build = env
    brain = build(ScriptedLLM(embeddings=False))
    old = time.time() - 900 * 86400
    a, _ = brain.add_item("memory", "User tried the Zeta editor once", meta={"source": "auto"})
    b, _ = brain.add_item("memory", "User wrote the Omega notes", meta={"source": "user"})
    store.execute("UPDATE items SET created=?, last_used=? WHERE id IN (?,?)", (old, old, a, b))
    assert store.strength(store.get_item(a)) < store.FORGET_BELOW
    assert store.strength(store.get_item(b)) == 1.0
    report = store.maintain()
    assert report["faded"] == 1 and store.get_item(a) is None and store.get_item(b)


def test_recently_used_fact_outranks_a_stale_one(env):
    cfg, store, build = env
    brain = build(ScriptedLLM(embeddings=False))
    old = time.time() - 700 * 86400
    a, _ = brain.add_item("memory", "User drinks tea in the morning", meta={"source": "auto"})
    store.execute("UPDATE items SET created=?, last_used=? WHERE id=?", (old, old, a))
    b, _ = brain.add_item("memory", "User drinks coffee in the morning", meta={"source": "auto"})
    hits = store.keyword_search_items("what does the user drink in the morning", k=2)
    assert [h["id"] for h in hits][0] == b


# ---------------------------------------------------------------- reference files
@pytest.mark.parametrize("embeddings", [True, False])
def test_taught_file_reaches_the_prompt(env, tmp_path, embeddings):
    cfg, store, build = env
    brain = build(ScriptedLLM(embeddings=embeddings))
    note = tmp_path / "ref" / "handbook.md"
    note.parent.mkdir()
    note.write_text("# Onboarding\n\nThe quarterly zephyr audit is held in room 12B every March.\n", encoding="utf-8")
    ok, _ = brain.learn(str(note))
    assert ok
    deadline = time.time() + 10
    while time.time() < deadline and (brain.job or {}).get("state") == "running":
        time.sleep(0.05)
    assert brain.job["state"] == "done", brain.job
    msgs, _ = brain.build_messages(None, "where is the zephyr audit held?")
    prompt = _system_prompt(msgs)
    assert "room 12B" in prompt and "handbook.md" in prompt
