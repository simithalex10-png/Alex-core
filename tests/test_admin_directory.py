"""Diretório administrativo: contas reais, setores vazios e portão de login."""
import json
import os
import threading
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

from argon2 import PasswordHasher

import admin_directory
import servidor


class AdminDirectoryValidationTests(unittest.TestCase):
    def test_sector_name_and_ids_are_validated_before_any_insert(self):
        with patch.object(admin_directory, "ensure_schema") as ensure_schema:
            with self.assertRaises(admin_directory.DirectoryError):
                admin_directory.create_sector("x")
            with self.assertRaises(admin_directory.DirectoryError):
                admin_directory.create_sector("")
            with self.assertRaises(admin_directory.DirectoryError):
                admin_directory.delete_sector("nao-e-uuid")
            with self.assertRaises(admin_directory.DirectoryError):
                admin_directory.add_member("nao-e-uuid", "tambem-nao")
            ensure_schema.assert_not_called()

    def test_list_helpers_do_not_invent_rows_when_database_is_missing(self):
        with patch.dict(os.environ, {"DATABASE_URL": ""}, clear=False):
            with self.assertRaises(RuntimeError):
                admin_directory.list_accounts()
            with self.assertRaises(RuntimeError):
                admin_directory.list_sectors()


class AdminDirectoryHttpTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.password_hash = PasswordHasher().hash("directory-admin-password")
        cls.env = patch.dict(os.environ, {
            "ALEX_ACCESS_PASSWORD_HASH": cls.password_hash,
            "ALEX_ACCESS_PASSWORD": "",
            "ALEX_SESSION_SIGNING_KEY": "d" * 64,
            "DATABASE_URL": "",
        }, clear=False)
        cls.env.start()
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
                raw = response.read()
                return response.status, json.loads(raw.decode("utf-8")) if raw else None
        except urllib.error.HTTPError as exc:
            raw = exc.read()
            return exc.code, json.loads(raw.decode("utf-8")) if raw else None

    def admin_headers(self):
        token = servidor.create_admin_session_token(servidor.admin_session_signing_secret())
        return {"X-Alex-Session": token}

    def test_directory_routes_keep_the_admin_login_gate(self):
        for path in ("/api/admin/users", "/api/admin/sectors"):
            status, body = self.request(path)
            self.assertEqual(status, 401, body)
            self.assertIn("Acesso protegido", body["error"])

        status, body = self.request("/api/admin/users", headers={"X-Alex-User-Session": "conta.pessoal"})
        self.assertEqual(status, 401, body)

        status, body = self.request("/api/admin/sectors", {"name": "Operações"})
        self.assertEqual(status, 401, body)

    def test_account_routes_remain_available(self):
        status, body = self.request("/api/account/me")
        self.assertEqual(status, 401, body)
        self.assertIn("Sessão da conta", body["error"])

    def test_authenticated_lists_return_real_or_empty_payloads(self):
        headers = self.admin_headers()
        with patch("admin_directory.list_accounts", return_value=[]):
            status, body = self.request("/api/admin/users", headers=headers)
        self.assertEqual(status, 200, body)
        self.assertEqual(body["users"], [])
        self.assertEqual(body["count"], 0)
        self.assertNotIn("Alex Silva", json.dumps(body, ensure_ascii=False))

        with patch("admin_directory.list_sectors", return_value=[]):
            status, body = self.request("/api/admin/sectors", headers=headers)
        self.assertEqual(status, 200, body)
        self.assertEqual(body["sectors"], [])
        self.assertEqual(body["count"], 0)

        real_user = {
            "id": "11111111-1111-1111-1111-111111111111",
            "username": "conta_real",
            "role": "user",
            "active": True,
            "created_at": "2026-12-31T00:00:00+00:00",
        }
        with patch("admin_directory.list_accounts", return_value=[real_user]):
            status, body = self.request("/api/admin/users", headers=headers)
        self.assertEqual(status, 200, body)
        self.assertEqual(body["users"][0]["username"], "conta_real")
        self.assertEqual(body["users"][0]["role"], "user")
        self.assertNotIn("password_hash", json.dumps(body))

    def test_missing_database_returns_honest_unavailable_state(self):
        headers = self.admin_headers()
        status, body = self.request("/api/admin/users", headers=headers)
        self.assertEqual(status, 503, body)
        self.assertIn("PostgreSQL", body["error"])
        status, body = self.request("/api/admin/sectors", headers=headers)
        self.assertEqual(status, 503, body)
        self.assertIn("PostgreSQL", body["error"])

    def test_create_sector_rejects_invented_or_invalid_names(self):
        headers = self.admin_headers()
        status, body = self.request("/api/admin/sectors", {"name": ""}, headers=headers)
        self.assertEqual(status, 400, body)
        self.assertTrue(body["error"])


class AdminDirectoryUiContractTests(unittest.TestCase):
    def test_admin_and_sectors_pages_use_real_directory_routes_and_empty_states(self):
        root = Path(__file__).resolve().parents[1]
        html = (root / "index.html").read_text(encoding="utf-8")
        server = (root / "servidor.py").read_text(encoding="utf-8")
        self.assertIn('data-page="sectors"', html)
        self.assertIn('id="sectors"', html)
        self.assertIn('id="adminUsersList"', html)
        self.assertIn("adminRequest('/api/admin/users')", html)
        self.assertIn("adminRequest('/api/admin/sectors')", html)
        self.assertIn("Nenhuma conta cadastrada no PostgreSQL.", html)
        self.assertIn("Nenhum setor cadastrado.", html)
        self.assertIn("if(id==='sectors'&&!adminAuth)", html)
        self.assertIn('"/api/admin/users"', server)
        self.assertIn('"/api/admin/sectors"', server)
        self.assertIn("/api/account/me", server)
        self.assertIn("function formatChatDisplay(answer,data,userText)", html)
        self.assertIn("[fonte:", html)
        self.assertNotIn("1.846", html)
        self.assertNotIn("Usuários ativos", html)
        self.assertNotIn("Alex Silva", html)


if __name__ == "__main__":
    unittest.main()
