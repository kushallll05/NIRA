import time
import pytest

from core.events.bus import EventBus
from core.events.types import (
    SECURITY_APPROVAL_REQUESTED,
    SECURITY_AUTHORIZED,
    SECURITY_DENIED,
)
from guardian.audit.logger import AuditLogger
from security.authorization.approval import ApprovalManager, ApprovalStatus
from security.authorization.authorization import AuthorizationEngine
from tools.base import Tool
from tools.executor import ToolExecutor
from tools.registry import ToolRegistry
from tools.result import ToolResult


class DummyTool(Tool):
    name = "dummy.tool"
    description = "Dummy tool for security testing."
    risk_level = "safe"

    def execute(self, arguments):
        return ToolResult(success=True, tool_name=self.name, data=arguments)


class SensitiveDummyTool(Tool):
    name = "dummy.sensitive"
    description = "Sensitive dummy tool."
    risk_level = "sensitive"

    def execute(self, arguments):
        return ToolResult(success=True, tool_name=self.name, data=arguments)


class CriticalDummyTool(Tool):
    name = "dummy.critical"
    description = "Critical dummy tool."
    risk_level = "critical"

    def execute(self, arguments):
        return ToolResult(success=True, tool_name=self.name, data=arguments)


class TestApprovalExpirationAndRevocation:
    def test_approval_expires_after_ttl(self):
        manager = ApprovalManager()
        req = manager.request("dummy.tool", {"x": 1}, ttl_seconds=0.05)
        assert req.status == ApprovalStatus.PENDING

        time.sleep(0.08)
        checked = manager.get(req.request_id)
        assert checked.status == ApprovalStatus.EXPIRED

        with pytest.raises(ValueError):
            manager.decide(req.request_id, approved=True)

    def test_approval_can_be_revoked(self):
        manager = ApprovalManager()
        req = manager.request("dummy.tool", {"x": 1})
        revoked = manager.revoke(req.request_id)
        assert revoked.status == ApprovalStatus.REVOKED
        assert manager.get(req.request_id).status == ApprovalStatus.REVOKED

        with pytest.raises(ValueError):
            manager.decide(req.request_id, approved=True)

    def test_cancel_all_pending(self):
        manager = ApprovalManager()
        r1 = manager.request("dummy.tool", {"a": 1})
        r2 = manager.request("dummy.tool", {"b": 2})
        count = manager.cancel_all_pending()
        assert count == 2
        assert manager.get(r1.request_id).status == ApprovalStatus.REVOKED
        assert manager.get(r2.request_id).status == ApprovalStatus.REVOKED


class TestAuditLogger:
    def test_secret_redaction(self):
        logger = AuditLogger()
        raw = {
            "user": "alice",
            "password": "supersecretpassword",
            "api_key": "sk-1234567890abcdef",
            "nested": {
                "auth_token": "token123",
                "normal": "value",
                "success": True,
                "count": 3,
                "note": None,
            },
            "header": "Bearer abcdef1234567890xyz",
        }
        entry = logger.log("test.event", "TestComponent", data=raw)
        redacted = entry["data"]
        assert redacted["password"] == "[REDACTED]"
        assert redacted["api_key"] == "[REDACTED]"
        assert redacted["nested"]["auth_token"] == "[REDACTED]"
        assert redacted["nested"]["normal"] == "value"
        assert redacted["nested"]["success"] is True
        assert redacted["nested"]["count"] == 3
        assert redacted["nested"]["note"] is None
        assert "[REDACTED]" in redacted["header"]
        assert "supersecretpassword" not in str(redacted)

    def test_logger_bounded_and_query(self):
        logger = AuditLogger(max_records=3)
        logger.log("event.a", "C1")
        logger.log("event.b", "C2")
        logger.log("event.a", "C1")
        logger.log("event.c", "C3")

        records = logger.get_records()
        assert len(records) == 3
        a_records = logger.get_records(event_type="event.a")
        assert len(a_records) == 1


class TestToolExecutorSecurityBoundary:
    def test_emergency_stop_blocks_execution(self):
        registry = ToolRegistry()
        tool = DummyTool()
        registry.register(tool)

        stopped = True
        executor = ToolExecutor(
            registry=registry,
            authorization=AuthorizationEngine(),
            emergency_stop_check=lambda: stopped,
        )

        result = executor.execute("dummy.tool", {"arg": 1})
        assert not result.success
        assert result.data["authorization_status"] == "emergency_stop_blocked"

    def test_emergency_stop_blocks_approved_execution(self):
        registry = ToolRegistry()
        tool = SensitiveDummyTool()
        registry.register(tool)

        stopped = False
        executor = ToolExecutor(
            registry=registry,
            authorization=AuthorizationEngine(),
            emergency_stop_check=lambda: stopped,
        )

        initial = executor.execute("dummy.sensitive", {"arg": "val"})
        req_id = initial.data["approval_request_id"]
        executor.approval_manager.decide(req_id, approved=True)

        stopped = True
        result = executor.execute_approved(req_id)
        assert not result.success
        assert result.data["authorization_status"] == "emergency_stop_blocked"

    def test_expired_or_revoked_approval_execution_rejected(self):
        registry = ToolRegistry()
        tool = SensitiveDummyTool()
        registry.register(tool)

        executor = ToolExecutor(
            registry=registry,
            authorization=AuthorizationEngine(),
        )

        init = executor.execute("dummy.sensitive", {"arg": 1})
        req_id = init.data["approval_request_id"]
        executor.approval_manager.revoke(req_id)

        result = executor.execute_approved(req_id)
        assert not result.success
        assert "revoked" in result.error

    def test_events_published_during_security_decisions(self):
        registry = ToolRegistry()
        registry.register(DummyTool())
        registry.register(SensitiveDummyTool())
        registry.register(CriticalDummyTool())

        events = EventBus()
        published = []
        events.subscribe(SECURITY_AUTHORIZED, lambda e: published.append(e.name))
        events.subscribe(SECURITY_APPROVAL_REQUESTED, lambda e: published.append(e.name))
        events.subscribe(SECURITY_DENIED, lambda e: published.append(e.name))

        executor = ToolExecutor(
            registry=registry,
            authorization=AuthorizationEngine(),
            events=events,
        )

        executor.execute("dummy.tool")
        executor.execute("dummy.sensitive")
        executor.execute("dummy.critical")

        events.process_pending()
        assert published == [
            SECURITY_AUTHORIZED,
            SECURITY_APPROVAL_REQUESTED,
            SECURITY_DENIED,
        ]


class TestNiraCoreEmergencyStopIntegration:
    def test_emergency_stop_cancels_approvals_and_blocks_tools(self, tmp_path):
        from core.nira import NiraCore
        from memory.store import MemoryStore
        from cognition.model import LanguageModel

        class FakeModel(LanguageModel):
            def generate(self, prompt: str, system_prompt: str | None = None) -> str:
                return "{}"

        store = MemoryStore(database_path=str(tmp_path / "nira_sec.db"))
        nira = NiraCore(model=FakeModel(), memory_store=store)
        nira.tool_registry.register(DummyTool())
        nira.tool_registry.register(SensitiveDummyTool())

        req_res = nira.tool_executor.execute("dummy.sensitive", {"action": "risky"})
        req_id = req_res.data["approval_request_id"]
        assert nira.tool_executor.approval_manager.get(req_id).status == ApprovalStatus.PENDING

        nira.emergency_stop("Test emergency stop cord")

        assert nira.guardian.emergency_stop_triggered
        assert nira.tool_executor.approval_manager.get(req_id).status == ApprovalStatus.REVOKED

        blocked = nira.tool_executor.execute("dummy.tool", {})
        assert not blocked.success
        assert blocked.data["authorization_status"] == "emergency_stop_blocked"
