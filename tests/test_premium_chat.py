"""Chat premium: histórico persistido, trecho citado, anexo e isolamento."""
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


class PremiumChatHttpTests(unittest.TestCase):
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
            "GEMINI_API_KEY": "test-key",
            "DATABASE_URL": "",
        }, clear=False)
        self.env.start()
        with servidor.CHAT_RATE_LOCK:
            servidor.CHAT_RATE_BUCKETS.clear()

    def tearDown(self):
        self.env.stop()

    def request(self, path, payload=None, headers=None, method=None):
        data = None if payload is None else json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(
            self.base + path,
            data=data,
            headers={"Content-Type": "application/json", **(headers or {})},
            method=method or ("POST" if payload is not None else "GET"),
        )
        try:
            with urllib.request.urlopen(req, timeout=5) as response:
                return response.status, json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            return exc.code, json.loads(exc.read().decode("utf-8"))

    def admin_headers(self):
        return {"X-Alex-Session": servidor.create_admin_session_token(servidor.admin_session_signing_secret())}

    def test_citation_source_requires_authentication(self):
        status, body = self.request("/api/knowledge/source?id=doc-abc")
        self.assertEqual(status, 401)
        self.assertIn("error", body)

    def test_authenticated_citation_source_returns_real_excerpt(self):
        source = {
            "id": "doc-77",
            "kind": "documento",
            "title": "POP Backup",
            "source": "runbook",
            "excerpt": "O backup verificado usa pg_dump.",
            "content": "O backup verificado usa pg_dump.",
        }
        with patch.dict(os.environ, {"DATABASE_URL": "postgresql://test"}):
            with patch("servidor.db_get_citation_source", return_value=source) as lookup:
                status, body = self.request("/api/knowledge/source?id=doc-77", headers=self.admin_headers())
        self.assertEqual(status, 200, body)
        lookup.assert_called_once_with("doc-77")
        self.assertEqual(body["source"]["excerpt"], "O backup verificado usa pg_dump.")
        self.assertNotIn("demonstração", json.dumps(body, ensure_ascii=False).lower())

    def test_missing_citation_source_does_not_invent_excerpt(self):
        with patch.dict(os.environ, {"DATABASE_URL": "postgresql://test"}):
            with patch("servidor.db_get_citation_source", return_value=None):
                status, body = self.request("/api/knowledge/source?id=doc-missing", headers=self.admin_headers())
        self.assertEqual(status, 404)
        self.assertIn("não está disponível nesta conta", body["error"])
        self.assertNotIn("source", body)

    def test_public_chat_rejects_attachment_ids(self):
        status, body = self.request("/api/chat", {
            "message": "Leia o arquivo anexado.",
            "provider": "gemini",
            "attachment_ids": ["file-1"],
        })
        self.assertEqual(status, 401)
        self.assertIn("anexar um arquivo", body["error"])

    def test_authenticated_chat_uses_extracted_attachment_text(self):
        attached = {
            "id": "file-55",
            "file_name": "pop-backup.txt",
            "extracted_text": "O backup oficial usa pg_dump e checksum.",
            "extraction_status": "extracted",
        }
        with patch.dict(os.environ, {"DATABASE_URL": "postgresql://test"}):
            with patch("servidor.db_list_memories", return_value=[]), patch(
                "servidor.search_knowledge_documents", return_value=[]
            ), patch("servidor.db_get_file_extraction", return_value=attached) as lookup, patch(
                "servidor.remote_chat",
                return_value=("Informação de documento: use pg_dump. [fonte:doc-file-55]", "gemini-test-model"),
            ) as mocked:
                status, body = self.request(
                    "/api/chat",
                    {
                        "message": "Qual o procedimento de backup?",
                        "provider": "gemini",
                        "attachment_ids": ["file-55"],
                    },
                    self.admin_headers(),
                )
        self.assertEqual(status, 200, body)
        lookup.assert_called_once_with("file-55")
        self.assertEqual(body["citations"][0]["id"], "doc-file-55")
        self.assertIn("pg_dump", body["citations"][0]["excerpt"])
        system = mocked.call_args.args[1][0]["content"]
        self.assertIn("[fonte:doc-file-55]", system)

    def test_attachment_from_another_account_is_not_found(self):
        with patch.dict(os.environ, {"DATABASE_URL": "postgresql://test"}):
            with patch("servidor.db_list_memories", return_value=[]), patch(
                "servidor.search_knowledge_documents", return_value=[]
            ), patch("servidor.db_get_file_extraction", return_value=None), patch(
                "servidor.remote_chat"
            ) as mocked:
                status, body = self.request(
                    "/api/chat",
                    {
                        "message": "Leia o anexo.",
                        "provider": "gemini",
                        "attachment_ids": ["file-alheio"],
                    },
                    self.admin_headers(),
                )
        self.assertEqual(status, 404)
        self.assertIn("não encontrado nesta conta", body["error"])
        mocked.assert_not_called()

    def test_conversation_save_keeps_real_citations_and_drops_empty_ids(self):
        captured = {}

        class FakeCursor:
            def execute(self, sql, params=None):
                captured["params"] = params
            def __enter__(self):
                return self
            def __exit__(self, *args):
                return False

        class FakeConn:
            def cursor(self):
                return FakeCursor()
            def __enter__(self):
                return self
            def __exit__(self, *args):
                return False

        with patch("servidor.ensure_db_schema"), patch("servidor.db_connect", return_value=FakeConn()):
            conversation_id = servidor.db_save_conversation({
                "id": "conv-premium",
                "character_id": "alex-core-default",
                "messages": [
                    {"role": "user", "content": "Qual o procedimento?"},
                    {
                        "role": "assistant",
                        "content": "Informação de documento. [fonte:doc-77]",
                        "citations": [
                            {"id": "doc-77", "kind": "documento", "title": "POP Backup", "excerpt": "Use pg_dump."},
                            {"id": "", "excerpt": "não deve gravar"},
                        ],
                    },
                ],
            })
        self.assertEqual(conversation_id, "conv-premium")
        saved = json.loads(captured["params"][4])
        self.assertEqual(saved[1]["citations"][0]["id"], "doc-77")
        self.assertEqual(saved[1]["citations"][0]["excerpt"], "Use pg_dump.")
        self.assertEqual(len(saved[1]["citations"]), 1)
        self.assertEqual(captured["params"][3], "Qual o procedimento?")

    def test_conversation_save_keeps_explicit_title(self):
        captured = {}

        class FakeCursor:
            def execute(self, sql, params=None):
                captured["params"] = params
            def __enter__(self):
                return self
            def __exit__(self, *args):
                return False

        class FakeConn:
            def cursor(self):
                return FakeCursor()
            def __enter__(self):
                return self
            def __exit__(self, *args):
                return False

        with patch("servidor.ensure_db_schema"), patch("servidor.db_connect", return_value=FakeConn()):
            servidor.db_save_conversation({
                "id": "conv-title",
                "title": "Backup citado",
                "messages": [{"role": "user", "content": "Qual o procedimento?"}],
            })
        self.assertEqual(captured["params"][3], "Backup citado")


class PremiumChatUiContractTests(unittest.TestCase):
    def test_chat_ui_exposes_history_sources_copy_and_attach_in_ptbr(self):
        html = (__import__("pathlib").Path(__file__).resolve().parents[1] / "index.html").read_text(encoding="utf-8")
        for marker in (
            'id="chatHistoryList"',
            'id="chatAttachButton"',
            "Anexar arquivo",
            "Copiar resposta",
            "function openChatSource",
            "adminRequest('/api/knowledge/source?id='",
            "Nenhuma conversa de demonstração é exibida.",
            "attachment_ids:chatAttachment?.id?[chatAttachment.id]:[]",
            "role==='user'?'user':'ai'",
            "[fonte:",
            "Sem fonte recuperada: não apresento procedimento oficial sem documento.",
        ):
            self.assertIn(marker, html)
        self.assertNotIn("Conversa de demonstração", html)


TEST_DATABASE_URL = os.environ.get("ALEX_TEST_DATABASE_URL", "").strip()


@unittest.skipUnless(TEST_DATABASE_URL, "ALEX_TEST_DATABASE_URL não configurada")
class PremiumChatIsolationTests(unittest.TestCase):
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

    def test_accounts_cannot_open_each_others_cited_excerpt_or_attachment(self):
        token_a = self.create_account("chata")
        token_b = self.create_account("chatb")
        secret = "trecho privado da conta A " + uuid.uuid4().hex
        import base64
        status, body = self.request(
            "/api/files",
            {
                "file_name": "privado-a.txt",
                "mime_type": "text/plain",
                "folder": "Chat",
                "content_base64": base64.b64encode(secret.encode("utf-8")).decode("ascii"),
            },
            {"X-Alex-User-Session": token_a},
        )
        self.assertEqual(status, 201, body)
        file_id = body["id"]
        citation_id = "doc-" + file_id

        status, body = self.request(
            "/api/knowledge/source?id=" + citation_id,
            headers={"X-Alex-User-Session": token_a},
        )
        self.assertEqual(status, 200, body)
        self.assertIn(secret, body["source"]["excerpt"])

        status, body = self.request(
            "/api/knowledge/source?id=" + citation_id,
            headers={"X-Alex-User-Session": token_b},
        )
        self.assertEqual(status, 404, body)
        self.assertNotIn(secret, json.dumps(body, ensure_ascii=False))

        status, body = self.request(
            "/api/chat",
            {"message": "Leia o anexo.", "provider": "gemini", "attachment_ids": [file_id]},
            {"X-Alex-User-Session": token_b},
        )
        self.assertEqual(status, 404, body)
        self.assertNotIn(secret, json.dumps(body, ensure_ascii=False))
