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


    def test_runnable_queue_retries_only_postgres_deadlocks(self):
        class Deadlock(Exception):
            sqlstate = "40P01"

        class Cursor:
            def __init__(self, fail):
                self.fail = fail
            def __enter__(self):
                return self
            def __exit__(self, *_args):
                return False
            def execute(self, *_args):
                if self.fail:
                    raise Deadlock("deadlock detected")
            def fetchall(self):
                return [{"id": "task-1"}]

        class Connection:
            def __init__(self, fail):
                self.cur = Cursor(fail)
            def __enter__(self):
                return self
            def __exit__(self, *_args):
                return False
            def cursor(self):
                return self.cur

        with patch("agent_store.ensure_schema"), patch("agent_store._connect", side_effect=[Connection(True), Connection(False)]), patch("agent_store.time.sleep") as sleep:
            self.assertEqual(agent_store.list_runnable_tasks(), ["task-1"])
            sleep.assert_called_once_with(0.1)

    def test_runnable_queue_does_not_retry_non_deadlock_errors(self):
        class DatabaseError(Exception):
            sqlstate = "42501"

        class Cursor:
            def __enter__(self):
                return self
            def __exit__(self, *_args):
                return False
            def execute(self, *_args):
                raise DatabaseError("permission denied")

        class Connection:
            def __enter__(self):
                return self
            def __exit__(self, *_args):
                return False
            def cursor(self):
                return Cursor()

        with patch("agent_store.ensure_schema"), patch("agent_store._connect", return_value=Connection()), patch("agent_store.time.sleep") as sleep:
            with self.assertRaises(DatabaseError):
                agent_store.list_runnable_tasks()
            sleep.assert_not_called()
    def test_creative_specialist_can_record_its_own_step_review(self):
        class Cursor:
            rowcount = 1
            def __enter__(self): return self
            def __exit__(self, *_args): return False
            def execute(self, *_args): pass
        class Connection:
            def __enter__(self): return self
            def __exit__(self, *_args): return False
            def cursor(self): return Cursor()
        with patch("agent_store.ensure_schema"), patch("agent_store._connect", return_value=Connection()):
            result = agent_store.record_agent_review(
                "task-1", 0, "creative-step", "creative", "step", "reviewed",
                {"review": "O conceito atende ao briefing."}
            )
        self.assertTrue(result)


if __name__ == "__main__":
    unittest.main()
