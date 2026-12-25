"""Cross-boundary regressions. Only use the fresh DB described in README."""

import os

import pytest
from fastapi.testclient import TestClient

from app import app
from db import account, connect
from seed import sample, seed
from test_app import act, client, details, future, secret


@pytest.fixture(scope="module")
def team():
    assert os.environ.get("TEST_EMPTY_DB") == "yes"
    seed(secret)
    with connect() as c:
        for tenant, prefix in [("North", "n"), ("South", "s")]:
            for role in ["clinic", "pharmacy", "ops"]:
                account(c, tenant, role, prefix + role, secret)
            c.execute(
                "insert into delivery_partners(tenant,pharmacy,desk,active) values(%s,%s,%s,true)",
                (tenant, prefix + "pharmacy", prefix + "ops"),
            )
            c.execute(
                "insert into stock(tenant,sku,qty,price) values(%s,'ML-001',5,120)", (tenant,)
            )
        account(c, "North", "pharmacy", "extra", secret)
    return {
        key: client(key)
        for key in ("nclinic", "npharmacy", "nops", "sclinic", "spharmacy", "extra")
    }


def invite(c, ph):
    res = c.post("/api/invite", json=dict(name="Synthetic case", language="Kannada", pharmacy=ph))
    assert res.status_code == 200
    return res.json()


def upload(c, p, v=0):
    return c.post(
        f"/api/{p}/upload?version={v}", files={"file": ("sample.png", sample(), "image/png")}
    )


def test_m02_assignments(team):
    a, b = invite(team["nclinic"], "npharmacy"), invite(team["sclinic"], "spharmacy")
    p, q = a["id"], b["id"]
    x, y = client(key=a["code"]), client(key=b["code"])
    for patient, key, clinic in [(x, p, "nclinic"), (y, q, "sclinic")]:
        act(patient, key, "consent", version=0, messaging=False)
        assert upload(team[clinic], key).is_success
    for identity, allowed in [
        ("npharmacy", [p]),
        ("spharmacy", [q]),
        ("nclinic", [p]),
        ("sclinic", [q]),
        ("nops", []),
        ("extra", []),
    ]:
        c = team[identity]
        assert [r["id"] for r in c.get("/api/work").json()["patients"]] == allowed
        for key in (p, q):
            for endpoint in ("details", "image?version=1"):
                assert c.get(f"/api/{key}/{endpoint}").is_success == (key in allowed)
            if key not in allowed:
                assert c.post(
                    f"/api/{key}/action", json=dict(op="clarify", version=1, text="No")
                ).status_code in (403, 404)
    for user, other in [(x, q), (y, p)]:
        assert user.get(f"/api/{other}/details").status_code == 403
        assert user.get(f"/api/{other}/image?version=1").status_code == 403
    with connect() as c:
        c.execute("delete from assignments where patient=%s and role='pharmacy'", (p,))
    assert team["npharmacy"].get(f"/api/{p}/details").status_code in (403, 404)
    assert team["npharmacy"].post(
        f"/api/{p}/action", json=dict(op="clarify", version=1, text="No")
    ).status_code in (403, 404)


def test_m03_decline(team):
    a = invite(team["nclinic"], "npharmacy")
    p = a["id"]
    user = client(key=a["code"])
    act(user, p, "decline", version=0)
    act(user, p, "consent", 409, version=0)
    assert upload(team["nclinic"], p).status_code == 409
    assert (
        TestClient(app, headers={"x-medloop": "1"})
        .post("/api/login", json={"login": "", "secret": a["code"]})
        .status_code
        == 401
    )
    assert (
        next(r for r in team["nclinic"].get("/api/work").json()["patients"] if r["id"] == p)[
            "consent"
        ]
        == "Declined"
    )


def test_m03_revision(team):
    clinic, ph = team["nclinic"], team["npharmacy"]
    a = invite(clinic, "npharmacy")
    p = a["id"]
    user = client(key=a["code"])
    act(user, p, "consent", version=0, messaging=False)
    assert upload(clinic, p).is_success
    act(ph, p, "clarify", text="Unclear source")
    assert upload(clinic, p, 1).is_success
    kwargs = dict(expiry=future, lines=[dict(sku="ML-001", days=30, remaining=2)])
    act(ph, p, "approve", 409, **kwargs)
    act(ph, p, "approve", version=2, **kwargs)
    act(ph, p, "approve", 409, version=2, **kwargs)
    assert len(details(user, p)["items"]) == 1
    assert ph.get(f"/api/{p}/image?version=1").is_success
    with connect() as c:
        assert [
            r["decision"]
            for r in c.execute(
                "select decision from documents where patient=%s order by version", (p,)
            )
        ] == ["clarify", "approve"]
        assert not c.execute("select messaging from patients where id=%s", (p,)).fetchone()[
            "messaging"
        ]
