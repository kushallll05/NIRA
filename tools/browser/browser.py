from typing import Any

from playwright.sync_api import Browser, Page, Playwright, sync_playwright

from tools.base import Tool
from tools.result import ToolResult
from urllib.parse import quote_plus


class BrowserController:
    def __init__(self) -> None:
        self._playwright: Playwright | None = None
        self._browser: Browser | None = None
        self._context = None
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

            if self._context is None:
                self._context = self._browser.new_context()

            if self._page is None:
                self._page = self._context.new_page()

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
            locator = self._page.locator(selector).first

            locator.wait_for(
                state="visible",
                timeout=10000,
            )

            locator.click(
                timeout=10000,
                no_wait_after=True,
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

    def go_back(self) -> ToolResult:
        if self._page is None:
            return ToolResult(
                success=False,
                tool_name="browser.back",
                error="Browser is not open.",
            )

        try:
            self._page.go_back(wait_until="domcontentloaded")

            return ToolResult(
                success=True,
                tool_name="browser.back",
                message="Navigated back.",
                data={
                    "url": self._page.url,
                    "title": self._page.title(),
                },
                verified=True,
            )

        except Exception as error:
            return ToolResult(
                success=False,
                tool_name="browser.back",
                error=str(error),
            )


    def go_forward(self) -> ToolResult:
        if self._page is None:
            return ToolResult(
                success=False,
                tool_name="browser.forward",
                error="Browser is not open.",
            )

        try:
            self._page.go_forward(wait_until="domcontentloaded")

            return ToolResult(
                success=True,
                tool_name="browser.forward",
                message="Navigated forward.",
                data={
                    "url": self._page.url,
                    "title": self._page.title(),
                },
                verified=True,
            )

        except Exception as error:
            return ToolResult(
                success=False,
                tool_name="browser.forward",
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
    def scroll(self, direction: str = "down", amount: int = 600) -> ToolResult:
        if self._page is None:
            return ToolResult(
                success=False,
                tool_name="browser.scroll",
                error="Browser is not open.",
            )

        if direction not in {"up", "down"}:
            return ToolResult(
                success=False,
                tool_name="browser.scroll",
                error="Direction must be 'up' or 'down'.",
            )

        if amount <= 0:
            return ToolResult(
                success=False,
                tool_name="browser.scroll",
                error="Scroll amount must be positive.",
            )

        try:
            distance = amount if direction == "down" else -amount

            self._page.mouse.wheel(0, distance)

            return ToolResult(
                success=True,
                tool_name="browser.scroll",
                message=f"Scrolled {direction} by {amount}px.",
                data={
                    "url": self._page.url,
                    "title": self._page.title(),
                },
                verified=True,
            )

        except Exception as error:
            return ToolResult(
                success=False,
                tool_name="browser.scroll",
                error=str(error),
            )

    def close(self) -> None:
        if self._browser is not None:
            self._browser.close()
            self._browser = None

        if self._playwright is not None:
            self._playwright.stop()
            self._playwright = None

        self._context = None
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
            from guardian.boundary.trust import TrustBoundary
            tb = TrustBoundary()
            tagged = tb.tag_untrusted(text, source="webpage")

            return ToolResult(
                success=True,
                tool_name="browser.read_page",
                message="Page text read successfully.",
                data={
                    "url": self._page.url,
                    "title": self._page.title(),
                    "text": text,
                    "is_untrusted": True,
                    "injection_detected": tagged["injection_detected"],
                    "injection_details": tagged["injection_details"],
                    "safe_prompt_content": tb.sanitize_for_prompt(text, source=self._page.url),
                },
                verified=True,
            )


        except Exception as error:
            return ToolResult(
                success=False,
                tool_name="browser.read_page",
                error=str(error),
            )

    def new_tab(self, url: str | None = None) -> ToolResult:
        if self._context is None:
            return ToolResult(
                success=False,
                tool_name="browser.new_tab",
                error="Browser is not open.",
            )

        try:
            self._page = self._context.new_page()

            if url:
                if not url.startswith(("http://", "https://")):
                    return ToolResult(
                        success=False,
                        tool_name="browser.new_tab",
                        error="Only HTTP and HTTPS URLs are allowed.",
                    )

                self._page.goto(
                    url,
                    wait_until="domcontentloaded",
                )

            return ToolResult(
                success=True,
                tool_name="browser.new_tab",
                message="New browser tab created.",
                data={
                    "url": self._page.url,
                    "title": self._page.title(),
                },
                verified=True,
            )

        except Exception as error:
            return ToolResult(
                success=False,
                tool_name="browser.new_tab",
                error=str(error),
            )
        
    def switch_tab(self, index: int) -> ToolResult:
        if self._browser is None:
            return ToolResult(
                success=False,
                tool_name="browser.switch_tab",
                error="Browser is not open.",
            )

        pages = self._browser.contexts[0].pages

        if index < 0 or index >= len(pages):
            return ToolResult(
                success=False,
                tool_name="browser.switch_tab",
                error=f"Invalid tab index: {index}",
            )

        try:
            self._page = pages[index]
            self._page.bring_to_front()

            return ToolResult(
                success=True,
                tool_name="browser.switch_tab",
                message=f"Switched to tab {index}.",
                data={
                    "tab_index": index,
                    "url": self._page.url,
                    "title": self._page.title(),
                },
                verified=True,
            )

        except Exception as error:
            return ToolResult(
                success=False,
                tool_name="browser.switch_tab",
                error=str(error),
            )
    def list_tabs(self) -> ToolResult:
        if self._browser is None:
            return ToolResult(
                success=False,
                tool_name="browser.list_tabs",
                error="Browser is not open.",
            )

        try:
            pages = self._page.context.pages

            tabs = [
                {
                    "index": index,
                    "url": page.url,
                    "title": page.title(),
                }
                for index, page in enumerate(pages)
            ]

            return ToolResult(
                success=True,
                tool_name="browser.list_tabs",
                message=f"Found {len(tabs)} open tabs.",
                data={"tabs": tabs},
                verified=True,
            )

        except Exception as error:
            return ToolResult(
                success=False,
                tool_name="browser.list_tabs",
                error=str(error),
            )

    def close_tab(self, index: int) -> ToolResult:
        if self._context is None:
            return ToolResult(
                success=False,
                tool_name="browser.close_tab",
                error="Browser is not open.",
            )

        pages = self._context.pages

        if index < 0 or index >= len(pages):
            return ToolResult(
                success=False,
                tool_name="browser.close_tab",
                error=f"Invalid tab index: {index}",
            )

        if len(pages) == 1:
            return ToolResult(
                success=False,
                tool_name="browser.close_tab",
                error="Cannot close the last browser tab.",
            )

        try:
            page = pages[index]
            page.close()

            remaining_pages = self._context.pages
            self._page = remaining_pages[
                min(index, len(remaining_pages) - 1)
            ]

            return ToolResult(
                success=True,
                tool_name="browser.close_tab",
                message=f"Closed tab {index}.",
                data={
                    "remaining_tabs": len(remaining_pages),
                    "active_url": self._page.url,
                    "active_title": self._page.title(),
                },
                verified=True,
            )

        except Exception as error:
            return ToolResult(
                success=False,
                tool_name="browser.close_tab",
                error=str(error),
            )


class BrowserOpenTool(Tool):
    name = "browser.open"
    description = "Open a webpage in Nira's browser."
    risk_level = "controlled"

    argument_schema = {
        "url": "string",
        }
    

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

    argument_schema = {
    "url": "string",
    }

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

    argument_schema = {
        "query": "string",
    }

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

    argument_schema = {}

    def __init__(self, controller: BrowserController) -> None:
        self.controller = controller

    def execute(self, arguments: dict[str, Any]) -> ToolResult:
        return self.controller.read_page()

class BrowserClickTool(Tool):
    name = "browser.click"
    description = "Click an element on the current webpage."
    risk_level = "controlled"

    argument_schema = {
        "selector": "string",
    }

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

    argument_schema = {
        "selector": "string",
        "text": "string",
    }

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

    argument_schema = {
        "selector": "string",
        "key": "string",
    }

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

class BrowserScrollTool(Tool):
    name = "browser.scroll"
    description = "Scroll the current webpage."
    risk_level = "controlled"

    argument_schema = {
        "direction": "string",
    }

    def __init__(self, controller: BrowserController) -> None:
        self.controller = controller

    def execute(self, arguments: dict[str, Any]) -> ToolResult:
        direction = str(
            arguments.get("direction", "down")
        ).strip().lower()

        try:
            amount = int(
                arguments.get("amount", 600)
            )
        except (TypeError, ValueError):
            return ToolResult(
                success=False,
                tool_name=self.name,
                error="Scroll amount must be an integer.",
            )

        return self.controller.scroll(
            direction=direction,
            amount=amount,
        )

class BrowserBackTool(Tool):
    name = "browser.back"
    description = "Navigate the browser back."
    risk_level = "controlled"
    argument_schema = {}

    def __init__(self, controller: BrowserController) -> None:
        self.controller = controller

    def execute(self, arguments: dict[str, Any]) -> ToolResult:
        return self.controller.go_back()


class BrowserForwardTool(Tool):
    name = "browser.forward"
    description = "Navigate the browser forward."
    risk_level = "controlled"

    argument_schema = {}

    def __init__(self, controller: BrowserController) -> None:
        self.controller = controller

    def execute(self, arguments: dict[str, Any]) -> ToolResult:
        return self.controller.go_forward()

class BrowserNewTabTool(Tool):
    name = "browser.new_tab"
    description = "Open a new browser tab."
    risk_level = "controlled"

    argument_schema = {
        "url": "string",
    }
    optional_arguments = {
    "url",
    }

    def __init__(self, controller: BrowserController) -> None:
        self.controller = controller

    def execute(self, arguments: dict[str, Any]) -> ToolResult:
        url = arguments.get("url")

        if url is not None:
            url = str(url).strip()

        return self.controller.new_tab(url)

class BrowserSwitchTabTool(Tool):
    name = "browser.switch_tab"
    description = "Switch to an open browser tab."
    risk_level = "controlled"

    argument_schema = {
        "index": "integer",
    }

    def __init__(self, controller: BrowserController) -> None:
        self.controller = controller

    def execute(self, arguments: dict[str, Any]) -> ToolResult:
        try:
            index = int(arguments.get("index", -1))
        except (TypeError, ValueError):
            return ToolResult(
                success=False,
                tool_name=self.name,
                error="Tab index must be an integer.",
            )

        return self.controller.switch_tab(index)

class BrowserListTabsTool(Tool):
        name = "browser.list_tabs"
        description = "List all open browser tabs."
        risk_level = "safe"

        argument_schema = {}

        def __init__(self, controller: BrowserController) -> None:
            self.controller = controller

        def execute(self, arguments: dict[str, Any]) -> ToolResult:
            return self.controller.list_tabs()

class BrowserCloseTabTool(Tool):
    name = "browser.close_tab"
    description = "Close an open browser tab."
    risk_level = "controlled"

    argument_schema = {
        "index": "integer",
    }

    def __init__(self, controller: BrowserController) -> None:
        self.controller = controller

    def execute(self, arguments: dict[str, Any]) -> ToolResult:
        try:
            index = int(arguments.get("index", -1))
        except (TypeError, ValueError):
            return ToolResult(
                success=False,
                tool_name=self.name,
                error="Tab index must be an integer.",
            )

        return self.controller.close_tab(index)