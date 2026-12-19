import unittest
from unittest.mock import patch
import agent_store


class FakeCursor:
    def __init__(self):
        self.calls = []
    def __enter__(self): return self
    def __exit__(self, *args): return False
    def execute(self, sql, params=None): self.calls.append((sql, params))
    def fetchone(self): return {"id":"shared-memory-1"}
    def fetchall(self): return [{"id":"shared-memory-1","agent_id":"shared","content":"Use fontes primárias."}]


class FakeConnection:
    def __init__(self): self.cur = FakeCursor()
    def __enter__(self): return self
    def __exit__(self, *args): return False
    def cursor(self): return self.cur


class SharedAgentMemoryTests(unittest.TestCase):
    def test_owner_can_write_shared_memory_without_faking_agent_profile(self):
        connection = FakeConnection()
        with patch("agent_store.ensure_schema"), patch("agent_store._connect", return_value=connection):
            result = agent_store.save_agent_memory("shared", "Use fontes primárias.", "research", 4)
        self.assertEqual(result, "shared-memory-1")
        self.assertIn("INSERT INTO alex_agent_memory", connection.cur.calls[0][0])
        self.assertEqual(connection.cur.calls[0][1][2], "shared")

    def test_specialist_memory_lookup_includes_shared_knowledge(self):
        connection = FakeConnection()
        with patch("agent_store.ensure_schema"), patch("agent_store._connect", return_value=connection):
            rows = agent_store.list_agent_memory("researcher", "fontes", 5)
        self.assertEqual(rows[0]["agent_id"], "shared")
        query, params = connection.cur.calls[0]
        self.assertIn("agent_id='shared'", query)
        self.assertEqual(params[1], "researcher")


if __name__ == "__main__":
    unittest.main()
