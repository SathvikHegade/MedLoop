"""Local transport. Unknown outcomes require reconciliation before replay."""

import hashlib
import hmac
import json
import re
import secrets
from dataclasses import dataclass

from db import connect
from settings import live_channel


def claim():
    with connect() as c:
        c.execute("""update outbox set state='unknown',error_code='lease expired'
            where parcel_event is null and state='leased' and lease_until<now()""")
        return c.execute(
            """update outbox set state='leased',attempts=attempts+1,
            submission_ref=case when template is not null and channel=any(%s::text[])
              then replace(gen_random_uuid()::text,'-','') end,
            lease=%s,lease_until=now()+interval '1 minute' where id in
            (select id from outbox where parcel_event is null and state in ('queued','retry') and due_at<=now()
            order by id limit 25 for update skip locked) returning id,patient,lease,attempts,template,submission_ref""",
            ([ch for ch in ("sms", "whatsapp") if live_channel(ch)], secrets.token_hex(16)),
        ).fetchall()


def simulate(job):
    # This is the local inbox boundary. Serialize with withdrawal on the patient.
    with connect() as c:
        c.execute("select id from patients where id=%s for update", (job["patient"],))
        if job.get("template"):
            import notices

            return notices.submit(c, job)
        from settings import training

        if not training():
            return None
        return c.execute(
            """insert into simulated_inbox(event_id)
          select o.id from outbox o join patients p on p.id=o.patient where o.id=%s
          and o.lease=%s and o.state='leased' and p.messaging and p.consent='Active'
          on conflict do nothing returning event_id""",
            (job["id"], job["lease"]),
        ).fetchone()


def reconcile():
    with connect() as c:
        c.execute("""update outbox o set state='simulated',sent=i.accepted_at,error_code=null
            from simulated_inbox i where i.event_id=o.id and o.parcel_event is null and o.state in ('leased','unknown')""")
        # Only local jobs can prove absence by looking into the same durable inbox.
        c.execute("""update outbox set state='retry',lease=null where parcel_event is null and state='unknown'
          and error_code='lease expired' and submission_ref is null and provider_id is null and attempts<4""")


def drain(deliver=simulate):
    jobs = claim()
    reconcile()
    for job in jobs:
        if job["submission_ref"]:
            import notices

            with connect() as c:
                c.execute("select id from patients where id=%s for update", (job["patient"],))
                notices.send_approved(c, job)
            continue
        try:
            accepted = deliver(job)
            state = "simulated" if accepted else "suppressed"
        except TimeoutError:
            state = "unknown"
        except ConnectionRefusedError:
            state = "dead" if job["attempts"] >= 4 else "retry"
        with connect() as c:
            c.execute(
                """update outbox set state=%s, sent=case when %s then now() end,
              due_at=now()+interval '1 second'*power(2,attempts),error_code=%s
              where id=%s and lease=%s and state='leased'""",
                (
                    state,
                    state == "simulated",
                    None if state == "simulated" else state,
                    job["id"],
                    job["lease"],
                ),
            )


def replay(job):
    with connect() as c:
        updated = c.execute(
            """update outbox o set state='queued',attempts=0,due_at=now(),error_code=null
          from patients p where p.id=o.patient and p.messaging and p.consent='Active' and o.id=%s
          and o.state='dead' and o.provider_id is null and not exists(select 1 from simulated_inbox where event_id=o.id)
          returning o.patient""",
            (job,),
        ).fetchone()
        if not updated:
            raise ValueError("Replay requires a known unsent, opted-in dead letter")
        c.execute(
            "insert into events(patient,actor,action) values(%s,'operator','Dead letter replay')",
            (updated["patient"],),
        )


@dataclass(frozen=True, repr=False)
class WhatsApp:
    """Contract boundary only. The application has no outbound network transport."""

    phone_id: str
    version: str
    template: str
    signing_key: bytes

    def request(self, recipient, language):
        if (
            not re.fullmatch("[0-9]{1,16}", recipient)
            or not re.fullmatch("[0-9]+", self.phone_id)
            or not re.fullmatch(r"v[0-9]+\.[0-9]+", self.version)
        ):
            raise ValueError("Invalid provider address")
        return {
            "messaging_product": "whatsapp",
            "type": "template",
            "to": recipient,
            "template": {
                "name": self.template,
                "language": {"code": {"English": "en", "Kannada": "kn"}[language]},
            },
        }

    def submit(self, transport, recipient, language):
        payload = self.request(recipient, language)
        response = transport.post(
            f"https://graph.facebook.com/{self.version}/{self.phone_id}/messages",
            json=payload,
            timeout=5,
        )
        response.raise_for_status()
        message_id = response.json()["messages"][0]["id"]
        if not message_id.startswith("wamid"):
            raise ValueError("Unknown outcome")
        return message_id

    def receive(self, raw, signature, directory):
        if (
            not self.signing_key
            or len(raw) > 262144
            or not hmac.compare_digest(
                "sha256=" + hmac.new(self.signing_key, raw, hashlib.sha256).hexdigest(), signature
            )
        ):
            raise ValueError("Unauthenticated callback")
        data = json.loads(raw)
        if data.get("object") != "whatsapp_business_account":
            raise ValueError("Unsupported event")
        with connect() as c:
            for entry in data["entry"]:
                for change in entry["changes"]:
                    value = change["value"]
                    if (
                        change["field"] != "messages"
                        or value["metadata"]["phone_number_id"] != self.phone_id
                    ):
                        raise ValueError("Wrong endpoint")
                    for status in value.get("statuses", []):
                        state = {
                            "delivered": "delivered",
                            "read": "delivered",
                            "failed": "failed",
                            "sent": "accepted",
                        }.get(status["status"])
                        if state:
                            c.execute(
                                """update outbox set state=%s where provider_id=%s
                            and parcel_event is null and (state='accepted' or (state='failed' and %s='delivered'))""",
                                (state, status["id"], state),
                            )
                    for message in value.get("messages", []):
                        p = directory.get(message["from"])
                        if not p or message["type"] != "text":
                            continue
                        if not c.execute(
                            "insert into inbound(id) values(%s) on conflict do nothing returning id",
                            (message["id"],),
                        ).fetchone():
                            continue
                        r = c.execute(
                            "select * from patients where id=%s and consent='Active' for update",
                            (p,),
                        ).fetchone()
                        if not r:
                            continue
                        from service import Action
                        from service import change as apply_action

                        body = message["text"]["body"].strip()
                        command = (
                            Action(op="messaging", version=r["version"], messaging=False)
                            if body.casefold() in ("stop", "ನಿಲ್ಲಿಸಿ")
                            else Action(op="chat", text=body[:250], version=r["version"])
                        )
                        apply_action(
                            c,
                            dict(patient=p, role="patient", tenant=r["tenant"], login="patient"),
                            p,
                            command,
                        )


if __name__ == "__main__":
    import sys

    from diagnostics import configure

    configure("operator")
    if len(sys.argv) == 3 and sys.argv[1] == "replay":
        replay(int(sys.argv[2]))
    else:
        with connect() as c:
            for item in c.execute(
                "select id,state,attempts from outbox where state in ('dead','unknown','failed') order by id limit 50"
            ):
                print(item)
