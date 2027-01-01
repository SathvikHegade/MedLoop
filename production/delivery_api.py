"""Server-selected contacts, scoped parcel commands and local signed provider fixtures."""

import hmac
import time
from datetime import timedelta
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import AwareDatetime, Field, ValidationError

import delivery_contacts as contacts
from db import connect
from delivery_contacts import Strict, require
from delivery_text import AREAS
from fulfilment import courier
from parcels import Observation, Transition, find, issue
from service import Action, change, lock
from settings import training


class Event(Strict):
    event_id: str = Field(pattern=r"^[A-Za-z0-9_-]{1,80}$")
    occurred: AwareDatetime


class Scan(Event):
    shipment: str = Field(pattern="^ML-[A-F0-9]{12}$")
    sequence: int = Field(gt=0, le=2**62)
    action: Literal["dispatch", "report", "retry", "fail", "partial", "deliver", "cancel_parcel"]
    report: Observation | None = None


class Receipt(Event):
    message_id: str = Field(min_length=1, max_length=150)
    status: Literal["accepted", "delivered", "failed"]


class Stop(Event):
    mobile: str = Field(pattern=contacts.Phone)
    command: Literal["STOP", "ನಿಲ್ಲಿಸಿ"]


def sign(t, provider, timestamp, raw, desk=""):
    binding = provider + ":" + desk
    return hmac.new(
        contacts.key(t, binding), str(timestamp).encode() + b"." + raw, "sha256"
    ).hexdigest()


def transition(c, tenant, desk, ref, command, external=None):
    info = c.execute(
        """select z.patient,z.order_id from parcels z join delivery_scope ds on
        ds.tenant=z.tenant and ds.patient=z.patient where z.ref=%s and z.tenant=%s and ds.desk=%s
        and z.parent is null""",
        (ref, tenant, desk),
    ).fetchone()
    require(info)
    u = dict(tenant=tenant, role="ops", login=desk, patient=None)
    r = lock(c, u, info["patient"])
    parcel = find(c, info["order_id"])
    if command.report:
        organisation = c.execute(
            "select service_areas from organisations where name=%s", (tenant,)
        ).fetchone()
        allowed = organisation["service_areas"] if organisation else AREAS
        require(command.report.area in allowed, "Select a configured service area.", 422)
    if external:
        # A location scan can overtake a state change. Compare state commands
        # only to the most recent state, while keeping report ordering intact.
        if command.action != "report":
            watermark = c.execute(
                """select max(sequence) last_sequence, max(occurred) last_event
                   from parcel_events where tenant=%s and ref=%s
                   and kind not in ('move','delay')""",
                (tenant, ref),
            ).fetchone()
            parcel = dict(
                parcel,
                last_sequence=watermark["last_sequence"] or 0,
                last_event=watermark["last_event"],
            )
        try:
            if not courier.report(c, parcel, external):
                return "ignored"
        except ValueError:
            raise HTTPException(422, "Invalid event time") from None
    else:
        require((parcel["latest"] or 0) == command.expected, "Parcel changed. Refresh.", 409)
    allowed = {
        "Packed": ("dispatch", "cancel_parcel"),
        "Failed": ("retry", "cancel_parcel"),
        "In transit": ("report", "partial", "fail", "deliver", "cancel_parcel"),
    }
    if command.action not in allowed.get(parcel["state"], ()):
        if external:
            if parcel["state"] in allowed and command.action != "dispatch":
                raise HTTPException(409, "Prerequisite missing. Retry after the earlier event.")
            return "ignored"
        raise HTTPException(409, "This update is no longer available.")
    if not external and command.action in ("fail", "partial"):
        require(command.reason, "Select a delivery exception reason.", 422)
    action = Action(
        op=command.action,
        order=info["order_id"],
        version=r["version"],
        text=command.reason or "Courier confirmed",
        quantity=1,
    )
    change(c, u, info["patient"], action, report=command.report, external=external)
    return "recorded"


def callback(c, t, provider, event, desk=""):
    # Roll back the deduplication key even if a caller catches the retry error.
    with c.transaction():
        return _apply_callback(c, t, provider, event, desk)


def _apply_callback(c, t, provider, event, desk):
    require(
        # Signed clients and PostgreSQL may run on different host clocks.
        # Permit at most one second of forward skew; retain replay/signature checks.
        event.occurred
        <= c.execute("select clock_timestamp() n").fetchone()["n"] + timedelta(seconds=1),
        "Invalid event time",
        422,
    )
    inserted = c.execute(
        """insert into delivery_callbacks(tenant,provider,event_key) values(%s,%s,%s)
        on conflict do nothing returning event_key""",
        (t, provider + ":" + desk, event.event_id),
    ).fetchone()
    if not inserted:
        return "duplicate"
    if isinstance(event, Scan):
        cmd = Transition(action=event.action, expected=0, report=event.report)
        return transition(c, t, desk, event.shipment, cmd, event)
    if isinstance(event, Stop):
        token = contacts.route(t, event.mobile)
        matches = c.execute(
            """select p.id from patients p join delivery_contacts d on p.id=d.patient
            where p.tenant=%s and d.route=%s order by p.id for update of p""",
            (t, token),
        ).fetchall()
        for row in matches:
            current = contacts.contact(c, row["id"])
            if current["route"] == token:
                contacts.stop(c, row["id"], "phone", (provider,))
        return "recorded"
    job = c.execute(
        """select o.* from outbox o join delivery_scope ds on ds.patient=o.patient and ds.tenant=o.tenant
         join parcel_events e on e.id=o.parcel_event and e.pharmacy=ds.pharmacy and e.desk=ds.desk and e.clinic=ds.clinic
         where o.tenant=%s and o.channel=%s and o.provider_id=%s and o.parcel_event is not null for update of o""",
        (t, provider, event.message_id),
    ).fetchone()
    if (
        not job
        or job["state"] not in ("simulated", "accepted")
        or (job["state"] == "accepted" and event.status == "accepted")
    ):
        return "ignored"
    if job["receipt_time"] and job["receipt_time"] > event.occurred:
        return "ignored"
    c.execute(
        "update outbox set state=%s,receipt_time=%s where id=%s",
        (event.status, event.occurred, job["id"]),
    )
    if event.status == "failed":
        issue(c, job["parcel_ref"], provider, "Delivery failed")
    return "recorded"


def routes(user):
    router = APIRouter(prefix="/api/parcel")

    def assigned(c, u, p):
        require(u["role"] == "clinic", status=403)
        r = lock(c, u, p)
        require(r["consent"] == "Active")
        contacts.scope(c, u["tenant"], p)
        return r

    @router.post("/contacts/{p}/start")
    def start(p: int, body: contacts.Start, u=Depends(user)):
        with connect() as c:
            result = contacts.start(c, assigned(c, u, p), u, body)
        if isinstance(result, HTTPException):
            raise result
        return result

    @router.post("/contacts/{p}/verify")
    def verify(p: int, body: contacts.Verify, u=Depends(user)):
        with connect() as c:
            result = contacts.verify(c, assigned(c, u, p), u, body)
        # Commit failed attempts before returning validation errors.
        require(
            result,
            "Invalid or expired verification code. Request a new code after five attempts.",
            400,
        )
        return result

    @router.post("/contacts/{p}/choices")
    def choices(p: int, body: contacts.Choices, u=Depends(user)):
        with connect() as c:
            return contacts.choose(c, assigned(c, u, p), u, body)

    def custody(ref, u, operation):

        require(u["role"] == "ops", status=403)
        with connect() as c:
            item = c.execute(
                "select patient,order_id from parcels where ref=%s and tenant=%s and parent is null",
                (ref, u["tenant"]),
            ).fetchone()
            require(item, status=404)
            lock(c, u, item["patient"])
            return operation(c, u["tenant"], item["order_id"], u["login"])

    @router.post("/accept/{ref}")
    def accept(ref: str, u=Depends(user)):
        from parcels import accept_delivery

        return custody(ref, u, accept_delivery)

    @router.post("/pickup/{ref}")
    def pickup(ref: str, u=Depends(user)):
        from parcels import pickup

        return custody(ref, u, pickup)

    @router.post("/dispatch/{ref}")
    def dispatch(ref: str, body: Transition, u=Depends(user)):
        require(u["role"] == "ops", status=403)
        with connect() as c:
            return transition(c, u["tenant"], u["login"], ref, body)

    @router.post("/hooks/{provider}")
    async def receive(provider: str, request: Request):
        require(training() and provider in ("sms", "whatsapp", "courier"))
        raw = await request.body()
        headers = request.headers
        stamp = headers.get("x-sent-at", "")
        t = headers.get("x-tenant", "")
        desk = headers.get("x-desk", "")
        signature = headers.get("x-signature", "")
        require(
            t
            and len(t) <= 100
            and len(raw) <= 8192
            and stamp.isdecimal()
            and len(stamp) == 10
            and abs(int(stamp) - time.time()) <= 300
            and bool(desk) == (provider == "courier")
            and len(desk) <= 100
            and signature.isascii()
            and hmac.compare_digest(sign(t, provider, stamp, raw, desk), signature),
            "Callback denied",
            403,
        )
        try:
            if provider == "courier":
                event = Scan.model_validate_json(raw)
            else:
                try:
                    event = Receipt.model_validate_json(raw)
                except ValidationError:
                    event = Stop.model_validate_json(raw)
            with connect() as c:
                return callback(c, t, provider, event, desk)
        except ValidationError:
            raise HTTPException(422, "Invalid provider update") from None

    return router
