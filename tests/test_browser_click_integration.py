from core.nira import NiraCore


def test_nira_can_click_real_webpage() -> None:
    nira = NiraCore()

    try:
        opened = nira.tool_executor.execute(
            "browser.open",
            {"url": "https://example.com"},
        )

        assert opened.success is True

        result = nira.tool_executor.execute(
            "browser.click",
            {"selector": "a"},
        )

        assert result.success is True
        assert result.verified is True

    finally:
        nira.browser_controller.close()