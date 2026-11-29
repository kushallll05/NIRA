from __future__ import annotations

import re
import time
from typing import Any


class AuditLogger:
    SENSITIVE_KEYS = {
        "password",
        "passwd",
        "api_key",
        "apikey",
        "access_key",
        "secret_key",
        "private_key",
        "token",
        "access_token",
        "refresh_token",
        "secret",
        "authorization",
        "auth",
        "credential",
        "credentials",
        "cookie",
        "set_cookie",
    }

    def __init__(self, max_records: int = 1000) -> None:
        self.max_records = max_records
        self._records: list[dict[str, Any]] = []

    def redact(self, data: Any) -> Any:
        if isinstance(data, dict):
            redacted = {}
            for key, value in data.items():
                if any(s in str(key).lower() for s in self.SENSITIVE_KEYS):
                    redacted[key] = "[REDACTED]"
                else:
                    redacted[key] = self.redact(value)
            return redacted
        if isinstance(data, list):
            return [self.redact(item) for item in data]
        
        if isinstance(data, str):
            # Redact bearer credentials.
            data = re.sub(
                r"(?i)(bearer\s+)[a-zA-Z0-9_\-\.~+/]+=*",
                r"\1[REDACTED]",
                data,
            )

            # Redact common key=value and key: value formats.
            sensitive_names = (
                r"password|passwd|api[_-]?key|access[_-]?key|"
                r"secret(?:[_-]?key)?|private[_-]?key|"
                r"access[_-]?token|refresh[_-]?token|token|"
                r"authorization|credential|cookie"
            )
            data = re.sub(
                rf"""(?i)\b({sensitive_names})\b(\s*[:=]\s*)"""
                r"""("[^"]*"|'[^']*'|[^\s,;&]+)""",
                r"\1\2[REDACTED]",
                data,
            )
            return data

        return data

    def log(
        self,
        event_type: str,
        component: str,
        data: dict[str, Any] | None = None,
        risk_level: str = "safe",
    ) -> dict[str, Any]:
        entry = {
            "timestamp": time.time(),
            "event_type": event_type,
            "component": component,
            "risk_level": risk_level,
            "data": self.redact(data or {}),
        }
        self._records.append(entry)
        if len(self._records) > self.max_records:
            self._records.pop(0)
        return entry

    def get_records(
        self,
        event_type: str | None = None,
        limit: int | None = None,
    ) -> list[dict[str, Any]]:
        results = [
            r for r in self._records
            if event_type is None or r["event_type"] == event_type
        ]
        if limit is not None:
            return results[-limit:]
        return list(results)

    def clear(self) -> None:
        self._records.clear()
