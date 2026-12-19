import unittest
from unittest.mock import patch

import agent_store


class AgentExecutionLockTests(unittest.TestCase):
    def test_global_lock_rejects_parallel_tool_execution(self):
        acquired = agent_store._EXECUTION_LOCK.acquire(blocking=False)
        self.assertTrue(acquired)
        try:
            with patch("agent_store._advance_task_unlocked") as execute:
                with self.assertRaisesRegex(RuntimeError, "concorrência"):
                    agent_store.advance_task("task-2")
                execute.assert_not_called()
        finally:
            agent_store._EXECUTION_LOCK.release()

    def test_global_lock_is_released_after_execution(self):
        with patch("agent_store._advance_task_unlocked", return_value={"status": "running"}) as execute:
            self.assertEqual(agent_store.advance_task("task-1"), {"status": "running"})
            execute.assert_called_once_with("task-1", "admin")
        self.assertTrue(agent_store._EXECUTION_LOCK.acquire(blocking=False))
        agent_store._EXECUTION_LOCK.release()


if __name__ == "__main__":
    unittest.main()
