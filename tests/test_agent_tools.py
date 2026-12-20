import unittest
import sys
import types
from unittest.mock import patch, Mock
from agent_tools import registry, run_tool


class AgentToolTests(unittest.TestCase):
    def test_registry_declares_scopes_and_risk(self):
        tools = registry()
        self.assertEqual({tool["name"] for tool in tools}, {
            "plan_task", "analyze_python", "generate_report", "creative_ideation", "search_memory", "search_web", "analyze_text_file", "task_history", "compare_tasks", "github_list_files", "github_read_file", "github_create_branch", "github_write_file", "github_create_branch", "github_commit_file"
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


    @patch("agent_tools._github_api")
    def test_github_list_files_is_read_only_and_filters_secret_files(self, api):
        api.return_value = [
            {"name":"servidor.py","type":"file","path":"servidor.py","size":100},
            {"name":".env","type":"file","path":".env","size":20},
            {"name":"docs","type":"dir","path":"docs","size":0},
        ]
        result = run_tool("github_list_files", {})
        self.assertEqual([item["name"] for item in result["items"]], ["servidor.py","docs"])
        self.assertTrue(result["read_only"])
        api.assert_called_once_with("", 60, "")

    @patch("agent_tools._github_api")
    def test_github_read_file_decodes_text_and_reports_truncation(self, api):
        import base64
        api.return_value = {"type":"file","size":18,"content":base64.b64encode("conteúdo seguro".encode()).decode()}
        result = run_tool("github_read_file", {"path":"README.md"})
        self.assertEqual(result["content"], "conteúdo seguro")
        self.assertFalse(result["truncated"])
        self.assertTrue(result["read_only"])

    def test_github_path_blocks_traversal_and_secret_material(self):
        from agent_tools import _github_safe_path
        for path in ("../servidor.py", "/etc/passwd", ".env", "config/service-account.json", "keys/private.pem", ".env/notes.txt", "secrets/notes.txt"):
            with self.subTest(path=path):
                with self.assertRaises((ValueError, PermissionError)):
                    _github_safe_path(path)

    def test_github_repository_is_fixed_to_authorized_project(self):
        from agent_tools import _github_repo
        with patch.dict("os.environ", {"ALEX_AUTOPILOT_GITHUB_REPO":"someone/other-repo"}):
            with self.assertRaises(PermissionError):
                _github_repo()

    @patch("agent_tools._github_api", return_value={"type":"file","size":0,"content":""})
    def test_github_read_rejects_non_file_and_empty_content(self, api):
        with self.assertRaises(ValueError):
            run_tool("github_read_file", {"path":"docs"})


    @patch("agent_tools.urllib.request.urlopen")
    def test_github_api_uses_validated_ref_in_query(self, open_url):
        from agent_tools import _github_api
        response = open_url.return_value.__enter__.return_value
        response.read.return_value = b"[]"
        _github_api("src", 10, "audit/full-ui-browser-smoke")
        request = open_url.call_args.args[0]
        self.assertIn("ref=audit%2Ffull-ui-browser-smoke", request.full_url)
        self.assertEqual(open_url.call_args.kwargs["timeout"], 10)

    def test_github_ref_rejects_url_injection(self):
        from agent_tools import _github_ref_url
        for ref in ("main&per_page=100", "../main", "https://evil.example"):
            with self.subTest(ref=ref):
                with self.assertRaises(ValueError):
                    _github_ref_url(ref)


    @patch("agent_tools._github_write_api")
    def test_github_create_branch_uses_main_and_autopilot_prefix(self, api):
        from agent_tools import run_tool
        sha = "a" * 40
        api.side_effect = [
            {"object": {"sha": sha}},
            {"ref": "refs/heads/autopilot/ci-fix"},
        ]
        with patch.dict("os.environ", {"ALEX_AUTOPILOT_GITHUB_TOKEN": "test-token"}):
            result = run_tool("github_create_branch", {"branch_name": "autopilot/ci-fix"})
        self.assertEqual(result["base_sha"], sha)
        self.assertEqual(result["branch"], "autopilot/ci-fix")
        self.assertEqual(api.call_args_list[1].args[2]["sha"], sha)

    def test_github_write_requires_token_and_rejects_protected_targets(self):
        from agent_tools import github_create_branch, github_commit_file
        with patch.dict("os.environ", {}, clear=True):
            with self.assertRaises(PermissionError):
                github_create_branch("autopilot/no-token")
        for branch_name in ("main", "feature/unsafe", "autopilot/../main"):
            with self.subTest(branch=branch_name):
                with self.assertRaises(PermissionError):
                    github_create_branch(branch_name)
        for path in ("servidor.py", "render.yaml", ".github/workflows/validate.yml", "README.md"):
            with self.subTest(path=path):
                with self.assertRaises(PermissionError):
                    github_commit_file(path, "autopilot/safe", "content", "test")

    @patch("agent_tools._github_write_api")
    def test_github_commit_file_requires_expected_sha_for_updates(self, api):
        from agent_tools import github_commit_file
        api.side_effect = [
            {"ref": "refs/heads/autopilot/fix"},
            {"sha": "b" * 40},
        ]
        with patch.dict("os.environ", {"ALEX_AUTOPILOT_GITHUB_TOKEN": "test-token"}):
            with self.assertRaisesRegex(ValueError, "expected_sha"):
                github_commit_file("agent_tools.py", "autopilot/fix", "new content", "Update tool")
        self.assertEqual(api.call_count, 2)

    @patch("agent_tools._github_write_api")
    def test_github_commit_file_uses_optimistic_sha_and_never_targets_production(self, api):
        from agent_tools import github_commit_file
        current_sha = "c" * 40
        api.side_effect = [
            {"ref": "refs/heads/autopilot/fix"},
            {"sha": current_sha},
            {"commit": {"sha": "d" * 40}, "content": {"sha": "e" * 40}},
        ]
        with patch.dict("os.environ", {"ALEX_AUTOPILOT_GITHUB_TOKEN": "test-token"}):
            result = github_commit_file("agent_tools.py", "autopilot/fix", "updated code", "Update tools", current_sha)
        payload = api.call_args.args[2]
        self.assertEqual(payload["sha"], current_sha)
        self.assertEqual(payload["branch"], "autopilot/fix")
        self.assertFalse(result["production_changed"])
        self.assertEqual(result["commit_sha"], "d" * 40)

    @patch("agent_tools._github_write_api")
    def test_github_commit_file_rejects_stale_expected_sha(self, api):
        from agent_tools import github_commit_file
        api.side_effect = [{"ref": "refs/heads/autopilot/fix"}, {"sha": "f" * 40}]
        with patch.dict("os.environ", {"ALEX_AUTOPILOT_GITHUB_TOKEN": "test-token"}):
            with self.assertRaisesRegex(ValueError, "Conflito otimista"):
                github_commit_file("agent_tools.py", "autopilot/fix", "content", "Update", "0" * 40)


    def test_github_writes_are_confined_to_autopilot_branches(self):
        from agent_tools import _github_autopilot_branch
        for branch in ("main", "audit/full-ui-browser-smoke", "autopilot/../main", "autopilot/release/prod"):
            with self.subTest(branch=branch):
                with self.assertRaises(PermissionError):
                    _github_autopilot_branch(branch)
        self.assertEqual(_github_autopilot_branch("autopilot/task-123"), "autopilot/task-123")

    def test_github_branch_creation_requires_explicit_allowed_base(self):
        from agent_tools import github_create_branch
        with self.assertRaises(PermissionError):
            github_create_branch("autopilot/task-123", "production")

    def test_github_write_file_requires_server_token(self):
        from agent_tools import github_write_file
        with patch.dict("os.environ", {}, clear=True):
            with self.assertRaisesRegex(RuntimeError, "ALEX_AUTOPILOT_GITHUB_TOKEN"):
                github_write_file("README.md", "conteúdo", "autopilot/task-123", "Adicionar arquivo")

    def test_github_write_file_rejects_main_and_secret_paths_before_network(self):
        from agent_tools import github_write_file
        with patch.dict("os.environ", {"ALEX_AUTOPILOT_GITHUB_TOKEN":"test-token"}):
            with self.assertRaises(PermissionError):
                github_write_file("README.md", "conteúdo", "main", "Alteração")
            with self.assertRaises(PermissionError):
                github_write_file(".env", "segredo", "autopilot/task-123", "Alteração")

    @patch("agent_tools._github_write_request")
    def test_github_create_branch_uses_allowlisted_base_sha(self, request):
        request.side_effect = [{"object":{"sha":"a"*40}}, {"ref":"refs/heads/autopilot/task-123"}]
        result = run_tool("github_create_branch", {"branch":"autopilot/task-123","base_ref":"main"})
        self.assertTrue(result["created"])
        self.assertFalse(result["merge_or_deploy"])
        self.assertEqual(request.call_args_list[1].args[1], "/git/refs")

    @patch("agent_tools._github_write_request", return_value={"commit":{"sha":"b"*40}})
    def test_github_write_file_commits_only_to_autopilot_branch(self, request):
        result = run_tool("github_write_file", {"path":"docs/CHANGELOG.md","content":"Alteração segura",
            "branch":"autopilot/task-123","message":"Atualizar documentação"})
        self.assertTrue(result["written"])
        self.assertFalse(result["merge_or_deploy"])
        self.assertEqual(request.call_args.args[2]["branch"], "autopilot/task-123")


if __name__ == "__main__":
    unittest.main()
