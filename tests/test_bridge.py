from core.bridge import NiraCoreBridge


def test_bridge_initialization():
    bridge = NiraCoreBridge()
    assert bridge is not None
    assert bridge.current_state == "idle"


def test_bridge_tool_execution():
    bridge = NiraCoreBridge()
    tool_result = bridge.execute_tool("generate_hash", data="nira_test", algorithm="sha256")
    assert tool_result["success"] is True
    assert "result" in tool_result
    assert len(tool_result["result"]) == 64