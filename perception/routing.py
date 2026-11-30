"""Shared deterministic intent and tool routing helpers for screen & camera perception."""

from __future__ import annotations

import re
from typing import Any


_PERCEPTION_RULES: tuple[tuple[re.Pattern[str], str, Any], ...] = (
    (
        re.compile(
            r"^(?:please\s+)?(?:enable|grant|allow|turn\s+on)\s+screen\s+(?:access|perception|capture)$",
            re.IGNORECASE,
        ),
        "perception.grant_access",
        lambda _instr: {"modality": "screen"},
    ),
    (
        re.compile(
            r"^(?:please\s+)?(?:disable|revoke|stop|turn\s+off)\s+screen\s+(?:access|perception|capture)$",
            re.IGNORECASE,
        ),
        "perception.revoke_access",
        lambda _instr: {"modality": "screen"},
    ),
    (
        re.compile(
            r"^(?:please\s+)?(?:enable|grant|allow|turn\s+on)\s+(?:camera|webcam)\s+(?:access|perception|capture)$",
            re.IGNORECASE,
        ),
        "perception.grant_access",
        lambda _instr: {"modality": "camera"},
    ),
    (
        re.compile(
            r"^(?:please\s+)?(?:disable|revoke|stop|turn\s+off)\s+(?:camera|webcam)\s+(?:access|perception|capture)$",
            re.IGNORECASE,
        ),
        "perception.revoke_access",
        lambda _instr: {"modality": "camera"},
    ),
    (
        re.compile(
            r"^(?:please\s+)?(?:check|show|get|what(?:'s|\s+is))\s+(?:the\s+)?(?:perception|screen|camera|webcam)\s+(?:status|permissions?|access)\??$",
            re.IGNORECASE,
        ),
        "perception.status",
        lambda _instr: {},
    ),
    (
        re.compile(
            r"^(?:please\s+)?(?:capture|take)\s+(?:a\s+)?(?:screenshot|screen\s+capture|screen\s+snapshot)$",
            re.IGNORECASE,
        ),
        "perception.capture_screen",
        lambda _instr: {},
    ),
    (
        re.compile(
            r"^(?:please\s+)?(?:take\s+(?:a\s+)?(?:photo|picture|snapshot)|capture\s+(?:the\s+)?(?:camera|webcam))$",
            re.IGNORECASE,
        ),
        "perception.capture_camera",
        lambda _instr: {},
    ),
    (
        re.compile(
            r"^(?:please\s+)?(?:"
            r"(?:read|scan|ocr|analyze|analyse|describe|inspect|explain)\s+(?:what(?:'s|\s+is)\s+on\s+)?(?:my\s+|the\s+|this\s+)?screen(?:\s+(?:for|about|to|and)\s+.+)?|"
            r"(?:look\s+at|check|see)\s+(?:what(?:'s|\s+is)\s+on\s+)?(?:my\s+|the\s+|this\s+)?screen(?:\s+.+)?|"
            r"(?:what(?:'s|s|\s+is)|what\s+do\s+you\s+see)\s+(?:currently\s+)?on\s+(?:my\s+|the\s+|this\s+)?screen(?:\s+.+)?"
            r")\??$",
            re.IGNORECASE,
        ),
        "perception.read_screen",
        lambda instr: {"question": instr.strip()},
    ),
    (
        re.compile(
            r"^(?:please\s+)?(?:"
            r"(?:analyze|analyse|describe|inspect|explain)\s+(?:what(?:'s|\s+is)\s+(?:on|in\s+front\s+of)\s+)?(?:my\s+|the\s+)?(?:camera|webcam)(?:\s+.+)?|"
            r"(?:look\s+(?:at|through)|check|see)\s+(?:my\s+|the\s+)?(?:camera|webcam)(?:\s+.+)?|"
            r"(?:what(?:'s|s|\s+is)|what\s+do\s+you\s+see)\s+(?:currently\s+)?(?:on|in|in\s+front\s+of|through)\s+(?:my\s+|the\s+)?(?:camera|webcam)(?:\s+.+)?"
            r")\??$",
            re.IGNORECASE,
        ),
        "perception.analyze_camera",
        lambda instr: {"question": instr.strip()},
    ),
)


def match_perception_command(instruction: str) -> tuple[str, dict[str, Any], str] | None:
    """Match natural perception/vision commands to (tool_name, arguments, target)."""
    cleaned = str(instruction or "").strip()
    if not cleaned:
        return None
    # Strip trailing polite punctuation cleanly for regex matching while preserving question text
    normalized = re.sub(r"[\s\.!]+$", "", cleaned)
    for pattern, tool_name, arg_builder in _PERCEPTION_RULES:
        if pattern.match(normalized):
            args = arg_builder(cleaned)
            target = "camera" if "camera" in tool_name or args.get("modality") == "camera" else "screen"
            return tool_name, args, target
    return None

