"""Access regressions use an isolated training database and ephemeral mail directory."""

import json
import os
import secrets
import threading
from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient

import account_delivery
from accounts import drain_accounts, reviewer_key
from app import app
from db import account, connect, digest
from seed import seed
from test_app import secret

ORG = "Indiranagar"


def web():
    return TestClient(
        app,
        base_url="https://testserver",
        headers={"x-medloop": "1"},
        client=(secrets.token_hex(8), 3000),
    )


@pytest.fixture(autouse=True)
def workspace(tmp_path, monkeypatch):
    assert os.getenv("TEST_EMPTY_DB") == "yes"
    seed(secret)
    monkeypatch.setenv("ACCOUNT_INBOX", str(tmp_path))
    monkeypatch.setenv("ACCOUNT_ORIGIN", "http://127.0.0.1:8317")
    return tmp_path


def test_a01_pending():
    c = web()
    assert (
        c.post(
            "/api/accounts/request", json={"email": "pending@example.test", "organisation": ORG}
        ).status_code
        == 202
    )
    assert c.get("/api/work").status_code == 401
    with connect() as db:
        assert (
            db.execute(
                "select state from staff_requests where email='pending@example.test'"
            ).fetchone()["state"]
            == "pending"
        )
        assert not db.execute(
            "select 1 from staff where verified_email='pending@example.test'"
        ).fetchone()


def random_id():
    return secrets.token_hex(10)


def apply_to(email, org=ORG):
    return web().post("/api/accounts/request", json=dict(email=email, organisation=org))


def reviewer(org=ORG, actor="operator@example.test", role="clinic"):
    with connect() as c:
        key = reviewer_key(c, org, actor, role)
    client = web()
    client.headers.update({"x-review": key})
    return client


def queue(c):
    return c.post("/api/accounts/queue", json={}).json()


def row_for(c, email):
    return next(x for x in queue(c)["applications"] if x["email"] == email)


def decision(c, item, action="approve", verified=True, **kw):
    return c.post(
        "/api/accounts/decision", json=dict(item=item, action=action, verified=verified, **kw)
    )


def mail(email, kind):
    items = (account_delivery.directory() / digest(email)).glob("*.json")
    return [
        x
        for x in (
            json.loads(p.read_text()) for p in sorted(items, key=lambda f: f.stat().st_mtime_ns)
        )
        if x["event"] == kind
    ]


def link(email, kind):
    m = mail(email, kind)[-1]
    if not m["link"].startswith("http://127.0.0.1:8317/#" + kind + "/"):
        pytest.fail("Unexpected origin")
    return m["link"].split("/")[-1]


def complete(token, value, code="", purpose="reset"):
    return (
        web()
        .post(
            "/api/accounts/finish",
            json=dict(token=token, purpose=purpose, secret=value, factor=code),
        )
        .status_code
    )


def login(c, user, pw, code=""):
    return c.post("/api/login", json=dict(login=user, secret=pw, factor=code)).status_code


def invitation():
    email = random_id() + "@example.test"
    apply_to(email)
    op = reviewer()
    item = row_for(op, email)["id"]
    reply = decision(op, item)
    assert reply.status_code == 200
    assert "codes" not in reply.json()
    return email, op, item, mail(email, "verification codes")[-1]["codes"]


def activate():
    email, op, item, codes = invitation()
    token = link(email, "activate")
    pw = random_id()
    assert complete(token, pw, codes[0], "activate") == 200
    assert complete(token, pw, codes[1], "activate") == 400
    return email, mail(email, "activate")[-1]["login"], pw, codes[1:]


def forgot(user):
    r = web().post(
        "/api/accounts/forgot", json={"login": user}, headers={"host": "untrusted.invalid"}
    )
    assert r.status_code == 202
    return r.json()


def reset(user, email):
    forgot(user)
    drain_accounts()
    return link(email, "reset")


def test_a01_approved_scope():
    email, user, pw, codes = activate()
    c = web()
    assert login(c, user, pw) == 401
    assert login(c, user, pw, codes[0]) == 200
    data = c.get("/api/work").json()
    assert data["user"]["role"] == "clinic" and data["user"]["tenant"] == ORG
    assert data["patients"] == []
    assert c.get("/api/1/details").status_code == 404
    assert c.post("/api/accounts/queue", json={}).status_code == 403


def test_a02_rejection_scope_duplicates():
    email = random_id() + "@example.test"
    assert (
        web()
        .post("/api/accounts/request", json=dict(email=email, organisation=ORG, role="ops"))
        .status_code
        == 422
    )
    apply_to(email)
    apply_to(email.upper())
    op = reviewer()
    matches = [x for x in queue(op)["applications"] if x["email"] == email]
    assert len(matches) == 1
    item = matches[0]["id"]
    assert decision(web(), item).status_code == 403
    assert decision(reviewer(actor=email), item).status_code == 403
    assert decision(op, item, verified=False).status_code == 403
    assert decision(op, item, role="ops").status_code == 422
    assert decision(op, item, "reject").status_code == 200
    assert decision(op, item).status_code == 409
    email, op, item, codes = invitation()
    token = link(email, "activate")
    assert complete(token, random_id(), random_id(), "activate") == 400
    assert complete(token, random_id(), codes[0], "reset") == 400
    other = random_id()
    with connect() as c:
        account(c, other, "clinic", random_id(), random_id())
    foreign = reviewer(other)
    assert decision(foreign, item, "revoke").status_code == 403
    apply_to(email, other)
    assert decision(foreign, row_for(foreign, email)["id"]).status_code == 409
    assert decision(op, item, "revoke").status_code == 200
    assert complete(token, random_id(), codes[0], "activate") == 400


def test_a02_expired_reissue():
    email, op, item, codes = invitation()
    token = link(email, "activate")
    with connect() as c:
        c.execute("update account_grants set deadline=now() where hash=%s", (digest(token),))
    assert row_for(op, email)["state"] == "expired"
    assert complete(token, random_id(), codes[0], "activate") == 400
    assert "codes" not in decision(op, item, "resend").json()
    new = mail(email, "verification codes")[-1]["codes"]
    tok = link(email, "activate")
    assert complete(tok, random_id(), codes[0], "activate") == 400
    assert complete(tok, random_id(), new[0], "activate") == 200


def test_a03_normal_sign_in():
    email, user, old, codes = activate()
    session = web()
    assert login(session, user, old, codes[0]) == 200
    token = reset(user, email)
    assert web().get("/").status_code in (200, 404)
    assert complete(token, random_id()[:10]) == 422
    assert complete(token, old) == 400
    assert session.get("/api/work").is_success
    new = random_id()
    assert complete(token, new) == 200
    assert session.get("/api/work").status_code == 401
    assert login(web(), user, old, codes[1]) == 401
    assert login(web(), user, new) == 401
    assert login(web(), user, new, codes[1]) == 200
    assert len(mail(email, "password changed")) == 1
    with connect() as c:
        assert (
            c.execute(
                "select count(*) n from account_grants where login=%s and consumed is not null",
                (user,),
            ).fetchone()["n"]
            == 2
        )
        assert not c.execute(
            "select 1 from account_audit where subject_hash in (%s,%s,%s)", (email, user, token)
        ).fetchone()


def test_a04_neutral_race_and_disabled():
    email, user, old, codes = activate()
    assert forgot(user) == forgot(random_id())
    drain_accounts()
    first = link(email, "reset")
    expired = reset(user, email)
    assert complete(first, random_id()) == 400
    with connect() as c:
        c.execute("update account_grants set deadline=now() where hash=%s", (digest(expired),))
    assert complete(expired, random_id()) == 400
    token = reset(user, email)
    barrier = threading.Barrier(2, timeout=8)

    def submit(pw):
        barrier.wait()
        return complete(token, pw)

    choices = [random_id(), random_id()]
    with ThreadPoolExecutor(2) as pool:
        status = list(pool.map(submit, choices))
    assert sorted(status) == [200, 400]
    assert complete(token, random_id()) == 400
    assert len(mail(email, "password changed")) == 1
    assert login(web(), user, choices[status.index(200)], codes[0]) == 200
    assert login(web(), user, choices[status.index(400)], codes[1]) == 401
    token = reset(user, email)
    with connect() as c:
        c.execute("update staff set enabled=false where login=%s", (user,))
    assert complete(token, random_id()) == 400
    assert forgot(user) == forgot(random_id())
    drain_accounts()
    assert len(mail(email, "reset")) == 4
    with connect() as c:
        assert not c.execute("select enabled from staff where login=%s", (user,)).fetchone()[
            "enabled"
        ]


def test_a04_limits_without_lockout():
    email, user, pw, codes = activate()
    responses = [forgot(user) for i in range(7)]
    assert all(r == responses[0] for r in responses)
    drain_accounts()
    assert len(mail(email, "reset")) == 5
    c = web()
    for i in range(21):
        r = c.post(
            "/api/accounts/finish",
            json=dict(token=random_id(), secret=random_id(), purpose="reset"),
        )
    assert r.status_code == 429
    assert login(c, user, pw, codes[0]) == 200


def test_a05_replacement():
    clinic = web()
    assert login(clinic, "clinic", secret) == 200
    r = clinic.post(
        "/api/invite", json=dict(name="Synthetic example", language="English", pharmacy="pharmacy")
    ).json()
    p = r["id"]
    path = f"/api/{p}/recover"
    patient = web()
    assert login(patient, "", r["code"]) == 200
    assert patient.post(
        f"/api/{p}/action", json=dict(op="consent", version=0, messaging=True)
    ).is_success
    assert clinic.post(path, json={}).status_code == 422
    check = {"identity_checked": True}
    assert patient.post(path, json=check).status_code == 403
    with connect() as c:
        history = c.execute("select * from consent_log where patient=%s", (p,)).fetchall()
        before = c.execute("select count(*) n from patients").fetchone()
    assert history
    earlier = clinic.post(path, json=check).json()["code"]
    assert patient.get("/api/work").status_code == 401
    fresh = clinic.post(path, json=check).json()["code"]
    assert login(web(), "", earlier) == 401
    with connect() as c:
        assert c.execute(
            "select invitation_until between now()+interval '14 minutes' and now()+interval '15 minutes' ok from patients where id=%s",
            (p,),
        ).fetchone()["ok"]
    assert login(patient, "", fresh) == 200
    assert login(web(), "", fresh) == 401
    assert patient.get("/api/work").json()["user"]["patient"] == p
    with connect() as c:
        assert c.execute("select * from consent_log where patient=%s", (p,)).fetchall() == history
        assert c.execute("select count(*) n from patients").fetchone() == before
        assert c.execute("select messaging from patients where id=%s", (p,)).fetchone()["messaging"]


def test_a06_unavailable_and_support(monkeypatch):
    email, user, pw, codes = activate()
    op = reviewer()
    with monkeypatch.context() as m:
        m.delenv("ACCOUNT_INBOX")
        assert forgot(user) == forgot("clinic")
        drain_accounts()
        assert any(x["reason"] == "delivery" and x["login"] == user for x in queue(op)["support"])
        assert login(web(), user, pw, codes[0]) == 200
    assert not mail(email, "reset")
    assert complete(reset(user, email), random_id()) == 200
    payload = dict(login="clinic", organisation=ORG, reason="factor")
    assert (
        web().post("/api/accounts/help", json={**payload, "notes": "forbidden"}).status_code == 422
    )
    assert web().post("/api/accounts/help", json=payload).status_code == 202
    row = next(x for x in queue(op)["support"] if x["reason"] == "factor")
    assert decision(op, row["id"], "resolve", False).status_code == 403
    assert decision(op, row["id"], "resolve").status_code == 200
    with monkeypatch.context() as m:
        m.setenv("MEDLOOP_MODE", "test")
        assert not account_delivery.deliver(email, "reset", user, random_id())


def test_a06_retry_invite_and_notice(monkeypatch):
    op = reviewer()
    email = random_id() + "@example.test"
    apply_to(email)
    item = row_for(op, email)["id"]
    with monkeypatch.context() as m:
        m.setenv("ACCOUNT_ORIGIN", "http://untrusted.invalid")
        assert decision(op, item).status_code == 200
        assert row_for(op, email)["state"] == "failed" and not mail(email, "activate")
    assert "codes" not in decision(op, item, "resend").json()
    assert (
        complete(
            link(email, "activate"),
            random_id(),
            mail(email, "verification codes")[-1]["codes"][0],
            "activate",
        )
        == 200
    )
    user = mail(email, "activate")[-1]["login"]
    token = reset(user, email)
    monkeypatch.delenv("ACCOUNT_INBOX")
    assert complete(token, random_id()) == 200
    assert any(x["reason"] == "notice" and x["login"] == user for x in queue(op)["support"])


def test_a02_expired_or_closed_operator():
    op = reviewer()
    assert op.post("/api/accounts/close", json={}).is_success
    assert op.post("/api/accounts/queue", json={}).status_code == 403
    op = reviewer()
    with connect() as c:
        c.execute(
            "update account_reviews set deadline=now() where hash=%s",
            (digest(op.headers["x-review"]),),
        )
    assert op.post("/api/accounts/queue", json={}).status_code == 403


def test_a01_upgrade_preserves_staff():
    from pathlib import Path

    root = Path(__file__).resolve().parents[1] / "production"
    with connect() as c:
        with c.transaction(force_rollback=True):
            c.execute("create schema upgrade_probe")
            c.execute("set local search_path to upgrade_probe")
            for name in [
                "schema.sql",
                "migrations/002_access.sql",
                "migrations/003_fulfilment.sql",
                "migrations/004_view.sql",
            ]:
                c.execute((root / name).read_text(encoding="utf8"))
            key = random_id()
            account(c, ORG, "clinic", "old", key)
            c.execute("update staff set enabled=false")
            c.execute("insert into factors values('old',%s)", (digest(random_id()),))
            before = c.execute("select login,password,tenant,role,enabled from staff").fetchone()
            factors = c.execute("select * from factors").fetchall()
            c.execute((root / "migrations/005_staff_access.sql").read_text(encoding="utf8"))
            assert (
                c.execute("select login,password,tenant,role,enabled from staff").fetchone()
                == before
            )
            assert c.execute("select * from factors").fetchall() == factors
            assert (
                c.execute("select verified_email from staff").fetchone()["verified_email"] is None
            )


def test_login_throttles_client_account_pair_without_global_lockout():
    first, other = web(), web()
    payload = dict(login="clinic", secret="invalid-password")
    for _ in range(12):
        assert first.post("/api/login", json=payload).status_code == 401
    assert first.post("/api/login", json=payload).status_code == 429
    assert other.post("/api/login", json=dict(login="clinic", secret=secret)).is_success
    assert first.post("/api/login", json=dict(login="pharmacy", secret=secret)).is_success
