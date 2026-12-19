import unittest
from unittest.mock import patch
import agent_store


class AgentExecutionConcurrencyTests(unittest.TestCase):
    def test_advance_task_delegates_to_database_claim(self):
        with patch("agent_store._advance_task_unlocked", return_value={"status": "running"}) as execute:
            self.assertEqual(agent_store.advance_task("task-1"), {"status": "running"})
            execute.assert_called_once_with("task-1", "admin")

    def test_independent_missions_can_be_claimed_concurrently(self):
        import threading
        entered = []
        barrier = threading.Barrier(2)
        def execute(task_id, actor):
            entered.append(task_id)
            barrier.wait(timeout=2)
            return {"id": task_id}
        with patch("agent_store._advance_task_unlocked", side_effect=execute):
            results = []
            threads = [
                threading.Thread(target=lambda task_id=task: results.append(agent_store.advance_task(task_id)))
                for task in ("task-a", "task-b")
            ]
            for thread in threads: thread.start()
            for thread in threads: thread.join(timeout=3)
        self.assertEqual(set(entered), {"task-a", "task-b"})
        self.assertEqual(len(results), 2)


if __name__ == "__main__":
    unittest.main()
