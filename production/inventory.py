"""Serialise aggregate stock before lot selection. Keep all quantities in whole packs."""

from datetime import date
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends
from pydantic import Field

from db import connect, digest
from governance import Strict, audit, require
from settings import training


def home(u):
    return u.get("home_tenant") or u["tenant"]


def supply_tenant(c, patient, fallback):
    row = c.execute(
        "select s.tenant from assignments a join staff s on s.login=a.login where a.patient=%s and a.role='pharmacy'",
        (patient,),
    ).fetchone()
    return row["tenant"] if row else fallback


class StockEntry(Strict):
    key: UUID
    sku: str = Field(pattern=r"^[A-Z0-9][A-Z0-9_-]{1,31}$")
    batch: str = Field(min_length=1, max_length=48, pattern=r"^[A-Za-z0-9./_-]+$")
    expiry: date
    delta: int = Field(ge=-100000, le=100000)
    minimum: int = Field(ge=0, le=10000)
    reason: Literal["opening", "initial", "receipt", "damage", "expiry", "count"]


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
    cod_total_paise: int | None = Field(default=None, strict=True, gt=0)


def dashboard(c, u):
    result = c.execute(
        """select count(*) products,coalesce(sum(usable),0)::bigint usable,
           count(*) filter(where usable<=minimum) low from (
             select s.sku,coalesce(t.minimum,0) minimum,case when count(l.batch)=0 then s.qty
             else coalesce(sum(l.available) filter(where l.expiry>current_date),0) end usable
             from stock s left join stock_thresholds t using(tenant,sku)
             left join stock_lots l using(tenant,sku) where s.tenant=%s
             group by s.sku,s.qty,t.minimum) inventory""",
        (home(u),),
    ).fetchone()
    result.update(
        c.execute(
            """select coalesce(sum(available) filter(where expiry>current_date and expiry<=current_date+30),0)::bigint expiring,
           coalesce(sum(available) filter(where expiry<=current_date),0)::bigint expired
           from stock_lots where tenant=%s""",
            (home(u),),
        ).fetchone()
    )
    result.update(
        c.execute(
            """select count(*) filter(where o.status='Reserved') reserved,
           count(*) filter(where o.status in ('Packed','In transit','Failed')) delivering
           from orders o join items i on i.id=o.item join patients p on p.id=i.patient
           join delivery_scope ds on ds.patient=p.id and ds.tenant=p.tenant
           where p.tenant=%s and ds.pharmacy=%s and p.consent='Active'""",
            (u["tenant"], u["login"]),
        ).fetchone()
    )
    return result


def stock_alert(c, tenant, sku, key):
    import finance

    row = c.execute(
        """select coalesce((select sum(available) from stock_lots l where l.tenant=s.tenant
           and l.sku=s.sku and l.expiry>current_date),case when exists(select 1 from stock_lots x
           where x.tenant=s.tenant and x.sku=s.sku) then 0 else s.qty end) usable,coalesce(t.minimum,0) minimum
           from stock s left join stock_thresholds t using(tenant,sku) where s.tenant=%s and s.sku=%s""",
        (tenant, sku),
    ).fetchone()
    if row and row["usable"] <= row["minimum"]:
        finance.notify(
            c, "pharmacy_org:" + tenant, "stock:" + str(key), "Low usable stock / " + sku
        )


def expiry_alerts(c):
    c.execute(
        """insert into app_notifications(recipient,event_key,title)
           select 'pharmacy_org:'||tenant,'expiry:'||tenant||':'||sku||':'||batch||':'||expiry,
           'Review expiring batch / '||sku||' / '||batch from stock_lots
           where available>0 and expiry<=current_date+30 on conflict do nothing"""
    )


def adjust(c, u, b):
    k = (home(u), b.sku)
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
        and (
            b.reason == "count"
            or ((b.reason in ("receipt", "opening", "initial")) == (b.delta > 0))
        ),
        422,
        "Check the quantity and reason.",
    )
    require(
        (b.reason in ("opening", "initial") or b.expiry > head["today"])
        if b.delta > 0
        else b.reason != "expiry" or b.expiry <= head["today"],
        422,
        "Check the expiry date.",
    )
    if b.reason == "initial":
        require(
            head["qty"] == 0
            and not c.execute(
                "select 1 from lot_journal where tenant=%s and sku=%s limit 1",
                k,
            ).fetchone()
            and not c.execute(
                "select 1 from stock_lots where tenant=%s and sku=%s limit 1",
                k,
            ).fetchone(),
            409,
            "Opening inventory is already recorded. Use a receipt or stock adjustment.",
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
    stock_alert(c, home(u), b.sku, b.key)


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


def reserve(c, t, sku, n, order, minimum_expiry):
    require(
        not c.execute(
            "select 1 from medicine_catalogue where tenant=%s and sku=%s and not active", (t, sku)
        ).fetchone(),
        409,
        "This medicine is inactive. Ask the pharmacy for review.",
    )
    lot = c.execute(
        """select batch from stock_lots where tenant=%s and sku=%s and expiry>%s and available>=%s
       order by expiry,batch limit 1 for update""",
        (t, sku, minimum_expiry, n),
    ).fetchone()
    if not lot:
        require(
            training()
            and not c.execute(
                "select 1 from stock_lots where tenant=%s and sku=%s", (t, sku)
            ).fetchone(),
            409,
            "No single batch covers this reservation and its supply period.",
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
    stock_alert(c, t, sku, "reservation:" + str(order))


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
            fingerprint = digest(
                b.model_dump_json(
                    exclude={"cod_total_paise"} if b.cod_total_paise is None else set()
                )
            )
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
            if b.cod_total_paise is not None:
                import finance

                require(b.op == "confirm" and finance.enabled(), 422)
                require(
                    c.execute(
                        "select 1 from items where patient=%s and id=%s and cycle=%s and status='Offered'",
                        (patient, b.item, b.cycle),
                    ).fetchone(),
                    409,
                    "The offer has changed.",
                )
            order = change(
                c,
                dict(tenant=u["tenant"], role="patient", login=u["login"], patient=patient),
                patient,
                Action(
                    op=b.op, version=b.version, item=b.item, cycle=b.cycle, messaging=b.messaging
                ),
                assisted_evidence=b.evidence,
            )
            if b.cod_total_paise is not None:
                row = finance.financial_order(c, order)
                require(
                    row and finance.total(row) == b.cod_total_paise,
                    409,
                    "The total changed. Refresh and confirm the new amount with the patient.",
                )
                c.execute("update financial_orders set method='cod' where order_id=%s", (order,))
                audit(c, u["tenant"], u["login"], "patient authorised virtual COD", order)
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
    def inventory(u=Depends(user), offset: int = 0, q: str = "", low: bool = False):
        require(u["role"] == "pharmacy")
        require(0 <= offset <= 100000 and len(q) <= 140, 422, "Check inventory search and page.")
        with connect() as c:
            return c.execute(
                """select s.sku,s.qty,s.price,m.name,m.pack_size,m.unit,coalesce(m.active,true) active,
            coalesce(m.revision,0) revision,coalesce(t.minimum,0) as minimum,
            coalesce(sum(l.available) filter(where l.expiry>current_date),case when count(l.batch)=0 then s.qty else 0 end)::int as usable,
            coalesce(json_agg(json_build_object('batch',batch,'expiry',expiry,'available',available,'expired',expiry<=current_date)
            order by expiry,batch) filter(where batch is not null),'[]') lots
            from stock s left join medicine_catalogue m using(tenant,sku) left join stock_thresholds t using(tenant,sku) left join stock_lots l using(tenant,sku)
            where s.tenant=%s and (strpos(lower(s.sku||' '||coalesce(m.name,'')),lower(%s))>0
            or exists(select 1 from stock_lots x where x.tenant=s.tenant and x.sku=s.sku and strpos(lower(x.batch),lower(%s))>0))
            group by s.sku,s.qty,s.price,t.minimum,m.name,m.pack_size,m.unit,m.active,m.revision having (not %s or coalesce(sum(l.available) filter(where l.expiry>current_date),case when count(l.batch)=0 then s.qty else 0 end)<=coalesce(t.minimum,0))
            order by s.sku limit 100 offset %s""",
                (home(u), q, q, low, offset),
            ).fetchall()

    @router.get("/inventory/{sku}/history")
    def stock_history(sku: str, u=Depends(user), offset: int = 0):
        require(u["role"] == "pharmacy")
        require(0 <= offset <= 100000 and len(sku) <= 32, 422)
        with connect() as c:
            require(
                c.execute(
                    "select 1 from stock where tenant=%s and sku=%s", (home(u), sku)
                ).fetchone(),
                404,
            )
            return c.execute(
                """select id,batch,delta,reason,actor,recorded from lot_journal where tenant=%s and sku=%s
                   order by recorded desc,id limit 50 offset %s""",
                (home(u), sku, offset),
            ).fetchall()

    @router.post("/inventory")
    def receive(b: StockEntry, u=Depends(user)):
        require(u["role"] == "pharmacy")
        with connect() as c:
            adjust(c, u, b)
            return True

    return router
