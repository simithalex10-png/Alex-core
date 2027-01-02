import json
import unittest
from unittest.mock import patch
from agent_engine import build_intelligent_plan


class IntelligentPlanTests(unittest.TestCase):
    @patch("servidor.remote_chat")
    def test_validates_and_returns_gemini_tool_plan(self, remote):
        remote.return_value = (json.dumps({"steps":[
            {"id":"research","title":"Pesquisar contexto","tool":"search_web","agent_id":"architect","arguments":{"query":"ALEX CORE"}}
        ]}), "gemini-2.5-flash")
        plan = build_intelligent_plan("Pesquisar projeto", "Pesquise o projeto ALEX CORE.")
        self.assertEqual(plan["model"], "gemini-2.5-flash")
        self.assertTrue(plan["requires_approval"])
        self.assertFalse(plan["execution_enabled"])
        detail = json.loads(plan["steps"][0]["detail"])
        self.assertEqual(detail["tool"], "search_web")
        self.assertEqual(plan["steps"][0]["agent_id"], "architect")
        self.assertEqual(plan["steps"][0]["depends_on"], [])

    @patch("servidor.remote_chat")
    def test_rejects_model_invented_tool(self, remote):
        remote.return_value = (json.dumps({"steps":[
            {"title":"Executar shell","tool":"shell","arguments":{"command":"id"}}
        ]}), "gemini-2.5-flash")
        with self.assertRaises(RuntimeError):
            build_intelligent_plan("Auditoria", "Faça auditoria.")

    @patch("servidor.remote_chat")
    def test_rejects_invalid_json(self, remote):
        remote.return_value = ("não é json", "gemini-2.5-flash")
        with self.assertRaises(RuntimeError):
            build_intelligent_plan("Auditoria", "Faça auditoria.")

    @patch("servidor.remote_chat")
    def test_high_risk_objective_remains_approval_gated(self, remote):
        remote.return_value = (json.dumps({"steps":[
            {"title":"Revisar","tool":"generate_report","arguments":{"title":"Revisão","content":"Plano de revisão."}}
        ]}), "gemini-2.5-flash")
        plan = build_intelligent_plan("Publicar deploy", "Alterar banco de produção.")
        self.assertEqual(plan["risk"], "high")
        self.assertTrue(plan["requires_approval"])

    @patch("servidor.remote_chat")
    def test_planner_prompt_exposes_only_guarded_github_operations(self, remote):
        remote.return_value = (json.dumps({"steps": [
            {"id": "read", "title": "Ler código", "tool": "github_read_file",
             "agent_id": "backend", "arguments": {"path": "README.md"}}
        ]}), "gemini-test")
        plan = build_intelligent_plan("Revisar o projeto", "Leia a documentação do projeto.")
        prompt = remote.call_args.args[1][1]["content"]
        self.assertIn("github_read_file", prompt)
        self.assertIn("expected_sha", prompt)
        self.assertIn("github_ci_details", prompt)
        self.assertIn("Database", prompt)
        self.assertIn("QA/DevOps", prompt)
        self.assertIn("Nunca faça merge ou deploy", prompt)
        self.assertEqual(json.loads(plan["steps"][0]["detail"])["tool"], "github_read_file")
    def test_rejects_missing_objective(self):
        with self.assertRaises(ValueError):
            build_intelligent_plan("", "Descrição")


if __name__ == "__main__":
    unittest.main()
