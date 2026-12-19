import unittest

from agent_core import build_plan


class AgentPlanTests(unittest.TestCase):
    def test_builds_reviewable_plan_without_execution(self):
        plan = build_plan("Organizar projeto", "Auditar e propor melhorias no módulo de memória.")
        self.assertEqual(plan["status"], "proposed")
        self.assertFalse(plan["execution_enabled"])
        self.assertTrue(plan["requires_approval"])
        self.assertEqual(len(plan["steps"]), 5)
        self.assertTrue(all(step["status"] == "pending" for step in plan["steps"]))

    def test_marks_sensitive_objectives_as_high_risk(self):
        plan = build_plan("Publicar deploy", "Alterar banco de produção e executar migração.")
        self.assertEqual(plan["risk"], "high")
        self.assertTrue(plan["requires_approval"])

    def test_rejects_empty_title(self):
        with self.assertRaises(ValueError):
            build_plan("", "Descrição válida")

    def test_rejects_long_description(self):
        with self.assertRaises(ValueError):
            build_plan("Tarefa", "x" * 1001)


if __name__ == "__main__":
    unittest.main()
