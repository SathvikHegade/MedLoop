"""Operator host only. No account secrets in argv or redirected output."""

import json
import os
import sys
from getpass import getpass

from account_delivery import directory
from accounts import ROLES, reviewer_key
from db import connect, digest
from settings import training


def main():
    if not sys.stdin.isatty() or not sys.stdout.isatty():
        sys.exit("Use a private interactive console.")
    if sys.argv[1:] == ["mail"] and training():
        mailbox = directory() / digest(getpass("Fictional work address: ").strip().lower())
        items = sorted(mailbox.glob("*.json"), key=lambda x: x.stat().st_mtime_ns, reverse=True)
        for f in items[:5]:
            record = json.loads(f.read_text(encoding="utf8"))
            print(record["event"], record["login"], record.get("link", ""))
        if not items:
            print("No messages yet.")
        return
    if sys.argv[1:] != ["review"]:
        sys.exit("Use review, or mail in training.")
    tenant = os.getenv("REVIEWER_TENANT", "")
    address = os.getenv("REVIEWER_ADDRESS", "")
    if not tenant or not address:
        sys.exit("An authenticated operator identity and organisation must be provisioned first.")
    print(
        "Only approve after independently verifying employment, organisation, work address and permitted role."
    )
    role = input("Authorised role for this review (clinic, pharmacy, ops): ").strip()
    if role not in ROLES:
        sys.exit("Unknown role.")
    with connect() as db:
        key = reviewer_key(db, tenant, address, role)
    print("Private 15-minute key for #review. Do not share or record it.")
    print(key)


if __name__ == "__main__":
    from diagnostics import configure

    configure("operator")
    main()
