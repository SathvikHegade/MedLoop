"""D01–D08. Local fictional recipients only, never a real phone network."""

import json
import secrets
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from threading import Barrier

import pytest
from fastapi.testclient import TestClient

import delivery_channels as jobs
import delivery_contacts as contacts
from app import app
from db import account, connect
from delivery_api import sign
from delivery_text import AREAS, COPY, compose, segments, stamp
from service import tick
from test_app import client, secret
from test_lifecycle import END, rows
from test_lifecycle import case as case


def test_d02_default_off(case):
    x = case.new()
    clinic = client(case.tenant + "clinic")
    info = clinic.get(f"/api/{x.p}/details").json()
    assert "delivery_contact" in info
    assert not info["delivery_contact"]["sms"] and not info["delivery_contact"]["whatsapp"]
    assert rows("select messaging from patients where id=%s", x.p)[0]["messaging"]


PHONE = "+910000000042"


def configuration(monkeypatch, path):
    monkeypatch.setenv("DELIVERY_PRIVATE_DIR", str(path))
    for ch in contacts.CHANNELS:
        monkeypatch.setenv("DELIVERY_" + ch.upper(), "simulate")


@pytest.fixture(autouse=True)
def private(monkeypatch, tmp_path):
    configuration(monkeypatch, tmp_path)


def signed(login=None):
    c = TestClient(
        app,
        base_url="https://testserver",
        headers={"x-medloop": "1"},
        client=(secrets.token_hex(8), 123),
    )
    if login:
        assert c.post("/api/login", json={"login": login, "secret": secret}).status_code == 200
    return c


def begin(c, x, channel, rev, phone=PHONE):
    return c.post(
        f"/api/parcel/contacts/{x.p}/start",
        json=dict(mobile=phone, requested=True, channel=channel, revision=rev),
    )


def proof(c, x, ch, rev, t, phone=PHONE):
    code = (contacts.directory() / (contacts.route(t, phone) + "." + ch)).read_text()
    return c.post(f"/api/parcel/contacts/{x.p}/verify", json={"code": code, "revision": rev})


def permissions(case, x, channels, lang="English", phone=PHONE):
    clinic = signed(case.tenant + "clinic")
    rev = clinic.get(f"/api/{x.p}/details").json()["delivery_contact"]["revision"]
    for ch in channels:
        result = begin(clinic, x, ch, rev, phone)
        assert result.status_code == 200
        ok = proof(clinic, x, ch, result.json()["revision"], case.tenant, phone)
        assert ok.status_code == 200
        rev = ok.json()["revision"]
    if channels:
        reply = clinic.post(
            f"/api/parcel/contacts/{x.p}/choices",
            json=dict(
                language=lang, sms="sms" in channels, whatsapp="whatsapp" in channels, revision=rev
            ),
        )
        assert reply.is_success
        return reply.json()


def packed(case, enabled=("sms", "whatsapp"), packs=1):
    x = case.new()
    tick()
    permissions(case, x, enabled)
    if packs == 2:
        x.item("edit", quantity=2, slot="Evening")
    o = x.item()
    x.act("pharmacy", "pack", order=o, text="Synthetic", expiry=END)
    return x, o, rows("select ref from parcels where order_id=%s", o)[0]["ref"]


def info(ref):
    return rows("select * from parcels where ref=%s", ref)[0]


def cmd(c, ref, action, **kw):
    return c.post(
        "/api/parcel/dispatch/" + ref, json=dict(action=action, expected=info(ref)["latest"], **kw)
    )


def now():
    return datetime.now(timezone.utc)


def observation(area="Domlur", minutes=1, delay=False):
    n = now()
    return dict(
        area=area,
        observed=(n - timedelta(minutes=minutes)).isoformat(),
        eta=(n + timedelta(minutes=22)).isoformat(),
        delayed=delay,
    )


def messages(ref):
    return rows(
        """select i.* from parcel_inbox i join outbox b on i.job=b.id where b.parcel_ref=%s order by job""",
        ref,
    )


def test_training_qr_partial_and_settlement(case):
    _, order, ref = packed(case, enabled=(), packs=2)
    ops, pharmacy = [signed(case.tenant + role) for role in ("ops", "pharmacy")]
    payer = signed()
    path = "/api/delivery-payment/order/" + ref
    assert ops.post(path, json={"packs": 1}).status_code == 409
    assert cmd(ops, ref, "dispatch").is_success
    assert pharmacy.post(path, json={"packs": 1}).status_code == 403
    original = ops.post(path, json={"packs": 2}).json()
    assert original["amount_paise"] == 24000
    quote = ops.post(path, json={"packs": 1}).json()
    assert quote["amount_paise"] == 12000
    assert ops.post(path, json={"packs": 1}).json() == quote
    checkout = "/api/delivery-payment/checkout/"
    assert payer.post(checkout + original["token"], json={}).status_code == 409
    assert cmd(ops, ref, "partial", reason="returned").status_code == 409
    preview = payer.get(checkout + quote["token"]).json()
    assert preview == dict(packs=1, amount_paise=12000, state="pending")
    for _ in range(2):
        assert payer.post(checkout + quote["token"], json={}).json()["state"] == "paid"
    assert cmd(ops, ref, "deliver").status_code == 409
    assert cmd(ops, ref, "partial", reason="returned").is_success
    assert rows("select collected from receipts where order_id=%s", order) == [{"collected": 120}]
    assert payer.get(checkout + quote["token"]).json()["state"] == "applied"
    settlement = "/api/delivery-payment/settlements"
    assert ops.get(settlement).status_code == 403
    assert pharmacy.get(settlement).json()[0]["amount_paise"] == 12000
    payout = settlement + "/" + str(order)
    assert (
        pharmacy.post(payout, json=dict(courier_paise=12001, platform_paise=0)).status_code == 422
    )
    for _ in range(2):
        assert pharmacy.post(payout, json=dict(courier_paise=1500, platform_paise=500)).is_success
    assert pharmacy.post(payout, json=dict(courier_paise=0, platform_paise=0)).status_code == 409
    saved = pharmacy.get(settlement).json()[0]
    assert saved["amount_paise"] - saved["courier_paise"] - saved["platform_paise"] == 10000


def test_training_qr_refund_and_retry(case):
    _, order, ref = packed(case, enabled=())
    ops = signed(case.tenant + "ops")
    payer = signed()
    assert cmd(ops, ref, "dispatch").is_success
    path = "/api/delivery-payment/order/" + ref
    token = ops.post(path, json={"packs": 1}).json()["token"]
    checkout = "/api/delivery-payment/checkout/" + token
    assert payer.post(checkout, json={}).json()["state"] == "paid"
    assert cmd(ops, ref, "fail", reason="unavailable").is_success
    assert payer.get(checkout).json()["state"] == "refunded"
    assert payer.post(checkout, json={}).status_code == 409
    assert not rows("select 1 from receipts where order_id=%s", order)
    assert cmd(ops, ref, "retry").is_success
    assert ops.post(path, json={"packs": 1}).json()["token"] != token


def states(ref):
    return {
        r["channel"]: r["state"]
        for r in rows("select channel,state from outbox where parcel_event=%s", info(ref)["latest"])
    }


def hook(t, provider, data, bad=False):
    raw = json.dumps(data).encode()
    ts = str(int(time.time()))
    desk = t + "ops" if provider == "courier" else ""
    headers = {
        "x-tenant": t,
        "x-desk": desk,
        "x-sent-at": ts,
        "x-signature": "bad" if bad else sign(t, provider, ts, raw, desk),
    }
    return signed().post("/api/parcel/hooks/" + provider, headers=headers, content=raw)


def payload(**kw):
    return dict(event_id=secrets.token_hex(10), occurred=now().isoformat(), **kw)


def test_d01_two_direct_updates(case):
    x, o, ref = packed(case)
    jobs.drain()
    assert len(messages(ref)) == 2
    assert all("Ready for collection" in m["content"] for m in messages(ref))
    ops = signed(case.tenant + "ops")
    report = observation()
    assert cmd(ops, ref, "dispatch", report=report).is_success
    assert states(ref) == {"sms": "queued", "whatsapp": "queued"}
    jobs.drain()
    sent = messages(ref)[-2:]
    assert {m["channel"] for m in sent} == {"sms", "whatsapp"}
    assert sent[0]["content"] == sent[1]["content"]
    for s in (
        ref,
        "Domlur",
        stamp(datetime.fromisoformat(report["observed"])),
        stamp(datetime.fromisoformat(report["eta"])),
    ):
        assert s in sent[0]["content"]
    assert not rows("select id from outbox where parcel_ref=%s and body<>''", ref)
    assert not rows("select 1 from sessions where patient=%s", x.p)
    assert not rows("select 1 from delivery_contacts where route=%s", PHONE)


def test_d02_eligibility(case):
    for selected in [[], ["sms"], ["whatsapp"]]:
        x, o, ref = packed(case, selected)
        jobs.drain()
        assert [m["channel"] for m in messages(ref)] == selected
    x, o, ref = packed(case)
    clinic = signed(case.tenant + "clinic")
    rev = contacts_rev(x)
    response = begin(clinic, x, "sms", rev, PHONE[:-1] + "3")
    assert response.is_success
    rev = response.json()["revision"]
    assert not response.json()["sms"] and not response.json()["whatsapp"]
    assert (
        clinic.post(
            f"/api/parcel/contacts/{x.p}/choices",
            json=dict(language="English", sms=True, whatsapp=False, revision=rev),
        ).status_code
        == 409
    )
    jobs.drain()
    assert not messages(ref)
    assert set(states(ref).values()) == {"suppressed"}
    roll = payload(mobile=PHONE, command="STOP")
    assert hook(case.tenant, "sms", roll).is_success
    assert hook(case.tenant, "sms", roll).json() == "duplicate"
    assert not rows("select 1 from delivery_contacts where tenant=%s and sms", case.tenant)
    assert rows("select 1 from delivery_contacts where tenant=%s and whatsapp", case.tenant)


def contacts_rev(x):
    return rows("select revision from delivery_contacts where patient=%s", x.p)[0]["revision"]


def test_d02_otp_and_withdrawal(case):
    x = case.new()
    clinic = signed(case.tenant + "clinic")
    r = begin(clinic, x, "sms", 0)
    rev = r.json()["revision"]
    url = f"/api/parcel/contacts/{x.p}/verify"
    actual = (contacts.directory() / (contacts.route(case.tenant, PHONE) + ".sms")).read_text()
    wrong = "111111" if actual != "111111" else "222222"
    for _ in range(5):
        assert clinic.post(url, json=dict(revision=rev, code=wrong)).status_code == 400
    assert proof(clinic, x, "sms", rev, case.tenant).status_code == 400
    rev = begin(clinic, x, "sms", rev).json()["revision"]
    rows("update delivery_contacts set deadline=now() where patient=%s returning revision", x.p)
    assert proof(clinic, x, "sms", rev, case.tenant).status_code == 400
    rev = begin(clinic, x, "sms", rev).json()["revision"]
    assert begin(clinic, x, "sms", rev).status_code == 429
    y, o, ref = packed(case, ["whatsapp"])
    y.act("patient", "withdraw")
    jobs.drain()
    assert messages(ref) == [] and states(ref) == {"whatsapp": "suppressed"}


def test_d03_boundaries(case):
    x, o, ref = packed(case)
    with connect() as c:
        for t, role, prefix in [
            ("OtherDelivery", "ops", "foreign"),
            (case.tenant, "ops", "unassigned"),
            (case.tenant, "pharmacy", "unrelated"),
        ]:
            account(c, t, role, prefix, secret)
    for name in (
        "foreign",
        "unassigned",
        "unrelated",
        case.tenant + "pharmacy",
        case.tenant + "clinic",
    ):
        c = signed(name)
        assert cmd(c, ref, "dispatch").status_code in (403, 404)
        if name in ("foreign", "unassigned", "unrelated"):
            assert ref not in c.get("/api/work").text
            assert c.get(f"/api/{x.p}/details").status_code in (403, 404)
    op = signed(case.tenant + "ops")
    item = op.get("/api/work").json()["orders"][0]
    assert not set(item) & {"patient", "version", "sku", "amount", "name", "phone", "reason"}
    assert begin(op, x, "sms", contacts_rev(x)).status_code == 403
    rows("update delivery_partners set active=false where tenant=%s returning desk", case.tenant)
    assert cmd(op, ref, "dispatch").status_code == 404
    assert not op.get("/api/work").json()["orders"]
    ph = signed(case.tenant + "pharmacy")
    assert ph.get(f"/api/{x.p}/details").status_code == 404
    jobs.drain()
    assert not messages(ref) and set(states(ref).values()) == {"suppressed"}


def test_d04_replay_and_workers(case):
    x, o, ref = packed(case)
    t = case.tenant
    scan = payload(shipment=ref, action="dispatch", sequence=1, report=observation())
    assert hook(t, "courier", scan, True).status_code == 403
    assert hook(t, "courier", scan).json() == "recorded"
    assert hook(t, "courier", scan).json() == "duplicate"
    latest = info(ref)["latest"]
    second = payload(
        shipment=ref,
        action="report",
        sequence=3,
        report={**scan["report"], "observed": now().isoformat()},
    )
    assert hook(t, "courier", second).json() == "recorded"
    older = payload(shipment=ref, action="report", sequence=2, report=observation("Ulsoor"))
    assert hook(t, "courier", older).json() == "ignored"
    assert info(ref)["latest"] == latest
    gate = Barrier(2)

    def worker(_):
        gate.wait(timeout=10)
        jobs.drain()

    with ThreadPoolExecutor(2) as pool:
        list(pool.map(worker, range(2)))
    jobs.drain()
    assert len(messages(ref)) == 2
    ops = signed(t + "ops")
    update = observation("Ulsoor", minutes=0)
    assert cmd(ops, ref, "report", report=update).is_success
    jobs.drain()
    assert len(messages(ref)) == 4
    for _ in range(2):
        assert cmd(ops, ref, "report", report={**update, "delayed": True}).is_success
        jobs.drain()
    assert len(messages(ref)) == 6
    assert cmd(
        ops,
        ref,
        "report",
        report={**update, "delayed": True, "eta": (now() + timedelta(minutes=38)).isoformat()},
    ).is_success
    jobs.drain()
    assert len(messages(ref)) == 8
    assert not rows("select id from outbox where parcel_ref=%s and state='queued'", ref)


def test_d05_privacy_times_and_segments(monkeypatch):
    n = datetime(2026, 12, 20, 18, 32, tzinfo=timezone.utc)
    ref = "ML-FA69EE420002"
    for lang in ("English", "Kannada"):
        for kind in COPY:
            for area in AREAS:
                body = compose(
                    ref,
                    kind,
                    lang,
                    area,
                    n - timedelta(minutes=5),
                    n + timedelta(minutes=25),
                    "courier",
                    n,
                )
                assert body.startswith("MedLoop " + ref)
                assert not any(
                    text in body.lower()
                    for text in (
                        "http",
                        "medicine",
                        "patient",
                        "doctor",
                        "pharmacy",
                        "₹",
                        "account",
                        "code",
                        "@",
                        "+91",
                    )
                )
                assert segments(body) <= (1 if lang == "English" else 3)
        missing = compose(ref, "dispatch", lang, None, None, None, None, n)
        assert ("unavailable" if lang == "English" else "ಲಭ್ಯವಿಲ್ಲ") in missing
        for age, eta in [(16, 12), (3, -1)]:
            text = compose(
                ref,
                "dispatch",
                lang,
                "Domlur",
                n - timedelta(minutes=age),
                n + timedelta(minutes=eta),
                "courier",
                n,
            )
            assert "arrival" not in text and "ಆಗಮನ" not in text
    text = compose(
        ref,
        "dispatch",
        "English",
        "Domlur",
        n - timedelta(minutes=5),
        n + timedelta(minutes=25),
        "courier",
        n,
    )
    assert "20/12 23:57 IST" in text and "21/12 00:27 IST" in text
    monkeypatch.setenv("DELIVERY_COURIER_FRESH_MINUTES", "4")
    assert "arrival" not in compose(
        ref,
        "dispatch",
        "English",
        "Domlur",
        n - timedelta(minutes=5),
        n + timedelta(minutes=25),
        "courier",
        n,
    )


def test_d05_invalid_report(case):
    x, o, ref = packed(case)
    ops = signed(case.tenant + "ops")
    for override in (
        {"area": "Full address"},
        {"lat": 2},
        {"observed": now().replace(tzinfo=None).isoformat()},
        {"observed": (now() + timedelta(minutes=1)).isoformat()},
        {"eta": (now() - timedelta(seconds=1)).isoformat()},
    ):
        assert cmd(ops, ref, "dispatch", report={**observation(), **override}).status_code == 422
    assert info(ref)["state"] == "Packed"


def test_d06_terminal_and_hold(case):
    x, o, ref = packed(case, packs=2)
    ops = signed(case.tenant + "ops")
    assert cmd(ops, ref, "dispatch", report=observation()).is_success
    seen = info(ref)["seen"]
    assert cmd(ops, ref, "fail", reason="unavailable").is_success
    jobs.drain()
    assert len(messages(ref)) == 2 and "unsuccessful" in messages(ref)[0]["content"]
    assert cmd(ops, ref, "report", report=observation()).status_code == 409
    assert cmd(ops, ref, "retry").is_success
    assert info(ref)["seen"] == seen
    assert cmd(ops, ref, "partial", reason="returned").is_success
    jobs.drain()
    assert "Partial delivery" in messages(ref)[-1]["content"]
    assert rows("select units,state from parcels where parent=%s", ref) == [
        dict(units=1, state="On hold")
    ]
    for final in ("deliver", "cancel_parcel", "recall"):
        y, order, parcel = packed(case, ["sms"] if final != "recall" else ["whatsapp"])
        assert cmd(ops, parcel, "dispatch").is_success
        if final == "recall":
            y.act("clinic", "recall", text="Test")
        else:
            assert cmd(ops, parcel, final).is_success
            assert cmd(ops, parcel, final).status_code == 409
        jobs.drain()
        assert cmd(ops, parcel, "report", report=observation()).status_code == 409
        assert len(messages(parcel)) == (0 if final == "recall" else 1)
        if final != "recall":
            assert ("Delivered." if final == "deliver" else "Cancelled.") in messages(parcel)[0][
                "content"
            ]


def test_d07_provider_and_receipts(case, monkeypatch):
    x, o, ref = packed(case)
    initial = (case.stock(), x.items())
    providers = {"sms": jobs.SMS("timeout"), "whatsapp": jobs.WhatsApp("transient")}
    jobs.drain(providers)
    assert states(ref) == {"sms": "unknown", "whatsapp": "retry"}
    assert rows(
        "update outbox set due_at=now() where parcel_ref=%s and state='unknown' and due_at>now() returning id",
        ref,
    )
    jobs.drain(providers)
    assert states(ref)["sms"] == "simulated" and len(messages(ref)) == 1
    for _ in range(3):
        rows(
            "update outbox set due_at=now() where parcel_ref=%s and state='retry' returning attempts",
            ref,
        )
        jobs.drain(providers)
    assert states(ref)["whatsapp"] == "failed"
    assert signed(case.tenant + "clinic").get("/api/work").json()["delivery_review"]
    assert initial == (case.stock(), x.items())
    mid = messages(ref)[0]["message_id"]
    receipt = payload(message_id=mid, status="delivered")
    assert hook(case.tenant, "sms", receipt, True).status_code == 403
    assert hook("other", "sms", receipt).json() == "ignored"
    assert hook(case.tenant, "whatsapp", receipt).json() == "ignored"
    assert hook(case.tenant, "sms", receipt).json() == "recorded"
    assert hook(case.tenant, "sms", receipt).json() == "duplicate"
    assert hook(case.tenant, "sms", payload(message_id=mid, status="failed")).json() == "ignored"
    assert states(ref)["sms"] == "delivered" and info(ref)["state"] == "Packed"
    x.act("ops", "dispatch", order=o)
    jobs.drain({"sms": jobs.SMS("accepted"), "whatsapp": jobs.WhatsApp(approved=False)})
    assert states(ref) == {"sms": "accepted", "whatsapp": "failed"}
    x.act("ops", "deliver", order=o)
    monkeypatch.setenv("DELIVERY_SMS", "off")
    jobs.drain({"sms": jobs.SMS(), "whatsapp": jobs.WhatsApp("permanent")})
    assert states(ref) == {"sms": "suppressed", "whatsapp": "failed"}


def test_d08_no_live(monkeypatch):
    from settings import validate

    for mode in ("training", "test", "staging", "production"):
        monkeypatch.setenv("MEDLOOP_MODE", mode)
        monkeypatch.setenv("DELIVERY_SMS", "live")
        with pytest.raises(RuntimeError):
            validate()


def test_early_delivery_retry(case):
    _, _, ref = packed(case)
    dispatch = payload(shipment=ref, action="dispatch", sequence=1)
    delivery = payload(shipment=ref, action="deliver", sequence=2)

    def send(event):
        return hook(case.tenant, "courier", event)

    assert send(delivery).status_code == 409
    assert send(dispatch).json() == "recorded"
    assert send(delivery).json() == "recorded"
    assert info(ref)["state"] == "Delivered"
    assert send(delivery).json() == "duplicate"


def test_report_before_fail(case):
    _, _, ref = packed(case)

    def send(event):
        return hook(case.tenant, "courier", event).json()

    assert send(payload(shipment=ref, action="dispatch", sequence=1)) == "recorded"
    fail = payload(shipment=ref, action="fail", sequence=2)
    assert (
        send(payload(shipment=ref, action="report", sequence=3, report=observation())) == "recorded"
    )
    assert send(fail) == "recorded"
    assert info(ref)["state"] == "Failed"
    assert send(fail) == "duplicate"
    assert send(payload(shipment=ref, action="deliver", sequence=1)) == "ignored"


def test_versioned_only(case):
    x, order, ref = packed(case)
    ops = signed(case.tenant + "ops")
    for op in ("dispatch", "fail", "partial", "retry", "report", "deliver", "cancel_parcel"):
        assert (
            ops.post(f"/api/{x.p}/action", json=dict(op=op, order=order, version=1)).status_code
            == 403
        )
    path = "/api/parcel/dispatch/" + ref
    assert ops.post(path, json=dict(action="dispatch")).status_code == 422
    old = info(ref)["latest"]
    assert cmd(ops, ref, "dispatch").is_success
    assert ops.post(path, json=dict(action="deliver", expected=old)).status_code == 409
    assert info(ref)["state"] == "In transit"


@pytest.mark.parametrize("op", ["fail", "partial"])
def test_exception_reason(case, op):
    _, _, ref = packed(case, packs=2)
    ops = signed(case.tenant + "ops")
    assert cmd(ops, ref, "dispatch").is_success
    assert cmd(ops, ref, op).status_code == 422
    assert cmd(ops, ref, op, reason="other").status_code == 422
    assert info(ref)["state"] == "In transit"


def test_staff_return(case):
    x, order, ref = packed(case)
    ops = signed(case.tenant + "ops")
    assert cmd(ops, ref, "dispatch").is_success
    assert cmd(ops, ref, "fail", reason="returned").is_success
    assert rows("select status, owner, reason from orders where id=%s", order) == [
        dict(status="On hold", owner="Pharmacy", reason="Returned to pharmacy")
    ]
    assert cmd(ops, ref, "retry").status_code == 409
    assert x.items()[0]["status"] == "On hold"
    ph = signed(case.tenant + "pharmacy")
    assert ph.post(f"/api/holds/{order}/quarantine").is_success
    assert x.items()[0]["status"] == "Scheduled"
    assert case.stock() == 5


def test_callback_allows_bounded_host_clock_skew(case):
    event = dict(event_id=secrets.token_hex(10), mobile=PHONE, command="STOP")
    with connect() as c:
        event["occurred"] = (
            c.execute("select clock_timestamp() n").fetchone()["n"] + timedelta(milliseconds=500)
        ).isoformat()
    assert hook(case.tenant, "sms", event).is_success
    with connect() as c:
        event["occurred"] = (
            c.execute("select clock_timestamp() n").fetchone()["n"] + timedelta(seconds=10)
        ).isoformat()
    event["event_id"] = secrets.token_hex(10)
    assert hook(case.tenant, "sms", event).status_code == 422
    assert not rows("select 1 from delivery_callbacks where event_key=%s", event["event_id"])


def test_delivery_acceptance_is_assigned_persistent_and_idempotent(case):
    _, order, ref = packed(case)
    route = "/api/parcel/accept/" + ref
    assert signed(case.tenant + "pharmacy").post(route, json={}).status_code == 403
    assert signed("ops").post(route, json={}).status_code == 404
    courier = signed(case.tenant + "ops")
    first = courier.post(route, json={})
    assert first.is_success
    assert courier.post(route, json={}).json() == first.json()
    assert len(rows("select 1 from delivery_acceptances where order_id=%s", order)) == 1
    entry = next(row for row in courier.get("/api/work").json()["orders"] if row["id"] == order)
    assert entry["parcel"]["accepted_at"]
    pickup = "/api/parcel/pickup/" + ref
    assert signed("ops").post(pickup, json={}).status_code == 404
    assert signed(case.tenant + "pharmacy").post(pickup, json={}).status_code == 403
    picked = courier.post(pickup, json={})
    assert picked.is_success and picked.json()["picked_up_at"]
    assert courier.post(pickup, json={}).json() == picked.json()
    counts = courier.get("/api/work").json()["delivery_summary"]
    assert counts["packed"] == 1 and counts["delivered"] == 0
    assert cmd(courier, ref, "dispatch").is_success
    assert courier.get("/api/work").json()["delivery_summary"]["moving"] == 1
    assert courier.post(route, json={}).status_code == 404
