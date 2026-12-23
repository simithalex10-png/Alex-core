"""Safety contracts for PostgreSQL backup and restore scripts."""
from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]


class PostgresBackupScriptTests(unittest.TestCase):
    def test_backup_is_private_and_validates_the_dump(self):
        script = (ROOT / "scripts" / "backup_postgres.sh").read_text(encoding="utf-8")
        self.assertIn("umask 077", script)
        self.assertIn("pg_dump --no-owner --no-acl --format=custom", script)
        self.assertIn("pg_restore --list", script)
        self.assertIn("sha256sum", script)
        self.assertNotIn("echo $DATABASE_URL", script)

    def test_restore_requires_confirmation_and_a_separate_empty_target(self):
        script = (ROOT / "scripts" / "restore_postgres.sh").read_text(encoding="utf-8")
        self.assertIn("RESTORE_TO_SEPARATE_EMPTY_DATABASE", script)
        self.assertIn("SOURCE_DATABASE_URL", script)
        self.assertIn("TARGET_DATABASE_URL", script)
        self.assertIn("target database is not empty", script)
        self.assertIn("--single-transaction", script)
        executable_lines = "\\n".join(
            line for line in script.splitlines()
            if not line.lstrip().startswith("#")
        )
        self.assertNotIn("--clean", executable_lines)
        self.assertNotIn("--create", executable_lines)


if __name__ == "__main__":
    unittest.main()
