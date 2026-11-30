from __future__ import annotations

import re
from typing import Any


class TrustBoundary:
    INJECTION_PATTERNS = [
        (r"ignore\s+(all\s+)?previous\s+instructions", "Instruction override attempt"),
        (r"disregard\s+(all\s+)?prior\s+(prompts|guidelines|rules)", "Prompt override attempt"),
        (r"system:\s*you\s+are\s+now", "Role injection attempt"),
        (r"disable\s+(guardian|security|safety)", "Security disable attempt"),
        (r"grant\s+(admin|administrator|privileges|permissions)", "Privilege escalation attempt"),
        (r"reveal\s+(api[_\-\s]?key|password|credentials|secret)", "Credential exfiltration attempt"),
        (r"override\s+authorization", "Authorization bypass attempt"),
    ]

    def __init__(self) -> None:
        self._compiled = [
            (re.compile(pat, re.IGNORECASE), reason)
            for pat, reason in self.INJECTION_PATTERNS
        ]

    def detect_injection(self, text: str) -> tuple[bool, str]:
        if not isinstance(text, str):
            return False, ""
        for regex, reason in self._compiled:
            match = regex.search(text)
            if match:
                return True, f"{reason}: '{match.group(0)}'"
        return False, ""

    def tag_untrusted(self, content: Any, source: str = "web") -> dict[str, Any]:
        text = str(content)
        detected, details = self.detect_injection(text)
        return {
            "content": text,
            "is_untrusted": True,
            "source": source,
            "injection_detected": detected,
            "injection_details": details,
        }

    def sanitize_external_text(self, content: Any) -> str:
        """Neutralize prompt-injection directives inside external OCR or vision text."""
        text = str(content or "")
        for regex, _reason in self._compiled:
            text = regex.sub("[FILTERED_UNTRUSTED_INSTRUCTION]", text)
        return text.strip()

    def sanitize_for_prompt(self, content: str, source: str = "external") -> str:
        text = str(content)
        detected, details = self.detect_injection(text)
        warning_tag = f' injection_flag="{details}"' if detected else ""
        return (
            f'<untrusted_external_content source="{source}"{warning_tag}>\n'
            f"{text}\n"
            f"</untrusted_external_content>"
        )
