import hashlib
import json
import os
import tempfile
import unittest
import zipfile
from unittest.mock import patch

import database_backup


class DatabaseBackupTests(unittest.TestCase):
    def fake_which(self, name):
        return "/usr/bin/" + name

    def fake_run(self, command, **kwargs):
        tool = os.path.basename(command[0])
        if "--version" in command:
            return type("Result", (), {
                "returncode": 0,
                "stdout": tool + " (PostgreSQL) 18.1\n",
                "stderr": "",
            })()
        if tool == "pg_dump":
            self.dump_command = command
            self.dump_environment = kwargs.get("env", {})
            dump_path = command[command.index("--file") + 1]
            with open(dump_path, "wb") as output:
                output.write(b"verified-postgresql-custom-archive")
            return type("Result", (), {"returncode": 0, "stdout": "", "stderr": ""})()
        if tool == "pg_restore":
            return type("Result", (), {
                "returncode": 0,
                "stdout": "Archive created at 2026-12-31\nTABLE public.alex_memories\n",
                "stderr": "",
            })()
        raise AssertionError("Unexpected command: " + repr(command))

    def test_client_tool_status_reports_versions_without_exposing_connection_data(self):
        def fake_run(command, **kwargs):
            return type("Result", (), {
                "returncode": 0,
                "stdout": os.path.basename(command[0]) + " (PostgreSQL) 18.1",
                "stderr": "",
            })()
        status = database_backup.client_tool_status(which=self.fake_which, run=fake_run)
        self.assertEqual(status["pg_dump"], "pg_dump (PostgreSQL) 18.1")
        self.assertEqual(status["pg_restore"], "pg_restore (PostgreSQL) 18.1")
        self.assertNotIn("DATABASE_URL", status)

    def test_backup_archive_contains_dump_manifest_checksum_and_restore_guide(self):
        temp_dir, archive_path, manifest = database_backup.prepare_backup_archive(
            "postgresql://backup-user:secret@db.example.test:5432/alex_core_memory?sslmode=require",
            180000,
            which=self.fake_which,
            run=self.fake_run,
        )
        try:
            self.assertTrue(manifest["verified"])
            self.assertEqual(manifest["database_name"], "alex_core_memory")
            self.assertEqual(manifest["server_version"], "18.0")
            self.assertNotIn("secret", " ".join(self.dump_command), "database password must not appear in process arguments")
            self.assertEqual(self.dump_environment["PGPASSWORD"], "secret")
            self.assertEqual(self.dump_environment["PGDATABASE"], "alex_core_memory")
            self.assertEqual(self.dump_environment["PGSSLMODE"], "require")
            self.assertNotIn("DATABASE_URL", self.dump_environment)
            with zipfile.ZipFile(archive_path) as archive:
                self.assertEqual(
                    set(archive.namelist()),
                    {"database.dump", "database.dump.sha256", "manifest.json", "RESTORE.txt"},
                )
                dump = archive.read("database.dump")
                checksum = archive.read("database.dump.sha256").decode("utf-8").split()[0]
                stored_manifest = json.loads(archive.read("manifest.json").decode("utf-8"))
                self.assertEqual(hashlib.sha256(dump).hexdigest(), checksum)
                self.assertEqual(stored_manifest["dump_sha256"], checksum)
                self.assertTrue(stored_manifest["verified"])
                restore_guide = archive.read("RESTORE.txt").decode("utf-8")
                self.assertIn("banco de destino separado e vazio", restore_guide)
                self.assertIn("scripts/restore_postgres.sh", restore_guide)
                self.assertIn("RESTORE_TO_SEPARATE_EMPTY_DATABASE", restore_guide)
                self.assertNotIn("--dbname=", restore_guide)
        finally:
            temp_dir.cleanup()

    def test_backup_rejects_pg_dump_older_than_database_server(self):
        def old_client(command, **kwargs):
            tool = os.path.basename(command[0])
            return type("Result", (), {
                "returncode": 0,
                "stdout": tool + " (PostgreSQL) 17.8\n",
                "stderr": "",
            })()
        with self.assertRaisesRegex(database_backup.DatabaseBackupError, "antigo"):
            database_backup.prepare_backup_archive(
                "postgresql://backup-user:secret@db.example.test/alex_core_memory",
                180000,
                which=self.fake_which,
                run=old_client,
            )

    def test_backup_requires_both_postgres_client_tools(self):
        with self.assertRaisesRegex(database_backup.DatabaseBackupError, "pg_dump e pg_restore"):
            database_backup.prepare_backup_archive(
                "postgresql://db.example.test/alex_core_memory",
                180000,
                which=lambda name: "/usr/bin/pg_dump" if name == "pg_dump" else None,
                run=self.fake_run,
            )

    def test_backup_rejects_non_postgresql_database_url(self):
        with self.assertRaisesRegex(database_backup.DatabaseBackupError, "DATABASE_URL"):
            database_backup.prepare_backup_archive("sqlite:///tmp/db.sqlite", 180000)

    def test_backup_rejects_failed_pg_dump(self):
        def failed_dump(command, **kwargs):
            if "--version" in command:
                return type("Result", (), {"returncode": 0, "stdout": "PostgreSQL 18.1", "stderr": ""})()
            return type("Result", (), {"returncode": 1, "stdout": "", "stderr": "private connection details"})()
        with self.assertRaisesRegex(database_backup.DatabaseBackupError, "pg_dump falhou"):
            database_backup.prepare_backup_archive(
                "postgresql://db.example.test/alex_core_memory",
                180000,
                which=self.fake_which,
                run=failed_dump,
            )

    def test_backup_rejects_archive_that_pg_restore_cannot_validate(self):
        def invalid_restore(command, **kwargs):
            tool = os.path.basename(command[0])
            if "--version" in command:
                return type("Result", (), {"returncode": 0, "stdout": tool + " (PostgreSQL) 18.1", "stderr": ""})()
            if tool == "pg_dump":
                dump_path = command[command.index("--file") + 1]
                with open(dump_path, "wb") as output:
                    output.write(b"not-a-valid-archive")
                return type("Result", (), {"returncode": 0, "stdout": "", "stderr": ""})()
            return type("Result", (), {"returncode": 1, "stdout": "", "stderr": "invalid archive"})()
        with self.assertRaisesRegex(database_backup.DatabaseBackupError, "pg_restore falhou"):
            database_backup.prepare_backup_archive(
                "postgresql://db.example.test/alex_core_memory",
                180000,
                which=self.fake_which,
                run=invalid_restore,
            )

    def test_backup_enforces_download_size_limit(self):
        with patch.object(database_backup, "MAX_BACKUP_BYTES", 8):
            with self.assertRaisesRegex(database_backup.DatabaseBackupError, "512 MB"):
                database_backup.prepare_backup_archive(
                    "postgresql://db.example.test/alex_core_memory",
                    180000,
                    which=self.fake_which,
                    run=self.fake_run,
                )


if __name__ == "__main__":
    unittest.main()
