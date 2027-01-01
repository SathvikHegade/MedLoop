"""Mount service-specific managed secrets privately, then start the selected process."""

import os
import sys
import tempfile
from pathlib import Path

from psycopg.conninfo import make_conninfo


def main():
    commands = {
        "api": ["serve.py", "--container"],
        "worker": ["service.py"],
        "migrate": ["staging_db.py", "migrate"],
    }
    if len(sys.argv) != 2 or sys.argv[1] not in commands:
        raise ValueError("Choose an approved service command")
    dsn_names = {
        "api": "MEDLOOP_API_DSN",
        "worker": "MEDLOOP_WORKER_DSN",
        "migrate": "MEDLOOP_MIGRATION_DSN",
    }
    secrets = {name: os.environ.pop(name, None) for name in dsn_names.values()}
    secret = secrets[dsn_names[sys.argv[1]]]
    if not secret:
        raise ValueError("The selected service database secret is missing")
    folder = Path(tempfile.mkdtemp(prefix="medloop-secrets-"))
    certificate = os.environ.pop("MEDLOOP_DATABASE_CA", "")
    if certificate:
        ca = folder / "database-ca.pem"
        ca.write_text(certificate, encoding="utf8")
        os.chmod(ca, 0o600)
        secret = make_conninfo(secret, sslrootcert=str(ca))
    path = folder / "database"
    storage_key = os.environ.pop("MEDLOOP_STORAGE_KEY", "")
    if storage_key:
        key_path = folder / "storage-key"
        key_path.write_text(storage_key, encoding="utf8")
        os.chmod(key_path, 0o600)
        os.environ["SUPABASE_STORAGE_KEY_FILE"] = str(key_path)
    with path.open("x", encoding="utf8") as output:
        os.chmod(path, 0o600)
        output.write(secret)
    os.environ["DATABASE_URL_FILE"] = str(path)
    os.execv(sys.executable, [sys.executable, "-B", *commands[sys.argv[1]]])


if __name__ == "__main__":
    try:
        main()
    except Exception:
        sys.exit("Cloud service startup failed. Check the managed configuration.")
