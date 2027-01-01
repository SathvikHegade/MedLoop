"""Provider integration using disposable records and a transport with no network access."""

import json
import secrets

import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient
from psycopg.types.json import Jsonb

import channels
import delivery_channels
import messaging
import notices
from app import app
from db import connect
from provider_http import ProviderTransport
from service import tick
from test_delivery import begin, signed
from test_lifecycle import END, rows
from test_lifecycle import case as case

ACCOUNT = "AC" + "a" * 32
SERVICE = "MG" + "b" * 32
MOBILE = "+916000000000"


@pytest.fixture
def configured(case, tmp_path, monkeypatch):
    def arrange(ch):
        x = case.new()
        tick()
        clinic = signed(case.tenant + "clinic")
        templates = [
            dict(
                channel=ch, language="English", event=kind, content_sid="HX" + secrets.token_hex(16)
            )
            for kind in ("verify", "choice", "reminder", "confirmed", "pack", "dispatch")
        ]
        with connect() as c:
            c.execute(
                """insert into organisations
                (name,kind,contact,address,representative,registration,licence,proof,proof_hash,state)
                values(%s,'clinic','example@example.test','Synthetic','Staff','','','','','approved')""",
                (case.tenant,),
            )
            c.execute(
                """insert into communication_profiles
                (tenant,account_sid,messaging_service,templates,changed_by) values(%s,%s,%s,%s,%s)""",
                (case.tenant, ACCOUNT, SERVICE, Jsonb(templates), case.tenant + "clinic"),
            )
        monkeypatch.setenv("MEDLOOP_MODE", "staging")
        monkeypatch.setenv("EXTERNAL_COMMUNICATIONS", "approved")
        monkeypatch.setenv("DELIVERY_" + ch.upper(), "approved")
        monkeypatch.setenv("TWILIO_USER", ACCOUNT)
        monkeypatch.setenv("PUBLIC_ORIGIN", "https://testserver")
        approvals = {
            case.tenant: {
                "service": SERVICE,
                "templates": {
                    f"{ch}/English/" + item["event"]: item["content_sid"] for item in templates
                },
            }
        }
        for name, value in (
            ("TWILIO_SECRET_FILE", secrets.token_hex(24)),
            ("CONTACT_KEY_FILE", Fernet.generate_key().decode()),
            ("TWILIO_APPROVALS_FILE", json.dumps(approvals)),
        ):
            path = tmp_path / name
            path.write_text(value)
            monkeypatch.setenv(name, str(path))
        messaging.validate_configuration()
        calls = []

        def send(self, method, url, **kw):
            assert self.provider == "twilio" and method == "POST"
            calls.append(kw["data"])

            class Response:
                def raise_for_status(self):
                    pass

                def json(self):
                    return {"sid": "SM" + secrets.token_hex(16)}

            return Response()

        monkeypatch.setattr(ProviderTransport, "request", send)
        response = begin(clinic, x, ch, 0, MOBILE)
        assert response.status_code == 200, response.status_code
        assert MOBILE not in response.text and "destination" not in response.text
        assert calls[0]["To"] == ("whatsapp:" if ch == "whatsapp" else "") + MOBILE
        code = json.loads(calls[0]["ContentVariables"])["1"]
        base = f"/api/parcel/contacts/{x.p}/"
        verified = clinic.post(
            base + "verify", json=dict(code=code, revision=response.json()["revision"])
        )
        assert verified.is_success
        choices = clinic.post(
            base + "choices",
            json=dict(
                revision=verified.json()["revision"],
                language="English",
                sms=ch == "sms",
                whatsapp=ch == "whatsapp",
            ),
        )
        assert choices.is_success
        contact = rows("select * from delivery_contacts where patient=%s", x.p)[0]
        assert (
            contact["destination"] is None and MOBILE.encode() not in contact["sealed_destination"]
        )
        assert messaging.destination(contact) == MOBILE
        with pytest.raises(ValueError):
            messaging.destination({**contact, "patient": x.p + 1})
        return x, calls

    return arrange


def receipt(mid, ref="", valid=True, **params):
    url = messaging.callback_url(ref)
    data = dict(AccountSid=ACCOUNT, MessageSid=mid, **params)
    sig = messaging.signature(messaging.managed("TWILIO_SECRET_FILE"), url, data)
    return TestClient(app, base_url="https://testserver").post(
        url, data=data, headers={"X-Twilio-Signature": sig if valid else "invalid"}
    )


def job(x, kind="choice"):
    return rows(
        """select id,state,provider_id,submission_ref,attempts from outbox
        where patient=%s and template=%s order by id desc""",
        x.p,
        kind,
    )[0]


@pytest.mark.parametrize("ch", ["sms", "whatsapp"])
def test_signed_receipts_and_stop(configured, ch):
    x, calls = configured(ch)
    channels.drain()
    row = job(x)
    assert row["state"] == "accepted"
    assert calls[-1]["StatusCallback"] == messaging.callback_url(row["submission_ref"])
    assert "Body" not in calls[-1] and "ContentVariables" not in calls[-1]
    mid, ref = row["provider_id"], row["submission_ref"]
    assert receipt(mid, ref, False, MessageStatus="delivered").status_code == 403
    assert receipt(mid, "b" * 32, MessageStatus="delivered").status_code == 404
    assert receipt(mid, ref, MessageStatus="delivered").json() == "recorded"
    assert receipt(mid, ref, MessageStatus="delivered").json() == "duplicate"
    assert receipt(mid, ref, MessageStatus="sent").json() == "ignored"
    assert job(x)["state"] == "delivered"
    with connect() as c:
        notices.queue(c, x.p, "reminder")
    args = dict(From=calls[0]["To"], MessagingServiceSid=SERVICE, Body="STOP")
    incoming = "SM" + secrets.token_hex(16)
    assert receipt(incoming, **args).json() == "recorded"
    assert receipt(incoming, **args).json() == "duplicate"
    channels.drain()
    assert job(x, "reminder")["state"] == "suppressed" and len(calls) == 2


def test_retry_and_uncertain_outcomes(configured, monkeypatch):
    x, calls = configured("sms")

    def transient(*args, **kwargs):
        raise ConnectionRefusedError

    def timeout(*args, **kwargs):
        raise TimeoutError

    monkeypatch.setattr(ProviderTransport, "request", transient)
    channels.drain()
    assert job(x)["state"] == "retry"
    rows("update outbox set due_at=now() where id=%s returning id", job(x)["id"])
    monkeypatch.setattr(ProviderTransport, "request", timeout)
    channels.drain()
    channels.drain()
    row = job(x)
    assert row["state"] == "unknown" and row["attempts"] == 2
    assert receipt(
        "SM" + secrets.token_hex(16), row["submission_ref"], MessageStatus="delivered"
    ).is_success
    assert job(x)["state"] == "delivered"
    with connect() as c:
        notices.queue(c, x.p, "reminder")
    channels.claim()
    rows(
        "update outbox set lease_until=now()-interval '1 minute' where patient=%s returning id", x.p
    )
    channels.drain()
    assert job(x, "reminder")["state"] == "unknown"


def test_parcel_provider_and_missing_approval(configured, monkeypatch):
    x, calls = configured("whatsapp")
    with monkeypatch.context() as training:
        training.setenv("MEDLOOP_MODE", "training")
        order = x.item()
        x.act("pharmacy", "pack", order=order, text="Batch", expiry=END)
    delivery_channels.drain()
    delivery_channels.drain()
    row = rows("select * from outbox where patient=%s and parcel_event is not null", x.p)[0]
    assert row["state"] == "accepted" and len(calls) == 2
    assert receipt(
        row["provider_id"], row["submission_ref"], MessageStatus="undelivered"
    ).is_success
    assert (
        rows(
            "select issue from delivery_review where ref=%s and channel='whatsapp'",
            row["parcel_ref"],
        )[0]["issue"]
        == "Delivery failed"
    )
    monkeypatch.setenv("TWILIO_USER", "AC" + "b" * 32)
    channels.drain()
    assert job(x)["state"] == "failed" and len(calls) == 2


def test_disabled_hook_and_no_cross_site_exception():
    client = TestClient(app, base_url="https://testserver")
    assert client.post(messaging.HOOK).status_code == 404
    assert client.post(messaging.HOOK, headers={"origin": "https://other.test"}).status_code == 403
    assert client.post("/api/parcel/contacts/1/start", json={}).status_code == 403


def test_verification_timeouts_count_towards_rate_limit(configured, case, monkeypatch):
    x, _ = configured("sms")
    # Reuse the verified session setup from training; staging requires extra login factors.
    with monkeypatch.context() as training:
        training.setenv("MEDLOOP_MODE", "training")
        clinic = signed(case.tenant + "clinic")
    rev = rows("select revision from delivery_contacts where patient=%s", x.p)[0]["revision"]

    def timeout(*args, **kwargs):
        raise TimeoutError

    monkeypatch.setattr(ProviderTransport, "request", timeout)
    assert [begin(clinic, x, "sms", rev, MOBILE).status_code for _ in range(3)] == [503, 503, 429]
    assert (
        rows("select revision from delivery_contacts where patient=%s", x.p)[0]["revision"] == rev
    )
