"""Real PostgreSQL tests. Race gates are after both independent connections open."""

import os
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from threading import Barrier
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from db import account, connect, digest
from seed import sample, seed
from service import Action, change, tick
from test_app import secret

START = date(2027, 6, 1)
END = date(2028, 6, 1)


def rows(sql, *args):
    with connect() as c:
        return c.execute(sql, args).fetchall()


@pytest.fixture
def case(request, monkeypatch):
    assert os.environ.get("TEST_EMPTY_DB") == "yes"
    seed(secret)
    t = request.node.name
    day = [START]
    monkeypatch.setattr("service.today_in_pilot", lambda c: day[0])
    with connect() as c:
        for role in ["clinic", "pharmacy", "ops"]:
            account(c, t, role, t + role, secret)
        c.execute(
            "insert into delivery_partners(tenant,pharmacy,desk,active) values(%s,%s,%s,true)",
            (t, t + "pharmacy", t + "ops"),
        )
        for k in range(1, 4):
            c.execute(
                "insert into stock(tenant,sku,qty,price) values(%s,%s,6,120)", (t, f"ML-00{k}")
            )

    def command(p, role, op, gate=None, **kwargs):
        with connect() as c:
            if gate:
                gate.wait(timeout=10)
            return change(
                c,
                dict(
                    tenant=t,
                    role=role,
                    patient=p,
                    login=t + role if role != "patient" else "patient",
                ),
                p,
                Action(op=op, **kwargs),
                (sample(), "ML-001"),
            )

    def new(left=(2,), language="English"):
        with connect() as c:
            p = c.execute(
                "insert into patients(tenant,name,language,access_hash) values(%s,'Synthetic',%s,%s) returning id",
                (
                    t,
                    language,
                    digest(t + str(c.execute("select nextval('events_id_seq') n").fetchone()["n"])),
                ),
            ).fetchone()["id"]
            c.execute(
                "insert into assignments(tenant,patient,role,login,granted_by) select tenant,%s,role,login,%s from staff where tenant=%s",
                (p, t + "clinic", t),
            )

        def act(role, op, version=1, **kwargs):
            return command(p, role, op, version=version, **kwargs)

        act("patient", "consent", 0, messaging=True)
        act("clinic", "upload", 0)
        act(
            "pharmacy",
            "approve",
            expiry=END,
            lines=[
                dict(sku=f"ML-00{n + 1}", days=[30, 45, 90][n], remaining=d)
                for n, d in enumerate(left)
            ],
        )

        def items():
            return rows("select * from items where patient=%s order by id", p)

        def item(op="confirm", idx=0, **kw):
            i = items()[idx]
            return act("patient", op, item=i["id"], cycle=i["cycle"], **kw)

        return SimpleNamespace(p=p, act=act, items=items, item=item)

    return SimpleNamespace(
        new=new,
        day=day,
        tenant=t,
        stock=lambda: rows("select qty from stock where tenant=%s order by sku", t)[0]["qty"],
    )


def send(x, o):
    x.act("pharmacy", "pack", text="Batch", expiry=END, order=o)
    x.act("ops", "dispatch", order=o)


def race(a, b):
    barrier = Barrier(2)

    def run(f):
        try:
            return f(barrier)
        except HTTPException as exc:
            assert exc.status_code == 409
            return "conflict"

    with ThreadPoolExecutor(2) as pool:
        return list(pool.map(run, [a, b]))


def test_m04_dates(case):
    x = case.new((30, 45, 90))
    initial = x.items()
    ends = [date(2027, 7, 1), date(2027, 7, 16), date(2027, 8, 30)]
    assert [i["depletion"] for i in initial] == ends
    for d in (24, 25):
        case.day[0] = START + timedelta(days=d)
        tick()
        assert [i["status"] for i in x.items()] == [
            "Scheduled" if d == 24 else "Offered",
            "Scheduled",
            "Scheduled",
        ]
    o = x.item()
    case.day[0] = date(2027, 6, 28)
    send(x, o)
    x.act("ops", "deliver", order=o)
    assert x.items()[0]["depletion"] == date(2027, 7, 31)
    assert x.items()[1:] == initial[1:]
    for idx, expected in [(1, date(2027, 7, 11)), (2, date(2027, 8, 25))]:
        case.day[0] = expected - timedelta(days=1)
        tick()
        assert x.items()[idx]["status"] == "Scheduled"
        case.day[0] = expected
        tick()
        assert x.items()[idx]["status"] == "Offered"


def test_m06_races(case):
    x = case.new()
    tick()
    i = x.items()[0]["id"]

    def buy(g):
        return x.act("patient", "confirm", item=i, cycle=1, gate=g)

    ids = race(buy, buy)
    assert ids[0] == ids[1] and case.stock() == 5
    assert len(rows("select * from orders where item=%s", i)) == 1
    assert len(rows("select * from movements where order_id=%s and kind='Reserved'", ids[0])) == 1
    assert len(rows("select * from events where patient=%s and action like 'confirm%%'", x.p)) == 1
    x.act("patient", "cancel", order=ids[0])
    case.day[0] = START + timedelta(days=7)
    y = case.new()
    rows("update stock set qty=1 where tenant=%s and sku='ML-001' returning qty", case.tenant)
    tick()
    assert race(lambda g: x.item(gate=g), lambda g: y.item(gate=g)).count("conflict") == 1
    assert (
        case.stock() == 0
        and len(
            rows(
                "select o.id from orders o join items i on o.item=i.id where i.patient in (%s,%s) and o.status='Reserved'",
                x.p,
                y.p,
            )
        )
        == 1
    )


def test_m07_terms(case):
    x = case.new()
    tick()
    rows("update stock set price=121 where tenant=%s returning price", case.tenant)
    with pytest.raises(HTTPException):
        x.item()
    x.item("edit", quantity=1, slot="Evening")
    rows(
        "update windows set available=false where slot='Evening' and tenant=%s returning slot",
        case.tenant,
    )
    with pytest.raises(HTTPException):
        x.item()
    x.item("edit", quantity=1, slot="Morning")
    o = x.item()
    assert rows("select amount from orders where id=%s", o)[0]["amount"] == 121
    rows("update orders set deadline=now()-interval '1 second' where id=%s returning id", o)
    result = race(
        lambda g: x.act("pharmacy", "pack", text="Batch", expiry=END, order=o, gate=g),
        lambda g: tick(gate=g),
    )
    assert "conflict" in result
    tick()
    assert (
        case.stock() == 6
        and rows("select status from orders where id=%s", o)[0]["status"] == "Expired"
    )
    assert sum(m["delta"] for m in rows("select delta from movements where order_id=%s", o)) == 0


def test_m08_partial(case):
    x = case.new((2, 18))
    tick()
    x.item("edit", quantity=2, slot="Morning")
    original = x.items()
    o = x.item()
    send(x, o)
    x.act("ops", "fail", order=o, text="No answer")
    assert x.items()[0]["depletion"] == original[0]["depletion"]
    x.act("ops", "retry", order=o)
    x.act("ops", "partial", order=o, quantity=1, text="One returned")
    with pytest.raises(HTTPException):
        x.act("ops", "partial", order=o, quantity=1, text="Replay")
    assert x.items()[0]["depletion"] == original[0]["depletion"] + timedelta(days=30)
    assert x.items()[1] == original[1] and case.stock() == 4
    assert rows("select collected from receipts where order_id=%s", o) == [dict(collected=120)]


def test_m09_withdraw(case, monkeypatch, tmp_path):
    x = case.new((2, 2))
    tick()
    reserved = x.item()
    dispatched = x.item(idx=1)
    # This scenario needs a real queued job. Clinical consent alone no longer creates one.
    from test_delivery import configuration, permissions

    configuration(monkeypatch, tmp_path)
    permissions(case, x, ["sms"])
    send(x, dispatched)
    assert rows("select id from outbox where patient=%s and state='queued'", x.p)
    x.act("patient", "withdraw")
    tick()
    tick()
    assert case.stock() == 6
    assert rows("select status from orders where id=%s", reserved) == [dict(status="Cancelled")]
    o = rows("select * from orders where id=%s", dispatched)[0]
    assert o["status"] == "On hold" and o["owner"] and o["next_step"]
    assert not rows(
        "select id from outbox where patient=%s and state not in ('suppressed','simulated')", x.p
    )
    assert rows("select id from outbox where patient=%s and state='suppressed'", x.p)


def test_hold_resolution(case):
    from app import work

    x = case.new()
    tick()
    o = x.item()
    send(x, o)
    x.act("patient", "withdraw")
    staff = dict(role="pharmacy", login=case.tenant + "pharmacy", tenant=case.tenant, patient=None)
    queue = work(staff)
    assert not queue["patients"]
    assert [h["id"] for h in queue["holds"]] == [o]
    assert "patient" not in queue["holds"][0]
    from service import quarantine

    with connect() as c:
        quarantine(c, staff, o)
    with connect() as c, pytest.raises(HTTPException):
        quarantine(c, staff, o)
    assert x.items()[0]["status"] == "Closed"
    queue = work(staff)
    assert case.stock() == 5 and not queue["holds"] and queue["differences"] == 0
    rows("update movements set delta=-2 where order_id=%s and kind='Reserved' returning id", o)
    assert work(staff)["differences"] == 1


def test_m11_dialog(case):
    for lang in ("Kannada", "English"):
        x = case.new((1, 2), lang)
        tick()
        o, q = x.item(), x.item(idx=1)
        assert x.act("patient", "chat", text="help")
        assert x.act("patient", "chat", text="Should I double this?")
        assert rows("select callback from patients where id=%s", x.p)[0]["callback"]
        token = x.act("patient", "propose", order=o, slot="Evening")
        for bad in [q]:
            with pytest.raises(HTTPException):
                x.act("patient", "slot", order=bad, slot="Evening", token=token)
        x.act("patient", "slot", order=o, slot="Evening", token=token)
        with pytest.raises(HTTPException):
            x.act("patient", "slot", order=o, slot="Evening", token=token)
        assert rows("select slot from orders where id in (%s,%s) order by id", o, q) == [
            dict(slot="Evening"),
            dict(slot="Morning"),
        ]


def test_two_cycles(case):
    x = case.new((3, 90))
    b = x.items()[1]
    for cycle in (1, 2):
        tick()
        tick()
        assert x.items()[0]["cycle"] == cycle
        o = x.item()
        send(x, o)
        x.act("ops", "deliver", order=o)
        case.day[0] = x.items()[0]["depletion"] - timedelta(days=5)
    assert x.items()[1] == b and x.items()[0]["cycle"] == 3
    assert (
        len(rows("select id from events where patient=%s and action='Refill reminder queued'", x.p))
        == 2
    )
    assert case.stock() == 4


@pytest.mark.parametrize(
    "outcome", ["partial", "cancel", "pack_expiry", "rx_expiry", "recall", "revoked"]
)
def test_reconcile_refill(case, outcome):
    from governance import freeze
    from service import quarantine

    x = case.new()
    tick()
    if outcome == "partial":
        x.item("edit", quantity=2, slot="Morning")
    original = x.items()[0]
    order = x.item()
    x.act("pharmacy", "pack", order=order, text="Lot", expiry=START + timedelta(days=4))
    x.act("ops", "dispatch", order=order)
    if outcome == "partial":
        x.act("ops", "partial", order=order, quantity=1, text="One returned")
    elif outcome in ("pack_expiry", "rx_expiry"):
        case.day[0] = (
            START + timedelta(days=5) if outcome == "pack_expiry" else END + timedelta(days=1)
        )
    elif outcome == "recall":
        x.act("clinic", "recall", text="Replacement needed")
    elif outcome == "revoked":
        with connect() as c:
            freeze(c, case.tenant)
    else:
        x.act("ops", "cancel_parcel", order=order)
    tick()
    assert x.items()[0]["status"] in ("On hold", "Closed")
    with connect() as c:
        quarantine(
            c, dict(role="pharmacy", login=case.tenant + "pharmacy", tenant=case.tenant), order
        )
    item = x.items()[0]
    valid = outcome in ("partial", "cancel", "pack_expiry")
    assert item["status"] == ("Scheduled" if valid else "Closed")
    if valid:
        assert item["cycle"] == original["cycle"] + 1
        assert item["depletion"] == original["depletion"] + timedelta(
            days=30 if outcome == "partial" else 0
        )
        case.day[0] = max(case.day[0], item["depletion"])
        tick()
        assert x.items()[0]["status"] == "Offered"
    assert case.stock() == (4 if outcome == "partial" else 5)
    assert len(rows("select id from orders where item=%s", item["id"])) == 1
