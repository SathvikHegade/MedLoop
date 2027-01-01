"""Local-only handover and payment contracts. No network effects in a transaction."""

from typing import Protocol


class Payment(Protocol):
    def collect(self, c, order: dict, delivered: int) -> None: ...


class Courier(Protocol):
    def report(self, c, parcel, event) -> bool: ...
    def handover(self, order: dict, partial: bool, quantity: int) -> int: ...


class SimulatedCash:
    def collect(self, c, order, delivered):
        unit, remainder = divmod(order["amount"], order["quantity"])
        if remainder or not 0 < delivered <= order["quantity"]:
            raise ValueError("Inconsistent cash settlement")
        cents = unit * delivered * 100
        c.execute(
            """insert into payment_intents(order_id,provider,amount_paise,state) values(%s,'cod',%s,'pending')
           on conflict do nothing""",
            (order["id"], order["amount"] * 100),
        )
        if not c.execute(
            """update payment_intents set collected=%s,state='collected' where order_id=%s
            and amount_paise=%s and provider='cod' and state='pending' returning order_id""",
            (cents, order["id"], order["amount"] * 100),
        ).fetchone():
            raise ValueError("Unmatched collection")
        c.execute(
            "insert into payment_events(provider,event_id,order_id,kind,amount_paise) values('cod',%s,%s,'collected',%s)",
            (str(order["id"]), order["id"], cents),
        )
        c.execute(
            "insert into receipts(order_id,collected) values(%s,%s)",
            (order["id"], unit * delivered),
        )


class SimulatedCourier:
    def report(self, c, parcel, event):
        """Accept ordered provider events only after signature and assignment checks."""
        now = c.execute("select clock_timestamp() n").fetchone()["n"]
        if event.occurred > now:
            raise ValueError("Future event")
        return (
            event.sequence > parcel["last_sequence"]
            and (not parcel["last_event"] or event.occurred >= parcel["last_event"])
            and (not event.report or not parcel["seen"] or event.report.observed >= parcel["seen"])
        )

    def handover(self, order, partial, quantity):
        if order["status"] != "In transit" or order["delivered"]:
            raise ValueError("Unexpected handover")
        return quantity if partial else order["quantity"]


payment: Payment = SimulatedCash()
courier: Courier = SimulatedCourier()


def reconcile(c, tenant):
    """Compare all ledger-backed orders with recorded stock debits and COD receipts."""
    return c.execute(
        """select o.id,o.status from orders o join items i on i.id=o.item
        join patients p on p.id=i.patient left join receipts r on r.order_id=o.id
        join (select order_id,sum(delta) delta,bool_or(kind='Reserved') reserved,
            bool_or(kind='Packed') packed from movements group by order_id) m on m.order_id=o.id
        where p.tenant=%s and m.reserved and
        (m.delta<>case when o.status in ('Cancelled','Expired') then 0 else -o.quantity end
        or (o.status in ('Packed','In transit','Failed','Delivered','On hold','Quarantined') and not m.packed)
        or coalesce(r.collected,0)*o.quantity<>o.amount*o.delivered)""",
        (tenant,),
    ).fetchall()
