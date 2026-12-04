"""External communication & developer connectors (Slack, Discord, Telegram, WhatsApp, IMAP, VS Code)."""

from __future__ import annotations

import email
from email.header import decode_header
import imaplib
from pathlib import Path
import shutil
import subprocess
from typing import Any

import requests

from guardian.boundary.trust import TrustBoundary
from tools.files.controller import FileController
from tools.result import ToolResult


class ExternalConnectorManager:
    """Vault-backed connectors for messaging platforms, IMAP email reading, and VS Code."""

    SUPPORTED_PLATFORMS = ("slack", "discord", "telegram", "whatsapp")

    def __init__(
        self,
        vault: Any | None = None,
        trust_boundary: TrustBoundary | None = None,
        file_controller: FileController | None = None,
    ) -> None:
        self.vault = vault
        self.trust_boundary = trust_boundary or TrustBoundary()
        self.file_controller = file_controller or FileController()

    def _get_vault_secret(self, key: str) -> str:
        if self.vault is None or getattr(self.vault, "is_locked", True):
            return ""
        return str(self.vault.get_secret(key) or "").strip()

    def send_platform_message(
        self,
        platform: str,
        message: str,
        target: str = "",
    ) -> ToolResult:
        """Send a message to Slack, Discord, Telegram, or WhatsApp using Vault credentials."""
        plat = str(platform or "").strip().lower()
        body = str(message or "").strip()
        if plat not in self.SUPPORTED_PLATFORMS:
            return ToolResult(
                success=False,
                tool_name="comm.send_platform_message",
                error=f"Unsupported platform '{platform}'. Choose from: {', '.join(self.SUPPORTED_PLATFORMS)}.",
            )
        if not body:
            return ToolResult(
                success=False,
                tool_name="comm.send_platform_message",
                error="Message body cannot be empty.",
            )

        try:
            if plat == "slack":
                url = self._get_vault_secret("slack_webhook_url")
                if not url:
                    return ToolResult(False, "comm.send_platform_message", error="Vault secret 'slack_webhook_url' is missing or vault is locked.")
                resp = requests.post(url, json={"text": body}, timeout=10)
                resp.raise_for_status()
            elif plat == "discord":
                url = self._get_vault_secret("discord_webhook_url")
                if not url:
                    return ToolResult(False, "comm.send_platform_message", error="Vault secret 'discord_webhook_url' is missing or vault is locked.")
                resp = requests.post(url, json={"content": body}, timeout=10)
                resp.raise_for_status()
            elif plat == "telegram":
                token = self._get_vault_secret("telegram_bot_token")
                chat_id = str(target or "").strip() or self._get_vault_secret("telegram_chat_id")
                if not token or not chat_id:
                    return ToolResult(False, "comm.send_platform_message", error="Vault secrets 'telegram_bot_token' and 'telegram_chat_id' (or target) are required.")
                resp = requests.post(
                    f"https://api.telegram.org/bot{token}/sendMessage",
                    json={"chat_id": chat_id, "text": body},
                    timeout=10,
                )
                resp.raise_for_status()
            elif plat == "whatsapp":
                token = self._get_vault_secret("whatsapp_token")
                phone_id = self._get_vault_secret("whatsapp_phone_id")
                recipient = str(target or "").strip() or self._get_vault_secret("whatsapp_default_to")
                if not token or not phone_id or not recipient:
                    return ToolResult(False, "comm.send_platform_message", error="Vault secrets 'whatsapp_token', 'whatsapp_phone_id', and target recipient are required.")
                resp = requests.post(
                    f"https://graph.facebook.com/v19.0/{phone_id}/messages",
                    headers={"Authorization": f"Bearer {token}"},
                    json={
                        "messaging_product": "whatsapp",
                        "to": recipient,
                        "type": "text",
                        "text": {"body": body},
                    },
                    timeout=10,
                )
                resp.raise_for_status()

            return ToolResult(
                success=True,
                tool_name="comm.send_platform_message",
                message=f"Sent message via {plat}.",
                data={"platform": plat, "target": target},
                verified=True,
            )
        except Exception as exc:
            return ToolResult(
                success=False,
                tool_name="comm.send_platform_message",
                error=f"Failed to send {plat} message: {exc}",
            )

    def fetch_recent_emails(
        self,
        limit: int = 5,
        mailbox: str = "INBOX",
        imap_host: str = "",
        imap_user: str = "",
    ) -> ToolResult:
        """Fetch and sanitize recent email subjects/senders via IMAP using Vault credentials."""
        host = str(imap_host or "").strip() or self._get_vault_secret("imap_host")
        user = str(imap_user or "").strip() or self._get_vault_secret("imap_user")
        password = self._get_vault_secret("imap_password")

        if not host or not user or not password:
            return ToolResult(
                success=False,
                tool_name="comm.fetch_recent_emails",
                error="IMAP configuration missing. Unlock Secure Vault with 'imap_host', 'imap_user', and 'imap_password'.",
            )

        count = max(1, min(int(limit), 25))
        emails_out: list[dict[str, str]] = []
        try:
            with imaplib.IMAP4_SSL(host) as client:
                client.login(user, password)
                client.select(mailbox, readonly=True)
                status, data = client.search(None, "ALL")
                if status != "OK" or not data or not data[0]:
                    return ToolResult(True, "comm.fetch_recent_emails", message="Mailbox is empty.", data={"count": 0, "emails": []}, verified=True)
                ids = data[0].split()[-count:]
                for msg_id in reversed(ids):
                    st, msg_data = client.fetch(msg_id, "(RFC822.HEADER)")
                    if st != "OK" or not msg_data:
                        continue
                    raw_bytes = msg_data[0][1] if isinstance(msg_data[0], tuple) else b""
                    parsed = email.message_from_bytes(raw_bytes)
                    subj = self._decode_header(parsed.get("Subject", ""))
                    sender = self._decode_header(parsed.get("From", ""))
                    emails_out.append({
                        "from": self.trust_boundary.sanitize_external_text(sender),
                        "subject": self.trust_boundary.sanitize_external_text(subj),
                        "date": str(parsed.get("Date", "")).strip(),
                    })
            return ToolResult(
                success=True,
                tool_name="comm.fetch_recent_emails",
                message=f"Fetched {len(emails_out)} recent email(s).",
                data={"count": len(emails_out), "emails": emails_out},
                verified=True,
            )
        except Exception as exc:
            return ToolResult(
                success=False,
                tool_name="comm.fetch_recent_emails",
                error=f"Failed to fetch emails: {exc}",
            )

    @staticmethod
    def _decode_header(value: str) -> str:
        parts = []
        for chunk, enc in decode_header(value or ""):
            if isinstance(chunk, bytes):
                parts.append(chunk.decode(enc or "utf-8", errors="replace"))
            else:
                parts.append(str(chunk))
        return "".join(parts).strip()

    def open_in_vscode(self, path: str = ".") -> ToolResult:
        """Open a permitted file or directory in VS Code."""
        resolved = self.file_controller._resolve_path(path or ".")
        denied = self.file_controller._check_access(resolved, "comm.open_in_vscode")
        if denied is not None:
            return denied
        if not resolved.exists():
            return ToolResult(False, "comm.open_in_vscode", error=f"Path not found: '{path}'")

        code_bin = shutil.which("code") or shutil.which("code.cmd")
        if not code_bin:
            return ToolResult(False, "comm.open_in_vscode", error="VS Code CLI ('code') not found in PATH.")

        try:
            subprocess.Popen([code_bin, str(resolved)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return ToolResult(
                success=True,
                tool_name="comm.open_in_vscode",
                message=f"Opened '{Path(resolved).name}' in VS Code.",
                data={"path": str(resolved)},
                verified=True,
            )
        except Exception as exc:
            return ToolResult(False, "comm.open_in_vscode", error=f"Failed to launch VS Code: {exc}")

