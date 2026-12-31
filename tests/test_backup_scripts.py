"""Safety contracts for PostgreSQL backup and restore scripts."""
from pathlib import Path
import os
import stat
import subprocess
import tempfile
import textwrap
import unittest


ROOT = Path(__file__).resolve().parents[1]
SECRET_URL = "postgresql://backup-user:super-secret-password@db.example.test:5432/alex_core_memory?sslmode=require"
TARGET_URL = "postgresql://restore-user:other-secret@db.example.test:5432/alex_core_restore?sslmode=require"


def _write_executable(path, body):
    path.write_text(body, encoding="utf-8")
    path.chmod(path.stat().st_mode | stat.S_IEXEC)


class PostgresBackupScriptTests(unittest.TestCase):
    def test_backup_is_private_and_validates_the_dump(self):
        script = (ROOT / "scripts" / "backup_postgres.sh").read_text(encoding="utf-8")
        self.assertIn("umask 077", script)
        self.assertIn("pg_dump --no-owner --no-acl --format=custom", script)
        self.assertIn("pg_restore --list", script)
        self.assertIn("sha256sum", script)
        self.assertIn("run_with_pg_env.py", script)
        self.assertNotIn("echo $DATABASE_URL", script)
        self.assertNotIn('--dbname="$DATABASE_URL"', script)

    def test_restore_requires_confirmation_and_a_separate_empty_target(self):
        script = (ROOT / "scripts" / "restore_postgres.sh").read_text(encoding="utf-8")
        self.assertIn("RESTORE_TO_SEPARATE_EMPTY_DATABASE", script)
        self.assertIn("SOURCE_DATABASE_URL", script)
        self.assertIn("TARGET_DATABASE_URL", script)
        self.assertIn("target database is not empty", script)
        self.assertIn("--single-transaction", script)
        self.assertIn("run_with_pg_env.py", script)
        executable_lines = "\n".join(
            line for line in script.splitlines()
            if not line.lstrip().startswith("#")
        )
        self.assertNotIn("--clean", executable_lines)
        self.assertNotIn("--create", executable_lines)
        self.assertNotIn('psql "$SOURCE_DATABASE_URL"', executable_lines)
        self.assertNotIn('psql "$TARGET_DATABASE_URL"', executable_lines)
        self.assertNotIn('--dbname="$TARGET_DATABASE_URL"', executable_lines)

    def test_connection_helper_keeps_password_out_of_child_arguments(self):
        with tempfile.TemporaryDirectory() as raw_tmp:
            tmp = Path(raw_tmp)
            argv_log = tmp / "argv.log"
            env_log = tmp / "env.log"
            fake_client = tmp / "fake-client"
            _write_executable(fake_client, textwrap.dedent(f"""\
                #!/usr/bin/env bash
                printf '%s\\n' "$@" > "{argv_log}"
                printf 'PGPASSWORD=%s\\nPGDATABASE=%s\\nPGHOST=%s\\n' "$PGPASSWORD" "$PGDATABASE" "$PGHOST" > "{env_log}"
            """))
            env = os.environ.copy()
            env["DATABASE_URL"] = SECRET_URL
            completed = subprocess.run(
                ["python3", str(ROOT / "scripts" / "run_with_pg_env.py"), "DATABASE_URL", str(fake_client), "--format=custom"],
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(completed.returncode, 0, completed.stderr)
            argv_text = argv_log.read_text(encoding="utf-8")
            env_text = env_log.read_text(encoding="utf-8")
            self.assertNotIn("super-secret-password", argv_text)
            self.assertNotIn(SECRET_URL, argv_text)
            self.assertIn("--format=custom", argv_text)
            self.assertIn("PGPASSWORD=super-secret-password", env_text)
            self.assertIn("PGDATABASE=alex_core_memory", env_text)
            self.assertIn("PGHOST=db.example.test", env_text)
            self.assertNotIn("super-secret-password", completed.stdout)
            self.assertNotIn("super-secret-password", completed.stderr)

    def test_backup_script_dumps_without_putting_url_on_argv(self):
        with tempfile.TemporaryDirectory() as raw_tmp:
            tmp = Path(raw_tmp)
            bin_dir = tmp / "bin"
            bin_dir.mkdir()
            argv_log = tmp / "argv.log"
            _write_executable(bin_dir / "psql", textwrap.dedent(f"""\
                #!/usr/bin/env bash
                printf 'psql %s\\n' "$*" >> "{argv_log}"
                if [[ "$*" == *"server_version_num"* ]]; then
                  printf '180000\\n'
                  exit 0
                fi
                exit 1
            """))
            _write_executable(bin_dir / "pg_dump", textwrap.dedent(f"""\
                #!/usr/bin/env bash
                printf 'pg_dump %s\\n' "$*" >> "{argv_log}"
                if [[ "$*" == *"--version"* ]]; then
                  printf 'pg_dump (PostgreSQL) 18.1\\n'
                  exit 0
                fi
                outfile=""
                while [[ $# -gt 0 ]]; do
                  if [[ "$1" == "--file" ]]; then
                    outfile="$2"
                    shift 2
                    continue
                  fi
                  if [[ "$1" == --file=* ]]; then
                    outfile="${{1#--file=}}"
                    shift
                    continue
                  fi
                  shift
                done
                [[ -n "$outfile" ]] || exit 1
                printf 'custom-archive' > "$outfile"
            """))
            _write_executable(bin_dir / "pg_restore", textwrap.dedent("""\
                #!/usr/bin/env bash
                if [[ "$*" == *"--version"* ]]; then
                  printf 'pg_restore (PostgreSQL) 18.1\\n'
                  exit 0
                fi
                if [[ "$*" == *"--list"* ]]; then
                  printf 'TABLE public.alex_memories\\n'
                  exit 0
                fi
                exit 1
            """))
            env = os.environ.copy()
            env["PATH"] = str(bin_dir) + os.pathsep + env.get("PATH", "")
            env["DATABASE_URL"] = SECRET_URL
            env["BACKUP_DIR"] = str(tmp / "backups")
            completed = subprocess.run(
                ["bash", str(ROOT / "scripts" / "backup_postgres.sh")],
                cwd=tmp,
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(completed.returncode, 0, completed.stderr + completed.stdout)
            argv_text = argv_log.read_text(encoding="utf-8")
            self.assertNotIn("super-secret-password", argv_text)
            self.assertNotIn(SECRET_URL, argv_text)
            dumps = list((tmp / "backups").glob("alex-core-*.dump"))
            self.assertEqual(len(dumps), 1)
            self.assertTrue(dumps[0].with_suffix(".dump.sha256").is_file() or Path(str(dumps[0]) + ".sha256").is_file())
            self.assertNotIn("super-secret-password", completed.stdout)
            self.assertNotIn("super-secret-password", completed.stderr)

    def test_backup_script_refuses_old_client_tools(self):
        with tempfile.TemporaryDirectory() as raw_tmp:
            tmp = Path(raw_tmp)
            bin_dir = tmp / "bin"
            bin_dir.mkdir()
            _write_executable(bin_dir / "psql", textwrap.dedent("""\
                #!/usr/bin/env bash
                printf '180000\\n'
            """))
            _write_executable(bin_dir / "pg_dump", textwrap.dedent("""\
                #!/usr/bin/env bash
                printf 'pg_dump (PostgreSQL) 16.4\\n'
            """))
            _write_executable(bin_dir / "pg_restore", textwrap.dedent("""\
                #!/usr/bin/env bash
                printf 'pg_restore (PostgreSQL) 16.4\\n'
            """))
            env = os.environ.copy()
            env["PATH"] = str(bin_dir) + os.pathsep + env.get("PATH", "")
            env["DATABASE_URL"] = SECRET_URL
            env["BACKUP_DIR"] = str(tmp / "backups")
            completed = subprocess.run(
                ["bash", str(ROOT / "scripts" / "backup_postgres.sh")],
                cwd=tmp,
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertNotEqual(completed.returncode, 0)
            self.assertIn("cliente instalado é antigo", completed.stderr)

    def test_restore_script_refuses_identical_urls_without_connecting(self):
        env = os.environ.copy()
        env["BACKUP_FILE"] = str(ROOT / "scripts" / "backup_postgres.sh")
        env["SOURCE_DATABASE_URL"] = SECRET_URL
        env["TARGET_DATABASE_URL"] = SECRET_URL
        env["RESTORE_CONFIRM"] = "RESTORE_TO_SEPARATE_EMPTY_DATABASE"
        completed = subprocess.run(
            ["bash", str(ROOT / "scripts" / "restore_postgres.sh")],
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(completed.returncode, 2)
        self.assertIn("identical", completed.stderr)

    def test_restore_script_uses_libpq_env_and_refuses_nonempty_target(self):
        with tempfile.TemporaryDirectory() as raw_tmp:
            tmp = Path(raw_tmp)
            bin_dir = tmp / "bin"
            bin_dir.mkdir()
            argv_log = tmp / "argv.log"
            dump = tmp / "database.dump"
            dump.write_bytes(b"custom-archive")
            checksum = subprocess.check_output(["sha256sum", str(dump)], text=True).split()[0]
            (tmp / "database.dump.sha256").write_text(checksum + "\n", encoding="utf-8")
            _write_executable(bin_dir / "psql", textwrap.dedent(f"""\
                #!/usr/bin/env bash
                printf 'psql db=%s args=%s\\n' "$PGDATABASE" "$*" >> "{argv_log}"
                if [[ "$*" == *"current_database()"* ]]; then
                  printf '%s|127.0.0.1|5432\\n' "$PGDATABASE"
                  exit 0
                fi
                if [[ "$*" == *"pg_class"* ]]; then
                  printf '3\\n'
                  exit 0
                fi
                exit 1
            """))
            _write_executable(bin_dir / "pg_restore", textwrap.dedent(f"""\
                #!/usr/bin/env bash
                printf 'pg_restore %s\\n' "$*" >> "{argv_log}"
                if [[ "$*" == *"--list"* ]]; then
                  printf 'TABLE public.alex_memories\\n'
                  exit 0
                fi
                exit 1
            """))
            env = os.environ.copy()
            env["PATH"] = str(bin_dir) + os.pathsep + env.get("PATH", "")
            env["BACKUP_FILE"] = str(dump)
            env["SOURCE_DATABASE_URL"] = SECRET_URL
            env["TARGET_DATABASE_URL"] = TARGET_URL
            env["RESTORE_CONFIRM"] = "RESTORE_TO_SEPARATE_EMPTY_DATABASE"
            completed = subprocess.run(
                ["bash", str(ROOT / "scripts" / "restore_postgres.sh")],
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(completed.returncode, 2, completed.stderr + completed.stdout)
            self.assertIn("target database is not empty", completed.stderr)
            argv_text = argv_log.read_text(encoding="utf-8")
            self.assertNotIn("super-secret-password", argv_text)
            self.assertNotIn("other-secret", argv_text)
            self.assertNotIn(SECRET_URL, argv_text)
            self.assertNotIn(TARGET_URL, argv_text)


if __name__ == "__main__":
    unittest.main()
