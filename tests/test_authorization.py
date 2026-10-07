from security.authorization import AuthorizationEngine
from tools.base import Tool


class DummyTool(Tool):
    def __init__(self, risk_level: str) -> None:
        self.name = "test.tool"
        self.description = "Test tool"
        self.risk_level = risk_level

    def execute(self, arguments: dict) -> object:
        raise NotImplementedError


def test_safe_action_is_allowed() -> None:
    engine = AuthorizationEngine()

    decision = engine.authorize(DummyTool("safe"))

    assert decision.allowed is True
    assert decision.requires_confirmation is False


def test_controlled_action_is_allowed() -> None:
    engine = AuthorizationEngine()

    decision = engine.authorize(DummyTool("controlled"))

    assert decision.allowed is True


def test_sensitive_action_requires_confirmation() -> None:
    engine = AuthorizationEngine()

    decision = engine.authorize(DummyTool("sensitive"))

    assert decision.allowed is False
    assert decision.requires_confirmation is True


def test_critical_action_is_blocked() -> None:
    engine = AuthorizationEngine()

    decision = engine.authorize(DummyTool("critical"))

    assert decision.allowed is False


def test_forbidden_action_is_blocked() -> None:
    engine = AuthorizationEngine()

    decision = engine.authorize(DummyTool("forbidden"))

    assert decision.allowed is False


def test_unknown_risk_is_blocked() -> None:
    engine = AuthorizationEngine()

    decision = engine.authorize(DummyTool("unknown"))

    assert decision.allowed is False