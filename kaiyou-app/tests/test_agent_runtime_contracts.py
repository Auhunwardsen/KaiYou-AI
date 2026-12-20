from kaiyou.agent_runtime import (
    AgentPlan,
    AgentRole,
    AgentRoleRegistry,
    AgentTask,
    ContextKind,
    ContextReference,
    SharedContext,
    TaskBudget,
)


def test_role_catalog_covers_supervisor_and_worker_roles():
    roles = {spec.role for spec in AgentRoleRegistry().list()}
    assert roles == set(AgentRole)


def test_task_contract_keeps_shared_context_as_references():
    reference = ContextReference(ContextKind.KNOWLEDGE, "guide:local-audio", provenance="user-import")
    task = AgentTask(
        task_id="task-1",
        objective="Summarize local audio notes",
        role=AgentRole.RESEARCH,
        dependencies=("task-0",),
        context=SharedContext((reference,)),
        permitted_capabilities=frozenset({"knowledge.read"}),
        budget=TaskBudget(max_model_calls=2, max_tool_calls=3, timeout_seconds=30),
    )
    assert task.context.references == (reference,)
    assert task.dependencies == ("task-0",)
    assert task.permitted_capabilities == frozenset({"knowledge.read"})


def test_plan_can_request_extra_roles_with_a_hardware_ceiling():
    plan = AgentPlan(
        plan_id="plan-1",
        objective="Compare independent implementation approaches",
        additional_roles=(AgentRole.RESEARCH, AgentRole.TESTING),
        budget=TaskBudget(max_parallel_agents=2, max_cpu_percent=45, max_ram_mb=4096),
    )
    assert plan.additional_roles == (AgentRole.RESEARCH, AgentRole.TESTING)
    assert plan.budget.max_parallel_agents == 2
