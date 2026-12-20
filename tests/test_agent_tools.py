import unittest
import sys
import types
from unittest.mock import patch, Mock
from agent_tools import registry, run_tool


class AgentToolTests(unittest.TestCase):
    def test_registry_declares_scopes_and_risk(self):
        tools = registry()
        self.assertEqual({tool["name"] for tool in tools}, {
            "plan_task", "analyze_python", "draft_code_change", "generate_report", "creative_ideation", "search_memory", "search_web", "analyze_text_file", "task_history", "compare_tasks"
        })
        self.assertTrue(all(tool["permissions"] and tool["risk"] for tool in tools))

    def test_python_analysis_never_executes_source(self):
        result = run_tool("analyze_python", {"source": "x = 1\n"})
        self.assertTrue(result["valid_syntax"])
        self.assertIn("não foi executado", result["note"])

    def test_python_analysis_reports_syntax_error(self):
        result = run_tool("analyze_python", {"source": "def broken(:\n"})
        self.assertFalse(result["valid_syntax"])
        self.assertEqual(result["findings"][0]["line"], 1)

    def test_report_generation(self):
        result = run_tool("generate_report", {"title": "Auditoria", "content": "Tudo revisado."})
        self.assertIn("# Auditoria", result["report"])
        self.assertIn("Tudo revisado.", result["report"])

    @patch("servidor.remote_chat", return_value=("Três conceitos.", "gemini-test-model"))
    def test_creative_ideation_uses_gemini(self, mocked):
        result = run_tool("creative_ideation", {"brief":"Criar um conceito para o ALEX CORE."})
        self.assertEqual(result["model"], "gemini-test-model")
        self.assertIn("Três conceitos", result["concepts"])
        mocked.assert_called_once()

    @patch("servidor.remote_chat", return_value=('{"summary":"Adicionar função","files":[{"path":"helper.py","content":"def answer():\\n    return 42\\n"}],"tests":["python -m unittest"]}', "gemini-test-model"))
    def test_draft_code_change_returns_validated_unapplied_proposal(self, mocked):
        result = run_tool("draft_code_change", {
            "objective": "Criar helper",
            "repository_context": "Projeto Python"
        })
        self.assertEqual(result["model"], "gemini-test-model")
        self.assertEqual(result["files"][0]["path"], "helper.py")
        self.assertEqual(result["execution"], "not_executed")
        self.assertIn("não aplicada", result["note"])
        mocked.assert_called_once()

    def test_tool_rejects_extra_arguments(self):
        with self.assertRaises(ValueError):
            run_tool("search_web", {"query":"teste","shell":"echo unsafe"})

    def test_tool_rejects_missing_required_arguments(self):
        with self.assertRaises(ValueError):
            run_tool("generate_report", {"title":"Relatório"})

    def test_tool_rejects_wrong_argument_types(self):
        with self.assertRaises(ValueError):
            run_tool("search_web", {"query":123})

    def test_tool_enforces_declared_per_tool_input_budget(self):
        with self.assertRaisesRegex(ValueError, "300 caracteres"):
            run_tool("search_web", {"query":"x" * 301})
        with self.assertRaisesRegex(ValueError, "220 caracteres"):
            run_tool("search_memory", {"query":"x" * 120, "character_id":"y" * 101})

    def test_tool_accepts_input_at_declared_limit(self):
        from agent_tools import validate_tool_arguments
        args = {"query":"x" * 300}
        self.assertIs(validate_tool_arguments("search_web", args), args)

    @patch("urllib.request.urlopen")
    def test_web_search_uses_bounded_step_timeout(self, open_url):
        response=open_url.return_value.__enter__.return_value
        response.read.return_value=b""
        result=run_tool("search_web", {"query":"timeout test"}, timeout_seconds=10)
        self.assertEqual(open_url.call_args.kwargs["timeout"],10)
        self.assertEqual(result["count"],0)

    def test_database_timeouts_are_bounded(self):
        from agent_tools import _bounded_db_connection
        fake_psycopg=types.ModuleType("psycopg")
        fake_psycopg.connect=Mock()
        fake_rows=types.ModuleType("psycopg.rows")
        fake_rows.dict_row=object()
        with patch.dict(sys.modules,{"psycopg":fake_psycopg,"psycopg.rows":fake_rows}):
            _bounded_db_connection("postgresql://example",10)
        self.assertEqual(fake_psycopg.connect.call_args.kwargs["connect_timeout"],2)
        self.assertIn("statement_timeout=8000",fake_psycopg.connect.call_args.kwargs["options"])

    def test_unknown_tool_is_rejected(self):
        with self.assertRaises(ValueError):
            run_tool("shell", {"command": "echo unsafe"})

    def test_text_file_analysis_only_uses_supplied_text(self):
        result = run_tool("analyze_text_file", {"filename": "notes.txt", "content": "linha um\nlinha dois"})
        self.assertEqual(result["lines"], 2)
        self.assertIn("nenhum arquivo do servidor", result["note"])

    def test_empty_report_is_rejected(self):
        with self.assertRaises(ValueError):
            run_tool("generate_report", {"title": "", "content": ""})

    def test_search_memory_cannot_access_private_chat_namespaces(self):
        for namespace in ("admin_adult_chat", "admin_creator_chat"):
            with self.subTest(namespace=namespace):
                with self.assertRaisesRegex(PermissionError, "chats privados"):
                    run_tool("search_memory", {"query": "projeto", "character_id": namespace})


if __name__ == "__main__":
    unittest.main()
