import os
import secrets
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient

from app import app
from db import account, connect
from seed import sample, seed
from service import tick

secret = secrets.token_urlsafe(24)
future = str(date.today() + timedelta(days=40))


def client(role="", key=secret):
    c = TestClient(app, base_url="https://testserver", headers={"x-medloop": "1"})
    assert c.post("/api/login", json={"login": role, "secret": key}).status_code == 200
    return c


@pytest.fixture(scope="module", autouse=True)
def setup():
    assert os.environ.get("TEST_EMPTY_DB") == "yes"
    seed(secret)
    with connect() as c:
        account(c, "Other", "clinic", "other", secret)


def act(c, p, op, status=200, version=1, **kw):
    r = c.post(f"/api/{p}/action", json=dict(op=op, version=version, **kw))
    assert r.status_code == status
    return r.json()


def details(c, p):
    return c.get(f"/api/{p}/details").json()


def test_access():
    c = client("other")
    assert c.get("/api/1/details").status_code == 404
    assert client(key=secret + "0").get("/api/2/details").status_code == 403
    assert client("ops").get("/api/1/details").status_code == 403
    assert TestClient(app).post("/api/login").status_code == 403
    assert TestClient(app).get("/api/work").status_code == 401


def test_full_cycle():
    c = client("clinic")
    x = c.post("/api/invite", json={"name": "Sample Name", "language": "English"}).json()
    p = x["id"]
    user = client(key=x["code"])

    def upload(v):
        return c.post(
            f"/api/{p}/upload?version={v}",
            files={"file": ("demo.png", sample(), "image/png")},
        )

    assert upload(0).status_code == 409
    act(user, p, "consent", version=0, messaging=True)
    assert upload(0).status_code == 200
    assert c.get(f"/api/{p}/image?version=1").headers["content-type"] == "image/png"
    ph = client("pharmacy")
    assert "ML-001" in details(ph, p)["doc"]["extracted"]
    lines = [
        dict(sku="ML-001", days=30, remaining=3),
        dict(sku="ML-002", days=45, remaining=18),
    ]
    act(c, p, "approve", 403, lines=lines, expiry=future)
    act(ph, p, "approve", lines=lines, expiry=future)
    tick()
    tick()
    d = details(user, p)
    assert [i["status"] for i in d["items"]] == ["Offered", "Scheduled"]
    assert len(d["messages"]) == 1
    item = d["items"][0]["id"]
    with ThreadPoolExecutor(2) as pool:
        ids = list(pool.map(lambda _: act(user, p, "confirm", item=item, cycle=1), range(2)))
    assert ids[0] == ids[1]
    oid = ids[0]
    token = act(user, p, "propose", order=oid, slot="Evening")
    act(user, p, "slot", order=oid, slot="Evening", token=token)
    act(user, p, "pack", 403, order=oid)
    act(ph, p, "pack", order=oid, text="ABC", expiry=future)
    ops = client("ops")
    act(ops, p, "dispatch", 403, order=oid)
    for op, code in (
        ("dispatch", 200),
        ("fail", 200),
        ("retry", 200),
        ("deliver", 200),
        ("deliver", 409),
    ):
        orders = ops.get("/api/work").json()["orders"]
        parcel = next(o["parcel"] for o in orders if o["id"] == oid)
        body = dict(action=op, expected=parcel["latest"])
        if op == "fail":
            body["reason"] = "unavailable"
        response = ops.post("/api/parcel/dispatch/" + parcel["ref"], json=body)
        assert response.status_code == code
    after = details(user, p)["items"]
    assert (
        date.fromisoformat(after[0]["depletion"]) - date.fromisoformat(d["items"][0]["depletion"])
    ).days == 30
    assert after[1] == d["items"][1]
    assert act(user, p, "chat", text="status") == "Delivered"
    assert upload(1).status_code == 200
    act(user, p, "confirm", 409, item=item, cycle=1)
    act(user, p, "withdraw", version=2)
    assert ph.get(f"/api/{p}/details").status_code == 403


def test_last_pack():
    with connect() as c:
        c.execute("update stock set qty=1 where sku='ML-001'")

    def buy(j):
        c = client(key=secret + str(j))
        i = details(c, j + 1)["items"][0]
        return c.post(
            f"/api/{j + 1}/action",
            json=dict(op="confirm", version=1, item=i["id"], cycle=1),
        ).status_code

    with ThreadPoolExecutor(2) as pool:
        assert sorted(pool.map(buy, [5, 6])) == [200, 409]
    with connect() as c:
        assert c.execute("select qty from stock where sku='ML-001'").fetchone()["qty"] == 0
        c.execute("update orders set deadline=now()-interval '1 minute' where status='Reserved'")
    tick()
    with connect() as c:
        assert c.execute("select qty from stock where sku='ML-001'").fetchone()["qty"] == 1


def test_deferral_and_withdrawal():
    user = client(key=secret + "0")
    with connect() as c:
        today = c.execute("select current_date d").fetchone()["d"]
    d = details(user, 1)
    assert d["today"] == today.isoformat()
    item = d["items"][0]["id"]
    act(user, 1, "skip", item=item, cycle=1)
    tick()
    assert details(user, 1)["items"][0]["status"] == "Deferred"
    with connect() as c:
        c.execute("update items set remind_after=current_date where id=%s", (item,))
    tick()
    act(user, 1, "pause", item=item, cycle=2)
    act(user, 1, "resume", item=item, cycle=3)
    tick()
    act(user, 1, "confirm", item=item, cycle=4)
    act(user, 1, "withdraw")
    assert details(user, 1)["orders"][0]["status"] == "Cancelled"
    act(user, 1, "confirm", 409, item=item, cycle=4)


def test_review_restarts():
    ph = client("pharmacy")
    act(ph, 8, "clarify", text="Need clearer image")
    assert (
        next(
            r["review"]
            for r in client("clinic").get("/api/work").json()["patients"]
            if r["id"] == 8
        )
        == "Clarification"
    )
    act(ph, 8, "clarify", 409, text="repeat")


def test_expired_offer():
    user = client(key=secret + "5")
    with connect() as c:
        c.execute("update documents set expires=current_date-1 where patient=6")
    i = details(user, 6)["items"][0]
    act(user, 6, "confirm", 409, item=i["id"], cycle=i["cycle"])
    tick()
    assert user.get("/api/work").json()["patients"][0]["review"] == "Expired"
