"""Security audit log tests: metadata only, no credentials or request bodies."""
import unittest
from unittest.mock import patch

import servidor


class SecurityAuditTests(unittest.TestCase):
    def test_audit_insert_strips_query_and_stores_only_allowlisted_metadata(self):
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
        with patch("servidor.ensure_db_schema"), patch("servidor.db_connect", return_value=connection):
            servidor.record_security_audit(
                "admin_login", "failure", "203.0.113.9",
                "/api/status?token=must-not-be-stored", "POST")
        self.assertIn("INSERT INTO alex_security_audit", connection.cur.sql)
        self.assertEqual(connection.cur.args,
                         ("admin_login", "failure", "203.0.113.9", "/api/status", "POST"))
        self.assertNotIn("must-not-be-stored", repr(connection.cur.args))

    def test_audit_rejects_unknown_event_outcome_and_invalid_ip(self):
        class Cursor:
            def __enter__(self): return self
            def __exit__(self, *_args): return False
            def execute(self, sql, args): self.args = args
        class Connection:
            def __init__(self): self.cur = Cursor()
            def __enter__(self): return self
            def __exit__(self, *_args): return False
            def cursor(self): return self.cur

        connection = Connection()
        with patch("servidor.ensure_db_schema"), patch("servidor.db_connect", return_value=connection):
            servidor.record_security_audit("request_body", "password", "not-an-ip",
                                           "/api/private?session=secret", "TRACE")
        self.assertEqual(connection.cur.args, ("unknown", "unknown", "", "/api/private", ""))

    def test_audit_fallback_never_logs_credentials_or_request_content(self):
        with patch("servidor.ensure_db_schema", side_effect=RuntimeError("database unavailable")), \
             patch("builtins.print") as output:
            servidor.record_security_audit("admin_login", "failure", "203.0.113.9",
                                           "/api/status?password=secret", "POST")
        rendered = output.call_args.args[0]
        self.assertIn("admin_login", rendered)
        self.assertNotIn("203.0.113.9", rendered)
        self.assertNotIn("secret", rendered)
        self.assertNotIn("request_body", rendered)


if __name__ == "__main__":
    unittest.main()
