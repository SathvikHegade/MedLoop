"""Run from a new training copy under Windows. Preserves all Compose volumes."""

import json
import os
import socket
import subprocess
import sys
from contextlib import ExitStack
from pathlib import Path
from urllib.request import urlopen

root = Path(__file__).resolve().parents[2] / "production"
sys.path.insert(0, str(root))
import setup_local  # noqa: E402 - run directly from a clean source copy

os.chdir(root)
if os.name != "nt" or (root / ".env").exists():
    raise SystemExit("Requires Windows and a fresh folder")
for key in (
    "COMPOSE_PROJECT_NAME",
    "COMPOSE_FILE",
    "COMPOSE_PROFILES",
    "COMPOSE_ENV_FILES",
    "DB_PASSWORD",
    "DEMO_SECRET",
    "MEDLOOP_PORT",
):
    os.environ.pop(key, None)
os.environ["MEDLOOP_NO_OPEN"] = "1"


def launch(*args):
    subprocess.run([sys.executable, "setup_local.py", *args], check=True)


def running():
    return set(subprocess.check_output(["docker", "ps", "-q"], text=True).split())


def db(query):
    return subprocess.check_output(
        ["docker", "compose", "exec", "-T", "db", "psql", "-U", "medloop", "-AtX", "-c", query],
        text=True,
    ).strip()


with ExitStack() as stack:
    for port in [8000, 8001]:
        guard = stack.enter_context(socket.socket())
        try:
            guard.bind(("127.0.0.1", port))
            guard.listen()
            print(port, "occupied by test listener")
        except OSError:
            with socket.create_connection(("127.0.0.1", port), timeout=2):
                print(port, "existing listener preserved")
    previous = running()
    launch()
    cfg = setup_local.settings(False)
    assert cfg["MEDLOOP_PORT"] not in ("8000", "8001")
    subprocess.run(["docker", "compose", "config", "--quiet"], check=True)
    launch("start")
    url = "http://127.0.0.1:" + cfg["MEDLOOP_PORT"] + "/"
    print(url, json.load(urlopen(url + "api/health")))
    os.environ.update(MEDLOOP_URL=url, DEMO_SECRET=cfg["DEMO_SECRET"])
    subprocess.run([sys.executable, "browser_check.py"], check=True)
    read = "select o.amount,o.status,i.cycle,i.depletion-current_date from orders o join items i on i.id=o.item order by o.id"
    before = db(read)
    assert before == "120|Delivered|2|33"
    print("Order state checked before restart")
    launch("stop")
    assert previous <= running()
    launch("start")
    assert cfg == setup_local.settings(False) and before == db(read)
    assert (
        previous <= running()
        and db("select count(*) from heartbeat where last_seen>now()-interval '90 seconds'") == "1"
    )
    print(
        "M01 persisted order, stable settings, unrelated running containers preserved",
        len(previous),
    )
