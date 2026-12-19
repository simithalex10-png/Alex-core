import unittest
from unittest.mock import patch
import agent_worker


class WorkerTests(unittest.TestCase):
    def task(self, status="running"):
        return {
            "id":"task-1",
            "description":"Pesquisar e resumir",
            "status":status,
            "progress":100 if status == "completed" else 50,
            "steps":[
                {"title":"Pesquisar","detail":'{"tool":"search_web","arguments":{"query":"teste"}}',
                 "status":"completed","result":"evidência observada"}
            ],
        }

    @patch("agent_worker._final_report", return_value=("Relatório baseado nas evidências.", "gemini-2.5-flash"))
    @patch("agent_worker._model_review", return_value=("A pesquisa retornou uma evidência.", "gemini-2.5-flash"))
    @patch("agent_worker.agent_store.record_agent_final", return_value=True)
    @patch("agent_worker.agent_store.record_activity")
    @patch("agent_worker.agent_store.advance_task")
    def test_processes_one_step_and_finalizes_completed_task(
        self, advance, activity, record_final, review, final
    ):
        advance.return_value = self.task("completed")
        result = agent_worker.process_task_once("task-1")
        self.assertEqual(result["status"], "completed")
        advance.assert_called_once_with("task-1", actor="frieren")
        review.assert_called_once()
        final.assert_called_once()
        record_final.assert_called_once_with("task-1", "Relatório baseado nas evidências.")
        self.assertGreaterEqual(activity.call_count, 2)

    @patch("agent_worker._model_review", side_effect=RuntimeError("provider offline"))
    @patch("agent_worker.agent_store.record_activity")
    @patch("agent_worker.agent_store.advance_task")
    def test_model_review_failure_does_not_fake_or_erase_tool_result(self, advance, activity, review):
        advance.return_value = self.task("running")
        result = agent_worker.process_task_once("task-1")
        self.assertEqual(result["status"], "running")
        activity.assert_called_once()
        self.assertIn("review_unavailable", activity.call_args.args)

    def test_tool_routes_to_specialist(self):
        self.assertEqual(agent_worker.TOOL_AGENT["search_web"][0], "researcher")
        self.assertEqual(agent_worker.TOOL_AGENT["analyze_python"][0], "developer")
        self.assertEqual(agent_worker.TOOL_AGENT["compare_tasks"][0], "analyst")


if __name__ == "__main__":
    unittest.main()
