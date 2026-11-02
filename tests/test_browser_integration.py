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


def test_consecutive_open_youtube_same_controller() -> None:
    import threading
    from tools.browser.browser import BrowserController

    controller = BrowserController()
    res1 = None
    res2 = None

    def request_one():
        nonlocal res1
        res1 = controller.open("https://www.youtube.com/")

    def request_two():
        nonlocal res2
        res2 = controller.open("https://www.youtube.com/")

    t1 = threading.Thread(target=request_one)
    t1.start()
    t1.join()

    t2 = threading.Thread(target=request_two)
    t2.start()
    t2.join()

    try:
        assert res1 is not None
        assert res1.success is True
        assert res1.verified is True
        assert "youtube.com" in res1.data["url"]

        assert res2 is not None
        assert res2.success is True
        assert res2.verified is True
        assert "youtube.com" in res2.data["url"]
    finally:
        controller.close()