import unittest
from agent_core import build_plan, next_task_state, available_task_actions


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

    def test_classifies_credential_and_destructive_actions_as_critical(self):
        plan = build_plan("Atualizar credencial", "Alterar a chave de API.")
        self.assertEqual(plan["risk"], "critical")
        self.assertTrue(plan["requires_approval"])

    def test_rejects_empty_title(self):
        with self.assertRaises(ValueError):
            build_plan("", "Descrição válida")

    def test_rejects_long_description(self):
        with self.assertRaises(ValueError):
            build_plan("Tarefa", "x" * 1001)

    def test_state_machine_requires_approval_before_run(self):
        self.assertEqual(next_task_state("pending_approval", "approve"), "approved")
        with self.assertRaises(ValueError):
            next_task_state("pending_approval", "execute")

    def test_pause_resume_and_cancel(self):
        self.assertEqual(next_task_state("running", "pause"), "paused")
        self.assertEqual(next_task_state("paused", "resume"), "approved")
        self.assertEqual(next_task_state("approved", "cancel"), "cancelled")

    def test_terminal_tasks_cannot_be_reopened(self):
        with self.assertRaises(ValueError):
            next_task_state("completed", "resume")

    def test_action_registry_is_limited(self):
        self.assertEqual(set(available_task_actions()), {"approve", "reject", "pause", "resume", "cancel", "advance"})
        self.assertNotIn("shell", available_task_actions())
        self.assertNotIn("deploy", available_task_actions())


if __name__ == "__main__":
    unittest.main()
