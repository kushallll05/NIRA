from typing import Any

from playwright.sync_api import Browser, Page, Playwright, sync_playwright

from tools.base import Tool
from tools.result import ToolResult
from urllib.parse import quote_plus


class BrowserController:
    def __init__(self) -> None:
        self._playwright: Playwright | None = None
        self._browser: Browser | None = None
        self._page: Page | None = None

    def open(self, url: str) -> ToolResult:
        if not url.startswith(("http://", "https://")):
            return ToolResult(
                success=False,
                tool_name="browser.open",
                error="Only HTTP and HTTPS URLs are allowed.",
            )

        try:
            if self._playwright is None:
                self._playwright = sync_playwright().start()

            if self._browser is None:
                self._browser = self._playwright.chromium.launch(
                    headless=False
                )

            if self._page is None:
                self._page = self._browser.new_page()

            self._page.goto(url, wait_until="domcontentloaded")

            return ToolResult(
                success=True,
                tool_name="browser.open",
                message=f"Opened {url}",
                data={
                    "url": self._page.url,
                    "title": self._page.title(),
                },
                verified=True,
            )

        except Exception as error:
            return ToolResult(
                success=False,
                tool_name="browser.open",
                error=str(error),
            )

    def navigate(self, url: str) -> ToolResult:
        if self._page is None:
            return ToolResult(
                success=False,
                tool_name="browser.navigate",
                error="Browser is not open.",
            )

        if not url.startswith(("http://", "https://")):
            return ToolResult(
                success=False,
                tool_name="browser.navigate",
                error="Only HTTP and HTTPS URLs are allowed.",
            )

        try:
            self._page.goto(
                url,
                wait_until="domcontentloaded",
            )

            return ToolResult(
                success=True,
                tool_name="browser.navigate",
                message=f"Navigated to {url}",
                data={
                    "url": self._page.url,
                    "title": self._page.title(),
                },
                verified=True,
            )

        except Exception as error:
            return ToolResult(
                success=False,
                tool_name="browser.navigate",
                error=str(error),
        )

    def click(self, selector: str) -> ToolResult:
        if self._page is None:
            return ToolResult(
                success=False,
                tool_name="browser.click",
                error="Browser is not open.",
            )

        if not selector.strip():
            return ToolResult(
                success=False,
                tool_name="browser.click",
                error="Selector is required.",
            )

        try:
            self._page.locator(selector).first.click(
                timeout=10000
            )

            return ToolResult(
                success=True,
                tool_name="browser.click",
                message=f"Clicked element: {selector}",
                data={
                    "url": self._page.url,
                    "title": self._page.title(),
                },
                verified=True,
            )

        except Exception as error:
            return ToolResult(
                success=False,
                tool_name="browser.click",
                error=str(error),
            )
        
    def type_text(self, selector: str, text: str) -> ToolResult:
        if self._page is None:
            return ToolResult(
                success=False,
                tool_name="browser.type",
                error="Browser is not open.",
            )

        if not selector.strip():
            return ToolResult(
                success=False,
                tool_name="browser.type",
                error="Selector is required.",
            )

        try:
            self._page.locator(selector).first.fill(text)

            return ToolResult(
                success=True,
                tool_name="browser.type",
                message=f"Typed text into: {selector}",
                data={
                    "url": self._page.url,
                    "title": self._page.title(),
                },
                verified=True,
            )

        except Exception as error:
            return ToolResult(
                success=False,
                tool_name="browser.type",
                error=str(error),
            )

    def press_key(self, selector: str, key: str) -> ToolResult:
        if self._page is None:
            return ToolResult(
                success=False,
                tool_name="browser.press_key",
                error="Browser is not open.",
            )

        if not selector.strip():
            return ToolResult(
                success=False,
                tool_name="browser.press_key",
                error="Selector is required.",
            )

        if not key.strip():
            return ToolResult(
                success=False,
                tool_name="browser.press_key",
                error="Key is required.",
            )

        try:
            self._page.locator(selector).first.press(key)

            return ToolResult(
                success=True,
                tool_name="browser.press_key",
                message=f"Pressed {key} on {selector}",
                data={
                    "url": self._page.url,
                    "title": self._page.title(),
                },
                verified=True,
            )

        except Exception as error:
            return ToolResult(
                success=False,
                tool_name="browser.press_key",
                error=str(error),
            )

    def close(self) -> None:
        if self._browser is not None:
            self._browser.close()
            self._browser = None

        if self._playwright is not None:
            self._playwright.stop()
            self._playwright = None

        self._page = None

    def read_page(self) -> ToolResult:
        if self._page is None:
            return ToolResult(
                success=False,
                tool_name="browser.read_page",
                error="Browser is not open.",
            )

        try:
            text = self._page.locator("body").inner_text()

            return ToolResult(
                success=True,
                tool_name="browser.read_page",
                message="Page text read successfully.",
                data={
                    "url": self._page.url,
                    "title": self._page.title(),
                    "text": text,
                },
                verified=True,
            )

        except Exception as error:
            return ToolResult(
                success=False,
                tool_name="browser.read_page",
                error=str(error),
            )


class BrowserOpenTool(Tool):
    name = "browser.open"
    description = "Open a webpage in Nira's browser."
    risk_level = "controlled"

    def __init__(self, controller: BrowserController) -> None:
        self.controller = controller

    def execute(self, arguments: dict[str, Any]) -> ToolResult:
        url = str(arguments.get("url", "")).strip()

        if not url:
            return ToolResult(
                success=False,
                tool_name=self.name,
                error="URL is required.",
            )

        if not url.startswith(("http://", "https://")):
            return ToolResult(
                success=False,
                tool_name=self.name,
                error="Only HTTP and HTTPS URLs are allowed.",
            )

        return self.controller.open(url)

class BrowserNavigateTool(Tool):
    name = "browser.navigate"
    description = "Navigate Nira's browser to a webpage."
    risk_level = "controlled"

    def __init__(self, controller: BrowserController) -> None:
        self.controller = controller

    def execute(self, arguments: dict[str, Any]) -> ToolResult:
        url = str(arguments.get("url", "")).strip()

        if not url:
            return ToolResult(
                success=False,
                tool_name=self.name,
                error="URL is required.",
            )

        return self.controller.navigate(url)    
        
class BrowserSearchTool(Tool):
    name = "browser.search"
    description = "Search the web using Nira's browser."
    risk_level = "controlled"

    def __init__(self, controller: BrowserController) -> None:
        self.controller = controller

    def execute(self, arguments: dict[str, Any]) -> ToolResult:
        query = str(arguments.get("query", "")).strip()

        if not query:
            return ToolResult(
                success=False,
                tool_name=self.name,
                error="Search query is required.",
            )

        url = (
            "https://www.google.com/search?q="
            + quote_plus(query)
        )

        return self.controller.open(url)

class BrowserReadPageTool(Tool):
    name = "browser.read_page"
    description = "Read the visible text from the current webpage."
    risk_level = "safe"

    def __init__(self, controller: BrowserController) -> None:
        self.controller = controller

    def execute(self, arguments: dict[str, Any]) -> ToolResult:
        return self.controller.read_page()

class BrowserClickTool(Tool):
    name = "browser.click"
    description = "Click an element on the current webpage."
    risk_level = "controlled"

    def __init__(self, controller: BrowserController) -> None:
        self.controller = controller

    def execute(self, arguments: dict[str, Any]) -> ToolResult:
        selector = str(
            arguments.get("selector", "")
        ).strip()

        if not selector:
            return ToolResult(
                success=False,
                tool_name=self.name,
                error="Selector is required.",
            )

        return self.controller.click(selector)

class BrowserTypeTool(Tool):
    name = "browser.type"
    description = "Type text into an element on the current webpage."
    risk_level = "controlled"

    def __init__(self, controller: BrowserController) -> None:
        self.controller = controller

    def execute(self, arguments: dict[str, Any]) -> ToolResult:
        selector = str(arguments.get("selector", "")).strip()
        text = str(arguments.get("text", ""))

        if not selector:
            return ToolResult(
                success=False,
                tool_name=self.name,
                error="Selector is required.",
            )

        return self.controller.type_text(
            selector,
            text,
        )    

class BrowserPressKeyTool(Tool):
    name = "browser.press_key"
    description = "Press a keyboard key on a webpage element."
    risk_level = "controlled"

    def __init__(self, controller: BrowserController) -> None:
        self.controller = controller

    def execute(self, arguments: dict[str, Any]) -> ToolResult:
        selector = str(arguments.get("selector", "")).strip()
        key = str(arguments.get("key", "")).strip()

        if not selector:
            return ToolResult(
                success=False,
                tool_name=self.name,
                error="Selector is required.",
            )

        if not key:
            return ToolResult(
                success=False,
                tool_name=self.name,
                error="Key is required.",
            )

        return self.controller.press_key(
            selector,
            key,
        )