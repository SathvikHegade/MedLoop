"""Use the isolated training project only. Real server process restart mid-interrupt."""

import os
import subprocess
import time
from datetime import date, timedelta
from pathlib import Path

import httpx

url = os.environ["MEDLOOP_URL"]
assert url.startswith("http://127.0.0.1:")


def login(name, key):
    c = httpx.Client(base_url=url, headers={"X-MedLoop": "1"}, timeout=20, trust_env=False)
    c.post("api/login", json={"login": name, "secret": key}).raise_for_status()
    return c


clinic = login("clinic", os.environ["DEMO_SECRET"])
ph = login("pharmacy", os.environ["DEMO_SECRET"])


def invite():
    a = (
        clinic.post(
            "api/invite",
            json={"name": "Synthetic review", "language": "Kannada", "pharmacy": "pharmacy"},
        )
        .raise_for_status()
        .json()
    )
    return a["id"], login("", a["code"])


def upload(v):
    return clinic.post(
        f"api/{p}/upload?version={v}",
        files={"file": ("sample.png", Path("example.png").read_bytes(), "image/png")},
    )


p, x = invite()
x.post(f"api/{p}/action", json=dict(op="decline", version=0)).raise_for_status()
assert upload(0).status_code == 409
p, x = invite()
x.post(f"api/{p}/action", json=dict(op="consent", version=0, messaging=False)).raise_for_status()
upload(0).raise_for_status()
ph.post(f"api/{p}/action", json=dict(op="clarify", version=1, text="Unclear")).raise_for_status()
upload(1).raise_for_status()
assert ph.get(f"api/{p}/details").json()["version"] == 2
subprocess.run(["docker", "compose", "restart", "api", "worker"], check=True)
for _ in range(60):
    try:
        if httpx.get(url + "api/health", trust_env=False).is_success:
            break
    except httpx.TransportError:
        pass
    time.sleep(1)
else:
    raise RuntimeError("Readiness failed")
payload = dict(
    op="approve",
    version=2,
    expiry=str(date.today() + timedelta(days=45)),
    text="Checked source",
    lines=[dict(sku="ML-001", days=30, remaining=18)],
)
ph.post(f"api/{p}/action", json=payload).raise_for_status()
assert ph.post(f"api/{p}/action", json=payload).status_code == 409
details = ph.get(f"api/{p}/details").raise_for_status().json()
assert len(details["items"]) == 1 and [v["decision"] for v in details["versions"]] == [
    "approve",
    "clarify",
]
assert all(v["reviewer"] == "pharmacy" for v in details["versions"])
print(
    "M03 declined upload 409. V1 clarification and V2 approval persisted across API and worker restart. One item. Duplicate resume 409."
)
