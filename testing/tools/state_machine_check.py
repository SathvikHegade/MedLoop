"""Phase 2 order state machine verification.

Runs against a fresh disposable training database. Fixtures are built through
the real service code and every attempt goes through the HTTP endpoints.

Usage (training mode, empty disposable DATABASE_URL):
    python testing/tools/state_machine_check.py [results.json]
"""

import json
import os
import secrets
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from pathlib import Path
from threading import Barrier
from uuid import uuid4

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "production"))

from fastapi.testclient import TestClient  # noqa: E402

from app import COOKIE, app  # noqa: E402
from db import account, connect, digest, init  # noqa: E402
from seed import sample  # noqa: E402
from service import Action, change, quarantine, tick  # noqa: E402

T = "StateCheck"
SECRET = "state-check-secret-0123456789"
STAFF = {"clinic": "sc_clinic", "pharmacy": "sc_pharmacy", "ops": "sc_ops"}
FUTURE = date.today() + timedelta(days=90)
SAMPLE_PNG = sample()
RESULTS = []
OPS_ACTIONS = {"dispatch", "deliver", "partial", "fail", "fail_returned", "retry", "cancel_parcel"}


def rows(sql, *args):
    with connect() as c:
        return c.execute(sql, args).fetchall()


def one(sql, *args):
    found = rows(sql, *args)
    return found[0] if found else None


def actor(role, p):
    return dict(
        tenant=T,
        role=role,
        login="patient" if role == "patient" else STAFF[role],
        patient=p if role == "patient" else None,
    )


def act(role, p, op, **kw):
    doc = kw.pop("document", None)
    with connect() as c:
        return change(c, actor(role, p), p, Action(op=op, **kw), doc)


def quarantine_as(role, p, oid):
    with connect() as c:
        return quarantine(c, actor(role, p), oid)


def make_client(login=None, patient=None):
    token = secrets.token_urlsafe(32)
    with connect() as c:
        c.execute(
            "insert into sessions(token,login,patient,expires) values(%s,%s,%s,now()+interval '8 hours')",
            (digest(token), login, patient),
        )
    client = TestClient(app, base_url="https://testserver", headers={"x-medloop": "1"})
    client.cookies.set(COOKIE, token)
    return client


def parcel_of(oid):
    row = one("select ref,state,latest from parcels where order_id=%s and parent is null", oid)
    return (row["ref"], row["state"], row["latest"]) if row else (None, None, None)


def snap(fx):
    oid, p = fx["oid"], fx["p"]
    o = one("select * from orders where id=%s", oid)
    i = one("select * from items where id=%s", o["item"])
    stock = one("select qty from stock where tenant=%s and sku=%s", T, i["sku"])["qty"]
    pi = one(
        "select provider,amount_paise,state,collected from payment_intents where order_id=%s",
        oid,
    )
    rc = one(
        "select count(*) n, coalesce(sum(collected),0) total from receipts where order_id=%s",
        oid,
    )
    fo = one(
        "select state,method,paid_paise,settled_paise,refunded_paise "
        "from financial_orders where order_id=%s",
        oid,
    )
    parcel = one("select ref,state from parcels where order_id=%s and parent is null", oid)
    patient = one("select consent,review from patients where id=%s", p)
    return {
        "order": o["status"],
        "order_delivered": o["delivered"],
        "stock": stock,
        "item": i["status"],
        "item_cycle": i["cycle"],
        "item_qty": i["quantity"],
        "item_window": i["window_name"],
        "payment": dict(pi) if pi else None,
        "receipts": rc["n"],
        "receipt_total": rc["total"],
        "financial": dict(fo) if fo else None,
        "parcel": parcel["state"] if parcel else None,
        "consent": patient["consent"],
        "review": patient["review"],
    }


def record(section, rid, action, role, state, expected, code, passed, detail, before, after):
    RESULTS.append(
        {
            "section": section,
            "id": rid,
            "action": action,
            "role": role,
            "state": state,
            "expected": expected,
            "http": code,
            "pass": bool(passed),
            "detail": detail,
            "before": before,
            "after": after,
        }
    )


def setup_tenant():
    with connect() as c:
        for role, login in STAFF.items():
            account(c, T, role, login, SECRET)
        c.execute(
            "insert into delivery_partners(tenant,pharmacy,desk,active) values(%s,%s,%s,true)",
            (T, STAFF["pharmacy"], STAFF["ops"]),
        )
        for sku in ("ML-001", "ML-002", "ML-003"):
            c.execute("insert into stock(tenant,sku,qty,price) values(%s,%s,100,120)", (T, sku))


def build(state, packs=1, slot="Morning", confirm=True):
    with connect() as c:
        p = c.execute(
            "insert into patients(tenant,name,language,access_hash) "
            "values(%s,%s,'English',%s) returning id",
            (T, "Synthetic " + state, digest(secrets.token_hex(16))),
        ).fetchone()["id"]
        for role, login in STAFF.items():
            c.execute(
                "insert into assignments(tenant,patient,role,login,granted_by) "
                "values(%s,%s,%s,%s,'state check')",
                (T, p, role, login),
            )
    act("patient", p, "consent", version=0, messaging=True)
    act("clinic", p, "upload", version=0, document=(SAMPLE_PNG, "ML-001"))
    act(
        "pharmacy",
        p,
        "approve",
        version=1,
        expiry=FUTURE,
        lines=[
            dict(sku="ML-001", days=30, remaining=3),
            dict(sku="ML-002", days=45, remaining=18),
        ],
    )
    tick()
    item = one("select * from items where patient=%s and sku='ML-001'", p)
    if packs == 2 or slot != "Morning":
        act(
            "patient",
            p,
            "edit",
            version=1,
            item=item["id"],
            cycle=item["cycle"],
            slot=slot,
            quantity=packs,
        )
        item = one("select * from items where id=%s", item["id"])
    oid = None
    if confirm:
        oid = act("patient", p, "confirm", version=1, item=item["id"], cycle=item["cycle"])
    if not confirm:
        pass
    elif state in ("Packed", "In transit", "Failed", "On hold", "Delivered"):
        act("pharmacy", p, "pack", version=1, order=oid, text="BATCH1", expiry=FUTURE)
        if state != "Packed":
            act("ops", p, "dispatch", version=1, order=oid)
            if state == "Failed":
                act("ops", p, "fail", version=1, order=oid, text="unavailable")
            elif state == "On hold":
                act("ops", p, "cancel_parcel", version=1, order=oid)
            elif state == "Delivered":
                act("ops", p, "deliver", version=1, order=oid)
    elif state == "Cancelled":
        act("patient", p, "cancel", version=1, order=oid)
    elif state == "Expired":
        with connect() as c:
            c.execute("update orders set deadline=now()-interval '1 minute' where id=%s", (oid,))
        tick()
    elif state == "Quarantined":
        act("pharmacy", p, "pack", version=1, order=oid, text="BATCH1", expiry=FUTURE)
        act("ops", p, "dispatch", version=1, order=oid)
        act("ops", p, "cancel_parcel", version=1, order=oid)
        quarantine_as("pharmacy", p, oid)
    elif state != "Reserved":
        raise ValueError(state)
    fx = {
        "p": p,
        "oid": oid,
        "item": item["id"],
        "cycle": item["cycle"],
        "version": 1,
        "packs": packs,
        "slot": slot,
    }
    fx["clients"] = {
        "patient": make_client(patient=p),
        "clinic": make_client(login=STAFF["clinic"]),
        "pharmacy": make_client(login=STAFF["pharmacy"]),
        "ops": make_client(login=STAFF["ops"]),
    }
    return fx


def attempt(fx, action, role):
    client = fx["clients"][role]
    p, oid, v = fx["p"], fx["oid"], fx["version"]
    if action in ("pack", "cancel", "recall", "withdraw"):
        body = {"op": action, "version": v, "order": oid}
        if action == "pack":
            body["text"] = "BATCH1"
            body["expiry"] = FUTURE.isoformat()
        elif action == "recall":
            body["text"] = "Recall reason"
        r = client.post("/api/%s/action" % p, json=body)
    elif action == "upload":
        r = client.post(
            "/api/%s/upload?version=%s" % (p, v),
            files={"file": ("sample.png", SAMPLE_PNG, "image/png")},
        )
    elif action == "quarantine":
        r = client.post("/api/holds/%s/quarantine" % oid, json={})
    elif action in OPS_ACTIONS:
        ref, _, latest = parcel_of(oid)
        cmd = "fail" if action == "fail_returned" else action
        body = {"action": cmd, "expected": latest or 0}
        if action == "fail":
            body["reason"] = "unavailable"
        elif action == "fail_returned":
            body["reason"] = "returned"
        elif action == "partial":
            body["reason"] = "refused"
        r = client.post("/api/parcel/dispatch/" + (ref or "ML-000000000000"), json=body)
    else:
        raise ValueError(action)
    return r.status_code, r.text[:160]


def section_allowed():
    specs = [
        ("A01", "Reserved", "pack", "pharmacy", 1, "Packed", "Ordered", 0, ("pending", None), 0),
        ("A02", "Packed", "dispatch", "ops", 1, "In transit", "Ordered", 0, ("pending", None), 0),
        (
            "A03",
            "In transit",
            "deliver",
            "ops",
            1,
            "Delivered",
            "Scheduled",
            0,
            ("collected", 12000),
            120,
        ),
        (
            "A04",
            "In transit",
            "partial",
            "ops",
            2,
            "On hold",
            "On hold",
            0,
            ("collected", 12000),
            120,
        ),
        ("A05", "In transit", "fail", "ops", 1, "Failed", "Ordered", 0, ("pending", None), 0),
        (
            "A06",
            "In transit",
            "fail_returned",
            "ops",
            1,
            "On hold",
            "On hold",
            0,
            ("pending", None),
            0,
        ),
        ("A07", "Failed", "retry", "ops", 1, "In transit", "Ordered", 0, ("pending", None), 0),
        ("A08", "Packed", "cancel_parcel", "ops", 1, "On hold", "On hold", 0, ("pending", None), 0),
        (
            "A09",
            "In transit",
            "cancel_parcel",
            "ops",
            1,
            "On hold",
            "On hold",
            0,
            ("pending", None),
            0,
        ),
        ("A10", "Failed", "cancel_parcel", "ops", 1, "On hold", "On hold", 0, ("pending", None), 0),
        (
            "A11",
            "Reserved",
            "cancel",
            "patient",
            1,
            "Cancelled",
            "Deferred",
            1,
            ("cancelled", None),
            0,
        ),
        (
            "A12",
            "Reserved",
            "cancel",
            "pharmacy",
            1,
            "Cancelled",
            "Scheduled",
            1,
            ("cancelled", None),
            0,
        ),
        (
            "A13",
            "On hold",
            "quarantine",
            "pharmacy",
            1,
            "Quarantined",
            "Scheduled",
            0,
            ("pending", None),
            0,
        ),
        (
            "A14",
            "Reserved",
            "upload",
            "clinic",
            1,
            "Cancelled",
            "Closed",
            1,
            ("cancelled", None),
            0,
        ),
        ("A15", "Packed", "upload", "clinic", 1, "On hold", "Closed", 0, ("pending", None), 0),
        ("A16", "In transit", "upload", "clinic", 1, "On hold", "Closed", 0, ("pending", None), 0),
        ("A17", "Failed", "upload", "clinic", 1, "On hold", "Closed", 0, ("pending", None), 0),
        (
            "A18",
            "Delivered",
            "upload",
            "clinic",
            1,
            "Delivered",
            "Closed",
            0,
            ("collected", 12000),
            120,
        ),
        ("A19", "On hold", "upload", "clinic", 1, "On hold", "Closed", 0, ("pending", None), 0),
        (
            "A20",
            "Cancelled",
            "upload",
            "clinic",
            1,
            "Cancelled",
            "Closed",
            0,
            ("cancelled", None),
            0,
        ),
        ("A21", "Expired", "upload", "clinic", 1, "Expired", "Closed", 0, ("cancelled", None), 0),
        (
            "A22",
            "Quarantined",
            "upload",
            "clinic",
            1,
            "Quarantined",
            "Closed",
            0,
            ("pending", None),
            0,
        ),
        (
            "A23",
            "Reserved",
            "recall",
            "clinic",
            1,
            "Cancelled",
            "Closed",
            1,
            ("cancelled", None),
            0,
        ),
        ("A24", "Packed", "recall", "clinic", 1, "On hold", "Closed", 0, ("pending", None), 0),
        ("A25", "In transit", "recall", "clinic", 1, "On hold", "Closed", 0, ("pending", None), 0),
        ("A26", "Failed", "recall", "clinic", 1, "On hold", "Closed", 0, ("pending", None), 0),
        (
            "A27",
            "Delivered",
            "recall",
            "clinic",
            1,
            "Delivered",
            "Closed",
            0,
            ("collected", 12000),
            120,
        ),
        ("A28", "On hold", "recall", "clinic", 1, "On hold", "Closed", 0, ("pending", None), 0),
        (
            "A29",
            "Cancelled",
            "recall",
            "clinic",
            1,
            "Cancelled",
            "Closed",
            0,
            ("cancelled", None),
            0,
        ),
        ("A30", "Expired", "recall", "clinic", 1, "Expired", "Closed", 0, ("cancelled", None), 0),
        (
            "A31",
            "Quarantined",
            "recall",
            "clinic",
            1,
            "Quarantined",
            "Closed",
            0,
            ("pending", None),
            0,
        ),
        (
            "A32",
            "Reserved",
            "withdraw",
            "patient",
            1,
            "Cancelled",
            "Closed",
            1,
            ("cancelled", None),
            0,
        ),
        ("A33", "Packed", "withdraw", "patient", 1, "On hold", "Closed", 0, ("pending", None), 0),
        (
            "A34",
            "In transit",
            "withdraw",
            "patient",
            1,
            "On hold",
            "Closed",
            0,
            ("pending", None),
            0,
        ),
        ("A35", "Failed", "withdraw", "patient", 1, "On hold", "Closed", 0, ("pending", None), 0),
        (
            "A36",
            "Delivered",
            "withdraw",
            "patient",
            1,
            "Delivered",
            "Closed",
            0,
            ("collected", 12000),
            120,
        ),
        ("A37", "On hold", "withdraw", "patient", 1, "On hold", "Closed", 0, ("pending", None), 0),
        (
            "A38",
            "Cancelled",
            "withdraw",
            "patient",
            1,
            "Cancelled",
            "Closed",
            0,
            ("cancelled", None),
            0,
        ),
        (
            "A39",
            "Expired",
            "withdraw",
            "patient",
            1,
            "Expired",
            "Closed",
            0,
            ("cancelled", None),
            0,
        ),
        (
            "A40",
            "Quarantined",
            "withdraw",
            "patient",
            1,
            "Quarantined",
            "Closed",
            0,
            ("pending", None),
            0,
        ),
    ]
    for rid, state, action, role, packs, e_order, e_item, sdelta, pay, e_rc in specs:
        fx = build(state, packs=packs)
        before = snap(fx)
        code, body = attempt(fx, action, role)
        after = snap(fx)
        problems = []
        if code != 200:
            problems.append("HTTP %s: %s" % (code, body))
        if after["order"] != e_order:
            problems.append("order=%s expected %s" % (after["order"], e_order))
        if after["item"] != e_item:
            problems.append("item=%s expected %s" % (after["item"], e_item))
        if after["stock"] != before["stock"] + sdelta:
            problems.append("stock=%s expected %s" % (after["stock"], before["stock"] + sdelta))
        got = after["payment"]
        if not got or got["state"] != pay[0] or (pay[1] is not None and got["collected"] != pay[1]):
            problems.append("payment=%s expected %s" % (got, pay))
        want_rc = 1 if e_rc else 0
        if after["receipts"] != want_rc or after["receipt_total"] != e_rc:
            problems.append(
                "receipts=%s/%s expected %s/%s"
                % (after["receipts"], after["receipt_total"], want_rc, e_rc)
            )
        note = ""
        if action in ("deliver", "partial") and (
            after["item_window"] != before["item_window"] or after["item_qty"] != before["item_qty"]
        ):
            note = "item window/qty reset %s/%s -> %s/%s" % (
                before["item_window"],
                before["item_qty"],
                after["item_window"],
                after["item_qty"],
            )
        record(
            "allowed",
            rid,
            action,
            role,
            state,
            "200 -> " + e_order,
            code,
            not problems,
            "; ".join(problems) or note,
            before,
            after,
        )


def section_observations():
    fx = build("In transit", packs=2, slot="Evening")
    before = snap(fx)
    code, body = attempt(fx, "deliver", "ops")
    after = snap(fx)
    problems = []
    if code != 200:
        problems.append("HTTP %s %s" % (code, body))
    if after["item_window"] != before["item_window"] or after["item_qty"] != before["item_qty"]:
        problems.append(
            "item window/qty reset %s/%s -> %s/%s"
            % (before["item_window"], before["item_qty"], after["item_window"], after["item_qty"])
        )
    record(
        "observations",
        "O01",
        "deliver",
        "ops",
        "In transit",
        "item keeps chosen Evening/2",
        code,
        not problems,
        "; ".join(problems),
        before,
        after,
    )


def section_worker():
    cases = [
        ("W01", "Reserved", "deadline", "Expired", "Offered", 1, "cancelled"),
        ("W02", "Reserved", "document", "Expired", "Closed", 1, "cancelled"),
        ("W03", "Packed", "expiry", "On hold", "On hold", 0, "pending"),
        ("W04", "In transit", "expiry", "On hold", "On hold", 0, "pending"),
        ("W05", "Failed", "expiry", "On hold", "On hold", 0, "pending"),
    ]
    for rid, state, how, e_order, e_item, sdelta, e_pay in cases:
        fx = build(state)
        before = snap(fx)
        with connect() as c:
            if how == "deadline":
                c.execute(
                    "update orders set deadline=now()-interval '1 minute' where id=%s",
                    (fx["oid"],),
                )
            elif how == "document":
                c.execute(
                    "update documents set expires=current_date-1 where patient=%s", (fx["p"],)
                )
            else:
                c.execute("update orders set expiry=current_date where id=%s", (fx["oid"],))
        tick()
        after = snap(fx)
        problems = []
        if after["order"] != e_order:
            problems.append("order=%s expected %s" % (after["order"], e_order))
        if after["item"] != e_item:
            problems.append("item=%s expected %s" % (after["item"], e_item))
        if after["stock"] != before["stock"] + sdelta:
            problems.append("stock=%s expected %s" % (after["stock"], before["stock"] + sdelta))
        if not after["payment"] or after["payment"]["state"] != e_pay:
            problems.append("payment=%s expected %s" % (after["payment"], e_pay))
        record(
            "worker",
            rid,
            "tick/" + how,
            "worker",
            state,
            "%s/%s" % (e_order, e_item),
            200,
            not problems,
            "; ".join(problems),
            before,
            after,
        )


def wrong_role_specs():
    return [
        ("pack", "Reserved", ["patient", "clinic", "ops"]),
        ("dispatch", "Packed", ["patient", "clinic", "pharmacy"]),
        ("deliver", "In transit", ["patient", "clinic", "pharmacy"]),
        ("partial", "In transit", ["patient", "clinic", "pharmacy"]),
        ("fail", "In transit", ["patient", "clinic", "pharmacy"]),
        ("fail_returned", "In transit", ["patient", "clinic", "pharmacy"]),
        ("retry", "Failed", ["patient", "clinic", "pharmacy"]),
        ("cancel_parcel", "In transit", ["patient", "clinic", "pharmacy"]),
        ("cancel", "Reserved", ["clinic", "ops"]),
        ("quarantine", "On hold", ["patient", "clinic", "ops"]),
        ("upload", "Reserved", ["patient", "pharmacy", "ops"]),
        ("recall", "Reserved", ["patient", "pharmacy", "ops"]),
        ("withdraw", "Reserved", ["clinic", "pharmacy", "ops"]),
    ]


def wrong_state_specs():
    all_states = [
        "Reserved",
        "Packed",
        "In transit",
        "Failed",
        "On hold",
        "Delivered",
        "Cancelled",
        "Expired",
        "Quarantined",
    ]

    def without(*excluded):
        return [s for s in all_states if s not in excluded]

    return [
        ("pack", "pharmacy", without("Reserved")),
        ("dispatch", "ops", without("Packed")),
        ("deliver", "ops", without("In transit")),
        ("partial", "ops", without("In transit")),
        ("fail", "ops", without("In transit")),
        ("fail_returned", "ops", without("In transit")),
        ("retry", "ops", without("Failed")),
        ("cancel_parcel", "ops", without("Packed", "In transit", "Failed")),
        ("cancel", "patient", without("Reserved")),
        ("cancel", "pharmacy", without("Reserved")),
        ("quarantine", "pharmacy", without("On hold")),
    ]


def section_wrong_role():
    fixtures = {}
    index = 0
    for action, state, roles in wrong_role_specs():
        for role in roles:
            index += 1
            fx = fixtures.get(state)
            if fx is None or not fx["clean"]:
                fx = build(state, packs=2 if action == "partial" else 1)
                fx["clean"] = True
                fixtures[state] = fx
            before = snap(fx)
            code, body = attempt(fx, action, role)
            after = snap(fx)
            unchanged = before == after
            fx["clean"] = unchanged
            problems = []
            if code not in (403, 404):
                problems.append("HTTP %s: %s" % (code, body))
            if not unchanged:
                problems.append("state changed")
            record(
                "wrong_role",
                "R%02d" % index,
                action,
                role,
                state,
                "403/404, unchanged",
                code,
                not problems,
                "; ".join(problems),
                before,
                after,
            )


def section_wrong_state():
    fixtures = {}
    index = 0
    for action, role, states in wrong_state_specs():
        for state in states:
            index += 1
            fx = fixtures.get(state)
            if fx is None or not fx["clean"]:
                fx = build(state, packs=2 if action == "partial" else 1)
                fx["clean"] = True
                fixtures[state] = fx
            before = snap(fx)
            code, body = attempt(fx, action, role)
            after = snap(fx)
            unchanged = before == after
            fx["clean"] = unchanged
            problems = []
            if code not in (403, 404, 409):
                problems.append("HTTP %s: %s" % (code, body))
            if not unchanged:
                problems.append("state changed")
            record(
                "wrong_state",
                "S%02d" % index,
                action,
                role,
                state,
                "409, unchanged",
                code,
                not problems,
                "; ".join(problems),
                before,
                after,
            )


def section_repeat():
    cases = [
        ("P01", "Reserved", "pack", "pharmacy", "Packed"),
        ("P02", "Packed", "dispatch", "ops", "In transit"),
        ("P03", "In transit", "deliver", "ops", "Delivered"),
        ("P04", "In transit", "fail", "ops", "Failed"),
        ("P05", "Failed", "retry", "ops", "In transit"),
        ("P06", "Reserved", "cancel", "patient", "Cancelled"),
        ("P07", "On hold", "quarantine", "pharmacy", "Quarantined"),
        ("P08", "Packed", "cancel_parcel", "ops", "On hold"),
        ("P09", "In transit", "partial", "ops", "On hold"),
    ]
    for rid, state, action, role, first in cases:
        fx = build(state, packs=2 if action == "partial" else 1)
        code1, body1 = attempt(fx, action, role)
        mid = snap(fx)
        code2, body2 = attempt(fx, action, role)
        after = snap(fx)
        problems = []
        if code1 != 200 or mid["order"] != first:
            problems.append("first %s %s order=%s" % (code1, body1, mid["order"]))
        if code2 not in (404, 409):
            problems.append("second %s %s" % (code2, body2))
        if after != mid:
            problems.append("state changed on repeat")
        record(
            "repeat",
            rid,
            action,
            role,
            state,
            "first 200 -> %s; second 409 unchanged" % first,
            code2,
            not problems,
            "; ".join(problems),
            mid,
            after,
        )
    fx = build("Reserved")
    item = one("select id,cycle from items where patient=%s and sku='ML-001'", fx["p"])
    with connect() as c:
        c.execute(
            "update items set status='Offered',cycle=%s where id=%s",
            (item["cycle"] - 1, item["id"]),
        )
    body = {"op": "confirm", "version": 1, "item": item["id"], "cycle": item["cycle"] - 1}
    before_n = one("select count(*) n from orders where item=%s", item["id"])["n"]
    stock_before = one("select qty from stock where tenant=%s and sku='ML-001'", T)["qty"]
    r1 = fx["clients"]["patient"].post("/api/%s/action" % fx["p"], json=body)
    r2 = fx["clients"]["patient"].post("/api/%s/action" % fx["p"], json=body)
    after_n = one("select count(*) n from orders where item=%s", item["id"])["n"]
    stock_after = one("select qty from stock where tenant=%s and sku='ML-001'", T)["qty"]
    problems = []
    if r1.status_code != 200 or r2.status_code != 200:
        problems.append("HTTP %s/%s" % (r1.status_code, r2.status_code))
    elif r1.json() != r2.json():
        problems.append("different orders %s %s" % (r1.json(), r2.json()))
    if after_n != before_n + 1:
        problems.append("orders %s -> %s" % (before_n, after_n))
    if stock_after != stock_before - 1:
        problems.append("stock %s -> %s" % (stock_before, stock_after))
    record(
        "repeat",
        "P10",
        "confirm",
        "patient",
        "Reserved",
        "both 200, same order, one order, stock -1",
        r2.status_code,
        not problems,
        "; ".join(problems),
        {"orders": before_n, "stock": stock_before},
        {"orders": after_n, "stock": stock_after},
    )


def section_concurrent():
    fx = build("Reserved", confirm=False)
    item = one("select id,cycle from items where patient=%s and sku='ML-001'", fx["p"])
    clients = [make_client(patient=fx["p"]), make_client(patient=fx["p"])]
    body = {"op": "confirm", "version": 1, "item": item["id"], "cycle": item["cycle"]}
    barrier = Barrier(2)

    def confirm(i):
        barrier.wait(timeout=10)
        r = clients[i].post("/api/%s/action" % fx["p"], json=body)
        return r.status_code, r.text

    with ThreadPoolExecutor(2) as pool:
        results = list(pool.map(confirm, range(2)))
    orders_n = one("select count(*) n from orders where item=%s", item["id"])["n"]
    problems = []
    if [code for code, _ in results] != [200, 200]:
        problems.append("HTTP %s" % (results,))
    elif results[0][1] != results[1][1]:
        problems.append("different orders %s" % (results,))
    if orders_n != 1:
        problems.append("orders=%s" % orders_n)
    record(
        "concurrent",
        "C01",
        "confirm x2",
        "patient",
        "Reserved",
        "both 200 same order, one order",
        [code for code, _ in results],
        not problems,
        "; ".join(problems),
        None,
        {"orders": orders_n},
    )

    specs = [
        ("C02", "Reserved", "pack", "pharmacy"),
        ("C03", "Packed", "dispatch", "ops"),
        ("C04", "In transit", "deliver", "ops"),
        ("C05", "Reserved", "cancel", "patient"),
        ("C06", "On hold", "quarantine", "pharmacy"),
    ]
    for rid, state, action, role in specs:
        fx = build(state)
        before = snap(fx)
        if role == "patient":
            pair = [fx["clients"]["patient"], make_client(patient=fx["p"])]
        else:
            pair = [fx["clients"][role], make_client(login=STAFF[role])]
        barrier = Barrier(2)

        def run(i):
            barrier.wait(timeout=10)
            fx_i = dict(fx, clients={role: pair[i]})
            return attempt(fx_i, action, role)

        with ThreadPoolExecutor(2) as pool:
            results = list(pool.map(run, range(2)))
        after = snap(fx)
        codes = sorted(code for code, _ in results)
        problems = []
        if codes.count(200) != 1 or sum(1 for c in codes if c in (404, 409)) != 1:
            problems.append("HTTP %s" % (results,))
        if after["order"] == before["order"]:
            problems.append("order unchanged %s" % after["order"])
        if after["receipts"] != (1 if action == "deliver" else 0):
            problems.append("receipts=%s" % after["receipts"])
        if action == "cancel" and after["stock"] != before["stock"] + 1:
            problems.append("stock %s -> %s" % (before["stock"], after["stock"]))
        record(
            "concurrent",
            rid,
            action + " x2",
            role,
            state,
            "one 200, one 409, single effect",
            codes,
            not problems,
            "; ".join(problems),
            before,
            after,
        )


def section_freeze():
    os.environ.pop("VIRTUAL_FINANCE", None)
    states = ["Reserved", "Packed", "In transit", "Failed"]
    fixtures = {state: build(state) for state in states}
    before = {state: snap(fx) for state, fx in fixtures.items()}
    from governance import freeze

    with connect() as c:
        freeze(c, T)
    for index, state in enumerate(states, 1):
        after = snap(fixtures[state])
        expected = "Cancelled" if state == "Reserved" else "On hold"
        problems = []
        if after["order"] != expected:
            problems.append("order=%s expected %s" % (after["order"], expected))
        moved = one(
            "select count(*) n, coalesce(sum(delta),0) d from movements "
            "where order_id=%s and kind='Cancelled'",
            fixtures[state]["oid"],
        )
        if state == "Reserved":
            if moved["n"] != 1 or moved["d"] != 1:
                problems.append("stock not returned: %s" % (dict(moved),))
            if after["item"] != "Closed":
                problems.append("item=%s" % after["item"])
            if after["payment"]["state"] != "cancelled":
                problems.append("payment=%s" % after["payment"])
        else:
            if moved["n"] != 0:
                problems.append("stock changed: %s" % (dict(moved),))
            if after["item"] != "On hold":
                problems.append("item=%s" % after["item"])
            if after["payment"]["state"] != "pending":
                problems.append("payment=%s" % after["payment"])
        record(
            "freeze",
            "F%02d" % index,
            "freeze",
            "system",
            state,
            "%s, stock/payment consistent" % expected,
            200,
            not problems,
            "; ".join(problems),
            before[state],
            after,
        )


def section_virtual_finance():
    os.environ["VIRTUAL_FINANCE"] = "1"
    with connect() as c:
        account(c, T, "org_admin", "sc_admin", SECRET)
        c.execute(
            "update staff set verified_email=%s where login=%s",
            ("sc_admin@example.test", "sc_admin"),
        )
    admin = make_client(login="sc_admin")
    policy = dict(
        tenant=T,
        delivery_paise=1500,
        platform_paise=500,
        funding_limit_paise=300000,
        opening_paise=0,
        revision=0,
    )
    r = admin.post("/api/finance/policy", json=policy)
    if r.status_code != 200:
        record(
            "virtual_finance",
            "V00",
            "policy",
            "org_admin",
            "-",
            "200",
            r.status_code,
            False,
            r.text[:160],
            None,
            None,
        )
        return

    def fund(p, amount=100000):
        payload = dict(key=str(uuid4()), patient=p, amount_paise=amount)
        for _ in range(2):
            rr = admin.post("/api/finance/fund", json=payload)
            assert rr.status_code == 200, rr.text

    def wallet(client):
        return client.get("/api/finance/wallet").json()["balance_paise"]

    def balanced():
        return one("select coalesce(sum(balance_paise),0) n from virtual_accounts")["n"] == 0

    # V01: virtual finance confirm -> pack blocked until COD -> deliver settles
    fx = build("Reserved")
    fund(fx["p"])
    w0 = wallet(fx["clients"]["patient"])
    fo = one("select * from financial_orders where order_id=%s", fx["oid"])
    code, body = attempt(fx, "pack", "pharmacy")
    problems = []
    if not fo or fo["state"] != "unpaid" or fo["method"] != "online":
        problems.append("financial_order=%s" % fo)
    if code != 409:
        problems.append("unpaid pack HTTP %s %s" % (code, body))
    r = fx["clients"]["patient"].post(
        "/api/finance/orders/%s/method" % fx["oid"], json={"method": "cod"}
    )
    if r.status_code != 200:
        problems.append("method HTTP %s %s" % (r.status_code, r.text[:120]))
    code, body = attempt(fx, "pack", "pharmacy")
    if code != 200:
        problems.append("cod pack HTTP %s %s" % (code, body))
    code, body = attempt(fx, "dispatch", "ops")
    if code != 200:
        problems.append("dispatch HTTP %s %s" % (code, body))
    code, body = attempt(fx, "deliver", "ops")
    if code != 200:
        problems.append("deliver HTTP %s %s" % (code, body))
    fo = one("select * from financial_orders where order_id=%s", fx["oid"])
    w1 = wallet(fx["clients"]["patient"])
    total = 12000 + 1500 + 500
    if not fo or fo["state"] != "settled" or fo["settled_paise"] != total:
        problems.append("settled=%s" % fo)
    if w0 - w1 != total:
        problems.append("wallet %s->%s expected -%s" % (w0, w1, total))
    if not balanced():
        problems.append("virtual accounts unbalanced")
    record(
        "virtual_finance",
        "V01",
        "confirm->pack gate->cod->deliver",
        "mixed",
        "Reserved",
        "pack 409 unpaid; cod pack 200; deliver settled",
        code,
        not problems,
        "; ".join(problems),
        {"wallet": w0, "financial": "unpaid"},
        {"wallet": w1, "financial": fo and fo["state"]},
    )

    # V02: online pay then cancel -> refunded
    fx = build("Reserved")
    fund(fx["p"])
    w0 = wallet(fx["clients"]["patient"])
    r = fx["clients"]["patient"].post("/api/finance/orders/%s/pay" % fx["oid"], json={})
    paid = one("select state,paid_paise from financial_orders where order_id=%s", fx["oid"])
    code, body = attempt(fx, "cancel", "patient")
    fo = one("select * from financial_orders where order_id=%s", fx["oid"])
    w1 = wallet(fx["clients"]["patient"])
    problems = []
    if r.status_code != 200 or paid["state"] != "paid":
        problems.append("pay HTTP %s %s state=%s" % (r.status_code, r.text[:120], paid))
    if code != 200:
        problems.append("cancel HTTP %s %s" % (code, body))
    if fo["state"] != "refunded" or fo["refunded_paise"] != paid["paid_paise"]:
        problems.append("financial=%s" % fo)
    if w1 != w0:
        problems.append("wallet %s->%s" % (w0, w1))
    if not balanced():
        problems.append("virtual accounts unbalanced")
    record(
        "virtual_finance",
        "V02",
        "pay online -> cancel",
        "patient",
        "Reserved",
        "financial refunded, wallet restored, balanced",
        code,
        not problems,
        "; ".join(problems),
        {"wallet": w0, "state": "paid"},
        {"wallet": w1, "state": fo and fo["state"]},
    )

    # V03: online pay -> partial (2 packs, 1 delivered) -> partial settlement + refund
    fx = build("Reserved", packs=2)
    fund(fx["p"])
    w0 = wallet(fx["clients"]["patient"])
    r = fx["clients"]["patient"].post("/api/finance/orders/%s/pay" % fx["oid"], json={})
    code1, _ = attempt(fx, "pack", "pharmacy")
    code2, _ = attempt(fx, "dispatch", "ops")
    code3, body3 = attempt(fx, "partial", "ops")
    fo = one("select * from financial_orders where order_id=%s", fx["oid"])
    w1 = wallet(fx["clients"]["patient"])
    problems = []
    if r.status_code != 200 or code1 != 200 or code2 != 200 or code3 != 200:
        problems.append(
            "setup HTTP pay=%s pack=%s dispatch=%s partial=%s %s"
            % (r.status_code, code1, code2, code3, body3)
        )
    if fo["state"] != "partial" or fo["settled_paise"] != 14000 or fo["refunded_paise"] != 12000:
        problems.append("financial=%s" % fo)
    if w0 - w1 != 14000:
        problems.append("wallet %s->%s expected -14000" % (w0, w1))
    if not balanced():
        problems.append("virtual accounts unbalanced")
    record(
        "virtual_finance",
        "V03",
        "pay online -> partial (2 packs, 1 delivered)",
        "ops",
        "Reserved",
        "financial partial: settled 14000, refunded 12000",
        code3,
        not problems,
        "; ".join(problems),
        {"wallet": w0},
        {"wallet": w1, "financial": fo and fo["state"]},
    )

    # V04: online pay -> pack -> dispatch -> cancel_parcel (On hold) -> quarantine -> refunded
    fx = build("Reserved")
    fund(fx["p"])
    w0 = wallet(fx["clients"]["patient"])
    r = fx["clients"]["patient"].post("/api/finance/orders/%s/pay" % fx["oid"], json={})
    code1, _ = attempt(fx, "pack", "pharmacy")
    code2, _ = attempt(fx, "dispatch", "ops")
    code3, body3 = attempt(fx, "cancel_parcel", "ops")
    code4, body4 = attempt(fx, "quarantine", "pharmacy")
    fo = one("select * from financial_orders where order_id=%s", fx["oid"])
    w1 = wallet(fx["clients"]["patient"])
    problems = []
    if r.status_code != 200 or code1 != 200 or code2 != 200 or code3 != 200 or code4 != 200:
        problems.append(
            "HTTP pay=%s pack=%s dispatch=%s cancel_parcel=%s quarantine=%s %s %s"
            % (r.status_code, code1, code2, code3, code4, body3, body4)
        )
    if fo["state"] != "refunded" or fo["refunded_paise"] != 14000:
        problems.append("financial=%s" % fo)
    if w1 != w0:
        problems.append("wallet %s->%s" % (w0, w1))
    if not balanced():
        problems.append("virtual accounts unbalanced")
    record(
        "virtual_finance",
        "V04",
        "pay online -> cancel_parcel -> quarantine",
        "pharmacy",
        "Reserved",
        "financial refunded 14000, wallet restored, balanced",
        code4,
        not problems,
        "; ".join(problems),
        {"wallet": w0},
        {"wallet": w1, "financial": fo and fo["state"]},
    )


def main():
    assert os.environ.get("MEDLOOP_MODE") == "training", "training mode required"
    assert os.environ.get("TEST_EMPTY_DB") == "yes", "disposable database required"
    with connect() as c:
        n = c.execute("select count(*) n from pg_tables where schemaname='public'").fetchone()["n"]
    assert n == 0, "Database must be empty before the check"
    init()
    setup_tenant()
    section_allowed()
    section_observations()
    section_worker()
    section_wrong_role()
    section_wrong_state()
    section_repeat()
    section_concurrent()
    section_freeze()
    section_virtual_finance()
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("state_machine_results.json")
    out.write_text(json.dumps(RESULTS, indent=1, default=str), encoding="utf8")
    passed = sum(1 for r in RESULTS if r["pass"])
    failed = len(RESULTS) - passed
    print("Total %d  Pass %d  Fail %d" % (len(RESULTS), passed, failed))
    for section in dict.fromkeys(r["section"] for r in RESULTS):
        part = [r for r in RESULTS if r["section"] == section]
        print("  %-16s %3d/%3d passed" % (section, sum(1 for r in part if r["pass"]), len(part)))
    for r in RESULTS:
        if not r["pass"]:
            print(
                "FAIL %s %s %s role=%s state=%s: %s (http=%s)"
                % (
                    r["section"],
                    r["id"],
                    r["action"],
                    r["role"],
                    r["state"],
                    r["detail"],
                    r["http"],
                )
            )
    return int(failed > 0)


if __name__ == "__main__":
    sys.exit(main())
