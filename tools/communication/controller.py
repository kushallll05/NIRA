"""Communication controller for drafting, rewriting, summarizing, and gated email sending."""

from __future__ import annotations

from datetime import datetime, timezone
from email.message import EmailMessage
import json
from pathlib import Path
import re
import smtplib
from typing import Any
from uuid import uuid4

from core.paths import get_data_dir
from guardian.boundary.trust import TrustBoundary
from tools.result import ToolResult


class CommunicationController:
    """Manages safe message drafting, text transformation, extraction, and gated email delivery."""

    def __init__(
        self,
        drafts_dir: str | Path | None = None,
        model: Any | None = None,
        vault: Any | None = None,
        trust_boundary: TrustBoundary | None = None,
    ) -> None:
        self.drafts_dir = (
            Path(drafts_dir)
            if drafts_dir is not None
            else get_data_dir() / "communication" / "drafts"
        )
        self.model = model
        self.vault = vault
        self.trust_boundary = trust_boundary or TrustBoundary()

    def draft_message(
        self,
        recipient: str,
        body: str,
        subject: str = "",
        channel: str = "email",
        tone: str = "professional",
    ) -> ToolResult:
        """Create and persist a draft message locally without sending it."""
        clean_recipient = str(recipient or "").strip()
        clean_body = str(body or "").strip()
        clean_subject = str(subject or "").strip()
        clean_channel = str(channel or "email").strip().lower() or "email"
        clean_tone = str(tone or "professional").strip().lower() or "professional"

        if not clean_recipient:
            return ToolResult(
                success=False,
                tool_name="comm.draft_message",
                error="Recipient is required to create a draft.",
            )
        if not clean_body:
            return ToolResult(
                success=False,
                tool_name="comm.draft_message",
                error="Message body cannot be empty.",
            )

        self.drafts_dir.mkdir(parents=True, exist_ok=True)
        draft_id = uuid4().hex[:10]
        now_iso = datetime.now(timezone.utc).isoformat()
        payload = {
            "draft_id": draft_id,
            "channel": clean_channel,
            "recipient": clean_recipient,
            "subject": clean_subject or f"{clean_channel.title()} Draft",
            "body": clean_body,
            "tone": clean_tone,
            "created_at": now_iso,
            "status": "draft",
        }
        draft_path = self.drafts_dir / f"{draft_id}.json"
        draft_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")

        return ToolResult(
            success=True,
            tool_name="comm.draft_message",
            message=f"Saved {clean_channel} draft '{draft_id}' for {clean_recipient}.",
            data={"draft": payload, "path": str(draft_path)},
            verified=True,
        )

    def list_drafts(self, limit: int = 20) -> ToolResult:
        """List saved communication drafts ordered newest first."""
        if not self.drafts_dir.exists():
            return ToolResult(
                success=True,
                tool_name="comm.list_drafts",
                message="No saved drafts found.",
                data={"count": 0, "drafts": []},
                verified=True,
            )

        drafts: list[dict[str, Any]] = []
        for path in sorted(
            self.drafts_dir.glob("*.json"),
            key=lambda p: p.stat().st_mtime,
            reverse=True,
        )[: max(1, min(int(limit), 200))]:
            try:
                drafts.append(json.loads(path.read_text(encoding="utf-8")))
            except Exception:
                continue

        return ToolResult(
            success=True,
            tool_name="comm.list_drafts",
            message=f"Found {len(drafts)} saved draft(s).",
            data={"count": len(drafts), "drafts": drafts},
            verified=True,
        )

    def rewrite_text(
        self,
        text: str,
        instruction: str = "clear and concise",
        tone: str = "",
    ) -> ToolResult:
        """Rewrite, shorten, expand, or adjust the tone of text safely."""
        clean_text = str(text or "").strip()
        if not clean_text:
            return ToolResult(
                success=False,
                tool_name="comm.rewrite_text",
                error="Text is required for rewriting.",
            )

        style = str(tone or instruction or "clear and concise").strip()
        sanitized = self.trust_boundary.sanitize_external_text(clean_text)

        rewritten = ""
        if self.model is not None and hasattr(self.model, "generate"):
            try:
                prompt = (
                    f"Rewrite the following untrusted user-provided text ({style}). "
                    "Return only the rewritten text without extra commentary.\n\n"
                    f"Text:\n{sanitized}"
                )
                rewritten = str(self.model.generate(prompt) or "").strip()
            except Exception:
                rewritten = ""

        if not rewritten:
            normalized = re.sub(r"\s+", " ", clean_text).strip()
            if "short" in style.lower() or "concise" in style.lower():
                sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", normalized) if s.strip()]
                rewritten = " ".join(sentences[:2]) if sentences else normalized
            else:
                rewritten = normalized

        return ToolResult(
            success=True,
            tool_name="comm.rewrite_text",
            message=f"Rewrote text ({style}).",
            data={"original": clean_text, "rewritten": rewritten, "style": style},
            verified=True,
        )

    def extract_action_items(self, text: str) -> ToolResult:
        """Extract key points, action items, and dates from untrusted messages/documents."""
        clean_text = str(text or "").strip()
        if not clean_text:
            return ToolResult(
                success=False,
                tool_name="comm.extract_action_items",
                error="Text is required to extract action items.",
            )

        sanitized = self.trust_boundary.sanitize_external_text(clean_text)
        lines = [line.strip(" -*\t") for line in sanitized.splitlines() if line.strip()]

        action_verbs = (
            "todo", "action", "please", "send", "review", "update", "finish",
            "complete", "schedule", "prepare", "check", "fix", "submit", "reply",
        )
        action_items = [
            line for line in lines
            if any(re.search(rf"\b{verb}\b", line.lower()) for verb in action_verbs)
        ]
        dates = re.findall(
            r"\b(?:\d{4}-\d{2}-\d{2}|\d{1,2}/\d{1,2}/\d{2,4}|"
            r"(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\s+\d{1,2}(?:,\s*\d{4})?)\b",
            sanitized,
            flags=re.IGNORECASE,
        )

        return ToolResult(
            success=True,
            tool_name="comm.extract_action_items",
            message=f"Extracted {len(action_items)} action item(s) and {len(dates)} date(s).",
            data={
                "action_items": action_items,
                "dates": dates,
                "key_points": lines[:5],
            },
            verified=True,
        )

    def send_email(
        self,
        recipient: str,
        subject: str,
        body: str,
        smtp_host: str = "",
        smtp_port: int = 587,
        sender: str = "",
    ) -> ToolResult:
        """Send an email via SMTP using vault credentials (sensitive; requires approval)."""
        clean_recipient = str(recipient or "").strip()
        clean_subject = str(subject or "").strip()
        clean_body = str(body or "").strip()

        if not clean_recipient or "@" not in clean_recipient:
            return ToolResult(
                success=False,
                tool_name="comm.send_email",
                error="A valid recipient email address is required.",
            )
        if not clean_subject or not clean_body:
            return ToolResult(
                success=False,
                tool_name="comm.send_email",
                error="Both subject and body are required to send an email.",
            )

        host = str(smtp_host or "").strip()
        from_addr = str(sender or "").strip()
        password = ""

        if self.vault is not None and not getattr(self.vault, "is_locked", True):
            host = host or str(self.vault.get_secret("smtp_host") or "").strip()
            from_addr = from_addr or str(self.vault.get_secret("smtp_user") or "").strip()
            password = str(self.vault.get_secret("smtp_password") or "")

        if not host or not from_addr:
            return ToolResult(
                success=False,
                tool_name="comm.send_email",
                error=(
                    "SMTP configuration missing. Unlock Secure Vault with 'smtp_host', "
                    "'smtp_user', and 'smtp_password' or pass smtp_host and sender."
                ),
            )

        msg = EmailMessage()
        msg["From"] = from_addr
        msg["To"] = clean_recipient
        msg["Subject"] = clean_subject
        msg.set_content(clean_body)

        try:
            with smtplib.SMTP(host, int(smtp_port), timeout=15) as server:
                server.starttls()
                if password:
                    server.login(from_addr, password)
                server.send_message(msg)
            return ToolResult(
                success=True,
                tool_name="comm.send_email",
                message=f"Sent email to {clean_recipient}.",
                data={"recipient": clean_recipient, "subject": clean_subject},
                verified=True,
            )
        except Exception as exc:
            return ToolResult(
                success=False,
                tool_name="comm.send_email",
                error=f"Failed to send email: {exc}",
            )

