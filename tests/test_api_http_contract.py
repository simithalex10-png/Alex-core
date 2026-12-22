"""HTTP contract tests: API routes must never leak BaseHTTPRequestHandler HTML errors."""
import json
import threading
import unittest
import urllib.error
import urllib.request
import os
from unittest.mock import patch
from argon2 import PasswordHasher

import servidor


class ApiHttpContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = servidor.ThreadingHTTPServer(("127.0.0.1", 0), servidor.Handler)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.base_url = "http://127.0.0.1:%s" % cls.server.server_address[1]

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=3)

    def request(self, method, path, body=None, headers=None):
        payload = body.encode("utf-8") if isinstance(body, str) else body
        req = urllib.request.Request(
            self.base_url + path,
            data=payload,
            headers=headers or {},
            method=method,
        )
        try:
            response = urllib.request.urlopen(req, timeout=3)
        except urllib.error.HTTPError as exc:
            response = exc
        raw = response.read()
        content_type = response.headers.get("Content-Type", "")
        data = json.loads(raw.decode("utf-8")) if raw else None
        return response, raw, content_type, data

    def test_unknown_api_get_returns_json_404_with_request_id(self):
        response, raw, content_type, data = self.request("GET", "/api/route-that-does-not-exist")
        self.assertEqual(response.status, 404)
        self.assertIn("application/json", content_type)
        self.assertEqual(data["status"], 404)
        self.assertTrue(data["error"])
        self.assertTrue(response.headers.get("X-Request-ID"))

    def test_unsupported_api_method_returns_json_not_default_html(self):
        for method in ("PATCH", "OPTIONS"):
            with self.subTest(method=method):
                response, raw, content_type, data = self.request(method, "/api/route-that-does-not-exist")
                self.assertEqual(response.status, 501)
                self.assertIn("application/json", content_type)
                self.assertIsInstance(data, dict)
                self.assertEqual(data["status"], 501)
                self.assertNotIn(b"<html", raw.lower())

    def test_post_rejects_non_json_content_type_with_json_error(self):
        response, raw, content_type, data = self.request(
            "POST",
            "/api/chat",
            body='{"message":"hello"}',
            headers={"Content-Type": "text/plain"},
        )
        self.assertEqual(response.status, 415)
        self.assertIn("application/json", content_type)
        self.assertEqual(data["error"], "Esta rota aceita apenas application/json.")

    def test_post_rejects_malformed_json_with_json_error(self):
        response, raw, content_type, data = self.request(
            "POST",
            "/api/chat",
            body="{not-json",
            headers={"Content-Type": "application/json"},
        )
        self.assertEqual(response.status, 400)
        self.assertIn("application/json", content_type)
        self.assertIn("JSON", data["error"])

    def test_put_rejects_non_json_content_type_after_authentication(self):
        password_hash = PasswordHasher().hash("api-contract-test-password")
        with patch.dict(os.environ, {
            "ALEX_ACCESS_PASSWORD_HASH": password_hash,
            "ALEX_ACCESS_PASSWORD": "",
            "ALEX_SESSION_SIGNING_KEY": "api-contract-test-signing-key",
        }, clear=False):
            token = servidor.create_admin_session_token(servidor.admin_session_signing_secret())
            response, raw, content_type, data = self.request(
                "PUT",
                "/api/memory",
                body="not-json",
                headers={
                    "Content-Type": "text/plain",
                    "X-Alex-Session": token,
                },
            )
        self.assertEqual(response.status, 415)
        self.assertIn("application/json", content_type)
        self.assertEqual(data["error"], "Esta rota aceita apenas application/json.")


if __name__ == "__main__":
    unittest.main()
