
import pytest

from security.authorization.authorization import (
    AuthorizationEngine,
)


class FakeTool:
    def __init__(self, name="test.tool", risk_level="safe"):
        self.name = name
        self.risk_level = risk_level


def test_tool_policy_overrides_risk_default():
    engine = AuthorizationEngine(
        tool_policies={"test.tool": "deny"}
    )

    decision = engine.authorize(FakeTool(risk_level="safe"))

    assert not decision.allowed
    assert not decision.requires_confirmation


def test_confirmation_policy_blocks_execution():
    engine = AuthorizationEngine(
        tool_policies={
            "test.tool": "require_confirmation"
        }
    )

    decision = engine.authorize(FakeTool())

    assert not decision.allowed
    assert decision.requires_confirmation


def test_unknown_risk_is_denied():
    decision = AuthorizationEngine().authorize(
        FakeTool(risk_level="unknown")
    )

    assert not decision.allowed


def test_invalid_policy_is_rejected():
    with pytest.raises(ValueError, match="Invalid policy"):
        AuthorizationEngine(
            tool_policies={"test.tool": "sometimes"}
        )


def test_controlled_default_remains_compatible():
    decision = AuthorizationEngine().authorize(
        FakeTool(risk_level="controlled")
    )

    assert decision.allowed
