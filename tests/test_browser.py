from tools.browser.browser import BrowserController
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
    assert "google.com/search" in controller.url


def test_browser_search_supports_youtube_engine() -> None:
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
        {"query": "lofi hip hop", "engine": "youtube"}
    )

    assert result.success is True
    assert "youtube.com/results?search_query=lofi+hip+hop" in controller.url


def test_browser_search_cleans_extraneous_phrases() -> None:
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
        {"query": "find spiderman trailer in yotube"}
    )

    assert result.success is True
    assert "youtube.com/results?search_query=spiderman+trailer" in controller.url




class MockPage:
    def __init__(self, url: str = "about:blank", title: str = "New Tab") -> None:
        self.url = url
        self._title = title
        self._closed = False
        self.goto_calls: list[str] = []

    def goto(self, url: str, wait_until: str = "domcontentloaded") -> None:
        if self._closed:
            raise RuntimeError("Target page has been closed.")
        self.url = url
        self.goto_calls.append(url)

    def title(self) -> str:
        return self._title

    def is_closed(self) -> bool:
        return self._closed

    def close(self) -> None:
        self._closed = True

    def bring_to_front(self) -> None:
        pass


class MockContext:
    def __init__(self, pages: list[MockPage] | None = None) -> None:
        self.pages = pages if pages is not None else []
        self._closed = False

    def is_closed(self) -> bool:
        return self._closed

    def close(self) -> None:
        self._closed = True

    def new_page(self) -> MockPage:
        if self._closed:
            raise RuntimeError("BrowserContext.new_page: Target page, context or browser has been closed")
        page = MockPage()
        self.pages.append(page)
        return page


class MockBrowser:
    def __init__(self, context: MockContext | None = None) -> None:
        self._connected = True
        self.contexts = [context] if context else []

    def is_connected(self) -> bool:
        return self._connected

    def new_context(self) -> MockContext:
        ctx = MockContext()
        self.contexts.append(ctx)
        return ctx

    def close(self) -> None:
        self._connected = False


class MockPlaywright:
    def __init__(self, browser: MockBrowser | None = None) -> None:
        self.chromium = self
        self._browser = browser

    def launch(self, headless: bool = False) -> MockBrowser:
        return self._browser or MockBrowser()

    def stop(self) -> None:
        pass


def _create_mock_controller(initial_url: str = "about:blank", title: str = "Test") -> tuple[BrowserController, MockPage]:
    from tools.browser.browser import BrowserController

    controller = BrowserController()
    page = MockPage(url=initial_url, title=title)
    context = MockContext(pages=[page])
    browser = MockBrowser(context=context)
    playwright = MockPlaywright(browser=browser)

    controller._page = page
    controller._context = context
    controller._browser = browser
    controller._playwright = playwright
    return controller, page


def test_open_youtube_twice_consecutively() -> None:
    controller, page = _create_mock_controller()

    # First open
    res1 = controller.open("https://www.youtube.com/")
    assert res1.success is True
    assert res1.verified is True
    assert page.url == "https://www.youtube.com/"
    assert page.goto_calls == ["https://www.youtube.com/"]

    # Second open (YouTube already open)
    res2 = controller.open("https://www.youtube.com/")
    assert res2.success is True
    assert res2.verified is True
    assert "Already on" in res2.message
    # Safely reused existing page without calling goto again
    assert len(page.goto_calls) == 1


def test_open_google_then_youtube() -> None:
    controller, page = _create_mock_controller()

    # Open Google
    res_google = controller.open("https://www.google.com/")
    assert res_google.success is True
    assert page.url == "https://www.google.com/"

    # Now open YouTube when Google is open
    res_youtube = controller.open("https://www.youtube.com/")
    assert res_youtube.success is True
    assert res_youtube.verified is True
    assert page.url == "https://www.youtube.com/"
    assert page.goto_calls == [
        "https://www.google.com/",
        "https://www.youtube.com/",
    ]


def test_open_youtube_then_search_youtube() -> None:
    controller, page = _create_mock_controller()

    # Open YouTube
    res_open = controller.open("https://www.youtube.com/")
    assert res_open.success is True

    # Search on YouTube
    search_url = "https://www.youtube.com/results?search_query=lo-fi+hip+hop"
    res_search = controller.open(search_url)
    assert res_search.success is True
    assert res_search.verified is True
    assert page.url == search_url
    assert page.goto_calls == [
        "https://www.youtube.com/",
        search_url,
    ]


def test_repeat_search_command() -> None:
    controller, page = _create_mock_controller()

    search_url = "https://www.youtube.com/results?search_query=python+tutorial"

    # First search
    res1 = controller.open(search_url)
    assert res1.success is True
    assert page.goto_calls == [search_url]

    # Repeat identical search command
    res2 = controller.open(search_url)
    assert res2.success is True
    assert res2.verified is True
    assert "Already on" in res2.message
    # No redundant goto reload
    assert len(page.goto_calls) == 1


def test_browser_stale_closed_page_recovers() -> None:
    controller, page = _create_mock_controller(initial_url="https://www.google.com/")

    # Simulate active page closed by user
    page.close()
    assert page.is_closed() is True

    # Opening YouTube with stale/closed page safely recreates page
    res = controller.open("https://www.youtube.com/")
    assert res.success is True
    assert res.verified is True
    assert controller._page is not page
    assert controller._page.is_closed() is False
    assert controller._page.url == "https://www.youtube.com/"


def test_consecutive_open_youtube_same_controller_multithreaded() -> None:
    import threading

    controller, page = _create_mock_controller()
    res1 = None
    res2 = None

    def worker1():
        nonlocal res1
        res1 = controller.open("https://www.youtube.com/")

    def worker2():
        nonlocal res2
        res2 = controller.open("https://www.youtube.com/")

    t1 = threading.Thread(target=worker1)
    t1.start()
    t1.join()

    t2 = threading.Thread(target=worker2)
    t2.start()
    t2.join()

    assert res1 is not None
    assert res1.success is True
    assert res1.verified is True
    assert page.url == "https://www.youtube.com/"

    assert res2 is not None
    assert res2.success is True
    assert res2.verified is True
    assert page.url == "https://www.youtube.com/"
    assert "Already on" in res2.message


def test_open_youtube_after_search_navigates_to_homepage() -> None:
    controller, page = _create_mock_controller(
        initial_url="https://www.youtube.com/results?search_query=spiderman"
    )

    res = controller.open("https://www.youtube.com/")
    assert res.success is True
    assert res.verified is True
    assert page.url == "https://www.youtube.com/"
    assert page.goto_calls == ["https://www.youtube.com/"]


def test_browser_closed_context_recovers_cleanly() -> None:
    controller, page = _create_mock_controller(
        initial_url="https://www.google.com/"
    )

    # User closed context
    controller._context.close()
    assert controller._context.is_closed() is True

    res = controller.open("https://www.youtube.com/")
    assert res.success is True
    assert res.verified is True
    assert controller._page.url == "https://www.youtube.com/"
    assert controller._context.is_closed() is False


def test_browser_search_auto_detects_youtube_when_active_page_is_youtube() -> None:
    controller, page = _create_mock_controller(
        initial_url="https://www.youtube.com/"
    )

    tool = BrowserSearchTool(controller)
    res = tool.execute({"query": "spiderman trailer"})
    assert res.success is True
    assert res.verified is True
    assert "youtube.com/results?search_query=spiderman+trailer" in page.url


def test_browser_search_supports_duckduckgo_and_bing() -> None:
    controller, page = _create_mock_controller()
    tool = BrowserSearchTool(controller)

    # DuckDuckGo
    res_ddg = tool.execute({"query": "quantum computing", "engine": "duckduckgo"})
    assert res_ddg.success is True
    assert "duckduckgo.com/?q=quantum+computing" in page.url

    # Bing
    res_bing = tool.execute({"query": "quantum computing", "engine": "bing"})
    assert res_bing.success is True
    assert "bing.com/search?q=quantum+computing" in page.url


def test_browser_search_auto_detects_engine_from_query() -> None:
    controller, page = _create_mock_controller()
    tool = BrowserSearchTool(controller)

    res_ddg = tool.execute({"query": "search on duckduckgo for latest gpu news"})
    assert res_ddg.success is True
    assert "duckduckgo.com/?q=latest+gpu+news" in page.url

    res_bing = tool.execute({"query": "search bing for python tutorials"})
    assert res_bing.success is True
    assert "bing.com/search?q=python+tutorials" in page.url


def test_browser_search_respects_default_engine_env_var(monkeypatch) -> None:
    controller, page = _create_mock_controller()
    tool = BrowserSearchTool(controller)

    monkeypatch.setenv("NIRA_DEFAULT_SEARCH_ENGINE", "duckduckgo")
    res = tool.execute({"query": "artificial intelligence"})
    assert res.success is True
    assert "duckduckgo.com/?q=artificial+intelligence" in page.url


def test_browser_stealth_constants_and_profile_init() -> None:
    from tools.browser.browser import (
        DEFAULT_STEALTH_ARGS,
        DEFAULT_IGNORE_DEFAULT_ARGS,
        DEFAULT_USER_AGENT,
        STEALTH_INIT_SCRIPT,
        BrowserController,
    )

    assert "--disable-blink-features=AutomationControlled" in DEFAULT_STEALTH_ARGS
    assert "--enable-automation" in DEFAULT_IGNORE_DEFAULT_ARGS
    assert "Chrome" in DEFAULT_USER_AGENT
    assert "navigator.webdriver" in STEALTH_INIT_SCRIPT

    ctrl = BrowserController(user_data_dir="test_profile_dir")
    assert "test_profile_dir" in str(ctrl._storage_state_path)
    assert ctrl._storage_state_path.name == "browser_state.json"


def test_browser_reports_verification_note_on_bot_challenge() -> None:
    controller, page = _create_mock_controller(
        initial_url="https://www.google.com/sorry/index?continue=..."
    )
    # Mock page properties
    page.url = "https://www.google.com/sorry/index?continue=..."
    page._title = "Sorry..."

    res = controller.open("https://www.google.com/sorry/index?continue=...")
    assert res.success is True
    assert "Verification required" in res.message

    