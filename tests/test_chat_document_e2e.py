"""Ponta a ponta: conta autenticada envia documento e o chat cita a fonte recuperada.

O provedor é mock. O CI não chama modelo real. O documento é fixture local.
"""
import base64
import json
import os
import re
import threading
import unittest
import urllib.error
import urllib.request
import uuid
from http.server import ThreadingHTTPServer
from unittest.mock import patch

import servidor


TEST_DATABASE_URL = os.environ.get("ALEX_TEST_DATABASE_URL", "").strip()
FIXTURE_TEXT = (
    "Fixture de avaliação de recebimento: conferir nota fiscal, lacre e quantidade "
    "antes de liberar a doca. Não liberar carga com lacre violado."
)
CITATION_IN_PROMPT = re.compile(r"\[fonte:(doc-[A-Za-z0-9._:-]+)\]")


@unittest.skipUnless(TEST_DATABASE_URL, "ALEX_TEST_DATABASE_URL não configurada")
class ChatDocumentE2ETests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.env = patch.dict(os.environ, {
            "DATABASE_URL": TEST_DATABASE_URL,
            "ALEX_USER_REGISTRATION_CODE": "document-e2e-invite",
            "ALEX_USER_SESSION_SIGNING_KEY": "document-e2e-session-signing-key-012345",
            "ALEX_ACCESS_PASSWORD_HASH": servidor._ADMIN_PASSWORD_HASHER.hash("test-admin-password"),
            "ALEX_SESSION_SIGNING_KEY": "ci-test-session-signing-key-0123456789",
            "GEMINI_API_KEY": "test-key",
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

    def setUp(self):
        with servidor.CHAT_RATE_LOCK:
            servidor.CHAT_RATE_BUCKETS.clear()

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
            "registration_code": "document-e2e-invite",
        })
        self.assertEqual(status, 201, body)
        status, body = self.request("/api/account/login", {"username": username, "password": password})
        self.assertEqual(status, 200, body)
        return body["token"]

    def upload_fixture(self, token, name):
        encoded = base64.b64encode(FIXTURE_TEXT.encode("utf-8")).decode("ascii")
        status, body = self.request(
            "/api/files",
            {
                "file_name": name,
                "mime_type": "text/plain",
                "folder": "Avaliacao",
                "content_base64": encoded,
            },
            {"X-Alex-User-Session": token},
        )
        self.assertEqual(status, 201, body)
        return body["id"]

    def chat(self, token, message, reply):
        with patch("servidor.remote_chat", return_value=(reply, "gemini-test-model")) as mocked:
            status, body = self.request(
                "/api/chat",
                {"message": message, "provider": "gemini"},
                {"X-Alex-User-Session": token} if token else None,
            )
        return status, body, mocked

    def test_authenticated_upload_is_retrieved_and_cited(self):
        token = self.create_account("docs")
        self.upload_fixture(token, "pop-recebimento-" + uuid.uuid4().hex[:8] + ".txt")
        question = "Qual o procedimento oficial de recebimento de carga?"

        def reply_from_prompt(provider, messages):
            system = messages[0]["content"]
            found = CITATION_IN_PROMPT.findall(system)
            self.assertTrue(found, system)
            self.assertIn("lacre violado", system)
            self.assertIn("procedimento oficial", system.casefold())
            return (
                "Procedimento oficial: conferir nota, lacre e quantidade. [fonte:" + found[0] + "]",
                "gemini-test-model",
            )

        with patch("servidor.remote_chat", side_effect=reply_from_prompt):
            status, body = self.request(
                "/api/chat",
                {"message": question, "provider": "gemini"},
                {"X-Alex-User-Session": token},
            )
        self.assertEqual(status, 200, body)
        self.assertTrue(body["citations"], body)
        cited = body["citations"][0]["id"]
        self.assertTrue(cited.startswith("doc-"), cited)
        self.assertIn("[fonte:" + cited + "]", body["reply"])
        self.assertIn("procedimento oficial", body["reply"].casefold())
        self.assertTrue(body["evidence"]["ok"], body["evidence"])

    def test_document_answer_requires_document_label_and_real_citation(self):
        token = self.create_account("label")
        self.upload_fixture(token, "nota-recebimento-" + uuid.uuid4().hex[:8] + ".txt")
        question = "O que o documento diz sobre lacre violado no recebimento?"
        status, body, mocked = self.chat(token, question, "placeholder")
        self.assertEqual(status, 200, body)
        system = mocked.call_args.args[1][0]["content"]
        cited = CITATION_IN_PROMPT.findall(system)
        self.assertTrue(cited, system)
        good = "Informação de documento: não liberar carga com lacre violado. [fonte:" + cited[0] + "]"
        status, body, _ = self.chat(token, question, good)
        self.assertEqual(status, 200, body)
        self.assertTrue(body["evidence"]["ok"], body["evidence"])
        bad = "Informação de documento: liberar a carga. [fonte:doc-inventado]"
        status, body, _ = self.chat(token, question, bad)
        self.assertEqual(status, 200, body)
        self.assertFalse(body["evidence"]["ok"], body["evidence"])
        self.assertTrue(any("citação inventada" in issue for issue in body["evidence"]["issues"]))

    def test_missing_document_refuses_invented_procedure(self):
        token = self.create_account("vazio")
        question = "Qual o procedimento oficial de packing?"
        refusal = (
            "Alegação não confirmada: não há procedimento oficial disponível. "
            "A fonte oficial ou o documento não está disponível."
        )
        status, body, mocked = self.chat(token, question, refusal)
        self.assertEqual(status, 200, body)
        self.assertEqual(body["citations"], [])
        system = mocked.call_args.args[1][0]["content"]
        self.assertIn("não há procedimento oficial", system)
        self.assertTrue(body["evidence"]["ok"], body["evidence"])
        invented = "Procedimento oficial: passo 1, embale o pedido e feche a caixa."
        status, body, _ = self.chat(token, question, invented)
        self.assertFalse(body["evidence"]["ok"], body["evidence"])

    def test_hypothesis_and_recommendation_keep_their_limits(self):
        token = self.create_account("limite")
        hypothesis = "Hipótese: a fila da doca pode estar lenta por falta de conferente."
        status, body, _ = self.chat(token, "A fila da doca está lenta?", hypothesis)
        self.assertEqual(status, 200, body)
        self.assertIn("hipótese", body["reply"].casefold())
        self.assertTrue(body["evidence"]["ok"], body["evidence"])
        recommendation = (
            "Recomendação: conferir a nota antes de liberar a doca. "
            "Qualquer mudança operacional precisa de autorização."
        )
        status, body, mocked = self.chat(
            token,
            "Recomende como reduzir divergência no recebimento.",
            recommendation,
        )
        self.assertEqual(status, 200, body)
        self.assertIn("precisa de autorização", mocked.call_args.args[1][0]["content"])
        self.assertTrue(body["evidence"]["ok"], body["evidence"])
        status, body, _ = self.chat(
            token,
            "Recomende como reduzir divergência no recebimento.",
            "Hipótese: mude a conferência da doca agora.",
        )
        self.assertFalse(body["evidence"]["ok"], body["evidence"])
        self.assertTrue(any("autorização" in issue for issue in body["evidence"]["issues"]))

    def test_other_account_does_not_receive_the_uploaded_document(self):
        owner = self.create_account("dona")
        other = self.create_account("outra")
        self.upload_fixture(owner, "segredo-recebimento-" + uuid.uuid4().hex[:8] + ".txt")
        question = "Qual o procedimento oficial de recebimento de carga?"
        refusal = (
            "Alegação não confirmada: não há procedimento oficial disponível. "
            "A fonte oficial ou o documento não está disponível."
        )
        status, body, mocked = self.chat(other, question, refusal)
        self.assertEqual(status, 200, body)
        self.assertEqual(body["citations"], [])
        self.assertNotIn("lacre violado", mocked.call_args.args[1][0]["content"])
        status, body, mocked = self.chat(None, question, refusal)
        self.assertEqual(status, 200, body)
        self.assertEqual(body["citations"], [])
        self.assertNotIn("lacre violado", mocked.call_args.args[1][0]["content"])


if __name__ == "__main__":
    unittest.main()
