import json
import unittest
from unittest.mock import patch
import agent_worker


class WorkerTests(unittest.TestCase):
    def task(self,status="running"):
        return {
            "id":"task-1","title":"Pesquisar","description":"Pesquisar e resumir",
            "status":status,"progress":100 if status=="completed" else 50,"autonomy_cycle":0,
            "steps":[{"step_key":"research","title":"Pesquisar",
                "detail":'{"tool":"search_web","arguments":{"query":"teste"}}',
                "agent_id":"researcher","status":"completed","result":"evidência observada"}]
        }

    @patch("agent_tools.github_check_ci")
    def test_pull_request_ci_gate_requires_live_success_for_the_same_branch(self, check_ci):
        from agent_worker import _pull_request_ci_gate
        task = self.task("completed")
        task["steps"].append({
            "step_key":"pr","status":"completed",
            "detail":json.dumps({"tool":"github_open_pull_request","arguments":{"head":"autopilot/feature"}}),
            "result":json.dumps({"number":12})
        })
        self.assertEqual(_pull_request_ci_gate(task)[0], "blocked")
        task["steps"].append({
            "step_key":"ci","status":"completed",
            "detail":json.dumps({"tool":"github_check_ci","arguments":{"branch_name":"autopilot/feature"}}),
            "result":json.dumps({"overall":"pending"})
        })
        check_ci.return_value = {"overall":"pending"}
        self.assertEqual(_pull_request_ci_gate(task)[0], "pending")
        check_ci.assert_called_with(branch_name="autopilot/feature")
        check_ci.return_value = {"overall":"success","commit_sha":"a"*40}
        self.assertEqual(_pull_request_ci_gate(task), ("approved", ""))

    @patch("agent_worker.agent_store.record_activity")
    @patch("agent_worker.agent_store.hold_task_for_audit",return_value=True)
    def test_audit_cannot_complete_pull_request_without_successful_ci(self, hold, activity):
        task = self.task("completed")
        task["steps"].append({
            "step_key":"pr","status":"completed",
            "detail":json.dumps({"tool":"github_open_pull_request","arguments":{"head":"autopilot/feature"}}),
            "result":json.dumps({"number":12})
        })
        with patch("servidor.remote_chat", side_effect=AssertionError("auditoria não deve aprovar sem CI")):
            result = agent_worker._audit_and_finish(task)
        self.assertEqual(result["reason"], "ci_not_approved")
        hold.assert_called_once()
        activity.assert_called_once()

    @patch("agent_tools.github_check_ci",return_value={"overall":"pending"})
    @patch("agent_worker.agent_store.record_activity")
    @patch("agent_worker.agent_store.hold_task_for_audit")
    def test_audit_waits_for_pending_ci_without_pausing_task(self, hold, activity, check_ci):
        task = self.task("completed")
        task["steps"].extend([
            {"step_key":"pr","status":"completed",
             "detail":json.dumps({"tool":"github_open_pull_request","arguments":{"head":"autopilot/feature"}}),
             "result":json.dumps({"number":12})},
            {"step_key":"ci","status":"completed",
             "detail":json.dumps({"tool":"github_check_ci","arguments":{"branch_name":"autopilot/feature"}}),
             "result":json.dumps({"overall":"pending"})},
        ])
        with patch("servidor.remote_chat", side_effect=AssertionError("auditoria deve aguardar CI")):
            result = agent_worker._audit_and_finish(task)
        self.assertEqual(result["status"], "waiting_ci")
        hold.assert_not_called()
        activity.assert_called_once()

    @patch("agent_worker._audit_and_finish",return_value={"status":"completed","audit":"approved"})
    @patch("agent_worker._model_review",return_value=("A pesquisa retornou uma evidência.","gemini-2.5-flash"))
    @patch("agent_worker.agent_store.record_agent_review",return_value=True)
    @patch("agent_worker.agent_store.list_agent_reviews",return_value=[])
    @patch("agent_worker.agent_store.record_activity")
    @patch("agent_worker.agent_store.advance_task")
    def test_completed_mission_requires_audit_after_specialist_review(
        self,advance,activity,list_reviews,reviews,model_review,audit
    ):
        advance.return_value=self.task("completed")
        result=agent_worker.process_task_once("task-1")
        self.assertEqual(result["audit"],"approved")
        model_review.assert_called_once()
        audit.assert_called_once()
        reviews.assert_called_once()

    @patch("agent_worker._model_review",side_effect=RuntimeError("provider offline"))
    @patch("agent_worker.agent_store.list_agent_reviews",return_value=[])
    @patch("agent_worker.agent_store.record_activity")
    @patch("agent_worker.agent_store.advance_task")
    def test_review_failure_does_not_fake_or_erase_tool_result(self,advance,activity,list_reviews,review):
        advance.return_value=self.task("running")
        result=agent_worker.process_task_once("task-1")
        self.assertEqual(result["status"],"running")
        self.assertIn("review_unavailable",activity.call_args.args)

    @patch("agent_worker._model_review")
    @patch("agent_worker.agent_store.list_agent_reviews",return_value=[
        {"review_type":"step","step_key":"research","cycle":0}
    ])
    @patch("agent_worker.agent_store.advance_task")
    def test_completed_step_is_not_reviewed_repeatedly(self,advance,list_reviews,review):
        advance.return_value=self.task("running")
        result=agent_worker.process_task_once("task-1")
        self.assertEqual(result["status"],"running")
        review.assert_not_called()

    @patch("agent_worker.agent_store.hold_task_for_audit",return_value=True)
    @patch("agent_worker.agent_store.list_agent_reviews",return_value=[
        {"cycle":0,"review_type":"audit","decision":"awaiting_evidence",
         "content":{"decision":"awaiting_evidence","reason":"Falta autorização humana."}}
    ])
    @patch("agent_worker.agent_store.get_task")
    def test_audit_reuses_persisted_verdict_after_worker_restart(self,get_task,reviews,hold):
        get_task.return_value=self.task("completed")
        with patch("servidor.remote_chat",side_effect=AssertionError("não deve chamar Gemini novamente")):
            result=agent_worker.process_audit_once("task-1")
        self.assertEqual(result["reason"],"awaiting_evidence")
        hold.assert_called_once_with("task-1","Falta autorização humana.")


    def test_tool_routes_to_specialist(self):
        self.assertEqual(agent_worker.TOOL_AGENT["search_web"][0],"researcher")
        self.assertEqual(agent_worker.TOOL_AGENT["analyze_python"][0],"developer")
        self.assertEqual(agent_worker.TOOL_AGENT["github_create_branch"][0],"developer")
        self.assertEqual(agent_worker.TOOL_AGENT["github_commit_file"][0],"developer")
        self.assertEqual(agent_worker.TOOL_AGENT["github_open_pull_request"][0],"developer")
        self.assertEqual(agent_worker.TOOL_AGENT["github_check_ci"][0],"developer")
        self.assertEqual(agent_worker.TOOL_AGENT["compare_tasks"][0],"analyst")

    def test_final_report_is_local_and_uses_only_completed_evidence(self):
        task = self.task("completed")
        task["steps"].append({
            "step_key": "pending", "title": "Etapa pendente",
            "status": "pending", "result": "não deve aparecer"
        })
        with patch("servidor.remote_chat", side_effect=AssertionError("não deve chamar provedor externo")):
            report, model = agent_worker._final_report(task)
        self.assertEqual(model, "ALEX CORE (local)")
        self.assertIn("Pesquisar e resumir", report)
        self.assertIn("evidência observada", report)
        self.assertNotIn("Etapa pendente", report)
        self.assertNotIn("não deve aparecer", report)

    @patch("agent_worker.agent_store.record_activity")
    @patch("agent_worker.agent_store.record_agent_final", return_value=True)
    @patch("agent_worker.agent_store.list_agent_reviews", return_value=[
        {"cycle": 0, "review_type": "audit", "decision": "complete",
         "content": {"decision": "complete", "reason": "Evidências suficientes.",
                     "model": "Gemini (veredito persistido)"}}
    ])
    @patch("agent_worker.agent_store.get_task")
    def test_persisted_complete_audit_builds_final_report_without_provider_call(
        self, get_task, reviews, record_final, activity
    ):
        get_task.return_value = self.task("completed")
        with patch("servidor.remote_chat", side_effect=AssertionError("não deve chamar Gemini")) as remote:
            result = agent_worker.process_audit_once("task-1")
        self.assertEqual(result["status"], "completed")
        self.assertEqual(result["audit"], "approved")
        record_final.assert_called_once()
        self.assertIn("evidência observada", record_final.call_args.args[1])
        remote.assert_not_called()


if __name__=="__main__":
    unittest.main()
