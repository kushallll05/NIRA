from dataclasses import dataclass

from tools.base import Tool


@dataclass
class AuthorizationDecision:
    allowed: bool
    requires_confirmation: bool = False
    reason: str = ""


class AuthorizationEngine:
    """
    Decides whether a tool is allowed to execute.

    This is the first security boundary between Nira's
    decision-making and real-world actions.
    """

    def authorize(self, tool: Tool) -> AuthorizationDecision:
        risk = tool.risk_level.lower()

        if risk == "safe":
            return AuthorizationDecision(
                allowed=True,
                reason="Safe action allowed.",
            )

        if risk == "controlled":
            return AuthorizationDecision(
                allowed=True,
                reason="Controlled action allowed within tool boundaries.",
            )

        if risk == "sensitive":
            return AuthorizationDecision(
                allowed=False,
                requires_confirmation=True,
                reason="User confirmation required.",
            )

        if risk == "critical":
            return AuthorizationDecision(
                allowed=False,
                reason="Critical action requires explicit authentication.",
            )

        if risk == "forbidden":
            return AuthorizationDecision(
                allowed=False,
                reason="Forbidden action blocked.",
            )

        return AuthorizationDecision(
            allowed=False,
            reason=f"Unknown risk level blocked: {tool.risk_level}",
        )