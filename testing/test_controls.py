import os
import subprocess
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import app
from db import account, connect, digest
from seed import seed
from test_app import secret

APP = Path(__file__).resolve().parents[1] / "production"


@pytest.fixture(scope="module", autouse=True)
def setup():
    assert os.environ.get("TEST_EMPTY_DB") == "yes"
    seed(secret)


def test_m10_crash_between_claim_and_send():
    with connect() as c:
        target = c.execute(
            "select id from patients where consent='Active' and messaging limit 1"
        ).fetchone()["id"]
        job = c.execute(
            "insert into outbox(patient,body) values(%s,'fixture') returning id", (target,)
        ).fetchone()["id"]
    subprocess.run(
        [sys.executable, "-c", "import os,channels; assert channels.claim(); os._exit(0)"],
        check=True,
        cwd=APP,
    )
    with connect() as c:
        assert c.execute(
            "update outbox set lease_until=now()-interval '1 second' where id=%s and state='leased' returning id",
            (job,),
        ).fetchone()
    subprocess.run(
        [sys.executable, "-c", "from channels import drain;drain();drain()"], check=True, cwd=APP
    )
    with connect() as c:
        assert c.execute("select state,attempts from outbox where id=%s", (job,)).fetchone() == {
            "state": "simulated",
            "attempts": 2,
        }
        assert (
            c.execute(
                "select count(*) n from simulated_inbox where event_id=%s", (job,)
            ).fetchone()["n"]
            == 1
        )


def test_session_controls(monkeypatch):
    with connect() as c:
        account(c, "Private", "clinic", "individual", secret)
        c.execute("insert into factors values('individual',%s)", (digest("synthetic-factor"),))
    monkeypatch.setenv("MEDLOOP_MODE", "test")
    web = TestClient(
        app, base_url="https://testserver", headers={"X-MedLoop": "1"}, client=("127.0.0.45", 5000)
    )
    body = {"login": "individual", "secret": secret}
    assert (
        web.post(
            "/api/login", json=body, headers={"origin": "https://elsewhere.invalid"}
        ).status_code
        == 403
    )
    assert web.post("/api/login", json=body).status_code == 401
    body["factor"] = "synthetic-factor"
    response = web.post("/api/login", json=body)
    assert response.status_code == 200
    assert all(
        v in response.headers["set-cookie"].lower()
        for v in ["secure", "httponly", "samesite=strict"]
    )
    assert response.headers["X-Request-ID"] and "secret" not in response.text
    assert web.post("/api/login", json=body).status_code == 401
    assert web.get("/api/work").is_success
    with connect() as c:
        c.execute("update sessions set expires=now()-interval '1 second' where login='individual'")
    assert web.get("/api/work").status_code == 401
    assert web.post("/api/login", json={"login": "", "secret": secret + "0"}).status_code == 401
    for _ in range(40):
        status = web.post("/api/login", json={"login": "", "secret": "invalid"}).status_code
    assert status == 429


def test_invalid_content():
    from flows import scan

    with pytest.raises(subprocess.CalledProcessError):
        scan(b"not a png")


def test_m14_seeding_forbidden(monkeypatch):
    for mode in ("test", "staging", "production"):
        monkeypatch.setenv("MEDLOOP_MODE", mode)
        with pytest.raises(RuntimeError):
            seed(secret)
