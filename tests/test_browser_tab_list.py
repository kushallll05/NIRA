from core.nira import NiraCore


def test_browser_can_list_tabs() -> None:
    nira = NiraCore()

    try:
        first = nira.tool_executor.execute(
            "browser.open",
            {"url": "https://example.com"},
        )
        assert first.success is True

        second = nira.tool_executor.execute(
            "browser.new_tab",
            {"url": "https://example.org"},
        )
        assert second.success is True

        result = nira.tool_executor.execute(
            "browser.list_tabs",
        )

        assert result.success is True
        assert result.verified is True
        assert len(result.data["tabs"]) == 2
        assert "example.com" in result.data["tabs"][0]["url"]
        assert "example.org" in result.data["tabs"][1]["url"]

    finally:
        nira.browser_controller.close()
        