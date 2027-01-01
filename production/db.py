import hashlib
import os
import secrets
from functools import lru_cache
from pathlib import Path

from psycopg import sql
from psycopg.conninfo import make_conninfo
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

from settings import training, validate


def connection_options():
    schema = os.getenv("DATABASE_SCHEMA", "public")
    return f"-c timezone=Asia/Kolkata -c statement_timeout=15000 -c search_path={schema},pg_catalog"


def checkpoint_connection():
    return make_conninfo(os.environ["DATABASE_URL"], options=connection_options())


@lru_cache(maxsize=1)
def pool():
    validate()
    return ConnectionPool(
        os.environ["DATABASE_URL"],
        open=True,
        min_size=int(os.getenv("DB_POOL_MIN", "1")),
        max_size=int(os.getenv("DB_POOL_MAX", "10")),
        timeout=5,
        max_waiting=40,
        kwargs=dict(row_factory=dict_row, options=connection_options()),
    )


def connect():
    return pool().connection()


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def password(value, salt):
    return (
        salt
        + ":"
        + hashlib.scrypt(
            value.encode(), salt=salt.encode(), n=32768, r=8, p=1, maxmem=67108864
        ).hex()
    )


def account(db, tenant, role, login, secret):
    if len(secret) < 14:
        raise ValueError("Use at least 14 characters")
    db.execute(
        "insert into staff(login,tenant,role,password) values(%s,%s,%s,%s)",
        (login, tenant, role, password(secret, secrets.token_hex(16))),
    )


def init():
    validate()
    from langgraph.checkpoint.postgres import PostgresSaver

    with connect() as db:
        db.execute("select pg_advisory_xact_lock(913137)")
        schema = os.getenv("DATABASE_SCHEMA", "public")
        if schema != "public":
            db.execute(sql.SQL("create schema if not exists {}").format(sql.Identifier(schema)))
        db.execute(
            "create table if not exists migrations(name text primary key,sha text not null, applied timestamptz default now())"
        )
        root = Path(__file__).parent
        for path in [root / "schema.sql", *sorted((root / "migrations").glob("*.sql"))]:
            content = path.read_text(encoding="utf8")
            applied = db.execute(
                "select sha from migrations where name=%s", (path.name,)
            ).fetchone()
            if applied:
                if applied["sha"] != digest(content):
                    raise RuntimeError("Changed migration: " + path.name)
                continue
            db.execute(content)
            if path.name == "002_access.sql" and training():
                # Only the known demo accounts are eligible for automatic upgrade.
                db.execute("""insert into assignments(tenant,patient,login,role,granted_by)
                  select p.tenant,p.id,s.login,s.role,'demo upgrade' from patients p
                  join staff s using(tenant) where p.tenant='Indiranagar' and s.role=s.login""")
                if os.getenv("DEMO_SECRET"):
                    for index in range(8):
                        db.execute(
                            "update patients set reusable_demo=true where tenant='Indiranagar' and access_hash=%s",
                            (digest(os.environ["DEMO_SECRET"] + str(index)),),
                        )
            db.execute(
                "insert into migrations(name,sha) values(%s,%s)", (path.name, digest(content))
            )
    with PostgresSaver.from_conn_string(checkpoint_connection()) as saver:
        saver.setup()


if __name__ == "__main__":
    import getpass
    import sys

    from diagnostics import configure

    configure("migrate")
    init()
    if len(sys.argv) > 1:
        tenant, role, login = sys.argv[1:]
        with connect() as db:
            account(db, tenant, role, login, getpass.getpass("Staff password: "))
