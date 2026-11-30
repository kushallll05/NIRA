from concurrent.futures import ThreadPoolExecutor
from functools import wraps
import os
from pathlib import Path
import re
import threading
from typing import Any

from playwright.sync_api import Browser, Page, Playwright, sync_playwright

from tools.base import Tool
from tools.result import ToolResult
from urllib.parse import quote_plus, urlparse


DEFAULT_STEALTH_ARGS = [
    "--disable-blink-features=AutomationControlled",
    "--no-sandbox",
    "--disable-infobars",
    "--disable-dev-shm-usage",
    "--disable-browser-side-navigation",
    "--no-first-run",
    "--no-default-browser-check",
]

DEFAULT_IGNORE_DEFAULT_ARGS = [
    "--enable-automation",
]

DEFAULT_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/124.0.0.0 Safari/537.36"
)

STEALTH_INIT_SCRIPT = """
(() => {
    // Hide navigator.webdriver
    try {
        Object.defineProperty(navigator, 'webdriver', {
            get: () => undefined,
        });
    } catch (e) {}

    // Mock languages
    try {
        Object.defineProperty(navigator, 'languages', {
            get: () => ['en-US', 'en'],
        });
    } catch (e) {}

    // Mock plugins
    try {
        Object.defineProperty(navigator, 'plugins', {
            get: () => [1, 2, 3, 4, 5],
        });
    } catch (e) {}

    // Mock window.chrome
    try {
        if (!window.chrome) {
            window.chrome = {
                runtime: {},
                loadTimes: function() {},
                csi: function() {},
                app: {},
            };
        }
    } catch (e) {}
})();
"""


def _run_on_browser_thread(func):
    """
    Ensure Playwright operations execute on a single dedicated thread.

    Playwright's sync API relies on greenlet fibers tied to the thread that
    started it. Running calls across different autonomy worker threads causes
    'cannot switch to a different thread' errors.
    """
    @wraps(func)
    def wrapper(self, *args, **kwargs):
        if not hasattr(self, "_executor") or self._executor is None:
            return func(self, *args, **kwargs)
        if threading.current_thread().name.startswith("NiraBrowserThread"):
            return func(self, *args, **kwargs)
        return self._executor.submit(func, self, *args, **kwargs).result()

    return wrapper


def normalize_url(url: str) -> str:
    url = str(url).strip()
    if not url:
        return ""
    if "://" in url or (":" in url and not url.startswith("localhost:")):
        return url
    if "." in url and not url.startswith("/"):
        return "https://" + url
    return url


class BrowserController:
    def __init__(self, user_data_dir: str | Path | None = None) -> None:
        self._executor = ThreadPoolExecutor(
            max_workers=1,
            thread_name_prefix="NiraBrowserThread",
        )
        self._playwright: Playwright | None = None
        self._browser: Browser | None = None
        self._context = None
        self._page: Page | None = None
        if user_data_dir is not None:
            self._storage_state_path = Path(user_data_dir) / "browser_state.json"
        else:
            self._storage_state_path = Path("data") / "browser_state.json"

    _normalize_url = staticmethod(normalize_url)

    def _apply_stealth(self, context: Any) -> None:
        if context is None:
            return
        if hasattr(context, "add_init_script"):
            try:
                context.add_init_script(STEALTH_INIT_SCRIPT)
            except Exception:
                pass

    def _save_storage_state(self) -> None:
        if self._context is not None and hasattr(self._context, "storage_state"):
            try:
                p = Path(self._storage_state_path)
                p.parent.mkdir(parents=True, exist_ok=True)
                self._context.storage_state(path=str(p))
            except Exception:
                pass

    @staticmethod
    def _is_same_page_or_site(target_url: str, current_url: str) -> bool:
        if not current_url or current_url == "about:blank":
            return False
        try:
            t = urlparse(target_url)
            c = urlparse(current_url)
            if not c.netloc or not t.netloc:
                return False

            t_netloc = t.netloc.lower().removeprefix("www.")
            c_netloc = c.netloc.lower().removeprefix("www.")

            if t_netloc != c_netloc:
                return False

            t_path = t.path.rstrip("/")
            c_path = c.path.rstrip("/")

            return t_path == c_path and t.query == c.query
        except Exception:
            return False

    @staticmethod
    def _is_active_context(context: Any) -> bool:
        if context is None:
            return False
        try:
            if hasattr(context, "is_closed") and context.is_closed():
                return False
            _ = getattr(context, "pages", None)
            return True
        except Exception:
            return False

    @staticmethod
    def _is_active_browser(browser: Any) -> bool:
        if browser is None:
            return False
        try:
            if hasattr(browser, "is_connected") and not browser.is_connected():
                return False
            return True
        except Exception:
            return False

    @staticmethod
    def _is_active_page(page: Any) -> bool:
        if page is None:
            return False
        try:
            if hasattr(page, "is_closed") and page.is_closed():
                return False
            _ = getattr(page, "url", None)
            return True
        except Exception:
            return False

    def _ensure_active_page(self) -> Page | None:
        if not self._is_active_browser(self._browser):
            self._browser = None
            self._context = None
            self._page = None
            return None

        if not self._is_active_context(self._context):
            self._context = None
            self._page = None
            return None

        if not self._is_active_page(self._page):
            if self._context is not None and hasattr(self._context, "pages"):
                active = [p for p in self._context.pages if self._is_active_page(p)]
                self._page = active[-1] if active else None
            else:
                self._page = None

        return self._page

    def _ensure_page(self) -> Page:
        if self._playwright is None:
            self._playwright = sync_playwright().start()

        if not self._is_active_browser(self._browser):
            try:
                if self._browser is not None:
                    self._browser.close()
            except Exception:
                pass
            try:
                self._browser = self._playwright.chromium.launch(
                    headless=False,
                    args=DEFAULT_STEALTH_ARGS,
                    ignore_default_args=DEFAULT_IGNORE_DEFAULT_ARGS,
                )
            except TypeError:
                self._browser = self._playwright.chromium.launch(
                    headless=False
                )
            self._context = None
            self._page = None

        if not self._is_active_context(self._context):
            state_file = Path(self._storage_state_path)
            kwargs: dict[str, Any] = {
                "user_agent": DEFAULT_USER_AGENT,
                "viewport": {"width": 1280, "height": 800},
                "locale": "en-US",
            }
            if state_file.exists():
                kwargs["storage_state"] = str(state_file)

            try:
                self._context = self._browser.new_context(**kwargs)
            except TypeError:
                try:
                    self._context = self._browser.new_context()
                except Exception:
                    try:
                        self._browser.close()
                    except Exception:
                        pass
                    try:
                        self._browser = self._playwright.chromium.launch(
                            headless=False,
                            args=DEFAULT_STEALTH_ARGS,
                            ignore_default_args=DEFAULT_IGNORE_DEFAULT_ARGS,
                        )
                    except TypeError:
                        self._browser = self._playwright.chromium.launch(headless=False)
                    self._context = self._browser.new_context()
            except Exception:
                try:
                    kwargs.pop("storage_state", None)
                    self._context = self._browser.new_context(**kwargs)
                except Exception:
                    self._context = self._browser.new_context()

            self._apply_stealth(self._context)
            self._page = None

        if not self._is_active_page(self._page):
            active_pages = [
                p for p in getattr(self._context, "pages", [])
                if self._is_active_page(p)
            ]
            if active_pages:
                self._page = active_pages[-1]
            else:
                try:
                    self._page = self._context.new_page()
                except Exception:
                    try:
                        self._context = self._browser.new_context()
                        self._apply_stealth(self._context)
                        self._page = self._context.new_page()
                    except Exception:
                        pass

        return self._page

    @_run_on_browser_thread
    def open(self, url: str) -> ToolResult:
        url = self._normalize_url(url)
        if not url.startswith(("http://", "https://")):
            return ToolResult(
                success=False,
                tool_name="browser.open",
                error="Only HTTP and HTTPS URLs are allowed.",
            )

        try:
            page = self._ensure_page()

            if self._is_same_page_or_site(url, page.url):
                try:
                    page.bring_to_front()
                except Exception:
                    pass
                msg = f"Already on {page.url}"
                page_url_lower = getattr(page, "url", "").lower()
                page_title_lower = ""
                try:
                    page_title_lower = (page.title() or "").lower()
                except Exception:
                    pass
                if (
                    "google.com/sorry" in page_url_lower
                    or "recaptcha" in page_url_lower
                    or "our systems have detected unusual traffic" in page_title_lower
                ):
                    msg += " (Verification required: please complete the 'I'm not a robot' check in the visible browser window once; your session cookies will be saved for future searches.)"
                return ToolResult(
                    success=True,
                    tool_name="browser.open",
                    message=msg,
                    data={
                        "url": page.url,
                        "title": page.title() if hasattr(page, "title") else "",
                    },
                    verified=True,
                )

            if hasattr(self._context, "pages"):
                for tab in self._context.pages:
                    if self._is_active_page(tab) and self._is_same_page_or_site(url, tab.url):
                        self._page = tab
                        try:
                            self._page.bring_to_front()
                        except Exception:
                            pass
                        return ToolResult(
                            success=True,
                            tool_name="browser.open",
                            message=f"Reused existing tab at {self._page.url}",
                            data={
                                "url": self._page.url,
                                "title": self._page.title(),
                            },
                            verified=True,
                        )

            page.goto(url, wait_until="domcontentloaded")
            try:
                page.bring_to_front()
            except Exception:
                pass
            self._save_storage_state()

            msg = f"Opened {url}"
            page_url_lower = getattr(page, "url", "").lower()
            page_title_lower = ""
            try:
                page_title_lower = (page.title() or "").lower()
            except Exception:
                pass

            if (
                "google.com/sorry" in page_url_lower
                or "recaptcha" in page_url_lower
                or "our systems have detected unusual traffic" in page_title_lower
            ):
                msg += " (Verification required: please complete the 'I'm not a robot' check in the visible browser window once; your session cookies will be saved for future searches.)"

            return ToolResult(
                success=True,
                tool_name="browser.open",
                message=msg,
                data={
                    "url": page.url,
                    "title": page.title() if hasattr(page, "title") else "",
                },
                verified=True,
            )

        except Exception as error:
            return ToolResult(
                success=False,
                tool_name="browser.open",
                error=str(error),
            )

    @_run_on_browser_thread
    def navigate(self, url: str) -> ToolResult:
        url = self._normalize_url(url)
        if not url.startswith(("http://", "https://")):
            return ToolResult(
                success=False,
                tool_name="browser.navigate",
                error="Only HTTP and HTTPS URLs are allowed.",
            )

        try:
            page = self._ensure_page()

            if self._is_same_page_or_site(url, page.url):
                try:
                    page.bring_to_front()
                except Exception:
                    pass
                msg = f"Already on {page.url}"
                page_url_lower = getattr(page, "url", "").lower()
                page_title_lower = ""
                try:
                    page_title_lower = (page.title() or "").lower()
                except Exception:
                    pass
                if (
                    "google.com/sorry" in page_url_lower
                    or "recaptcha" in page_url_lower
                    or "our systems have detected unusual traffic" in page_title_lower
                ):
                    msg += " (Verification required: please complete the 'I'm not a robot' check in the visible browser window once; your session cookies will be saved for future searches.)"
                return ToolResult(
                    success=True,
                    tool_name="browser.navigate",
                    message=msg,
                    data={
                        "url": page.url,
                        "title": page.title() if hasattr(page, "title") else "",
                    },
                    verified=True,
                )

            page.goto(
                url,
                wait_until="domcontentloaded",
            )
            try:
                page.bring_to_front()
            except Exception:
                pass
            self._save_storage_state()

            msg = f"Navigated to {url}"
            page_url_lower = getattr(page, "url", "").lower()
            page_title_lower = ""
            try:
                page_title_lower = (page.title() or "").lower()
            except Exception:
                pass

            if (
                "google.com/sorry" in page_url_lower
                or "recaptcha" in page_url_lower
                or "our systems have detected unusual traffic" in page_title_lower
            ):
                msg += " (Verification required: please complete the 'I'm not a robot' check in the visible browser window once; your session cookies will be saved for future searches.)"

            return ToolResult(
                success=True,
                tool_name="browser.navigate",
                message=msg,
                data={
                    "url": page.url,
                    "title": page.title() if hasattr(page, "title") else "",
                },
                verified=True,
            )

        except Exception as error:
            return ToolResult(
                success=False,
                tool_name="browser.navigate",
                error=str(error),
            )

    
    @_run_on_browser_thread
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

    @_run_on_browser_thread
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

    @_run_on_browser_thread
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

    @_run_on_browser_thread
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

    @_run_on_browser_thread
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

    @_run_on_browser_thread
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

    @_run_on_browser_thread
    def close(self) -> None:
        self._save_storage_state()
        if self._browser is not None:
            try:
                self._browser.close()
            except Exception:
                pass
            self._browser = None

        if self._playwright is not None:
            try:
                self._playwright.stop()
            except Exception:
                pass
            self._playwright = None

        self._context = None
        self._page = None

    def __del__(self) -> None:
        try:
            if hasattr(self, "_executor") and self._executor is not None:
                self._executor.shutdown(wait=False)
        except Exception:
            pass

    @_run_on_browser_thread
    def get_html_content(self) -> str:
        """Thread-safe extraction of rendered page HTML content."""
        if self._page is None:
            return ""
        try:
            return self._page.content()
        except Exception:
            return ""

    @_run_on_browser_thread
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

    @_run_on_browser_thread
    def new_tab(self, url: str | None = None) -> ToolResult:
        self._ensure_active_page()
        if self._context is None:
            self._ensure_page()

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
        
    @_run_on_browser_thread
    def switch_tab(self, index: int | str = 0) -> ToolResult:
        self._ensure_active_page()
        if self._browser is None or self._context is None:
            return ToolResult(
                success=False,
                tool_name="browser.switch_tab",
                error="Browser is not open.",
            )

        pages = [p for p in getattr(self._context, "pages", []) if self._is_active_page(p)]

        if not pages:
            return ToolResult(
                success=False,
                tool_name="browser.switch_tab",
                error="No open browser tabs.",
            )

        target_page = None
        target_idx = -1

        if isinstance(index, int):
            if 0 <= index < len(pages):
                target_idx = index
                target_page = pages[index]
        elif isinstance(index, str):
            clean_str = index.strip().lower()
            if clean_str.isdigit():
                idx = int(clean_str)
                if 0 <= idx < len(pages):
                    target_idx = idx
                    target_page = pages[idx]
            elif clean_str in ("first", "first tab", "1st"):
                target_idx = 0
                target_page = pages[0]
            elif clean_str in ("second", "second tab", "2nd") and len(pages) > 1:
                target_idx = 1
                target_page = pages[1]
            elif clean_str in ("third", "third tab", "3rd") and len(pages) > 2:
                target_idx = 2
                target_page = pages[2]
            elif clean_str in ("last", "last tab"):
                target_idx = len(pages) - 1
                target_page = pages[-1]
            elif clean_str in ("previous", "prev", "back", "previous tab", "switch back", "go back"):
                curr_idx = pages.index(self._page) if self._page in pages else 0
                target_idx = (curr_idx - 1) % len(pages)
                target_page = pages[target_idx]
            elif clean_str in ("next", "next tab"):
                curr_idx = pages.index(self._page) if self._page in pages else 0
                target_idx = (curr_idx + 1) % len(pages)
                target_page = pages[target_idx]
            else:
                clean_target = clean_str
                for prefix in (
                    "switch back to ",
                    "switch tab to ",
                    "switch to tab ",
                    "switch to ",
                    "switch tab ",
                    "switch back ",
                    "go back to tab ",
                    "go back to ",
                    "back to tab ",
                    "back to ",
                    "switch ",
                    "the ",
                ):
                    if clean_target.startswith(prefix):
                        clean_target = clean_target[len(prefix):].strip()
                if clean_target.endswith(" tab"):
                    clean_target = clean_target[:-4].strip()
                clean_target = clean_target.strip("'\"")

                if clean_target in ("youtube", "yotube", "youtub", "yt"):
                    clean_target = "youtube"

                if clean_target.isdigit():
                    idx = int(clean_target)
                    if 0 <= idx < len(pages):
                        target_idx = idx
                        target_page = pages[idx]
                else:
                    for i, p in enumerate(pages):
                        p_url = getattr(p, "url", "").lower()
                        p_title = ""
                        try:
                            p_title = p.title().lower()
                        except Exception:
                            pass
                        if clean_target and (clean_target in p_url or clean_target in p_title):
                            target_idx = i
                            target_page = p
                            break

        if target_page is None:
            return ToolResult(
                success=False,
                tool_name="browser.switch_tab",
                error=f"No matching tab found for: {index}",
            )

        try:
            self._page = target_page
            self._page.bring_to_front()

            page_title = ""
            try:
                page_title = self._page.title()
            except Exception:
                pass
            page_url = getattr(self._page, "url", "")

            return ToolResult(
                success=True,
                tool_name="browser.switch_tab",
                message=f"Switched to tab {target_idx}: {page_title or page_url}",
                data={
                    "tab_index": target_idx,
                    "url": page_url,
                    "title": page_title,
                },
                verified=True,
            )

        except Exception as error:
            return ToolResult(
                success=False,
                tool_name="browser.switch_tab",
                error=str(error),
            )

    @_run_on_browser_thread
    def list_tabs(self) -> ToolResult:
        self._ensure_active_page()
        if self._browser is None or self._context is None:
            return ToolResult(
                success=False,
                tool_name="browser.list_tabs",
                error="Browser is not open.",
            )

        try:
            pages = [p for p in getattr(self._context, "pages", []) if self._is_active_page(p)]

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

    @_run_on_browser_thread
    def close_tab(self, index: int = -1) -> ToolResult:
        self._ensure_active_page()
        if self._context is None:
            return ToolResult(
                success=False,
                tool_name="browser.close_tab",
                error="Browser is not open.",
            )

        pages = [p for p in getattr(self._context, "pages", []) if self._is_active_page(p)]

        if index == -1 and pages:
            index = pages.index(self._page) if self._page in pages else len(pages) - 1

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

            remaining_pages = [p for p in getattr(self._context, "pages", []) if self._is_active_page(p)]
            if remaining_pages:
                self._page = remaining_pages[
                    min(index, len(remaining_pages) - 1)
                ]
            else:
                self._page = None

            return ToolResult(
                success=True,
                tool_name="browser.close_tab",
                message=f"Closed tab {index}.",
                data={
                    "remaining_tabs": len(remaining_pages),
                    "active_url": self._page.url if self._page else "",
                    "active_title": self._page.title() if self._page else "",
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
        url = normalize_url(arguments.get("url", ""))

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
        url = normalize_url(arguments.get("url", ""))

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

        return self.controller.navigate(url)    
        
def clean_search_query(query: str) -> str:
    """Strip extraneous command prefixes and site suffixes from search queries."""
    cleaned = query.strip().strip("'\"")
    cleaned = re.sub(
        r"^(?:(?:please|now|just|hey\s+nira|can\s+you|could\s+you)\s+)*(?:find|search\s+for|search|look\s+up|look\s+for|play|show|watch|open)\s+(?:(?:on|in|with|at|from)\s+)?(?:the\s+)?(?:youtube|yotube|youtub|yt|you\s+tube|google|duckduckgo|duck\s+duck\s+go|ddg|bing|brave|yahoo)\s+(?:for\s+)?",
        "",
        cleaned,
        flags=re.IGNORECASE,
    ).strip()
    cleaned = re.sub(
        r"^(?:please\s+)?(?:in|on|at|from|with)\s+(?:the\s+)?(?:youtube|yotube|youtub|yt|you\s+tube|google|duckduckgo|duck\s+duck\s+go|ddg|bing|brave|yahoo)\s+(?:search(?:\s+for)?|find|play|watch|look\s+up|for)\s+",
        "",
        cleaned,
        flags=re.IGNORECASE,
    ).strip()
    cleaned = re.sub(
        r"^(?:(?:please|now|just|hey\s+nira|can\s+you|could\s+you)\s+)*(?:find|search\s+for|search|look\s+up|look\s+for|play|show|watch|open)\s+",
        "",
        cleaned,
        flags=re.IGNORECASE,
    ).strip()
    cleaned = re.sub(
        r"\s+(?:in|on|at|from|with)\s+(?:the\s+)?(?:youtube|yotube|youtub|yt|you\s+tube|google|duckduckgo|duck\s+duck\s+go|ddg|bing|brave|yahoo)\b.*$",
        "",
        cleaned,
        flags=re.IGNORECASE,
    ).strip()
    cleaned = re.sub(
        r"\s+(?:for\s+(?:me|us)|please|pls|now|right\s+now)$",
        "",
        cleaned,
        flags=re.IGNORECASE,
    ).strip()
    return cleaned.strip("'\"")


class BrowserSearchTool(Tool):
    name = "browser.search"
    description = "Search the web using Nira's browser."
    risk_level = "controlled"

    argument_schema = {
        "query": "string",
        "engine": "string",
    }

    def __init__(self, controller: BrowserController) -> None:
        self.controller = controller

    def execute(self, arguments: dict[str, Any]) -> ToolResult:
        raw_query = str(arguments.get("query", "")).strip()

        if not raw_query:
            return ToolResult(
                success=False,
                tool_name=self.name,
                error="Search query is required.",
            )

        query = clean_search_query(raw_query) or raw_query

        engine = str(arguments.get("engine", arguments.get("site", ""))).lower().strip()
        if not engine and any(
            re.search(rf"\b{re.escape(y)}\b", raw_query, re.IGNORECASE)
            for y in ("youtube", "yotube", "youtub", "yt", "you tube")
        ):
            engine = "youtube"

        if not engine and self.controller is not None and hasattr(self.controller, "_ensure_active_page"):
            try:
                active_page = self.controller._ensure_active_page()
                if active_page and "youtube.com" in getattr(active_page, "url", "").lower():
                    engine = "youtube"
            except Exception:
                pass

        if not engine:
            lowered = raw_query.lower()
            if any(k in lowered for k in ("duckduckgo", "duck duck go", "ddg")):
                engine = "duckduckgo"
            elif "bing" in lowered:
                engine = "bing"
            elif "brave" in lowered:
                engine = "brave"
            elif "yahoo" in lowered:
                engine = "yahoo"
            else:
                engine = os.environ.get("NIRA_DEFAULT_SEARCH_ENGINE", "google").lower().strip()

        if engine in ("youtube", "yt"):
            url = (
                "https://www.youtube.com/results?search_query="
                + quote_plus(query)
            )
        elif engine in ("duckduckgo", "duck_duck_go", "duck duck go", "ddg"):
            url = (
                "https://duckduckgo.com/?q="
                + quote_plus(query)
            )
        elif engine in ("bing",):
            url = (
                "https://www.bing.com/search?q="
                + quote_plus(query)
            )
        elif engine in ("brave",):
            url = (
                "https://search.brave.com/search?q="
                + quote_plus(query)
            )
        elif engine in ("yahoo",):
            url = (
                "https://search.yahoo.com/search?p="
                + quote_plus(query)
            )
        else:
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
    description = "Switch to an open browser tab by index, title, or site name."
    risk_level = "controlled"

    argument_schema = {
        "target": "string",
    }
    optional_arguments = {
        "target",
        "index",
    }

    def __init__(self, controller: BrowserController) -> None:
        self.controller = controller

    def execute(self, arguments: dict[str, Any]) -> ToolResult:
        raw_target = (
            arguments.get("target")
            if arguments.get("target") is not None
            else arguments.get("index")
            if arguments.get("index") is not None
            else arguments.get("query")
        )
        if raw_target is None:
            raw_target = 0

        target: int | str = raw_target
        if isinstance(target, str) and target.strip().isdigit():
            target = int(target.strip())

        return self.controller.switch_tab(target)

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
    optional_arguments = {
        "index",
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