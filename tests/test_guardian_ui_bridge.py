from cognition.model import LanguageModel
from core.nira import NiraCore
from memory.store import MemoryStore
from tools.base import Tool
from tools.result import ToolResult
from ui.guardian_bridge import GuardianUIBridge


class FakeModel(LanguageModel):
    def generate(self, prompt: str, system_prompt: str | None = None) -> str:
        return "{}"


class DummySensitiveTool(Tool):
    name = "test.sensitive_action"
    description = "Action needing approval."
    risk_level = "sensitive"

    def execute(self, arguments):
        return ToolResult(success=True, tool_name=self.name, data=arguments)


def make_test_nira(tmp_path):
    store = MemoryStore(database_path=str(tmp_path / "ui_test.db"))
    nira = NiraCore(model=FakeModel(), memory_store=store)
    nira.tool_registry.register(DummySensitiveTool())
    return nira


class TestGuardianUIBridge:
    def test_get_security_dashboard_structure(self, tmp_path):
        nira = make_test_nira(tmp_path)
        bridge = GuardianUIBridge(nira)

        dash = bridge.get_security_dashboard()
        assert "health" in dash
        assert "integrity" in dash
        assert "pending_approvals" in dash
        assert "recent_audit_records" in dash
        assert "policies" in dash
        assert dash["health"]["is_healthy"] is True
        assert dash["health"]["emergency_stop_triggered"] is False

    def test_trigger_emergency_stop_from_bridge(self, tmp_path):
        nira = make_test_nira(tmp_path)
        bridge = GuardianUIBridge(nira)

        bridge.trigger_emergency_stop("Red button pushed in UI")
        assert nira.guardian.emergency_stop_triggered is True

        dash = bridge.get_security_dashboard()
        assert dash["health"]["emergency_stop_triggered"] is True
        assert "Red button pushed" in dash["health"]["stop_reason"]

    def test_manage_approvals_from_bridge(self, tmp_path):
        nira = make_test_nira(tmp_path)
        bridge = GuardianUIBridge(nira)

        res = nira.tool_executor.execute("test.sensitive_action", {"param": 42})
        req_id = res.data["approval_request_id"]

        pending = bridge.get_pending_approvals()
        assert len(pending) == 1
        assert pending[0]["request_id"] == req_id
        assert pending[0]["tool_name"] == "test.sensitive_action"

        resolved = bridge.resolve_approval(req_id, approved=True)
        assert resolved["status"] == "approved"
        assert resolved["execution_success"] is True

        assert len(bridge.get_pending_approvals()) == 0

    def test_revoke_approval_from_bridge(self, tmp_path):
        nira = make_test_nira(tmp_path)
        bridge = GuardianUIBridge(nira)

        res = nira.tool_executor.execute("test.sensitive_action", {"param": 99})
        req_id = res.data["approval_request_id"]

        revoked = bridge.revoke_approval(req_id)
        assert revoked["status"] == "revoked"
        assert len(bridge.get_pending_approvals()) == 0

    def test_evolution_journal_and_audits_from_bridge(self, tmp_path):
        nira = make_test_nira(tmp_path)
        bridge = GuardianUIBridge(nira)

        nira.guardian.evolution_guard.record_outcome(
            experiment_id="exp-ui-1",
            goal="Test UI integration",
            files_modified=["core.py"],
            test_results={"pass": True},
            security_approved=True,
            deployed=True,
        )

        entries = bridge.get_evolution_journal()
        assert len(entries) == 1
        assert entries[0]["experiment_id"] == "exp-ui-1"

        audits = bridge.get_audit_records()
        assert isinstance(audits, list)

    def test_core_shortcut_properties(self, tmp_path):
        nira = make_test_nira(tmp_path)
        assert isinstance(nira.ui_bridge, GuardianUIBridge)
        dash = nira.get_security_dashboard()
        assert "health" in dash
