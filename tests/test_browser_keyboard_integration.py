from core.nira import NiraCore


def test_nira_can_press_enter() -> None:
    nira = NiraCore()

    try:
        opened = nira.tool_executor.execute(
            "browser.open",
            {"url": "https://www.google.com"},
        )

        assert opened.success is True

        typed = nira.tool_executor.execute(
            "browser.type",
            {
                "selector": "textarea[name='q']",
                "text": "Formula 1",
            },
        )

        assert typed.success is True

        result = nira.tool_executor.execute(
            "browser.press_key",
            {
                "selector": "textarea[name='q']",
                "key": "Enter",
            },
        )

        assert result.success is True
        assert result.verified is True

    finally:
        nira.browser_controller.close()