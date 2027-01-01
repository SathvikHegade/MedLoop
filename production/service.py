import os
import secrets
from datetime import date, timedelta

from fastapi import HTTPException
from pydantic import BaseModel, Field

import delivery_channels
import delivery_contacts
import diagnostics
import finance
import governance
import inventory
import notices
import parcels
from channels import drain
from db import connect, digest
from delivery_payments import collect
from flows import chat, review, route
from fulfilment import courier
from private_docs import documents


class Line(BaseModel):
    sku: str = Field(pattern=r"^[A-Z0-9][A-Z0-9_-]{1,31}$")
    days: int = Field(ge=1, le=365)
    remaining: int = Field(ge=0, le=365)


class Action(BaseModel):
    messaging: bool = False
    op: str = Field(pattern=r"^[a-z_]{2,25}$")
    version: int
    item: int = 0
    cycle: int = 0
    order: int = 0
    lines: list[Line] = Field(default_factory=list, max_length=20)
    expiry: date | None = None
    text: str = Field(default="", max_length=250)
    slot: str = Field(default="", max_length=16)
    token: str = Field(default="", max_length=80)
    quantity: int = Field(default=1, ge=1, le=2)
    remaining: int = Field(default=0, ge=0, le=365)


def check(
    condition,
    msg="Record changed or action unavailable. Refresh and try again.",
    code=409,
):
    if not condition:
        raise HTTPException(code, msg)


def event(c, p, who, action, evidence=None):
    recorded = c.execute(
        "insert into events(patient,actor,action,evidence) values(%s,%s,%s,%s) returning id",
        (p, who, action, evidence),
    ).fetchone()["id"]
    titles = {
        "approve": "Prescription review completed",
        "upload": "Prescription uploaded",
        "confirm": "Refill order confirmed",
        "pack": "Order packed",
        "dispatch": "Order dispatched",
        "deliver": "Delivery completed",
        "partial": "Partial delivery recorded",
        "withdraw": "Consent withdrawn",
        "refill": "Refill reminder available",
        "invitation": "Patient invitation created",
        "active": "Consent recorded",
        "declined": "Consent declined",
        "offer": "Refill ready for review",
        "cancel": "Order cancelled",
        "cancel_parcel": "Delivery cancelled",
        "fail": "Delivery attempt unsuccessful",
        "retry": "Delivery reattempt scheduled",
        "skip": "Refill reminder deferred",
        "pause": "Refill reminders paused",
        "resume": "Refill reminders resumed",
        "decline_item": "Refill item declined",
        "recall": "Prescription recalled",
        "clarify": "Prescription clarification requested",
        "reject": "Prescription rejected",
        "hold": "Order placed on hold",
        "reservation": "Reservation expired",
        "expiry": "Order held for expiry review",
        "return": "Returned packs awaiting quarantine",
        "messaging": "Messaging preference updated",
        "requested": "Data request recorded",
        "privacy": "Privacy request reviewed",
        "edit": "Refill offer updated",
        "remaining": "Remaining supply updated",
        "slot": "Delivery window updated",
    }
    title = titles.get(action.split()[0].lower()) if action else None
    if title:
        finance.notify(c, "patient:" + str(p), "event:" + str(recorded), title)
        for member in c.execute(
            "select login,role from assignments where patient=%s", (p,)
        ).fetchall():
            kind = {"pharmacy": "pharmacy", "ops": "delivery"}.get(member["role"], "staff")
            if member["role"] == "pharmacy":
                supplier = c.execute(
                    "select tenant from staff where login=%s", (member["login"],)
                ).fetchone()["tenant"]
                finance.notify(c, "pharmacy_org:" + supplier, "event:" + str(recorded), title)
                continue
            finance.notify(c, kind + ":" + member["login"], "event:" + str(recorded), title)


def notify(c, p, body):
    c.execute(
        "insert into outbox(patient,body) select id,%s from patients where id=%s and messaging and consent='Active'",
        (body, p),
    )


def lock(c, u, p):
    check(governance.permitted(c, u["tenant"]), "Access denied", 403)
    check(u["role"] != "patient" or u["patient"] == p, "Access denied", 403)
    row = c.execute(
        "select * from patients where id=%s and tenant=%s for update", (p, u["tenant"])
    ).fetchone()
    check(row, "Record unavailable", 404)
    if u["role"] != "patient":
        check(
            c.execute(
                """select 1 from assignments a join staff s on s.login=a.login and s.role=a.role
            where a.patient=%s and a.login=%s and a.role=%s and s.enabled for share""",
                (p, u["login"], u["role"]),
            ).fetchone(),
            "Record unavailable",
            404,
        )
        if u["role"] == "pharmacy":
            check(row["consent"] == "Active", "Access denied", 403)
        if u["role"] in ("pharmacy", "ops"):
            delivery_contacts.scope(c, u["tenant"], p)
    return row


def today_in_pilot(c):
    return c.execute("select current_date d").fetchone()["d"]


def movement(c, t, o, kind, delta):
    c.execute(
        "insert into movements(tenant,sku,order_id,kind,delta) values(%s,%s,%s,%s,%s)",
        (o.get("stock_tenant") or t, o["sku"], o["id"], kind, delta),
    )


def window(c, t, slot):
    check(slot in ("Morning", "Evening"), "Select a delivery window")
    c.execute("insert into windows(tenant,slot) values(%s,%s) on conflict do nothing", (t, slot))
    check(
        c.execute(
            "select available from windows where tenant=%s and slot=%s for share", (t, slot)
        ).fetchone()["available"],
        "Window filled. Edit the offer to choose another time.",
    )


def cancel(c, t, o, reason, actor="system", *, remind_after=None):
    check(o["status"] == "Reserved")
    t = o.get("stock_tenant") or t
    movement(c, t, o, reason, o["quantity"])
    c.execute("update orders set status=%s where id=%s", (reason, o["id"]))
    c.execute(
        "update stock set qty=qty+%s where tenant=%s and sku=%s", (o["quantity"], t, o["sku"])
    )
    finance.cancel(c, o["id"], actor)
    inventory.release(c, o["id"], t, o["sku"])
    c.execute(
        "update items set status=%s,remind_after=%s,cycle=cycle+1 where id=%s",
        ("Deferred" if remind_after else "Scheduled", remind_after, o["item"]),
    )


def suppress(c, params):
    c.execute(
        "update outbox set state='suppressed' where patient=%s and state in ('queued','leased','retry','dead')",
        params,
    )


def change(c, u, p, a, document=None, *, report=None, external=None, assisted_evidence=None):
    r = lock(c, u, p)
    v, t, role, op = r["version"], u["tenant"], u["role"], a.op
    supply = inventory.supply_tenant(c, p, t)
    check(
        v == a.version,
        "Your prescription changed. This offer is closed. Check the latest review status before requesting a refill."
        if role == "patient"
        else "Prescription changed. Refresh to review the current version.",
    )

    def allow(*roles):
        check(role in roles, "Access denied", 403)

    who = "patient" if role == "patient" and not assisted_evidence else u["login"]

    def record(action):
        event(c, p, who, action, assisted_evidence)

    if op in ("consent", "decline"):
        allow("patient")
        check(r["consent"] == "Pending")
        choice = "Active" if op == "consent" else "Declined"
        messaging = choice == "Active" and a.messaging
        c.execute(
            "update patients set consent=%s,review=%s,messaging=%s where id=%s",
            (choice, "Needs upload" if choice == "Active" else "Closed", messaging, p),
        )
        c.execute(
            "insert into consent_log(patient,actor,evidence,notice,choice,messaging) values(%s,%s,%s,2,%s,%s)",
            (p, who, assisted_evidence, choice, messaging),
        )
        record(f"{choice} • notice v2 • messaging {messaging}")
        return
    if op == "privacy_done":
        allow("clinic")
        check(
            c.execute(
                "update access_requests set resolved=now() where patient=%s and id=%s and resolved is null returning id",
                (p, a.item),
            ).fetchone()
        )
        record("Privacy request reviewed")
        return
    check(r["consent"] == "Active")
    if op == "privacy":
        allow("patient")
        check(a.text in ("correction", "deletion"))
        c.execute("insert into access_requests(patient,kind) values(%s,%s)", (p, a.text))
        record("Requested " + a.text)
        return
    if op == "messaging":
        allow("patient")
        c.execute("update patients set messaging=%s where id=%s", (a.messaging, p))
        c.execute(
            "insert into consent_log(patient,actor,evidence,notice,choice,messaging) values(%s,%s,%s,2,'Active',%s)",
            (p, who, assisted_evidence, a.messaging),
        )
        if not a.messaging:
            suppress(c, (p,))
            delivery_contacts.stop(c, p, who)
        record(f"Messaging {a.messaging}")
        return
    if op not in ("confirm", "report"):
        record(f"{op} • v{v} • ref {a.order or a.item or p}")
    if op in ("withdraw", "upload", "recall"):
        if op == "recall":
            check(a.text.strip(), "Provide a recall reason")
        allow("patient" if op == "withdraw" else "clinic")
        active = c.execute(
            "select o.*,i.sku from orders o join items i on i.id=o.item where i.patient=%s and o.status in ('Reserved','Packed','In transit','Failed')",
            (p,),
        ).fetchall()
        for o in active:
            if o["status"] == "Reserved":
                cancel(c, t, o, "Cancelled", who)
            else:
                c.execute(
                    "update orders set status='On hold',reason=%s,owner='Pharmacy',next_step='Stop handover and reconcile returned goods' where id=%s",
                    (op, o["id"]),
                )
                record(f"Hold #{o['id']} • {op}")
                parcels.hold(c, o["id"])
        c.execute("update items set status='Closed' where patient=%s", (p,))
        suppress(c, (p,))
        if op == "withdraw":
            delivery_contacts.stop(c, p, who)
            c.execute(
                "insert into consent_log(patient,actor,evidence,notice,choice,messaging) values(%s,%s,%s,2,'Withdrawn',false)",
                (p, who, assisted_evidence),
            )
            c.execute(
                "update patients set consent='Withdrawn',review='Closed',callback=false,messaging=false where id=%s",
                (p,),
            )
            return
        if op == "recall":
            c.execute("update patients set review='Recalled',note=%s where id=%s", (a.text, p))
            return
        check(document is not None)
        v += 1
        documents.save(c, p, v, t, document)
        c.execute(
            "update patients set version=%s,review='In review',note='' where id=%s",
            (v, p),
        )
        return review(c, p, v)
    if op == "chat":
        allow("patient")
        last = c.execute(
            "select o.status from orders o join items i on i.id=o.item where i.patient=%s order by o.id desc limit 1",
            (p,),
        ).fetchone()
        state = dict(
            text=a.text,
            language=r["language"],
            status=last["status"] if last else r["review"],
        )
        if route(state) == "handoff":
            c.execute("update patients set callback=true where id=%s", (p,))
        return chat.invoke(state)["reply"]
    if op == "resolve":
        allow("pharmacy")
        c.execute("update patients set callback=false where id=%s", (p,))
        return
    today = today_in_pilot(c)
    if op in ("approve", "clarify", "reject"):
        allow("pharmacy")
        check(r["review"] == "In review")
        if op in ("clarify", "reject"):
            check(a.text.strip(), "Give the clinic a reason")
            c.execute(
                "update patients set review=%s,note=%s where id=%s",
                ("Clarification" if op == "clarify" else "Rejected", a.text, p),
            )
        else:
            check(
                a.expiry
                and a.expiry >= today
                and a.lines
                and len(set(line.sku for line in a.lines)) == len(a.lines),
                "Check date and unique items",
            )
            for line in a.lines:
                check(
                    c.execute(
                        "select 1 from stock where tenant=%s and sku=%s", (supply, line.sku)
                    ).fetchone(),
                    "Unknown stock code",
                )
                c.execute(
                    "insert into items(patient,version,sku,days,depletion) values(%s,%s,%s,%s,%s)",
                    (p, v, line.sku, line.days, today + timedelta(days=line.remaining)),
                )
            c.execute(
                "update documents set expires=%s,reviewer=%s where patient=%s and version=%s",
                (a.expiry, u["login"], p, v),
            )
            c.execute("update patients set review='Verified' where id=%s", (p,))
        c.execute(
            "update documents set decision=%s,reason=%s,reviewer=%s,decided_at=now() where patient=%s and version=%s",
            (op, a.text or "Verified against source", u["login"], p, v),
        )
        review(c, p, v, op)
        if op == "approve":
            notices.queue(c, p, "released")
        return
    if op in ("confirm", "skip", "resume", "pause", "edit", "decline_item", "remaining"):
        allow("patient")
        i = c.execute(
            """select i.*,d.expires from items i join documents d using(patient,version)
          where i.id=%s and patient=%s and version=%s and cycle=%s""",
            (a.item, p, v, a.cycle),
        ).fetchone()
        check(
            i and i["expires"] >= today and r["review"] == "Verified",
            "Offer expired or changed. Refresh to review the current prescription.",
        )
        if op == "confirm" and i["status"] == "Ordered":
            return c.execute(
                "select id from orders where item=%s and cycle=%s", (a.item, a.cycle)
            ).fetchone()["id"]
        if op == "remaining":
            check(i["status"] in ("Offered", "Scheduled", "Deferred"))
            c.execute(
                "update items set depletion=%s,status='Scheduled',cycle=cycle+1 where id=%s",
                (today + timedelta(days=a.remaining), a.item),
            )
            return
        check(i["status"] == ("Paused" if op == "resume" else "Offered"))
        if op in ("confirm", "edit"):
            check(
                c.execute(
                    """select 1 from assignments a join staff s on s.login=a.login and s.role=a.role
              where a.patient=%s and a.role='pharmacy' and s.enabled for share""",
                    (p,),
                ).fetchone(),
                "Contact your clinic for pharmacy assignment.",
            )
            delivery_contacts.scope(c, t, p)
            window(c, t, a.slot if op == "edit" else i["window_name"])
            if op == "edit":
                c.execute(
                    """update items set window_name=%s,quantity=%s,cycle=cycle+1,
                    quoted=(select price from stock where tenant=%s and sku=%s) where id=%s""",
                    (a.slot, a.quantity, supply, i["sku"], a.item),
                )
                return
            n = i["quantity"]
            check(
                c.execute(
                    """update stock set qty=qty-%s where tenant=%s and sku=%s
              and qty>=%s and price=%s returning qty""",
                    (n, supply, i["sku"], n, i["quoted"]),
                ).fetchone(),
                "Stock or price changed. Edit the offer for current terms or ask for a callback.",
            )
            c.execute("update items set status='Ordered' where id=%s", (a.item,))
            order = c.execute(
                """insert into orders(item,cycle,amount,quantity,slot,stock_tenant)
                values(%s,%s,%s,%s,%s,%s) returning id""",
                (a.item, a.cycle, n * i["quoted"], n, i["window_name"], supply),
            ).fetchone()
            supply_end = max(i["depletion"], today) + timedelta(days=i["days"] * n)
            inventory.reserve(c, supply, i["sku"], n, order["id"], supply_end)
            finance.snapshot(c, order["id"], p, t)
            c.execute(
                "insert into payment_intents(order_id,provider,amount_paise,state) values(%s,'cod',%s,'pending')",
                (order["id"], n * i["quoted"] * 100),
            )
            movement(c, supply, {**order, "sku": i["sku"]}, "Reserved", -n)
            notices.queue(c, p, "confirmed")
            record(f"confirm • v{v} • order {order['id']}")
            return order["id"]
        c.execute(
            "update items set status=%s,cycle=cycle+1,remind_after=%s where id=%s",
            (
                {
                    "resume": "Scheduled",
                    "skip": "Deferred",
                    "pause": "Paused",
                    "decline_item": "Declined",
                }[op],
                today + timedelta(days=7) if op == "skip" else None,
                a.item,
            ),
        )
        return
    o = c.execute(
        """select o.*,i.sku,i.days,d.expires,i.version from orders o
      join items i on o.item=i.id join documents d using(patient,version)
      where o.id=%s and patient=%s for update of o""",
        (a.order, p),
    ).fetchone()
    check(o and o["version"] == v and o["expires"] >= today)
    status = o["status"]
    if op in ("slot", "propose"):
        allow("patient")
        check(status == "Reserved" and a.slot != o["slot"])
        window(c, t, a.slot)
        if op == "propose":
            token = secrets.token_urlsafe(24)
            check(
                c.execute(
                    """update orders set proposal=%s,proposed_slot=%s,propose_until=now()+interval '5 minutes'
               where id=%s and deadline>clock_timestamp() returning id""",
                    (digest(token), a.slot, a.order),
                ).fetchone()
            )
            return token
        check(
            c.execute(
                """update orders set slot=%s,proposal=null where id=%s and proposal=%s and
          proposed_slot=%s and propose_until>clock_timestamp() and deadline>clock_timestamp() returning id""",
                (a.slot, a.order, digest(a.token), a.slot),
            ).fetchone(),
            "This change expired. Request a new window.",
        )
        return
    if op == "cancel":
        allow("patient", "pharmacy")
        remind_after = today + timedelta(days=7) if role == "patient" else None
        cancel(c, t, o, "Cancelled", who, remind_after=remind_after)
        parcels.publish(c, r, o, "cancel", "Cancelled")
        return
    if op == "report":
        allow("ops")
        check(status == "In transit" and report and o["expiry"] > today)
        parcels.publish(c, r, o, "move", status, report, external)
        return
    returned = op == "fail" and a.text == "returned"
    if op == "cancel_parcel" or returned:
        allow("ops")
        check(status == "In transit" if returned else status in ("Packed", "Failed", "In transit"))
        c.execute(
            """update orders set status='On hold',reason=%s,
          owner='Pharmacy',next_step='Reconcile returned packs' where id=%s""",
            ("Returned to pharmacy" if returned else "Delivery cancelled", o["id"]),
        )
        c.execute("update items set status='On hold' where id=%s", (o["item"],))
        parcels.publish(c, r, o, "cancel", "Cancelled", external=external)
        return
    allowed = {
        "pack": ("pharmacy", "Reserved", "Packed"),
        "dispatch": ("ops", "Packed", "In transit"),
        "deliver": ("ops", "In transit", "Delivered"),
        "partial": ("ops", "In transit", "On hold"),
        "fail": ("ops", "In transit", "Failed"),
        "retry": ("ops", "Failed", "In transit"),
    }
    check(op in allowed)
    actor, source, target = allowed[op]
    allow(actor)
    check(status == source)
    reason = owner = next_step = None
    if op == "dispatch":
        parcels.pickup(c, t, a.order, u["login"])
    if op == "pack":
        funds = finance.financial_order(c, a.order)
        check(
            not funds or funds["state"] == "paid" or funds["method"] in ("cod", "qr"),
            "Confirm payment or select virtual COD before packing.",
            409,
        )
        inventory.verify(c, a.order, a.text, a.expiry)
        check(a.text.strip() and a.expiry and a.expiry > today, "Batch and future expiry required")
        check(
            c.execute(
                """update orders set batch=%s,expiry=%s where id=%s and
            deadline>clock_timestamp() returning id""",
                (a.text, a.expiry, a.order),
            ).fetchone(),
            "Reservation expired. Request a fresh confirmation.",
        )
        movement(c, t, o, "Packed", 0)
    elif op != "fail":
        check(o["expiry"] > today, "Pack expired. Return to pharmacy.")
    if op in ("fail", "partial"):
        check(a.text.strip(), "Give a reason")
        reason = a.text.strip()
        owner, next_step = (
            ("Delivery", "Arrange retry")
            if op == "fail"
            else ("Pharmacy", "Reconcile remaining packs")
        )
    if op in ("partial", "deliver"):
        n = courier.handover(o, op == "partial", a.quantity)
        check(op == "deliver" or n < o["quantity"])
        c.execute(
            """update items set depletion=greatest(depletion,%s)+days*%s,status=%s,
          cycle=cycle+1 where id=%s""",
            (today, n, "Scheduled" if op == "deliver" else "On hold", o["item"]),
        )
        c.execute("update orders set delivered=%s where id=%s", (n, a.order))
        collect(c, o, n)
        movement(c, t, o, op, 0)
    c.execute(
        "update orders set status=%s,reason=%s,owner=%s,next_step=%s where id=%s",
        (target, reason, owner, next_step, a.order),
    )
    parcels.publish(
        c,
        r,
        o,
        op,
        "Partial" if op == "partial" else target,
        report,
        external,
        delivered=n if op == "partial" else 0,
    )


def quarantine(c, u, order):
    # Post-withdrawal access is restricted to custody of already released goods.
    check(u["role"] == "pharmacy", "Access denied", 403)
    o = c.execute(
        """select o.id,o.stock_tenant,i.sku,i.patient,o.item,o.cycle from orders o join items i on i.id=o.item
        join assignments a on a.patient=i.patient join staff s on s.login=a.login and s.role=a.role
        join patients pat on pat.id=i.patient and a.tenant=pat.tenant
        join delivery_partners ds on ds.tenant=a.tenant and ds.pharmacy=a.login
        and exists(select 1 from assignments d where d.patient=i.patient and d.role='ops' and d.login=ds.desk)
        where a.tenant=%s and a.login=%s and a.role='pharmacy' and s.enabled
        and o.id=%s and o.status='On hold' for update of pat,o,a,i""",
        (u["tenant"], u["login"], order),
    ).fetchone()
    check(o, "Hold unavailable")
    c.execute(
        "update orders set status='Quarantined',owner=null,next_step=null where id=%s", (order,)
    )
    finance.cancel(c, order, u["login"])
    # Partial handover has already credited supply and advanced the cycle.
    eligible = (
        governance.permitted(c, u["tenant"])
        and c.execute(
            """select 1 from patients p join documents d using(version)
        join items i on i.patient=p.id and i.version=p.version
        where d.patient=p.id and i.id=%s and p.consent='Active' and p.review='Verified'
        and d.expires >= %s and not exists (select 1 from reconciliation_tasks
        where order_id=%s and reason='Access revoked')""",
            (o["item"], today_in_pilot(c), order),
        ).fetchone()
    )
    c.execute(
        """update items set status=%s,cycle=greatest(cycle,%s)
        where id=%s and status in ('On hold','Ordered')""",
        ("Scheduled" if eligible else "Closed", o["cycle"] + int(bool(eligible)), o["item"]),
    )
    movement(c, u["tenant"], o, "Quarantined", 0)
    c.execute(
        "update parcels set state='Quarantined' where order_id=%s and state='On hold'", (order,)
    )
    event(c, o["patient"], u["login"], f"Return quarantined #{order}")


def tick(gate=None):
    with connect() as c:
        if gate:
            gate.wait(timeout=10)
        today = today_in_pilot(c)
        c.execute("delete from sessions where expires<now()")
        c.execute("delete from attempts where since<now()-interval '15 minutes'")
        c.execute("delete from delivery_limits where since<now()-interval '15 minutes'")
        for (
            r
        ) in c.execute("""select p.* from patients p where consent='Active' and review='Verified'
            order by scanned_at nulls first,id limit 100 for update skip locked""").fetchall():
            p, v, t = r["id"], r["version"], r["tenant"]
            c.execute("update patients set scanned_at=clock_timestamp() where id=%s", (p,))
            try:
                with c.transaction():
                    doc = c.execute(
                        "select expires,recalled from documents where patient=%s and version=%s",
                        (p, v),
                    ).fetchone()
                    expired = doc["expires"] < today
                    if (
                        doc["expires"]
                        <= today + timedelta(days=int(os.getenv("FOLLOW_UP_DAYS", "10")))
                        and not doc["recalled"]
                    ):
                        c.execute(
                            "update documents set recalled=true where patient=%s and version=%s",
                            (p, v),
                        )
                        notify(
                            c,
                            p,
                            "ಕ್ಲಿನಿಕ್ ಸಂಪರ್ಕಿಸಿ"
                            if r["language"] == "Kannada"
                            else "Please contact your clinic for follow-up.",
                        )
                    for o in c.execute(
                        """select o.*,i.sku from orders o join items i on i.id=o.item
                        where i.patient=%s and o.status='Reserved' and (deadline<=clock_timestamp() or %s)""",
                        (p, expired),
                    ).fetchall():
                        cancel(c, t, o, "Expired", "worker")
                        event(c, p, "worker", f"Reservation expired #{o['id']}")
                    held = c.execute(
                        """update orders set status='On hold',owner='Pharmacy',reason='Expiry',
                        next_step='Stop handover and quarantine packs' where item in (select id from items where patient=%s)
                        and status in ('Packed','In transit','Failed') and (expiry<=%s or %s) returning id,item""",
                        (p, today, expired),
                    ).fetchall()
                    for o in held:
                        c.execute(
                            "update items set status='On hold' where id=%s and status='Ordered'",
                            (o["item"],),
                        )
                        event(c, p, "worker", f"Expiry hold #{o['id']}")
                        parcels.hold(c, o["id"])
                    if expired:
                        c.execute("update patients set review='Expired' where id=%s", (p,))
                        c.execute("update items set status='Closed' where patient=%s", (p,))
                        continue
                    due = c.execute(
                        """update items i set status='Offered',quoted=s.price from stock s where
                      i.patient=%s and i.version=%s and s.tenant=%s and s.sku=i.sku and
                      (i.status='Scheduled' or (i.status='Deferred' and remind_after<=%s)) and i.depletion<=%s returning i.id""",
                        (
                            p,
                            v,
                            inventory.supply_tenant(c, p, t),
                            today,
                            today + timedelta(days=int(os.getenv("REMINDER_DAYS", "5"))),
                        ),
                    ).fetchall()
                    if due and delivery_contacts.scope(c, t, p, False):
                        notices.queue(c, p, "reminder")
                        notify(
                            c,
                            p,
                            "ಮರುಪೂರಣದ ವಿವರಗಳನ್ನು ಪರಿಶೀಲಿಸಿ"
                            if r["language"] == "Kannada"
                            else "A refill is ready for your review.",
                        )
                        event(
                            c,
                            p,
                            "worker",
                            "Refill reminder queued" if r["messaging"] else "Offer ready",
                        )
            except Exception as error:
                diagnostics.failure("worker_retry", error)
        try:
            with c.transaction():
                inventory.expiry_alerts(c)
        except Exception as error:
            diagnostics.failure("worker_retry", error)
        c.execute(
            "insert into heartbeat values(1,now()) on conflict(id) do update set last_seen=now()"
        )
    drain()
    delivery_channels.drain()


if __name__ == "__main__":
    import signal
    from threading import Event

    diagnostics.configure("worker")
    from accounts import drain_accounts
    from mail_transport import drain as drain_mail
    from settings import validate
    from supabase_storage import archive_pending

    validate()
    stop = Event()
    signal.signal(signal.SIGTERM, lambda *_: stop.set())
    while not stop.is_set():
        try:
            drain_accounts()
            drain_mail()
        except Exception as error:
            diagnostics.failure("account_retry", error)
        try:
            tick()
            archive_pending()
        except Exception as error:
            diagnostics.failure("worker_retry", error)
        stop.wait(10)
