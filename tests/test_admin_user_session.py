"""Sessão administrativa por conta, sem remover o login legado por senha."""
import json
import os
import threading
import unittest
import urllib.error
import urllib.request
import uuid
from http.server import ThreadingHTTPServer

import servidor
import user_accounts


TEST_DATABASE_URL = os.environ.get("ALEX_TEST_DATABASE_URL", "").strip()


@unittest.skipUnless(TEST_DATABASE_URL, "ALEX_TEST_DATABASE_URL não configurada")
class AdminUserSessionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from unittest.mock import patch
        cls.env = patch.dict(os.environ, {
            "DATABASE_URL": TEST_DATABASE_URL,
            "ALEX_USER_REGISTRATION_CODE": "admin-session-invite",
            "ALEX_USER_SESSION_SIGNING_KEY": "admin-session-signing-key-0123456789ab",
            "ALEX_ACCESS_PASSWORD_HASH": servidor._ADMIN_PASSWORD_HASHER.hash("test-admin-password"),
            "ALEX_SESSION_SIGNING_KEY": "ci-test-session-signing-key-0123456789",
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
            "registration_code": "admin-session-invite",
        })
        self.assertEqual(status, 201, body)
        status, body = self.request("/api/account/login", {"username": username, "password": password})
        self.assertEqual(status, 200, body)
        return username, body["token"], body["user"]

    def admin_headers(self):
        token = servidor.create_admin_session_token(servidor.admin_session_signing_secret())
        return {"X-Alex-Session": token}

    def test_legacy_password_session_still_opens_admin_directory(self):
        status, body = self.request("/api/admin/users", headers=self.admin_headers())
        self.assertEqual(status, 200, body)
        self.assertIn("users", body)

    def test_user_role_cannot_open_admin_directory(self):
        _, token, user = self.create_account("member")
        self.assertEqual(user["role"], "user")
        status, body = self.request("/api/admin/users", headers={"X-Alex-User-Session": token})
        self.assertEqual(status, 401, body)

    def test_admin_account_session_opens_admin_directory_and_keeps_own_owner(self):
        username, token, user = self.create_account("boss")
        status, body = self.request(
            "/api/admin/users/role",
            {"username": username, "role": "admin"},
            self.admin_headers(),
        )
        self.assertEqual(status, 200, body)
        self.assertEqual(body["user"]["role"], "admin")
        status, body = self.request("/api/account/login", {
            "username": username,
            "password": "correct-horse-battery",
        })
        self.assertEqual(status, 200, body)
        self.assertEqual(body["user"]["role"], "admin")
        admin_token = body["token"]
        status, body = self.request("/api/admin/users", headers={"X-Alex-User-Session": admin_token})
        self.assertEqual(status, 200, body)
        marker = "memoria da conta admin " + uuid.uuid4().hex
        status, body = self.request(
            "/api/memory",
            {"character_id": "alex-core-default", "content": marker, "category": "general"},
            {"X-Alex-User-Session": admin_token},
        )
        self.assertEqual(status, 200, body)
        status, body = self.request(
            "/api/memory?character_id=alex-core-default",
            headers=self.admin_headers(),
        )
        self.assertEqual(status, 200, body)
        contents = [item.get("content") for item in body.get("memories") or []]
        self.assertNotIn(marker, contents)
        status, body = self.request(
            "/api/memory?character_id=alex-core-default",
            headers={"X-Alex-User-Session": admin_token},
        )
        self.assertEqual(status, 200, body)
        contents = [item.get("content") for item in body.get("memories") or []]
        self.assertIn(marker, contents)

    def test_set_role_rejects_unknown_account_without_creating_one(self):
        status, body = self.request(
            "/api/admin/users/role",
            {"username": "conta_inexistente_" + uuid.uuid4().hex[:6], "role": "admin"},
            self.admin_headers(),
        )
        self.assertEqual(status, 400, body)
        self.assertIn("não encontrada", body["error"])
        with self.assertRaises(user_accounts.AccountError):
            user_accounts.set_role("ab", "admin")


if __name__ == "__main__":
    unittest.main()
