"""Indicadores e relatórios usam somente dados reais ou estados vazios."""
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


class IndicatorsReportsApiTests(unittest.TestCase):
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
            "DATABASE_URL": "",
        }, clear=False)
        self.env.start()

    def tearDown(self):
        self.env.stop()

    def request(self, path, headers=None, method="GET"):
        req = urllib.request.Request(self.base + path, headers=headers or {}, method=method)
        try:
            with urllib.request.urlopen(req, timeout=5) as response:
                return response.status, json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            return exc.code, json.loads(exc.read().decode("utf-8"))

    def admin_headers(self):
        token = servidor.create_admin_session_token(servidor.admin_session_signing_secret())
        return {"X-Alex-Session": token, "Accept": "application/json"}

    def test_indicators_and_reports_require_authentication(self):
        for path in ("/api/indicators", "/api/reports"):
            with self.subTest(path=path):
                status, body = self.request(path)
                self.assertEqual(status, 401)
                self.assertTrue(body.get("error"))

    def test_unsupported_method_returns_json_405(self):
        status, body = self.request("/api/indicators", method="POST")
        self.assertEqual(status, 405)
        self.assertEqual(body.get("status"), 405)

    def test_missing_database_returns_unavailable_metrics_instead_of_fake_numbers(self):
        status, body = self.request("/api/indicators", headers=self.admin_headers())
        self.assertEqual(status, 200, body)
        self.assertFalse(body["database"])
        self.assertEqual(body["scope"], "admin")
        for key in servidor.WORKSPACE_METRIC_KEYS + servidor.ADMIN_METRIC_KEYS:
            metric = body["metrics"][key]
            self.assertFalse(metric["available"], key)
            self.assertIsNone(metric["value"], key)
        self.assertNotIn("1846", json.dumps(body))
        self.assertNotIn("2.4M", json.dumps(body))

        status, body = self.request("/api/reports", headers=self.admin_headers())
        self.assertEqual(status, 200, body)
        self.assertFalse(body["database"])
        self.assertTrue(body["reports"])
        for report in body["reports"]:
            for row in report.get("rows") or []:
                self.assertFalse(row["available"])
                self.assertIsNone(row["value"])

    def test_admin_indicators_return_mocked_real_counts(self):
        snapshot = {
            "database": True,
            "metrics": {
                "conversations": servidor._metric(4, "alex_conversations", "Conversas persistidas desta conta"),
                "memories": servidor._metric(2, "alex_memories", "Memórias ativas desta conta"),
                "projects": servidor._metric(3, "alex_projects", "Projetos persistidos desta conta"),
                "files": servidor._metric(1, "alex_files", "Arquivos persistidos desta conta"),
                "file_bytes": servidor._metric(2048, "alex_files", "Bytes armazenados desta conta", unit="bytes"),
                "agenda": servidor._metric(5, "alex_agenda_items", "Itens de agenda desta conta"),
                "knowledge_documents": servidor._metric(0, "alex_knowledge_documents", "Documentos de conhecimento desta conta"),
                "characters": servidor._metric(1, "alex_characters", "Personagens persistidos desta conta"),
            },
            "breakdowns": {"projects": {"active": 2, "paused": 1}, "agenda": {"scheduled": 5}, "memories": {"general": 2}},
            "recent": {"conversations": [], "projects": [], "agenda": [], "files": []},
        }
        admin_metrics = {
            "agent_tasks": servidor._metric(7, "alex_agent_tasks", "Tarefas"),
            "active_workers": servidor._metric(1, "alex_agent_worker_heartbeats", "Workers"),
            "ai_tokens": servidor._metric(120, "alex_provider_telemetry", "Tokens"),
            "ai_calls": servidor._metric(3, "alex_provider_telemetry", "Chamadas"),
        }
        with patch("servidor.db_collect_workspace_snapshot", return_value=snapshot), patch(
            "servidor.collect_admin_operational_metrics", return_value=admin_metrics
        ):
            status, body = self.request("/api/indicators", headers=self.admin_headers())
        self.assertEqual(status, 200, body)
        self.assertTrue(body["database"])
        self.assertEqual(body["metrics"]["conversations"]["value"], 4)
        self.assertEqual(body["metrics"]["knowledge_documents"]["value"], 0)
        self.assertEqual(body["metrics"]["ai_tokens"]["value"], 120)
        self.assertEqual(body["breakdowns"]["projects"]["active"], 2)

        with patch("servidor.db_collect_workspace_snapshot", return_value=snapshot), patch(
            "servidor.collect_admin_operational_metrics", return_value=admin_metrics
        ):
            status, body = self.request("/api/reports", headers=self.admin_headers())
        self.assertEqual(status, 200, body)
        summary = next(item for item in body["reports"] if item["id"] == "workspace-summary")
        conversations = next(row for row in summary["rows"] if row["key"] == "conversations")
        self.assertEqual(conversations["value"], 4)
        operations = next(item for item in body["reports"] if item["id"] == "operations")
        self.assertTrue(operations["available"])


class IndicatorsAccountScopeTests(unittest.TestCase):
    def test_user_session_does_not_receive_admin_operational_metrics(self):
        snapshot = {
            "database": True,
            "metrics": {key: servidor._metric(1, "postgresql", "ok") for key in servidor.WORKSPACE_METRIC_KEYS},
            "breakdowns": {"projects": {}, "agenda": {}, "memories": {}},
            "recent": {"conversations": [], "projects": [], "agenda": [], "files": []},
        }
        with patch.dict(os.environ, {
            "ALEX_ACCESS_PASSWORD_HASH": servidor._ADMIN_PASSWORD_HASHER.hash("test-admin-password"),
            "ALEX_SESSION_SIGNING_KEY": "ci-test-session-signing-key-0123456789",
        }, clear=False), patch("servidor.user_accounts.authenticate", return_value={"id": "user-123"}), patch(
            "servidor.db_collect_workspace_snapshot", return_value=snapshot
        ) as collect, patch("servidor.collect_admin_operational_metrics") as admin_metrics:
            payload = None
            server = ThreadingHTTPServer(("127.0.0.1", 0), servidor.Handler)
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                req = urllib.request.Request(
                    "http://127.0.0.1:%s/api/indicators" % server.server_address[1],
                    headers={"X-Alex-User-Session": "user-token", "Accept": "application/json"},
                )
                with urllib.request.urlopen(req, timeout=5) as response:
                    payload = json.loads(response.read().decode("utf-8"))
                    self.assertEqual(response.status, 200)
            finally:
                server.shutdown()
                server.server_close()
                thread.join(timeout=2)
        collect.assert_called()
        admin_metrics.assert_not_called()
        self.assertEqual(payload["scope"], "account")
        self.assertEqual(payload["metrics"]["conversations"]["value"], 1)
        self.assertFalse(payload["metrics"]["ai_tokens"]["available"])
        self.assertIsNone(payload["metrics"]["ai_tokens"]["value"])
        self.assertFalse(payload["metrics"]["agent_tasks"]["available"])


@unittest.skipUnless(TEST_DATABASE_URL, "ALEX_TEST_DATABASE_URL não configurada")
class IndicatorsIsolationTests(unittest.TestCase):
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
        return body["token"]

    def test_account_indicators_count_only_own_conversations(self):
        token_a = self.create_account("inda")
        token_b = self.create_account("indb")
        status, body = self.request(
            "/api/conversations",
            {
                "character_id": "alex-core-default",
                "title": "Indicador A",
                "messages": [{"role": "user", "content": "somente conta A"}],
            },
            {"X-Alex-User-Session": token_a},
        )
        self.assertEqual(status, 200, body)

        status, body = self.request("/api/indicators", headers={"X-Alex-User-Session": token_a})
        self.assertEqual(status, 200, body)
        self.assertEqual(body["scope"], "account")
        self.assertGreaterEqual(body["metrics"]["conversations"]["value"], 1)
        self.assertFalse(body["metrics"]["ai_tokens"]["available"])

        status, other = self.request("/api/indicators", headers={"X-Alex-User-Session": token_b})
        self.assertEqual(status, 200, other)
        self.assertEqual(other["metrics"]["conversations"]["value"], 0)

        status, reports = self.request("/api/reports", headers={"X-Alex-User-Session": token_b})
        self.assertEqual(status, 200, reports)
        summary = next(item for item in reports["reports"] if item["id"] == "workspace-summary")
        conversations = next(row for row in summary["rows"] if row["key"] == "conversations")
        self.assertEqual(conversations["value"], 0)
