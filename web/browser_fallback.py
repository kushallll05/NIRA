"""Playwright-based browser fallback for JS-heavy web pages."""

from __future__ import annotations

import logging
from typing import Any

from web.models import FetchedPage

logger = logging.getLogger(__name__)


class BrowserFallbackFetcher:
    """Uses Playwright browser integration when normal HTTP retrieval is insufficient."""

    def __init__(self, browser_controller: Any | None = None) -> None:
        self.browser_controller = browser_controller

    def is_available(self) -> bool:
        return self.browser_controller is not None

    def fetch(self, url: str) -> FetchedPage:
        """Fetch page content by rendering through the browser controller."""
        if not self.browser_controller:
            return FetchedPage(
                url=url,
                status_code=503,
                error="Browser controller not available for fallback rendering.",
            )

        try:
            open_res = self.browser_controller.open(url)
            if not open_res.success:
                return FetchedPage(
                    url=url,
                    status_code=500,
                    error=f"Browser navigation failed: {open_res.error}",
                )

            # Thread-safe extraction of rendered HTML content
            html_content = ""
            if hasattr(self.browser_controller, "get_html_content"):
                try:
                    candidate = self.browser_controller.get_html_content()
                    if isinstance(candidate, str) and candidate:
                        html_content = candidate
                except Exception:
                    pass

            if html_content:
                return FetchedPage(
                    url=url,
                    status_code=200,
                    html_content=html_content,
                    is_browser_rendered=True,
                )

            # Fallback to read_page tool result
            read_res = self.browser_controller.read_page()
            if read_res.success and isinstance(read_res.data, dict):
                text = read_res.data.get("text", "")
                title = read_res.data.get("title", "Rendered Page")
                synth_html = f"<html><head><title>{title}</title></head><body><article>{text}</article></body></html>"
                return FetchedPage(
                    url=read_res.data.get("url", url),
                    status_code=200,
                    html_content=synth_html,
                    is_browser_rendered=True,
                )

            return FetchedPage(
                url=url,
                status_code=500,
                error=read_res.error or "Failed to read page from browser.",
            )

        except Exception as exc:
            return FetchedPage(
                url=url,
                status_code=500,
                error=f"Browser fallback exception: {exc}",
            )

