"""Empty-schema organisation registration through the public API."""

import json
import os
import secrets

import pytest
from fastapi.testclient import TestClient

from app import app
from db import account, connect, digest, init, pool

PASSWORD = "Synthetic-owner-password-2026"


@pytest.fixture
def empty_install(monkeypatch, tmp_path):
    assert os.environ.get("TEST_EMPTY_DB") == "yes"
    if pool.cache_info().currsize:
        pool().close()
    pool.cache_clear()
    monkeypatch.setenv("DATABASE_SCHEMA", "empty_" + secrets.token_hex(6))
    monkeypatch.setenv("ACCOUNT_INBOX", str(tmp_path))
    monkeypatch.setenv("ACCOUNT_ORIGIN", "http://127.0.0.1:8317")
    init()
    with connect() as c:
        assert c.execute("select count(*) n from staff").fetchone()["n"] == 0
        assert c.execute("select count(*) n from patients").fetchone()["n"] == 0
        from bootstrap import provision

        platform_codes = provision(
            c,
            "platform",
            "installation owner",
            "Platform",
            "operator",
            "platform@example.test",
            PASSWORD,
        )
    client = TestClient(
        app,
        base_url="https://testserver",
        headers={"x-medloop": "1"},
        client=(secrets.token_hex(8), 1234),
    )
    client.bootstrap_factor = platform_codes[0]
    yield client, tmp_path
    pool().close()
    pool.cache_clear()


def registration():
    return dict(
        name="Fictional Clinic",
        kind="clinic",
        contact="owner@example.test",
        representative="Training Owner",
        address="Training address",
        mobile="+910000001234",
        service_location="Training area",
        login="clinic-owner",
        secret=PASSWORD,
    )


@pytest.mark.parametrize("owner_password", [PASSWORD, " " + PASSWORD + " "])
def test_empty_registration_requires_contact_and_independent_approval(
    empty_install, owner_password
):
    visitor, inbox = empty_install
    response = visitor.post("/api/registration", json={**registration(), "secret": owner_password})
    assert response.status_code == 202
    assert "codes" not in response.json()
    assert (
        visitor.post("/api/login", json=dict(login="clinic-owner", secret=PASSWORD)).status_code
        == 401
    )
    with connect() as c:
        organisation = c.execute("select * from organisations").fetchone()
        assert not organisation["proof"] and organisation["legal_status"] == "deferred"
        assert not organisation["contact_verified"]
    operator = TestClient(app, base_url="https://testserver", headers={"x-medloop": "1"})
    assert operator.post(
        "/api/login", json=dict(login="operator", secret=PASSWORD, factor=visitor.bootstrap_factor)
    ).is_success
    decision = dict(name="Fictional Clinic", state="review", revision=1)
    assert operator.post("/api/control/decision", json=decision).is_success
    approve = dict(name="Fictional Clinic", state="approved", revision=2, verified=True)
    assert operator.post("/api/control/decision", json=approve).status_code == 422
    mail = json.loads(next((inbox / digest("owner@example.test")).glob("*.json")).read_text())
    token = mail["link"].split("/")[-1]
    assert (
        visitor.post(
            "/api/registration/verify", json=dict(token=token, secret="wrong-password-long")
        ).status_code
        == 400
    )
    if owner_password != owner_password.strip():
        rejected = visitor.post(
            "/api/registration/verify", json=dict(token=token, secret=owner_password.strip())
        )
        assert rejected.status_code == 400
    verified = visitor.post(
        "/api/registration/verify", json=dict(token=token, secret=owner_password)
    )
    assert verified.is_success
    codes = verified.json()["codes"]
    assert len(codes) == 10 and len(set(codes)) == 10
    assert (
        visitor.post(
            "/api/registration/verify", json=dict(token=token, secret=PASSWORD)
        ).status_code
        == 400
    )
    approval = operator.post("/api/control/decision", json=approve)
    assert approval.is_success
    assert approval.json() is True
    signed_in = visitor.post(
        "/api/login", json=dict(login="clinic-owner", secret=owner_password, factor=codes[0])
    )
    assert signed_in.status_code == 200
    workspace = visitor.get("/api/work").json()
    assert workspace["user"]["role"] == "org_admin" and workspace["patients"] == []
    assert visitor.get("/api/control/overview").is_success
    with connect() as c:
        assert c.execute("select count(*) n from patients").fetchone()["n"] == 0
        assert c.execute("select count(*) n from stock").fetchone()["n"] == 0
        assert c.execute("select count(*) n from windows").fetchone()["n"] == 2
    assert visitor.post("/api/registration", json=registration()).status_code == 409


def test_owner_password_fields_preserve_spaces():
    from onboarding import Confirmation, Registration, Resend

    password = " " + PASSWORD + " "
    models = [
        Registration(**{**registration(), "secret": password}),
        Resend(login="clinic-owner", secret=password),
        Confirmation(token="x" * 48, secret=password),
    ]
    assert all(model.secret == password for model in models)


def test_registration_fails_honestly_without_delivery(empty_install, monkeypatch):
    visitor, _ = empty_install
    monkeypatch.delenv("ACCOUNT_INBOX")
    assert visitor.post("/api/registration", json=registration()).status_code == 503
    with connect() as c:
        assert not c.execute("select 1 from organisations").fetchone()


def test_dynamic_catalogue_and_versioned_price(empty_install, monkeypatch):
    monkeypatch.setenv("VIRTUAL_FINANCE", "1")
    visitor, _ = empty_install
    from datetime import date, timedelta
    from uuid import uuid4

    from service import Line

    with connect() as c:
        account(c, "Fictional Pharmacy", "pharmacy", "new-pharmacist", PASSWORD)
    pharmacist = TestClient(app, base_url="https://testserver", headers={"x-medloop": "1"})
    assert pharmacist.post(
        "/api/login", json=dict(login="new-pharmacist", secret=PASSWORD)
    ).is_success
    assert pharmacist.get("/api/control/inventory").json() == []
    medicine = dict(
        sku="MED-A42",
        name="Synthetic tablets",
        pack_size=30,
        unit="tablets",
        price=500,
        active=True,
        revision=0,
    )
    assert visitor.post("/api/catalogue", json=medicine).status_code == 401
    assert pharmacist.post("/api/catalogue", json=medicine).is_success
    assert Line(sku="MED-A42", days=30, remaining=2).sku == "MED-A42"
    inventory = pharmacist.get("/api/control/inventory").json()
    assert inventory[0]["name"] == "Synthetic tablets" and inventory[0]["qty"] == 0
    stock = dict(
        key=str(uuid4()),
        sku="MED-A42",
        batch="BATCH42",
        expiry=str(date.today() + timedelta(days=100)),
        delta=5,
        minimum=1,
        reason="initial",
    )
    assert pharmacist.post("/api/control/inventory", json=stock).is_success
    assert pharmacist.get("/api/control/inventory").json()[0]["qty"] == 5
    assert (
        pharmacist.post(
            "/api/control/inventory",
            json={**stock, "key": str(uuid4()), "batch": "OTHER42", "delta": 1},
        ).status_code
        == 409
    )
    assert pharmacist.post("/api/control/inventory", json=stock).is_success

    assert len(pharmacist.get("/api/control/inventory?q=MED").json()) == 1
    assert pharmacist.get("/api/control/inventory?q=no-match").json() == []
    assert pharmacist.get("/api/control/inventory?offset=100").json() == []
    history = pharmacist.get("/api/control/inventory/MED-A42/history")
    assert history.is_success
    assert history.json()[0]["delta"] == 5
    assert pharmacist.get("/api/control/inventory/UNKNOWN/history").status_code == 404
    from inventory import expiry_alerts, stock_alert

    with connect() as c:
        c.execute("update stock_lots set expiry=current_date where sku='MED-A42'")
        stock_alert(c, "Fictional Pharmacy", "MED-A42", "warning-once")
        stock_alert(c, "Fictional Pharmacy", "MED-A42", "warning-once")
        expiry_alerts(c)
        expiry_alerts(c)
        assert (
            c.execute(
                "select count(*) n from app_notifications where event_key='stock:warning-once'"
            ).fetchone()["n"]
            == 1
        )
        assert (
            c.execute(
                "select count(*) n from app_notifications where event_key like 'expiry:%%'"
            ).fetchone()["n"]
            == 1
        )

    assert pharmacist.post(
        "/api/catalogue", json={**medicine, "price": 600, "revision": 1}
    ).is_success
    assert (
        pharmacist.post(
            "/api/catalogue", json={**medicine, "price": 700, "revision": 1}
        ).status_code
        == 409
    )
    assert pharmacist.get("/api/control/inventory").json()[0]["price"] == 600


def test_empty_install_cross_organisation_refill_and_virtual_settlement(empty_install, monkeypatch):
    from datetime import date, datetime, timedelta, timezone
    from io import BytesIO
    from uuid import uuid4

    from PIL import Image

    from service import tick

    monkeypatch.setenv("VIRTUAL_FINANCE", "1")
    visitor, inbox = empty_install

    def client():
        return TestClient(
            app,
            base_url="https://testserver",
            headers={"x-medloop": "1"},
            client=(secrets.token_hex(8), 1234),
        )

    operator = client()
    assert operator.post(
        "/api/login", json=dict(login="operator", secret=PASSWORD, factor=visitor.bootstrap_factor)
    ).is_success

    def latest(email, event):
        files = (inbox / digest(email)).glob("*.json")
        items = [
            json.loads(path.read_text())
            for path in sorted(files, key=lambda path: path.stat().st_mtime_ns)
        ]
        return [item for item in items if item["event"] == event][-1]

    def organisation(name, kind, email, login):
        body = {**registration(), "name": name, "kind": kind, "contact": email, "login": login}
        assert visitor.post("/api/registration", json=body).status_code == 202
        token = latest(email, "organisation-verify")["link"].split("/")[-1]
        codes = visitor.post(
            "/api/registration/verify", json=dict(token=token, secret=PASSWORD)
        ).json()["codes"]
        for state, revision in (("review", 1), ("approved", 2)):
            assert operator.post(
                "/api/control/decision",
                json=dict(name=name, state=state, revision=revision, verified=True),
            ).is_success
        owner = client()
        assert owner.post(
            "/api/login", json=dict(login=login, secret=PASSWORD, factor=codes[0])
        ).is_success
        return owner

    clinic_owner = organisation(
        "Fresh Clinic", "clinic", "clinic-owner@example.test", "fresh-clinic-owner"
    )
    pharmacy_owner = organisation(
        "Fresh Pharmacy", "pharmacy", "pharmacy-owner@example.test", "fresh-pharmacy-owner"
    )

    profile = clinic_owner.get("/api/organisation/profile").json()
    fields = {
        key: profile[key]
        for key in ("revision", "representative", "address", "mobile", "service_location")
    }
    assert clinic_owner.post(
        "/api/organisation/profile",
        json={**fields, "service_areas": ["Training area", "Depot area"]},
    ).is_success

    def staff(owner, organisation, email, role):
        applicant = client()
        assert (
            applicant.post(
                "/api/accounts/request", json=dict(email=email, organisation=organisation)
            ).status_code
            == 202
        )
        key = owner.post("/api/control/ticket", json=dict(role=role)).json()["key"]
        headers = {"x-review": key}
        queue = owner.post("/api/accounts/queue", json={}, headers=headers).json()
        item = next(row for row in queue["applications"] if row["email"] == email)["id"]
        approval = owner.post(
            "/api/accounts/decision",
            json=dict(item=item, action="approve", verified=True),
            headers=headers,
        )
        assert approval.is_success and "codes" not in approval.json()
        codes = latest(email, "verification codes")["codes"]
        invitation = latest(email, "activate")
        token = invitation["link"].split("/")[-1]
        assert applicant.post(
            "/api/accounts/finish",
            json=dict(purpose="activate", token=token, secret=PASSWORD, factor=codes[0]),
        ).is_success
        assert applicant.post(
            "/api/login", json=dict(login=invitation["login"], secret=PASSWORD, factor=codes[1])
        ).is_success
        return applicant, invitation["login"]

    clinic, clinic_login = staff(
        clinic_owner, "Fresh Clinic", "clinic-staff@example.test", "clinic"
    )
    pharmacy, pharmacy_login = staff(
        pharmacy_owner, "Fresh Pharmacy", "pharmacy-staff@example.test", "pharmacy"
    )
    courier, courier_login = staff(
        pharmacy_owner, "Fresh Pharmacy", "courier-staff@example.test", "ops"
    )
    assert (
        pharmacy.post("/api/partners/context", json=dict(tenant="Fresh Clinic")).status_code == 403
    )
    request = clinic_owner.post("/api/partners", json=dict(partner="Fresh Pharmacy")).json()["id"]
    assert pharmacy_owner.post(
        f"/api/partners/{request}",
        json=dict(action="accept", pharmacy=pharmacy_login, desk=courier_login),
    ).is_success
    medicine = dict(
        sku="REG-MED42",
        name="Synthetic medicine",
        pack_size=30,
        unit="tablets",
        price=500,
        active=True,
        revision=0,
    )
    assert pharmacy.post("/api/catalogue", json=medicine).is_success
    expiry = str(date.today() + timedelta(days=180))
    assert pharmacy.post(
        "/api/control/inventory",
        json=dict(
            key=str(uuid4()),
            sku="REG-MED42",
            batch="LOT42",
            expiry=expiry,
            delta=10,
            minimum=1,
            reason="receipt",
        ),
    ).is_success
    for person in (pharmacy, courier):
        assert person.post("/api/partners/context", json=dict(tenant="Fresh Clinic")).is_success
        assert person.get("/api/work").json()["user"]["home_tenant"] == "Fresh Pharmacy"
    policy = dict(
        tenant="Fresh Clinic",
        delivery_paise=1500,
        platform_paise=500,
        funding_limit_paise=200000,
        opening_paise=0,
        revision=0,
    )
    assert clinic_owner.post("/api/finance/policy", json=policy).is_success
    invite = clinic.post(
        "/api/invite",
        json=dict(
            name="Fictional Patient",
            language="English",
            record_key="CASE-001",
            pharmacy=pharmacy_login,
            desk=courier_login,
        ),
    )
    assert invite.is_success, invite.json()
    patient_id = invite.json()["id"]
    patient = client()
    monkeypatch.setenv("MEDLOOP_MODE", "staging")
    assert (
        patient.post("/api/login", json=dict(login="", secret=invite.json()["code"])).status_code
        == 401
    )
    monkeypatch.setenv("PATIENT_ACCESS", "invitation")
    assert patient.post("/api/login", json=dict(login="", secret=invite.json()["code"])).is_success
    assert patient.get("/api/work").is_success
    monkeypatch.setenv("MEDLOOP_MODE", "training")
    assert patient.post(
        f"/api/{patient_id}/action", json=dict(op="consent", version=0, messaging=True)
    ).is_success
    source = BytesIO()
    Image.new("RGB", (300, 120), "white").save(source, format="PNG")
    assert clinic.post(
        f"/api/{patient_id}/upload?version=0",
        files={"file": ("synthetic.png", source.getvalue(), "image/png")},
    ).is_success
    assert pharmacy.post(
        f"/api/{patient_id}/action",
        json=dict(
            op="approve",
            version=1,
            text="Human review of synthetic record",
            expiry=expiry,
            lines=[dict(sku="REG-MED42", days=30, remaining=2)],
        ),
    ).is_success
    tick()
    details = patient.get(f"/api/{patient_id}/details").json()
    item = details["items"][0]
    assert item["status"] == "Offered"
    order = patient.post(
        f"/api/{patient_id}/action",
        json=dict(op="confirm", version=1, item=item["id"], cycle=item["cycle"]),
    ).json()
    assert isinstance(order, int), order

    assert pharmacy.post(
        "/api/catalogue", json={**medicine, "price": 600, "revision": 1}
    ).is_success
    assert patient.get(f"/api/finance/orders/{order}").json()["medicine_paise"] == 50000
    assert pharmacy.post(
        "/api/catalogue", json={**medicine, "price": 500, "revision": 2}
    ).is_success
    assert clinic_owner.post(
        "/api/finance/fund", json=dict(key=str(uuid4()), patient=patient_id, amount_paise=100000)
    ).is_success
    assert patient.post(f"/api/finance/orders/{order}/pay", json={}).is_success
    assert patient.get("/api/finance/wallet").json()["balance_paise"] == 48000
    assert pharmacy.post(
        f"/api/{patient_id}/action",
        json=dict(op="pack", version=1, order=order, text="LOT42", expiry=expiry),
    ).is_success
    ref = pharmacy.get(f"/api/{patient_id}/details").json()["orders"][0]["parcel"]["ref"]
    for action in ("dispatch", "deliver"):
        work = courier.get("/api/work").json()
        parcel = next(row for row in work["orders"] if row["id"] == order)["parcel"]
        assert courier.post(
            "/api/parcel/dispatch/" + ref,
            json=dict(
                action=action,
                expected=parcel["latest"] or 0,
                **(
                    {
                        "report": dict(
                            area="Training area",
                            observed=(
                                datetime.now(timezone.utc) - timedelta(minutes=1)
                            ).isoformat(),
                            eta=(datetime.now(timezone.utc) + timedelta(minutes=30)).isoformat(),
                        )
                    }
                    if action == "dispatch"
                    else {}
                ),
            ),
        ).is_success
    assert pharmacy.get("/api/finance/wallet").json()["balance_paise"] == 50000
    assert courier.get("/api/finance/wallet").json()["balance_paise"] == 1500
    assert operator.get("/api/finance/wallet").json()["balance_paise"] == 500
    report = clinic_owner.get("/api/finance/reports").json()
    assert report["totals"]["paid_paise"] == 52000 and report["totals"]["settled_paise"] == 52000
    assert report["discrepancies"] == 0
    totals = operator.get("/api/control/overview").json()["summary"]
    assert totals["organisations"] == 2 and totals["staff"] == 6 and totals["partnerships"] == 1
    assert pharmacy_owner.get("/api/finance/notifications").json()["unread"] > 0

    assert patient.get("/api/finance/notifications").json()["unread"] > 0
    assert pharmacy.get("/api/control/inventory").json()[0]["qty"] == 9
    dashboard = pharmacy.get("/api/work").json()["pharmacy_summary"]
    assert dashboard["products"] == 1 and dashboard["usable"] == 9
    assert dashboard["reserved"] == 0 and dashboard["delivering"] == 0
    assert courier.get("/api/work").json()["orders"][0]["parcel"]["accepted_at"]
    assert clinic_owner.get("/api/finance/notifications").json()["unread"] > 0

    assert clinic_owner.get(f"/api/{patient_id}/details").status_code == 404
    final = patient.get(f"/api/{patient_id}/details").json()
    assert final["items"][0]["status"] == "Scheduled"
    assert final["orders"][0]["status"] == "Delivered"
    with connect() as c:
        assert c.execute("select count(*) n from patients").fetchone()["n"] == 1
        assert (
            c.execute("select stock_tenant from orders where id=%s", (order,)).fetchone()[
                "stock_tenant"
            ]
            == "Fresh Pharmacy"
        )
        assert c.execute("select sum(balance_paise) n from virtual_accounts").fetchone()["n"] == 0

    second = clinic.post(
        "/api/invite",
        json=dict(
            name="Second Fictional Patient",
            language="English",
            record_key="CASE-002",
            pharmacy=pharmacy_login,
            desk=courier_login,
        ),
    ).json()
    second_patient = client()
    assert second_patient.post("/api/login", json=dict(login="", secret=second["code"])).is_success
    second_id = second["id"]
    assert second_patient.post(
        f"/api/{second_id}/action", json=dict(op="consent", version=0, messaging=True)
    ).is_success
    assert clinic.post(
        f"/api/{second_id}/upload?version=0",
        files={"file": ("synthetic.png", source.getvalue(), "image/png")},
    ).is_success
    assert pharmacy.post(
        f"/api/{second_id}/action",
        json=dict(
            op="approve",
            version=1,
            text="Human review of synthetic record",
            expiry=expiry,
            lines=[dict(sku="REG-MED42", days=30, remaining=2)],
        ),
    ).is_success
    tick()
    second_item = second_patient.get(f"/api/{second_id}/details").json()["items"][0]
    second_order = second_patient.post(
        f"/api/{second_id}/action",
        json=dict(op="confirm", version=1, item=second_item["id"], cycle=second_item["cycle"]),
    ).json()
    assert clinic_owner.post(
        "/api/finance/fund", json=dict(key=str(uuid4()), patient=second_id, amount_paise=100000)
    ).is_success
    assert second_patient.post(f"/api/finance/orders/{second_order}/pay", json={}).is_success
    assert pharmacy.post(
        f"/api/{second_id}/action",
        json=dict(op="pack", version=1, order=second_order, text="LOT42", expiry=expiry),
    ).is_success
    assert pharmacy_owner.post(f"/api/partners/{request}", json=dict(action="revoke")).is_success
    assert pharmacy.get("/api/work").status_code == 401
    next_code = latest("pharmacy-staff@example.test", "verification codes")["codes"][2]
    assert pharmacy.post(
        "/api/login", json=dict(login=pharmacy_login, secret=PASSWORD, factor=next_code)
    ).is_success
    assert (
        pharmacy.post("/api/partners/context", json=dict(tenant="Fresh Clinic")).status_code == 403
    )
    returns = pharmacy.get("/api/partners/returns").json()
    assert [row["id"] for row in returns] == [second_order]
    assert "name" not in returns[0] and "patient" not in returns[0]
    assert second_patient.get("/api/finance/wallet").json()["balance_paise"] == 48000
    assert pharmacy.post(
        f"/api/partners/returns/{second_order}", json=dict(confirmed=True)
    ).is_success
    assert second_patient.get("/api/finance/wallet").json()["balance_paise"] == 100000
    assert pharmacy.get("/api/control/inventory").json()[0]["qty"] == 8
    assert pharmacy.get("/api/finance/wallet").json()["balance_paise"] == 50000
    with connect() as c:
        assert c.execute("select sum(balance_paise) n from virtual_accounts").fetchone()["n"] == 0


def test_platform_bootstrap_cannot_be_repeated(empty_install):
    from bootstrap import provision

    with pytest.raises(ValueError, match="already complete"):
        with connect() as c:
            provision(
                c,
                "platform",
                "another operator",
                "Other Platform",
                "other-operator",
                "other@example.test",
                PASSWORD,
            )
    with connect() as c:
        assert c.execute("select count(*) n from staff where role='platform'").fetchone()["n"] == 1


def test_restricted_host_cannot_register_organisations(empty_install, monkeypatch):
    visitor, _ = empty_install
    monkeypatch.setenv("RESTRICTED_DEMO", "1")
    assert visitor.post("/api/registration", json=registration()).status_code == 403
    legacy = {
        key: registration()[key] for key in ("name", "kind", "contact", "representative", "address")
    }
    assert (
        visitor.post(
            "/api/control/enrol", json={**legacy, "registration": "REG-42", "proof": "A" * 16}
        ).status_code
        == 403
    )

    with connect() as c:
        assert c.execute("select count(*) n from organisations").fetchone()["n"] == 0


def test_expired_owner_link_can_be_reissued_without_disclosing_account(empty_install):
    visitor, inbox = empty_install
    assert visitor.post("/api/registration", json=registration()).status_code == 202
    mailbox = inbox / digest(registration()["contact"])
    original = json.loads(next(mailbox.glob("*.json")).read_text())["link"].split("/")[-1]
    with connect() as c:
        c.execute("update organisation_owners set expires=now()-interval '1 minute'")
    assert (
        visitor.post(
            "/api/registration/verify", json=dict(token=original, secret=PASSWORD)
        ).status_code
        == 400
    )
    assert (
        visitor.post(
            "/api/registration/resend", json=dict(login="clinic-owner", secret=PASSWORD)
        ).status_code
        == 202
    )
    messages = [
        json.loads(p.read_text())
        for p in sorted(mailbox.glob("*.json"), key=lambda p: p.stat().st_mtime_ns)
    ]
    replacement = messages[-1]["link"].split("/")[-1]
    assert replacement != original
    assert (
        visitor.post(
            "/api/registration/verify", json=dict(token=original, secret=PASSWORD)
        ).status_code
        == 400
    )
    assert visitor.post(
        "/api/registration/verify", json=dict(token=replacement, secret=PASSWORD)
    ).is_success
    denied = visitor.post(
        "/api/registration/resend", json=dict(login="missing-owner", secret=PASSWORD)
    )
    assert denied.status_code == 202 and "token" not in denied.json()


def test_organisation_communication_templates_are_persistent_and_scoped(empty_install, monkeypatch):
    visitor, inbox = empty_install
    from notification_settings import prepared_adapter
    from provider_http import ProviderTransport

    def no_sending(*args, **kwargs):
        raise AssertionError("Configuration must not send external messages")

    monkeypatch.setattr(ProviderTransport, "request", no_sending)
    operator = TestClient(app, base_url="https://testserver", headers={"x-medloop": "1"})
    assert operator.post(
        "/api/login", json=dict(login="operator", secret=PASSWORD, factor=visitor.bootstrap_factor)
    ).is_success

    def owner(name, email, login):
        body = {**registration(), "name": name, "contact": email, "login": login}
        assert visitor.post("/api/registration", json=body).status_code == 202
        mail = json.loads(next((inbox / digest(email)).glob("*.json")).read_text())
        result = visitor.post(
            "/api/registration/verify",
            json=dict(token=mail["link"].split("/")[-1], secret=PASSWORD),
        )
        assert result.is_success
        for state, revision in (("review", 1), ("approved", 2)):
            assert operator.post(
                "/api/control/decision",
                json=dict(name=name, state=state, revision=revision, verified=True),
            ).is_success
        client = TestClient(app, base_url="https://testserver", headers={"x-medloop": "1"})
        assert client.post(
            "/api/login", json=dict(login=login, secret=PASSWORD, factor=result.json()["codes"][0])
        ).is_success
        return client

    clinic = owner("Template Clinic", "template-one@example.test", "template-one")
    other = owner("Another Clinic", "template-two@example.test", "template-two")
    route = "/api/organisation/communications"
    assert visitor.get(route).status_code == 401
    assert clinic.get(route).json()["revision"] == 0
    config = dict(
        account_sid="AC" + "0" * 32,
        messaging_service="MG" + "0" * 32,
        revision=0,
        templates=[
            dict(
                channel="whatsapp",
                language="English",
                event="confirmed",
                content_sid="HX" + "0" * 32,
            )
        ],
    )
    assert clinic.post(route, json=config).is_success
    saved = clinic.get(route).json()
    assert saved["revision"] == 1 and saved["templates"] == config["templates"]
    assert saved["external_delivery"] == "disabled"
    assert other.get(route + "?tenant=Template%20Clinic").json()["revision"] == 0
    assert clinic.post(route, json=config).status_code == 409
    assert clinic.post(route, json={**config, "tenant": "Another Clinic"}).status_code == 422
    assert (
        clinic.post(
            route, json={**config, "revision": 1, "templates": config["templates"] * 2}
        ).status_code
        == 422
    )
    with connect() as c:
        adapter = prepared_adapter(c, "Template Clinic")
        assert adapter.templates[("whatsapp", "English", "confirmed")] == "HX" + "0" * 32
    assert clinic.post(route, json={**config, "revision": 1, "templates": []}).is_success
    assert clinic.get(route).json()["templates"] == []
