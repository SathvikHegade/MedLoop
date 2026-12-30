"""Nonclinical channel-specific notices. The worker selects the transport."""

import os

from settings import training

TEXT = {
    "payment": (
        "Virtual payment confirmed. No real money moved.",
        "ವರ್ಚುವಲ್ ಪಾವತಿ ದೃಢಪಟ್ಟಿದೆ. ನಿಜವಾದ ಹಣ ವರ್ಗಾವಣೆಯಾಗಿಲ್ಲ.",
    ),
    "refund": (
        "A refund was credited to your virtual wallet.",
        "ನಿಮ್ಮ ವರ್ಚುವಲ್ ವಾಲೆಟ್‌ಗೆ ಮರುಪಾವತಿ ಜಮೆಯಾಗಿದೆ.",
    ),
    "choice": (
        "Your communication preferences are saved. Contact your clinic to change them.",
        "ಸಂಪರ್ಕದ ಆಯ್ಕೆಗಳನ್ನು ಉಳಿಸಲಾಗಿದೆ. ಬದಲಾಯಿಸಲು ಕ್ಲಿನಿಕ್ ಸಂಪರ್ಕಿಸಿ.",
    ),
    "reminder": (
        "A refill is due. Call your clinic to confirm or skip it.",
        "ಮರುಪೂರಣದ ಸಮಯವಾಗಿದೆ. ದೃಢೀಕರಿಸಲು ಅಥವಾ ಬಿಡಲು ಕ್ಲಿನಿಕ್ ಸಂಪರ್ಕಿಸಿ.",
    ),
    "confirmed": (
        "Refill confirmed. Your order is reserved. Wait for the next update.",
        "ಮರುಪೂರಣ ದೃಢಪಟ್ಟಿದೆ. ನಿಮ್ಮ ಆರ್ಡರ್ ಕಾಯ್ದಿರಿಸಲಾಗಿದೆ. ಮುಂದಿನ ಮಾಹಿತಿಗಾಗಿ ಕಾಯಿರಿ.",
    ),
    "released": (
        "Pharmacy review complete. Contact your clinic if you have questions.",
        "ಔಷಧಾಲಯ ಪರಿಶೀಲನೆ ಪೂರ್ಣವಾಗಿದೆ. ಪ್ರಶ್ನೆಗಳಿಗೆ ಕ್ಲಿನಿಕ್ ಸಂಪರ್ಕಿಸಿ.",
    ),
}


def queue(c, p, kind):
    c.execute(
        """insert into outbox(patient,tenant,channel,contact_version,body,template)
        select p.id,p.tenant,v.ch,r.version,'',%s from patients p join delivery_contacts r on r.patient=p.id
        join delivery_scope s on s.patient=p.id cross join lateral
        (values('sms',r.sms,r.sms_at),('whatsapp',r.whatsapp,r.whatsapp_at)) v(ch,allowed,verified)
        where p.id=%s and p.messaging and p.consent='Active' and v.allowed and v.verified is not null""",
        (kind, p),
    )


def permitted(c, job):
    return c.execute(
        """select o.*,r.route,r.language,r.sealed_destination from outbox o join patients p on p.id=o.patient
      join delivery_scope s on s.patient=p.id and s.tenant=o.tenant
      join delivery_contacts r on r.patient=p.id and r.version=o.contact_version
      where o.id=%s and o.lease=%s and o.state='leased' and p.messaging and p.consent='Active'
      and ((o.channel='sms' and r.sms and r.sms_at is not null) or
           (o.channel='whatsapp' and r.whatsapp and r.whatsapp_at is not null)) for update of o""",
        (job["id"], job["lease"]),
    ).fetchone()


def send_approved(c, job):
    import messaging

    row = permitted(c, job)
    state, reason, mid = ("suppressed", "Check permission", None)
    if row:
        state, reason, mid = messaging.deliver(c, row, row, row["template"])
    c.execute(
        """update outbox set state=%s,error_code=%s,provider_id=%s,
           sent=case when %s then now() end,due_at=now()+interval '2 seconds'*power(2,attempts)
           where id=%s and lease=%s and state='leased'""",
        (state, reason, mid, mid is not None, job["id"], job["lease"]),
    )


def submit(c, job):
    from delivery_channels import PROVIDERS

    row = permitted(c, job)
    if not row or not training() or os.getenv("DELIVERY_" + row["channel"].upper()) != "simulate":
        return None
    content = TEXT[row["template"]][int(row["language"] == "Kannada")]
    mid = PROVIDERS[row["channel"]].submit(c, job["id"], row["route"], "MedLoop | " + content)
    c.execute("update outbox set provider_id=%s where id=%s", (mid, job["id"]))
    return c.execute(
        "insert into simulated_inbox(event_id) values(%s) on conflict do nothing returning event_id",
        (job["id"],),
    ).fetchone()
