"""Inspect the selected existing loopback training project. No log files or raw output."""

import json
import secrets
import subprocess
import sys
import time
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import ProxyHandler, Request, build_opener

ROOT = Path(__file__).resolve().parents[2] / "production"
sys.path.insert(0, str(ROOT))
import setup_local  # noqa: E402


def check():
    cfg = setup_local.settings(False)
    address = "127.0.0.1:" + cfg["MEDLOOP_PORT"]
    base = "http://" + address + "/"
    project = cfg["COMPOSE_PROJECT_NAME"]

    def run(*args):
        return subprocess.check_output(
            ["docker", *args], cwd=ROOT, stderr=subprocess.PIPE, timeout=45, text=True
        ).strip()

    def dc(*args):
        return run("compose", "--project-name", project, "-f", "compose.yaml", *args)

    assert dc("port", "api", "8000") == address
    for service in ("api", "worker", "db", "init"):
        container = dc("ps", "-a", "-q", service)
        policy = json.loads(run("inspect", "--format", "{{json .HostConfig.LogConfig}}", container))
        assert policy["Type"] == "local"
        assert policy["Config"]["max-size"] == "5m" and policy["Config"]["max-file"] == "4"
    setup_local.ready(base)
    opener = build_opener(ProxyHandler({}))
    marker = "probe_" + secrets.token_hex(16)
    request_ids = []
    for status, req in (
        (
            200,
            Request(
                base + "api/health?q=" + marker,
                headers={"Authorization": "Bearer " + marker, "Cookie": "test=" + marker},
            ),
        ),
        (
            422,
            Request(
                base + "api/login",
                data=json.dumps({"login": None, "secret": marker, "patient": marker}).encode(),
                headers={"X-Medloop": "1", "Content-Type": "application/json"},
            ),
        ),
    ):
        try:
            response = opener.open(req, timeout=10)
        except HTTPError as exc:
            response = exc
        with response:
            assert response.status == status and marker.encode() not in response.read()
            request_ids.append(response.headers["X-Request-ID"])
    time.sleep(1)
    for service in ("api", "worker", "db", "init"):
        logs = dc("logs", "--tail=2000", "--no-color", "--no-log-prefix", service)
        assert not any(
            value in logs
            for value in (
                marker,
                cfg["DEMO_SECRET"],
                cfg["DB_PASSWORD"],
                "Traceback",
                "/api/",
                "postgresql://",
                "Authorization:",
                "Bearer ",
                "PRIVATE KEY",
                "STATEMENT:",
                "DETAIL:",
                "+91000000",
            )
        )
        if service == "api":
            assert all(value and value in logs for value in request_ids)
        if service != "db":
            for line in logs.splitlines():
                assert set(json.loads(line)) <= {"level", "event", "id", "ms", "status"}
    query = "select count(*) from heartbeat where last_seen>now()-interval '60 seconds'"
    assert dc("exec", "-T", "db", "psql", "-U", "medloop", "-Atc", query) == "1"
    print("PASS 4 logging policies, API 200 and 422, request IDs, privacy markers and heartbeat")


if __name__ == "__main__":
    if not __debug__:
        sys.exit("Enable assertions to run checks.")
    try:
        check()
    except Exception as exc:
        sys.exit(f"Service diagnostic check failed safely ({type(exc).__name__}).")
