"""Admin-only, offline identity provisioning. No credential in command arguments."""

import argparse
import secrets
import sys
from getpass import getpass

from accounts import audit, invalidate, notify_owner
from db import connect, digest, password
from diagnostics import configure

configure("operator")
parser = argparse.ArgumentParser()
parser.add_argument("action", choices=["disable", "revoke", "recover", "factors"])
parser.add_argument("login")
args = parser.parse_args()
if not sys.stdin.isatty() or not sys.stdout.isatty():
    sys.exit("Use an interactive private console")
with connect() as c:
    if not c.execute("select 1 from staff where login=%s for update", (args.login,)).fetchone():
        sys.exit("Unknown account")
    c.execute("delete from sessions where login=%s", (args.login,))
    invalidate(c, args.login)
    audit(c, "operator " + args.action, args.login)
    if args.action == "disable":
        c.execute("update staff set enabled=false where login=%s", (args.login,))
    if args.action == "recover":
        value = getpass("New password after identity verification: ")
        if len(value) < 14:
            sys.exit("Minimum 14 characters")
        c.execute(
            "update staff set password=%s where login=%s",
            (password(value, secrets.token_hex(16)), args.login),
        )
        notify_owner(c, args.login)
    if args.action in ("disable", "factors"):
        c.execute("delete from factors where login=%s", (args.login,))
    if args.action == "factors":
        c.execute("update staff set require_factor=true where login=%s", (args.login,))
        for _ in range(10):
            code = secrets.token_urlsafe(18)
            c.execute("insert into factors values(%s,%s)", (args.login, digest(code)))
            print(code)
