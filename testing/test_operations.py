import hashlib
import hmac
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

import channels
from db import connect
from seed import seed
from settings import validate
from test_app import secret

APP = Path(__file__).resolve().parents[1] / "production"


@pytest.mark.parametrize(
    "option", ["DEMO_SECRET", "LOCAL_HTTP", "TEST_CALLBACK", "SIMULATOR", "none"]
)
def test_m14_closed(monkeypatch, option):
    monkeypatch.setenv("MEDLOOP_MODE", "production")
    if option != "none":
        monkeypatch.setenv(option, "unsafe")
    with pytest.raises(RuntimeError):
        validate()
    with pytest.raises(RuntimeError):
        seed(secret)
    result = subprocess.run(
        [sys.executable, "-c", "from settings import validate;validate()"],
        capture_output=True,
        cwd=APP,
    )
    assert result.returncode != 0 and b"unsafe" not in result.stderr


def test_m10_transport():
    assert os.getenv("TEST_EMPTY_DB") == "yes"
    seed(secret)
    with connect() as c:
        p = c.execute(
            "select id from patients where consent='Active' and messaging limit 1"
        ).fetchone()["id"]
        job = c.execute(
            "insert into outbox(patient,body) values(%s,'sample') returning id", (p,)
        ).fetchone()["id"]

    def timeout(row):
        channels.simulate(row)
        raise TimeoutError

    channels.drain(timeout)
    with connect() as c:
        assert (
            c.execute("select state from outbox where id=%s", (job,)).fetchone()["state"]
            == "unknown"
        )
    subprocess.run(
        [sys.executable, "-c", "from channels import drain;drain()"], check=True, cwd=APP
    )
    with connect() as c:
        assert c.execute("select attempts,state from outbox where id=%s", (job,)).fetchone() == {
            "attempts": 1,
            "state": "simulated",
        }
        assert (
            c.execute(
                "select count(*) n from simulated_inbox where event_id=%s", (job,)
            ).fetchone()["n"]
            == 1
        )
        failed = c.execute(
            "insert into outbox(patient,body) values(%s,'sample') returning id", (p,)
        ).fetchone()["id"]

    def offline(job):
        raise ConnectionRefusedError

    for _ in range(4):
        channels.drain(offline)
        with connect() as c:
            c.execute("update outbox set due_at=now() where id=%s", (failed,))
    with connect() as c:
        assert (
            c.execute("select state from outbox where id=%s", (failed,)).fetchone()["state"]
            == "dead"
        )
    channels.replay(failed)
    channels.drain()
    with connect() as c:
        assert (
            c.execute("select state from outbox where id=%s", (failed,)).fetchone()["state"]
            == "simulated"
        )


def test_m10_callback():
    assert os.getenv("TEST_EMPTY_DB") == "yes"
    seed(secret)
    with connect() as c:
        p = c.execute(
            "select id from patients where consent='Active' and messaging limit 1"
        ).fetchone()["id"]
        c.execute(
            "insert into outbox(patient,body,state,provider_id) values(%s,'fixture','accepted','wamid.demo')",
            (p,),
        )
    key = os.urandom(32)

    def payload(status):
        data = {
            "metadata": {"phone_number_id": "123"},
            "messages": [{"from": "42", "id": "example", "type": "text", "text": {"body": "STOP"}}],
            "statuses": [{"id": "wamid.demo", "status": status}],
        }
        raw = json.dumps(
            {
                "object": "whatsapp_business_account",
                "entry": [{"changes": [{"field": "messages", "value": data}]}],
            }
        ).encode()
        return raw, "sha256=" + hmac.new(key, raw, hashlib.sha256).hexdigest()

    adapter = channels.WhatsApp("123", "v24.0", "template", key)
    with pytest.raises(ValueError):
        adapter.receive(b"{}", "bad", {})
    for status in ["delivered", "sent", "failed"]:
        adapter.receive(*payload(status), {"42": p})
    with connect() as c:
        assert (
            c.execute("select state from outbox where provider_id='wamid.demo'").fetchone()["state"]
            == "delivered"
        )
        assert not c.execute("select messaging from patients where id=%s", (p,)).fetchone()[
            "messaging"
        ]
        assert c.execute("select count(*) n from inbound where id='example'").fetchone()["n"] == 1
    request = adapter.request("42", "Kannada")
    assert request["template"]["language"]["code"] == "kn"
