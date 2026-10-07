from core.nira import NiraCore


def test_browser_can_open_new_tab() -> None:
    nira = NiraCore()

    try:
        opened = nira.tool_executor.execute(
            "browser.open",
            {"url": "https://example.com"},
        )

        assert opened.success is True

        result = nira.tool_executor.execute(
            "browser.new_tab",
            {"url": "https://example.org"},
        )

        assert result.success is True
        assert result.verified is True
        assert "example.org" in result.data["url"]

    finally:
        nira.browser_controller.close()