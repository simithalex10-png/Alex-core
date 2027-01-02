import unittest
from agent_orchestrator import validate_plan_steps, dependencies_satisfied, ready_step_keys


class OrchestratorDagTests(unittest.TestCase):
    def plan(self):
        return [
            {"id":"research","tool":"search_web","arguments":{"query":"fontes oficiais"},"agent_id":"architect"},
            {"id":"analysis","tool":"analyze_text_file","arguments":{"filename":"evidence.txt","content":"dados coletados"},"agent_id":"quality","depends_on":["research"]},
            {"id":"audit","tool":"generate_report","arguments":{"title":"Auditoria","content":"resultado"},"agent_id":"analytics","depends_on":["analysis"]},
        ]

    def test_accepts_valid_specialist_dag(self):
        result = validate_plan_steps(self.plan())
        self.assertEqual([x["agent_id"] for x in result], ["architect","quality","analytics"])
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
        plan[0]["agent_id"] = "backend"
        with self.assertRaisesRegex(ValueError, "não autorizado"):
            validate_plan_steps(plan)

    def test_rejects_legacy_ids_in_new_plans(self):
        plan = self.plan()
        plan[0]["agent_id"] = "researcher"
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

    def test_github_autopilot_tools_are_only_assigned_to_backend_by_default(self):
        from agent_orchestrator import TOOL_OWNERS
        for name in ("github_list_files", "github_read_file", "github_create_branch", "github_commit_file",
                     "github_open_pull_request", "github_check_ci", "github_ci_details"):
            self.assertEqual(TOOL_OWNERS[name], "backend")

    def test_accepts_a_guarded_github_read_plan(self):
        plan = [{"id": "read", "tool": "github_read_file", "arguments": {"path": "README.md"}, "agent_id": "backend"}]
        result = validate_plan_steps(plan)
        self.assertEqual(result[0]["tool"], "github_read_file")

    def test_rejects_github_write_without_expected_file_sha(self):
        plan = [{"id": "write", "tool": "github_commit_file", "agent_id": "backend",
                 "arguments": {"path": "agent_tools.py", "branch_name": "autopilot/repair",
                               "content": "safe", "message": "Update"}}]
        with self.assertRaises(ValueError):
            validate_plan_steps(plan)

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
