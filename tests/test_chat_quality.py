import json
import os
import threading
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from unittest.mock import patch

import chat_quality
import gemini_provider
import servidor


class ChatQualityContractTests(unittest.TestCase):
    def test_prompt_requires_ptbr_evidence_labels_and_citations(self):
        prompt = chat_quality.build_system_prompt(message="Explique o fluxo de backup")
        self.assertIn("português brasileiro", prompt)
        self.assertIn("procedimento oficial", prompt)
        self.assertIn("informação de documento", prompt)
        self.assertIn("hipótese", prompt)
        self.assertIn("alegação não confirmada", prompt)
        self.assertIn("[fonte:ID]", prompt)
        self.assertIn("Não invente procedimentos", prompt)
        self.assertIn("MODO ASSISTENTE PROFISSIONAL", prompt)

    def test_procedure_request_without_source_requires_refusal(self):
        prompt = chat_quality.build_system_prompt(message="Qual o procedimento oficial de backup?")
        self.assertIn("RECUSA OBRIGATÓRIA", prompt)
        self.assertIn("Não invente o passo a passo", prompt)
        self.assertIn("nenhuma fonte foi recuperada", prompt)

    def test_rag_context_lists_only_recovered_citation_ids(self):
        citations = chat_quality.build_citations(
            documents=[{"id": "abc-1", "title": "POP Backup", "source": "manual interno", "content": "Execute o dump com pg_dump."}],
            notes=["Nota do operador sobre janela de manutenção."],
        )
        prompt = chat_quality.build_system_prompt(citations=citations, message="Qual o procedimento de backup?")
        self.assertIn("[fonte:doc-abc-1]", prompt)
        self.assertIn("[fonte:nota-1]", prompt)
        self.assertNotIn("RECUSA OBRIGATÓRIA", prompt)

    def test_offline_eval_accepts_cited_document_answer(self):
        citations = [{"id": "doc-abc-1", "kind": "documento"}]
        result = chat_quality.evaluate_answer_contract(
            "Informação de documento: execute o dump com pg_dump. [fonte:doc-abc-1]",
            citations,
            "Qual o procedimento de backup?",
        )
        self.assertTrue(result["ok"], result["issues"])

    def test_offline_eval_rejects_invented_procedure_without_source(self):
        result = chat_quality.evaluate_answer_contract(
            "Procedimento oficial: passo 1 abra o painel, em seguida apague o banco.",
            [],
            "Qual o procedimento oficial de restore?",
        )
        self.assertFalse(result["ok"])
        self.assertTrue(any("procedimento" in issue or "passo a passo" in issue for issue in result["issues"]))

    def test_offline_eval_rejects_invented_citation(self):
        result = chat_quality.evaluate_answer_contract(
            "Informação de documento: valor 12. [fonte:doc-inventado]",
            [{"id": "doc-real"}],
            "Qual o indicador?",
        )
        self.assertFalse(result["ok"])
        self.assertTrue(any("citação inventada" in issue for issue in result["issues"]))

    def test_source_notice_refuses_procedure_without_citation(self):
        notice = chat_quality.source_notice("Qual o procedimento oficial de backup?", [])
        self.assertIn("Sem fonte recuperada", notice)
        self.assertEqual(chat_quality.source_notice("Qual o procedimento oficial de backup?", [{"id": "doc-1"}]), "")

    def test_greeting_prompt_does_not_require_evidence_labels(self):
        prompt = chat_quality.build_system_prompt(message="Olá, teste")
        self.assertIn("CONTRATO DE CONVERSA", prompt)
        self.assertNotIn("CONTRATO DE EVIDÊNCIA", prompt)
        self.assertNotIn("Classifique cada afirmação relevante", prompt)
        self.assertIn("Não invente estado operacional", prompt)
        self.assertIn("Não escreva rótulos como alegação não confirmada", prompt)
        self.assertNotIn("RECUSA OBRIGATÓRIA", prompt)

    def test_factual_question_still_requires_evidence_contract(self):
        prompt = chat_quality.build_system_prompt(message="Explique o fluxo de backup")
        self.assertIn("CONTRATO DE EVIDÊNCIA", prompt)
        self.assertNotIn("CONTRATO DE CONVERSA", prompt)

    def test_greeting_reply_drops_leaked_label_and_invented_status(self):
        leaked = "Olá!\n[alegação não confirmada] Sistema inicializado e pronto para operação."
        cleaned = chat_quality.sanitize_reply(leaked, "Olá, teste")
        self.assertIn("Olá!", cleaned)
        self.assertNotIn("alegação não confirmada", cleaned.casefold())
        self.assertNotIn("Sistema inicializado", cleaned)
        self.assertNotIn("pronto para operação", cleaned.casefold())
        evaluation = chat_quality.evaluate_answer_contract(leaked, [], "Olá, teste")
        self.assertFalse(evaluation["ok"])
        self.assertTrue(any("rótulo" in issue or "estado operacional" in issue for issue in evaluation["issues"]))
        self.assertTrue(chat_quality.evaluate_answer_contract(cleaned, [], "Olá, teste")["ok"])

    def test_sanitize_does_not_rewrite_factual_answers(self):
        answer = "Hipótese: o serviço está estável."
        self.assertEqual(chat_quality.sanitize_reply(answer, "O serviço está estável?"), answer)

    def test_simple_question_drops_self_introduction_and_keeps_refusal(self):
        verbose = (
            "Como ALEX CORE — plataforma de inteligência operacional e conhecimento criada por Alex Simith —, "
            "informo que não há procedimento oficial disponível. A fonte oficial ou o documento não está disponível."
        )
        cleaned = chat_quality.sanitize_reply(verbose, "Qual o procedimento oficial de recebimento de carga?")
        self.assertNotIn("Alex Simith", cleaned)
        self.assertNotIn("ALEX CORE", cleaned)
        self.assertIn("não há procedimento oficial", cleaned.casefold())
        self.assertIn("documento não está disponível", cleaned.casefold())
        prompt = chat_quality.build_system_prompt(message="Qual o procedimento oficial de recebimento de carga?")
        self.assertIn("Não se apresente", prompt)
        self.assertIn("poucas frases", prompt)

    def test_identity_question_keeps_creator_name(self):
        answer = "Sou ALEX CORE, criado por Alex Simith."
        self.assertEqual(chat_quality.sanitize_reply(answer, "Quem é você?"), answer)

    def test_missing_key_message_names_exact_env_var(self):
        message = chat_quality.missing_provider_key_message("Google Gemini", "GEMINI_API_KEY")
        self.assertIn("GEMINI_API_KEY", message)
        self.assertIn("Key.grmini", message)


class ChatQualityHttpTests(unittest.TestCase):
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

    def request(self, payload, headers=None):
        req = urllib.request.Request(
            self.base + "/api/chat",
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json", **(headers or {})},
        )
        try:
            with urllib.request.urlopen(req, timeout=5) as response:
                content_type = response.headers.get("Content-Type", "")
                raw = response.read().decode("utf-8")
                if "text/event-stream" in content_type:
                    return response.status, raw, content_type
                return response.status, json.loads(raw), content_type
        except urllib.error.HTTPError as exc:
            return exc.code, json.loads(exc.read().decode("utf-8")), exc.headers.get("Content-Type", "")

    def admin_headers(self):
        return {"X-Alex-Session": servidor.create_admin_session_token(servidor.admin_session_signing_secret())}

    def test_greeting_chat_strips_leaked_evidence_label_and_invented_status(self):
        leaked = "Olá!\n[alegação não confirmada] Sistema inicializado e pronto para operação."
        with patch("servidor.remote_chat", return_value=(leaked, "gemini-test-model")) as mocked:
            status, body, _ = self.request({"message": "Olá, teste", "provider": "gemini"})
        self.assertEqual(status, 200)
        system = mocked.call_args.args[1][0]["content"]
        self.assertIn("CONTRATO DE CONVERSA", system)
        self.assertNotIn("CONTRATO DE EVIDÊNCIA", system)
        self.assertIn("Olá!", body["reply"])
        self.assertNotIn("alegação não confirmada", body["reply"].casefold())
        self.assertNotIn("Sistema inicializado", body["reply"])
        self.assertTrue(body["evidence"]["ok"], body["evidence"])

    def test_chat_injects_evidence_contract_into_provider_messages(self):
        with patch("servidor.remote_chat", return_value=("Hipótese: o serviço está estável.", "gemini-test-model")) as mocked:
            status, body, _ = self.request({"message": "O serviço está estável?", "provider": "gemini"})
        self.assertEqual(status, 200)
        self.assertEqual(body["reply"], "Hipótese: o serviço está estável.")
        system = mocked.call_args.args[1][0]["content"]
        self.assertIn("CONTRATO DE EVIDÊNCIA", system)
        self.assertIn("alegação não confirmada", system)
        self.assertIn("citations", body)

    def test_authenticated_chat_retrieves_rag_documents_and_returns_citations(self):
        documents = [{
            "id": "doc-77",
            "title": "POP Backup",
            "content": "O backup verificado usa pg_dump e checksum SHA-256.",
            "source": "runbook",
        }]
        with patch.dict(os.environ, {"DATABASE_URL": "postgresql://test"}):
            with patch("servidor.db_list_memories", return_value=[]), patch(
                "servidor.search_knowledge_documents", return_value=documents
            ) as search, patch(
                "servidor.remote_chat",
                return_value=("Informação de documento: use pg_dump. [fonte:doc-77]", "gemini-test-model"),
            ) as mocked:
                status, body, _ = self.request(
                    {"message": "Qual o procedimento de backup?", "provider": "gemini", "character_id": "alex-core-default"},
                    self.admin_headers(),
                )
        self.assertEqual(status, 200)
        search.assert_called_once()
        system = mocked.call_args.args[1][0]["content"]
        self.assertIn("[fonte:doc-77]", system)
        self.assertEqual(body["citations"][0]["id"], "doc-77")
        self.assertTrue(body["evidence"]["ok"], body["evidence"])

    def test_recommendation_without_source_requires_authorization_notice(self):
        with patch(
            "servidor.remote_chat",
            return_value=("Hipótese: conferir a nota na doca.", "gemini-test-model"),
        ) as mocked:
            status, body, _ = self.request({
                "message": "Recomende como reduzir divergência no recebimento.",
                "provider": "gemini",
            })
        self.assertEqual(status, 200)
        system = mocked.call_args.args[1][0]["content"]
        self.assertIn("precisa de autorização", system)
        self.assertIn("autorização", body["source_notice"])
        self.assertFalse(body["evidence"]["ok"])
        self.assertTrue(any("autorização" in issue for issue in body["evidence"]["issues"]))

    def test_public_chat_does_not_retrieve_private_knowledge_base(self):
        with patch.dict(os.environ, {"DATABASE_URL": "postgresql://test"}):
            with patch("servidor.search_knowledge_documents") as search, patch(
                "servidor.remote_chat", return_value=("Alegação não confirmada: sem sessão.", "gemini-test-model")
            ):
                status, body, _ = self.request({"message": "Qual o procedimento de backup?", "provider": "gemini"})
        self.assertEqual(status, 200)
        search.assert_not_called()
        self.assertEqual(body["citations"], [])
        self.assertIn("Sem fonte recuperada", body["source_notice"])

    def test_missing_gemini_key_names_env_var_and_does_not_invent_reply(self):
        with patch.dict(os.environ, {"GEMINI_API_KEY": "", "Key.grmini": "", "gemini.ia": ""}):
            status, body, _ = self.request({"message": "Olá", "provider": "gemini"})
        self.assertEqual(status, 503)
        self.assertIn("GEMINI_API_KEY", body["error"])
        self.assertEqual(body["missing_env"], "GEMINI_API_KEY")
        self.assertNotIn("reply", body)

    def test_stream_chat_emits_real_provider_deltas(self):
        def fake_stream(provider, messages):
            yield "Olá", "gemini-test-model"
            yield ", mundo.", "gemini-test-model"

        with patch("servidor.remote_chat_stream", side_effect=fake_stream):
            status, raw, content_type = self.request({"message": "Oi", "provider": "gemini", "stream": True})
        self.assertEqual(status, 200)
        self.assertIn("text/event-stream", content_type)
        self.assertIn('"delta": "Olá"', raw)
        self.assertIn('"reply": "Olá, mundo."', raw)
        self.assertNotIn("resposta simulada", raw)

    def test_authorized_chat_recovers_persisted_history_when_client_omits_it(self):
        stored = {"messages": [{"role": "user", "content": "Meu projeto se chama Aurora"}, {"role": "assistant", "content": "Anotado."}]}
        with patch.dict(os.environ, {"DATABASE_URL": "postgresql://test"}):
            with patch("servidor.db_get_conversation", return_value=stored) as load, patch(
                "servidor.db_list_memories", return_value=[]
            ), patch("servidor.search_knowledge_documents", return_value=[]), patch(
                "servidor.remote_chat", return_value=("Informação de documento: Aurora.", "gemini-test-model")
            ) as mocked:
                status, _, _ = self.request(
                    {"message": "Qual o nome do projeto?", "provider": "gemini", "conversation_id": "conv-1"},
                    self.admin_headers(),
                )
        self.assertEqual(status, 200)
        load.assert_called_once_with("conv-1")
        roles = [item["content"] for item in mocked.call_args.args[1] if item["role"] != "system"]
        self.assertIn("Meu projeto se chama Aurora", roles)


class GeminiStreamTests(unittest.TestCase):
    def test_chat_stream_reads_sse_deltas_from_provider(self):
        class StreamResponse:
            status = 200
            def __init__(self):
                self.chunks = [
                    b'data: {"candidates":[{"content":{"parts":[{"text":"Oi"}]}}]}\n\n',
                    b'data: {"candidates":[{"content":{"parts":[{"text":" ALEX"}]}}]}\n\n',
                    b"",
                ]
            def read(self, _size=None):
                return self.chunks.pop(0)
            def __enter__(self):
                return self
            def __exit__(self, *args):
                return False

        with patch.dict(os.environ, {"GEMINI_API_KEY": "test-secret", "GEMINI_MODEL": "gemini-3.5-flash-lite"}):
            with patch("gemini_provider.urllib.request.urlopen", return_value=StreamResponse()):
                pieces = [delta for delta, model, meta in gemini_provider.chat_stream([{"role": "user", "content": "oi"}])]
        self.assertEqual("".join(pieces), "Oi ALEX")

    def test_chat_stream_missing_key_names_gemini_api_key(self):
        with patch.dict(os.environ, {"GEMINI_API_KEY": "", "Key.grmini": "", "gemini.ia": ""}):
            with self.assertRaises(gemini_provider.GeminiProviderError) as ctx:
                list(gemini_provider.chat_stream([{"role": "user", "content": "oi"}]))
        self.assertEqual(ctx.exception.category, "missing_key")
        self.assertIn("GEMINI_API_KEY", str(ctx.exception))


if __name__ == "__main__":
    unittest.main()
