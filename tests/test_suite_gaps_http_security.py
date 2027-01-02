"""HTTP and static-asset security gaps not asserted by the existing suite."""
import http.client
import json
import os
import threading
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from unittest.mock import patch

import servidor


class SuiteGapsHttpSecurityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), servidor.Handler)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.host, cls.port = cls.server.server_address
        cls.base = "http://127.0.0.1:%s" % cls.port

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=2)

    def setUp(self):
        self.env = patch.dict(os.environ, {
            "ALEX_ACCESS_PASSWORD_HASH": servidor._ADMIN_PASSWORD_HASHER.hash("gap-admin-password"),
            "ALEX_SESSION_SIGNING_KEY": "gap-test-session-signing-key-0123456789",
            "ALEX_ACCESS_PASSWORD": "",
            "DATABASE_URL": "",
            "GEMINI_API_KEY": "",
        }, clear=False)
        self.env.start()
        with servidor.CHAT_RATE_LOCK:
            servidor.CHAT_RATE_BUCKETS.clear()

    def tearDown(self):
        self.env.stop()

    def request(self, method, path, payload=None, headers=None):
        data = None if payload is None else json.dumps(payload).encode("utf-8")
        request_headers = dict(headers or {})
        if data is not None and "Content-Type" not in request_headers:
            request_headers["Content-Type"] = "application/json"
        req = urllib.request.Request(self.base + path, data=data, headers=request_headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=5) as response:
                raw = response.read()
                return response.status, self._decode_body(raw, response.headers), response.headers, raw
        except urllib.error.HTTPError as exc:
            raw = exc.read()
            return exc.code, self._decode_body(raw, exc.headers), exc.headers, raw

    def _decode_body(self, raw, headers):
        if not raw:
            return None
        content_type = headers.get("Content-Type", "")
        if "json" not in content_type:
            return None
        try:
            return json.loads(raw.decode("utf-8"))
        except json.JSONDecodeError:
            return None

    def admin_headers(self):
        return {"X-Alex-Session": servidor.create_admin_session_token(servidor.admin_session_signing_secret())}

    def test_pwa_shell_assets_are_public_and_typed(self):
        status, _, headers, raw = self.request("GET", "/sw.js")
        self.assertEqual(status, 200)
        self.assertTrue(headers.get("Content-Type", "").startswith("application/javascript"))
        self.assertEqual(headers.get("Cache-Control"), "no-cache")
        self.assertEqual(headers.get("X-Content-Type-Options"), "nosniff")
        self.assertIn(b'const CACHE = "alex-core-shell-v8"', raw)

        status, _, headers, raw = self.request("GET", "/app.webmanifest")
        self.assertEqual(status, 200)
        self.assertIn("application/manifest+json", headers.get("Content-Type", ""))
        manifest = json.loads(raw.decode("utf-8"))
        self.assertEqual(manifest["name"], "ALEX CORE")
        self.assertEqual(manifest["start_url"], "/")
        self.assertEqual(manifest["display"], "standalone")

    def test_head_service_worker_returns_headers_without_body(self):
        status, _, headers, raw = self.request("HEAD", "/sw.js")
        self.assertEqual(status, 200)
        self.assertEqual(raw, b"")
        self.assertTrue(headers.get("Content-Type", "").startswith("application/javascript"))
        self.assertTrue(int(headers.get("Content-Length", "0")) > 0)

    def test_private_editor_app_and_python_sources_are_not_public(self):
        for path in (
            "/private-character-editor-app.html",
            "/servidor.py",
            "/knowledge_core.py",
            "/.env",
            "/../servidor.py",
            "/%2e%2e/servidor.py",
            "/assets/../../servidor.py",
        ):
            with self.subTest(path=path):
                status, body, _, raw = self.request("GET", path)
                self.assertEqual(status, 404, path)
                self.assertNotIn(b"ALEX_ACCESS_PASSWORD", raw)
                if body is not None:
                    self.assertIn("error", body)

    def test_chat_rejects_empty_oversized_and_non_object_bodies(self):
        connection = http.client.HTTPConnection(self.host, self.port, timeout=5)
        connection.putrequest("POST", "/api/chat")
        connection.putheader("Content-Type", "application/json")
        connection.putheader("Content-Length", "0")
        connection.endheaders()
        response = connection.getresponse()
        empty_body = json.loads(response.read().decode("utf-8"))
        connection.close()
        self.assertEqual(response.status, 400)
        self.assertIn("vazia", empty_body["error"])

        status, body, _, _ = self.request("POST", "/api/chat", payload={})
        self.assertEqual(status, 400)
        self.assertIn("error", body)

        connection = http.client.HTTPConnection(self.host, self.port, timeout=5)
        connection.putrequest("POST", "/api/chat")
        connection.putheader("Content-Type", "application/json")
        connection.putheader("Content-Length", str(servidor.MAX_UPLOAD_BODY + 1))
        connection.endheaders()
        connection.send(b"{}")
        response = connection.getresponse()
        oversized = json.loads(response.read().decode("utf-8"))
        connection.close()
        self.assertEqual(response.status, 413)
        self.assertIn("excede o limite", oversized["error"])

        connection = http.client.HTTPConnection(self.host, self.port, timeout=5)
        payload = b"[]"
        connection.request("POST", "/api/chat", body=payload, headers={
            "Content-Type": "application/json",
            "Content-Length": str(len(payload)),
        })
        response = connection.getresponse()
        array_body = json.loads(response.read().decode("utf-8"))
        connection.close()
        self.assertEqual(response.status, 400)
        self.assertIn("objeto JSON", array_body["error"])

        connection = http.client.HTTPConnection(self.host, self.port, timeout=5)
        connection.putrequest("POST", "/api/chat")
        connection.putheader("Content-Type", "application/json")
        connection.putheader("Content-Length", "abc")
        connection.endheaders()
        response = connection.getresponse()
        invalid_length = json.loads(response.read().decode("utf-8"))
        connection.close()
        self.assertEqual(response.status, 400)
        self.assertIn("tamanho inválido", invalid_length["error"])

    def test_public_search_requires_a_query(self):
        status, body, _, _ = self.request("GET", "/api/search")
        self.assertEqual(status, 400)
        self.assertIn("pesquisar", body["error"])
        status, body, _, _ = self.request("GET", "/api/search?q=")
        self.assertEqual(status, 400)

    def test_omnibrain_validation_errors_are_enforced_after_authentication(self):
        status, _, _, _ = self.request("POST", "/api/omnibrain/knowledge", {"content": "segredo"})
        self.assertEqual(status, 401)

        headers = self.admin_headers()
        status, body, _, _ = self.request("GET", "/api/omnibrain/knowledge", headers=headers)
        self.assertEqual(status, 400)
        self.assertIn("termo de pesquisa", body["error"])

        status, body, _, _ = self.request(
            "POST", "/api/omnibrain/knowledge", {"title": "Doc", "content": "   "}, headers
        )
        self.assertEqual(status, 400)
        self.assertIn("vazio", body["error"])

        status, body, _, _ = self.request("POST", "/api/omnibrain/research", {"question": ""}, headers)
        self.assertEqual(status, 400)
        self.assertIn("pesquisa", body["error"])

        status, body, _, _ = self.request("POST", "/api/omnibrain/evolution", {"goal": "  "}, headers)
        self.assertEqual(status, 400)
        self.assertIn("evolução", body["error"])

    def test_authenticated_omnibrain_models_come_from_real_model_hub(self):
        status, body, _, _ = self.request("GET", "/api/omnibrain/models", headers=self.admin_headers())
        self.assertEqual(status, 200)
        ids = [item["id"] for item in body["models"]]
        self.assertEqual(ids, [item.id for item in __import__("model_hub").PROVIDERS])
        self.assertTrue(all("configured" in item and "capabilities" in item for item in body["models"]))


if __name__ == "__main__":
    unittest.main()
