"""Bilateral partnerships, explicit workspaces and restricted physical returns."""

import os

from fastapi import APIRouter, Depends, Request
from pydantic import Field

from db import connect, digest
from governance import Strict, audit, freeze, permitted, require, verify_admin


class PartnerRequest(Strict):
    partner: str = Field(min_length=3, max_length=90)


class Decision(Strict):
    action: str = Field(pattern="^(accept|reject|revoke)$")
    pharmacy: str = Field(default="", max_length=100)
    desk: str = Field(default="", max_length=100)


class Context(Strict):
    tenant: str = Field(min_length=1, max_length=100)


class Returned(Strict):
    confirmed: bool


def routes(user):
    router = APIRouter(prefix="/api/partners")

    def session_owner(c, request):
        row = c.execute(
            """select s.* from sessions x join staff s on s.login=x.login
               where x.token=%s and x.expires>now() and s.enabled""",
            (digest(request.cookies.get(os.getenv("SESSION_COOKIE", "ml"), "")),),
        ).fetchone()
        require(
            row and (row["role"] == "platform" or permitted(c, row["tenant"])),
            401,
            "Sign in required.",
        )
        return row

    @router.get("/contexts")
    def contexts(request: Request):
        with connect() as c:
            owner = session_owner(c, request)
            rows = c.execute(
                "select tenant from care_memberships where login=%s and role=%s and active order by tenant",
                (owner["login"], owner["role"]),
            ).fetchall()
            return dict(home=owner["tenant"], items=rows)

    @router.post("/context")
    def context(body: Context, request: Request):
        with connect() as c:
            owner = session_owner(c, request)
            require(
                c.execute(
                    "select 1 from care_memberships where login=%s and role=%s and tenant=%s and active for share",
                    (owner["login"], owner["role"], body.tenant),
                ).fetchone(),
                403,
                "This workspace is not assigned.",
            )
            require(owner["role"] == "platform" or permitted(c, body.tenant))
            c.execute(
                "update sessions set context_tenant=%s where token=%s",
                (
                    body.tenant,
                    digest(request.cookies.get(os.getenv("SESSION_COOKIE", "ml"), "")),
                ),
            )
            return True

    @router.get("/directory")
    def directory(u=Depends(user), q: str = ""):
        with connect() as c:
            verify_admin(c, u)
            require(len(q) <= 100, 422)
            return c.execute(
                """select name,service_location from organisations where state='approved' and kind='pharmacy'
                   and strpos(lower(name),lower(%s))>0 order by name limit 50""",
                (q,),
            ).fetchall()

    @router.get("")
    def requests(u=Depends(user)):
        with connect() as c:
            verify_admin(c, u)
            return c.execute(
                """select * from partnership_requests where clinic=%s or partner=%s
                   order by id desc limit 100""",
                (u["tenant"], u["tenant"]),
            ).fetchall()

    @router.post("")
    def request(body: PartnerRequest, u=Depends(user)):
        with connect() as c:
            verify_admin(c, u)
            require(
                c.execute(
                    "select 1 from organisations where name=%s and kind in ('clinic','hospital') and state='approved' for share",
                    (u["tenant"],),
                ).fetchone(),
                403,
                "Only an approved clinic or hospital can request a pharmacy.",
            )
            require(
                c.execute(
                    "select 1 from organisations where name=%s and kind='pharmacy' and state='approved' for share",
                    (body.partner,),
                ).fetchone(),
                404,
                "Choose an operationally approved pharmacy.",
            )
            row = c.execute(
                """insert into partnership_requests(clinic,partner,requested_by) values(%s,%s,%s)
                   on conflict(clinic,partner) where state='pending' do update set partner=excluded.partner
                   returning id""",
                (u["tenant"], body.partner, u["login"]),
            ).fetchone()
            audit(c, u["tenant"], u["login"], "partnership requested", row["id"])
            import finance

            if finance.enabled():
                for owner in c.execute(
                    "select login from staff where tenant=%s and role='org_admin' and enabled",
                    (body.partner,),
                ).fetchall():
                    finance.notify(
                        c,
                        "staff:" + owner["login"],
                        "partnership:" + str(row["id"]),
                        "A clinic requested a pharmacy partnership",
                    )
            return row

    @router.post("/{identifier}")
    def decide(identifier: int, body: Decision, u=Depends(user)):
        with connect() as c:
            verify_admin(c, u)
            row = c.execute(
                "select * from partnership_requests where id=%s and (clinic=%s or partner=%s) for update",
                (identifier, u["tenant"], u["tenant"]),
            ).fetchone()
            require(row, 404)
            if body.action == "accept":
                require(row["partner"] == u["tenant"] and row["state"] == "pending")
                require(permitted(c, row["clinic"]) and permitted(c, row["partner"]))
                for login, role in ((body.pharmacy, "pharmacy"), (body.desk, "ops")):
                    require(
                        c.execute(
                            "select 1 from staff where login=%s and tenant=%s and role=%s and enabled and not offboarded for share",
                            (login, u["tenant"], role),
                        ).fetchone(),
                        404,
                        "Select active staff from your pharmacy.",
                    )
                    c.execute(
                        """insert into care_memberships(tenant,login,role,granted_by) values(%s,%s,%s,%s)
                           on conflict(tenant,login,role) do update set active=true,granted_by=excluded.granted_by""",
                        (row["clinic"], login, role, u["login"]),
                    )
                require(
                    not c.execute(
                        "select 1 from partnership_requests where clinic=%s and pharmacy=%s and desk=%s and state='active'",
                        (row["clinic"], body.pharmacy, body.desk),
                    ).fetchone(),
                    409,
                    "This team is already connected.",
                )
                c.execute(
                    """insert into delivery_partners(tenant,pharmacy,desk,active) values(%s,%s,%s,true)
                       on conflict(tenant,pharmacy,desk) do update set active=true""",
                    (row["clinic"], body.pharmacy, body.desk),
                )
                c.execute(
                    """insert into partnerships values(%s,%s,%s,%s,%s,now())
                       on conflict(tenant,pharmacy,desk) do update set partner=excluded.partner,approved_by=excluded.approved_by,changed=now()""",
                    (row["clinic"], body.pharmacy, body.desk, row["partner"], u["login"]),
                )
                c.execute(
                    "update partnership_requests set state='active',pharmacy=%s,desk=%s,decided_by=%s where id=%s",
                    (body.pharmacy, body.desk, u["login"], identifier),
                )
            elif body.action == "reject":
                require(row["partner"] == u["tenant"] and row["state"] == "pending")
                c.execute(
                    "update partnership_requests set state='rejected',decided_by=%s where id=%s",
                    (u["login"], identifier),
                )
            else:
                require(row["state"] == "active", 409, "This partnership is not active.")
                freeze(c, row["clinic"], row["pharmacy"], row["desk"])
                c.execute(
                    "update delivery_partners set active=false where (tenant,pharmacy,desk)=(%s,%s,%s)",
                    (row["clinic"], row["pharmacy"], row["desk"]),
                )
                c.execute(
                    "update partnership_requests set state='revoked',decided_by=%s where id=%s",
                    (u["login"], identifier),
                )
                for login in (row["pharmacy"], row["desk"]):
                    c.execute(
                        """update care_memberships m set active=false from staff s
                           where m.login=s.login and m.login=%s and m.tenant=%s and m.tenant<>s.tenant
                           and not exists(select 1 from delivery_partners d where d.tenant=m.tenant
                             and d.active and (d.pharmacy=m.login or d.desk=m.login))""",
                        (login, row["clinic"]),
                    )
                    c.execute(
                        "delete from sessions where login=%s and context_tenant=%s",
                        (login, row["clinic"]),
                    )
            audit(c, row["clinic"], u["login"], "partnership " + body.action, identifier)
            return True

    @router.get("/returns")
    def returns(u=Depends(user)):
        require(u["role"] == "pharmacy")
        with connect() as c:
            return c.execute(
                """select o.id,o.quantity-o.delivered outstanding,o.next_step,i.sku,p.tenant
                   from orders o join items i on i.id=o.item join patients p on p.id=i.patient
                   join assignments a on a.patient=p.id and a.role='pharmacy'
                   where a.login=%s and o.status='On hold' order by o.id limit 100""",
                (u["login"],),
            ).fetchall()

    @router.post("/returns/{order}")
    def receive_return(order: int, body: Returned, u=Depends(user)):
        from service import quarantine

        require(u["role"] == "pharmacy" and body.confirmed)
        with connect() as c:
            row = c.execute(
                """select p.tenant from orders o join items i on i.id=o.item join patients p on p.id=i.patient
                   join assignments a on a.patient=p.id and a.role='pharmacy'
                   where a.login=%s and o.id=%s and o.status='On hold'""",
                (u["login"], order),
            ).fetchone()
            require(row, 404)
            quarantine(c, dict(u, tenant=row["tenant"]), order)
            return True

    return router
