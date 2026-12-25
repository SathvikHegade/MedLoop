"""Send aggregate operational alerts to an approved HTTPS receiver."""

import hashlib
import json
import os
import sys
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

from db import connect
from governance import metrics
from settings import validate


class RejectRedirect(HTTPRedirectHandler):
    def redirect_request(self, request, fp, code, message, headers, newurl):
        return None


def run():
    validate()
    if os.getenv("OPERATIONAL_ALERTS") != "approved":
        return
    url = Path(os.environ["ALERT_WEBHOOK_URL_FILE"]).read_text().strip()
    parsed = urlsplit(url)
    if (
        parsed.scheme != "https"
        or not parsed.hostname
        or parsed.username
        or parsed.password
        or parsed.fragment
    ):
        raise ValueError("Configure an approved HTTPS alert receiver")
    with connect() as connection:
        health = metrics(connection)
    payload = json.dumps(
        {
            "service": "MedLoop",
            "alerts": health["alerts"],
            "pending": health["pending"],
            "failures": health["failures"],
            "oldest_seconds": health["oldest"],
            "worker_current": health["worker"],
        },
        sort_keys=True,
    ).encode()
    fingerprint = hashlib.sha256(json.dumps(health["alerts"]).encode()).hexdigest()
    with connect() as connection:
        claim = connection.execute(
            """insert into operational_alerts(id,attempted) values(%s,now())
            on conflict(id) do update set attempted=now()
            where operational_alerts.attempted<now()-interval '15 minutes' returning id""",
            (fingerprint,),
        ).fetchone()
    if not claim:
        return
    request = Request(
        url,
        data=payload,
        method="POST",
        headers={"Content-Type": "application/json", "Idempotency-Key": fingerprint},
    )
    opener = build_opener(ProxyHandler({}), RejectRedirect())
    with opener.open(request, timeout=10) as response:
        if not 200 <= response.status < 300:
            raise OSError("Alert receiver refused delivery")
    with connect() as connection:
        connection.execute(
            "update operational_alerts set accepted=now() where id=%s", (fingerprint,)
        )


if __name__ == "__main__":
    try:
        run()
    except Exception:
        sys.exit("Operational alert submission failed. Review the private receiver configuration.")
