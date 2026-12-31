import base64
import json
import os
import threading
import unittest
import urllib.error
import urllib.request
import uuid
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

import admin_directory
import knowledge_library
import servidor
import user_accounts

FIXTURES = Path(__file__).resolve().parent / "fixtures"
TEST_DATABASE_URL = os.environ.get("ALEX_TEST_DATABASE_URL", "").strip()


def fixture_bytes(name):
    return (FIXTURES / name).read_bytes()


class KnowledgeLibraryHttpAuthTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.env = patch.dict(os.environ, {
            "ALEX_ACCESS_PASSWORD_HASH": servidor._ADMIN_PASSWORD_HASHER.hash("test-admin-password"),
            "ALEX_SESSION_SIGNING_KEY": "ci-test-session-signing-key-0123456789",
            "GEMINI_API_KEY": "",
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
        request_headers = {"Content-Type": "application/json", **(headers or {})}
        if "X-Alex-Password" in request_headers and path.split("?", 1)[0] != "/api/status":
            request_headers.pop("X-Alex-Password")
            request_headers["X-Alex-Session"] = servidor.create_admin_session_token(servidor.admin_session_signing_secret())
        request = urllib.request.Request(
            self.base + path,
            data=data,
            headers=request_headers,
            method=method or ("POST" if payload is not None else "GET"),
        )
        try:
            with urllib.request.urlopen(request, timeout=8) as response:
                return response.status, json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            return exc.code, json.loads(exc.read().decode("utf-8"))

    def test_knowledge_routes_require_authentication(self):
        status, body = self.request("/api/knowledge")
        self.assertEqual(status, 401)
        self.assertIn("error", body)
        status, body = self.request("/api/knowledge", {
            "file_name": "sample.pdf",
            "mime_type": "application/pdf",
            "content_base64": base64.b64encode(b"%PDF-1.4").decode("ascii"),
        })
        self.assertEqual(status, 401)

    def test_authenticated_library_without_database_does_not_invent_documents(self):
        with patch.dict(os.environ, {"DATABASE_URL": ""}, clear=False):
            status, body = self.request("/api/knowledge", headers={"X-Alex-Password": "test-admin-password"})
        self.assertEqual(status, 503)
        self.assertNotIn("documents", body)
        self.assertIn("error", body)


@unittest.skipUnless(TEST_DATABASE_URL, "ALEX_TEST_DATABASE_URL não configurada")
class KnowledgeLibraryPersistenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.env = patch.dict(os.environ, {
            "DATABASE_URL": TEST_DATABASE_URL,
            "ALEX_USER_REGISTRATION_CODE": "kb-invite",
            "ALEX_USER_SESSION_SIGNING_KEY": "kb-session-signing-key-0123456789",
            "ALEX_ACCESS_PASSWORD_HASH": servidor._ADMIN_PASSWORD_HASHER.hash("test-admin-password"),
            "ALEX_SESSION_SIGNING_KEY": "ci-test-session-signing-key-0123456789",
            "GEMINI_API_KEY": "",
        }, clear=False)
        cls.env.start()
        servidor.DB_SCHEMA_READY = False
        user_accounts.ensure_schema()
        admin_directory.ensure_schema()
        knowledge_library.ensure_schema()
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

    def setUp(self):
        with servidor.CHAT_RATE_LOCK:
            servidor.CHAT_RATE_BUCKETS.clear()
        with knowledge_library._connect() as conn, conn.cursor() as cur:
            cur.execute("DELETE FROM alex_kb_conflicts")
            cur.execute("DELETE FROM alex_kb_versions")
            cur.execute("DELETE FROM alex_kb_documents")

    def request(self, path, payload=None, headers=None, method=None):
        data = None if payload is None else json.dumps(payload).encode("utf-8")
        request_headers = {"Content-Type": "application/json", **(headers or {})}
        if "X-Alex-Password" in request_headers and path.split("?", 1)[0] != "/api/status":
            request_headers.pop("X-Alex-Password")
            request_headers["X-Alex-Session"] = servidor.create_admin_session_token(servidor.admin_session_signing_secret())
        request = urllib.request.Request(
            self.base + path,
            data=data,
            headers=request_headers,
            method=method or ("POST" if payload is not None else "GET"),
        )
        try:
            with urllib.request.urlopen(request, timeout=12) as response:
                raw = response.read()
                if "application/json" in (response.headers.get("Content-Type") or ""):
                    return response.status, json.loads(raw.decode("utf-8"))
                return response.status, raw
        except urllib.error.HTTPError as exc:
            return exc.code, json.loads(exc.read().decode("utf-8"))

    def admin_headers(self):
        return {"X-Alex-Password": "test-admin-password"}

    def upload(self, file_name, mime_type, raw, extra=None, headers=None):
        payload = {
            "file_name": file_name,
            "mime_type": mime_type,
            "content_base64": base64.b64encode(raw).decode("ascii"),
        }
        if extra:
            payload.update(extra)
        return self.request("/api/knowledge", payload, headers or self.admin_headers())

    def create_account(self, prefix):
        username = prefix + uuid.uuid4().hex[:10]
        password = "correct-horse-battery"
        status, body = self.request("/api/account/register", {
            "username": username,
            "password": password,
            "registration_code": "kb-invite",
        })
        self.assertEqual(status, 201, body)
        status, body = self.request("/api/account/login", {"username": username, "password": password})
        self.assertEqual(status, 200, body)
        return body["token"], body["user"]["id"]

    def test_empty_library_returns_no_sample_documents(self):
        status, body = self.request("/api/knowledge", headers=self.admin_headers())
        self.assertEqual(status, 200, body)
        self.assertEqual(body["documents"], [])
        self.assertEqual(body["conflicts"], [])
        self.assertEqual(body["library_count"], 0)
        self.assertEqual(body["count"], 0)
        self.assertIsInstance(body["sectors"], list)

    def test_real_uploads_extract_search_version_and_detect_conflict(self):
        status, body = self.upload(
            "sample.pdf", "application/pdf", fixture_bytes("sample.pdf"),
            {"title": "Prazo operacional"},
        )
        self.assertEqual(status, 201, body)
        self.assertEqual(body["extraction_status"], "extracted")
        pdf_id = body["id"]

        status, listed = self.request("/api/knowledge?q=PDFZX91", headers=self.admin_headers())
        self.assertEqual(status, 200, listed)
        self.assertEqual(listed["library_count"], 1)
        self.assertEqual(listed["documents"][0]["id"], pdf_id)
        self.assertIn("PDFZX91", listed["documents"][0]["extracted_preview"])

        status, detail = self.request("/api/knowledge?id=" + pdf_id, headers=self.admin_headers())
        self.assertEqual(status, 200, detail)
        self.assertIn("PDFZX91", detail["document"]["extracted_text"])
        self.assertEqual(len(detail["document"]["versions"]), 1)

        status, rejected_txt = self.upload("notes.txt", "text/plain", fixture_bytes("notes.txt"), {"document_id": pdf_id})
        self.assertEqual(status, 400, rejected_txt)

        status, versioned = self.upload(
            "sample.docx",
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            fixture_bytes("sample.docx"),
            {"document_id": pdf_id},
        )
        self.assertEqual(status, 201, versioned)
        self.assertEqual(versioned["version"], 2)
        status, detail = self.request("/api/knowledge?id=" + pdf_id, headers=self.admin_headers())
        self.assertEqual(detail["document"]["current_version"], 2)
        self.assertEqual(len(detail["document"]["versions"]), 2)
        self.assertIn("DOCXZX91", detail["document"]["extracted_text"])

        first = (
            "procedimento.csv",
            "text/csv",
            "campo,valor\nprazo,10 dias\nregra,nao e permitido embarque noturno\n".encode("utf-8"),
            {"title": "Tabela prazo A"},
        )
        second = (
            "procedimento-b.csv",
            "text/csv",
            "campo,valor\nprazo,30 dias\nregra,e permitido embarque noturno\n".encode("utf-8"),
            {"title": "Tabela prazo B"},
        )
        status, uploaded_a = self.upload(*first)
        self.assertEqual(status, 201, uploaded_a)
        status, uploaded_b = self.upload(*second)
        self.assertEqual(status, 201, uploaded_b)
        status, listed = self.request("/api/knowledge?conflicts=1", headers=self.admin_headers())
        self.assertEqual(status, 200, listed)
        self.assertGreaterEqual(listed["conflict_count"], 1)
        self.assertTrue(listed["conflicts"])
        self.assertTrue(all(item["id"] in {uploaded_a["id"], uploaded_b["id"]} for item in listed["documents"]))

        status, download = self.request("/api/knowledge/download?id=" + pdf_id + "&version=1", headers=self.admin_headers())
        self.assertEqual(status, 200)
        self.assertTrue(download.startswith(b"%PDF") or b"PDF" in download[:20] or len(download) > 10)

        status, missing = self.request("/api/knowledge?q=termo-inexistente-zx", headers=self.admin_headers())
        self.assertEqual(missing["documents"], [])
        self.assertGreater(missing["library_count"], 0)

        status, rejected = self.upload("notes.txt", "text/plain", fixture_bytes("notes.txt"))
        self.assertEqual(status, 400)

    def test_office_csv_pptx_and_image_are_accepted(self):
        uploads = [
            ("sheet.csv", "text/csv", "CSVZX91"),
            ("sample.xlsx", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", "XLSXZX91"),
            ("sample.pptx", "application/vnd.openxmlformats-officedocument.presentationml.presentation", "PPTXZX91"),
            ("sample.docx", "application/vnd.openxmlformats-officedocument.wordprocessingml.document", "DOCXZX91"),
        ]
        for file_name, mime, token in uploads:
            status, body = self.upload(file_name, mime, fixture_bytes(file_name))
            self.assertEqual(status, 201, body)
            self.assertEqual(body["extraction_status"], "extracted")
            status, detail = self.request("/api/knowledge?id=" + body["id"], headers=self.admin_headers())
            self.assertIn(token, detail["document"]["extracted_text"])
        status, image = self.upload("sample.png", "image/png", fixture_bytes("sample.png"))
        self.assertEqual(status, 201, image)
        self.assertIn(image["extraction_status"], ("extracted", "ocr_unavailable", "empty", "failed"))
        status, detail = self.request("/api/knowledge?id=" + image["id"], headers=self.admin_headers())
        self.assertEqual(status, 200, detail)
        if image["extraction_status"] != "extracted":
            self.assertEqual(detail["document"]["extracted_text"], "")
            self.assertNotIn("sample.png", detail["document"]["extracted_text"])

    def test_sector_access_hides_restricted_documents_from_outsiders(self):
        token_a, user_a = self.create_account("kba")
        token_b, user_b = self.create_account("kbb")
        sector = admin_directory.create_sector("Operacoes KB " + uuid.uuid4().hex[:6], "Setor real de teste")
        admin_directory.add_member(sector["id"], user_a)
        raw = "setor,valor\nprazo,12 dias\nCODIGO,SETORZX91\n".encode("utf-8")
        status, saved = self.upload(
            "setor.csv", "text/csv", raw,
            {"title": "Documento do setor", "sector_id": sector["id"]},
        )
        self.assertEqual(status, 201, saved)

        status, listed_a = self.request("/api/knowledge?q=SETORZX91", headers={"X-Alex-User-Session": token_a})
        self.assertEqual(status, 200, listed_a)
        self.assertEqual(listed_a["documents"][0]["id"], saved["id"])

        status, listed_b = self.request("/api/knowledge?q=SETORZX91", headers={"X-Alex-User-Session": token_b})
        self.assertEqual(status, 200, listed_b)
        self.assertEqual(listed_b["documents"], [])
        self.assertEqual(listed_b["library_count"], 0)

        status, hidden = self.request("/api/knowledge?id=" + saved["id"], headers={"X-Alex-User-Session": token_b})
        self.assertEqual(status, 404, hidden)

        status, forbidden = self.upload(
            "setor.csv", "text/csv", raw,
            {"title": "Tentativa", "sector_id": sector["id"]},
            headers={"X-Alex-User-Session": token_b},
        )
        self.assertEqual(status, 403, forbidden)

        status, deleted = self.request(
            "/api/knowledge?id=" + saved["id"],
            headers={"X-Alex-User-Session": token_b},
            method="DELETE",
        )
        self.assertEqual(status, 404, deleted)

        status, listed_admin = self.request("/api/knowledge?q=SETORZX91", headers=self.admin_headers())
        self.assertEqual(listed_admin["documents"][0]["id"], saved["id"])
