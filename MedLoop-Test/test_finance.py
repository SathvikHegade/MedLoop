"""Virtual accounting through authenticated API and real order transactions."""

from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

from db import account, connect, digest
from service import tick
from test_access import web
from test_app import secret
from test_lifecycle import END, rows
from test_lifecycle import case as case


def prepare(case, monkeypatch, packs=1):
    monkeypatch.setenv("VIRTUAL_FINANCE", "1")
    with connect() as c:
        account(c, case.tenant, "org_admin", case.tenant + "-admin", secret)
        c.execute(
            "update staff set verified_email=%s where login=%s",
            (case.tenant + "@example.test", case.tenant + "-admin"),
        )
        c.execute("update stock set price=500 where tenant=%s and sku='ML-001'", (case.tenant,))
    admin = web()
    assert admin.post(
        "/api/login", json=dict(login=case.tenant + "-admin", secret=secret)
    ).is_success
    policy = dict(
        tenant=case.tenant,
        delivery_paise=1500,
        platform_paise=500,
        funding_limit_paise=300000,
        opening_paise=0,
        revision=0,
    )
    assert admin.post("/api/finance/policy", json=policy).is_success
    x = case.new()
    tick()
    if packs == 2:
        x.item("edit", quantity=2, slot="Morning")
    order = x.item()
    with connect() as c:
        c.execute(
            "update patients set access_hash=%s,invitation_until=now()+interval '15 minutes' where id=%s",
            (digest("patient-finance-key"), x.p),
        )
    patient = web()
    assert patient.post("/api/login", json=dict(login="", secret="patient-finance-key")).is_success
    return x, order, patient, admin


def fund(admin, patient, amount=100000):
    payload = dict(key=str(uuid4()), patient=patient, amount_paise=amount)
    for _ in range(2):
        assert admin.post("/api/finance/fund", json=payload).is_success
    return payload


def assert_balanced():
    assert rows("select sum(balance_paise) n from virtual_accounts")[0]["n"] == 0
    assert not rows("""select a.id from virtual_accounts a left join (
      select account,sum(amount) amount from (
        select destination account,amount_paise amount from virtual_transfers
        union all select source,-amount_paise from virtual_transfers
      ) sides group by account
    ) ledger on ledger.account=a.id where a.balance_paise<>coalesce(ledger.amount,0)""")


def test_virtual_payment_and_delivery_conserve_value(case, monkeypatch):
    x, order, patient, admin = prepare(case, monkeypatch)
    path = f"/api/finance/orders/{order}/pay"
    assert patient.get(f"/api/finance/orders/{order}").json()["total_paise"] == 52000
    assert patient.post(path, json={}).status_code == 409
    fund(admin, x.p)
    assert patient.get("/api/finance/wallet").json()["balance_paise"] == 100000
    with ThreadPoolExecutor(2) as workers:
        results = list(workers.map(lambda _: patient.post(path, json={}).status_code, range(2)))
    assert results == [200, 200]
    assert patient.get("/api/finance/wallet").json()["balance_paise"] == 48000
    assert (
        len(rows("select 1 from virtual_transfers where order_id=%s and kind='payment'", order))
        == 1
    )
    x.act("pharmacy", "pack", order=order, text="Training", expiry=END)
    x.act("ops", "dispatch", order=order)
    x.act("ops", "deliver", order=order)
    result = patient.get(f"/api/finance/orders/{order}").json()
    assert result["state"] == "settled" and result["settled_paise"] == 52000
    for identifier, expected in [(case.tenant + "pharmacy", 50000), (case.tenant + "ops", 1500)]:
        kind = "pharmacy" if identifier.endswith("pharmacy") else "delivery"
        assert (
            rows(
                "select balance_paise from virtual_accounts where id=%s",
                ("pharmacy_org:" + case.tenant if kind == "pharmacy" else kind + ":" + identifier),
            )[0]["balance_paise"]
            == expected
        )
    assert (
        rows("select balance_paise from virtual_accounts where id='system:platform'")[0][
            "balance_paise"
        ]
        >= 500
    )
    assert_balanced()
    inbox = patient.get("/api/finance/notifications").json()
    assert inbox["unread"] >= 2
    assert [n["title"] for n in inbox["items"]].count("Virtual payment confirmed") == 1
    identifier = inbox["items"][0]["id"]
    assert patient.post(f"/api/finance/notifications/{identifier}/read", json={}).is_success


def test_expired_reservation_cannot_debit_wallet_before_worker_runs(case, monkeypatch):
    x, order, patient, admin = prepare(case, monkeypatch)
    fund(admin, x.p)
    with connect() as c:
        c.execute("update orders set deadline=now()-interval '1 minute' where id=%s", (order,))
    path = f"/api/finance/orders/{order}"
    assert patient.post(path + "/pay", json={}).status_code == 409
    assert patient.post(path + "/method", json={"method": "cod"}).status_code == 409
    assert patient.get("/api/finance/wallet").json()["balance_paise"] == 100000
    assert not rows("select 1 from virtual_transfers where order_id=%s", order)
    tick()
    assert patient.get(path).json()["state"] == "cancelled"
    assert_balanced()


def test_qr_cannot_debit_after_pack_expiry_before_worker_runs(case, monkeypatch):
    x, order, patient, admin = prepare(case, monkeypatch)
    fund(admin, x.p)
    path = f"/api/finance/orders/{order}"
    assert patient.post(path + "/method", json={"method": "qr"}).is_success
    x.act("pharmacy", "pack", order=order, text="Training", expiry=END)
    x.act("ops", "dispatch", order=order)
    ops = web()
    assert ops.post("/api/login", json=dict(login=case.tenant + "ops", secret=secret)).is_success
    token = ops.post(path + "/qr", json={}).json()["token"]
    checkout = "/api/finance/checkout/" + token
    with connect() as c:
        c.execute("update orders set expiry=current_date where id=%s", (order,))
    assert patient.post(checkout, json={}).status_code == 409
    assert patient.get(checkout).json()["state"] == "expired"
    assert ops.post(path + "/qr", json={}).status_code == 409
    assert patient.get("/api/finance/wallet").json()["balance_paise"] == 100000
    assert not rows("select 1 from virtual_transfers where order_id=%s", order)
    assert_balanced()


def test_virtual_cancellation_refunds_exactly_once(case, monkeypatch):
    x, order, patient, admin = prepare(case, monkeypatch)
    fund(admin, x.p)
    assert patient.post(f"/api/finance/orders/{order}/pay", json={}).is_success
    x.act("patient", "cancel", order=order)
    assert patient.get("/api/finance/wallet").json()["balance_paise"] == 100000
    state = patient.get(f"/api/finance/orders/{order}").json()
    assert state["state"] == "refunded" and state["refunded_paise"] == 52000
    inbox = patient.get("/api/finance/notifications").json()
    assert [n["title"] for n in inbox["items"]].count("Virtual refund credited") == 1
    assert (
        len(rows("select 1 from virtual_transfers where order_id=%s and kind='refund'", order)) == 1
    )
    assert_balanced()


def test_virtual_partial_delivery_refunds_undelivered_medicine(case, monkeypatch):
    x, order, patient, admin = prepare(case, monkeypatch, packs=2)
    fund(admin, x.p, 200000)
    assert patient.post(f"/api/finance/orders/{order}/pay", json={}).is_success
    x.act("pharmacy", "pack", order=order, text="Training", expiry=END)
    x.act("ops", "dispatch", order=order)
    x.act("ops", "partial", order=order, quantity=1, text="One pack returned")
    result = patient.get(f"/api/finance/orders/{order}").json()
    assert (
        result["paid_paise"] == 102000
        and result["settled_paise"] == 52000
        and result["refunded_paise"] == 50000
    )
    assert patient.get("/api/finance/wallet").json()["balance_paise"] == 148000
    assert_balanced()


def test_virtual_cod_debits_only_at_handover(case, monkeypatch):
    x, order, patient, admin = prepare(case, monkeypatch)
    fund(admin, x.p)
    assert patient.post(f"/api/finance/orders/{order}/method", json={"method": "cod"}).is_success
    x.act("pharmacy", "pack", order=order, text="Training", expiry=END)
    x.act("ops", "dispatch", order=order)
    assert patient.get("/api/finance/wallet").json()["balance_paise"] == 100000
    assert patient.post(f"/api/finance/orders/{order}/pay", json={}).status_code == 409
    x.act("ops", "deliver", order=order)
    assert patient.get("/api/finance/wallet").json()["balance_paise"] == 48000
    assert_balanced()


def test_internal_qr_requires_the_matching_patient_wallet(case, monkeypatch):
    x, order, patient, admin = prepare(case, monkeypatch)
    fund(admin, x.p)
    assert patient.post(f"/api/finance/orders/{order}/method", json={"method": "qr"}).is_success
    x.act("pharmacy", "pack", order=order, text="Training", expiry=END)
    x.act("ops", "dispatch", order=order)
    ops = web()
    assert ops.post("/api/login", json=dict(login=case.tenant + "ops", secret=secret)).is_success
    quote = ops.post(f"/api/finance/orders/{order}/qr", json={})
    assert quote.is_success
    token = quote.json()["token"]
    path = "/api/finance/checkout/" + token
    assert web().get(path).json()["amount_paise"] == 52000
    assert web().post(path, json={}).status_code == 401
    assert ops.post(path, json={}).status_code == 403
    for _ in range(2):
        assert patient.post(path, json={}).json()["state"] == "paid"
    assert patient.get("/api/finance/wallet").json()["balance_paise"] == 48000
    x.act("ops", "deliver", order=order)
    assert patient.get(path).json()["state"] == "settled"
    assert_balanced()


def test_paid_return_waits_for_pharmacy_reconciliation(case, monkeypatch):
    from service import quarantine

    x, order, patient, admin = prepare(case, monkeypatch)
    fund(admin, x.p)
    assert patient.post(f"/api/finance/orders/{order}/pay", json={}).is_success
    x.act("pharmacy", "pack", order=order, text="Training", expiry=END)
    x.act("ops", "dispatch", order=order)
    x.act("ops", "cancel_parcel", order=order)
    assert patient.get("/api/finance/wallet").json()["balance_paise"] == 48000
    with connect() as c:
        quarantine(
            c, dict(role="pharmacy", tenant=case.tenant, login=case.tenant + "pharmacy"), order
        )
    assert patient.get("/api/finance/wallet").json()["balance_paise"] == 100000
    assert patient.get(f"/api/finance/orders/{order}").json()["state"] == "refunded"
    assert_balanced()


def test_notification_read_unread_filter_and_recipient_scope(case, monkeypatch):
    x, _, patient, admin = prepare(case, monkeypatch)
    fund(admin, x.p)
    original = patient.get("/api/finance/notifications").json()
    identifier = original["items"][0]["id"]
    path = f"/api/finance/notifications/{identifier}/read"
    assert admin.post(path, json={"read": False}).status_code == 404
    assert patient.post(path, json={"read": True}).is_success
    assert all(
        row["id"] != identifier
        for row in patient.get("/api/finance/notifications?unread_only=true").json()["items"]
    )
    assert patient.post(path, json={"read": False}).is_success
    unread = patient.get("/api/finance/notifications?unread_only=true").json()
    assert any(row["id"] == identifier and row["read_at"] is None for row in unread["items"])
    assert unread["unread"] == original["unread"]
    assert patient.post(path, json={"read": "false"}).status_code == 422
    assert patient.get("/api/finance/notifications?before=0").status_code == 422


def test_operational_inbox_without_wallet(case, monkeypatch):
    monkeypatch.setenv("VIRTUAL_FINANCE", "0")
    x = case.new()
    tick()
    order = x.item()
    x.act("patient", "cancel", order=order)
    clinic = web()
    assert clinic.post(
        "/api/login", json=dict(login=case.tenant + "clinic", secret=secret)
    ).is_success
    inbox = clinic.get("/api/finance/notifications").json()
    assert {"Refill reminder available", "Refill order confirmed", "Order cancelled"} <= {
        row["title"] for row in inbox["items"]
    }
    key = inbox["items"][0]["id"]
    assert clinic.post(f"/api/finance/notifications/{key}/read", json={}).is_success
    assert clinic.get("/api/finance/notifications").json()["unread"] == inbox["unread"] - 1
    assert clinic.get("/api/finance/wallet").status_code in (403, 404)


def test_assisted_cod_without_patient_session(case, monkeypatch):
    from test_app import client
    from test_rc4 import admin

    monkeypatch.setenv("VIRTUAL_FINANCE", "1")
    # Provision funds through the same organisation policy and funding API staff use.
    owner = admin(case.tenant)
    assert owner.post(
        "/api/finance/policy",
        json=dict(
            tenant=case.tenant,
            opening_paise=0,
            delivery_paise=450,
            platform_paise=50,
            funding_limit_paise=50000,
            revision=0,
        ),
    ).is_success
    x = case.new()
    tick()
    fund(owner, x.p, 25000)
    clinic = client(case.tenant + "clinic")
    offer = x.items()[0]
    path = f"/api/control/assisted/{x.p}"
    body = dict(
        key=str(uuid4()),
        op="confirm",
        item=offer["id"],
        cycle=offer["cycle"],
        version=1,
        confirmed=True,
        evidence="in_person",
        cod_total_paise=12500,
    )
    assert clinic.post(path, json={**body, "cod_total_paise": 12499}).status_code == 409
    assert not rows("select id from orders where item=%s", offer["id"])
    for _ in range(2):
        assert clinic.post(path, json=body).is_success
    order = rows("select id from orders where item=%s", offer["id"])[0]["id"]
    assert rows("select method,state from financial_orders where order_id=%s", order) == [
        dict(method="cod", state="unpaid")
    ]
    x.act("pharmacy", "pack", order=order, text="Batch", expiry=END)
    x.act("ops", "dispatch", order=order)
    x.act("ops", "deliver", order=order)
    assert (
        rows("select settled_paise from financial_orders where order_id=%s", order)[0][
            "settled_paise"
        ]
        == 12500
    )
    assert_balanced()
