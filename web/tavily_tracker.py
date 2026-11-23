"""Tavily search credit tracker with persistent monthly tracking."""

from __future__ import annotations

from datetime import datetime, timezone
import json
import logging
import os
from pathlib import Path
import threading
from typing import Any

logger = logging.getLogger(__name__)

DEFAULT_CREDIT_LIMIT = 1000
DEFAULT_STORAGE_PATH = Path("data") / "tavily_credits.json"


class TavilyCreditTracker:
    """Tracks and persists Tavily search API credit consumption per calendar month.

    Auto-resets usage when the calendar month changes and prevents searches
    when remaining credits reach zero.
    """

    def __init__(
        self,
        storage_path: str | Path | None = None,
        default_limit: int | None = None,
    ) -> None:
        self.storage_path = Path(storage_path) if storage_path else DEFAULT_STORAGE_PATH
        env_limit = os.environ.get("TAVILY_MONTHLY_CREDITS")
        if default_limit is not None:
            self.default_limit = default_limit
        elif env_limit and env_limit.isdigit():
            self.default_limit = int(env_limit)
        else:
            self.default_limit = DEFAULT_CREDIT_LIMIT

        self._lock = threading.Lock()

    @staticmethod
    def current_month_key() -> str:
        """Return the current year and month as 'YYYY-MM'."""
        return datetime.now(timezone.utc).strftime("%Y-%m")

    def _read_raw(self) -> dict[str, Any]:
        """Read existing tracker JSON or return default empty state."""
        if not self.storage_path.is_file():
            return {
                "month": self.current_month_key(),
                "limit": self.default_limit,
                "used": 0,
            }
        try:
            with open(self.storage_path, "r", encoding="utf-8") as f:
                data = json.load(f)
                if isinstance(data, dict):
                    return data
        except Exception as exc:
            logger.warning("Failed to read Tavily credits file %s: %s", self.storage_path, exc)
        return {
            "month": self.current_month_key(),
            "limit": self.default_limit,
            "used": 0,
        }

    def _write_raw(self, data: dict[str, Any]) -> None:
        """Write tracker JSON atomically to disk."""
        try:
            self.storage_path.parent.mkdir(parents=True, exist_ok=True)
            temp_path = self.storage_path.with_suffix(".tmp")
            with open(temp_path, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2)
            temp_path.replace(self.storage_path)
        except Exception as exc:
            logger.error("Failed to save Tavily credits file %s: %s", self.storage_path, exc)

    def load_data(self) -> dict[str, Any]:
        """Load credit data, performing monthly auto-reset if month has rolled over."""
        with self._lock:
            data = self._read_raw()
            current_month = self.current_month_key()
            recorded_month = data.get("month", "")

            # Monthly rollover auto-reset
            if recorded_month != current_month:
                logger.info(
                    "Tavily credit month changed from %s to %s. Resetting used credits to 0.",
                    recorded_month,
                    current_month,
                )
                data["month"] = current_month
                data["used"] = 0
                if "limit" not in data or data["limit"] <= 0:
                    data["limit"] = self.default_limit
                self._write_raw(data)

            return data

    @property
    def limit(self) -> int:
        data = self.load_data()
        return int(data.get("limit", self.default_limit))

    @property
    def used(self) -> int:
        data = self.load_data()
        return int(data.get("used", 0))

    def get_remaining_credits(self) -> int:
        """Calculate remaining monthly credits: max(0, limit - used)."""
        data = self.load_data()
        limit = int(data.get("limit", self.default_limit))
        used = int(data.get("used", 0))
        return max(0, limit - used)

    def is_empty(self) -> bool:
        """Return True if monthly credits are exhausted."""
        return self.get_remaining_credits() <= 0

    def can_consume(self, cost: int = 1) -> bool:
        """Check whether enough credits remain for an intended search operation."""
        return self.get_remaining_credits() >= cost

    def get_status_summary(self) -> str:
        """Return human-readable credit status summary."""
        data = self.load_data()
        limit = int(data.get("limit", self.default_limit))
        used = int(data.get("used", 0))
        remaining = max(0, limit - used)
        return f"Tavily credits: {used} used / {limit} limit ({remaining} remaining)"

    def consume_credits(self, cost: int = 1) -> int:
        """Deduct credits on successful Tavily search response and persist updated state.

        Returns remaining credits count.
        """
        with self._lock:
            data = self._read_raw()
            current_month = self.current_month_key()
            if data.get("month") != current_month:
                data["month"] = current_month
                data["used"] = 0

            limit = int(data.get("limit", self.default_limit))
            used = int(data.get("used", 0)) + cost
            data["used"] = used
            self._write_raw(data)

            remaining = max(0, limit - used)
            if remaining == 0:
                msg = f"Tavily credits are empty (0/{limit} remaining)"
                logger.warning(msg)
                print(msg)
            else:
                logger.debug(
                    "Tavily credits consumed %d: %d/%d remaining",
                    cost,
                    remaining,
                    limit,
                )
            return remaining

    def mark_exhausted(self) -> None:
        """Mark monthly credits as exhausted when Tavily API reports quota limit."""
        with self._lock:
            data = self._read_raw()
            limit = int(data.get("limit", self.default_limit))
            data["used"] = max(limit, int(data.get("used", 0)))
            self._write_raw(data)

            msg = f"Tavily credits are empty (0/{limit} remaining)"
            logger.warning(msg)
            print(msg)

    def reset(self, month: str | None = None, limit: int | None = None) -> None:
        """Reset credit counter manually or for testing."""
        with self._lock:
            data = {
                "month": month or self.current_month_key(),
                "limit": limit or self.default_limit,
                "used": 0,
            }
            self._write_raw(data)

