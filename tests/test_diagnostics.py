"""Diagnóstico operacional em 10 passos, só com dados reais."""
import json
import os
import threading
import unittest
import urllib.error
import urllib.request
import uuid
from http.server import ThreadingHTTPServer
from unittest.mock import patch

import servidor


class DiagnosticsApiTests(unittest.TestCase):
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
            "ALEX_ACCESS_PASSWORD_HASH": servidor._ADMIN_PASSWORD_HASHER.hash("test-admin-password"),
            "ALEX_SESSION_SIGNING_KEY": "ci-test-session-signing-key-0123456789",
            "ALEX_ACCESS_PASSWORD": "",
            "GEMINI_API_KEY": "",
            "DATABASE_URL": "",
        }, clear=False)
        self.env.start()

    def tearDown(self):
        self.env.stop()

    def request(self, path, headers=None, method="GET"):
        req = urllib.request.Request(
            self.base + path,
            headers={"Accept": "application/json", **(headers or {})},
            method=method,
        )
        try:
            with urllib.request.urlopen(req, timeout=5) as response:
                raw = response.read()
                return response.status, json.loads(raw.decode("utf-8")) if raw else None, response.headers
        except urllib.error.HTTPError as exc:
            raw = exc.read()
            return exc.code, json.loads(raw.decode("utf-8")) if raw else None, exc.headers

    def admin_headers(self):
        token = servidor.create_admin_session_token(servidor.admin_session_signing_secret())
        return {"X-Alex-Session": token}

    def test_anonymous_diagnosis_returns_ten_steps_without_invented_private_counts(self):
        status, body, _ = self.request("/api/diagnostics")
        self.assertEqual(status, 200, body)
        self.assertEqual(body["step_count"], 10)
        self.assertEqual(len(body["steps"]), 10)
        self.assertEqual(body["session"], "anonymous")
        self.assertFalse(body["invented"])
        self.assertEqual(body["steps"][0]["status"], "ok")
        self.assertEqual(body["steps"][0]["title"], "Núcleo da aplicação")
        for step in body["steps"][1:]:
            self.assertEqual(step["status"], "auth_required")
            self.assertTrue(step["empty"])
            self.assertNotIn("count", step)
        titles = [step["title"] for step in body["steps"]]
        self.assertEqual(titles, [item[2] for item in servidor.DIAGNOSIS_STEP_TITLES])

    def test_admin_without_database_keeps_empty_states_instead_of_fake_metrics(self):
        with patch("servidor.ollama_request", side_effect=RuntimeError("offline")):
            status, body, _ = self.request("/api/diagnostics", headers=self.admin_headers())
        self.assertEqual(status, 200, body)
        self.assertEqual(body["session"], "admin")
        self.assertEqual(body["steps"][1]["status"], "ok")
        self.assertEqual(body["steps"][2]["status"], "unavailable")
        self.assertTrue(body["steps"][2]["empty"])
        self.assertNotIn("count", body["steps"][2])
        for step in body["steps"][3:9]:
            self.assertEqual(step["status"], "unavailable")
            self.assertTrue(step["empty"])
            self.assertNotIn("count", step)
        self.assertIn(body["steps"][9]["status"], {"empty", "ok"})
        self.assertNotIn("score", json.dumps(body))

    def test_invalid_account_session_is_rejected(self):
        status, body, _ = self.request(
            "/api/diagnostics",
            headers={"X-Alex-User-Session": "token-invalido"},
        )
        self.assertEqual(status, 401, body)
        self.assertIn("Sessão da conta", body["error"])

    def test_post_is_not_allowed(self):
        status, body, headers = self.request("/api/diagnostics", method="POST")
        self.assertEqual(status, 405, body)
        self.assertIn("GET", headers.get("Allow", ""))


TEST_DATABASE_URL = os.environ.get("ALEX_TEST_DATABASE_URL", "").strip()


@unittest.skipUnless(TEST_DATABASE_URL, "ALEX_TEST_DATABASE_URL não configurada")
class DiagnosticsAccountIsolationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.env = patch.dict(os.environ, {
            "DATABASE_URL": TEST_DATABASE_URL,
            "ALEX_USER_REGISTRATION_CODE": "isolation-invite",
            "ALEX_USER_SESSION_SIGNING_KEY": "isolation-session-signing-key-0123456789",
            "ALEX_ACCESS_PASSWORD_HASH": servidor._ADMIN_PASSWORD_HASHER.hash("test-admin-password"),
            "ALEX_SESSION_SIGNING_KEY": "ci-test-session-signing-key-0123456789",
            "GEMINI_API_KEY": "",
        }, clear=False)
        cls.env.start()
        servidor.DB_SCHEMA_READY = False
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), servidor.Handler)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.base = "http://127.0.0.1:" + str(cls.server.server_port)

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=2)
        cls.env.stop()

    def request(self, path, payload=None, headers=None, method=None):
        data = None if payload is None else json.dumps(payload).encode("utf-8")
        request = urllib.request.Request(
            self.base + path,
            data=data,
            headers={"Content-Type": "application/json", **(headers or {})},
            method=method or ("POST" if payload is not None else "GET"),
        )
        try:
            with urllib.request.urlopen(request, timeout=8) as response:
                return response.status, json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            return exc.code, json.loads(exc.read().decode("utf-8"))

    def create_account(self, prefix):
        username = prefix + uuid.uuid4().hex[:10]
        password = "correct-horse-battery"
        status, body = self.request("/api/account/register", {
            "username": username,
            "password": password,
            "registration_code": "isolation-invite",
        })
        self.assertEqual(status, 201, body)
        status, body = self.request("/api/account/login", {"username": username, "password": password})
        self.assertEqual(status, 200, body)
        return body["token"], username

    def test_account_diagnosis_lists_only_that_account_conversation(self):
        token_a, username_a = self.create_account("diagA")
        token_b, _ = self.create_account("diagB")
        title = "Diagnostico privado " + uuid.uuid4().hex[:8]
        status, body = self.request(
            "/api/conversations",
            {
                "character_id": "alex-core-default",
                "title": title,
                "messages": [{"role": "user", "content": title}],
            },
            {"X-Alex-User-Session": token_a},
        )
        self.assertEqual(status, 200, body)

        status, diagnosis_a = self.request("/api/diagnostics", headers={"X-Alex-User-Session": token_a})
        self.assertEqual(status, 200, diagnosis_a)
        self.assertEqual(diagnosis_a["session"], "account")
        self.assertIn(username_a, diagnosis_a["steps"][1]["summary"])
        conversation_step = diagnosis_a["steps"][3]
        labels = [item.get("label") for item in conversation_step.get("records") or []]
        self.assertIn(title, labels)
        self.assertEqual(diagnosis_a["steps"][8]["status"], "unavailable")
        self.assertEqual(diagnosis_a["steps"][9]["status"], "unavailable")

        status, diagnosis_b = self.request("/api/diagnostics", headers={"X-Alex-User-Session": token_b})
        self.assertEqual(status, 200, diagnosis_b)
        labels_b = [item.get("label") for item in diagnosis_b["steps"][3].get("records") or []]
        self.assertNotIn(title, labels_b)
        self.assertNotIn(title, json.dumps(diagnosis_b, ensure_ascii=False))


if __name__ == "__main__":
    unittest.main()
