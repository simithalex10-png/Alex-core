import os
import unittest
from unittest.mock import patch

import alex_muse_mcp


class MuseMCPTests(unittest.TestCase):
    def setUp(self):
        self.env = patch.dict(os.environ, {"ALEX_MUSE_MCP_TOKEN": "test-secret", "ALEX_MUSE_ALLOWED_ORIGINS": "https://muse.example"})
        self.env.start()

    def tearDown(self):
        self.env.stop()

    def request(self, method, params=None, request_id=1):
        payload = {"jsonrpc": "2.0", "id": request_id, "method": method}
        if params is not None:
            payload["params"] = params
        if method == "initialize" and params is None:
            payload["params"] = {"protocolVersion": "2025-11-25", "capabilities": {}, "clientInfo": {"name": "test-client", "version": "1.0"}}
        return alex_muse_mcp.handle(payload, "Bearer test-secret")

    def test_rejects_missing_or_invalid_bearer(self):
        status, body = alex_muse_mcp.handle(
            {"jsonrpc": "2.0", "id": 1, "method": "tools/list"}, "")
        self.assertEqual(status, 401)
        self.assertIn("error", body)

    def test_rejects_untrusted_origin(self):
        payload = {"jsonrpc": "2.0", "id": 1, "method": "tools/list"}
        status, body = alex_muse_mcp.handle(payload, "Bearer test-secret", "https://attacker.example")
        self.assertEqual(status, 403)
        self.assertEqual(body["error"]["code"], -32003)

    def test_accepts_allowlisted_origin(self):
        payload = {"jsonrpc": "2.0", "id": 1, "method": "tools/list"}
        status, body = alex_muse_mcp.handle(payload, "Bearer test-secret", "https://muse.example")
        self.assertEqual(status, 200)
        self.assertIn("tools", body["result"])

    def test_initialize_advertises_tools_and_negotiates_supported_version(self):
        status, body = self.request("initialize")
        self.assertEqual(status, 200)
        self.assertEqual(body["result"]["protocolVersion"], "2025-03-26")
        self.assertEqual(body["result"]["serverInfo"]["name"], "alex-core-muse-bridge")
        self.assertTrue(body["result"]["capabilities"]["tools"])

    def test_jsonrpc_notifications_are_processed_without_responses(self):
        for method, params in (
            ("ping", None),
            ("tools/list", None),
            ("tools/call", {"name": "list_agents", "arguments": {}}),
        ):
            payload = {"jsonrpc": "2.0", "method": method}
            if params is not None:
                payload["params"] = params
            with self.subTest(method=method):
                if method == "tools/call":
                    with patch("alex_muse_mcp._call_tool", return_value={"agents": []}) as call:
                        status, body = alex_muse_mcp.handle(payload, "Bearer test-secret")
                    call.assert_called_once_with("list_agents", {})
                else:
                    status, body = alex_muse_mcp.handle(payload, "Bearer test-secret")
                self.assertEqual(status, 202)
                self.assertIsNone(body)

    def test_unknown_jsonrpc_notification_has_no_response(self):
        status, body = alex_muse_mcp.handle(
            {"jsonrpc": "2.0", "method": "unknown/notification"},
            "Bearer test-secret")
        self.assertEqual(status, 202)
        self.assertIsNone(body)

    def test_initialize_requires_protocol_version(self):
        status, body = alex_muse_mcp.handle(
            {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}},
            "Bearer test-secret")
        self.assertEqual(status, 200)
        self.assertEqual(body["error"]["code"], -32602)

    def test_tools_list_is_narrow_and_has_no_deploy_or_shell_tools(self):
        status, body = self.request("tools/list")
        self.assertEqual(status, 200)
        names = {tool["name"] for tool in body["result"]["tools"]}
        self.assertEqual(names, {"alex_status", "list_agents", "list_tasks", "get_task", "submit_task"})
        self.assertNotIn("deploy", names)
        self.assertNotIn("shell", names)

    def test_list_agents_exposes_only_safe_profile_metadata(self):
        from agent_collaboration import AGENTS
        status, body = self.request("tools/call", {"name": "list_agents", "arguments": {}})
        self.assertEqual(status, 200)
        payload = body["result"]["content"][0]["text"]
        import json
        agents = json.loads(payload)["agents"]
        self.assertEqual({item["id"] for item in agents}, set(AGENTS))
        self.assertEqual(len(agents), 10)
        for item in agents:
            self.assertEqual(set(item), {"id", "name", "role", "status", "tool_count"})
            self.assertEqual(item["status"], "configured")

    def test_task_reads_only_expose_operational_metadata(self):
        sensitive = {
            "id": "task-1", "agent_id": "frieren", "title": "Safe title",
            "description": "PRIVATE USER DESCRIPTION", "result": "PRIVATE RESULT",
            "error": "PRIVATE ERROR", "approved_by": "owner",
            "steps_total": 1, "steps_done": 0,
            "steps": [{"id": "step-1", "title": "Safe step", "status": "pending",
                       "detail": "PRIVATE TOOL ARGUMENTS", "result": "PRIVATE STEP RESULT"}],
            "activity": [{"detail": "PRIVATE ACTIVITY LOG"}],
        }
        with patch("agent_store.list_tasks", return_value=[sensitive]), patch("agent_store.get_task", return_value=sensitive):
            status, listed = self.request("tools/call", {"name": "list_tasks", "arguments": {}})
            status2, fetched = self.request("tools/call", {"name": "get_task", "arguments": {"task_id": "task-1"}})
        self.assertEqual(status, 200)
        self.assertEqual(status2, 200)
        for response in (listed, fetched):
            payload = response["result"]["content"][0]["text"]
            for forbidden in ("PRIVATE USER DESCRIPTION", "PRIVATE RESULT", "PRIVATE ERROR",
                              "PRIVATE TOOL ARGUMENTS", "PRIVATE STEP RESULT", "PRIVATE ACTIVITY LOG"):
                self.assertNotIn(forbidden, payload)
        self.assertIn("Safe title", listed["result"]["content"][0]["text"])
        self.assertIn("Safe step", fetched["result"]["content"][0]["text"])

    def test_submit_task_limits_match_planning_engine(self):
        with patch("agent_engine.build_intelligent_plan") as planner:
            status, title_error = self.request("tools/call", {"name": "submit_task", "arguments": {
                "title": "T" * 121, "description": "Descrição válida para uma missão."
            }})
            status2, description_error = self.request("tools/call", {"name": "submit_task", "arguments": {
                "title": "Missão válida", "description": "D" * 1001
            }})
        self.assertEqual(status, 200)
        self.assertEqual(status2, 200)
        self.assertTrue(title_error["result"]["isError"])
        self.assertTrue(description_error["result"]["isError"])
        planner.assert_not_called()
    def test_agent_message_export_is_not_exposed(self):
        status, body = self.request("tools/call", {"name": "list_agent_messages", "arguments": {}})
        self.assertEqual(status, 200)
        self.assertTrue(body["result"]["isError"])
    def test_unknown_method_returns_jsonrpc_error(self):
        status, body = self.request("resources/list")
        self.assertEqual(status, 200)
        self.assertEqual(body["error"]["code"], -32601)

    def test_submit_task_creates_pending_approval_only(self):
        plan = {"title": "Auditar conectores", "description": "Revisar segurança do conector Muse.", "risk": "low", "steps": []}
        with patch("agent_engine.build_intelligent_plan", return_value=plan), patch(
            "agent_store.create_task", return_value={"id": "task-123", "title": "Auditar conectores", "status": "pending_approval"}
        ) as create:
            status, body = self.request("tools/call", {"name": "submit_task", "arguments": {
                "title": "Auditar conectores", "description": "Revisar segurança do conector Muse."
            }})
        self.assertEqual(status, 200)
        self.assertFalse(body["result"].get("isError", False))
        self.assertEqual(create.call_count, 1)
        self.assertEqual(body["result"]["content"][0]["type"], "text")
        self.assertIn("pending_approval", body["result"]["content"][0]["text"])
        self.assertIn("Nenhuma etapa foi executada", body["result"]["content"][0]["text"])

    def test_tool_rejects_extra_arguments(self):
        status, body = self.request("tools/call", {"name": "get_task", "arguments": {
            "task_id": "task-1", "admin_password": "not-allowed"
        }})
        self.assertEqual(status, 200)
        self.assertTrue(body["result"]["isError"])

    def test_list_tasks_rejects_invalid_status_instead_of_listing_everything(self):
        status, body = self.request("tools/call", {"name": "list_tasks", "arguments": {"status": "unexpected"}})
        self.assertEqual(status, 200)
        self.assertTrue(body["result"]["isError"])


if __name__ == "__main__":
    unittest.main()
