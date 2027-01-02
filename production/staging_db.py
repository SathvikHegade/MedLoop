"""Prepare the application-owned private schema and restricted runtime roles."""

import argparse
import os
import sys

from psycopg import sql

from db import connect, init
from settings import validate

ROLES = ("medloop_api", "medloop_worker")
APPEND_ONLY = {
    "governance",
    "order_history",
    "payment_events",
    "lot_journal",
    "phone_actions",
    "events",
    "consent_log",
    "account_audit",
    "delivery_choices",
    "parcel_events",
    "movements",
    "receipts",
    "virtual_transfers",
    "delivery_acceptances",
    "delivery_pickups",
    "message_callbacks",
}
WORKER_WRITES = {
    "patients",
    "documents",
    "items",
    "orders",
    "stock",
    "lot_reservations",
    "stock_lots",
    "payment_intents",
    "outbox",
    "sessions",
    "attempts",
    "delivery_limits",
    "heartbeat",
    "account_limits",
    "account_reviews",
    "account_jobs",
    "account_grants",
    "account_help",
    "staff_requests",
    "simulated_inbox",
    "parcel_inbox",
    "delivery_review",
    "parcels",
    "document_archive_jobs",
    "account_mail_delivery",
    "operational_alerts",
    "virtual_accounts",
    "financial_orders",
    "app_notifications",
    "delivery_qr",
}


def grant_runtime(connection, schema):
    if schema != "medloop_private":
        raise ValueError("Use the dedicated medloop_private schema")
    owned = connection.execute(
        """select 1 from pg_namespace where nspname=%s
        and pg_get_userbyid(nspowner)=current_user""",
        (schema,),
    ).fetchone()
    if not owned:
        raise ValueError("Run using the owner of the MedLoop private schema")
    tables = {
        row["tablename"]
        for row in connection.execute(
            "select tablename from pg_tables where schemaname=%s",
            (schema,),
        )
    }
    for role in ROLES:
        existing = connection.execute(
            "select rolsuper,rolcreatedb,rolcreaterole,rolbypassrls from pg_roles where rolname=%s",
            (role,),
        ).fetchone()
        if existing and any(existing.values()):
            raise ValueError("Runtime role has elevated privileges")
        if not existing:
            connection.execute(
                sql.SQL(
                    "create role {} login noinherit nosuperuser nocreatedb nocreaterole nobypassrls"
                ).format(sql.Identifier(role))
            )
        connection.execute(
            sql.SQL("revoke all on schema {} from public").format(sql.Identifier(schema))
        )
        connection.execute(
            sql.SQL("grant usage on schema {} to {}").format(
                sql.Identifier(schema), sql.Identifier(role)
            )
        )
        connection.execute(
            sql.SQL("revoke all on all tables in schema {} from {}").format(
                sql.Identifier(schema), sql.Identifier(role)
            )
        )
        connection.execute(
            sql.SQL("grant select on all tables in schema {} to {}").format(
                sql.Identifier(schema), sql.Identifier(role)
            )
        )
        # delivery_contacts.scope uses FOR SHARE, which needs UPDATE on one
        # column even though this join view is not updatable.
        connection.execute(
            sql.SQL("grant update (patient) on {}.delivery_scope to {}").format(
                sql.Identifier(schema), sql.Identifier(role)
            )
        )
        for table in sorted(tables):
            privileges = "SELECT"
            if (
                role == "medloop_api"
                or table in WORKER_WRITES
                or table in APPEND_ONLY
                or table.startswith("checkpoint")
            ):
                privileges += ", INSERT"
            if table not in APPEND_ONLY and (
                role == "medloop_api" or table in WORKER_WRITES or table.startswith("checkpoint")
            ):
                privileges += ", UPDATE, DELETE"
            connection.execute(
                sql.SQL("revoke all on table {}.{} from {}").format(
                    sql.Identifier(schema),
                    sql.Identifier(table),
                    sql.Identifier(role),
                )
            )
            connection.execute(
                sql.SQL("grant " + privileges + " on table {}.{} to {}").format(
                    sql.Identifier(schema),
                    sql.Identifier(table),
                    sql.Identifier(role),
                )
            )
        connection.execute(
            sql.SQL("grant usage,select on all sequences in schema {} to {}").format(
                sql.Identifier(schema),
                sql.Identifier(role),
            )
        )
        connection.execute(
            sql.SQL("revoke all on all functions in schema {} from public").format(
                sql.Identifier(schema)
            )
        )
        # Trigger functions run through their triggers. Runtime roles cannot invoke
        # arbitrary privileged database functions or create schema objects.
    for role in ("anon", "authenticated"):
        if connection.execute("select 1 from pg_roles where rolname=%s", (role,)).fetchone():
            connection.execute(
                sql.SQL("revoke all on schema {} from {}").format(
                    sql.Identifier(schema), sql.Identifier(role)
                )
            )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("migrate", "grants", "check"))
    args = parser.parse_args()
    validate()
    if os.getenv("DATABASE_SCHEMA") != "medloop_private":
        parser.error("Configure the dedicated private schema")
    if args.action == "migrate":
        init()
    with connect() as connection:
        if args.action in ("migrate", "grants"):
            grant_runtime(connection, "medloop_private")
        absent = connection.execute(
            """select count(*) n from (values ('patients'),('orders'),('outbox'),
            ('checkpoints'),('document_archive_jobs')) expected(name)
            where to_regclass('medloop_private.'||name) is null"""
        ).fetchone()["n"]
        if absent:
            raise RuntimeError("Required private application tables are missing")
    print(
        "Private schema preparation completed. Set runtime-role passwords through managed configuration."
    )


if __name__ == "__main__":
    try:
        main()
    except Exception:
        sys.exit("Private database preparation failed. Review the authorised owner configuration.")
