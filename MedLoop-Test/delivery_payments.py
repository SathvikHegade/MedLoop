"""Local QR checkout and pharmacy settlement rehearsal."""

from uuid import UUID, uuid4

from fastapi import APIRouter, Depends
from pydantic import Field

import finance
from db import connect
from delivery_contacts import Strict, require
from fulfilment import payment
from settings import training


class Quote(Strict):
    packs: int = Field(strict=True, ge=1, le=2)


class Distribution(Strict):
    courier_paise: int = Field(strict=True, ge=0, le=2**31)
    platform_paise: int = Field(strict=True, ge=0, le=2**31)


def active(c, order_id):
    return c.execute(
        """select *,expires>clock_timestamp() as fresh from delivery_qr
           where order_id=%s and state in ('pending','paid','applied')""",
        (order_id,),
    ).fetchone()


def public(row):
    state = row["state"]
    if state == "pending" and not row["fresh"]:
        state = "expired"
    return dict(state=state, amount_paise=row["amount_paise"], packs=row["packs"])


def collect(c, order, delivered):
    """Record the amount once, after the handover matches the confirmed payment."""
    if finance.collect(c, order, delivered):
        return
    quote = active(c, order["id"]) if training() else None
    if not quote or (quote["state"] == "pending" and not quote["fresh"]):
        payment.collect(c, order, delivered)
        return
    require(quote["state"] == "paid", "QR payment is still pending.", 409)
    require(quote["packs"] == delivered, "Handover must match the paid pack count.", 409)
    amount = quote["amount_paise"]
    require(
        c.execute(
            """update payment_intents set provider='training_upi',state='collected',collected=%s
               where order_id=%s and provider='cod' and state='pending' returning order_id""",
            (amount, order["id"]),
        ).fetchone(),
        "Payment already recorded.",
        409,
    )
    c.execute(
        """insert into payment_events(provider,event_id,order_id,kind,amount_paise)
           values('training_upi',%s,%s,'collected',%s)""",
        (str(quote["token"]), order["id"], amount),
    )
    c.execute(
        "insert into receipts(order_id,collected) values(%s,%s)", (order["id"], amount // 100)
    )
    c.execute("update delivery_qr set state='applied' where token=%s", (quote["token"],))


def routes(user):
    router = APIRouter(prefix="/api/delivery-payment")

    def dispatch_order(c, u, ref):
        require(training() and not finance.enabled(), "Unavailable")
        require(u["role"] == "ops", "Access denied", 403)
        row = c.execute(
            """select o.*,ds.pharmacy,p.consent from orders o
               join parcels z on z.order_id=o.id and z.parent is null
               join delivery_scope ds on ds.tenant=z.tenant and ds.patient=z.patient
               join patients p on p.id=z.patient
               where z.ref=%s and z.tenant=%s and ds.desk=%s for update of o""",
            (ref, u["tenant"], u["login"]),
        ).fetchone()
        require(row)
        return row

    @router.get("/order/{ref}")
    def current(ref: str, u=Depends(user)):
        with connect() as c:
            order = dispatch_order(c, u, ref)
            row = active(c, order["id"])
            return dict(public(row), token=row["token"]) if row else None

    @router.post("/order/{ref}")
    def create(ref: str, body: Quote, u=Depends(user)):
        with connect() as c:
            order = dispatch_order(c, u, ref)
            require(
                order["status"] == "In transit" and order["consent"] == "Active",
                "Parcel must be in transit.",
                409,
            )
            require(body.packs <= order["quantity"], "Invalid pack count.", 422)
            row = active(c, order["id"])
            if row and row["state"] == "paid":
                require(
                    row["packs"] == body.packs, "Payment already confirmed for this parcel.", 409
                )
                return dict(public(row), token=row["token"])
            if row and row["fresh"] and row["packs"] == body.packs:
                return dict(public(row), token=row["token"])
            c.execute(
                "update delivery_qr set state='closed' where order_id=%s and state='pending'",
                (order["id"],),
            )
            amount = order["amount"] * 100 // order["quantity"] * body.packs
            row = c.execute(
                """insert into delivery_qr
                   values(%s,%s,%s,%s,%s,clock_timestamp()+interval '5 minutes','pending')
                   returning *,true as fresh""",
                (uuid4(), order["id"], order["pharmacy"], body.packs, amount),
            ).fetchone()
            return dict(public(row), token=row["token"])

    def checkout(c, token, confirm=False):
        require(training() and not finance.enabled(), "Unavailable")
        order = c.execute(
            """select o.id,o.status,p.consent,o.expiry>current_date as usable from orders o
               join delivery_qr q on q.order_id=o.id
               join items i on i.id=o.item join patients p on p.id=i.patient
               where q.token=%s for update of o""",
            (token,),
        ).fetchone()
        require(order, "Payment link unavailable.")
        row = c.execute(
            "select *,expires>clock_timestamp() as fresh from delivery_qr where token=%s", (token,)
        ).fetchone()
        if confirm and row["state"] not in ("paid", "applied"):
            require(
                row["state"] == "pending"
                and row["fresh"]
                and order["status"] == "In transit"
                and order["consent"] == "Active"
                and order["usable"],
                "This payment link is no longer available.",
                409,
            )
            c.execute("update delivery_qr set state='paid' where token=%s", (token,))
            row["state"] = "paid"
        return public(row)

    @router.get("/checkout/{token}")
    def payer_view(token: UUID):
        with connect() as c:
            return checkout(c, token)

    @router.post("/checkout/{token}")
    def simulate_payment(token: UUID):
        with connect() as c:
            return checkout(c, token, confirm=True)

    def pharmacy(u):
        require(training() and not finance.enabled(), "Unavailable")
        require(u["role"] == "pharmacy", "Access denied", 403)

    @router.get("/settlements")
    def settlements(u=Depends(user)):
        pharmacy(u)
        with connect() as c:
            return c.execute(
                """select q.order_id,q.amount_paise,s.courier_paise,s.platform_paise,s.created
                   from delivery_qr q left join delivery_settlements s using(order_id)
                   where q.pharmacy=%s and q.state='applied' order by q.order_id desc limit 100""",
                (u["login"],),
            ).fetchall()

    @router.post("/settlements/{order_id}")
    def distribute(order_id: int, body: Distribution, u=Depends(user)):
        pharmacy(u)
        with connect() as c:
            row = c.execute(
                """select * from delivery_qr where order_id=%s and pharmacy=%s
                   and state='applied' for update""",
                (order_id, u["login"]),
            ).fetchone()
            require(row)
            require(
                body.courier_paise + body.platform_paise <= row["amount_paise"],
                "Payouts exceed the amount collected.",
                422,
            )
            c.execute(
                """insert into delivery_settlements
                   (order_id,pharmacy,collected_paise,courier_paise,platform_paise)
                   values(%s,%s,%s,%s,%s) on conflict do nothing""",
                (
                    order_id,
                    u["login"],
                    row["amount_paise"],
                    body.courier_paise,
                    body.platform_paise,
                ),
            )
            saved = c.execute(
                "select * from delivery_settlements where order_id=%s", (order_id,)
            ).fetchone()
            require(
                saved["courier_paise"] == body.courier_paise
                and saved["platform_paise"] == body.platform_paise,
                "A different distribution is already recorded.",
                409,
            )
            return True

    return router
