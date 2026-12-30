"""Persistent virtual money. Paired transfers conserve value in every transaction."""

import os
from datetime import date
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends
from pydantic import Field

from db import connect
from governance import Strict, audit, require, verify_admin


def enabled():
    return os.getenv("VIRTUAL_FINANCE", "0") == "1"


def account(c, identifier, kind, owner):
    c.execute(
        "insert into virtual_accounts(id,kind,owner) values(%s,%s,%s) on conflict do nothing",
        (identifier, kind, str(owner)),
    )
    return identifier


def pharmacy_account(c, home):
    return account(c, "pharmacy_org:" + home, "pharmacy", home)


def system_accounts(c):
    account(c, "system:escrow", "escrow", "system")
    account(c, "system:issuance", "issuance", "system")
    account(c, "system:platform", "platform", "system")


def notify(c, recipient, key, title, order=None, transfer=None):
    c.execute(
        """insert into app_notifications(recipient,event_key,title,order_id,transfer_id)
           values(%s,%s,%s,%s,%s) on conflict do nothing""",
        (recipient, key, title, order, transfer),
    )


def notification_recipient(u):
    if u["role"] == "patient":
        return "patient:" + str(u["patient"])
    if u["role"] == "pharmacy":
        return "pharmacy_org:" + (u.get("home_tenant") or u["tenant"])
    if u["role"] == "ops":
        return "delivery:" + u["login"]
    if u["role"] == "platform":
        return "system:platform"
    return "staff:" + u["login"]


def transfer(c, key, source, destination, amount, kind, actor, order=None, reversal=None):
    require(type(amount) is int and amount > 0, 422, "Enter a positive amount in paise.")
    # Every caller acquires the order/patient lock before these stable account locks.
    locked = c.execute(
        "select * from virtual_accounts where id=any(%s) order by id for update",
        ([source, destination],),
    ).fetchall()
    require(len(locked) == 2, 409, "Financial accounts are unavailable.")
    prior = c.execute("select * from virtual_transfers where idempotency=%s", (key,)).fetchone()
    if prior:
        require(
            (
                prior["source"],
                prior["destination"],
                prior["amount_paise"],
                prior["kind"],
                prior["order_id"],
            )
            == (source, destination, amount, kind, order),
            409,
            "This payment reference already records a different operation.",
        )
        return prior["id"]
    debit = next(row for row in locked if row["id"] == source)
    require(
        debit["kind"] == "issuance" or debit["balance_paise"] >= amount,
        409,
        "Insufficient virtual balance.",
    )
    identifier = uuid4()
    c.execute(
        "update virtual_accounts set balance_paise=balance_paise-%s where id=%s", (amount, source)
    )
    c.execute(
        "update virtual_accounts set balance_paise=balance_paise+%s where id=%s",
        (amount, destination),
    )
    c.execute(
        """insert into virtual_transfers
           (id,idempotency,source,destination,amount_paise,kind,order_id,actor,reversal_of)
           values(%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
        (identifier, key, source, destination, amount, kind, order, actor, reversal),
    )
    notify(c, source, key, "Virtual debit recorded", order, identifier)
    notify(
        c,
        destination,
        key,
        "Virtual refund credited" if kind == "refund" else "Virtual credit recorded",
        order,
        identifier,
    )
    if kind in ("payment", "refund"):
        import notices

        patient = source if kind == "payment" else destination
        if patient.startswith("patient:"):
            patient_id = int(patient.split(":")[1])
            notices.queue(c, patient_id, kind)
            if kind == "payment":
                notify(c, patient, "paid:" + str(order), "Virtual payment confirmed", order, identifier)
    return identifier


def rules(c, tenant):
    row = c.execute("select * from finance_rules where tenant=%s", (tenant,)).fetchone()
    return row or dict(
        delivery_paise=0, platform_paise=0, funding_limit_paise=0, opening_paise=0, revision=0
    )


def patient_account(c, patient):
    system_accounts(c)
    identifier = "patient:" + str(patient)
    created = c.execute(
        "insert into virtual_accounts(id,kind,owner) values(%s,'patient',%s) on conflict do nothing returning id",
        (identifier, str(patient)),
    ).fetchone()
    if created:
        owner = c.execute("select tenant from patients where id=%s", (patient,)).fetchone()
        policy = rules(c, owner["tenant"])
        if policy["opening_paise"]:
            transfer(
                c,
                "opening:" + str(patient),
                "system:issuance",
                identifier,
                policy["opening_paise"],
                "opening",
                "configured-policy",
            )
    return identifier


def snapshot(c, order, patient, tenant):
    if not enabled():
        return
    team = c.execute(
        "select * from delivery_scope where patient=%s and tenant=%s", (patient, tenant)
    ).fetchone()
    require(team, 409, "An approved delivery team is required.")
    price = rules(c, tenant)
    c.execute(
        """insert into financial_orders(order_id,patient,pharmacy,delivery,medicine_paise,delivery_paise,platform_paise,packs,pharmacy_home)
           select id,%s,%s,%s,amount*100,%s,%s,quantity,stock_tenant from orders where id=%s
           on conflict do nothing""",
        (
            patient,
            team["pharmacy"],
            team["desk"],
            price["delivery_paise"],
            price["platform_paise"],
            order,
        ),
    )
    patient_account(c, patient)


def financial_order(c, order):
    return c.execute(
        "select * from financial_orders where order_id=%s for update", (order,)
    ).fetchone()


def total(row):
    return row["medicine_paise"] + row["delivery_paise"] + row["platform_paise"]


def payable(c, order):
    # The caller holds the order lock. The worker may not have processed expiry yet.
    return (
        c.execute(
            """select 1 from orders o join items i on i.id=o.item
               join patients p on p.id=i.patient and p.version=i.version
               join documents d on d.patient=p.id and d.version=i.version
               where o.id=%s and p.consent='Active' and p.review='Verified'
               and d.expires>=current_date and (
                   (o.status='Reserved' and o.deadline>clock_timestamp())
                   or (o.status='In transit' and o.expiry>current_date))""",
            (order,),
        ).fetchone()
        is not None
    )


def pay(c, row, actor):
    if row["state"] in ("paid", "settled", "partial"):
        return
    require(row["state"] == "unpaid", 409, "This payment is closed.")
    wallet = patient_account(c, row["patient"])
    transfer(
        c,
        "payment:" + str(row["order_id"]),
        wallet,
        "system:escrow",
        total(row),
        "payment",
        actor,
        row["order_id"],
    )
    c.execute(
        "update financial_orders set state='paid',paid_paise=%s where order_id=%s",
        (total(row), row["order_id"]),
    )


def collect(c, order, delivered):
    row = financial_order(c, order["id"])
    if not row:
        return False
    if row["method"] == "cod" and row["state"] == "unpaid":
        pay(c, row, "delivery:" + row["delivery"])
        row = financial_order(c, order["id"])
    require(row["state"] == "paid", 409, "Confirm the virtual payment before handover.")
    medicine = row["medicine_paise"] * delivered // row["packs"]
    allocations = [
        (
            pharmacy_account(c, row["pharmacy_home"]),
            medicine,
            "medicine",
        ),
        (
            account(c, "delivery:" + row["delivery"], "delivery", row["delivery"]),
            row["delivery_paise"],
            "delivery",
        ),
        ("system:platform", row["platform_paise"], "platform"),
    ]
    settled = 0
    for destination, amount, kind in allocations:
        if amount:
            transfer(
                c,
                "settlement:" + kind + ":" + str(order["id"]),
                "system:escrow",
                destination,
                amount,
                "settlement",
                row["delivery"],
                order["id"],
            )
            settled += amount
    refund = row["paid_paise"] - settled
    if refund:
        original = c.execute(
            "select id from virtual_transfers where idempotency=%s",
            ("payment:" + str(order["id"]),),
        ).fetchone()["id"]
        transfer(
            c,
            "refund:" + str(order["id"]),
            "system:escrow",
            patient_account(c, row["patient"]),
            refund,
            "refund",
            row["delivery"],
            order["id"],
            original,
        )
    c.execute(
        """update financial_orders set state=%s,settled_paise=%s,refunded_paise=%s where order_id=%s""",
        ("partial" if refund else "settled", settled, refund, order["id"]),
    )
    c.execute(
        "update delivery_qr set state='applied' where order_id=%s and state in ('paid','pending')",
        (order["id"],),
    )
    # Legacy receipt/reconciliation totals continue to represent medicine handed over.
    c.execute(
        "insert into receipts(order_id,collected) values(%s,%s)", (order["id"], medicine // 100)
    )
    c.execute(
        """update payment_intents set provider='virtual',state='collected',collected=%s where order_id=%s""",
        (medicine, order["id"]),
    )
    return True


def cancel(c, order, actor="system"):
    row = financial_order(c, order)
    if not row or row["state"] in ("cancelled", "refunded", "settled", "partial"):
        return
    if row["state"] == "paid":
        original = c.execute(
            "select id from virtual_transfers where idempotency=%s", ("payment:" + str(order),)
        ).fetchone()["id"]
        transfer(
            c,
            "refund:" + str(order),
            "system:escrow",
            patient_account(c, row["patient"]),
            row["paid_paise"],
            "refund",
            actor,
            order,
            original,
        )
        c.execute(
            "update financial_orders set state='refunded',refunded_paise=paid_paise where order_id=%s",
            (order,),
        )
    else:
        c.execute("update financial_orders set state='cancelled' where order_id=%s", (order,))


class Funding(Strict):
    key: UUID
    patient: int = Field(strict=True, gt=0)
    amount_paise: int = Field(strict=True, gt=0, le=100000000)


class Policy(Strict):
    tenant: str = Field(min_length=1, max_length=100)
    delivery_paise: int = Field(strict=True, ge=0, le=10000000)
    platform_paise: int = Field(strict=True, ge=0, le=10000000)
    funding_limit_paise: int = Field(strict=True, ge=0, le=100000000)
    opening_paise: int = Field(strict=True, ge=0, le=100000000)
    revision: int = Field(strict=True, ge=0)


class ReadChoice(Strict):
    read: bool = Field(default=True, strict=True)


class Method(Strict):
    method: str = Field(pattern="^(online|qr|cod)$")


def routes(user):
    router = APIRouter(prefix="/api/finance")

    def owned_order(c, u, order):
        row = c.execute(
            """select f.*,o.status,p.consent from financial_orders f join orders o on o.id=f.order_id
               join patients p on p.id=f.patient where f.order_id=%s and p.tenant=%s
               and (%s='patient' and f.patient=%s or %s='pharmacy' and f.pharmacy=%s
                    or %s='ops' and f.delivery=%s or %s='clinic' and exists(
                      select 1 from assignments where patient=f.patient and login=%s))
               for update of o,f""",
            (
                order,
                u["tenant"],
                u["role"],
                u["patient"],
                u["role"],
                u["login"],
                u["role"],
                u["login"],
                u["role"],
                u["login"],
            ),
        ).fetchone()
        require(row, 404, "Order unavailable.")
        return row

    def identity(c, u):
        if u["role"] == "patient":
            return patient_account(c, u["patient"])
        if u["role"] == "pharmacy":
            return pharmacy_account(c, u.get("home_tenant") or u["tenant"])
        kind = {"pharmacy": "pharmacy", "ops": "delivery", "platform": "platform"}.get(u["role"])
        require(kind, 403, "No earnings account for this role.")
        system_accounts(c)
        return (
            "system:platform"
            if kind == "platform"
            else account(c, kind + ":" + u["login"], kind, u["login"])
        )

    @router.get("/reports")
    def reports(
        u=Depends(user), start: date | None = None, end: date | None = None, offset: int = 0
    ):
        require(enabled(), 404)
        require(
            0 <= offset <= 100000 and (not start or not end or start <= end),
            422,
            "Check report dates and page.",
        )
        with connect() as c:
            verify_admin(c, u, u["role"] == "platform")
            scope = """from financial_orders f join orders o on o.id=f.order_id
                     join patients p on p.id=f.patient join staff s on s.login=f.pharmacy
                     where (%s or p.tenant=%s or s.tenant=%s)
                     and (%s::date is null or o.created::date>=%s::date)
                     and (%s::date is null or o.created::date<=%s::date)"""
            params = (u["role"] == "platform", u["tenant"], u["tenant"], start, start, end, end)
            totals = c.execute(
                """select count(*) orders,coalesce(sum(f.paid_paise),0) paid_paise,
                   coalesce(sum(f.settled_paise),0) settled_paise,
                   coalesce(sum(f.refunded_paise),0) refunded_paise,
                   coalesce(sum(f.paid_paise-f.settled_paise-f.refunded_paise),0) pending_paise """
                + scope,
                params,
            ).fetchone()
            rows = c.execute(
                """select f.order_id,o.status,f.state,f.method,f.medicine_paise,f.delivery_paise,
                   f.platform_paise,f.paid_paise,f.settled_paise,f.refunded_paise,o.created """
                + scope
                + " order by o.id desc limit 50 offset %s",
                (*params, offset),
            ).fetchall()
            mismatch = c.execute(
                """select count(*) n from (select f.order_id,f.paid_paise,f.settled_paise,f.refunded_paise """
                + scope
                + """) scoped where paid_paise<>coalesce((select sum(amount_paise) from virtual_transfers
                   where order_id=scoped.order_id and kind='payment'),0)
                   or settled_paise<>coalesce((select sum(amount_paise) from virtual_transfers
                   where order_id=scoped.order_id and kind='settlement'),0)
                   or refunded_paise<>coalesce((select sum(amount_paise) from virtual_transfers
                   where order_id=scoped.order_id and kind='refund'),0)""",
                params,
            ).fetchone()["n"]
            return dict(
                totals={key: int(value) for key, value in totals.items()},
                orders=rows,
                discrepancies=mismatch,
                virtual=True,
            )

    @router.get("/wallet")
    def wallet(u=Depends(user), offset: int = 0):
        require(enabled(), 404)
        with connect() as c:
            require(0 <= offset <= 100000, 422, "Invalid page.")
            owner = identity(c, u)
            balance = c.execute(
                "select balance_paise from virtual_accounts where id=%s", (owner,)
            ).fetchone()
            history = c.execute(
                """select id,kind,amount_paise,order_id,created,source=%s as debit
                   from virtual_transfers where source=%s or destination=%s
                   order by created desc,id limit 100 offset %s""",
                (owner, owner, owner, offset),
            ).fetchall()
            return dict(balance_paise=balance["balance_paise"], history=history, virtual=True)

    @router.get("/policy")
    def policy(u=Depends(user), tenant: str = ""):
        require(enabled(), 404)
        with connect() as c:
            verify_admin(c, u, u["role"] == "platform")
            target = tenant or u["tenant"]
            require(u["role"] == "platform" or target == u["tenant"])
            return rules(c, target)

    @router.post("/policy")
    def configure(body: Policy, u=Depends(user)):
        require(enabled(), 404)
        with connect() as c:
            verify_admin(c, u, u["role"] == "platform")
            require(u["role"] == "platform" or body.tenant == u["tenant"])
            require(
                body.opening_paise <= body.funding_limit_paise,
                422,
                "Opening funds exceed the funding limit.",
            )
            c.execute("select pg_advisory_xact_lock(hashtextextended(%s,5))", (body.tenant,))
            current = rules(c, body.tenant)
            require(current["revision"] == body.revision, 409, "Fee policy changed. Refresh.")
            c.execute(
                """insert into finance_rules values(%s,%s,%s,%s,%s,1,%s)
                   on conflict(tenant) do update set delivery_paise=excluded.delivery_paise,
                   platform_paise=excluded.platform_paise,funding_limit_paise=excluded.funding_limit_paise,
                   opening_paise=excluded.opening_paise,revision=finance_rules.revision+1,changed_by=excluded.changed_by""",
                (
                    body.tenant,
                    body.delivery_paise,
                    body.platform_paise,
                    body.funding_limit_paise,
                    body.opening_paise,
                    u["login"],
                ),
            )
            audit(c, body.tenant, u["login"], "virtual finance policy updated", body.revision)
            return True

    @router.post("/fund")
    def fund(body: Funding, u=Depends(user)):
        require(enabled(), 404)
        with connect() as c:
            verify_admin(c, u, u["role"] == "platform")
            patient = c.execute(
                "select tenant from patients where id=%s for update", (body.patient,)
            ).fetchone()
            require(patient and (u["role"] == "platform" or patient["tenant"] == u["tenant"]), 404)
            wallet = patient_account(c, body.patient)
            limit = rules(c, patient["tenant"])["funding_limit_paise"]
            prior = c.execute(
                "select 1 from virtual_transfers where idempotency=%s", ("fund:" + str(body.key),)
            ).fetchone()
            issued = c.execute(
                "select coalesce(sum(amount_paise),0) n from virtual_transfers where destination=%s and kind in ('funding','opening')",
                (wallet,),
            ).fetchone()["n"]
            require(
                prior or issued + body.amount_paise <= limit,
                409,
                "Configured virtual funding limit exceeded.",
            )
            transfer(
                c,
                "fund:" + str(body.key),
                "system:issuance",
                wallet,
                body.amount_paise,
                "funding",
                u["login"],
            )
            return True

    @router.get("/orders/{order}")
    def details(order: int, u=Depends(user)):
        require(enabled(), 404)
        with connect() as c:
            row = owned_order(c, u, order)
            return dict(row, total_paise=total(row), virtual=True)

    @router.post("/orders/{order}/method")
    def method(order: int, body: Method, u=Depends(user)):
        require(enabled() and u["role"] == "patient")
        with connect() as c:
            row = owned_order(c, u, order)
            require(
                row["state"] == "unpaid" and row["status"] == "Reserved" and payable(c, order),
                409,
                "Payment selection is already closed.",
            )
            c.execute(
                "update financial_orders set method=%s where order_id=%s", (body.method, order)
            )
            return True

    @router.post("/orders/{order}/pay")
    def pay_order(order: int, u=Depends(user)):
        require(enabled() and u["role"] == "patient")
        with connect() as c:
            row = owned_order(c, u, order)
            require(
                row["status"] in ("Reserved", "Packed", "In transit", "Delivered", "On hold"),
                409,
                "This order is closed.",
            )
            require(row["method"] == "online", 409, "This order uses virtual cash on delivery.")
            if row["state"] == "unpaid":
                require(payable(c, order), 409, "This order is no longer payable.")
            pay(c, row, u["login"])
            return dict(state=financial_order(c, order)["state"])

    @router.post("/orders/{order}/qr")
    def qr(order: int, u=Depends(user)):
        require(enabled() and u["role"] == "ops")
        with connect() as c:
            row = owned_order(c, u, order)
            require(
                row["status"] == "In transit"
                and row["state"] == "unpaid"
                and row["method"] == "qr"
                and payable(c, order),
                409,
                "Select internal QR payment before packing.",
            )
            quote = c.execute(
                "select *,expires>clock_timestamp() fresh from delivery_qr where order_id=%s and state='pending'",
                (order,),
            ).fetchone()
            if not quote or not quote["fresh"]:
                c.execute(
                    "update delivery_qr set state='closed' where order_id=%s and state='pending'",
                    (order,),
                )
                quote = c.execute(
                    """insert into delivery_qr values(%s,%s,%s,%s,%s,clock_timestamp()+interval '5 minutes','pending')
                       returning *,true fresh""",
                    (uuid4(), order, row["pharmacy"], row["packs"], total(row)),
                ).fetchone()
            return dict(
                token=quote["token"], amount_paise=quote["amount_paise"], packs=quote["packs"]
            )

    def quote_order(c, token):
        row = c.execute(
            """select f.*,o.status,p.consent,q.expires>clock_timestamp() fresh,q.state quote_state
               from financial_orders f join delivery_qr q on q.order_id=f.order_id
               join orders o on o.id=f.order_id join patients p on p.id=f.patient
               where q.token=%s for update of o,f""",
            (token,),
        ).fetchone()
        require(row, 404, "Checkout unavailable.")
        if row["state"] == "unpaid" and not payable(c, row["order_id"]):
            row["fresh"] = False
        return row

    @router.get("/checkout/{token}")
    def checkout(token: UUID):
        require(enabled(), 404)
        with connect() as c:
            row = quote_order(c, token)
            state = row["state"]
            if state == "unpaid" and (not row["fresh"] or row["quote_state"] != "pending"):
                state = "expired"
            return dict(state=state, amount_paise=total(row), packs=row["packs"])

    @router.post("/checkout/{token}")
    def checkout_pay(token: UUID, u=Depends(user)):
        require(enabled() and u["role"] == "patient")
        with connect() as c:
            row = quote_order(c, token)
            require(row["patient"] == u["patient"], 404, "Checkout unavailable.")
            require(row["method"] == "qr", 409, "This order does not use QR checkout.")
            if row["state"] == "unpaid":
                require(
                    row["fresh"]
                    and row["quote_state"] == "pending"
                    and row["status"] == "In transit"
                    and row["consent"] == "Active",
                    409,
                    "This checkout is closed.",
                )
            pay(c, row, u["login"])
            return {"state": financial_order(c, row["order_id"])["state"]}

    @router.get("/notifications")
    def notifications(
        u=Depends(user), before: int = 9223372036854775807, unread_only: bool = False
    ):
        require(0 < before <= 9223372036854775807, 422, "Invalid notification page.")
        with connect() as c:
            owner = notification_recipient(u)
            rows = c.execute(
                """select id,title,order_id,transfer_id,created,read_at from app_notifications
                   where recipient=%s and id<%s and (not %s or read_at is null)
                   order by id desc limit 50""",
                (owner, before, unread_only),
            ).fetchall()
            unread = c.execute(
                "select count(*) n from app_notifications where recipient=%s and read_at is null",
                (owner,),
            ).fetchone()["n"]
            return dict(items=rows, unread=unread)

    @router.post("/notifications/{identifier}/read")
    def read(identifier: int, body: ReadChoice, u=Depends(user)):
        with connect() as c:
            require(
                c.execute(
                    """update app_notifications set read_at=case when %s then coalesce(read_at,now()) else null end
                   where id=%s and recipient=%s returning id""",
                    (body.read, identifier, notification_recipient(u)),
                ).fetchone(),
                404,
            )
            return True

    return router
