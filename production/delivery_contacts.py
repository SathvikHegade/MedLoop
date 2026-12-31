"""Training addresses are opaque, tenant-specific mailbox tokens. No raw phone at rest."""

import hashlib
import hmac
import os
import re
import secrets
from pathlib import Path
from typing import Literal

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field

import messaging
from db import digest
from settings import channel_mode, live_channel, training

CHANNELS = ("sms", "whatsapp")
Channel = Literal["sms", "whatsapp"]
Phone = r"^\+91000000[0-9]{4}$"


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Start(Strict):
    mobile: str = Field(pattern=r"^\+91[0-9]{10}$")
    channel: Channel
    revision: int = Field(ge=0)
    requested: Literal[True]


class Verify(Strict):
    code: str = Field(pattern=r"^[0-9]{6}$")
    revision: int = Field(gt=0)


class Choices(Strict):
    revision: int = Field(gt=0)
    language: Literal["English", "Kannada"]
    sms: bool = Field(strict=True)
    whatsapp: bool = Field(strict=True)


def require(ok, msg="Delivery record unavailable", status=404):
    if not ok:
        raise HTTPException(status, msg)


def directory():
    path = Path(os.getenv("DELIVERY_PRIVATE_DIR", ""))
    require(training() and path.is_absolute(), "Private delivery simulator unavailable", 503)
    path.mkdir(mode=0o700, parents=True, exist_ok=True)
    return path


def key(tenant, purpose):
    if not training():
        secret = messaging.contact_key()
        return hmac.digest(secret, (purpose + "\0" + tenant).encode(), "sha256")
    root = directory()
    path = root / "routing.key"
    if not path.exists():
        tmp = root / secrets.token_hex(20)
        with open(tmp, "xb", opener=lambda name, flags: os.open(name, flags, 0o600)) as out:
            out.write(secrets.token_bytes(32))
        try:
            os.link(tmp, path)
        except FileExistsError:
            pass
        finally:
            tmp.unlink()
    secret = path.read_bytes()
    require(len(secret) == 32, "Private delivery simulator unavailable", 503)
    return hmac.digest(secret, (purpose + "\0" + tenant).encode(), "sha256")


def route(tenant, mobile):
    if training():
        require(re.fullmatch(Phone, mobile), "Use a fictional training destination", 422)
    else:
        require(re.fullmatch(messaging.NUMBER, mobile), "Check the Indian mobile number.", 422)
    return hmac.new(key(tenant, "destination"), mobile.encode(), hashlib.sha256).hexdigest()


def scope(c, tenant, p, required=True):
    team = c.execute(
        "select * from delivery_scope where tenant=%s and patient=%s for share", (tenant, p)
    ).fetchone()
    if required:
        require(team)
    return team


def contact(c, p):
    return c.execute("select * from delivery_contacts where patient=%s", (p,)).fetchone()


def available():
    return [
        ch for ch in CHANNELS if live_channel(ch) or training() and channel_mode(ch) == "simulate"
    ]


def public(row):
    return dict(_masked(row), available=available(), simulated=training())


def _masked(row):
    if not row:
        return dict(revision=0, sms=False, whatsapp=False, language="English", version=0)
    return {
        k: row[k]
        for k in (
            "version",
            "revision",
            "suffix",
            "sms_at",
            "whatsapp_at",
            "sms",
            "whatsapp",
            "language",
            "channel",
        )
    }


def check_revision(row, body):
    require(
        body.revision == (row["revision"] if row else 0),
        "Contact choices changed. Refresh first.",
        409,
    )


def rate(c, bucket):
    n = c.execute(
        """insert into delivery_limits values(%s,now(),1) on conflict(bucket)
       do update set hits=case when delivery_limits.since<now()-interval '15 min' then 1 else delivery_limits.hits+1 end,
       since=case when delivery_limits.since<now()-interval '15 min' then now() else delivery_limits.since end returning hits""",
        (digest(bucket),),
    ).fetchone()["hits"]
    require(n <= 3, "Verification limit reached. Try again in 15 minutes.", 429)


def record(c, row, actor, reason, channels=CHANNELS):
    for ch in channels:
        c.execute(
            """insert into delivery_choices(tenant,patient,version,channel,allowed,actor,reason,language,purpose)
          values(%s,%s,%s,%s,%s,%s,%s,%s,'refill, virtual payment and parcel updates')""",
            (
                row["tenant"],
                row["patient"],
                row["version"],
                ch,
                row[ch],
                actor,
                reason,
                row["language"],
            ),
        )
        if not row[ch]:
            c.execute(
                """update outbox set state='suppressed',error_code='permission'
              where patient=%s and channel=%s and (parcel_event is not null or template is not null) and state in ('queued','retry','leased')""",
                (row["patient"], ch),
            )


def start(c, r, u, b):
    t, p = r["tenant"], r["id"]
    current = contact(c, p)
    check_revision(current, b)
    require(
        b.channel in available(),
        "Channel paused. Ask the clinic to follow up.",
        409,
    )
    require(r["messaging"], "Record messaging consent before requesting a code.", 409)
    token = route(t, b.mobile)
    for k in ("patient:" + str(p), "route:" + token, "staff:" + u["login"]):
        rate(c, k + ":" + b.channel)
    # Roll back the replacement challenge on provider failure, but retain the rate counters.
    try:
        with c.transaction():
            return issue_code(c, r, u, b, current, token)
    except messaging.VerificationFailure as error:
        return error


def issue_code(c, r, u, b, current, token):
    t, p = r["tenant"], r["id"]
    if not current or current["route"] != token:
        current = c.execute(
            """insert into delivery_contacts(tenant,patient,version,route,suffix,language)
           values(%s,%s,1,%s,%s,%s) on conflict(patient) do update set
           route=excluded.route,suffix=excluded.suffix,version=delivery_contacts.version+1,
           revision=delivery_contacts.revision+1,sms=false,whatsapp=false,sms_at=null,whatsapp_at=null returning *""",
            (t, p, token, b.mobile[-2:], r["language"]),
        ).fetchone()
        record(c, current, u["login"], "destination reset")
    if live_channel(b.channel):
        c.execute(
            "update delivery_contacts set sealed_destination=%s where patient=%s",
            (messaging.seal(t, p, b.mobile), p),
        )
    code = f"{secrets.randbelow(1000000):06}"
    binding = f"{p}/{current['version']}/{b.channel}/"
    proof = hmac.new(key(t, "proof"), (binding + code).encode(), "sha256").hexdigest()
    c.execute(
        """update delivery_contacts set challenge=%s,deadline=now()+interval '5 minutes',
       attempts=0,channel=%s,revision=revision+1 where patient=%s""",
        (proof, b.channel, p),
    )
    if live_channel(b.channel):
        messaging.send_code(c, t, b.channel, b.mobile, current["language"], code)
    else:
        path = directory() / (token + "." + b.channel)
        with open(path, "w", opener=lambda name, flags: os.open(name, flags, 0o600)) as f:
            f.write(code)
    return public(contact(c, p))


def verify(c, r, u, b):
    t, p = r["tenant"], r["id"]
    row = contact(c, p)
    check_revision(row, b)
    require(row and row["channel"], "Request another verification code.", 409)
    ch = row["channel"]
    require(ch in available() and r["messaging"], "Verification is paused.", 409)
    proof = hmac.new(
        key(t, "proof"), f"{p}/{row['version']}/{ch}/{b.code}".encode(), "sha256"
    ).hexdigest()
    left = c.execute(
        """update delivery_contacts set attempts=attempts+1 where patient=%s
        and deadline>clock_timestamp() and attempts<5 returning attempts""",
        (p,),
    ).fetchone()
    if not left or not hmac.compare_digest(proof, row["challenge"]):
        return None
    # The column is chosen from a fixed allowlist, never from a field supplied by the browser.
    field = {"sms": "sms_at", "whatsapp": "whatsapp_at"}[ch]
    c.execute(
        f"""update delivery_contacts set {field}=clock_timestamp(),channel=null,
        challenge=null,deadline=null,revision=revision+1 where patient=%s""",
        (p,),
    )
    row = contact(c, p)
    record(c, row, u["login"], "verified", (ch,))
    return public(row)


def choose(c, r, u, b):
    row = contact(c, r["id"])
    check_revision(row, b)
    require(not (b.sms or b.whatsapp) or r["messaging"], "Record messaging consent first.", 409)
    require(
        row and (not b.sms or row["sms_at"]) and (not b.whatsapp or row["whatsapp_at"]),
        "Verify each selected channel first.",
        409,
    )
    require(
        all(not getattr(b, ch) or row[ch] or ch in available() for ch in CHANNELS),
        "Channel paused. Ask the clinic to follow up.",
        409,
    )
    row = c.execute(
        """update delivery_contacts set sms=%s,whatsapp=%s,language=%s,revision=revision+1
          where patient=%s returning *""",
        (b.sms, b.whatsapp, b.language, r["id"]),
    ).fetchone()
    record(c, row, u["login"], "staff choice")
    import notices

    notices.queue(c, r["id"], "choice")
    return public(row)


def stop(c, p, actor, channels=CHANNELS):
    row = c.execute(
        """update delivery_contacts set sms=case when %s then false else sms end,
         whatsapp=case when %s then false else whatsapp end,revision=revision+1,
         channel=null,challenge=null,deadline=null where patient=%s returning *""",
        ("sms" in channels, "whatsapp" in channels, p),
    ).fetchone()
    if row:
        record(c, row, actor, "opt-out", channels)
