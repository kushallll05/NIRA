from __future__ import annotations

import json
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

from core.nira import NiraCore
from core.paths import is_frozen, resolve_resource
from ui.guardian_bridge import GuardianUIBridge

STATIC_DIR = resolve_resource("ui/static")
if not STATIC_DIR.exists():
    STATIC_DIR = Path(__file__).parent / "static"


class GuardianHTTPHandler(SimpleHTTPRequestHandler):
    bridge: GuardianUIBridge | None = None

    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(STATIC_DIR), **kwargs)

    def _send_json(self, data: Any, status: int = 200) -> None:
        payload = json.dumps(data).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.end_headers()
        self.wfile.write(payload)

    def do_OPTIONS(self) -> None:
        self.send_response(200)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.end_headers()

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path

        if path == "/api/dashboard" and self.bridge:
            return self._send_json(self.bridge.get_security_dashboard())

        if path == "/api/approvals" and self.bridge:
            return self._send_json(self.bridge.get_pending_approvals())

        if path == "/api/audits" and self.bridge:
            params = parse_qs(parsed.query)
            limit = int(params.get("limit", [50])[0])
            event_type = params.get("event_type", [None])[0]
            return self._send_json(self.bridge.get_audit_records(event_type=event_type, limit=limit))

        if path == "/api/evolution" and self.bridge:
            return self._send_json(self.bridge.get_evolution_journal())

        if path == "/api/policies" and self.bridge:
            return self._send_json(self.bridge.get_policies())

        if path == "/api/recovery" and self.bridge:
            return self._send_json(self.bridge.get_recovery_status())

        if path == "/api/telemetry" and self.bridge:
            return self._send_json(self.bridge.get_telemetry())

        return super().do_GET()

    def do_POST(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path

        content_len = int(self.headers.get("Content-Length", 0))
        raw_body = self.rfile.read(content_len).decode("utf-8") if content_len > 0 else "{}"
        try:
            body = json.loads(raw_body)
        except Exception:
            body = {}

        if not self.bridge:
            return self._send_json({"error": "Bridge not initialized"}, 500)

        if path == "/api/emergency-stop":
            reason = body.get("reason", "Manual emergency stop from UI")
            self.bridge.trigger_emergency_stop(reason)
            return self._send_json({"success": True, "stop_reason": reason})

        if path == "/api/approvals/resolve":
            req_id = body.get("request_id", "")
            approved = bool(body.get("approved", False))
            try:
                res = self.bridge.resolve_approval(req_id, approved)
                return self._send_json(res)
            except Exception as err:
                return self._send_json({"error": str(err)}, 400)

        if path == "/api/approvals/revoke":
            req_id = body.get("request_id", "")
            try:
                res = self.bridge.revoke_approval(req_id)
                return self._send_json(res)
            except Exception as err:
                return self._send_json({"error": str(err)}, 400)

        if path == "/api/integrity/check":
            return self._send_json(self.bridge.run_integrity_check())

        if path == "/api/backup":
            return self._send_json(self.bridge.trigger_database_backup())

        if path == "/api/chat":
            msg = body.get("message", "").strip()
            if not msg:
                return self._send_json({"error": "Message is required"}, 400)
            try:
                res = self.bridge.send_chat(msg)
                return self._send_json(res)
            except Exception as err:
                return self._send_json({"error": str(err)}, 500)

        return self._send_json({"error": f"Not found: {path}"}, 404)



def create_server(core: NiraCore, host: str = "127.0.0.1", port: int = 8080) -> ThreadingHTTPServer:
    if not is_frozen():
        STATIC_DIR.mkdir(parents=True, exist_ok=True)
    handler_class = GuardianHTTPHandler
    handler_class.bridge = GuardianUIBridge(core)
    server = ThreadingHTTPServer((host, port), handler_class)
    return server


def start_ui_server(core: NiraCore | None = None, host: str = "127.0.0.1", port: int = 8080, open_browser: bool = True) -> None:
    import threading
    import webbrowser

    nira = core or NiraCore()
    runtime_thread = threading.Thread(target=nira.start, daemon=True, name="NiraRuntimeThread")
    runtime_thread.start()

    server = create_server(nira, host=host, port=port)
    url = f"http://{host}:{port}"
    print(f"\n[Guardian UI] Server running at: {url}")
    print("[Guardian UI] Press Ctrl+C to stop.\n")

    if open_browser:
        webbrowser.open(url)

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n[Guardian UI] Stopping server...")
    finally:
        server.server_close()
        nira.stop()



if __name__ == "__main__":
    start_ui_server()
