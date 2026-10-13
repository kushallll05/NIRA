import threading
import urllib.request
import json
import pytest

from cognition.model import LanguageModel
from core.nira import NiraCore
from memory.store import MemoryStore
from ui.server import create_server


class FakeModel(LanguageModel):
    def generate(self, prompt: str, system_prompt: str | None = None) -> str:
        return "{}"


@pytest.fixture
def running_ui_server(tmp_path):
    store = MemoryStore(database_path=str(tmp_path / "server_test.db"))
    nira = NiraCore(model=FakeModel(), memory_store=store)

    server = create_server(nira, host="127.0.0.1", port=0)
    port = server.server_address[1]

    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()

    yield nira, f"http://127.0.0.1:{port}"

    server.shutdown()
    server.server_close()


class TestGuardianHTTPServer:
    def test_get_dashboard_endpoint(self, running_ui_server):
        _, base_url = running_ui_server
        req = urllib.request.Request(f"{base_url}/api/dashboard")
        with urllib.request.urlopen(req) as resp:
            assert resp.status == 200
            data = json.loads(resp.read().decode("utf-8"))
            assert "health" in data
            assert data["health"]["is_healthy"] is True

    def test_get_static_html(self, running_ui_server):
        _, base_url = running_ui_server
        req = urllib.request.Request(f"{base_url}/index.html")
        with urllib.request.urlopen(req) as resp:
            assert resp.status == 200
            content = resp.read().decode("utf-8")
            assert "NIRA GUARDIAN" in content

    def test_emergency_stop_post_endpoint(self, running_ui_server):
        nira, base_url = running_ui_server
        payload = json.dumps({"reason": "Test stop via API"}).encode("utf-8")
        req = urllib.request.Request(
            f"{base_url}/api/emergency-stop",
            data=payload,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req) as resp:
            assert resp.status == 200
            data = json.loads(resp.read().decode("utf-8"))
            assert data["success"] is True

        assert nira.guardian.emergency_stop_triggered is True
        assert "Test stop via API" in nira.guardian.stop_reason

    def test_get_audits_endpoint(self, running_ui_server):
        _, base_url = running_ui_server
        req = urllib.request.Request(f"{base_url}/api/audits?limit=10")
        with urllib.request.urlopen(req) as resp:
            assert resp.status == 200
            data = json.loads(resp.read().decode("utf-8"))
            assert isinstance(data, list)

    def test_get_recovery_and_telemetry_endpoints(self, running_ui_server):
        _, base_url = running_ui_server
        req_rec = urllib.request.Request(f"{base_url}/api/recovery")
        with urllib.request.urlopen(req_rec) as resp:
            assert resp.status == 200
            data = json.loads(resp.read().decode("utf-8"))
            assert "max_retries" in data

        req_tel = urllib.request.Request(f"{base_url}/api/telemetry")
        with urllib.request.urlopen(req_tel) as resp:
            assert resp.status == 200
            data = json.loads(resp.read().decode("utf-8"))
            assert "uptime" in data
            assert data["state_db_ok"] is True

    def test_backup_post_endpoint(self, running_ui_server):
        _, base_url = running_ui_server
        req = urllib.request.Request(
            f"{base_url}/api/backup",
            data=b"{}",
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req) as resp:
            assert resp.status == 200
            data = json.loads(resp.read().decode("utf-8"))
            assert data["success"] is True
            assert "state_backup" in data

