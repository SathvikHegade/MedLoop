"""Twilio templates, verified contacts and signed delivery receipts for approved staging."""

import base64
import hashlib
import hmac
import json
import os
import re
from pathlib import Path
from urllib.parse import parse_qsl

from cryptography.fernet import Fernet, InvalidToken
from fastapi import APIRouter, HTTPException, Request
from starlette.concurrency import run_in_threadpool

from db import connect
from governance import require
from notification_settings import prepared_adapter
from provider_http import ProviderTransport
from settings import live_channel

HOOK = "/api/notification-hooks/twilio"
NUMBER = r"\+91[6-9][0-9]{9}"
MESSAGE_ID = r"(SM|MM)[a-fA-F0-9]{32}"
STATUS = {
    "accepted": "accepted",
    "queued": "accepted",
    "sending": "accepted",
    "sent": "accepted",
    "delivered": "delivered",
    "read": "delivered",
    "failed": "failed",
    "undelivered": "failed",
    "canceled": "failed",
}


def managed(name):
    path = Path(os.getenv(name, ""))
    if not path.is_absolute():
        raise ValueError("Managed file required")
    value = path.read_text(encoding="utf8").strip()
    if not value:
        raise ValueError("Missing managed value")
    return value


def approvals():
    # Operator approval binds each organisation to one service and exact template mappings.
    data = json.loads(managed("TWILIO_APPROVALS_FILE"))
    if not isinstance(data, dict) or not data:
        raise ValueError("Missing approvals")
    for tenant, entry in data.items():
        if (
            not tenant
            or not isinstance(entry, dict)
            or not isinstance(entry.get("templates"), dict)
        ):
            raise ValueError("Invalid approval")
        if not re.fullmatch(r"MG[0-9a-fA-F]{32}", entry.get("service", "")):
            raise ValueError("Invalid service")
        if not entry["templates"] or not all(
            re.fullmatch(r"HX[0-9a-fA-F]{32}", sid) for sid in entry["templates"].values()
        ):
            raise ValueError("Invalid approval")
    return data


def validate_configuration():
    try:
        if not re.fullmatch(r"AC[0-9a-fA-F]{32}", os.getenv("TWILIO_USER", "")):
            raise ValueError
        token = managed("TWILIO_SECRET_FILE")
        key = managed("CONTACT_KEY_FILE")
        if len(token) < 20 or token == key:
            raise ValueError
        Fernet(key)
        approvals()
    except (TypeError, ValueError, OSError):
        raise RuntimeError("Invalid managed messaging provider settings") from None


def contact_key():
    return managed("CONTACT_KEY_FILE").encode("ascii")


def seal(tenant, patient, number):
    return Fernet(contact_key()).encrypt(json.dumps([tenant, patient, number]).encode())


def destination(contact):
    import delivery_contacts

    try:
        clear = Fernet(contact_key()).decrypt(contact["sealed_destination"] or b"")
        tenant, patient, number = json.loads(clear)
    except (InvalidToken, TypeError, ValueError):
        raise ValueError("Invalid contact") from None
    if (tenant, patient) != (contact["tenant"], contact["patient"]) or not hmac.compare_digest(
        delivery_contacts.route(tenant, number), contact["route"]
    ):
        raise ValueError("Contact changed")
    return number


def callback_url(ref=""):
    return os.environ["PUBLIC_ORIGIN"] + HOOK + ("?ref=" + ref if ref else "")


def submit(c, tenant, ch, number, language, event, *, code=None, ref=""):
    if not live_channel(ch) or not re.fullmatch(NUMBER, number):
        raise ValueError("Channel unavailable")
    require(
        c.execute(
            "select 1 from organisations where name=%s and state='approved'", (tenant,)
        ).fetchone(),
        403,
    )
    adapter = prepared_adapter(c, tenant)
    approved = approvals().get(tenant)
    template = adapter.templates.get((ch, language, event))
    if (
        not approved
        or not template
        or adapter.account != os.getenv("TWILIO_USER")
        or adapter.messaging_service != approved["service"]
        or approved["templates"].get(f"{ch}/{language}/{event}") != template
    ):
        raise ValueError("Unapproved template")
    return adapter.submit(
        ProviderTransport("twilio"),
        ch,
        number,
        language,
        event,
        verified=event == "verify" or bool(ref),
        allowed=True,
        variables={"1": code} if code else None,
        status_callback=callback_url(ref) if ref else "",
    )


class VerificationFailure(HTTPException):
    """The previous challenge stays valid when the replacement submission fails."""


def send_code(c, tenant, ch, number, language, code):
    try:
        submit(c, tenant, ch, number, language, "verify", code=code)
    except (ValueError, TypeError, HTTPException):
        raise VerificationFailure(
            409, "Check the approved verification template and contact."
        ) from None
    except OSError:
        raise VerificationFailure(
            503, "Verification submission uncertain. Wait before retrying."
        ) from None


def deliver(c, job, contact, event):
    """The patient and job are locked, with submission_ref committed before this attempt."""
    try:
        mid = submit(
            c,
            job["tenant"],
            job["channel"],
            destination(contact),
            contact["language"],
            event,
            ref=job["submission_ref"],
        )
    except ConnectionRefusedError:
        return ("failed" if job["attempts"] >= 4 else "retry"), "Provider unavailable", None
    except (TimeoutError, OSError):
        return "unknown", "Check provider outcome", None
    except (TypeError, ValueError, HTTPException):
        return "failed", "Check approved template or destination", None
    return "accepted", None, mid


def signature(token, url, params):
    payload = url + "".join(key + params[key] for key in sorted(params))
    digest = hmac.new(token.encode(), payload.encode(), hashlib.sha1).digest()
    return base64.b64encode(digest).decode()


def opt_out(c, params):
    import delivery_contacts

    sender = params.get("From", "")
    ch = "whatsapp" if sender.startswith("whatsapp:") else "sms"
    number = sender.removeprefix("whatsapp:")
    require(live_channel(ch) and re.fullmatch(NUMBER, number), 422)
    require(
        params.get("OptOutType") == "STOP"
        or params.get("Body", "").strip().casefold() in ("stop", "ನಿಲ್ಲಿಸಿ"),
        422,
    )
    service = params.get("MessagingServiceSid")
    tenants = [t for t, entry in approvals().items() if entry["service"] == service]
    require(tenants, 403)
    for tenant in sorted(tenants):
        token = delivery_contacts.route(tenant, number)
        for row in c.execute(
            """select p.id from patients p join delivery_contacts d on d.patient=p.id and d.tenant=p.tenant
               where p.tenant=%s and d.route=%s order by p.id for update of p""",
            (tenant, token),
        ).fetchall():
            if delivery_contacts.contact(c, row["id"])["route"] == token:
                delivery_contacts.stop(c, row["id"], "phone", (ch,))


def apply_callback(params, ref):
    mid = params.get("MessageSid", "")
    require(re.fullmatch(MESSAGE_ID, mid), 422)
    status = params.get("MessageStatus") or params.get("SmsStatus") or ""
    inbound = not ref and status in ("", "received")
    if not inbound:
        require(status in STATUS and ref, 422)
    with connect() as c:
        key = mid + ":" + ("stop" if inbound else status)
        if not c.execute(
            """insert into message_callbacks(provider,event_key,message_id,state)
               values('twilio',%s,%s,%s) on conflict do nothing returning event_key""",
            (key, mid, "stop" if inbound else STATUS[status]),
        ).fetchone():
            return "duplicate"
        if inbound:
            opt_out(c, params)
            return "recorded"
        # The callback can arrive before the HTTP client gets the SID, or after a timeout.
        row = c.execute(
            """select * from outbox where submission_ref=%s and (provider_id is null or provider_id=%s)
               and state in ('leased','accepted','unknown','failed','delivered') for update""",
            (ref, mid),
        ).fetchone()
        require(row and live_channel(row["channel"]), 404)
        if row["state"] in ("failed", "delivered"):
            return "ignored"
        state = STATUS[status]
        c.execute(
            """update outbox set state=%s,provider_id=%s,receipt_time=clock_timestamp(),
               sent=coalesce(sent,now()),error_code=%s where id=%s""",
            (state, mid, "Delivery failed" if state == "failed" else None, row["id"]),
        )
        if row["parcel_ref"]:
            import parcels

            c.execute(
                """delete from delivery_review where ref=%s and channel=%s
                        and issue='Check provider outcome'""",
                (row["parcel_ref"], row["channel"]),
            )
            if state == "failed":
                parcels.issue(c, row["parcel_ref"], row["channel"], "Delivery failed")
        return "recorded"


def routes():
    router = APIRouter()

    @router.post(HOOK)
    async def twilio(request: Request):
        require(any(live_channel(ch) for ch in ("sms", "whatsapp")), 404)
        require(
            request.headers.get("content-type", "").split(";")[0].lower()
            == "application/x-www-form-urlencoded",
            415,
        )
        raw = bytearray()
        async for part in request.stream():
            require(len(raw) + len(part) <= 16384, 413)
            raw.extend(part)
        try:
            pairs = parse_qsl(
                raw.decode(),
                keep_blank_values=True,
                strict_parsing=True,
                errors="strict",
                max_num_fields=64,
            )
        except ValueError:
            raise HTTPException(422, "Invalid provider update") from None
        params = dict(pairs)
        require(len(params) == len(pairs), 422)
        ref = request.query_params.get("ref", "")
        require(not request.url.query or re.fullmatch(r"ref=[a-f0-9]{32}", request.url.query), 422)
        provided = request.headers.get("x-twilio-signature", "")
        require(
            provided.isascii()
            and params.get("AccountSid") == os.getenv("TWILIO_USER")
            and hmac.compare_digest(
                signature(managed("TWILIO_SECRET_FILE"), callback_url(ref), params), provided
            ),
            403,
            "Callback denied",
        )
        return await run_in_threadpool(apply_callback, params, ref)

    return router
