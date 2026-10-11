
from security.authorization.authorization import (
    AuthorizationEngine,
)


class FakeTool:
    name = "test.tool"
    risk_level = "safe"


def test_safe_tool_is_allowed():
    decision = AuthorizationEngine().authorize(FakeTool())

    assert decision.allowed is True
    assert decision.requires_confirmation is False


def test_controlled_tool_is_allowed():
    tool = FakeTool()
    tool.risk_level = "controlled"

    decision = AuthorizationEngine().authorize(tool)

    assert decision.allowed is True


def test_sensitive_tool_requires_confirmation():
    tool = FakeTool()
    tool.risk_level = "sensitive"

    decision = AuthorizationEngine().authorize(tool)

    assert decision.allowed is False
    assert decision.requires_confirmation is True


def test_critical_tool_is_blocked():
    tool = FakeTool()
    tool.risk_level = "critical"

    decision = AuthorizationEngine().authorize(tool)

    assert decision.allowed is False


def test_forbidden_tool_is_blocked():
    tool = FakeTool()
    tool.risk_level = "forbidden"

    decision = AuthorizationEngine().authorize(tool)

    assert decision.allowed is False


def test_unknown_risk_level_is_blocked():
    tool = FakeTool()
    tool.risk_level = "unknown"

    decision = AuthorizationEngine().authorize(tool)

    assert decision.allowed is False
