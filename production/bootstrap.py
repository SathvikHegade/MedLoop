"""Provision administrators through a private authorised console."""

import argparse
import re
import secrets
import sys
from getpass import getpass

from db import account, connect, digest
from diagnostics import configure
from governance import audit


def provision(connection, role, operator, tenant, login, email, secret):
    if (
        role not in ("platform", "org_admin")
        or not operator
        or not 2 <= len(tenant) <= 100
        or not re.fullmatch(r"[a-z0-9][a-z0-9._-]{2,79}", login)
        or not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email)
        or len(email) > 150
        or not 14 <= len(secret) <= 200
    ):
        raise ValueError("Check administrator identity and password requirements.")
    connection.execute("select pg_advisory_xact_lock(913138)")
    if connection.execute(
        "select 1 from staff where lower(login)=%s or verified_email=%s",
        (login, email),
    ).fetchone():
        raise ValueError("An account already uses this identity.")
    if role == "platform":
        if connection.execute("select 1 from staff where role='platform'").fetchone():
            raise ValueError("Platform bootstrap is already complete.")
        if connection.execute(
            "select 1 from organisations where lower(name)=lower(%s)", (tenant,)
        ).fetchone():
            raise ValueError("Use a separate platform administration organisation.")
    elif not connection.execute(
        "select 1 from organisations where name=%s and state='approved' for share", (tenant,)
    ).fetchone():
        raise ValueError("Independent organisation approval is required.")
    account(connection, tenant, role, login, secret)
    connection.execute(
        "update staff set verified_email=%s,require_factor=true where login=%s", (email, login)
    )
    codes = [secrets.token_urlsafe(18) for _ in range(10)]
    for code in codes:
        connection.execute("insert into factors values(%s,%s)", (login, digest(code)))
    audit(connection, tenant, operator, "administrator provisioned", login)
    return codes


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("role", choices=("platform", "org_admin"))
    args = parser.parse_args()
    if not sys.stdin.isatty() or not sys.stdout.isatty():
        parser.error("Use a private interactive console.")
    operator = input("Authorised operator identity: ").strip()
    tenant = input("Exact organisation name: ").strip()
    login = input("New administrator login: ").strip().lower()
    email = input("Independently verified work email: ").strip().lower()
    secret = getpass("New administrator password: ")
    if secret != getpass("Repeat password: "):
        parser.error("Passwords must match.")
    if input("Identity and administrator authority checked? Type VERIFIED: ") != "VERIFIED":
        parser.error("Independent verification is required.")
    with connect() as connection:
        codes = provision(connection, args.role, operator, tenant, login, email, secret)
    print("Administrator created with mandatory one-use sign-in factors.")
    if input("Ready to store the private factors? Type SHOW: ") == "SHOW":
        for code in codes:
            print(code)
        print("Store privately and close this console.")
    else:
        print("Use the private factor recovery command before signing in.")


if __name__ == "__main__":
    configure("operator")
    try:
        main()
    except (OSError, ValueError):
        sys.exit("Provisioning failed. Check the private operator configuration.")
