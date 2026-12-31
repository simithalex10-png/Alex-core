#!/usr/bin/env python3
"""Run a PostgreSQL client with libpq environment variables.

The connection URL is read from a named environment variable and never placed
on the child process command line.
"""
from pathlib import Path
import os
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import database_backup  # noqa: E402


def main(argv):
    if len(argv) < 3 or argv[1] in ("-h", "--help"):
        print(
            "Uso: run_with_pg_env.py VAR_DA_URL comando [argumentos...]",
            file=sys.stderr,
        )
        return 2
    variable_name = argv[1]
    command = argv[2:]
    database_url = os.environ.get(variable_name, "").strip()
    if not database_url:
        print(variable_name + " não está definida.", file=sys.stderr)
        return 2
    try:
        environment = database_backup._connection_environment(database_url)
    except database_backup.DatabaseBackupError as exc:
        print(str(exc), file=sys.stderr)
        return 2
    os.execvpe(command[0], command, environment)
    return 127


if __name__ == "__main__":
    sys.exit(main(sys.argv))
