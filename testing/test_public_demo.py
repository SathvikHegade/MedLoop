"""Public beta mode: fixed shared accounts, closed management routes, unchanged normal login."""

import os
import secrets
from pathlib import Path

import psycopg
import pytest
from psycopg.conninfo import conninfo_to_dict, make_conninfo

import db
import hosted_demo
import public_demo
import reset_sample
from seed import seed
from settings import validate
from test_access import web
from test_app import secret

CLEARED = {
    "DATABASE_URL",
    "DATABASE_URL_FILE",
    "PUBLIC_ORIGIN",
    "PUBLIC_DEMO",
    "SESSION_COOKIE",
    "EXTERNAL_COMMUNICATIONS",
    "OPERATIONAL_ALERTS",
    "PAYMENT_TRANSACTIONS",
    "COURIER_TRACKING",
    "VIRTUAL_FINANCE",
    "PATIENT_ACCESS",
    "DOCUMENT_ARCHIVE",
    "DATABASE_SCHEMA",
    "DATABASE_POOL_MODE",
    "DB_POOL_MIN",
    "DB_POOL_MAX",
    "TRUSTED_PROXY_IPS",
    "REMINDER_DAYS",
    "FOLLOW_UP_DAYS",
    "DEMO_SECRET",
    "TEST_CALLBACK",
    "TEST_PAYMENT_SECRET",
    "LOCAL_HTTP",
    "SIMULATOR",
    "DEMO_CLOCK",
    "ACCOUNT_INBOX",
    "ACCOUNT_ORIGIN",
    "ALERT_WEBHOOK_URL_FILE",
    "DELIVERY_PRIVATE_DIR",
}


@pytest.fixture
def clean(monkeypatch):
    for name in list(os.environ):
        if name.startswith(("MEDLOOP_", "ACCOUNT_", "SMTP_", "DELIVERY_", "TWILIO_", "CONTACT_")):
            monkeypatch.delenv(name, raising=False)
    for name in CLEARED:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("MEDLOOP_MODE", "test")
    monkeypatch.setenv("DATABASE_URL", "postgresql://test")
    return monkeypatch


def test_public_demo_is_off_by_default(clean):
    assert not public_demo.enabled()
    validate()
    assert os.getenv("PUBLIC_DEMO") is None


@pytest.mark.parametrize(
    "name,value",
    [
        ("VIRTUAL_FINANCE", "1"),
        ("PAYMENT_TRANSACTIONS", "approved"),
        ("EXTERNAL_COMMUNICATIONS", "approved"),
        ("COURIER_TRACKING", "approved"),
    ],
)
def test_public_demo_requires_payments_and_external_services_off(clean, name, value):
    clean.setenv("PUBLIC_DEMO", "1")
    validate()
    clean.setenv(name, value)
    with pytest.raises(RuntimeError, match="Public beta requires"):
        validate()


def test_public_demo_requires_a_separate_managed_database(clean):
    clean.setenv("PUBLIC_DEMO", "1")
    clean.setenv("MEDLOOP_MODE", "training")
    with pytest.raises(RuntimeError, match="separate managed database"):
        validate()
    clean.setenv("MEDLOOP_MODE", "test")
    clean.setenv("PUBLIC_DEMO", "yes")
    with pytest.raises(RuntimeError, match="Invalid PUBLIC_DEMO setting"):
        validate()


@pytest.fixture
def beta_database(monkeypatch):
    base = os.environ["DATABASE_URL"]
    name = "public_beta_" + secrets.token_hex(6)
    with psycopg.connect(base, autocommit=True) as admin:
        admin.execute("create database " + name)
    parts = conninfo_to_dict(base)
    parts["dbname"] = name
    monkeypatch.setenv("DATABASE_URL", make_conninfo(**parts))
    monkeypatch.setenv("MEDLOOP_MODE", "test")
    monkeypatch.setenv("PUBLIC_DEMO", "1")
    monkeypatch.setenv("PATIENT_ACCESS", "invitation")
    monkeypatch.setenv("VIRTUAL_FINANCE", "0")
    monkeypatch.setenv("DATABASE_SCHEMA", "public")
    db.pool.cache_clear()
    yield name
    try:
        db.pool().close()
    except Exception:
        pass
    db.pool.cache_clear()
    with psycopg.connect(base, autocommit=True) as admin:
        admin.execute("drop database if exists " + name + " with (force)")


def test_public_demo_accounts_sign_in_and_reset(beta_database):
    summary = reset_sample.reset()
    assert "3 sample patients" in summary
    assert reset_sample.reset() == summary

    client = web()
    beta = client.get("/api/beta").json()
    assert beta["public_demo"] is True
    staff = {item["role"]: item for item in beta["credentials"]["staff"]}
    assert set(staff) == {"clinic", "pharmacy", "ops"}
    assert beta["credentials"]["patient"]["code"] == public_demo.PATIENT_CODE

    for role in ("clinic", "pharmacy", "ops"):
        account = staff[role]
        payload = {
            "login": account["login"],
            "secret": account["password"],
            "factor": account["code"],
        }
        first = web()
        assert first.post("/api/login", json=payload).status_code == 200
        work = first.get("/api/work").json()
        assert work["user"]["role"] == role and work["user"]["login"] == account["login"]
        assert web().post("/api/login", json=payload).status_code == 200
        assert web().post("/api/login", json=dict(payload, factor="000000")).status_code == 401
        assert (
            web().post("/api/login", json=dict(payload, secret="wrong-password")).status_code == 401
        )

    patient = web()
    assert (
        patient.post(
            "/api/login", json={"login": "", "secret": public_demo.PATIENT_CODE}
        ).status_code
        == 200
    )
    first_patient = patient.get("/api/work").json()["user"]["patient"]
    assert first_patient
    assert patient.get("/api/work").json()["user"]["role"] == "patient"
    again = web()
    assert (
        again.post("/api/login", json={"login": "", "secret": public_demo.PATIENT_CODE}).status_code
        == 200
    )
    assert again.get("/api/work").json()["user"]["patient"] == first_patient

    clinic = web()
    assert (
        clinic.post(
            "/api/login",
            json={
                "login": staff["clinic"]["login"],
                "secret": staff["clinic"]["password"],
                "factor": staff["clinic"]["code"],
            },
        ).status_code
        == 200
    )
    assert (
        clinic.post(f"/api/{first_patient}/recover", json={"identity_checked": True}).status_code
        == 403
    )
    clinic_patients = {row["id"]: row for row in clinic.get("/api/work").json()["patients"]}
    assert clinic_patients[first_patient]["protected_code"] is True
    other_patients = [row for pid, row in clinic_patients.items() if pid != first_patient]
    assert other_patients and all(row["protected_code"] is False for row in other_patients)
    assert (
        web().post("/api/login", json={"login": "", "secret": public_demo.PATIENT_CODE}).status_code
        == 200
    )

    for login, value, factor in (
        ("platform", "x", "y"),
        ("manager", "x", "y"),
        ("ops", "x", "y"),
        ("delivery", "wrong-password", "864209"),
    ):
        r = web().post("/api/login", json={"login": login, "secret": value, "factor": factor})
        assert r.status_code == 401, login
    assert web().post("/api/login", json={"login": "", "secret": "not-the-code"}).status_code == 401

    for path in (
        "/api/accounts/request",
        "/api/accounts/help",
        "/api/accounts/forgot",
        "/api/accounts/finish",
        "/api/accounts/queue",
        "/api/accounts/close",
        "/api/accounts/decision",
        "/api/control/enrol",
        "/api/control/member",
        "/api/control/decision",
        "/api/control/overview",
        "/api/control/partner",
        "/api/registration/start",
    ):
        assert patient.post(path, json={}).status_code == 404, path

    with db.connect() as c:
        c.execute(
            """insert into organisations(name,kind,contact,address,representative,
            registration,licence,proof,proof_hash,state)
            values('Other Clinic','clinic','x@example.test','address','rep',
            'REG-OTHER','',%s,%s,'pending')""",
            (b"x", "hash"),
        )
    with pytest.raises(RuntimeError, match="separate database"):
        reset_sample.reset()


def test_login_unchanged_when_public_demo_is_off():
    seed(secret)
    assert web().get("/api/beta").json() == {"public_demo": False}
    staff = web()
    assert staff.post("/api/login", json={"login": "clinic", "secret": secret}).status_code == 200
    assert staff.get("/api/work").json()["user"]["role"] == "clinic"
    account = public_demo.ACCOUNTS[0]
    assert (
        web()
        .post(
            "/api/login",
            json={
                "login": account["login"],
                "secret": account["password"],
                "factor": account["code"],
            },
        )
        .status_code
        == 401
    )
    assert (
        web()
        .post(
            "/api/login",
            json={"login": "delivery", "secret": account["password"], "factor": account["code"]},
        )
        .status_code
        == 401
    )
    assert (
        web().post("/api/login", json={"login": "", "secret": public_demo.PATIENT_CODE}).status_code
        == 401
    )
    with pytest.raises(RuntimeError, match="PUBLIC_DEMO=1"):
        reset_sample.reset()


def supervise(monkeypatch, virtual):
    monkeypatch.setenv("MEDLOOP_MODE", "staging")
    monkeypatch.setenv("RESTRICTED_DEMO", "1")
    monkeypatch.setenv("PUBLIC_DEMO", "1")
    monkeypatch.setenv("VIRTUAL_FINANCE", virtual)
    for key in ("EXTERNAL_COMMUNICATIONS", "PAYMENT_TRANSACTIONS", "COURIER_TRACKING"):
        monkeypatch.setenv(key, "off")
    monkeypatch.setattr(hosted_demo.signal, "signal", lambda *_: None)
    launched = []

    class Child:
        def poll(self):
            return 1

        def terminate(self):
            pass

        def wait(self, timeout):
            return 0

    monkeypatch.setattr(
        hosted_demo.subprocess, "Popen", lambda command: launched.append(command) or Child()
    )
    return launched


def test_hosted_supervisor_allows_public_beta_without_virtual_finance(monkeypatch):
    launched = supervise(monkeypatch, "0")
    with pytest.raises(RuntimeError, match="supervised service exited"):
        hosted_demo.supervise()
    assert len(launched) == 2


def test_hosted_supervisor_rejects_public_beta_with_virtual_finance(monkeypatch):
    launched = supervise(monkeypatch, "1")
    with pytest.raises(ValueError, match="Restricted staging"):
        hosted_demo.supervise()
    assert not launched


def test_dockerfile_and_free_blueprint_match_public_demo():
    root = Path(__file__).resolve().parents[1]
    dockerfile = (root / "production" / "Dockerfile").read_text(encoding="utf8")
    assert "public_demo.py" in dockerfile
    assert "reset_sample.py" in dockerfile
    blueprint = (root / "render.free.yaml").read_text(encoding="utf8")
    assert "key: PUBLIC_DEMO" in blueprint and 'value: "1"' in blueprint
    assert 'key: VIRTUAL_FINANCE\n        value: "0"' in blueprint
    for key in (
        "PAYMENT_TRANSACTIONS",
        "EXTERNAL_COMMUNICATIONS",
        "COURIER_TRACKING",
        "ACCOUNT_EMAIL",
        "DELIVERY_SMS",
        "DELIVERY_WHATSAPP",
        "DOCUMENT_ARCHIVE",
    ):
        assert f'key: {key}\n        value: "off"' in blueprint, key
