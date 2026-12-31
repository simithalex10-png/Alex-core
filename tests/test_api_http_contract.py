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
            "ALEX_SESSION_SIGNING_KEY": "s" * 64,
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

    def _admin_headers(self):
        password_hash = PasswordHasher().hash("api-contract-test-password")
        env = patch.dict(os.environ, {
            "ALEX_ACCESS_PASSWORD_HASH": password_hash,
            "ALEX_ACCESS_PASSWORD": "",
            "ALEX_SESSION_SIGNING_KEY": "s" * 64,
            "DATABASE_URL": "",
        }, clear=False)
        env.start()
        self.addCleanup(env.stop)
        token = servidor.create_admin_session_token(servidor.admin_session_signing_secret())
        return {"X-Alex-Session": token, "Content-Type": "application/json"}

    def test_wrong_method_on_existing_api_route_returns_json_405(self):
        response, raw, content_type, data = self.request("GET", "/api/chat")
        self.assertEqual(response.status, 405)
        self.assertIn("application/json", content_type)
        self.assertEqual(data["status"], 405)
        self.assertIn("POST", response.headers.get("Allow", ""))
        self.assertNotIn(b"<html", raw.lower())

        response, raw, content_type, data = self.request("POST", "/api/status", body="{}")
        self.assertEqual(response.status, 405)
        self.assertIn("GET", response.headers.get("Allow", ""))
        self.assertEqual(data["error"], "Método HTTP não permitido para esta rota.")

    def test_patch_on_known_api_route_returns_json_405(self):
        response, raw, content_type, data = self.request("PATCH", "/api/chat")
        self.assertEqual(response.status, 405)
        self.assertIn("application/json", content_type)
        self.assertIn("POST", response.headers.get("Allow", ""))
        self.assertNotIn(b"<html", raw.lower())

    def test_memory_write_validation_and_missing_database_are_not_chat_errors(self):
        headers = self._admin_headers()
        with patch("servidor.db_save_memory", side_effect=ValueError("A memória não pode estar vazia.")):
            response, raw, content_type, data = self.request(
                "POST", "/api/memory", body='{"content":""}', headers=headers,
            )
        self.assertEqual(response.status, 400)
        self.assertIn("vazia", data["error"].lower())
        self.assertNotIn("provedor", data["error"].lower())

        with patch("servidor.db_save_memory", side_effect=RuntimeError("Banco de dados não configurado.")):
            response, raw, content_type, data = self.request(
                "POST", "/api/memory", body='{"content":"fato"}', headers=headers,
            )
        self.assertEqual(response.status, 503)
        self.assertIn("DATABASE_URL", data["error"])
        self.assertNotIn("cota", data["error"].lower())

    def test_agent_plan_rejects_empty_title_with_json_400(self):
        headers = self._admin_headers()
        response, raw, content_type, data = self.request(
            "POST",
            "/api/agents/plan",
            body='{"title":"","description":""}',
            headers=headers,
        )
        self.assertEqual(response.status, 400)
        self.assertIn("application/json", content_type)
        self.assertTrue(data["error"])
        self.assertNotIn("provedor", data["error"].lower())

    def test_delete_missing_item_includes_error_field(self):
        headers = self._admin_headers()
        with patch("servidor.db_delete_memory", return_value=False):
            response, raw, content_type, data = self.request(
                "DELETE", "/api/memory?id=missing", headers=headers,
            )
        self.assertEqual(response.status, 404)
        self.assertFalse(data["ok"])
        self.assertTrue(data["error"])

    def test_incidents_write_validation_and_missing_database_are_not_chat_errors(self):
        headers = self._admin_headers()
        with patch("servidor.db_save_incident", side_effect=ValueError("Informe o título da ocorrência.")):
            response, raw, content_type, data = self.request(
                "POST", "/api/incidents", body='{"title":""}', headers=headers,
            )
        self.assertEqual(response.status, 400)
        self.assertIn("título", data["error"].lower())
        self.assertNotIn("provedor", data["error"].lower())

        with patch("servidor.db_save_incident", side_effect=RuntimeError("Banco de dados não configurado.")):
            response, raw, content_type, data = self.request(
                "POST", "/api/incidents", body='{"title":"Falha real"}', headers=headers,
            )
        self.assertEqual(response.status, 503)
        self.assertIn("ocorrência", data["error"].lower())
        self.assertNotIn("cota", data["error"].lower())

        response, raw, content_type, data = self.request("GET", "/api/incidents")
        self.assertEqual(response.status, 401)
        self.assertTrue(data["error"])

        response, raw, content_type, data = self.request("PATCH", "/api/incidents")
        self.assertEqual(response.status, 405)
        self.assertIn("GET", response.headers.get("Allow", ""))

    def test_put_incident_failure_does_not_mention_memory(self):
        headers = self._admin_headers()
        with patch("servidor.db_update_incident", side_effect=RuntimeError("db down")):
            response, raw, content_type, data = self.request(
                "PUT",
                "/api/incidents",
                body='{"id":"i1","title":"Falha real"}',
                headers=headers,
            )
        self.assertEqual(response.status, 503)
        self.assertIn("ocorrência", data["error"].lower())
        self.assertNotIn("memória", data["error"].lower())

    def test_put_project_failure_does_not_mention_memory(self):
        headers = self._admin_headers()
        with patch("servidor.db_update_project", side_effect=RuntimeError("db down")):
            response, raw, content_type, data = self.request(
                "PUT",
                "/api/projects",
                body='{"id":"p1","name":"Projeto"}',
                headers=headers,
            )
        self.assertEqual(response.status, 503)
        self.assertIn("projeto", data["error"].lower())
        self.assertNotIn("memória", data["error"].lower())

    def test_agent_task_lookup_requires_id(self):
        headers = self._admin_headers()
        response, raw, content_type, data = self.request(
            "GET", "/api/agents/task", headers=headers,
        )
        self.assertEqual(response.status, 400)
        self.assertIn("identificador", data["error"].lower())


if __name__ == "__main__":
    unittest.main()