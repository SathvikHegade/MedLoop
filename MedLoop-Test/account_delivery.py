"""Private training mail drop. Never serialize a bearer link to the application DB."""

import json
import os
import secrets
from pathlib import Path
from urllib.parse import urlsplit

from db import digest
from settings import training


def directory():
    if not training() or not os.getenv("ACCOUNT_INBOX"):
        raise OSError("Delivery unavailable")
    root = Path(os.environ["ACCOUNT_INBOX"])
    if not root.is_absolute():
        raise OSError("Private directory required")
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    return root


def deliver(address, kind, login="", token=""):
    """Persist to a private spool before accepting the delivery request."""
    try:
        if not training():
            from mail_transport import enqueue

            return enqueue(address, kind, login, token)
        root = directory()
        origin = os.getenv("ACCOUNT_ORIGIN", "")
        if token:
            url = urlsplit(origin)
            if (
                url.scheme != "http"
                or url.hostname != "127.0.0.1"
                or not url.port
                or origin != f"http://127.0.0.1:{url.port}"
            ):
                return False
        mailbox = root / digest(address)
        mailbox.mkdir(mode=0o700, exist_ok=True)
        item = {"event": kind, "login": login}
        if token:
            item["link"] = origin + "/#" + kind + "/" + token
        path = mailbox / secrets.token_hex(20)
        with open(
            path, "x", encoding="utf8", opener=lambda name, flags: os.open(name, flags, 0o600)
        ) as f:
            json.dump(item, f)
        path.replace(path.with_suffix(".json"))
        return True
    except (ValueError, OSError):
        return False


def deliver_codes(address, login, codes):
    """Send authentication factors only to the verified account recipient."""
    try:
        if not training():
            from mail_transport import enqueue

            return enqueue(address, "verification codes", login, "", codes=codes)
        root = directory()
        mailbox = root / digest(address)
        mailbox.mkdir(mode=0o700, exist_ok=True)
        path = mailbox / secrets.token_hex(20)
        with open(
            path, "x", encoding="utf8", opener=lambda name, flags: os.open(name, flags, 0o600)
        ) as output:
            json.dump({"event": "verification codes", "login": login, "codes": codes}, output)
        path.replace(path.with_suffix(".json"))
        return True
    except (ValueError, OSError):
        return False
