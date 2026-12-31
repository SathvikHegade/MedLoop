"""Called in the existing order transaction, with the patient row locked."""

import secrets
from typing import Literal

from pydantic import AwareDatetime, Field, model_validator

from delivery_contacts import CHANNELS, Strict, contact, require, scope
from delivery_text import MOVING


class Observation(Strict):
    area: str = Field(min_length=2, max_length=100, pattern=r"^[^\r\n]+$")
    observed: AwareDatetime
    eta: AwareDatetime | None = None
    delayed: bool = False

    @model_validator(mode="after")
    def valid(self):
        if self.eta and self.eta <= self.observed:
            raise ValueError("Invalid report")
        return self


class Transition(Strict):
    action: Literal["dispatch", "retry", "fail", "deliver", "partial", "cancel_parcel", "report"]
    report: Observation | None = None
    reason: Literal["unavailable", "returned", "refused"] | None = None
    expected: int = Field(ge=0)

    @model_validator(mode="after")
    def valid(self):
        if (self.action == "report" and not self.report) or (
            self.report and self.action not in ("report", "dispatch", "retry")
        ):
            raise ValueError("Invalid transition")
        return self


def issue(c, ref, ch, reason):
    c.execute(
        """insert into delivery_review(ref,channel,issue) values(%s,%s,%s)
        on conflict(ref,channel) do update set issue=excluded.issue,created=now()""",
        (ref, ch, reason),
    )


def suppress(c, ref):
    c.execute(
        """update outbox set state='suppressed',error_code='superseded' where parcel_ref=%s
        and state in ('queued','leased','retry')""",
        (ref,),
    )


def hold(c, order):
    for row in c.execute(
        """update parcels set state='On hold' where order_id=%s and state in
        ('Packed','In transit','Failed') returning ref""",
        (order,),
    ).fetchall():
        suppress(c, row["ref"])


def find(c, order):
    return c.execute(
        "select * from parcels where order_id=%s and parent is null for update", (order,)
    ).fetchone()


def enqueue(c, z, event_id, team):
    current = contact(c, z["patient"])
    for ch in CHANNELS:
        if not current or not current[ch] or not current[ch + "_at"]:
            issue(
                c,
                z["ref"],
                ch,
                "No permission" if current and current[ch + "_at"] else "Unverified",
            )
            continue
        c.execute("delete from delivery_review where ref=%s and channel=%s", (z["ref"], ch))
        c.execute(
            """insert into outbox(patient,body,tenant,parcel_ref,parcel_event,channel,contact_version)
            values(%s,'',%s,%s,%s,%s,%s) on conflict do nothing""",
            (z["patient"], team["tenant"], z["ref"], event_id, ch, current["version"]),
        )


def publish(c, r, order, kind, state, report=None, external=None, delivered=0):
    p, t = r["id"], r["tenant"]
    team = scope(c, t, p, required=kind != "cancel")
    if not team:
        return
    z = find(c, order["id"])
    if not z:
        require(kind in ("pack", "cancel"))
        z = c.execute(
            """insert into parcels(tenant,patient,order_id,units,state)
            values(%s,%s,%s,%s,%s) returning *""",
            (t, p, order["id"], order["quantity"], state),
        ).fetchone()
    require(z["patient"] == p and z["tenant"] == t)
    now = c.execute("select clock_timestamp() n").fetchone()["n"]
    source = "courier" if external else "staff"
    occurred = external.occurred if external else now
    key = external.event_id if external else secrets.token_hex(16)
    seq = external.sequence if external else None
    area, seen, eta, by = z["area"], z["seen"], z["eta"], z["observed_by"]
    delayed = z["delayed"]
    coalesced = False
    if report:
        require(
            report.observed <= occurred <= now and (not report.eta or report.eta > now),
            "Check observation time and arrival estimate.",
            422,
        )
        require(not seen or report.observed >= seen, "Older report ignored.", 409)
        if kind == "move":
            revised = report.eta != eta and (
                report.eta is not None or (eta is not None and eta > now)
            )
            coalesced = area == report.area and not revised and report.delayed == delayed
        area, seen, eta, by = report.area, report.observed, report.eta, source
        delayed = report.delayed
        if delayed and kind == "move":
            kind = "delay"
    elif kind == "retry":
        # A prior failed attempt's ETA is no longer a promise. Keep its actual observation.
        eta = None
        delayed = False
    if kind not in MOVING:
        eta = None
    ref = z["ref"]
    event_id = c.execute(
        """insert into parcel_events(tenant,patient,ref,event_key,source,kind,sequence,occurred,
        area,seen,eta,coalesced,clinic,pharmacy,desk) values(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) returning id""",
        (
            t,
            p,
            ref,
            key,
            source,
            kind,
            seq,
            occurred,
            area,
            seen,
            eta,
            coalesced,
            team["clinic"],
            team["pharmacy"],
            team["desk"],
        ),
    ).fetchone()["id"]
    c.execute(
        """update parcels set state=%s,area=%s,seen=%s,eta=%s,observed_by=%s,delayed=%s,
        last_event=greatest(last_event,%s),last_sequence=greatest(%s,last_sequence),latest=coalesce(%s,latest) where ref=%s""",
        (state, area, seen, eta, by, delayed, occurred, seq, None if coalesced else event_id, ref),
    )
    if coalesced:
        return
    suppress(c, ref)
    if kind == "partial":
        c.execute(
            """insert into parcels(tenant,patient,order_id,parent,units,state) values(%s,%s,%s,%s,%s,'On hold')""",
            (t, p, order["id"], ref, order["quantity"] - delivered),
        )
        c.execute("update parcels set units=%s where ref=%s", (delivered, ref))
    enqueue(c, z, event_id, team)


def accept_delivery(c, tenant, order, desk):
    import finance
    from governance import audit

    require(
        c.execute(
            """select 1 from orders o join items i on i.id=o.item join patients p on p.id=i.patient
           join delivery_scope ds on ds.patient=p.id and ds.tenant=p.tenant
           where o.id=%s and p.tenant=%s and ds.desk=%s and p.consent='Active'
           and o.status='Packed' for update of o""",
            (order, tenant, desk),
        ).fetchone(),
        "This packed delivery is not assigned to you.",
        404,
    )
    created = c.execute(
        "insert into delivery_acceptances(order_id,tenant,desk) values(%s,%s,%s) on conflict do nothing returning accepted_at",
        (order, tenant, desk),
    ).fetchone()
    recorded = c.execute(
        "select desk,accepted_at from delivery_acceptances where order_id=%s", (order,)
    ).fetchone()
    require(recorded["desk"] == desk, "Delivery was accepted by another operator.", 409)
    if created:
        audit(c, tenant, desk, "delivery accepted", order)
        finance.notify(
            c, "delivery:" + desk, "accept:" + str(order), "Assigned delivery accepted", order
        )
    return recorded


def pickup(c, tenant, order, desk):
    from governance import audit

    accept_delivery(c, tenant, order, desk)
    require(
        c.execute(
            """select 1 from orders o join items i on i.id=o.item
              join patients p on p.id=i.patient and p.version=i.version
              join documents d on d.patient=p.id and d.version=i.version
              where o.id=%s and o.expiry>current_date and d.expires>=current_date
              and not d.recalled and p.review='Verified'""",
            (order,),
        ).fetchone(),
        "Pack or prescription is no longer valid.",
        409,
    )
    if c.execute(
        "insert into delivery_pickups(order_id) values(%s) on conflict do nothing returning order_id",
        (order,),
    ).fetchone():
        audit(c, tenant, desk, "pharmacy pickup recorded", order)
    return c.execute(
        "select picked_up_at from delivery_pickups where order_id=%s", (order,)
    ).fetchone()


def attach(c, orders, show_carrier=False):
    if not orders:
        return
    rows = c.execute(
        """select z.order_id,z.ref,z.state,z.latest,z.area,z.seen,z.eta,z.observed_by,
        child.ref remainder,child.units outstanding,child.state remainder_state,
        a.carrier,a.external_ref shipment,d.accepted_at,k.picked_up_at,
        coalesce((select json_agg(json_build_object('channel',channel,'state',state) order by channel)
        from outbox where parcel_event=z.latest),'[]') channels
        from parcels z left join parcels child on child.parent=z.ref
        left join shipment_assignments a on a.ref=z.ref
        left join delivery_acceptances d on d.order_id=z.order_id
        left join delivery_pickups k on k.order_id=z.order_id
        where z.order_id=any(%s) and z.parent is null""",
        ([o["id"] for o in orders],),
    ).fetchall()
    mapped = {}
    for row in rows:
        if not show_carrier:
            del row["carrier"], row["shipment"]
        mapped[row.pop("order_id")] = row
    for o in orders:
        o["parcel"] = mapped.get(o["id"])


def summary(c, order):
    entry = {"id": order}
    attach(c, [entry])
    return entry["parcel"]


def reviews(c, u):
    if u["role"] not in ("clinic", "pharmacy"):
        return []
    return c.execute(
        """select d.ref,d.channel,d.issue from delivery_review d join parcels z on z.ref=d.ref
        join delivery_scope s on s.patient=z.patient and s.tenant=z.tenant join patients p on p.id=z.patient
        where s.tenant=%s and p.consent='Active' and
        (case when %s='clinic' then s.clinic else s.pharmacy end)=%s
        order by d.created desc limit 100""",
        (u["tenant"], u["role"], u["login"]),
    ).fetchall()
