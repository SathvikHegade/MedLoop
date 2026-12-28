"""Serialise aggregate stock before lot selection. Keep all quantities in whole packs."""

from datetime import date
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends
from pydantic import Field

from db import connect, digest
from governance import Strict, audit, require
from settings import training


class StockEntry(Strict):
    key: UUID
    sku: str = Field(pattern=r"^ML-\d{3}$")
    batch: str = Field(min_length=1, max_length=48, pattern=r"^[A-Za-z0-9./_-]+$")
    expiry: date
    delta: int = Field(ge=-100000, le=100000)
    minimum: int = Field(ge=0, le=10000)
    reason: Literal["opening", "receipt", "damage", "expiry", "count"]


class Carrier(Strict):
    carrier: str = Field(min_length=2, max_length=48, pattern=r"^[A-Za-z0-9 _-]+$")
    shipment: str = Field(min_length=3, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")


class Assistance(Strict):
    key: UUID
    evidence: Literal["in_person", "verified_call"]
    op: Literal["consent", "decline", "confirm", "withdraw", "messaging", "skip", "decline_item"]
    version: int
    messaging: bool = False
    item: int = 0
    cycle: int = 0
    confirmed: Literal[True]


def adjust(c, u, b):
    k = (u["tenant"], b.sku)
    head = c.execute(
        "select qty,current_date as today from stock where tenant=%s and sku=%s for update", k
    ).fetchone()
    require(head, 404, "Unknown stock code")
    fingerprint = digest(b.model_dump_json())
    prior = c.execute("select actor,fingerprint from lot_journal where id=%s", (b.key,)).fetchone()
    if prior:
        require(prior["actor"] == u["login"] and prior["fingerprint"] == fingerprint, 409)
        return
    require(
        b.delta
        and (b.reason == "count" or ((b.reason in ("receipt", "opening")) == (b.delta > 0))),
        422,
        "Check the quantity and reason.",
    )
    require(
        (b.reason == "opening" or b.expiry > head["today"])
        if b.delta > 0
        else b.reason != "expiry" or b.expiry <= head["today"],
        422,
        "Check the expiry date.",
    )
    assigned = c.execute(
        "select sum(available) units from stock_lots where tenant=%s and sku=%s", k
    ).fetchone()["units"]
    gap = head["qty"] - (assigned or 0)
    opening = b.reason == "opening"
    require(
        (gap == b.delta if opening else gap == 0),
        409,
        "Record the exact unbatched balance as an opening lot first.",
    )
    if assigned is None or opening:
        require(
            not c.execute(
                """select 1 from orders o join items i on i.id=o.item join patients p on p.id=i.patient
         where p.tenant=%s and i.sku=%s and o.status='Reserved'
         and not exists (select 1 from lot_reservations r where r.order_id=o.id and not r.released)""",
                k,
            ).fetchone(),
            409,
            "Reconcile open reservations before switching to lots.",
        )
    c.execute(
        "insert into stock_lots values(%s,%s,%s,%s,0) on conflict do nothing",
        (*k, b.batch, b.expiry),
    )
    require(
        c.execute(
            """update stock_lots set available=available+%s where tenant=%s and sku=%s and batch=%s
       and expiry=%s and available+%s>=0 returning available""",
            (b.delta, *k, b.batch, b.expiry, b.delta),
        ).fetchone(),
        409,
        "Check the batch, expiry and available units.",
    )
    require(
        c.execute(
            """insert into lot_journal(id,tenant,sku,batch,delta,actor,reason,fingerprint) values(%s,%s,%s,%s,%s,%s,%s,%s) on conflict do nothing returning id""",
            (b.key, *k, b.batch, b.delta, u["login"], b.reason, fingerprint),
        ).fetchone(),
        409,
    )
    if not opening:
        c.execute("update stock set qty=qty+%s where tenant=%s and sku=%s", (b.delta, *k))
    c.execute(
        "insert into stock_thresholds values(%s,%s,%s) on conflict(tenant,sku) do update set minimum=excluded.minimum",
        (*k, b.minimum),
    )


def check_balance(c, tenant, sku):
    # The caller has locked and updated the aggregate in this transaction.
    require(
        c.execute(
            """select 1 from stock s where tenant=%s and sku=%s and qty=coalesce(
            (select sum(available) from stock_lots l where (l.tenant,l.sku)=(s.tenant,s.sku)),qty)""",
            (tenant, sku),
        ).fetchone(),
        409,
        "Reconcile the opening lot before changing stock.",
    )


def reserve(c, t, sku, n, order):
    lot = c.execute(
        """select batch from stock_lots where tenant=%s and sku=%s and expiry>current_date and available>=%s
       order by expiry,batch limit 1 for update""",
        (t, sku, n),
    ).fetchone()
    if not lot:
        require(
            training()
            and not c.execute(
                "select 1 from stock_lots where tenant=%s and sku=%s", (t, sku)
            ).fetchone(),
            409,
            "No single unexpired batch covers this reservation.",
        )
        return
    c.execute(
        "update stock_lots set available=available-%s where tenant=%s and sku=%s and batch=%s",
        (n, t, sku, lot["batch"]),
    )
    c.execute(
        "insert into lot_reservations(order_id,tenant,sku,batch,units) values(%s,%s,%s,%s,%s)",
        (order, t, sku, lot["batch"], n),
    )
    check_balance(c, t, sku)


def release(c, order, tenant, sku):
    c.execute(
        """with returned as (update lot_reservations set released=true where order_id=%s and not released returning *)
        update stock_lots l set available=available+r.units from returned r where (l.tenant,l.sku,l.batch)=(r.tenant,r.sku,r.batch)""",
        (order,),
    )
    # Returning a hold preserves any legacy gap. Never block consent withdrawal on it.
    c.execute(
        "update payment_intents set state='cancelled' where order_id=%s and state='pending'",
        (order,),
    )


def verify(c, order, batch, expiry):
    r = c.execute(
        """select batch,expiry from lot_reservations join stock_lots using(tenant,sku,batch)
        where order_id=%s and not released""",
        (order,),
    ).fetchone()
    require(
        (not r and training()) or (r and r["batch"] == batch and r["expiry"] == expiry),
        409,
        "Use the reserved batch and expiry.",
    )


def routes(user):
    router = APIRouter(prefix="/api/control")

    @router.post("/assisted/{patient}")
    def assist(patient: int, b: Assistance, u=Depends(user)):
        from service import Action, change, lock

        require(u["role"] == "clinic")
        with connect() as c:
            lock(c, u, patient)
            fingerprint = digest(b.model_dump_json())
            created = c.execute(
                """insert into phone_actions(id,tenant,patient,actor,action,evidence,fingerprint)
              values(%s,%s,%s,%s,%s,%s,%s) on conflict do nothing returning id""",
                (b.key, u["tenant"], patient, u["login"], b.op, b.evidence, fingerprint),
            ).fetchone()
            if not created:
                require(
                    c.execute(
                        "select 1 from phone_actions where id=%s and actor=%s and patient=%s and fingerprint=%s",
                        (b.key, u["login"], patient, fingerprint),
                    ).fetchone(),
                    409,
                )
                return True
            if b.evidence == "verified_call":
                require(
                    c.execute(
                        """select 1 from delivery_contacts where patient=%s and tenant=%s
                and (sms_at is not null or whatsapp_at is not null) for share""",
                        (patient, u["tenant"]),
                    ).fetchone(),
                    409,
                    "Verify the current phone first.",
                )
            change(
                c,
                dict(tenant=u["tenant"], role="patient", login=u["login"], patient=patient),
                patient,
                Action(
                    op=b.op, version=b.version, item=b.item, cycle=b.cycle, messaging=b.messaging
                ),
                assisted_evidence=b.evidence,
            )
            audit(c, u["tenant"], u["login"], "assisted " + b.op, b.key)
            return True

    @router.post("/shipment/{ref}")
    def assign(ref: str, b: Carrier, u=Depends(user)):
        require(u["role"] == "ops")
        with connect() as c:
            require(
                c.execute(
                    """select 1 from parcels z join delivery_scope ds using(tenant,patient)
              join orders o on z.order_id=o.id join patients p on p.id=z.patient where z.ref=%s and ds.tenant=%s and ds.desk=%s
              and z.parent is null and o.status='Packed' and p.consent='Active' for update of o,z""",
                    (ref, u["tenant"], u["login"]),
                ).fetchone(),
                404,
            )
            require(
                c.execute(
                    """insert into shipment_assignments(ref,carrier,external_ref,assigned_by)
               values(%s,%s,%s,%s) on conflict do nothing returning ref""",
                    (ref, b.carrier, b.shipment, u["login"]),
                ).fetchone(),
                409,
                "Shipment already assigned.",
            )
            audit(c, u["tenant"], u["login"], "shipment assigned", ref)
            return True

    @router.get("/inventory")
    def inventory(u=Depends(user)):
        require(u["role"] == "pharmacy")
        with connect() as c:
            return c.execute(
                """select s.sku,s.qty,s.price,coalesce(t.minimum,0) as minimum,
            coalesce(sum(l.available) filter(where l.expiry>current_date),case when count(l.batch)=0 then s.qty else 0 end)::int as usable,
            coalesce(json_agg(json_build_object('batch',batch,'expiry',expiry,'available',available,'expired',expiry<=current_date)
            order by expiry,batch) filter(where batch is not null),'[]') lots
            from stock s left join stock_thresholds t using(tenant,sku) left join stock_lots l using(tenant,sku)
            where s.tenant=%s group by s.sku,s.qty,s.price,t.minimum order by s.sku""",
                (u["tenant"],),
            ).fetchall()

    @router.post("/inventory")
    def receive(b: StockEntry, u=Depends(user)):
        require(u["role"] == "pharmacy")
        with connect() as c:
            adjust(c, u, b)
            return True

    return router
