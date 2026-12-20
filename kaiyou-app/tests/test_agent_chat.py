from types import SimpleNamespace

import pytest

from kaiyou.agent_runtime import CapabilityBlocked, ReadOnlyGateway
from kaiyou.agent_runtime.chat import Team
from kaiyou.service import KaiYouService


@pytest.fixture
def svc(tmp_path, monkeypatch):
    from kaiyou import polite
    monkeypatch.setattr(polite, "user_busy", lambda: None)
    app = KaiYouService(home=str(tmp_path), start_workers=False)
    monkeypatch.setattr(app.llm, "is_up", lambda **kw: False)
    yield app
    app.shutdown()


def ask(svc, command):
    return "".join(event.get("text", "") for event in svc.chat(None, command))


def test_shared_results_and_restart(svc, monkeypatch):
    prompts = []
    def reply(messages, **kwargs):
        prompts.append(messages[-1]["content"])
        return "verified example"
    monkeypatch.setattr(svc.llm, "chat", reply)
    assert "Queued 3" in ask(svc, "/team run research,testing | check this")
    runtime = svc.team.runtime
    assert svc.team.pool.model is svc.llm and svc.team.pool.slots == 1
    pid = runtime.latest_plan()
    assert runtime.wait(pid)
    assert prompts[-1].count("verified example") == 2
    assert ask(svc, "/team status").count("completed") == 3
    assert svc.team.pool.leases_granted == 3
    svc.team.close()
    svc.team = Team(svc.brain)
    assert "verified example" in ask(svc, "/team status " + pid)


def test_capacity_and_cancel(svc, monkeypatch):
    from kaiyou import polite
    monkeypatch.setattr(polite, "user_busy", lambda: "busy")
    assert "Use /team" in ask(svc, "/team run imaginary | check")
    for _ in range(5):
        assert "Queued 3" in ask(svc, "/team run testing,creative | test")
    assert "15" in ask(svc, "/team run testing | overflow")
    pid = svc.team.runtime.latest_plan()
    assert "Cancellation requested" in ask(svc, "/team cancel " + pid)
    assert "cancelled" in ask(svc, "/team status " + pid)
    assert "Queued 1" in ask(svc, "/team run testing | retry")


def test_empty_model_answer_fails(svc, monkeypatch):
    monkeypatch.setattr(svc.llm, "chat", lambda *a, **kw: "")
    ask(svc, "/team run research | check")
    runtime = svc.team.runtime
    assert runtime.wait(runtime.latest_plan())
    assert "failed" in ask(svc, "/team status")


def test_gateway_rechecks_registry(svc, monkeypatch):
    from kaiyou import capabilities
    gateway = ReadOnlyGateway(svc.brain)
    task = SimpleNamespace(permitted_capabilities={"run_readonly_command"})
    monkeypatch.setattr(capabilities, "get_registry", lambda **kw: {})
    with pytest.raises(CapabilityBlocked):
        gateway.invoke(task, "run_readonly_command", {"command": "/stats"})
