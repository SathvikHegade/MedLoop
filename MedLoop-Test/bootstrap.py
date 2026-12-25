"""Provision administrators through a private, authorised operator console."""

import argparse
import re
import secrets
import sys
from getpass import getpass

from db import account, connect, digest
from diagnostics import configure
from governance import audit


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
    if not operator or not tenant or not re.fullmatch(r"[a-z0-9][a-z0-9._-]{2,79}", login):
        parser.error("Check the operator, organisation and login.")
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email) or len(email) > 150:
        parser.error("Check the verified work email.")
    secret = getpass("New administrator password: ")
    if len(secret) < 14 or len(secret) > 200 or secret != getpass("Repeat password: "):
        parser.error("Use matching passwords with 14 to 200 characters.")
    if (
        input("Employment, identity and administrator authority verified? Type VERIFIED: ")
        != "VERIFIED"
    ):
        parser.error("Independent verification is required.")

    codes = [secrets.token_urlsafe(18) for _ in range(10)]
    with connect() as connection:
        connection.execute("select pg_advisory_xact_lock(913138)")
        if connection.execute(
            "select 1 from staff where lower(login)=%s or verified_email=%s",
            (login, email),
        ).fetchone():
            parser.error("An account already uses this identity.")
        if args.role == "org_admin":
            organisation = connection.execute(
                "select contact from organisations where name=%s and state='approved' for share",
                (tenant,),
            ).fetchone()
            if not organisation:
                parser.error("The organisation must have independent approval first.")
        elif connection.execute(
            "select 1 from organisations where lower(name)=lower(%s)", (tenant,)
        ).fetchone():
            parser.error("Use a separate platform administration organisation.")
        account(connection, tenant, args.role, login, secret)
        connection.execute(
            "update staff set verified_email=%s,require_factor=true where login=%s",
            (email, login),
        )
        for code in codes:
            connection.execute("insert into factors values(%s,%s)", (login, digest(code)))
        audit(connection, tenant, operator, "administrator provisioned", login)

    print("Account created with mandatory single-use verification factors.")
    if input("Ready to transfer the factors through a private channel? Type SHOW: ") == "SHOW":
        for code in codes:
            print(code)
        print("Each factor can be used once. Store privately and close this console.")
    else:
        print("Use the private factor recovery command before the first login.")


if __name__ == "__main__":
    configure("operator")
    try:
        main()
    except (OSError, ValueError):
        sys.exit("Provisioning failed. Check the private operator configuration.")
