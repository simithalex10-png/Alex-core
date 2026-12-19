import json
import os
import threading
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from unittest.mock import patch

import servidor


class CoreApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), servidor.Handler)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.base = "http://127.0.0.1:" + str(cls.server.server_port)

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=2)

    def setUp(self):
        self.env = patch.dict(os.environ, {
            "ALEX_ACCESS_PASSWORD": "test-admin-password",
            "GEMINI_API_KEY": "test-key",
            "GEMINI_MODEL": "gemini-test-model",
        }, clear=False)
        self.env.start()
        with servidor.CHAT_RATE_LOCK:
            servidor.CHAT_RATE_BUCKETS.clear()

    def tearDown(self):
        self.env.stop()

    def request(self, path, payload=None, headers=None):
        data = None if payload is None else json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(
            self.base + path,
            data=data,
            headers={"Content-Type": "application/json", **(headers or {})},
        )
        try:
            with urllib.request.urlopen(req, timeout=5) as response:
                return response.status, json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            return exc.code, json.loads(exc.read().decode("utf-8"))

    def test_health_is_available(self):
        status, body = self.request("/health")
        self.assertEqual(status, 200)
        self.assertEqual(body["status"], "ok")

    def test_chat_is_public_and_uses_configured_provider(self):
        with patch("servidor.remote_chat", return_value=("Resposta de teste", "gemini-test-model")) as mocked:
            status, body = self.request("/api/chat", {"message": "Olá", "provider": "auto"})
        self.assertEqual(status, 200)
        self.assertEqual(body["reply"], "Resposta de teste")
        self.assertEqual(body["provider"], "gemini")
        mocked.assert_called_once()

    def test_provider_test_requires_admin_password(self):
        with patch("servidor.remote_chat", return_value=("ALEX CORE conectado.", "gemini-test-model")):
            status, _ = self.request("/api/provider-test", {"provider": "gemini"})
            self.assertEqual(status, 401)
            status, body = self.request(
                "/api/provider-test",
                {"provider": "gemini"},
                {"X-Alex-Password": "test-admin-password"},
            )
        self.assertEqual(status, 200)
        self.assertTrue(body["ok"])

    def test_chat_rate_limit_returns_429(self):
        with patch("servidor.remote_chat", return_value=("ok", "gemini-test-model")):
            results = [self.request("/api/chat", {"message": "teste", "provider": "auto"})[0] for _ in range(13)]
        self.assertEqual(results[:12], [200] * 12)
        self.assertEqual(results[12], 429)

    def test_non_object_json_returns_400(self):
        data = b"[]"
        req = urllib.request.Request(
            self.base + "/api/chat",
            data=data,
            headers={"Content-Type": "application/json"},
        )
        try:
            urllib.request.urlopen(req, timeout=5)
            self.fail("Expected HTTP 400")
        except urllib.error.HTTPError as exc:
            self.assertEqual(exc.code, 400)


if __name__ == "__main__":
    unittest.main()
