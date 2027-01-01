"""Provider contracts. No credentials, live transport or automatic external submission."""

import hmac
import json
import re
from dataclasses import dataclass

from fastapi import HTTPException

from db import connect
from governance import require
from settings import training


@dataclass(frozen=True)
class Twilio:
    account: str
    messaging_service: str
    templates: dict

    def submit(
        self,
        transport,
        channel,
        number,
        language,
        kind,
        *,
        verified,
        allowed,
        variables=None,
        status_callback="",
    ):
        """Transport owns credentials. Only pre-approved, fixed content templates."""
        template = self.templates.get((channel, language, kind), "")
        if not (
            verified
            and allowed
            and channel in ("sms", "whatsapp")
            and language in ("English", "Kannada")
            and re.fullmatch(r"\+91\d{10}", number)
            and re.fullmatch("AC[0-9a-fA-F]{32}", self.account)
            and re.fullmatch("MG[0-9a-fA-F]{32}", self.messaging_service)
            and re.fullmatch("HX[0-9a-fA-F]{32}", template)
        ):
            raise ValueError("Unapproved template or route")
        to = ("whatsapp:" if channel == "whatsapp" else "") + number
        data = dict(To=to, MessagingServiceSid=self.messaging_service, ContentSid=template)
        if variables is not None:
            if not isinstance(variables, dict) or any(
                not isinstance(key, str) or not isinstance(value, str)
                for key, value in variables.items()
            ):
                raise ValueError("Invalid template variables")
            data["ContentVariables"] = json.dumps(variables, separators=(",", ":"))
        if status_callback:
            if not re.fullmatch(r"https://[^\s\"'<>]{8,300}", status_callback):
                raise ValueError("Approved callback address required")
            data["StatusCallback"] = status_callback
        result = transport.post(
            "https://api.twilio.com/2010-04-01/Accounts/" + self.account + "/Messages.json",
            data=data,
            timeout=5,
        )
        result.raise_for_status()
        response = result.json()
        mid = response.get("sid") if isinstance(response, dict) else None
        if not isinstance(mid, str) or not re.fullmatch(r"(SM|MM)[a-fA-F0-9]{32}", mid):
            raise TimeoutError("Unknown submission outcome")
        return mid


def shiprocket(transport, awb):
    """Read-only authenticated tracking. Never infer confirmed custody from tracking."""
    if not re.fullmatch(r"[a-zA-Z0-9-]{3,50}", awb):
        raise ValueError("Invalid shipment reference")
    response = transport.get(
        "https://apiv2.shiprocket.in/v1/external/courier/track/awb/" + awb, timeout=5
    )
    response.raise_for_status()
    tracking = response.json()["tracking_data"]
    first = tracking["shipment_track"][0]
    if str(first["awb_code"]) != awb:
        raise ValueError("Shipment mismatch")
    return {
        "shipment": awb,
        "provider_status": first["current_status"],
        "reported_eta": tracking.get("etd"),
    }


def razorpay_order(transport, order, reference):
    """Prepare an INR order from an authoritative reservation, outside the DB transaction."""
    amount = order["amount"]
    require(
        order["status"] == "Reserved"
        and type(amount) is int
        and amount > 0
        and re.fullmatch("[a-z0-9]{20,36}", reference),
        409,
    )
    payload = dict(receipt=reference, currency="INR", amount=amount * 100)
    resp = transport.post("https://api.razorpay.com/v1/orders", json=payload, timeout=5)
    resp.raise_for_status()
    obj = resp.json()
    require(
        all(obj.get(k) == v for k, v in payload.items())
        and re.fullmatch(r"order_[A-Za-z0-9]+", obj.get("id", "")),
        409,
    )
    return obj["id"]


def payment_event(c, raw, signature, event_id, key):
    require(
        16 <= len(key)
        and 0 < len(raw) <= 65536
        and re.fullmatch(r"[\w-]{3,100}", event_id)
        and signature.isascii()
        and hmac.compare_digest(hmac.digest(key, raw, "sha256").hex(), signature),
        403,
    )
    try:
        body = json.loads(raw)
        kind = body["event"]
        require(kind in ("payment.failed", "payment.captured", "refund.processed"), 422)
        refund = kind == "refund.processed"
        data = body["payload"]["refund" if refund else "payment"]["entity"]
        cents = data["amount"]
        require(
            type(cents) is int
            and cents > 0
            and data["currency"] == "INR"
            and data["status"] == kind.split(".")[1],
            422,
        )
        ref = data["payment_id"] if refund else data["order_id"]
        entity = data["id"]
        require(
            isinstance(ref, str)
            and isinstance(entity, str)
            and re.fullmatch("[A-Za-z0-9_]{3,80}", entity),
            422,
        )
    except (KeyError, TypeError, ValueError, RecursionError):
        raise HTTPException(422, "Invalid payment update") from None
    row = c.execute(
        """select * from payment_intents where provider='razorpay' and
        (case when %s then payment_ref else external_id end)=%s for update""",
        (refund, ref),
    ).fetchone()
    require(row, 404)
    oid = row["order_id"]
    prior = c.execute(
        """select * from payment_events where provider='razorpay' and
       (event_id=%s or (entity=%s and kind=%s))""",
        (event_id, entity, kind),
    ).fetchall()
    if prior:
        require(
            len(prior) == 1
            and (
                prior[0]["kind"],
                prior[0]["entity"],
                prior[0]["order_id"],
                prior[0]["amount_paise"],
            )
            == (kind, entity, oid, cents),
            409,
        )
        return {"received": True}
    if refund:
        require(
            row["state"] in ("collected", "partial_refund")
            and row["refunded"] + cents <= row["collected"],
            409,
        )
        state = "refunded" if row["refunded"] + cents == row["collected"] else "partial_refund"
        c.execute(
            "update payment_intents set state=%s,refunded=refunded+%s where order_id=%s",
            (state, cents, oid),
        )
    else:
        require(row["amount_paise"] == cents and row["state"] in ("pending", "failed"), 409)
        if kind == "payment.captured":
            c.execute(
                "update payment_intents set state='collected',payment_ref=%s,collected=%s where order_id=%s",
                (entity, cents, oid),
            )
        else:
            c.execute("update payment_intents set state='failed' where order_id=%s", (oid,))
    c.execute(
        """insert into payment_events(provider,event_id,entity,order_id,kind,amount_paise)
       values('razorpay',%s,%s,%s,%s,%s)""",
        (event_id, entity, oid, kind, cents),
    )
    return {"received": True}


def receive(raw, signature, event_id, secret):
    require(training() and secret, 404)
    with connect() as c:
        return payment_event(c, raw, signature, event_id, secret)
