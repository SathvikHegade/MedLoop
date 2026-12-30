"""Private durable mail spool and authenticated TLS transport."""

import json
import os
import re
import secrets
import smtplib
import ssl
import time
from email.message import EmailMessage
from pathlib import Path

from db import connect, digest
from settings import training


def configured():
    return (
        not training()
        and os.getenv("ACCOUNT_EMAIL") == "smtp"
        and os.getenv("EXTERNAL_COMMUNICATIONS") == "approved"
    )


def spool():
    folder = Path(os.getenv("ACCOUNT_MAIL_DIR", ""))
    if not folder.is_absolute() or not folder.is_dir():
        raise OSError("A managed private mail directory is required")
    folder = folder.resolve()
    if folder.is_relative_to(Path(__file__).resolve().parent):
        raise OSError("Mail storage must be outside the application directory")
    return folder


def enqueue(address, kind, login, token, codes=None):
    if not configured():
        return False
    if (
        kind
        not in (
            "activate",
            "reset",
            "password changed",
            "organisation-verify",
            "verification codes",
        )
        or not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", address)
        or len(address) > 150
        or (
            kind not in ("password changed", "verification codes")
            and not re.fullmatch(r"[\w-]{48}", token)
        )
    ):
        return False
    if kind == "verification codes" and (
        not isinstance(codes, list)
        or len(codes) != 10
        or any(not re.fullmatch(r"[A-Za-z0-9_-]{24}", code) for code in codes)
    ):
        return False
    root = spool()
    identifier = secrets.token_hex(24)
    path = root / (identifier + ".writing")
    with path.open("x", encoding="utf8") as output:
        os.chmod(path, 0o600)
        json.dump(
            dict(
                address=address,
                kind=kind,
                login=login,
                token=token,
                codes=codes,
                created=time.time(),
            ),
            output,
        )
        output.flush()
        os.fsync(output.fileno())
    path.rename(path.with_suffix(".pending"))
    return True


def eligible(message):
    with connect() as connection:
        if message["kind"] == "verification codes":
            return bool(
                connection.execute(
                    """select 1 from staff_requests r join account_grants g on g.application=r.id
                   where r.login=%s and r.email=%s and r.state='invited' and r.factor_hashes=%s
                   and g.purpose='activate' and g.revoked is null and g.consumed is null and g.deadline>clock_timestamp()""",
                    (
                        message["login"],
                        message["address"],
                        [digest(code) for code in message["codes"]],
                    ),
                ).fetchone()
            )
        if message["kind"] == "organisation-verify":
            return bool(
                connection.execute(
                    """select 1 from organisation_owners e join organisations o on o.name=e.organisation
                   where e.challenge_hash=%s and e.login=%s and o.contact=%s
                   and e.verified is null and e.expires>clock_timestamp()""",
                    (digest(message["token"]), message["login"], message["address"]),
                ).fetchone()
            )
        if message["token"]:
            return bool(
                connection.execute(
                    """select 1 from account_grants where hash=%s and login=%s and purpose=%s
                and recipient_hash=%s and consumed is null and revoked is null
                and deadline>clock_timestamp()""",
                    (
                        digest(message["token"]),
                        message["login"],
                        message["kind"],
                        digest(message["address"]),
                    ),
                ).fetchone()
            )
        return bool(
            connection.execute(
                "select 1 from staff where login=%s and verified_email=%s",
                (message["login"], message["address"]),
            ).fetchone()
        )


def send(message):
    mail = EmailMessage()
    mail["From"] = os.environ["SMTP_FROM"]
    mail["To"] = message["address"]
    mail["Subject"] = {
        "verification codes": "Your private MedLoop sign-in codes",
        "organisation-verify": "Verify your MedLoop organisation contact",
        "activate": "Activate your MedLoop staff account",
        "reset": "Reset your MedLoop password",
        "password changed": "Your MedLoop password changed",
    }[message["kind"]]
    if message["kind"] == "verification codes":
        text = (
            "Store these private one-use codes safely. Use one during activation and one for each sign-in.\n\n"
            + "\n".join(message["codes"])
        )
    elif message["token"]:
        link = os.environ["PUBLIC_ORIGIN"] + "/#" + message["kind"] + "/" + message["token"]
        text = (
            "Use this private link within 30 minutes to verify your contact.\n\n" + link
            if message["kind"] == "organisation-verify"
            else "Use this private link within 15 minutes. Your separate verification code "
            "is required for activation.\n\n"
            + link
            + "\n\nIf you did not request this, contact your organisation administrator."
        )
    else:
        text = "Your MedLoop password changed. Contact your organisation administrator if you did not request this."
    mail.set_content(text)
    password = Path(os.environ["SMTP_PASSWORD_FILE"]).read_text().strip()
    with smtplib.SMTP_SSL(
        os.environ["SMTP_HOST"],
        int(os.getenv("SMTP_PORT", "465")),
        timeout=10,
        context=ssl.create_default_context(),
    ) as client:
        client.login(os.environ["SMTP_USER"], password)
        rejected = client.send_message(mail)
        if rejected:
            raise OSError("Mail submission refused")


def drain():
    if not configured():
        return
    for path in sorted(spool().glob("*.pending"))[:25]:
        try:
            message = json.loads(path.read_text(encoding="utf8"))
            age = time.time() - message["created"]
            if age < 5:
                continue
            if not eligible(message):
                if age > 900:
                    path.unlink()
                continue
            claimed = path.with_suffix(".sending")
            path.rename(claimed)
        except FileNotFoundError:
            continue
        identifier = digest(path.stem)
        # Commit the uncertain state before network access. A crash cannot trigger a replay.
        with connect() as connection:
            inserted = connection.execute(
                """insert into account_mail_delivery(id,state) values(%s,'unknown')
                on conflict do nothing returning id""",
                (identifier,),
            ).fetchone()
        if not inserted:
            continue
        try:
            send(message)
        except (OSError, smtplib.SMTPException, ValueError):
            # Keep the private .sending record for authorised reconciliation.
            continue
        with connect() as connection:
            connection.execute(
                "update account_mail_delivery set state='accepted',updated=now() where id=%s",
                (identifier,),
            )
        claimed.unlink()
