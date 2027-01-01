"""Create an operational PostgreSQL archive in an operator-managed private directory."""

import hashlib
import os
import subprocess
import sys
from pathlib import Path
from uuid import uuid4

from psycopg.conninfo import conninfo_to_dict

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "production"))

from db import connect  # noqa: E402
from settings import validate  # noqa: E402


def create_backup():
    validate()
    destination = Path(os.environ.get("MEDLOOP_BACKUP_DIR", ""))
    project = Path(__file__).resolve().parents[2] / "production"
    if not destination.is_absolute() or not destination.is_dir():
        raise ValueError("Provision an absolute private backup directory.")
    destination = destination.resolve()
    if destination.is_relative_to(project):
        raise ValueError("Backup storage must be outside the application directory.")

    source = conninfo_to_dict(os.environ["DATABASE_URL"])
    allowed = {
        "host": "PGHOST",
        "port": "PGPORT",
        "dbname": "PGDATABASE",
        "user": "PGUSER",
        "password": "PGPASSWORD",
        "sslmode": "PGSSLMODE",
        "sslrootcert": "PGSSLROOTCERT",
        "sslcert": "PGSSLCERT",
        "sslkey": "PGSSLKEY",
    }
    environment = dict(os.environ)
    for key in allowed.values():
        environment.pop(key, None)
    for key, value in source.items():
        if key not in allowed:
            raise ValueError("Unsupported backup connection option.")
        environment[allowed[key]] = value
    run = uuid4()
    archive = destination / (str(run) + ".dump")
    manifest = destination / (str(run) + ".sha256")
    with connect() as connection:
        connection.execute("insert into backup_runs(id,state) values(%s,'running')", (run,))

    try:
        # Exclusive creation prevents an accidental overwrite of an earlier archive.
        with archive.open("xb") as output:
            os.chmod(archive, 0o600)
            subprocess.run(
                ["pg_dump", "--format=custom", "--no-password"],
                env=environment,
                stdout=output,
                stderr=subprocess.PIPE,
                timeout=1800,
                check=True,
            )
            output.flush()
            os.fsync(output.fileno())
        subprocess.run(
            ["pg_restore", "--list", str(archive)],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            timeout=60,
            check=True,
        )
        checksum = hashlib.sha256()
        with archive.open("rb") as stream:
            for block in iter(lambda: stream.read(1024 * 1024), b""):
                checksum.update(block)
        digest = checksum.hexdigest()
        with manifest.open("x", encoding="ascii") as output:
            os.chmod(manifest, 0o600)
            output.write(digest + "  " + archive.name + "\n")
        with connect() as connection:
            connection.execute(
                """update backup_runs set state='complete',completed=now(),archive_sha=%s,
                archive_bytes=%s where id=%s""",
                (digest, archive.stat().st_size, run),
            )
    except Exception:
        with connect() as connection:
            connection.execute(
                "update backup_runs set state='failed',completed=now() where id=%s", (run,)
            )
        raise
    print("Backup archive and checksum created. Restore verification is a separate operation.")


if __name__ == "__main__":
    os.umask(0o077)
    try:
        create_backup()
    except Exception:
        sys.exit("Backup failed. Review the backup status through the private operator console.")
