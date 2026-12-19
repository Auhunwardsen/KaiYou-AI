from unittest.mock import Mock

import pytest

from kaiyou import agent_tools
from kaiyou.agent_runtime import llm_executor
from kaiyou.agent_runtime.contracts import TaskOutcome


@pytest.mark.parametrize("args", [None, [], False, "[]", "{", "null", {"extra": 1}])
def test_bad_arguments_never_invoke_no_input_tool(monkeypatch, args):
    handler = Mock()
    monkeypatch.setitem(agent_tools.TOOLS, "current_time", handler)
    call = {"function": {"name": "current_time", "arguments": args}}
    agent_tools.run_tool(None, *agent_tools.parse_call(call))
    handler.assert_not_called()


def test_search_requires_string():
    brain = Mock()
    assert "Refused" in agent_tools.run_tool(brain, "search_memory", {"query": ["bad"]})
    brain.search_items.assert_not_called()
    assert agent_tools.parse_call({"function": {"name": "search_memory", "arguments": '{"query":"hi"}'}}) == (
        "search_memory", {"query": "hi"})


@pytest.mark.parametrize("bad", [7, {"function": []}, {"function": {"name": []}},
                                {"function": {"name": "unknown"}}, {"function": {"name": "search_memory"}}])
def test_executor_checks_whole_batch_before_dispatch(monkeypatch, bad):
    svc = Mock()
    svc.dependency_results.return_value = {}
    svc.chat.return_value = {"tool_calls": [{"function": {"name": "current_time"}}, bad]}
    monkeypatch.setattr(llm_executor._svc, "current_services", lambda: svc)
    task = Mock(task_id="test", permitted_capabilities=agent_tools.tool_names())
    result = llm_executor.LLMAgentExecutor(registry=Mock()).execute(task, None)
    assert result.outcome is TaskOutcome.BLOCKED
    svc.call_capability.assert_not_called()
