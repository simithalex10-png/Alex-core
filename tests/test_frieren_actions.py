import unittest
from unittest.mock import patch

from frieren_actions import detect_action, execute_message


class FrierenActionTests(unittest.TestCase):
    def test_detects_explicit_web_search(self):
        action = detect_action("Frieren, pesquise sobre energia solar")
        self.assertEqual(action["tool"], "search_web")
        self.assertEqual(action["arguments"]["query"], "sobre energia solar")

    def test_detects_explicit_plan_request(self):
        action = detect_action("Crie um plano para organizar meu projeto")
        self.assertEqual(action["tool"], "plan_task")
        self.assertIn("organizar meu projeto", action["arguments"]["description"])

    def test_detects_idea_request(self):
        action = detect_action("Me dê ideias para melhorar o ALEX CORE")
        self.assertEqual(action["tool"], "creative_ideation")

    def test_does_not_guess_actions_from_ordinary_conversation(self):
        for message in ("Oi Frieren, como você está?", "Acho que pesquisar seria útil", "", "x" * 5001):
            with self.subTest(message=message[:40]):
                self.assertIsNone(detect_action(message))

    @patch("agent_tools.run_tool", return_value={"query": "teste", "results": [{"title": "A"}, {"title": "B"}]})
    def test_executes_only_detected_public_tool(self, run_tool):
        result = execute_message("Pesquise teste")
        self.assertTrue(result["matched"])
        self.assertEqual(result["tool"], "search_web")
        run_tool.assert_called_once_with("search_web", {"query": "teste"}, timeout_seconds=30)

    @patch("agent_tools.run_tool", return_value={"query": "teste", "results": list(range(9))})
    def test_limits_returned_web_results(self, run_tool):
        result = execute_message("Pesquise teste")
        self.assertEqual(len(result["result"]["results"]), 5)

    def test_unmatched_message_does_not_execute_anything(self):
        with patch("agent_tools.run_tool") as run_tool:
            self.assertEqual(execute_message("Bom dia"), {"matched": False})
            run_tool.assert_not_called()


if __name__ == "__main__":
    unittest.main()
