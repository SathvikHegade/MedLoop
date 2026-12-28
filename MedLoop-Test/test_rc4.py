"""Isolated synthetic RC4 control-plane and fulfilment checks."""

import base64
from uuid import uuid4

import psycopg
import pytest
from fastapi import HTTPException

from db import account, connect
from seed import sample
from service import tick
from test_access import web
from test_app import secret
from test_lifecycle import END, race, rows
from test_lifecycle import case as case


def login(name):
    w = web()
    assert w.post("/api/login", json=dict(login=name, secret=secret)).is_success
    return w


def post(w, name, data, code=200):
    r = w.post("/api/control/" + name, json=data)
    assert r.status_code == code
    return r.json()


def register(t):
    b = dict(
        name=t,
        kind="pharmacy",
        contact="office@example.test",
        address="Test office",
        representative="Test agent",
        registration="reg-" + t,
        licence="lic-" + t,
        proof=base64.b64encode(sample()).decode(),
    )
    post(web(), "enrol", {**b, "licence": ""}, 422)
    post(web(), "enrol", b)
    platform = login("platform")
    d = dict(name=t, revision=1)
    assert post(platform, "proof", d)["image"]
    post(login("manager"), "proof", d, 403)
    post(platform, "decision", dict(**d, state="approved", verified=True), 409)
    post(platform, "decision", dict(**d, state="review"))
    post(platform, "decision", dict(**d, state="review"), 409)
    post(platform, "decision", dict(name=t, revision=2, state="approved"), 422)
    post(platform, "decision", dict(name=t, revision=2, state="approved", verified=True))
    return platform


def admin(t):
    with connect() as c:
        account(c, t, "org_admin", t + "boss", secret)
        c.execute(
            "update staff set verified_email=%s where login=%s", (t + "@example.test", t + "boss")
        )
    return login(t + "boss")


def test_org_lifecycle(case):
    t = "New Pharmacy"
    platform = register(t)
    with connect() as c:
        account(c, t, "pharmacy", "registeredPharmacy", secret)
    w = login("registeredPharmacy")
    assert w.get("/api/work").is_success
    assert platform.get("/api/control/overview").json()["health"]["pending"] >= 0
    assert platform.get("/api/work").json()["patients"] == []
    post(platform, "decision", dict(name=t, revision=3, state="suspended"))
    assert w.get("/api/work").status_code == 401
    assert (
        web().post("/api/login", json=dict(login="registeredPharmacy", secret=secret)).status_code
        == 401
    )
    post(platform, "decision", dict(name=t, revision=4, state="revoked"))
    post(platform, "decision", dict(name=t, revision=5, state="review"), 409)


def test_member_scope(case):
    t = case.tenant
    boss = admin(t)
    member = login(t + "clinic")
    post(boss, "member", dict(login="clinic", action="suspend"), 404)
    post(boss, "member", dict(login=t + "boss", action="suspend"), 404)
    post(member, "ticket", dict(role="ops"), 403)
    assert post(boss, "ticket", dict(role="clinic"))["key"]
    post(boss, "member", dict(login=t + "clinic", action="suspend"))
    assert member.get("/api/work").status_code == 401
    post(boss, "member", dict(login=t + "clinic", action="restore"))
    post(boss, "member", dict(login=t + "clinic", action="role", role="platform"), 422)
    post(boss, "member", dict(login=t + "clinic", action="role", role="pharmacy"))
    assert login(t + "clinic").get("/api/work").json()["user"]["role"] == "pharmacy"
    post(boss, "member", dict(login=t + "clinic", action="offboard"))
    post(boss, "member", dict(login=t + "clinic", action="restore"), 404)


def test_search_consent(case):
    clinic = login(case.tenant + "clinic")
    b = dict(
        name="Test Directory",
        language="English",
        record_key="AA123",
        pharmacy=case.tenant + "pharmacy",
    )
    p = clinic.post("/api/invite", json=b).json()["id"]
    assert clinic.post("/api/invite", json={**b, "record_key": " aa123 "}).status_code == 409
    for q in ["directory", f"ML-{p:04}"]:
        assert [
            r["id"] for r in clinic.post("/api/directory", json={"q": q}).json()["patients"]
        ] == [p]
    path = f"assisted/{p}"
    choice = dict(
        key=str(uuid4()), op="consent", version=0, confirmed=True, evidence="verified_call"
    )
    post(clinic, path, choice, 409)
    choice["evidence"] = "in_person"
    post(login("clinic"), path, choice, 404)
    post(clinic, path, choice)
    post(clinic, path, choice)
    post(clinic, path, {**choice, "op": "withdraw"}, 409)
    post(clinic, path, {**choice, "op": "withdraw", "key": str(uuid4())})
    assert len(rows("select * from phone_actions where patient=%s", p)) == 2
    assert rows("select consent from patients where id=%s", p)[0]["consent"] == "Withdrawn"


def test_lot_race(case):
    x, y = case.new(), case.new()
    ph = login(case.tenant + "pharmacy")
    b = dict(
        key=str(uuid4()),
        sku="ML-001",
        batch="One",
        expiry=str(END),
        delta=1,
        minimum=2,
        reason="receipt",
    )
    post(ph, "inventory", b)
    post(ph, "inventory", b)
    post(ph, "inventory", {**b, "delta": 2}, 409)
    post(ph, "inventory", {**b, "key": str(uuid4()), "delta": -2, "reason": "damage"}, 409)
    tick()
    res = race(lambda g: x.item(gate=g), lambda g: y.item(gate=g))
    assert res.count("conflict") == 1
    winner = x if res[0] != "conflict" else y
    o = res[0] if winner is x else res[1]
    assert ph.get("/api/control/inventory").json()[0]["usable"] == 0
    with pytest.raises(HTTPException):
        winner.act("pharmacy", "pack", text="Wrong", expiry=END, order=o)
    winner.act("patient", "cancel", order=o)
    assert ph.get("/api/control/inventory").json()[0]["usable"] == 1
    assert rows("select state from payment_intents where order_id=%s", o)[0]["state"] == "cancelled"


def test_partner_hold(case):
    x, y = case.new(), case.new()
    t = case.tenant
    manager = admin(t)
    pair = dict(partner="Verified dispensary", pharmacy=t + "pharmacy", desk=t + "ops", active=True)
    post(manager, "partner", pair, 409)
    register(pair["partner"])
    post(manager, "partner", pair)
    tick()
    a, b = x.item(), y.item()
    x.act("pharmacy", "pack", order=a, text="Pack", expiry=END)
    post(manager, "partner", {**pair, "active": False})
    assert [
        r["status"] for r in rows("select status from orders where id in (%s,%s) order by id", a, b)
    ] == ["On hold", "Cancelled"]
    assert y.items()[0]["status"] == "Closed"
    assert not login(t + "pharmacy").get("/api/work").json()["patients"]
    assert len(manager.get("/api/control/overview").json()["tasks"]) == 2
    post(manager, "resolve/" + str(a), {}, 409)
    post(manager, "resolve/" + str(b), {})
    assert len(manager.get("/api/control/overview").json()["tasks"]) == 1


def test_custody_and_payment(case):
    x = case.new()
    tick()
    o = x.item()
    x.act("pharmacy", "pack", order=o, text="Pack", expiry=END)
    desk = login(case.tenant + "ops")
    ref = desk.get("/api/work").json()["orders"][0]["parcel"]["ref"]
    b = dict(carrier="Mock Courier", shipment="SHIP-100")
    post(login("ops"), "shipment/" + ref, b, 404)
    post(desk, "shipment/" + ref, b)
    post(desk, "shipment/" + ref, b, 409)
    assert desk.get("/api/work").json()["orders"][0]["parcel"]["shipment"] == b["shipment"]
    x.act("ops", "dispatch", order=o)
    x.act("ops", "deliver", order=o)
    assert rows(
        "select amount_paise,collected,state from payment_intents where order_id=%s", o
    ) == [dict(amount_paise=12000, collected=12000, state="collected")]
    assert len(rows("select * from payment_events where order_id=%s", o)) == 1
    with pytest.raises(psycopg.errors.RaiseException):
        with connect() as c:
            c.execute("delete from order_history where order_id=%s", (o,))
