"""Staff access. No patient identifiers or credentials in operational events."""

import re
import secrets
from typing import Literal

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field, field_validator

import account_delivery
from db import account, connect, digest, password

router = APIRouter(prefix="/api/accounts")
INVALID = (
    "This link is invalid, expired or already used. Request a new link or contact your operator."
)
NEUTRAL = "If your staff account has a verified address, a link will arrive shortly. Check your work inbox or request help."
ROLES = ("clinic", "pharmacy", "ops")


def require(ok, detail="Access denied", status=403):
    if not ok:
        raise HTTPException(status, detail)


def audit(c, event, subject, actor=None):
    c.execute(
        "insert into account_audit(action,subject_hash,actor_hash) values(%s,%s,%s)",
        (event, digest(subject), digest(actor) if actor else None),
    )


def permit(request, kind, identifier=None, maximum=12):
    # Separate, committed buckets. A rejected transaction cannot undo an attempt.
    def count(c, key):
        return c.execute(
            """insert into account_limits values(%s,now(),1)
          on conflict(bucket) do update set
            hits=case when account_limits.since<now()-interval '15 minutes' then 1 else account_limits.hits+1 end,
            since=case when account_limits.since<now()-interval '15 minutes' then now() else account_limits.since end
          returning hits""",
            (digest(kind + ":" + key),),
        ).fetchone()["hits"]

    with connect() as c:
        ok = count(c, "ip:" + request.client.host) <= maximum
        if identifier is not None and ok:
            ok = count(c, "id:" + identifier) <= 5
        return ok


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Organised(Strict):
    organisation: str = Field(min_length=2, max_length=100)

    @field_validator("organisation")
    @classmethod
    def clean_org(cls, v):
        if not v.isprintable() or len(v.strip()) < 2:
            raise ValueError("Organisation required")
        return v.strip()


class Application(Organised):
    email: str = Field(max_length=200)

    @field_validator("email")
    @classmethod
    def clean_email(cls, v):
        v = v.strip().lower()
        if not re.fullmatch(r"[a-z0-9_+'-]+(?:[.][a-z0-9_+'-]+)*@[a-z0-9-]+(?:[.][a-z0-9-]+)+", v):
            raise ValueError("Use a work email")
        return v


class Identifier(Strict):
    login: str = Field(min_length=1, max_length=100)

    @field_validator("login")
    @classmethod
    def clean_login(cls, v):
        if not v.strip() or not v.isprintable():
            raise ValueError("Username required")
        return v.strip()


class Help(Identifier, Organised):
    reason: Literal["password", "factor"]


class Finish(Strict):
    purpose: Literal["activate", "reset"]
    token: str = Field(min_length=1, max_length=160)
    secret: str = Field(min_length=14, max_length=200)
    factor: str = Field(default="", max_length=128)


class Decision(Strict):
    item: int = Field(gt=0, le=2**63 - 1)
    action: Literal["approve", "reject", "revoke", "resend", "resolve"]
    verified: bool = False


@router.post("/request", status_code=202)
def apply(body: Application, request: Request):
    require(permit(request, "apply"), "Please try again in 15 minutes.", 429)
    with connect() as c:
        c.execute(
            """insert into staff_requests(email,organisation) values(%s,%s)
           on conflict(organisation,email) do update set state='pending',created=now(),reviewed=null,
           login=null,role=null,factor_hashes=null where staff_requests.state in ('rejected','revoked')""",
            (body.email, body.organisation),
        )
        audit(c, "requested", body.email)
    return {
        "message": "Request received. Your organisation’s operator checks your work address, employment and role before sending an invitation. If you don’t hear back, confirm the organisation name with them."
    }


def ticket(c, org, login, reason):
    c.execute(
        """insert into account_help(organisation,login,reason) values(%s,%s,%s)
      on conflict do nothing""",
        (org, login, reason),
    )


@router.post("/help", status_code=202)
def help_request(body: Help, request: Request):
    require(permit(request, "help"), "Please try again in 15 minutes.", 429)
    with connect() as c:
        ticket(c, body.organisation, body.login, body.reason)
        audit(c, "support requested", body.login)
    return {
        "message": "Help requested. Contact your organisation’s MedLoop operator in person with your work ID. They will verify your identity before any account or factor changes."
    }


@router.post("/forgot", status_code=202)
def forgot(body: Identifier, request: Request):
    # Account existence is only checked by the independent worker after the response.
    if permit(request, "forgot", body.login):
        with connect() as c:
            c.execute("insert into account_jobs(identifier) values(%s)", (digest(body.login),))
    return {"message": NEUTRAL}


def invalidate(c, login):
    c.execute(
        """update account_grants set revoked=clock_timestamp()
        where login=%s and consumed is null and revoked is null""",
        (login,),
    )
    c.execute("delete from account_jobs where identifier=%s", (digest(login),))


def issue(c, login, address, purpose, application=None):
    token = secrets.token_urlsafe(36)
    if not account_delivery.deliver(address, purpose, login, token):
        audit(c, purpose + " delivery failed", login)
        return False
    c.execute(
        """update account_grants set revoked=clock_timestamp() where login=%s and purpose=%s
        and consumed is null and revoked is null""",
        (login, purpose),
    )
    c.execute(
        """insert into account_grants(hash,login,purpose,application,recipient_hash,deadline)
         values(%s,%s,%s,%s,%s,clock_timestamp()+interval '15 minutes')""",
        (digest(token), login, purpose, application, digest(address)),
    )
    audit(c, purpose + " sent", login)
    return True


def drain_accounts():
    with connect() as c:
        c.execute("delete from account_limits where since<now()-interval '1 hour'")
        c.execute("delete from account_reviews where deadline<=now()")
        c.execute("delete from account_jobs where created<now()-interval '15 minutes'")
    for _ in range(25):
        with connect() as c:
            job = c.execute("select * from account_jobs order by id limit 1").fetchone()
            if not job:
                return
            # Lock the staff row first, matching finish and operator recovery.
            person = c.execute(
                """select login,tenant,verified_email from staff where enabled
                and encode(sha256(convert_to(login,'UTF8')),'hex')=%s for update""",
                (job["identifier"],),
            ).fetchone()
            if not c.execute(
                "delete from account_jobs where id=%s returning id", (job["id"],)
            ).fetchone():
                continue
            if person and person["verified_email"]:
                if not issue(c, person["login"], person["verified_email"], "reset"):
                    ticket(c, person["tenant"], person["login"], "delivery")


def reviewer_key(c, tenant, reviewer, role):
    from governance import permitted

    require(permitted(c, tenant))
    require(
        role in ROLES
        and reviewer.strip()
        and c.execute("select 1 from staff where tenant=%s and enabled", (tenant,)).fetchone()
    )
    key = secrets.token_urlsafe(36)
    c.execute(
        "insert into account_reviews values(%s,%s,%s,%s,now()+interval '15 minutes')",
        (digest(key), reviewer.strip().lower(), tenant, role),
    )
    audit(c, "review opened", tenant, reviewer)
    return key


def reviewer(c, request):
    key = request.headers.get("x-review", "")
    row = c.execute(
        "select * from account_reviews where hash=%s and deadline>clock_timestamp() for update",
        (digest(key),),
    ).fetchone()
    from governance import permitted

    require(row and permitted(c, row["tenant"]), "Open a new private operator session.")
    return row


@router.post("/queue")
def queue(request: Request):
    require(permit(request, "queue", maximum=90), "Try again in 15 minutes.", 429)
    with connect() as c:
        op = reviewer(c, request)
        applications = c.execute(
            """select r.id,email,r.role,case when state='invited' and g.deadline<=now()
            then 'expired' else state end state from staff_requests r
            left join account_grants g on g.application=r.id and g.revoked is null and g.consumed is null
            where organisation=%s and state!='active' order by (state='pending') desc,r.id desc""",
            (op["tenant"],),
        ).fetchall()
        support = c.execute(
            "select id,login,reason from account_help where organisation=%s and resolved is null order by id",
            (op["tenant"],),
        ).fetchall()
        return dict(
            organisation=op["tenant"],
            role=op["role"],
            applications=applications,
            support=support,
            remaining_ms=c.execute(
                "select greatest(0,extract(epoch from (%s-clock_timestamp()))*1000)::int ms",
                (op["deadline"],),
            ).fetchone()["ms"],
        )


@router.post("/close")
def close(request: Request):
    with connect() as c:
        op = reviewer(c, request)
        c.execute("delete from account_reviews where hash=%s", (op["hash"],))
    return True


@router.post("/decision")
def decide(body: Decision, request: Request):
    require(permit(request, "review", maximum=50), "Try again in 15 minutes.", 429)
    with connect() as c:
        op = reviewer(c, request)
        actor, org, role = op["reviewer"], op["tenant"], op["role"]
        if body.action == "resolve":
            require(body.verified)
            case = c.execute(
                """update account_help set resolved=now() where organisation=%s and id=%s
                and resolved is null returning login""",
                (org, body.item),
            ).fetchone()
            require(case)
            audit(c, "support closed", case["login"], actor)
            return {"message": "Support review closed."}
        r = c.execute(
            "select * from staff_requests where id=%s and organisation=%s for update",
            (body.item, org),
        ).fetchone()
        require(r and r["email"] != actor)
        email = r["email"]
        c.execute("select pg_advisory_xact_lock(hashtextextended(%s,0))", (email,))
        if body.action in ("reject", "revoke"):
            expected = ("pending",) if body.action == "reject" else ("invited", "failed")
            require(
                r["state"] in expected,
                "Already reviewed.",
                409,
            )
            if r["login"]:
                invalidate(c, r["login"])
            state = "rejected" if body.action == "reject" else "revoked"
            c.execute(
                "update staff_requests set state=%s,reviewed=now(),factor_hashes=null where id=%s",
                (state, r["id"]),
            )
            audit(c, state, email, actor)
            sent = account_delivery.deliver(email, state)
            if not sent:
                audit(c, "notice failed", email, actor)
            return {
                "message": f"Request {state}."
                + ("" if sent else " Notification unavailable. Follow up privately.")
            }
        require(
            body.verified, "Verify employment, organisation, work address and permitted role first."
        )
        require(
            (body.action == "approve" and r["state"] == "pending")
            or (
                body.action == "resend"
                and r["state"] in ("invited", "failed")
                and r["role"] == role
            ),
            "Refresh the queue or open a session for the assigned role.",
            409,
        )
        require(
            not c.execute(
                """select 1 from staff where verified_email=%s or lower(login)=%s
            union all select 1 from staff_requests where email=%s and id<>%s and state in ('invited','active')""",
                (email, email, email, r["id"]),
            ).fetchone(),
            "Membership review required. Contact the operator.",
            409,
        )
        if role == "ops":
            c.execute("select pg_advisory_xact_lock(hashtextextended(%s,1))", (org,))
            require(
                not c.execute(
                    """select 1 from staff where role='ops' and enabled and tenant=%s
                union all select 1 from staff_requests where organisation=%s and role='ops' and state='invited' and id<>%s""",
                    (org, org, r["id"]),
                ).fetchone(),
                "This organisation already has a delivery desk.",
                409,
            )
        login = r["login"] or "staff-" + secrets.token_hex(8)
        invalidate(c, login)
        codes = [secrets.token_urlsafe(18) for _ in range(10)]
        sent = issue(c, login, email, "activate", r["id"])
        c.execute(
            """update staff_requests set state=%s,login=%s,role=%s,reviewed=now(),factor_hashes=%s where id=%s""",
            (
                "invited" if sent else "failed",
                login,
                role,
                [digest(v) for v in codes] if sent else None,
                r["id"],
            ),
        )
        audit(c, body.action, email, actor)
        if not sent:
            return {
                "message": "Delivery unavailable. Restore the channel and reissue after verification."
            }
        return {
            "message": "Invitation sent. Hand these one-use codes to the verified recipient separately. Use one to activate and one per sign-in.",
            "codes": codes,
        }


def notify_owner(c, login):
    person = c.execute(
        "select tenant,verified_email from staff where login=%s", (login,)
    ).fetchone()
    if not person["verified_email"] or not account_delivery.deliver(
        person["verified_email"], "password changed", login
    ):
        ticket(c, person["tenant"], login, "notice")
        audit(c, "notice failed", login)


@router.post("/finish")
def finish(body: Finish, request: Request):
    require(permit(request, "finish", maximum=20), "Try again in 15 minutes.", 429)
    with connect() as c:
        token = digest(body.token)
        g = c.execute(
            "select * from account_grants where hash=%s and purpose=%s", (token, body.purpose)
        ).fetchone()
        require(g, INVALID, 400)
        login = g["login"]
        if body.purpose == "activate":
            person = c.execute(
                "select * from staff_requests where id=%s for update", (g["application"],)
            ).fetchone()
            require(
                person and person["state"] == "invited" and person["login"] == login, INVALID, 400
            )
            from governance import permitted

            require(permitted(c, person["organisation"]), INVALID, 400)
            email = person["email"]
        else:
            person = c.execute("select * from staff where login=%s for update", (login,)).fetchone()
            require(person and person["enabled"] and person["verified_email"], INVALID, 400)
            email = person["verified_email"]
        require(g["recipient_hash"] == digest(email), INVALID, 400)
        used = c.execute(
            """update account_grants set consumed=clock_timestamp() where hash=%s and
            revoked is null and consumed is null and deadline>clock_timestamp() returning hash""",
            (token,),
        ).fetchone()
        require(used, INVALID, 400)
        if body.purpose == "activate":
            hashes = person["factor_hashes"]
            require(digest(body.factor) in hashes, "Check your separate verification code.", 400)
            require(
                not c.execute(
                    "select 1 from staff where login=%s or verified_email=%s", (login, email)
                ).fetchone(),
                INVALID,
                400,
            )
            hashes.remove(digest(body.factor))
            account(c, person["organisation"], person["role"], login, body.secret)
            c.execute(
                "update staff set verified_email=%s,require_factor=true where login=%s",
                (email, login),
            )
            for value in hashes:
                c.execute("insert into factors values(%s,%s)", (login, value))
            c.execute(
                "update staff_requests set state='active',factor_hashes=null where id=%s",
                (g["application"],),
            )
            audit(c, "activated", login)
        else:
            old = person["password"]
            require(
                not secrets.compare_digest(old, password(body.secret, old.split(":")[0])),
                "Choose a different password.",
                400,
            )
            c.execute(
                "update staff set password=%s where login=%s",
                (password(body.secret, secrets.token_hex(16)), login),
            )
            c.execute("delete from sessions where login=%s", (login,))
            invalidate(c, login)
            audit(c, "password changed", login)
            notify_owner(c, login)
    return {
        "message": "Account activated. Sign in with your assigned username and a fresh verification code."
        if body.purpose == "activate"
        else "Password changed. Sign in again with your new password."
    }
