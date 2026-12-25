"""Run inside the fresh Compose API after browser_check. Training data only."""

from datetime import timedelta
from unittest.mock import patch

from db import connect
from service import Action, change, tick
from settings import training

assert training()


def read():
    with connect() as c:
        return c.execute("select * from items where patient=1 order by id").fetchall()


a, b = read()
assert a["cycle"] == 2 and b["cycle"] == 1
day = a["depletion"] - timedelta(days=5)


def command(role, op, **options):
    with connect() as c:
        return change(
            c,
            dict(role=role, tenant="Indiranagar", login=role, patient=1),
            1,
            Action(version=1, op=op, **options),
        )


with patch("service.today_in_pilot", return_value=day):
    tick()
    tick()
    i = read()[0]
    assert i["status"] == "Offered" and i["quoted"] == 120
    order = command("patient", "confirm", item=i["id"], cycle=2)
    command("pharmacy", "pack", order=order, text="Sample", expiry=day + timedelta(days=100))
    command("ops", "dispatch", order=order)
    command("ops", "deliver", order=order)
    tick()
x, y = read()
assert x["depletion"] - a["depletion"] == timedelta(days=30)
assert y["depletion"] == b["depletion"] and y["cycle"] == 1
with connect() as c:
    assert (
        c.execute(
            "select count(*) n from orders where item=%s and amount=120 and status='Delivered'",
            (a["id"],),
        ).fetchone()["n"]
        == 2
    )
    assert (
        c.execute(
            "select count(*) n from events where patient=1 and action='Refill reminder queued'"
        ).fetchone()["n"]
        == 2
    )
    assert not c.execute(
        "select id from orders where item=%s and status='Reserved'", (a["id"],)
    ).fetchone()
print("M12 order, cycle and reminder checks passed.")
