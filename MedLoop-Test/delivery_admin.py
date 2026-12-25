"""Private training fixture console. No CLI phone or code arguments or HTTP inbox."""

import sys
from getpass import getpass

from db import connect
from delivery_contacts import CHANNELS, directory, route
from settings import training


def main():
    if not training() or not sys.stdin.isatty() or not sys.stdout.isatty():
        sys.exit("Private training terminal required.")
    tenant = input("Organisation: ").strip()
    phone = getpass("Fictional number: ").strip()
    channel = input("Channel (sms or whatsapp): ").strip()
    if channel not in CHANNELS:
        sys.exit("Unknown channel")
    box = route(tenant, phone)
    with connect() as c:
        if c.execute(
            """select 1 from delivery_contacts where route=%s and channel=%s
                    and deadline>now() and attempts<5""",
            (box, channel),
        ).fetchone():
            print("One-time code", (directory() / (box + "." + channel)).read_text())
        for msg in c.execute(
            """select content from parcel_inbox where route=%s and channel=%s
                  order by job desc limit 10""",
            (box, channel),
        ):
            print(msg["content"])


if __name__ == "__main__":
    from diagnostics import configure

    configure("operator")
    main()
