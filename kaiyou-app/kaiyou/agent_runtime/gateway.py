"""Capability gateway: calls only what a task permits, and only read-only capabilities for now.

Everything else is refused with CapabilityBlocked ("blocked, needs the owner's yes"). `lookup_capability` is the one
place that decides what exists and is allowed; commands also require a read-only registry entry.
"""

from collections.abc import Mapping


class CapabilityBlocked(Exception):
    """A capability was refused. The task is reported as blocked until the owner agrees."""

    def __init__(self, capability, detail=""):
        self.capability = capability
        self.reason = f"blocked, needs the owner's yes: {capability}" + (f" ({detail})" if detail else "")
        super().__init__(self.reason)


def lookup_capability(name):
    """Return fn(brain, arguments) -> text for a read-only capability, or None when it is not allowed.

    Tool schemas come from agent_tools. Command calls also check the capability registry."""
    from kaiyou import agent_tools
    if name == "run_readonly_command":
        def dispatch(brain, args):
            from kaiyou.capabilities import get_registry
            parsed = agent_tools.check_command(args.get("command"))
            cap = get_registry(window=False).get(parsed[0]) if parsed else None
            if not cap or cap.effect != "read" or cap.source not in ("core", "builtin"):
                raise CapabilityBlocked(name, "not a registered read-only command")
            return agent_tools.run_tool(brain, name, args)
        return dispatch
    if name in agent_tools.TOOLS:
        return lambda brain, args: agent_tools.run_tool(brain, name, args)
    return None


def readonly_capability_names():
    from kaiyou import agent_tools
    return tuple(agent_tools.TOOLS)


class ReadOnlyGateway:
    def __init__(self, brain=None, lookup=lookup_capability):
        self.brain = brain
        self._lookup = lookup

    def invoke(self, task, capability, arguments: Mapping):
        if capability not in task.permitted_capabilities:
            raise CapabilityBlocked(capability, "not permitted for this task")
        fn = self._lookup(capability)
        if fn is None:
            raise CapabilityBlocked(capability, "not a read-only capability")
        if not isinstance(arguments, Mapping):
            raise CapabilityBlocked(capability, "arguments must be a mapping")
        return fn(self.brain, dict(arguments))
