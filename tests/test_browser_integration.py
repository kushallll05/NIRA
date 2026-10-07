from core.nira import NiraCore


def test_nira_can_open_real_webpage() -> None:
    nira = NiraCore()

    result = nira.tool_executor.execute(
        "browser.open",
        {"url": "https://example.com"},
    )

    try:
        assert result.success is True
        assert result.verified is True
        assert result.data["url"].startswith("https://example.com")
        assert "Example" in result.data["title"]
    finally:
        nira.browser_controller.close()