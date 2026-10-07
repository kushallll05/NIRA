from tools.browser.browser import BrowserOpenTool
from tools.browser.browser import BrowserSearchTool


def test_browser_tool_metadata() -> None:
    tool = BrowserOpenTool(controller=None)

    assert tool.name == "browser.open"
    assert tool.risk_level == "controlled"


def test_browser_requires_url() -> None:
    tool = BrowserOpenTool(controller=None)

    result = tool.execute({})

    assert result.success is False
    assert "URL is required" in result.error


def test_browser_rejects_unsafe_protocol() -> None:
    tool = BrowserOpenTool(controller=None)

    class FakeController:
        def open(self, url: str):
            raise AssertionError("Controller should not be called.")

    tool.controller = FakeController()

    result = tool.execute(
        {"url": "file:///C:/secret.txt"}
    )

    assert result.success is False
    assert "HTTP and HTTPS" in result.error

def test_browser_search_requires_query() -> None:
    tool = BrowserSearchTool(controller=None)

    result = tool.execute({})

    assert result.success is False
    assert "Search query is required" in result.error

def test_browser_search_builds_search_url() -> None:
    class FakeController:
        def __init__(self) -> None:
            self.url = None

        def open(self, url: str):
            self.url = url

            return type(
                "FakeResult",
                (),
                {
                    "success": True,
                    "tool_name": "browser.open",
                    "message": "",
                    "data": {},
                    "error": None,
                    "verified": True,
                },
            )()

    controller = FakeController()
    tool = BrowserSearchTool(controller)

    result = tool.execute(
        {"query": "Formula 1 highlights"}
    )

    assert result.success is True
    assert "Formula+1+highlights" in controller.url    