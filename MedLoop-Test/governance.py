"""Organisation approval, membership, partnership and reconciliation controls."""

import base64
import hashlib
import io
import os
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from PIL import Image
from pydantic import BaseModel, ConfigDict, Field

import accounts
from db import connect, digest, pool
from settings import mode


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Enrol(Strict):
    name: str = Field(min_length=3, max_length=90)
    kind: Literal["clinic", "hospital", "pharmacy"]
    contact: str = Field(max_length=150, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    representative: str = Field(min_length=2, max_length=100)
    address: str = Field(min_length=5, max_length=250)
    registration: str = Field(min_length=3, max_length=90)
    licence: str = Field(default="", max_length=100)
    proof: str = Field(min_length=16, max_length=2700000)


class Revision(Strict):
    name: str
    revision: int = Field(gt=0)


class Decision(Revision):
    state: Literal["review", "approved", "suspended", "rejected", "revoked"]
    verified: bool = False


Role = Literal["pharmacy", "clinic", "ops"]


class Member(Strict):
    login: str
    action: Literal["suspend", "restore", "offboard", "end_sessions", "role"]
    role: Role | None = None


class Pair(Strict):
    partner: str
    pharmacy: str
    desk: str
    active: bool


class ReviewTicket(Strict):
    role: Role


def require(flag, status=403, detail="Action unavailable"):
    if not flag:
        raise HTTPException(status, detail)


def permitted(c, tenant):
    row = c.execute(
        "select state,name from organisations where lower(name)=lower(%s) for share", (tenant,)
    ).fetchone()
    return (
        row["state"] == "approved" and row["name"] == tenant
        if row
        else mode() in ("training", "test")
    )


def audit(c, tenant, actor, action, subject):
    c.execute(
        "insert into governance(tenant,actor,action,subject_hash) values(%s,%s,%s,%s)",
        (tenant, actor, action, digest(str(subject))),
    )


def verify_admin(c, u, platform=False):
    require(u["role"] == ("platform" if platform else "org_admin"))
    require(platform or permitted(c, u["tenant"]))
    row = c.execute(
        "select verified_email from staff where login=%s and tenant=%s and role=%s and enabled for share",
        (u["login"], u["tenant"], u["role"]),
    ).fetchone()
    require(row and row["verified_email"])
    return row["verified_email"].lower()


def freeze(c, tenant, pharmacy=None, desk=None):
    import parcels
    from service import cancel

    rows = c.execute(
        """select p.id from patients p join assignments a on a.patient=p.id and a.role='pharmacy'
    join assignments d on d.patient=p.id and d.role='ops'
    where p.tenant=%s and (%s::text is null or a.login=%s) and (%s::text is null or d.login=%s)
    order by p.id for update of p""",
        (tenant, pharmacy, pharmacy, desk, desk),
    ).fetchall()
    for row in rows:
        c.execute(
            """update outbox set state='suppressed' where patient=%s and state in ('queued','leased','retry','dead')""",
            (row["id"],),
        )
        orders = c.execute(
            """select o.*,i.sku from orders o join items i on o.item=i.id
            where i.patient=%s and o.status in ('Reserved','Packed','In transit','Failed','On hold') order by o.id for update of o""",
            (row["id"],),
        ).fetchall()
        for o in orders:
            if o["status"] == "Reserved":
                cancel(c, tenant, o, "Cancelled")
                c.execute("update items set status='Closed' where id=%s", (o["item"],))
            elif o["status"] != "On hold":
                c.execute(
                    """update orders set status='On hold',reason='Access revoked',owner='Pharmacy',
                 next_step='Reconcile custody' where id=%s""",
                    (o["id"],),
                )
                c.execute("update items set status='On hold' where id=%s", (o["item"],))
                parcels.hold(c, o["id"])
            c.execute(
                "insert into reconciliation_tasks(tenant,order_id,reason) values(%s,%s,'Access revoked') on conflict do nothing",
                (tenant, o["id"]),
            )


def stop_org(c, t):
    c.execute(
        "delete from sessions where login in (select login from staff where tenant=%s) or patient in (select id from patients where tenant=%s)",
        (t, t),
    )
    c.execute("delete from account_reviews where tenant=%s", (t,))
    c.execute(
        """update account_grants set revoked=now() where revoked is null and consumed is null and
      (application in (select id from staff_requests where organisation=%s) or login in (select login from staff where tenant=%s))""",
        (t, t),
    )
    c.execute("update patients set invitation_until=null where tenant=%s", (t,))
    freeze(c, t)
    for r in c.execute(
        "select tenant,pharmacy,desk from partnerships where partner=%s order by tenant,pharmacy,desk",
        (t,),
    ).fetchall():
        freeze(c, r["tenant"], r["pharmacy"], r["desk"])
    c.execute(
        """update delivery_partners set active=false where tenant=%s or (tenant,pharmacy,desk)
              in (select tenant,pharmacy,desk from partnerships where partner=%s)""",
        (t, t),
    )


def proof_bytes(encoded):
    try:
        src = base64.b64decode(encoded, validate=True)
        with Image.open(io.BytesIO(src), formats=["PNG", "JPEG"]) as image:
            require(image.width * image.height <= 6000000, 422)
            image.verify()
        with Image.open(io.BytesIO(src), formats=["PNG", "JPEG"]) as im:
            dst = io.BytesIO()
            im.convert("RGB").save(dst, format="PNG")
            require(dst.tell() <= 4000000, 422)
            return dst.getvalue()
    except (OSError, ValueError, Image.DecompressionBombError, SyntaxError):
        raise HTTPException(422, "Use a clear PNG or JPEG") from None


def metrics(c):
    totals = c.execute("""select count(*) filter(where state in ('queued','retry','leased')) pending,
        count(*) filter(where state in ('unknown','dead','failed')) failures,
        coalesce(extract(epoch from now()-min(created) filter(where state in ('queued','retry','leased')))::int,0) oldest,
        exists(select 1 from heartbeat where last_seen>now()-interval '90 seconds') worker,
        (select max(verified) from restore_checks) last_restore,
        (select max(completed) from backup_runs where state='complete') last_backup from outbox""").fetchone()
    totals["mail_unknown"] = c.execute(
        "select count(*) total from account_mail_delivery where state='unknown'"
    ).fetchone()["total"]
    totals["archive"] = c.execute(
        """select count(*) filter(where state in ('queued','retry','leased')) pending,
        count(*) filter(where state='failed') failures from document_archive_jobs"""
    ).fetchone()
    stats = pool().get_stats()
    totals.update(connections=stats.get("pool_size", 0), waiting=stats.get("requests_waiting", 0))
    totals["alerts"] = [
        m
        for cond, m in [
            (not totals["worker"], "Worker heartbeat overdue. Inspect the worker."),
            (totals["oldest"] > 120, "Queue older than two minutes. Check provider availability."),
            (totals["failures"], "Check failed and unknown submissions before replay."),
            (
                totals["archive"]["failures"],
                "Private document archival failed. Check storage access and retry reconciliation.",
            ),
            (
                totals["mail_unknown"],
                "Account mail has an uncertain outcome. Reconcile with the mail provider before reissuing.",
            ),
            (
                not c.execute(
                    """select 1 from backup_runs where state='complete'
                    and completed>now()-interval '24 hours' limit 1"""
                ).fetchone(),
                "No completed backup in 24 hours. Check the backup schedule and storage.",
            ),
            (
                not c.execute(
                    "select 1 from restore_checks where verified>now()-interval '30 days' limit 1"
                ).fetchone(),
                "No recent verified restore. Rehearse recovery.",
            ),
        ]
        if cond
    ]
    return totals


def routes(user):
    router = APIRouter(prefix="/api/control")

    @router.post("/enrol")
    def enrol(body: Enrol, request: Request):
        require(
            os.getenv("RESTRICTED_DEMO", "0") != "1",
            403,
            "Registration is closed in this restricted demonstration.",
        )
        require(accounts.permit(request, "organisation", maximum=5), 429, "Try again later")
        require(body.kind != "pharmacy" or body.licence, 422, "A licence is required")
        name = " ".join(body.name.split())
        require(len(name) >= 3, 422)
        proof = proof_bytes(body.proof)
        with connect() as c:
            row = c.execute(
                """insert into organisations(name,kind,contact,address,representative,registration,licence,proof,proof_hash)
             select %s,%s,%s,%s,%s,%s,%s,%s,%s where not exists(select 1 from staff where lower(tenant)=lower(%s))
             on conflict do nothing returning name""",
                (
                    name,
                    body.kind,
                    body.contact.lower(),
                    body.address,
                    body.representative,
                    body.registration,
                    body.licence if body.kind == "pharmacy" else "",
                    proof,
                    hashlib.sha256(proof).hexdigest(),
                    name,
                ),
            ).fetchone()
            if row:
                audit(c, name, "applicant", "submitted", body.contact.lower())
        return {
            "message": "If eligible, the registration will enter manual review. No access has been granted."
        }

    @router.get("/overview")
    def overview(u=Depends(user), offset: int = 0):
        with connect() as c:
            t = u["tenant"]
            platform = u["role"] == "platform"
            verify_admin(c, u, platform)
            require(0 <= offset <= 100000, 422)
            history = c.execute(
                """select actor,action,recorded from governance where (%s or tenant=%s)
              order by id desc limit 30""",
                (platform, t),
            ).fetchall()
            if platform:
                return dict(
                    history=history,
                    health=metrics(c),
                    summary=c.execute("""select (select count(*) from organisations) organisations,
                        (select count(*) from staff where enabled) staff,
                        (select count(*) from partnership_requests where state='active') partnerships,
                        (select count(*) from reconciliation_tasks where resolved is null) exceptions""").fetchone(),
                    organisations=c.execute(
                        """select name,kind,contact,address,
                  representative,registration,licence,state,revision,contact_verified,legal_status from organisations order by lower(name) limit 25 offset %s""",
                        (offset,),
                    ).fetchall(),
                )
            return dict(
                history=history,
                members=c.execute(
                    """select login,role,enabled,offboarded from staff
              where tenant=%s and role in ('clinic','ops','pharmacy') order by login limit 25 offset %s""",
                    (t, offset),
                ).fetchall(),
                partners=c.execute(
                    """select partner,pharmacy,desk,active from partnerships join delivery_partners
              using(tenant,pharmacy,desk) where tenant=%s order by pharmacy,desk limit 100""",
                    (t,),
                ).fetchall(),
                tasks=c.execute(
                    """select order_id,status,r.reason from reconciliation_tasks r join orders o on o.id=r.order_id
              where r.tenant=%s and r.resolved is null order by order_id limit 100""",
                    (t,),
                ).fetchall(),
                failures=c.execute(
                    """select state,count(*) total from outbox j join patients p on j.patient=p.id
                where p.tenant=%s and state in ('unknown','failed','dead') group by state""",
                    (t,),
                ).fetchall(),
            )

    @router.post("/proof")
    def proof(b: Revision, u=Depends(user)):
        with connect() as c:
            verify_admin(c, u, True)
            r = c.execute(
                "select proof from organisations where name=%s and revision=%s",
                (b.name, b.revision),
            ).fetchone()
            require(r, 404)
            audit(c, b.name, u["login"], "proof viewed", b.revision)
            return {"image": base64.b64encode(r["proof"]).decode()}

    @router.post("/decision")
    def decision(b: Decision, u=Depends(user)):
        permitted_states = {
            "pending": ["review", "rejected"],
            "review": ["approved", "rejected"],
            "approved": ["suspended", "revoked"],
            "suspended": ["review", "revoked"],
        }
        with connect() as c:
            actor = verify_admin(c, u, True)
            r = c.execute(
                "select * from organisations where name=%s for update", (b.name,)
            ).fetchone()
            require(
                r
                and r["revision"] == b.revision
                and b.state in permitted_states.get(r["state"], ()),
                409,
                "Refresh this review.",
            )
            require(actor != r["contact"] and u["tenant"].lower() != b.name.lower())
            require(
                b.state != "approved" or b.verified,
                422,
                "Confirm independent operational approval.",
            )
            c.execute(
                """update organisations set revision=revision+1,state=%s,reviewed_by=%s,updated=now() where name=%s""",
                (b.state, u["login"], b.name),
            )
            if b.state == "approved":
                from onboarding import activate_owner

                owner = c.execute(
                    "select verified from organisation_owners where organisation=%s", (b.name,)
                ).fetchone()
                require(
                    not owner or owner["verified"],
                    422,
                    "The owner must verify their contact first.",
                )
                activate_owner(c, b.name)
            if b.state in ("suspended", "revoked", "rejected"):
                stop_org(c, b.name)
            audit(c, b.name, u["login"], "organisation " + b.state, r["proof_hash"])
            import finance

            if finance.enabled():
                for owner in c.execute(
                    "select login from staff where tenant=%s and role='org_admin'", (b.name,)
                ).fetchall():
                    finance.notify(
                        c,
                        "staff:" + owner["login"],
                        "organisation:" + b.name + ":" + str(b.revision),
                        "Organisation operational status / " + b.state,
                    )
            return True

    @router.post("/ticket")
    def ticket(b: ReviewTicket, u=Depends(user)):
        with connect() as c:
            actor = verify_admin(c, u)
            return {"key": accounts.reviewer_key(c, u["tenant"], actor, b.role)}

    @router.post("/member")
    def member(b: Member, u=Depends(user)):
        t = u["tenant"]
        with connect() as c:
            verify_admin(c, u)
            target = c.execute(
                """select * from staff where tenant=%s and login=%s and login<>%s
             and role in ('pharmacy','clinic','ops') and not offboarded for update""",
                (t, b.login, u["login"]),
            ).fetchone()
            require(target, 404)
            if b.action == "role":
                require(
                    b.role
                    and target["enabled"]
                    and not c.execute(
                        """select 1 from assignments where login=%s
                 union all select 1 from delivery_partners where pharmacy=%s or desk=%s""",
                        (b.login,) * 3,
                    ).fetchone(),
                    409,
                    "Reconcile existing assignments first.",
                )
                c.execute("update staff set role=%s where login=%s", (b.role, b.login))
                c.execute(
                    "update staff_requests set role=%s where login=%s and state='active'",
                    (b.role, b.login),
                )
            elif b.action == "restore":
                require(
                    not target["enabled"]
                    and not c.execute(
                        "select 1 from staff_requests where login=%s and state='revoked'",
                        (b.login,),
                    ).fetchone(),
                    409,
                )
                c.execute("update staff set enabled=true where login=%s", (b.login,))
            elif b.action != "end_sessions":
                c.execute(
                    "update staff set enabled=false,offboarded=%s where login=%s",
                    (b.action == "offboard", b.login),
                )
                if b.action == "offboard":
                    c.execute("delete from factors where login=%s", (b.login,))
                    c.execute(
                        "update staff_requests set state='revoked' where login=%s", (b.login,)
                    )
            c.execute("delete from sessions where login=%s", (b.login,))
            accounts.invalidate(c, b.login)
            audit(
                c, t, u["login"], b.action + (" " + b.role if b.action == "role" else ""), b.login
            )
            return True

    @router.post("/partner")
    def partner(b: Pair, u=Depends(user)):
        t = u["tenant"]
        k = (t, b.pharmacy, b.desk)
        with connect() as c:
            verify_admin(c, u)
            require(t != b.partner)
            if b.active:
                require(
                    c.execute(
                        "select 1 from organisations where name=%s and state='approved' and kind='pharmacy' for share",
                        (b.partner,),
                    ).fetchone(),
                    409,
                    "Verify the pharmacy first.",
                )
                for login, role in ((b.pharmacy, "pharmacy"), (b.desk, "ops")):
                    require(
                        c.execute(
                            "select 1 from staff where tenant=%s and role=%s and login=%s and enabled for share",
                            (t, role, login),
                        ).fetchone(),
                        404,
                    )
                c.execute(
                    """insert into delivery_partners(tenant,pharmacy,desk,active) values(%s,%s,%s,true)
                    on conflict(tenant,pharmacy,desk) do update set active=true""",
                    k,
                )
                require(
                    c.execute(
                        """insert into partnerships(tenant,pharmacy,desk,partner,approved_by) values(%s,%s,%s,%s,%s)
                 on conflict(tenant,pharmacy,desk) do update set approved_by=excluded.approved_by,changed=now()
                 where partnerships.partner=excluded.partner returning partner""",
                        (*k, b.partner, u["login"]),
                    ).fetchone(),
                    409,
                    "This team belongs to a different partner.",
                )
            else:
                require(
                    c.execute(
                        """update delivery_partners d set active=false from partnerships p
                 where (d.tenant,d.pharmacy,d.desk)=(p.tenant,p.pharmacy,p.desk)
                 and (p.tenant,p.pharmacy,p.desk)=(%s,%s,%s) and p.partner=%s and active returning p.partner""",
                        (*k, b.partner),
                    ).fetchone(),
                    404,
                )
                freeze(c, *k)
            audit(c, t, u["login"], "partner approved" if b.active else "partner revoked", k)
            return True

    @router.post("/resolve/{order}")
    def resolve(order: int, u=Depends(user)):
        with connect() as c:
            verify_admin(c, u)
            require(
                c.execute(
                    """update reconciliation_tasks r set resolved=now(),resolved_by=%s from orders o
              where r.tenant=%s and r.order_id=o.id and o.id=%s and o.status in ('Cancelled','Quarantined','Delivered')
              and resolved is null returning o.id""",
                    (u["login"], u["tenant"], order),
                ).fetchone(),
                409,
                "Reconcile physical custody before closing.",
            )
            audit(c, u["tenant"], u["login"], "exception closed", order)
            return True

    return router
