from core.nira import NiraCore


def test_browser_back_and_forward() -> None:
    nira = NiraCore()

    try:
        first = nira.tool_executor.execute(
            "browser.open",
            {"url": "https://example.com"},
        )
        assert first.success is True

        second = nira.tool_executor.execute(
            "browser.navigate",
            {"url": "https://example.org"},
        )
        assert second.success is True

        back = nira.tool_executor.execute(
            "browser.back",
        )
        assert back.success is True
        assert "example.com" in back.data["url"]

        forward = nira.tool_executor.execute(
            "browser.forward",
        )
        assert forward.success is True
        assert "example.org" in forward.data["url"]

    finally:
        nira.browser_controller.close()