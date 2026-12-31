"""Isolamento de conversas e histórico entre duas contas, no nível da API."""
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


TEST_DATABASE_URL = os.environ.get("ALEX_TEST_DATABASE_URL", "").strip()


@unittest.skipUnless(TEST_DATABASE_URL, "ALEX_TEST_DATABASE_URL não configurada")
class AccountIsolationTests(unittest.TestCase):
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
        self.assertTrue(body.get("token"))
        return body["token"], body["user"]["id"]

    def test_signup_and_login_work_with_fixed_hasher(self):
        token, user_id = self.create_account("login")
        status, body = self.request("/api/account/me", headers={"X-Alex-User-Session": token})
        self.assertEqual(status, 200, body)
        self.assertEqual(body["user"]["id"], user_id)

    def test_two_accounts_cannot_read_or_delete_each_others_conversation_by_id(self):
        token_a, _ = self.create_account("alice")
        token_b, _ = self.create_account("bob")
        secret = "conversa privada da conta A " + uuid.uuid4().hex
        status, body = self.request(
            "/api/conversations",
            {
                "character_id": "alex-core-default",
                "title": "Privada A",
                "messages": [{"role": "user", "content": secret}],
            },
            {"X-Alex-User-Session": token_a},
        )
        self.assertEqual(status, 200, body)
        conversation_id = body["id"]

        status, body = self.request(
            "/api/conversations?character_id=alex-core-default",
            headers={"X-Alex-User-Session": token_a},
        )
        self.assertEqual(status, 200, body)
        self.assertIn(conversation_id, [item["id"] for item in body["conversations"]])

        status, body = self.request(
            "/api/conversations?character_id=alex-core-default",
            headers={"X-Alex-User-Session": token_b},
        )
        self.assertEqual(status, 200, body)
        self.assertNotIn(conversation_id, [item["id"] for item in body["conversations"]])
        self.assertNotIn(secret, json.dumps(body, ensure_ascii=False))

        status, body = self.request(
            "/api/conversations?id=" + conversation_id,
            headers={"X-Alex-User-Session": token_b},
        )
        self.assertEqual(status, 404, body)
        self.assertNotIn(secret, json.dumps(body, ensure_ascii=False))

        status, body = self.request(
            "/api/conversations?id=" + conversation_id,
            headers={"X-Alex-User-Session": token_b},
            method="DELETE",
        )
        self.assertEqual(status, 404, body)

        status, body = self.request(
            "/api/conversations?id=" + conversation_id,
            headers={"X-Alex-User-Session": token_a},
        )
        self.assertEqual(status, 200, body)
        self.assertEqual(body["conversation"]["messages"][0]["content"], secret)

    def test_two_accounts_cannot_read_each_others_memory_history(self):
        token_a, _ = self.create_account("mema")
        token_b, _ = self.create_account("memb")
        secret = "fato privado da conta A " + uuid.uuid4().hex
        status, body = self.request(
            "/api/memory",
            {"character_id": "alex-core-default", "content": secret, "category": "user_fact"},
            {"X-Alex-User-Session": token_a},
        )
        self.assertEqual(status, 200, body)
        memory_id = body["id"]

        status, body = self.request(
            "/api/memory",
            {
                "id": memory_id,
                "character_id": "alex-core-default",
                "content": secret + " atualizado",
                "category": "user_fact",
            },
            {"X-Alex-User-Session": token_a},
            method="PUT",
        )
        self.assertEqual(status, 200, body)

        status, body = self.request(
            "/api/memory?character_id=alex-core-default",
            headers={"X-Alex-User-Session": token_b},
        )
        self.assertEqual(status, 200, body)
        self.assertNotIn(secret, json.dumps(body, ensure_ascii=False))

        status, body = self.request(
            "/api/memory/history?character_id=alex-core-default&memory_id=" + memory_id,
            headers={"X-Alex-User-Session": token_b},
        )
        self.assertEqual(status, 200, body)
        self.assertEqual(body["history"], [])
        self.assertNotIn(secret, json.dumps(body, ensure_ascii=False))

        status, body = self.request(
            "/api/memory/history?character_id=alex-core-default&memory_id=" + memory_id,
            headers={"X-Alex-User-Session": token_a},
        )
        self.assertEqual(status, 200, body)
        self.assertTrue(body["history"])
        self.assertIn(secret, json.dumps(body, ensure_ascii=False))

        status, body = self.request(
            "/api/memory?id=" + memory_id,
            headers={"X-Alex-User-Session": token_b},
            method="DELETE",
        )
        self.assertEqual(status, 404, body)

    def test_two_accounts_cannot_read_update_or_delete_each_others_training(self):
        token_a, _ = self.create_account("traina")
        token_b, _ = self.create_account("trainb")
        secret = "trilha privada da conta A " + uuid.uuid4().hex
        status, body = self.request(
            "/api/training",
            {
                "title": secret,
                "description": "Registro real da conta A",
                "status": "in_progress",
                "progress_percent": 25,
            },
            {"X-Alex-User-Session": token_a},
        )
        self.assertEqual(status, 201, body)
        training_id = body["id"]

        status, body = self.request("/api/training", headers={"X-Alex-User-Session": token_a})
        self.assertEqual(status, 200, body)
        self.assertIn(training_id, [item["id"] for item in body["items"]])
        self.assertIn(secret, json.dumps(body, ensure_ascii=False))

        status, body = self.request("/api/training", headers={"X-Alex-User-Session": token_b})
        self.assertEqual(status, 200, body)
        self.assertEqual(body["items"], [])
        self.assertNotIn(secret, json.dumps(body, ensure_ascii=False))

        status, body = self.request(
            "/api/training",
            {
                "id": training_id,
                "title": secret + " alterado",
                "status": "completed",
                "progress_percent": 100,
            },
            {"X-Alex-User-Session": token_b},
            method="PUT",
        )
        self.assertEqual(status, 404, body)

        status, body = self.request(
            "/api/training?id=" + training_id,
            headers={"X-Alex-User-Session": token_b},
            method="DELETE",
        )
        self.assertEqual(status, 404, body)

        status, body = self.request("/api/training", headers={"X-Alex-User-Session": token_a})
        self.assertEqual(status, 200, body)
        stored = next(item for item in body["items"] if item["id"] == training_id)
        self.assertEqual(stored["title"], secret)
        self.assertEqual(stored["progress_percent"], 25)

        status, body = self.request(
            "/api/training?id=" + training_id,
            headers={"X-Alex-User-Session": token_a},
            method="DELETE",
        )
        self.assertEqual(status, 200, body)

    def test_two_accounts_cannot_read_or_delete_each_others_incidents(self):
        token_a, _ = self.create_account("inca")
        token_b, _ = self.create_account("incb")
        secret = "ocorrencia privada da conta A " + uuid.uuid4().hex
        status, body = self.request(
            "/api/incidents",
            {"title": secret, "description": "somente a conta A", "severity": "high", "status": "open"},
            {"X-Alex-User-Session": token_a},
        )
        self.assertEqual(status, 201, body)
        incident_id = body["id"]

        status, body = self.request("/api/incidents", headers={"X-Alex-User-Session": token_a})
        self.assertEqual(status, 200, body)
        self.assertIn(incident_id, [item["id"] for item in body["items"]])
        self.assertIn(secret, json.dumps(body, ensure_ascii=False))

        status, body = self.request("/api/incidents", headers={"X-Alex-User-Session": token_b})
        self.assertEqual(status, 200, body)
        self.assertNotIn(incident_id, [item["id"] for item in body["items"]])
        self.assertNotIn(secret, json.dumps(body, ensure_ascii=False))

        status, body = self.request(
            "/api/incidents",
            {"id": incident_id, "title": secret, "status": "closed", "severity": "high"},
            {"X-Alex-User-Session": token_b},
            method="PUT",
        )
        self.assertEqual(status, 404, body)

        status, body = self.request(
            "/api/incidents?id=" + incident_id,
            headers={"X-Alex-User-Session": token_b},
            method="DELETE",
        )
        self.assertEqual(status, 404, body)

        status, body = self.request("/api/incidents", headers={"X-Alex-User-Session": token_a})
        self.assertEqual(status, 200, body)
        self.assertIn(secret, json.dumps(body, ensure_ascii=False))

        status, body = self.request("/api/incidents")
        self.assertEqual(status, 401)

    def test_conversation_routes_reject_missing_or_invalid_account_session(self):
        status, _ = self.request("/api/conversations?character_id=alex-core-default")
        self.assertEqual(status, 401)
        status, body = self.request(
            "/api/conversations?id=qualquer",
            headers={"X-Alex-User-Session": "token.invalido"},
        )
        self.assertEqual(status, 401, body)


if __name__ == "__main__":
    unittest.main()
