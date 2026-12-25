"""Provider contracts exercised with synthetic responses and no external network."""

import json
from hashlib import sha256
from hmac import new
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from db import connect
from providers import Twilio, payment_event, razorpay_order, shiprocket
from service import tick
from settings import validate
from test_lifecycle import case as case


class Transport:
    def __init__(self, body):
        self.body = body
        self.requests = []

    def post(self, url, **kwargs):
        self.requests.append((url, kwargs))
        return SimpleNamespace(raise_for_status=lambda: None, json=lambda: self.body)

    get = post


def test_approved_messaging_contract():
    sms = "HX" + "a" * 32
    transport = Transport({"sid": "SM" + "b" * 32})
    adapter = Twilio("AC" + "a" * 32, "MG" + "a" * 32, {("sms", "English", "reminder"): sms})
    for verified, allowed in [(False, True), (True, False)]:
        with pytest.raises(ValueError):
            adapter.submit(
                transport,
                "sms",
                "+910000000042",
                "English",
                "reminder",
                verified=verified,
                allowed=allowed,
            )
    assert transport.requests == []
    assert adapter.submit(
        transport,
        "sms",
        "+910000000042",
        "English",
        "reminder",
        verified=True,
        allowed=True,
    ).startswith("SM")
    _, call = transport.requests[0]
    assert call["timeout"] == 5
    assert call["data"]["ContentSid"] == sms
    assert set(call["data"]) == {"To", "MessagingServiceSid", "ContentSid"}


def test_courier_tracking_contract():
    shipment = {"awb_code": "SYN-42", "current_status": "IN TRANSIT"}
    transport = Transport({"tracking_data": {"shipment_track": [shipment], "etd": None}})
    assert shiprocket(transport, "SYN-42") == {
        "shipment": "SYN-42",
        "provider_status": "IN TRANSIT",
        "reported_eta": None,
    }
    with pytest.raises(ValueError, match="Shipment mismatch"):
        shiprocket(transport, "SYN-43")


def test_release_requires_tls_and_stays_closed(tmp_path, monkeypatch):
    config = tmp_path / "database"
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("MEDLOOP_MODE", "staging")
    monkeypatch.setenv("PUBLIC_ORIGIN", "https://deployment.example.invalid")
    monkeypatch.setenv("SESSION_COOKIE", "__Host-medloop")
    monkeypatch.setenv("DATABASE_URL_FILE", str(config))
    monkeypatch.setenv("DATABASE_URL", "")
    config.write_text("host=database.example.invalid dbname=fictional sslmode=require")
    with pytest.raises(RuntimeError, match="certificate and hostname"):
        validate()
    config.write_text(
        "host=database.example.invalid dbname=fictional sslmode=verify-full sslrootcert=system"
    )
    validate()
    monkeypatch.setenv("MEDLOOP_MODE", "production")
    with pytest.raises(RuntimeError, match="Production release locked"):
        validate()


def test_payment_replay_and_refunds(case):
    patient = case.new()
    tick()
    order = patient.item()
    receipt = "a" * 28
    payment = "pay_synthetic"
    transport = Transport(
        {"receipt": receipt, "currency": "INR", "amount": 12000, "id": "order_synthetic"}
    )
    ref = razorpay_order(transport, {"amount": 120, "status": "Reserved"}, receipt)
    key = b"synthetic-verification-only"
    with connect() as c:
        c.execute(
            "update payment_intents set provider='razorpay',external_id=%s where order_id=%s",
            (ref, order),
        )

    def event(event_id, kind, amount, entity, bad_signature=False):
        entity_type = kind.split(".")[0]
        body = {
            "event": kind,
            "payload": {
                entity_type: {
                    "entity": {
                        "id": entity,
                        "order_id": ref,
                        "payment_id": payment,
                        "amount": amount,
                        "status": kind.split(".")[1],
                        "currency": "INR",
                    }
                }
            },
        }
        raw = json.dumps(body).encode()
        signature = "invalid" if bad_signature else new(key, raw, sha256).hexdigest()
        with connect() as c:
            return payment_event(c, raw, signature, event_id, key)

    for kind, amount, bad_signature, expected in [
        ("payment.captured", 12000, True, 403),
        ("payment.captured", 100, False, 409),
    ]:
        with pytest.raises(HTTPException) as error:
            event("evt-invalid", kind, amount, payment, bad_signature)
        assert error.value.status_code == expected
    event("evt-failed", "payment.failed", 12000, "pay_first")
    event("evt-captured", "payment.captured", 12000, payment)
    event("evt-retried", "payment.captured", 12000, payment)
    event("evt-refund-1", "refund.processed", 3000, "rfnd_first")
    event("evt-refund-1", "refund.processed", 3000, "rfnd_first")
    with pytest.raises(HTTPException) as error:
        event("evt-refund-over", "refund.processed", 9001, "rfnd_over")
    assert error.value.status_code == 409
    event("evt-refund-2", "refund.processed", 9000, "rfnd_second")
    with connect() as c:
        assert c.execute(
            "select state,collected,refunded from payment_intents where order_id=%s",
            (order,),
        ).fetchone() == {"state": "refunded", "collected": 12000, "refunded": 12000}
        assert (
            c.execute(
                "select count(*) n from payment_events where order_id=%s",
                (order,),
            ).fetchone()["n"]
            == 4
        )
