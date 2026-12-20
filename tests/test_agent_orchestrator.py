import unittest
from agent_orchestrator import validate_plan_steps, dependencies_satisfied, ready_step_keys


class OrchestratorDagTests(unittest.TestCase):
    def plan(self):
        return [
            {"id":"research","tool":"search_web","arguments":{"query":"fontes oficiais"},"agent_id":"researcher"},
            {"id":"analysis","tool":"analyze_text_file","arguments":{"filename":"evidence.txt","content":"dados coletados"},"agent_id":"analyst","depends_on":["research"]},
            {"id":"audit","tool":"generate_report","arguments":{"title":"Auditoria","content":"resultado"},"agent_id":"analyst","depends_on":["analysis"]},
        ]

    def test_accepts_valid_specialist_dag(self):
        result = validate_plan_steps(self.plan())
        self.assertEqual([x["agent_id"] for x in result], ["researcher","analyst","analyst"])
        self.assertEqual(result[1]["depends_on"], ["research"])

    def test_rejects_dependency_cycle(self):
        plan = self.plan()
        plan[0]["depends_on"] = ["audit"]
        with self.assertRaisesRegex(ValueError, "Ciclo"):
            validate_plan_steps(plan)

    def test_rejects_unknown_dependency(self):
        plan = self.plan()
        plan[1]["depends_on"] = ["missing"]
        with self.assertRaisesRegex(ValueError, "inexistente"):
            validate_plan_steps(plan)

    def test_rejects_specialist_tool_privilege_mismatch(self):
        plan = self.plan()
        plan[0]["agent_id"] = "developer"
        with self.assertRaisesRegex(ValueError, "não autorizado"):
            validate_plan_steps(plan)

    def test_rejects_boolean_timeout(self):
        plan = self.plan()
        plan[0]["timeout_seconds"] = True
        with self.assertRaisesRegex(ValueError, "número inteiro"):
            validate_plan_steps(plan)

    def test_rejects_string_timeout(self):
        plan = self.plan()
        plan[0]["timeout_seconds"] = "60"
        with self.assertRaisesRegex(ValueError, "número inteiro"):
            validate_plan_steps(plan)

    def test_clamps_integer_timeout_to_safe_range(self):
        plan = self.plan()
        plan[0]["timeout_seconds"] = 999
        self.assertEqual(validate_plan_steps(plan)[0]["timeout_seconds"], 120)

    def test_dependencies_gate_ready_steps(self):
        steps = [
            {"step_key":"a","status":"completed","depends_on":[]},
            {"step_key":"b","status":"pending","depends_on":["a"]},
            {"step_key":"c","status":"pending","depends_on":["b"]},
        ]
        self.assertEqual(ready_step_keys(steps), ["b"])
        self.assertTrue(dependencies_satisfied("b", ["a"], {"a"}))
        self.assertFalse(dependencies_satisfied("c", ["b"], {"a"}))


if __name__ == "__main__":
    unittest.main()
