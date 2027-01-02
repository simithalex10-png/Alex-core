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


    def test_claim_allows_another_independent_step_and_returns_claimed_step_key(self):
        class Cursor:
            rowcount = 1
            def __init__(self, rows):
                self.rows = list(rows)
                self.statements = []
            def __enter__(self): return self
            def __exit__(self, *_args): return False
            def execute(self, sql, *_args): self.statements.append(" ".join(str(sql).split()))
            def fetchone(self): return self.rows.pop(0)
        class Connection:
            def __init__(self, cursor): self.cur = cursor
            def __enter__(self): return self
            def __exit__(self, *_args): return False
            def cursor(self): return self.cur

        first = Cursor([
            {"status": "running"},
            {"id": "step-row-2", "step_key": "step-b", "title": "Etapa B",
             "detail": '{"tool":"search_web","arguments":{"query":"B"}}',
             "agent_id": "architect", "depends_on": [], "timeout_seconds": 30},
        ])
        second = Cursor([{"status": "running"}, {"total": 3, "done": 1}])
        task_snapshot = {"id": "task-1", "status": "running", "steps": []}
        with (
            patch("agent_tools.run_tool", return_value={"ok": True}),
            patch("agent_store._connect", side_effect=[Connection(first), Connection(second)]),
            patch("agent_store.ensure_schema"),
            patch("agent_store._task", return_value=task_snapshot),
        ):
            result = agent_store._advance_task_unlocked("task-1", actor="worker")

        self.assertEqual(result["executed_step_key"], "step-b")
        self.assertFalse(any("COUNT(*) AS active" in sql for sql in first.statements))
        claim_sql = next(sql for sql in first.statements if "SELECT s.id,s.step_key" in sql)
        self.assertIn("FOR UPDATE SKIP LOCKED", claim_sql)
        self.assertIn("s.next_attempt_at IS NULL OR s.next_attempt_at<=NOW()", claim_sql)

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
    def test_terminal_step_failure_cancels_unstarted_steps(self):
        class Cursor:
            rowcount = 1
            def __init__(self):
                self.rows = [{"status": "running"}, {"id": "failed-step", "attempts": 3}]
                self.statements = []
                self.args = []
            def __enter__(self): return self
            def __exit__(self, *_args): return False
            def execute(self, sql, args=()):
                self.statements.append(" ".join(str(sql).split()))
                self.args.append(args)
            def fetchone(self): return self.rows.pop(0)
        class Connection:
            def __init__(self): self.cur = Cursor()
            def __enter__(self): return self
            def __exit__(self, *_args): return False
            def cursor(self): return self.cur
        connection = Connection()
        with patch("agent_store.ensure_schema"), patch("agent_store._connect", return_value=connection):
            self.assertTrue(agent_store.fail_task("task-1", "permanent failure", step_id="failed-step"))
        cancellation = next(sql for sql in connection.cur.statements
                            if "UPDATE alex_agent_steps SET status='cancelled'" in sql)
        self.assertIn("status='pending'", cancellation)
        self.assertEqual(connection.cur.args[-1], ("owner", "task-1"))

    def test_worker_discards_results_when_task_has_failed(self):
        source = __import__("inspect").getsource(agent_store._advance_task_unlocked)
        self.assertIn('current["status"] in ("cancelled", "failed")', source)

    def test_frontend_specialist_can_record_its_own_step_review(self):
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
                "task-1", 0, "creative-step", "frontend", "step", "reviewed",
                {"review": "O conceito atende ao briefing."}
            )
        self.assertTrue(result)

    def test_schema_migration_alters_task_table_before_step_table(self):
        class Cursor:
            def __init__(self): self.statements = []
            def __enter__(self): return self
            def __exit__(self, *_args): return False
            def execute(self, sql, *_args): self.statements.append(" ".join(str(sql).split()))
        class Connection:
            def __init__(self): self.cur = Cursor()
            def __enter__(self): return self
            def __exit__(self, *_args): return False
            def cursor(self): return self.cur
        connection = Connection()
        with patch.object(agent_store, "_READY", False), patch("agent_store._connect", return_value=connection):
            agent_store.ensure_schema()
        self.assertIn("SELECT pg_advisory_xact_lock(1095515480,1129270853)", connection.cur.statements[0])
        task_alter = next(i for i, sql in enumerate(connection.cur.statements) if sql.startswith("ALTER TABLE alex_agent_tasks"))
        step_alter = next(i for i, sql in enumerate(connection.cur.statements) if sql.startswith("ALTER TABLE alex_agent_steps"))
        self.assertLess(task_alter, step_alter)

    def test_stale_recovery_locks_tasks_before_updating_steps(self):
        class Cursor:
            rowcount = 1
            def __init__(self): self.statements = []
            def __enter__(self): return self
            def __exit__(self, *_args): return False
            def execute(self, sql, *_args): self.statements.append(" ".join(str(sql).split()))
            def fetchall(self): return [{"id": "task-1"}]
        class Connection:
            def __init__(self): self.cur = Cursor()
            def __enter__(self): return self
            def __exit__(self, *_args): return False
            def cursor(self): return self.cur
        connection = Connection()
        with patch("agent_store.ensure_schema"), patch("agent_store._connect", return_value=connection):
            self.assertEqual(agent_store.recover_stale_steps(), 1)
        statements = connection.cur.statements
        task_lock = next(i for i, sql in enumerate(statements) if sql.startswith("SELECT t.id FROM alex_agent_tasks"))
        task_update = next(i for i, sql in enumerate(statements) if sql.startswith("UPDATE alex_agent_tasks"))
        step_update = next(i for i, sql in enumerate(statements) if sql.startswith("UPDATE alex_agent_steps"))
        self.assertLess(task_lock, task_update)
        self.assertLess(task_update, step_update)


    def test_pending_audit_queue_throttles_repeated_ci_checks(self):
        class Cursor:
            def __init__(self): self.sql = ""
            def __enter__(self): return self
            def __exit__(self, *_args): return False
            def execute(self, sql, *_args): self.sql = " ".join(str(sql).split())
            def fetchall(self): return []
        class Connection:
            def __init__(self): self.cur = Cursor()
            def __enter__(self): return self
            def __exit__(self, *_args): return False
            def cursor(self): return self.cur
        connection = Connection()
        with patch("agent_store.ensure_schema"), patch("agent_store._connect", return_value=connection):
            self.assertEqual(agent_store.list_pending_audit_tasks(), [])
        self.assertIn("a.action IN ('ci_waiting','review_waiting')", connection.cur.sql)
        self.assertIn("INTERVAL '15 seconds'", connection.cur.sql)


    def test_ensure_schema_creates_worker_heartbeat_table(self):
        class Cursor:
            def __init__(self): self.statements = []
            def __enter__(self): return self
            def __exit__(self, *_args): return False
            def execute(self, sql, *_args): self.statements.append(" ".join(str(sql).split()))
        class Connection:
            def __init__(self): self.cur = Cursor()
            def __enter__(self): return self
            def __exit__(self, *_args): return False
            def cursor(self): return self.cur
        connection = Connection()
        with patch.object(agent_store, "_READY", False), patch("agent_store._connect", return_value=connection):
            agent_store.ensure_schema()
        self.assertTrue(any("CREATE TABLE IF NOT EXISTS alex_agent_worker_heartbeats" in sql
                            for sql in connection.cur.statements))

    def test_worker_heartbeat_upserts_only_allowlisted_operational_metadata(self):
        class Cursor:
            def __enter__(self): return self
            def __exit__(self, *_args): return False
            def execute(self, sql, args):
                self.sql = " ".join(str(sql).split())
                self.args = args
        class Connection:
            def __init__(self): self.cur = Cursor()
            def __enter__(self): return self
            def __exit__(self, *_args): return False
            def cursor(self): return self.cur
        connection = Connection()
        with patch("agent_store.ensure_schema"), patch("agent_store._connect", return_value=connection):
            self.assertTrue(agent_store.heartbeat_worker(
                "host:42", "running", {"poll_seconds": 3, "token": "must-not-persist"}))
        self.assertIn("ON CONFLICT(worker_id) DO UPDATE", connection.cur.sql)
        self.assertEqual(connection.cur.args[0], "host:42")
        self.assertEqual(connection.cur.args[2], "running")
        self.assertEqual(connection.cur.args[4], '{"poll_seconds": 3}')
        self.assertNotIn("must-not-persist", connection.cur.args[4])

    def test_worker_heartbeat_rejects_invalid_identity_and_status(self):
        with patch("agent_store.ensure_schema"):
            with self.assertRaises(ValueError):
                agent_store.heartbeat_worker("", "running")
            with self.assertRaises(ValueError):
                agent_store.heartbeat_worker("host:42", "unknown")

    def test_worker_heartbeat_listing_uses_bounded_staleness_and_limit(self):
        class Cursor:
            def __enter__(self): return self
            def __exit__(self, *_args): return False
            def execute(self, sql, args):
                self.sql = " ".join(str(sql).split())
                self.args = args
            def fetchall(self): return [{"worker_id": "host:42", "alive": True}]
        class Connection:
            def __init__(self): self.cur = Cursor()
            def __enter__(self): return self
            def __exit__(self, *_args): return False
            def cursor(self): return self.cur
        connection = Connection()
        with patch("agent_store.ensure_schema"), patch("agent_store._connect", return_value=connection):
            rows = agent_store.list_worker_heartbeats(stale_after_seconds=60, limit=10)
        self.assertTrue(rows[0]["alive"])
        self.assertIn("updated_at > NOW()", connection.cur.sql)
        self.assertEqual(connection.cur.args, (60, "owner", 10))
        with patch("agent_store.ensure_schema"), patch("agent_store._connect", return_value=connection):
            agent_store.list_worker_heartbeats(stale_after_seconds=9999, limit=999)
        self.assertEqual(connection.cur.args, (300, "owner", 50))

    def test_concurrent_failure_after_terminal_failure_cancels_remaining_running_steps(self):
        class Cursor:
            rowcount = 1
            def __init__(self):
                self.rows = [{"status": "failed"}]
                self.statements = []
                self.args = []
            def __enter__(self): return self
            def __exit__(self, *_args): return False
            def execute(self, sql, args=()):
                self.statements.append(" ".join(str(sql).split()))
                self.args.append(args)
            def fetchone(self): return self.rows.pop(0)
        class Connection:
            def __init__(self): self.cur = Cursor()
            def __enter__(self): return self
            def __exit__(self, *_args): return False
            def cursor(self): return self.cur
        connection = Connection()
        with patch("agent_store.ensure_schema"), patch("agent_store._connect", return_value=connection):
            self.assertFalse(agent_store.fail_task("task-1", "another worker failed", step_id="step-b"))
        self.assertIn("UPDATE alex_agent_steps SET status=%s", connection.cur.statements[-1])
        self.assertEqual(connection.cur.args[-1], ("cancelled", "owner", "task-1"))


if __name__ == "__main__":
    unittest.main()
