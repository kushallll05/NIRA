from core.nira import NiraCore


def test_nira_can_read_real_webpage() -> None:
    nira = NiraCore()

    try:
        opened = nira.tool_executor.execute(
            "browser.open",
            {"url": "https://example.com"},
        )

        assert opened.success is True

        result = nira.tool_executor.execute(
            "browser.read_page",
        )

        assert result.success is True
        assert result.verified is True
        assert result.data["text"].strip()
        assert result.data["title"] == "Example Domain"

    finally:
        nira.browser_controller.close()