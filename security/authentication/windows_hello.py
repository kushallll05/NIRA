"""Windows Hello / OS user-consent fallback authentication for NIRA."""

from __future__ import annotations

from dataclasses import dataclass
import sys
from typing import Callable


@dataclass
class WindowsHelloResult:
    """Outcome of a Windows Hello verification attempt."""

    success: bool
    status: str
    reason: str = ""


class WindowsHelloAuthenticator:
    """Optional Windows Hello user-presence verification fallback (fail-closed)."""

    def __init__(
        self,
        consent_fn: Callable[[str], str] | None = None,
    ) -> None:
        self._consent_fn = consent_fn

    def is_available(self) -> bool:
        """Return whether Windows Hello user consent verification is available."""
        if self._consent_fn is not None:
            return True
        if sys.platform != "win32":
            return False
        try:
            import winrt.windows.security.credentials.ui as cui  # type: ignore
            return hasattr(cui, "UserConsentVerifier")
        except Exception:
            return False

    def verify(self, message: str = "Verify identity for NIRA protected action") -> WindowsHelloResult:
        """Prompt Windows Hello verification; always fail-closed when unavailable or denied."""
        if self._consent_fn is not None:
            try:
                outcome = str(self._consent_fn(message) or "").strip().lower()
            except Exception as exc:
                return WindowsHelloResult(False, "error", f"Windows Hello error: {exc}")
            if outcome in {"verified", "true", "ok"}:
                return WindowsHelloResult(True, "verified", "Windows Hello verification succeeded.")
            return WindowsHelloResult(False, outcome or "denied", "Windows Hello verification denied.")

        if sys.platform != "win32":
            return WindowsHelloResult(False, "unsupported_os", "Windows Hello is only supported on Windows.")

        try:
            import asyncio
            import winrt.windows.security.credentials.ui as cui  # type: ignore

            async def _check() -> str:
                avail = await cui.UserConsentVerifier.check_availability_async()
                if str(avail).lower().endswith("available") is False:
                    return "unavailable"
                res = await cui.UserConsentVerifier.request_verification_async(message)
                return "verified" if "verified" in str(res).lower() else "denied"

            outcome = asyncio.run(_check())
            if outcome == "verified":
                return WindowsHelloResult(True, "verified", "Windows Hello verification succeeded.")
            return WindowsHelloResult(False, outcome, f"Windows Hello status: {outcome}")
        except Exception as exc:
            return WindowsHelloResult(False, "unavailable", f"Windows Hello unavailable: {exc}")

