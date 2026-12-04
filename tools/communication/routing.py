"""Shared natural-language intent matcher for NIRA communication tools."""

from __future__ import annotations

import re
from typing import Any


def match_communication_command(text: str) -> tuple[str, dict[str, Any]] | None:
    """Match natural communication/productivity requests to (tool_name, arguments)."""
    raw = str(text or "").strip()
    if not raw:
        return None
    lowered = raw.lower().strip()

    # 1. List drafts
    if re.match(
        r"^(?:please\s+)?(?:list|show|view|check)\s+(?:all\s+|saved\s+|my\s+)?drafts?\s*[.!?]*$",
        lowered,
    ):
        return ("comm.list_drafts", {})

    # 2. Extract action items
    extract_match = re.match(
        r"^(?:please\s+)?extract\s+(?:action\s+items|tasks|key\s+points)\s+(?:from\s+)?(.+)$",
        raw,
        flags=re.IGNORECASE | re.DOTALL,
    )
    if extract_match:
        body = extract_match.group(1).strip().strip("'\"")
        if body:
            return ("comm.extract_action_items", {"text": body})

    # 3. Rewrite text
    rewrite_match = re.match(
        r"^(?:please\s+)?rewrite\s+(?:this\s+text|text|this)?[:\s]+(.+)$",
        raw,
        flags=re.IGNORECASE | re.DOTALL,
    )
    if rewrite_match:
        body = rewrite_match.group(1).strip().strip("'\"")
        if body:
            return ("comm.rewrite_text", {"text": body})

    # 4. Draft email / message
    draft_match = re.match(
        r"^(?:please\s+)?draft\s+(?:an?\s+)?(?:email|message)\s+to\s+([^\s:]+)\s*(?:(?:saying|with\s+body|:)\s*(.+)|about\s+(.+))?$",
        raw,
        flags=re.IGNORECASE | re.DOTALL,
    )
    if draft_match:
        recipient = draft_match.group(1).strip().rstrip(",.")
        body = (draft_match.group(2) or "").strip()
        about = (draft_match.group(3) or "").strip()
        if not body and about:
            body = f"Regarding: {about}"
        if recipient and body:
            return (
                "comm.draft_message",
                {
                    "recipient": recipient,
                    "subject": about or "Draft",
                    "body": body,
                },
            )

    # 5. Send email (still gated by ToolExecutor sensitive approval)
    send_match = re.match(
        r"^(?:please\s+)?send\s+(?:an?\s+)?email\s+to\s+([^\s:]+)\s+(?:saying|with\s+body|:)\s*(.+)$",
        raw,
        flags=re.IGNORECASE | re.DOTALL,
    )
    if send_match:
        recipient = send_match.group(1).strip().rstrip(",.")
        body = send_match.group(2).strip()
        if recipient and body:
            return (
                "comm.send_email",
                {
                    "recipient": recipient,
                    "subject": "Message from NIRA",
                    "body": body,
                },
            )

    return None

