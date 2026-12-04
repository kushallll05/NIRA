"""Phase 25 tests: Shared communication intent routing across ActionResolver and ToolSelector."""

from __future__ import annotations

from autonomy.planning import PlanStep
from core.nira import NiraCore
from memory.store import MemoryStore


def test_action_resolver_and_tool_selector_route_communication_commands(tmp_path):
    """Both ActionResolver and ToolSelector must route comm.* natural requests cleanly."""
    core = NiraCore(memory_store=MemoryStore(database_path=str(tmp_path / "mem.db")))

    try:
        # 1. Draft email
        step_draft = PlanStep(description="draft email to alex@example.com saying Please check the build")
        res_draft = core.action_resolver.resolve(step_draft)
        assert res_draft.success is True
        assert res_draft.action.tool_name == "comm.draft_message"
        assert res_draft.action.arguments["recipient"] == "alex@example.com"
        assert "Please check the build" in res_draft.action.arguments["body"]

        # 2. List drafts
        sel_list = core.tool_selector.select("list saved drafts")
        assert sel_list.success is True
        assert sel_list.action.tool_name == "comm.list_drafts"

        # 3. Extract action items
        res_extract = core.action_resolver.resolve(
            PlanStep(description="extract action items from Please send notes by 2026-12-10.")
        )
        assert res_extract.success is True
        assert res_extract.action.tool_name == "comm.extract_action_items"

        # 4. Rewrite text
        sel_rewrite = core.tool_selector.select("rewrite text: We should probably update the docs soon.")
        assert sel_rewrite.success is True
        assert sel_rewrite.action.tool_name == "comm.rewrite_text"

        # 5. Send email routes to comm.send_email (and remains gated by ToolExecutor)
        res_send = core.action_resolver.resolve(
            PlanStep(description="send email to bob@example.com saying Hello Bob")
        )
        assert res_send.success is True
        assert res_send.action.tool_name == "comm.send_email"

        exec_send = core.tool_executor.execute_action(res_send.action)
        assert exec_send.success is False
        assert (exec_send.data or {}).get("authorization_status") == "require_approval"
    finally:
        core.stop()

