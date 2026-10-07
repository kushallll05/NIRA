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

    def close(self) -> None:
        if self._browser is not None:
            self._browser.close()
            self._browser = None

        if self._playwright is not None:
            self._playwright.stop()
            self._playwright = None

        self._page = None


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