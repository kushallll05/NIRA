"""HTTP page retrieval client with safety bounds and timeout handling."""

from __future__ import annotations

import logging
from typing import Any
from urllib.parse import urlparse

import requests

from web.models import FetchedPage

logger = logging.getLogger(__name__)


class PageFetcher:
    """Safely retrieves public web pages via HTTP with size and time bounds."""

    USER_AGENT = (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36 NiraWebIntelligence/1.0"
    )

    def __init__(
        self,
        timeout: float = 10.0,
        max_bytes: int = 1_000_000,  # 1 MB
    ) -> None:
        self.timeout = timeout
        self.max_bytes = max_bytes
        self.session = requests.Session()
        self.session.headers.update(
            {
                "User-Agent": self.USER_AGENT,
                "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
                "Accept-Language": "en-US,en;q=0.9",
            }
        )

    def fetch(self, url: str) -> FetchedPage:
        """Fetch URL content with safety limits and error classification."""
        clean_url = url.strip()
        if not clean_url or not self._is_valid_url(clean_url):
            return FetchedPage(
                url=clean_url,
                status_code=400,
                error="Invalid or non-HTTP URL provided.",
            )

        try:
            resp = self.session.get(
                clean_url,
                timeout=self.timeout,
                stream=True,
                allow_redirects=True,
            )

            content_type = resp.headers.get("Content-Type", "").lower()
            if not self._is_text_content(content_type):
                return FetchedPage(
                    url=clean_url,
                    status_code=resp.status_code,
                    content_type=content_type,
                    error=f"Unsupported non-text content type: {content_type}",
                )

            # Read chunks up to max_bytes
            chunks: list[str] = []
            total_bytes = 0

            for chunk in resp.iter_content(chunk_size=16384, decode_unicode=True):
                if not chunk:
                    break
                chunks.append(chunk)
                total_bytes += len(chunk.encode("utf-8", errors="ignore"))
                if total_bytes >= self.max_bytes:
                    break

            html_body = "".join(chunks)

            return FetchedPage(
                url=resp.url or clean_url,
                status_code=resp.status_code,
                html_content=html_body,
                content_type=content_type,
                headers=dict(resp.headers),
                error=None if resp.status_code == 200 else f"HTTP {resp.status_code}",
            )

        except requests.exceptions.Timeout:
            return FetchedPage(
                url=clean_url,
                status_code=504,
                error="Request timed out.",
            )
        except requests.exceptions.SSLError as exc:
            return FetchedPage(
                url=clean_url,
                status_code=526,
                error=f"SSL certificate validation error: {exc}",
            )
        except requests.exceptions.ConnectionError:
            return FetchedPage(
                url=clean_url,
                status_code=502,
                error="Connection to server failed.",
            )
        except Exception as exc:
            return FetchedPage(
                url=clean_url,
                status_code=500,
                error=f"Fetch failed: {exc}",
            )

    @staticmethod
    def _is_valid_url(url: str) -> bool:
        try:
            parsed = urlparse(url)
            return parsed.scheme in ("http", "https") and bool(parsed.netloc)
        except Exception:
            return False

    @staticmethod
    def _is_text_content(content_type: str) -> bool:
        if not content_type:
            return True  # Assume text/html if unspecified
        allowed = ("text/html", "application/xhtml+xml", "text/plain", "application/json", "application/xml")
        return any(a in content_type for a in allowed)

