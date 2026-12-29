"""Owner contact verification and independent operational approval."""

import os
import secrets
from typing import Annotated, Literal

from fastapi import APIRouter, Request
from psycopg.types.json import Jsonb
from pydantic import Field, StringConstraints

import account_delivery
from accounts import permit
from db import connect, digest, password
from governance import Strict, audit, require

Password = Annotated[str, StringConstraints(strip_whitespace=False, min_length=14, max_length=200)]


class Registration(Strict):
    name: str = Field(min_length=3, max_length=90)
    kind: Literal["clinic", "hospital", "pharmacy"]
    contact: str = Field(max_length=150, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    representative: str = Field(min_length=2, max_length=100)
    address: str = Field(min_length=5, max_length=250)
    mobile: str = Field(pattern=r"^\+[1-9][0-9]{7,14}$")
    service_location: str = Field(min_length=2, max_length=100)
    login: str = Field(pattern=r"^[a-z0-9][a-z0-9._-]{2,79}$")
    secret: Password


class Resend(Strict):
    login: str = Field(pattern=r"^[a-z0-9][a-z0-9._-]{2,79}$")
    secret: Password


class Confirmation(Strict):
    token: str = Field(min_length=40, max_length=100)
    secret: Password


def activate_owner(c, organisation):
    owner = c.execute(
        """select e.*,o.contact from organisation_owners e
           join organisations o on o.name=e.organisation
           where e.organisation=%s and e.verified is not null and o.state='approved'
           and e.activated is null for update of e""",
        (organisation,),
    ).fetchone()
    if not owner:
        return
    c.execute(
        """insert into staff(login,tenant,role,password,verified_email,require_factor)
           values(%s,%s,'org_admin',%s,%s,true)""",
        (owner["login"], organisation, owner["password_hash"], owner["contact"]),
    )
    for factor in owner["factor_hashes"]:
        c.execute("insert into factors values(%s,%s)", (owner["login"], factor))
    c.execute(
        """update organisation_owners set activated=clock_timestamp(),
           password_hash='',factor_hashes=null where organisation=%s""",
        (organisation,),
    )
    c.execute(
        "insert into windows values(%s,'Morning',true),(%s,'Evening',true)",
        (organisation, organisation),
    )
    audit(c, organisation, owner["login"], "owner activated", organisation)


router = APIRouter(prefix="/api/registration")


@router.post("", status_code=202)
def register(body: Registration, request: Request):
    require(
        os.getenv("RESTRICTED_DEMO", "0") != "1",
        403,
        "Registration is closed in this restricted demonstration.",
    )
    require(permit(request, "owner-registration", maximum=5), 429, "Try again later.")
    token = secrets.token_urlsafe(36)
    name = " ".join(body.name.split())
    email = body.contact.lower()
    with connect() as c:
        c.execute("select pg_advisory_xact_lock(913139)")
        require(
            not c.execute(
                """select 1 from organisations where lower(name)=lower(%s) or lower(contact)=%s
                   union all select 1 from staff where login=%s or verified_email=%s
                   union all select 1 from organisation_owners where login=%s""",
                (name, email, body.login, email, body.login),
            ).fetchone(),
            409,
            "An organisation or account already uses these details.",
        )
        c.execute(
            """insert into organisations
               (name,kind,contact,address,representative,registration,licence,proof,proof_hash,mobile,service_location,service_areas)
               values(%s,%s,%s,%s,%s,'','',%s,%s,%s,%s,%s)""",
            (
                name,
                body.kind,
                email,
                body.address,
                body.representative,
                b"",
                digest(""),
                body.mobile,
                body.service_location,
                Jsonb([body.service_location]),
            ),
        )
        c.execute(
            """insert into organisation_owners
               (organisation,login,password_hash,challenge_hash,expires)
               values(%s,%s,%s,%s,clock_timestamp()+interval '30 minutes')""",
            (name, body.login, password(body.secret, secrets.token_hex(16)), digest(token)),
        )
        require(
            account_delivery.deliver(email, "organisation-verify", body.login, token),
            503,
            "Contact verification is unavailable. Ask the operator to configure email delivery.",
        )
        audit(c, name, "applicant", "contact verification requested", email)
        import finance

        if finance.enabled():
            finance.notify(
                c,
                "system:platform",
                "organisation:" + name,
                "Organisation registration awaits review",
            )
    return {
        "message": "Check your contact inbox to verify the organisation. Operational approval follows separately."
    }


@router.post("/verify")
def verify(body: Confirmation, request: Request):
    require(permit(request, "owner-confirmation", maximum=12), 429, "Try again later.")
    codes = [secrets.token_urlsafe(18) for _ in range(10)]
    with connect() as c:
        row = c.execute(
            """select * from organisation_owners where challenge_hash=%s
               and expires>clock_timestamp() and verified is null for update""",
            (digest(body.token),),
        ).fetchone()
        require(row, 400, "This verification link is invalid or expired.")
        expected = password(body.secret, row["password_hash"].split(":")[0])
        require(
            secrets.compare_digest(row["password_hash"], expected),
            400,
            "Check the registration password.",
        )
        c.execute(
            """update organisation_owners set verified=clock_timestamp(),challenge_hash=null,
               factor_hashes=%s where organisation=%s""",
            ([digest(code) for code in codes], row["organisation"]),
        )
        c.execute(
            "update organisations set contact_verified=true where name=%s", (row["organisation"],)
        )
        audit(c, row["organisation"], row["login"], "contact verified", row["organisation"])
        activate_owner(c, row["organisation"])
    return {
        "message": "Contact verified. Save your one-use sign-in codes privately. Sign-in becomes available after operational approval.",
        "codes": codes,
    }


@router.post("/resend", status_code=202)
def resend(body: Resend, request: Request):
    require(
        os.getenv("RESTRICTED_DEMO", "0") != "1",
        403,
        "Registration is closed in this restricted demonstration.",
    )
    require(permit(request, "owner-resend", maximum=5), 429, "Try again later.")
    with connect() as c:
        row = c.execute(
            """select e.*,o.contact from organisation_owners e join organisations o on o.name=e.organisation
               where e.login=%s and e.verified is null and e.activated is null
               and o.state in ('pending','review') for update of e""",
            (body.login,),
        ).fetchone()
        expected = password(body.secret, row["password_hash"].split(":")[0] if row else "0" * 32)
        if row and secrets.compare_digest(expected, row["password_hash"]):
            token = secrets.token_urlsafe(36)
            require(
                account_delivery.deliver(
                    row["contact"], "organisation-verify", row["login"], token
                ),
                503,
                "Contact verification is unavailable. Ask the operator to configure email delivery.",
            )
            c.execute(
                "update organisation_owners set challenge_hash=%s,expires=clock_timestamp()+interval '30 minutes' where login=%s",
                (digest(token), body.login),
            )
            audit(
                c,
                row["organisation"],
                row["login"],
                "contact verification reissued",
                row["organisation"],
            )
    return {
        "message": "If eligible, a new verification link has been sent to the registered contact."
    }
