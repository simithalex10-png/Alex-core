"""Health commit reporting, structured logs, and smoke-script contracts."""
import io
import json
import os
import threading
import unittest
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

import servidor
from scripts import smoke_http


ROOT = Path(__file__).resolve().parents[1]


class LoggingHealthSmokeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), servidor.Handler)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.base = "http://127.0.0.1:%s" % cls.server.server_address[1]

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=3)

    def test_health_omits_commit_when_host_does_not_provide_one(self):
        with patch.dict(os.environ, {"RENDER_GIT_COMMIT": "", "ALEX_GIT_COMMIT": ""}, clear=False):
            with urllib.request.urlopen(self.base + "/health", timeout=3) as response:
                body = json.loads(response.read().decode("utf-8"))
        self.assertEqual(body["status"], "ok")
        self.assertNotIn("commit", body)

    def test_health_reports_render_commit_when_sha_is_well_formed(self):
        sha = "15ee95ae610677ac9da9da2ea2dbf6b746f039c7"
        with patch.dict(os.environ, {"RENDER_GIT_COMMIT": sha}, clear=False):
            with urllib.request.urlopen(self.base + "/health", timeout=3) as response:
                body = json.loads(response.read().decode("utf-8"))
                request_id = response.headers.get("X-Request-ID")
        self.assertEqual(body["commit"], sha)
        self.assertTrue(request_id)

    def test_health_ignores_malformed_commit_values(self):
        with patch.dict(os.environ, {"RENDER_GIT_COMMIT": "not-a-sha", "ALEX_GIT_COMMIT": ""}, clear=False):
            self.assertEqual(servidor.deployed_commit_sha(), "")

    def test_structured_log_drops_secrets_prompts_and_personal_fields(self):
        captured = io.StringIO()
        with patch("sys.stdout", captured):
            servidor.log_structured(
                "http_access",
                path="/api/chat",
                status=200,
                password="must-not-appear",
                session_token="must-not-appear",
                prompt="must-not-appear",
                client_ip="203.0.113.9",
            )
        line = captured.getvalue().strip()
        payload = json.loads(line)
        rendered = json.dumps(payload)
        self.assertEqual(payload["event"], "http_access")
        self.assertEqual(payload["path"], "/api/chat")
        self.assertNotIn("must-not-appear", rendered)
        self.assertNotIn("203.0.113.9", rendered)
        self.assertNotIn("password", payload)
        self.assertNotIn("prompt", payload)
        self.assertNotIn("client_ip", payload)

    def test_access_log_does_not_include_client_ip(self):
        captured = io.StringIO()
        handler = servidor.Handler.__new__(servidor.Handler)
        handler.request_id = "abc123"
        handler.command = "GET"
        handler.path = "/health?token=must-not-be-logged"
        handler.client_address = ("203.0.113.10", 12345)
        with patch("sys.stdout", captured):
            handler.log_message("%s", "ignored", "200")
        payload = json.loads(captured.getvalue().strip())
        self.assertEqual(payload["event"], "http_access")
        self.assertEqual(payload["path"], "/health")
        self.assertEqual(payload["status"], 200)
        self.assertNotIn("client_ip", payload)
        self.assertNotIn("203.0.113.10", captured.getvalue())
        self.assertNotIn("must-not-be-logged", captured.getvalue())

    def test_static_homepage_includes_request_id(self):
        with urllib.request.urlopen(self.base + "/", timeout=3) as response:
            self.assertEqual(response.status, 200)
            self.assertTrue(response.headers.get("X-Request-ID"))

    def test_smoke_script_is_get_head_only_and_documents_production_default(self):
        source = (ROOT / "scripts" / "smoke_http.py").read_text(encoding="utf-8")
        self.assertIn("GET/HEAD only", source)
        self.assertNotIn('method="POST"', source)
        self.assertNotIn("method='POST'", source)
        self.assertEqual(smoke_http.DEFAULT_BASE_URL, "https://alex-core-ve51.onrender.com")

    def test_workflow_runs_compileall_and_local_smoke(self):
        workflow = (ROOT / ".github" / "workflows" / "validate.yml").read_text(encoding="utf-8")
        self.assertIn("python -m compileall -q .", workflow)
        self.assertIn("python scripts/smoke_http.py --base-url http://127.0.0.1:8765", workflow)
        self.assertIn("permissions:", workflow)
        self.assertIn("ALEX_TEST_DATABASE_URL:", workflow)
        self.assertIn("image: postgres:16", workflow)
        self.assertIn("node tests/browser_account_isolation.mjs", workflow)
        self.assertIn("node tests/browser_smoke.mjs", workflow)


if __name__ == "__main__":
    unittest.main()
