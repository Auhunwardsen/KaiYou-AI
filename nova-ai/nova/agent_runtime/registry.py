"""Static catalog of logical roles; dynamic worker creation is not implemented."""

from .roles import DEFAULT_ROLE_SPECS, AgentRole, RoleSpec


class AgentRoleRegistry:
    def __init__(self, specs=DEFAULT_ROLE_SPECS):
        entries = tuple(specs)
        by_role = {spec.role: spec for spec in entries}
        if len(by_role) != len(entries):
            raise ValueError("Agent role definitions must be unique.")
        self._by_role = by_role

    def get(self, role: AgentRole) -> RoleSpec:
        return self._by_role[role]

    def list(self) -> tuple[RoleSpec, ...]:
        return tuple(self._by_role.values())
