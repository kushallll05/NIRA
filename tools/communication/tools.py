"""Tool wrappers for CommunicationController."""

from __future__ import annotations

from typing import Any

from tools.base import Tool
from tools.communication.controller import CommunicationController
from tools.result import ToolResult


class CommDraftMessageTool(Tool):
    name = "comm.draft_message"
    description = "Draft and save an email or message locally without sending it."
    risk_level = "safe"

    argument_schema = {
        "recipient": "string",
        "body": "string",
        "subject": "string",
        "channel": "string",
        "tone": "string",
    }
    optional_arguments = {"subject", "channel", "tone"}

    def __init__(self, controller: CommunicationController) -> None:
        self.controller = controller

    def execute(self, arguments: dict[str, Any]) -> ToolResult:
        return self.controller.draft_message(
            recipient=str(arguments.get("recipient", "")),
            body=str(arguments.get("body", "")),
            subject=str(arguments.get("subject", "")),
            channel=str(arguments.get("channel", "email")),
            tone=str(arguments.get("tone", "professional")),
        )


class CommListDraftsTool(Tool):
    name = "comm.list_drafts"
    description = "List locally saved communication drafts."
    risk_level = "safe"

    argument_schema = {"limit": "integer"}
    optional_arguments = {"limit"}

    def __init__(self, controller: CommunicationController) -> None:
        self.controller = controller

    def execute(self, arguments: dict[str, Any]) -> ToolResult:
        try:
            limit = int(arguments.get("limit", 20))
        except (TypeError, ValueError):
            limit = 20
        return self.controller.list_drafts(limit=limit)


class CommRewriteTextTool(Tool):
    name = "comm.rewrite_text"
    description = "Rewrite, shorten, expand, or adjust the tone of text."
    risk_level = "safe"

    argument_schema = {
        "text": "string",
        "instruction": "string",
        "tone": "string",
    }
    optional_arguments = {"instruction", "tone"}

    def __init__(self, controller: CommunicationController) -> None:
        self.controller = controller

    def execute(self, arguments: dict[str, Any]) -> ToolResult:
        return self.controller.rewrite_text(
            text=str(arguments.get("text", "")),
            instruction=str(arguments.get("instruction", "clear and concise")),
            tone=str(arguments.get("tone", "")),
        )


class CommExtractActionItemsTool(Tool):
    name = "comm.extract_action_items"
    description = "Extract action items, dates, and key points from messages or documents."
    risk_level = "safe"

    argument_schema = {"text": "string"}

    def __init__(self, controller: CommunicationController) -> None:
        self.controller = controller

    def execute(self, arguments: dict[str, Any]) -> ToolResult:
        return self.controller.extract_action_items(text=str(arguments.get("text", "")))


class CommSendEmailTool(Tool):
    name = "comm.send_email"
    description = "Send an email via SMTP (requires explicit user confirmation)."
    risk_level = "sensitive"

    argument_schema = {
        "recipient": "string",
        "subject": "string",
        "body": "string",
        "smtp_host": "string",
        "smtp_port": "integer",
        "sender": "string",
    }
    optional_arguments = {"smtp_host", "smtp_port", "sender"}

    def __init__(self, controller: CommunicationController) -> None:
        self.controller = controller

    def execute(self, arguments: dict[str, Any]) -> ToolResult:
        try:
            port = int(arguments.get("smtp_port", 587))
        except (TypeError, ValueError):
            port = 587
        return self.controller.send_email(
            recipient=str(arguments.get("recipient", "")),
            subject=str(arguments.get("subject", "")),
            body=str(arguments.get("body", "")),
            smtp_host=str(arguments.get("smtp_host", "")),
            smtp_port=port,
            sender=str(arguments.get("sender", "")),
        )

