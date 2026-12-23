import unittest
import sys
import types
from unittest.mock import patch, Mock
from agent_tools import registry, run_tool


class AgentToolTests(unittest.TestCase):
    def test_registry_declares_scopes_and_risk(self):
        tools = registry()
        self.assertEqual({tool["name"] for tool in tools}, {
            "plan_task", "analyze_python", "draft_code_change", "generate_report", "creative_ideation", "search_memory", "search_web", "analyze_text_file", "task_history", "compare_tasks", "github_list_files", "github_read_file", "github_search_file", "github_create_branch", "github_commit_file", "github_create_file", "github_replace_text", "github_open_pull_request", "github_check_ci", "github_ci_details"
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


    def test_github_path_blocks_traversal_and_secret_files(self):
        from agent_tools import _github_safe_path
        for path in ("../servidor.py", "/etc/passwd", ".env", "config/service-account.json", "keys/private.pem", ".env/notes.txt", "secrets/notes.txt"):
            with self.subTest(path=path):
                with self.assertRaises((ValueError, PermissionError)):
                    _github_safe_path(path)

    def test_github_repository_is_fixed_to_authorized_project(self):
        from agent_tools import _github_repo
        with patch.dict("os.environ", {"ALEX_AUTOPILOT_GITHUB_REPO": "someone/other-repo"}):
            with self.assertRaises(PermissionError):
                _github_repo()

    @patch("agent_tools._github_api")
    def test_github_read_file_returns_sha_and_rejects_secret_material(self, api):
        import base64
        api.return_value = {"type": "file", "size": 10, "sha": "a" * 40,
            "content": base64.b64encode("conteúdo seguro".encode()).decode()}
        from agent_tools import github_read_file, _contains_secret_material
        self.assertFalse(_contains_secret_material('token = os.environ.get("ALEX_AUTOPILOT_GITHUB_TOKEN", "").strip()'))
        self.assertTrue(_contains_secret_material('OPENAI_API_KEY="sk-proj-123456789012345678901234567890"'))
        result = github_read_file("README.md")
        self.assertEqual(result["file_sha"], "a" * 40)
        api.return_value["content"] = base64.b64encode(b"ALEX_ACCESS_PASSWORD=super-secret-value-123").decode()
        with self.assertRaises(PermissionError):
            github_read_file("README.md")
        self.assertEqual(result["content"], "conteúdo seguro")
        api.return_value["content"] = base64.b64encode(b"password=super-secret-value-123").decode()
        with self.assertRaises(PermissionError):
            github_read_file("README.md")

    @patch("agent_tools._github_api")
    def test_github_search_file_returns_bounded_context_and_sha(self, api):
        import base64
        from agent_tools import github_search_file
        content = "alpha\\nneedle target\\nomega\\n"
        api.return_value = {
            "type": "file", "size": len(content.encode()), "sha": "a" * 40,
            "content": base64.b64encode(content.encode()).decode(),
        }
        result = github_search_file("index.html", "needle", context_lines=1)
        self.assertEqual(result["file_sha"], "a" * 40)
        self.assertEqual(result["matching_lines"], 1)
        self.assertEqual(result["matches"][0]["line"], 2)
        self.assertIn("1: alpha", result["matches"][0]["snippet"])
        self.assertIn("2: needle target", result["matches"][0]["snippet"])
        self.assertIn("3: omega", result["matches"][0]["snippet"])

    @patch("agent_tools._github_api")
    def test_github_search_file_rejects_secret_material(self, api):
        import base64
        from agent_tools import github_search_file
        content = "password=super-secret-value-123"
        api.return_value = {"type": "file", "size": len(content),
            "sha": "a" * 40, "content": base64.b64encode(content.encode()).decode()}
        with self.assertRaises(PermissionError):
            github_search_file("servidor.py", "password")

    @patch("agent_tools._github_write_request")
    def test_github_create_file_only_creates_new_files_in_autopilot_branch(self, request):
        from agent_tools import github_create_file
        request.side_effect = [
            None,
            ValueError("Branch ou arquivo de referência não encontrado no GitHub."),
            {"commit": {"sha": "c" * 40}, "content": {"sha": "d" * 40}},
        ]
        with patch.dict("os.environ", {"ALEX_AUTOPILOT_GITHUB_TOKEN": "test-token"}):
            result = github_create_file("tests/test_new_feature.py", "autopilot/repair-3d",
                                        "def test_new_feature():\\n    assert True\\n",
                                        "Add focused test")
        self.assertTrue(result["created"])
        self.assertFalse(result["production_changed"])
        self.assertEqual(request.call_args_list[-1].args[0], "PUT")
        self.assertNotIn("sha", request.call_args_list[-1].args[2])

    @patch("agent_tools._github_write_request")
    def test_github_create_file_refuses_to_overwrite_existing_file(self, request):
        from agent_tools import github_create_file
        request.side_effect = [None, {"sha": "b" * 40, "type": "file"}]
        with patch.dict("os.environ", {"ALEX_AUTOPILOT_GITHUB_TOKEN": "test-token"}):
            with self.assertRaises(FileExistsError):
                github_create_file("tests/test_existing.py", "autopilot/repair-3d",
                                   "def test_existing(): pass", "Create test")
        self.assertEqual(request.call_count, 2)

    @patch("agent_tools._github_write_request")
    def test_github_replace_text_requires_unique_match_and_expected_sha(self, request):
        import base64
        from agent_tools import github_replace_text
        original = "alpha\\nold snippet\\nomega\\n"
        current = {"sha": "b" * 40, "size": len(original.encode()),
                   "content": base64.b64encode(original.encode()).decode()}
        request.side_effect = [
            None, current,
            {"commit": {"sha": "c" * 40}, "content": {"sha": "d" * 40}},
        ]
        with patch.dict("os.environ", {"ALEX_AUTOPILOT_GITHUB_TOKEN": "test-token"}):
            result = github_replace_text("servidor.py", "autopilot/repair-3d",
                "old snippet", "new snippet", "Patch source", "b" * 40)
        payload = request.call_args_list[-1].args[2]
        updated = base64.b64decode(payload["content"]).decode()
        self.assertIn("new snippet", updated)
        self.assertNotIn("old snippet", updated)
        self.assertEqual(result["replacement_count"], 1)
        self.assertFalse(result["production_changed"])

    @patch("agent_tools._github_write_request")
    def test_github_replace_text_rejects_stale_sha_and_duplicate_matches(self, request):
        import base64
        from agent_tools import github_replace_text
        content = "old snippet\\nold snippet\\n"
        current = {"sha": "b" * 40, "size": len(content.encode()),
                   "content": base64.b64encode(content.encode()).decode()}
        request.side_effect = [None, current]
        with patch.dict("os.environ", {"ALEX_AUTOPILOT_GITHUB_TOKEN": "test-token"}):
            with self.assertRaisesRegex(ValueError, "Conflito otimista"):
                github_replace_text("servidor.py", "autopilot/repair-3d",
                    "old snippet", "new snippet", "Patch source", "c" * 40)
            request.reset_mock()
            request.side_effect = [None, current]
            with self.assertRaisesRegex(ValueError, "exatamente uma vez"):
                github_replace_text("servidor.py", "autopilot/repair-3d",
                    "old snippet", "new snippet", "Patch source", "b" * 40)
        self.assertEqual(request.call_count, 2)

    def test_github_search_context_lines_are_bounded(self):
        with self.assertRaises(ValueError):
            run_tool("github_search_file", {"path": "index.html", "query": "needle", "context_lines": 9})

    def test_github_branch_writes_require_isolated_autopilot_prefix(self):
        from agent_tools import _github_autopilot_branch
        for branch in ("main", "master", "feature/test", "autopilot/../main"):
            with self.subTest(branch=branch):
                with self.assertRaises(PermissionError):
                    _github_autopilot_branch(branch)
        self.assertEqual(_github_autopilot_branch("autopilot/repair-3d"), "autopilot/repair-3d")
        from agent_tools import _github_write_path
        self.assertEqual(_github_write_path("docs/AUTOPILOT_GITHUB.md"), "docs/AUTOPILOT_GITHUB.md")
        self.assertEqual(_github_write_path("servidor.py"), "servidor.py")
        self.assertEqual(_github_write_path("index.html"), "index.html")
        self.assertEqual(_github_write_path("static/app.js"), "static/app.js")
        for blocked in ("render.yaml", "requirements.txt", ".github/workflows/validate.yml",
                        "scripts/backup_postgres.sh", "migrations/001_init.sql", ".env"):
            with self.subTest(blocked=blocked):
                with self.assertRaises(PermissionError):
                    _github_write_path(blocked)

    @patch("agent_tools._github_write_request")
    def test_github_branch_creation_is_idempotent(self, request):
        from agent_tools import github_create_branch
        request.return_value = {"object": {"sha": "a" * 40}}
        with patch.dict("os.environ", {"ALEX_AUTOPILOT_GITHUB_TOKEN": "test-token"}):
            result = github_create_branch("autopilot/repair-3d")
        self.assertFalse(result["created"])
        self.assertEqual(result["base_sha"], "a" * 40)
        request.assert_called_once()

    @patch("agent_tools._github_write_request")
    def test_github_commit_requires_current_expected_sha_and_blocks_secrets(self, request):
        from agent_tools import github_commit_file
        request.side_effect = [None, {"sha": "b" * 40}]
        with patch.dict("os.environ", {"ALEX_AUTOPILOT_GITHUB_TOKEN": "test-token"}):
            with self.assertRaisesRegex(ValueError, "Conflito otimista"):
                github_commit_file("agent_tools.py", "autopilot/repair-3d", "safe content", "Update", "c" * 40)
            request.reset_mock()
            with self.assertRaises(PermissionError):
                github_commit_file("agent_tools.py", "autopilot/repair-3d", "password=super-secret-value-123", "Update", "b" * 40)
        self.assertEqual(request.call_count, 0)

    @patch("agent_tools._github_write_request")
    def test_github_branch_creation_uses_main_and_never_writes_to_it(self, request):
        from agent_tools import github_create_branch
        request.side_effect = [ValueError("not found"), {"object": {"sha": "a" * 40}},
                              {"ref": "refs/heads/autopilot/repair-3d"}]
        with patch.dict("os.environ", {"ALEX_AUTOPILOT_GITHUB_TOKEN": "test-token"}):
            result = github_create_branch("autopilot/repair-3d")
        self.assertTrue(result["created"])
        self.assertFalse(result["production_changed"])
        self.assertEqual(request.call_args_list[-1].args[0], "POST")
        self.assertEqual(request.call_args_list[-1].args[2]["ref"], "refs/heads/autopilot/repair-3d")

    @patch("agent_tools._github_write_request")
    def test_github_commit_updates_only_the_expected_sha(self, request):
        from agent_tools import github_commit_file
        request.side_effect = [None, {"sha": "b" * 40},
            {"commit": {"sha": "c" * 40}, "content": {"sha": "d" * 40}}]
        with patch.dict("os.environ", {"ALEX_AUTOPILOT_GITHUB_TOKEN": "test-token"}):
            result = github_commit_file("agent_tools.py", "autopilot/repair-3d",
                "print('safe')", "Fix safe issue", "b" * 40)
        self.assertEqual(result["commit_sha"], "c" * 40)
        self.assertFalse(result["production_changed"])
        self.assertEqual(request.call_args_list[-1].args[0], "PUT")
        self.assertEqual(request.call_args_list[-1].args[2]["sha"], "b" * 40)
    @patch("agent_tools._github_write_request")
    def test_github_pull_request_is_draft_and_idempotent(self, request):
        from agent_tools import github_open_pull_request
        request.side_effect = [None, [], {"number": 74, "html_url": "https://github.com/example/repo/pull/74", "draft": True}]
        with patch.dict("os.environ", {"ALEX_AUTOPILOT_GITHUB_TOKEN": "test-token"}):
            result = github_open_pull_request("autopilot/repair-3d", "Fix editor", "Validated changes")
        self.assertTrue(result["draft"])
        self.assertTrue(result["created"])
        self.assertEqual(request.call_args_list[-1].args[0], "POST")
        self.assertTrue(request.call_args_list[-1].args[2]["draft"])

    @patch("agent_tools.urllib.request.urlopen")
    def test_github_ci_uses_latest_attempt_per_workflow(self, open_url):
        import json
        from agent_tools import github_check_ci
        payload = {"workflow_runs": [
            {"id": 10, "workflow_id": 2, "name": "Validate", "status": "completed",
             "conclusion": "failure", "updated_at": "2026-01-01T00:00:00Z", "created_at": "2026-01-01T00:00:00Z"},
            {"id": 11, "workflow_id": 2, "name": "Validate", "status": "completed",
             "conclusion": "success", "updated_at": "2026-01-02T00:00:00Z", "created_at": "2026-01-02T00:00:00Z"},
        ]}
        open_url.return_value.__enter__.return_value.read.return_value = json.dumps(payload).encode()
        result = github_check_ci(commit_sha="a" * 40)
        self.assertEqual(result["overall"], "success")
        self.assertEqual(result["latest_workflow_runs"][0]["id"], 11)
        self.assertTrue(result["read_only"])
    def test_readonly_github_calls_use_optional_server_token_without_exposing_it(self):
        from agent_tools import _github_read_headers
        with patch.dict("os.environ", {"ALEX_AUTOPILOT_GITHUB_TOKEN": "test-token-value"}):
            headers = _github_read_headers()
        self.assertEqual(headers["Authorization"], "Bearer test-token-value")
        with patch.dict("os.environ", {"ALEX_AUTOPILOT_GITHUB_TOKEN": ""}):
            headers = _github_read_headers()
        self.assertNotIn("Authorization", headers)
    def test_github_write_fails_closed_without_server_token(self):
        from agent_tools import github_create_branch
        with patch.dict("os.environ", {}, clear=True):
            with self.assertRaises(PermissionError):
                github_create_branch("autopilot/repair-3d")

if __name__ == "__main__":
    unittest.main()
