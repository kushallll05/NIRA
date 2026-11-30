
from dataclasses import dataclass

from core.paths import resolve_resource
from tools.base import Tool

import json
from pathlib import Path


@dataclass
class AuthorizationDecision:
    allowed: bool
    requires_confirmation: bool = False
    reason: str = ""


class AuthorizationEngine:
    """
    Central authorization policy for Nira tools.

    Per-tool policies override risk-level defaults.
    Supported policies: allow, require_confirmation, deny.
    """

    VALID_POLICIES = {
        "allow",
        "require_confirmation",
        "deny",
    }

    DEFAULT_POLICIES = {
        "safe": "allow",
        "controlled": "allow",
        "sensitive": "require_confirmation",
        "critical": "deny",
        "forbidden": "deny",
    }

    def __init__(
        self,
        risk_policies: dict[str, str] | None = None,
        tool_policies: dict[str, str] | None = None,
    ) -> None:
        self.risk_policies = self.DEFAULT_POLICIES.copy()
        self.tool_policies = {}

        if risk_policies:
            self._validate_policies(risk_policies)
            self.risk_policies.update(risk_policies)

        if tool_policies:
            self._validate_policies(tool_policies)
            self.tool_policies.update(tool_policies)


    def _validate_policies(
        self,
        policies: dict[str, str],
    ) -> None:
        for name, policy in policies.items():
            if not isinstance(name, str) or not name.strip():
                raise ValueError(
                    "Policy names must be non-empty strings."
                )

            if not isinstance(policy, str) or policy not in self.VALID_POLICIES:
                raise ValueError(
                    f"Invalid policy '{policy}' for '{name}'. "
                    f"Choose from {sorted(self.VALID_POLICIES)}."
                )


    def authorize(self, tool: Tool) -> AuthorizationDecision:
        tool_name = tool.name
        risk_level = getattr(tool, "risk_level", "unknown")
        risk = (
            risk_level.lower()
            if isinstance(risk_level, str)
            else "unknown"
        )

        policy = self.tool_policies.get(
            tool_name,
            self.risk_policies.get(risk, "deny"),
        )

        if policy == "allow":
            return AuthorizationDecision(
                allowed=True,
                reason=f"Tool '{tool_name}' allowed by policy.",
            )

        if policy == "require_confirmation":
            return AuthorizationDecision(
                allowed=False,
                requires_confirmation=True,
                reason=f"Tool '{tool_name}' requires user confirmation.",
            )

        return AuthorizationDecision(
            allowed=False,
            reason=f"Tool '{tool_name}' denied by policy.",
        )


    @classmethod
    def from_file(
        cls,
        path: str | Path = "config/permissions.json",
    ) -> "AuthorizationEngine":
        config_path = Path(path)
        if not config_path.is_file():
            config_path = resolve_resource(path)

        with config_path.open("r", encoding="utf-8") as file:
            config = json.load(file)

        if not isinstance(config, dict):
            raise ValueError("Permission configuration must be a JSON object.")

        risk_policies = config.get("risk_policies", {})
        tool_policies = config.get("tool_policies", {})

        if not isinstance(risk_policies, dict):
            raise ValueError("'risk_policies' must be an object.")

        if not isinstance(tool_policies, dict):
            raise ValueError("'tool_policies' must be an object.")

        return cls(
            risk_policies=risk_policies,
            tool_policies=tool_policies,
        )

