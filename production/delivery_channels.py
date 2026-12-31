"""Parcel partition of the durable outbox. Simulated or explicitly approved providers."""

import os
import secrets
from dataclasses import dataclass

from db import connect
from delivery_contacts import contact, scope
from delivery_text import COPY, compose, segments
from parcels import issue
from settings import live_channel, training


@dataclass(frozen=True)
class PrivateProvider:
    channel: str
    outcome: str = "simulated"
    approved: bool = True

    def submit(self, c, job, route, body):
        if self.outcome == "transient":
            raise ConnectionRefusedError
        if self.outcome == "permanent":
            raise ValueError
        if self.outcome == "unknown":
            raise TimeoutError
        mid = self.channel + "-" + secrets.token_hex(16)
        c.execute(
            """insert into parcel_inbox(job,route,channel,message_id,content,segments)
            values(%s,%s,%s,%s,%s,%s) on conflict(job) do nothing""",
            (job, route, self.channel, mid, body, segments(body)),
        )
        if self.outcome == "timeout":
            raise TimeoutError
        return self.lookup(c, job)

    def lookup(self, c, job):
        hit = c.execute(
            "select message_id from parcel_inbox where job=%s and channel=%s", (job, self.channel)
        ).fetchone()
        return hit["message_id"] if hit else None


class SMS(PrivateProvider):
    def __init__(self, outcome="simulated", approved=True):
        super().__init__("sms", outcome, approved)


class WhatsApp(PrivateProvider):
    def __init__(self, outcome="simulated", approved=True):
        super().__init__("whatsapp", outcome, approved)


PROVIDERS = {"sms": SMS(), "whatsapp": WhatsApp()}


def attempt(c, oid, providers, submission_ref=None):
    # Serialize the final permission check with withdrawal and dispatch.
    p = c.execute(
        """select p.* from patients p join outbox o on p.id=o.patient and p.tenant=o.tenant
         where o.id=%s for update of p skip locked""",
        (oid,),
    ).fetchone()
    if not p:
        return
    job = c.execute(
        """select * from outbox where id=%s and parcel_event is not null
        and ((state in ('queued','unknown','retry') and due_at<=clock_timestamp() and %s::text is null)
             or (state='leased' and submission_ref=%s)) for update""",
        (oid, submission_ref, submission_ref),
    ).fetchone()
    if not job:
        return
    ch, ref = job["channel"], job["parcel_ref"]
    adapter = providers[ch]

    def finish(state, reason=None, mid=None):
        c.execute(
            """update outbox set state=%s,error_code=%s,provider_id=%s,
          sent=case when %s then now() end,
          due_at=case when %s='unknown' then
            case when submission_ref is null then now()+interval '30 seconds' else 'infinity' end
          else now()+interval '2 seconds'*power(2,attempts) end where id=%s""",
            (state, reason, mid, mid is not None, state, oid),
        )
        if reason and state in ("failed", "suppressed", "unknown"):
            issue(c, ref, ch, reason)

    if job["state"] == "unknown":
        if job["submission_ref"]:
            c.execute("update outbox set due_at='infinity' where id=%s", (oid,))
            return
        mid = adapter.lookup(c, oid)
        if mid:
            finish("simulated", None, mid)
            c.execute(
                "delete from delivery_review where ref=%s and channel=%s and issue='Check provider outcome'",
                (ref, ch),
            )
        else:
            # No proof of absence. Keep unknown, never resubmit automatically.
            c.execute("update outbox set due_at='infinity' where id=%s", (oid,))
        return
    team = scope(c, p["tenant"], p["id"], required=False)
    r = contact(c, p["id"])
    z = c.execute(
        """select z.*,e.kind,e.clinic,e.pharmacy,e.desk,clock_timestamp() as current_time_utc
           from parcels z join parcel_events e on e.id=z.latest where z.ref=%s and z.latest=%s
           and z.patient=%s and z.tenant=%s for share of z""",
        (ref, job["parcel_event"], p["id"], p["tenant"]),
    ).fetchone()
    if not z or z["state"] in ("On hold", "Quarantined") or p["consent"] != "Active":
        return finish("suppressed", "Parcel closed")
    if not team or any(team[k] != z[k] for k in ("desk", "pharmacy", "clinic")):
        return finish("suppressed", "Assignment changed")
    if not r or not r[ch] or not r[ch + "_at"] or r["version"] != job["contact_version"]:
        return finish("suppressed", "Check permission")
    if submission_ref:
        import messaging

        if not p["messaging"]:
            return finish("suppressed", "Check permission")
        return finish(*messaging.deliver(c, job, r, z["kind"]))
    if not training() or os.getenv("DELIVERY_" + ch.upper(), "off") != "simulate":
        return finish("suppressed", "Channel paused")
    if adapter.channel != ch or not adapter.approved or z["kind"] not in COPY:
        return finish("failed", "Template blocked")
    body = compose(
        ref,
        z["kind"],
        r["language"],
        z["area"],
        z["seen"],
        z["eta"],
        z["observed_by"],
        z["current_time_utc"],
    )
    c.execute("update outbox set attempts=attempts+1 where id=%s", (oid,))
    try:
        mid = adapter.submit(c, oid, r["route"], body)
    except ConnectionRefusedError:
        return finish("failed" if job["attempts"] >= 3 else "retry", "Provider unavailable")
    except TimeoutError:
        return finish("unknown", "Check provider outcome")
    except ValueError:
        return finish("failed", "Provider refused")
    finish("accepted" if adapter.outcome == "accepted" else "simulated", None, mid)


def drain(providers=None):
    with connect() as c:
        expired = c.execute("""update outbox set state='unknown',due_at='infinity',
          error_code='Check provider outcome' where parcel_event is not null and state='leased'
          and lease_until<now() returning parcel_ref,channel""").fetchall()
        for item in expired:
            issue(c, item["parcel_ref"], item["channel"], "Check provider outcome")
        jobs = c.execute("""select id,channel from outbox where parcel_event is not null and
          state in ('queued','retry','unknown') and due_at<=clock_timestamp() order by due_at,id limit 50""").fetchall()
    for job in jobs:
        ref = None
        if live_channel(job["channel"]):
            # Commit the unique attempt before network I/O. A crash must never requeue it.
            ref = secrets.token_hex(16)
            with connect() as c:
                if not c.execute(
                    """update outbox set state='leased',submission_ref=%s,attempts=attempts+1,
                       lease_until=now()+interval '1 minute'
                       where id=%s and state in ('queued','retry') and due_at<=clock_timestamp()
                       returning id""",
                    (ref, job["id"]),
                ).fetchone():
                    continue
        with connect() as c:
            attempt(c, job["id"], providers or PROVIDERS, ref)
