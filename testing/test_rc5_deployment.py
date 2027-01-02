"""Deployment regressions using synthetic settings and an isolated schema."""

import os
import subprocess
import sys
from pathlib import Path

import pytest
from psycopg import sql

from cloud_entry import main as cloud_entry_main
from db import connect, init
from delivery_contacts import scope
from seed import seed
from serve import port
from settings import validate
from staging_db import APPEND_ONLY, grant_runtime
from test_access import web
from test_app import secret


@pytest.mark.parametrize(
    ("command", "secret_name", "target"),
    [
        ("api", "MEDLOOP_API_DSN", ["serve.py", "--container"]),
        ("worker", "MEDLOOP_WORKER_DSN", ["service.py"]),
        ("migrate", "MEDLOOP_MIGRATION_DSN", ["staging_db.py", "migrate"]),
    ],
)
def test_cloud_entry_uses_only_the_selected_database_role(
    monkeypatch, tmp_path, command, secret_name, target
):
    database_secrets = (
        "MEDLOOP_API_DSN",
        "MEDLOOP_WORKER_DSN",
        "MEDLOOP_MIGRATION_DSN",
    )
    for name in database_secrets:
        monkeypatch.setenv(name, "postgresql://" + name.lower() + ":synthetic@db.test/app")
    monkeypatch.setenv("MEDLOOP_DATABASE_CA", "")
    monkeypatch.setattr(sys, "argv", ["cloud_entry.py", command])
    monkeypatch.setattr("cloud_entry.tempfile.mkdtemp", lambda prefix: str(tmp_path))
    executed = []
    monkeypatch.setattr(
        "cloud_entry.os.execv", lambda executable, arguments: executed.append(arguments)
    )
    monkeypatch.setenv("DATABASE_URL_FILE", "original-test-value")

    cloud_entry_main()

    database_file = Path(os.environ["DATABASE_URL_FILE"])
    assert (
        database_file.read_text()
        == "postgresql://" + secret_name.lower() + ":synthetic@db.test/app"
    )
    assert all(name not in os.environ for name in database_secrets)
    assert executed == [[sys.executable, "-B", *target]]


@pytest.mark.parametrize(
    ("command", "missing_name"),
    [
        ("api", "MEDLOOP_API_DSN"),
        ("worker", "MEDLOOP_WORKER_DSN"),
        ("migrate", "MEDLOOP_MIGRATION_DSN"),
    ],
)
def test_cloud_entry_fails_closed_without_selected_database_role(
    monkeypatch, command, missing_name
):
    database_secrets = (
        "MEDLOOP_API_DSN",
        "MEDLOOP_WORKER_DSN",
        "MEDLOOP_MIGRATION_DSN",
    )
    for name in database_secrets:
        monkeypatch.setenv(name, "postgresql://synthetic:secret@db.test/app")
    monkeypatch.delenv(missing_name)
    monkeypatch.setattr(sys, "argv", ["cloud_entry.py", command])

    with pytest.raises(ValueError, match="database secret is missing"):
        cloud_entry_main()

    assert all(name not in os.environ for name in database_secrets)


@pytest.mark.parametrize("value", ["0", "65536", "abc", " 8000", "８０００"])
def test_port_rejects_invalid_configuration(monkeypatch, value):
    monkeypatch.setenv("PORT", value)
    with pytest.raises(RuntimeError, match="PORT"):
        port()


def test_platform_port_and_pool_validation(monkeypatch):
    monkeypatch.setenv("PORT", "10000")
    assert port() == 10000
    monkeypatch.setenv("DATABASE_SCHEMA", "invalid;schema")
    with pytest.raises(RuntimeError, match="DATABASE_SCHEMA"):
        validate()
    monkeypatch.setenv("DATABASE_SCHEMA", "public")
    monkeypatch.setenv("DB_POOL_MIN", "5")
    monkeypatch.setenv("DB_POOL_MAX", "4")
    with pytest.raises(RuntimeError, match="pool bounds"):
        validate()
    monkeypatch.setenv("DB_POOL_MAX", "5")
    monkeypatch.setenv("DATABASE_POOL_MODE", "transaction")
    with pytest.raises(RuntimeError, match="checkpoint"):
        validate()


def test_patient_sessions_are_training_only(monkeypatch):
    seed(secret)
    clinic = web()
    assert clinic.post("/api/login", json={"login": "clinic", "secret": secret}).is_success
    invitation = clinic.post(
        "/api/invite", json={"name": "RC5 synthetic", "language": "English"}
    ).json()
    patient = web()
    body = {"login": "", "secret": invitation["code"]}
    assert patient.post("/api/login", json=body).is_success
    monkeypatch.setenv("MEDLOOP_MODE", "test")
    assert patient.get("/api/work").status_code == 401
    assert web().post("/api/login", json=body).status_code == 401


def test_private_schema_keeps_checkpoint_and_runtime_permissions_scoped():
    assert os.getenv("TEST_EMPTY_DB") == "yes"
    init()
    with connect() as connection:
        public_count = connection.execute("select count(*) n from public.patients").fetchone()["n"]
    root = Path(__file__).resolve().parents[1] / "production"
    result = subprocess.run(
        [sys.executable, "-B", "db.py"],
        cwd=root,
        capture_output=True,
        timeout=60,
        env=dict(os.environ, DATABASE_SCHEMA="medloop_private"),
    )
    assert result.returncode == 0, "Private schema migration failed"
    with connect() as connection:
        assert connection.execute("select to_regclass('medloop_private.checkpoints') t").fetchone()[
            "t"
        ]
        assert (
            connection.execute("select count(*) n from medloop_private.patients").fetchone()["n"]
            == 0
        )
        assert (
            connection.execute("select count(*) n from public.patients").fetchone()["n"]
            == public_count
        )
        with connection.transaction(force_rollback=True):
            grant_runtime(connection, "medloop_private")
            for role in ("medloop_api", "medloop_worker"):
                assert connection.execute(
                    "select has_schema_privilege(%s,'medloop_private','usage') ok",
                    (role,),
                ).fetchone()["ok"]
                assert not connection.execute(
                    "select has_schema_privilege(%s,'medloop_private','create') ok",
                    (role,),
                ).fetchone()["ok"]
                # Exercise the actual locking query under each restricted login.
                with connection.transaction(force_rollback=True):
                    connection.execute("set local search_path = medloop_private, pg_catalog")
                    connection.execute(sql.SQL("set local role {}").format(sql.Identifier(role)))
                    assert scope(connection, "synthetic", 1, required=False) is None
                    assert not connection.execute(
                        "select has_table_privilege('delivery_scope','UPDATE') ok"
                    ).fetchone()["ok"]
                for table in APPEND_ONLY & {
                    "governance",
                    "order_history",
                    "movements",
                    "phone_actions",
                    "virtual_transfers",
                }:
                    assert not connection.execute(
                        "select has_table_privilege(%s,%s,'UPDATE,DELETE') ok",
                        (role, "medloop_private." + table),
                    ).fetchone()["ok"]
            assert connection.execute(
                "select has_table_privilege('medloop_worker','medloop_private.document_archive_jobs','UPDATE') ok"
            ).fetchone()["ok"]
            assert not connection.execute(
                "select has_table_privilege('medloop_worker','medloop_private.staff','INSERT') ok"
            ).fetchone()["ok"]
            for table in (
                "virtual_accounts",
                "financial_orders",
                "app_notifications",
                "delivery_qr",
            ):
                assert connection.execute(
                    "select has_table_privilege('medloop_worker',%s,'INSERT,UPDATE') ok",
                    ("medloop_private." + table,),
                ).fetchone()["ok"]
