import subprocess
import time
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal

from fastapi import Depends, FastAPI, HTTPException, Request, Response, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from PIL import Image
from pydantic import BaseModel, Field

import catalogue
import delivery_api
import delivery_contacts
import delivery_payments
import diagnostics
import finance
import governance
import inventory
import messaging
import notification_settings
import onboarding
import organisation_admin
import parcels
import partnerships
import public_demo
from accounts import router as account_router
from db import connect, digest, os, password, secrets
from flows import scan
from fulfilment import reconcile
from private_docs import documents
from service import Action, change, check, event, lock, quarantine, today_in_pilot
from settings import patient_access, training, validate

COOKIE = os.getenv("SESSION_COOKIE", "ml")


@asynccontextmanager
async def lifespan(app):
    validate()
    yield


app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
app.include_router(account_router)
app.include_router(onboarding.router)


@app.middleware("http")
async def headers(req: Request, next):
    correlation = secrets.token_hex(12)
    start = time.monotonic()
    if public_demo.enabled() and public_demo.blocked(req.url.path):
        return JSONResponse({"detail": "Not available in this beta."}, 404)
    origin = req.headers.get("origin")
    expected = os.getenv("PUBLIC_ORIGIN") or str(req.base_url).rstrip("/")
    if req.method != "GET" and (
        (origin and origin != expected) or req.headers.get("sec-fetch-site") == "cross-site"
    ):
        return Response(status_code=403)
    if (
        req.method != "GET"
        and req.headers.get("x-medloop") != "1"
        and not req.url.path.startswith("/api/parcel/hooks/")
        and req.url.path != "/api/control/payment-callback"
        and req.url.path != messaging.HOOK
    ):
        return Response(status_code=403)
    if (
        req.headers.get("content-length", "0").isdigit()
        and int(req.headers.get("content-length", "0")) > 4200000
    ):
        return Response(status_code=413)
    try:
        res = await next(req)
    except Exception as error:
        if not req.url.path.startswith("/api/"):
            raise
        diagnostics.failure("transaction_failed", error, request_id=correlation)
        res = JSONResponse({"detail": "Service unavailable. Retry or contact your operator."}, 503)
    diagnostics.report(
        "request",
        request_id=correlation,
        status=res.status_code,
        ms=int(1000 * (time.monotonic() - start)),
    )
    res.headers["X-Request-ID"] = correlation
    res.headers.update(
        {
            "Cache-Control": "no-store",
            "Content-Security-Policy": "default-src 'self'; img-src 'self' blob:; frame-ancestors 'none'; base-uri 'none'; form-action 'self'",
            "X-Content-Type-Options": "nosniff",
            "Referrer-Policy": "no-referrer",
        }
    )
    return res


@app.exception_handler(RequestValidationError)
async def invalid(req, exc):
    return JSONResponse({"detail": "Check the required values"}, 422)


def user(request: Request):
    with connect() as c:
        u = c.execute(
            """select coalesce(s.login,'patient') login,coalesce(s.role,'patient') role,coalesce(x.context_tenant,s.tenant,p.tenant) tenant,s.tenant home_tenant,x.patient
  from sessions x left join staff s on x.login=s.login left join patients p on x.patient=p.id where x.token=%s and x.expires>now() and (x.patient is not null or (s.enabled and exists(
    select 1 from care_memberships m where m.login=s.login and m.role=s.role
    and m.tenant=coalesce(x.context_tenant,s.tenant) and m.active)))""",
            (digest(request.cookies.get(COOKIE, "")),),
        ).fetchone()
        check(
            u
            and (patient_access() or u["role"] != "patient")
            and (
                u["role"] == "platform"
                or (
                    governance.permitted(c, u["tenant"])
                    and (not u["home_tenant"] or governance.permitted(c, u["home_tenant"]))
                )
            )
            and (
                not public_demo.enabled() or u["role"] in ("clinic", "pharmacy", "ops", "patient")
            ),
            "Sign in required",
            401,
        )
        return u


app.include_router(delivery_api.routes(user))
app.include_router(delivery_payments.routes(user))
app.include_router(governance.routes(user))
app.include_router(inventory.routes(user))
app.include_router(catalogue.routes(user))
app.include_router(finance.routes(user))
app.include_router(organisation_admin.routes(user))
app.include_router(notification_settings.routes(user))
app.include_router(messaging.routes())
app.include_router(partnerships.routes(user))


class Login(BaseModel):
    factor: str = Field(default="", max_length=128)
    login: str = Field(max_length=100)
    secret: str = Field(min_length=1, max_length=200)


def _limit_attempts(request: Request, login_name: str):
    bucket = "login:" + digest(request.client.host + "|" + login_name)
    with connect() as c:
        hits = c.execute(
            """insert into attempts values(%s,now(),1) on conflict(ip) do update set hits=case when attempts.since<now()-interval '15 minutes' then 1 else attempts.hits+1 end,since=case when attempts.since<now()-interval '15 minutes' then now() else attempts.since end returning hits""",
            (request.client.host,),
        ).fetchone()["hits"]
    check(hits <= 40, "Try again later", 429)
    with connect() as c:
        failures = c.execute(
            """insert into attempts values(%s,now(),1) on conflict(ip) do update
            set hits=case when attempts.since<now()-interval '15 minutes' then 1 else attempts.hits+1 end,
            since=case when attempts.since<now()-interval '15 minutes' then now() else attempts.since end
            returning hits""",
            (bucket,),
        ).fetchone()["hits"]
    check(failures <= 12, "Try again later", 429)
    return bucket


def beta_login(body: Login, request: Request, response: Response):
    """Public beta sign-in: only the fixed shared accounts, reusable every time."""
    bucket = _limit_attempts(request, body.login)
    with connect() as c:
        if body.login:
            account = public_demo.staff(body.login.strip(), body.secret, body.factor)
            check(account, "Invalid credentials", 401)
            person = c.execute(
                "select tenant,role from staff where login=%s and enabled for update",
                (account["login"],),
            ).fetchone()
            check(
                person
                and person["role"] == account["role"]
                and governance.permitted(c, person["tenant"]),
                "Invalid credentials",
                401,
            )
            login_name, patient = account["login"], None
        else:
            check(patient_access(), "Staff sign-in required", 401)
            if public_demo.patient(body.secret):
                row = c.execute(
                    """select id,tenant from patients where access_hash=%s
                    and consent not in ('Declined','Withdrawn') for update""",
                    (digest(body.secret),),
                ).fetchone()
            else:
                row = c.execute(
                    """select id,tenant from patients where access_hash=%s
                    and invitation_until>now()
                    and consent not in ('Declined','Withdrawn') for update""",
                    (digest(body.secret),),
                ).fetchone()
                if row:
                    c.execute(
                        "update patients set invitation_until=null,access_hash=%s where id=%s",
                        (digest(secrets.token_urlsafe(36)), row["id"]),
                    )
            check(row and governance.permitted(c, row["tenant"]), "Invalid code", 401)
            login_name, patient = None, row["id"]
        c.execute("delete from attempts where ip=%s", (bucket,))
        token = secrets.token_urlsafe(36)
        c.execute(
            "insert into sessions values(%s,%s,%s,now()+interval '8 hours')",
            (digest(token), login_name, patient),
        )
        response.set_cookie(
            COOKIE,
            token,
            httponly=True,
            secure=os.getenv("LOCAL_HTTP") != "1",
            samesite="strict",
            max_age=28800,
        )
    return True


@app.get("/api/beta")
def beta():
    if not public_demo.enabled():
        return {"public_demo": False}
    return {"public_demo": True, "credentials": public_demo.credentials()}


@app.post("/api/login")
def login(body: Login, request: Request, response: Response):
    if public_demo.enabled():
        return beta_login(body, request, response)
    bucket = "login:" + digest(request.client.host + "|" + body.login)
    with connect() as c:
        hits = c.execute(
            """insert into attempts values(%s,now(),1) on conflict(ip) do update set hits=case when attempts.since<now()-interval '15 minutes' then 1 else attempts.hits+1 end,since=case when attempts.since<now()-interval '15 minutes' then now() else attempts.since end returning hits""",
            (request.client.host,),
        ).fetchone()["hits"]
    check(hits <= 40, "Try again later", 429)
    with connect() as c:
        failures = c.execute(
            """insert into attempts values(%s,now(),1) on conflict(ip) do update
            set hits=case when attempts.since<now()-interval '15 minutes' then 1 else attempts.hits+1 end,
            since=case when attempts.since<now()-interval '15 minutes' then now() else attempts.since end
            returning hits""",
            (bucket,),
        ).fetchone()["hits"]
    check(failures <= 12, "Try again later", 429)
    with connect() as c:
        if body.login:
            s = c.execute("select * from staff where login=%s for update", (body.login,)).fetchone()
            val = password(body.secret, s["password"].split(":")[0] if s else "0" * 32)
            check(
                s and secrets.compare_digest(s["password"], val),
                "Invalid credentials",
                401,
            )
            check(
                s["enabled"] and (s["role"] == "platform" or governance.permitted(c, s["tenant"])),
                "Invalid credentials",
                401,
            )
            if not training() or s["require_factor"]:
                check(
                    c.execute(
                        "delete from factors where login=%s and hash=%s returning login",
                        (body.login, digest(body.factor)),
                    ).fetchone(),
                    "Invalid credentials",
                    401,
                )
            patient = None
        else:
            check(patient_access(), "Staff sign-in required", 401)
            r = c.execute(
                """select id,reusable_demo,tenant from patients where access_hash=%s
                  and ((reusable_demo and %s) or invitation_until>now())
                  and consent not in ('Declined','Withdrawn') and (not reusable_demo or %s) for update""",
                (digest(body.secret), training(), training()),
            ).fetchone()
            check(r and governance.permitted(c, r["tenant"]), "Invalid code", 401)
            patient = r["id"]
            if not (training() and r["reusable_demo"]):
                c.execute(
                    "update patients set invitation_until=null,access_hash=%s where id=%s",
                    (digest(secrets.token_urlsafe(36)), patient),
                )
        c.execute("delete from attempts where ip=%s", (bucket,))
        token = secrets.token_urlsafe(36)
        c.execute(
            "insert into sessions values(%s,%s,%s,now()+interval '8 hours')",
            (digest(token), body.login or None, patient),
        )
        response.set_cookie(
            COOKIE,
            token,
            httponly=True,
            secure=os.getenv("LOCAL_HTTP") != "1",
            samesite="strict",
            max_age=28800,
        )
    return True


@app.post("/api/logout")
def logout(request: Request, response: Response):
    with connect() as c:
        c.execute(
            "delete from sessions where token=%s",
            (digest(request.cookies.get(COOKIE, "")),),
        )
    response.delete_cookie(COOKIE)
    return True


class Invite(BaseModel):
    record_key: str = Field(default="", max_length=80)
    name: str = Field(min_length=2, max_length=70)
    language: Literal["English", "Kannada"]
    pharmacy: str = Field(default="", max_length=100)
    desk: str = Field(default="", max_length=100)


@app.post("/api/invite")
def invite(a: Invite, u=Depends(user)):
    check(
        u["role"] == "clinic" and a.language in ["English", "Kannada"],
        "Access denied",
        403,
    )
    code = secrets.token_urlsafe(20)
    with connect() as c:
        check(len(a.name.strip()) >= 2, "Check the name", 422)
        p = c.execute(
            "insert into patients(tenant,name,language,access_hash,invitation_until) values(%s,%s,%s,%s,now()+interval '15 minutes') returning id",
            (u["tenant"], a.name, a.language, digest(code)),
        ).fetchone()["id"]
        key = a.record_key.strip().casefold()
        check(key or training(), "Enter a clinic record number", 422)
        if key:
            check(
                c.execute(
                    "insert into record_keys values(%s,%s,%s) on conflict do nothing returning patient",
                    (u["tenant"], digest(u["tenant"] + "|" + key), p),
                ).fetchone(),
                "This record number already exists in your organisation.",
                409,
            )
        teams = c.execute(
            """select d.pharmacy,d.desk from delivery_partners d join staff s on s.login=d.pharmacy and s.enabled
         join staff x on x.login=d.desk and x.enabled where d.active and d.tenant=%s and (%s='' or d.pharmacy=%s) and (%s='' or d.desk=%s)
         and (%s or exists(select 1 from partnerships k join organisations o on o.name=k.partner and o.state='approved'
             where (k.tenant,k.pharmacy,k.desk)=(d.tenant,d.pharmacy,d.desk))) for share of d""",
            (u["tenant"], a.pharmacy, a.pharmacy, a.desk, a.desk, training()),
        ).fetchall()
        check(len(teams) == 1, "Choose one active pharmacy and assigned delivery desk.")
        for role, chosen in [
            ("clinic", u["login"]),
            ("pharmacy", teams[0]["pharmacy"]),
            ("ops", teams[0]["desk"]),
        ]:
            people = c.execute(
                """select s.login from staff s join care_memberships m on m.login=s.login and m.role=s.role where m.tenant=%s and s.role=%s and s.enabled and m.active and (%s='' or s.login=%s)""",
                (u["tenant"], role, chosen, chosen),
            ).fetchall()
            check(len(people) == 1, "Choose a valid pharmacy and check the assigned delivery desk.")
            c.execute(
                "insert into assignments(tenant,patient,role,login,granted_by) values(%s,%s,%s,%s,%s)",
                (u["tenant"], p, role, people[0]["login"], u["login"]),
            )
        event(c, p, u["login"], "Invitation created")
        return dict(id=p, code=code)


class Reissue(BaseModel):
    identity_checked: Literal[True]


@app.post("/api/{p}/recover")
def recover(p: int, verification: Reissue, u=Depends(user)):
    check(u["role"] == "clinic", "Access denied", 403)
    with connect() as c:
        r = lock(c, u, p)
        check(
            not (
                public_demo.enabled()
                and secrets.compare_digest(r["access_hash"], digest(public_demo.PATIENT_CODE))
            ),
            "Shared beta patient code cannot be changed.",
            403,
        )
        check(r["consent"] in ("Pending", "Active") and not r["reusable_demo"])
        code = secrets.token_urlsafe(24)
        c.execute("delete from sessions where patient=%s", (p,))
        c.execute(
            "update patients set access_hash=%s,invitation_until=now()+interval '15 minutes' where id=%s",
            (digest(code), p),
        )
        event(c, p, u["login"], "Access reissued after identity check")
        return {"code": code}


@app.post("/api/{p}/upload")
def upload(p: int, version: int, file: UploadFile, u=Depends(user)):
    check(u["role"] == "clinic", "Access denied", 403)
    with connect() as c:
        check(lock(c, u, p)["consent"] == "Active")
    try:
        raw = file.file.read(4000001)
        check(len(raw) <= 4000000, "File too large", 413)
        doc = scan(raw)
    except (
        OSError,
        ValueError,
        subprocess.SubprocessError,
        Image.DecompressionBombError,
    ):
        raise HTTPException(400, "Use a clear PNG or JPEG below 4 MB and 8 MP")
    with connect() as c:
        return change(c, u, p, Action(op="upload", version=version), doc)


@app.get("/api/{p}/image")
def image(p: int, version: int, request: Request, u=Depends(user)):
    check(u["role"] in ["pharmacy", "clinic"], "Access denied", 403)
    with connect() as c:
        r = lock(c, u, p)
        check(r["consent"] == "Active" and 0 < version <= r["version"])
        if not training():
            check(
                c.execute(
                    "select 1 from image_grants where patient=%s and token=%s and valid_until>now()",
                    (p, digest(request.cookies.get(COOKIE, ""))),
                ).fetchone(),
                "Reopen the case to view this document",
                403,
            )
        event(c, p, u["login"], f"Viewed document v{version}")
        data = documents.preview(c, p, version)
        check(data, "Document unavailable", 404)
        return Response(data, media_type="image/png")


@app.post("/api/{p}/action")
def action(p: int, a: Action, u=Depends(user)):
    check(u["role"] != "ops", "Use the versioned parcel command.", 403)
    with connect() as c:
        return change(c, u, p, a)


@app.post("/api/holds/{order}/quarantine")
def close_hold(order: int, u=Depends(user)):
    with connect() as c:
        quarantine(c, u, order)
    return True


class Directory(BaseModel):
    q: str = Field(max_length=100)
    before: int = Field(default=2147483647, gt=0, le=2147483647)


@app.post("/api/directory")
def directory(body: Directory, u=Depends(user)):
    check(u["role"] in ("clinic", "pharmacy"), "Access denied", 403)
    return workspace(u, body.before, body.q.strip())


@app.get("/api/work")
def work(u=Depends(user), before: int = 2147483647, offset: int = 0):
    check(0 <= offset <= 100000, "Invalid page", 422)
    return workspace(u, before, "", offset)


def workspace(u, before, query, offset=0):
    if u["role"] in ("platform", "org_admin"):
        return dict(user=u, patients=[], virtual_finance=finance.enabled())
    with connect() as c:
        role = u["role"]
        if role == "ops":
            orders = c.execute(
                """select o.id,o.status,o.slot,o.quantity,o.owner,o.next_step from orders o
                join items i on o.item=i.id join patients p on i.patient=p.id
                join delivery_scope ds on ds.tenant=p.tenant and ds.patient=p.id
                join parcels z on z.order_id=o.id and z.parent is null
                where p.tenant=%s and ds.desk=%s and p.consent='Active'
                and o.status in ('Packed','In transit','Failed','Delivered','On hold') order by (o.status='Delivered'),o.id desc limit 100 offset %s""",
                (u["tenant"], u["login"], offset),
            ).fetchall()
            parcels.attach(c, orders, True)
            region = c.execute(
                "select service_areas from organisations where name=%s", (u["tenant"],)
            ).fetchone()
            from delivery_text import AREAS

            return dict(
                user=u,
                orders=orders,
                patients=[],
                virtual_finance=finance.enabled(),
                areas=region["service_areas"] if region else list(AREAS),
                has_more=len(orders) == 100,
                delivery_summary=c.execute(
                    """select count(*) filter(where o.status='Packed') packed,
                       count(*) filter(where o.status='In transit') moving,
                       count(*) filter(where o.status='Failed') failed,
                       count(*) filter(where o.status='Delivered') delivered,
                       count(*) filter(where o.status='On hold') held
                       from orders o join items i on i.id=o.item join patients p on p.id=i.patient
                       join delivery_scope ds on ds.patient=p.id and ds.tenant=p.tenant
                       where p.tenant=%s and ds.desk=%s and p.consent='Active'""",
                    (u["tenant"], u["login"]),
                ).fetchone(),
            )
        patients = c.execute(
            """select p.id,name,language,consent,messaging,reusable_demo,(%s and access_hash=%s) protected_code,(%s and exists(select 1 from access_requests z where z.patient=p.id and z.resolved is null)) requested,p.version,review,note,callback,d.expires,d.recalled,exists(select 1 from orders o join items i on i.id=o.item where i.patient=p.id and o.status='Reserved') as reserved from patients p left join documents d on p.id=d.patient and p.version=d.version where p.tenant=%s and p.id<%s and (strpos(lower(p.name),lower(%s))>0 or p.id::text=%s) and (p.id=%s or (%s and exists(select 1 from assignments a where a.patient=p.id and a.login=%s))) and (%s or (consent='Active' and exists(select 1 from delivery_scope ds where ds.tenant=p.tenant and ds.patient=p.id and ds.pharmacy=%s))) order by p.id desc limit 100""",
            (
                public_demo.enabled(),
                digest(public_demo.PATIENT_CODE),
                role == "clinic",
                u["tenant"],
                before,
                query,
                query.upper().removeprefix("ML-").lstrip("0"),
                u["patient"],
                role != "patient",
                u["login"],
                role != "pharmacy",
                u["login"],
            ),
        ).fetchall()
        stock = (
            c.execute(
                """select s.sku,s.qty,s.price,m.name from stock s left join medicine_catalogue m using(tenant,sku)
                where s.tenant=%s and coalesce(m.active,true) order by s.sku""",
                (inventory.home(u),),
            ).fetchall()
            if role == "pharmacy"
            else []
        )
        pharmacies = (
            [
                x["login"]
                for x in c.execute(
                    "select s.login from staff s join care_memberships m on m.login=s.login and m.role=s.role where m.tenant=%s and m.active and s.enabled and s.role='pharmacy' and exists(select 1 from delivery_partners d join staff x on x.login=d.desk and x.enabled where d.tenant=m.tenant and d.pharmacy=s.login and active) order by login",
                    (u["tenant"],),
                )
            ]
            if role == "clinic"
            else []
        )
        holds = (
            c.execute(
                """select o.id,o.quantity-o.delivered as outstanding,o.next_step
            from orders o join items i on i.id=o.item join assignments a on a.patient=i.patient
                join delivery_scope ds on ds.patient=i.patient and ds.tenant=a.tenant
                where a.tenant=%s and a.login=%s and a.role='pharmacy' and o.status='On hold'
            order by o.id limit 100""",
                (u["tenant"], u["login"]),
            ).fetchall()
            if role == "pharmacy"
            else []
        )
        summary = c.execute(
            """select count(*) total,count(*) filter(where p.review='Verified') verified,
               count(*) filter(where p.callback or d.recalled or p.review in ('Clarification','Needs upload','Expired','Rejected','Recalled')) attention,
               count(*) filter(where exists(select 1 from orders o join items i on i.id=o.item where i.patient=p.id and o.status='Reserved')) to_pack
               from patients p left join documents d on d.patient=p.id and d.version=p.version
               where p.tenant=%s and (p.id=%s or exists(select 1 from assignments a where a.patient=p.id and a.login=%s))
               and (%s<>'pharmacy' or (p.consent='Active' and exists(select 1 from delivery_scope ds where ds.patient=p.id and ds.pharmacy=%s)))""",
            (u["tenant"], u["patient"], u["login"], role, u["login"]),
        ).fetchone()
        return dict(
            user=u,
            virtual_finance=finance.enabled(),
            summary=summary,
            pharmacy_summary=inventory.dashboard(c, u) if role == "pharmacy" else None,
            fees={
                key: finance.rules(c, u["tenant"])[key]
                for key in ("delivery_paise", "platform_paise")
            }
            if finance.enabled()
            else {"delivery_paise": 0, "platform_paise": 0},
            patients=patients,
            stock=stock,
            pharmacies=pharmacies,
            delivery_teams=c.execute(
                """select d.pharmacy,d.desk from delivery_partners d
                   join staff p on p.login=d.pharmacy and p.enabled
                   join staff x on x.login=d.desk and x.enabled
                   where d.tenant=%s and d.active order by d.pharmacy,d.desk""",
                (u["tenant"],),
            ).fetchall()
            if role == "clinic"
            else [],
            holds=holds,
            delivery_review=parcels.reviews(c, u),
            differences=len(reconcile(c, u["tenant"])) if role == "pharmacy" else 0,
        )


@app.get("/api/{p}/details")
def details(p: int, request: Request, u=Depends(user)):
    check(u["role"] != "ops", "Access denied", 403)
    with connect() as c:
        r = lock(c, u, p)
        check(r["consent"] == "Active" or u["role"] != "pharmacy", "Access denied", 403)
        if u["role"] in ("clinic", "pharmacy") and r["consent"] == "Active" and not training():
            c.execute(
                """insert into image_grants values(%s,%s,now()+interval '2 minutes')
                on conflict(token,patient) do update set valid_until=excluded.valid_until""",
                (digest(request.cookies.get(COOKIE, "")), p),
            )
        items = c.execute(
            "select * from items where patient=%s and version=%s order by id",
            (p, r["version"]),
        ).fetchall()
        orders = c.execute(
            "select o.id,o.cycle,o.quantity,o.amount,o.status,o.slot,o.batch,o.expiry,o.delivered,o.owner,o.next_step,o.reason,i.sku from orders o join items i on i.id=o.item where patient=%s order by o.id desc",
            (p,),
        ).fetchall()
        events = (
            c.execute(
                "select action,created from events where patient=%s order by id desc limit 25",
                (p,),
            ).fetchall()
            if u["role"] != "patient"
            else []
        )
        partner = (
            u["role"] in ("clinic", "pharmacy")
            and r["consent"] == "Active"
            and delivery_contacts.scope(c, u["tenant"], p, False)
        )
        if partner:
            parcels.attach(c, orders)
            if u["role"] == "pharmacy":
                lots = {
                    lot["order_id"]: lot
                    for lot in c.execute(
                        """select order_id,batch reserved_batch,expiry reserved_expiry
                 from lot_reservations join stock_lots using(tenant,sku,batch) where order_id=any(%s) and not released""",
                        ([o["id"] for o in orders],),
                    )
                }
                for o in orders:
                    o.update(lots.get(o["id"], {}))
        messages = c.execute(
            "select body,sent,state from outbox where patient=%s and parcel_event is null and sent is not null order by id desc limit 8",
            (p,),
        ).fetchall()
        doc = (
            c.execute(
                "select extracted from documents where patient=%s and version=%s",
                (p, r["version"]),
            ).fetchone()
            if u["role"] == "pharmacy"
            else None
        )
        return dict(
            delivery_contact=delivery_contacts.public(delivery_contacts.contact(c, p))
            if partner and u["role"] == "clinic"
            else None,
            requests=c.execute(
                "select id,kind from access_requests where patient=%s and resolved is null", (p,)
            ).fetchall()
            if u["role"] == "clinic"
            else [],
            versions=c.execute(
                "select version,decision,reason,decided_at,reviewer from documents where patient=%s order by version desc",
                (p,),
            ).fetchall()
            if u["role"] != "patient" and r["consent"] == "Active"
            else [],
            items=items,
            orders=orders,
            events=events,
            messages=messages,
            doc=doc,
            version=r["version"],
            today=today_in_pilot(c).isoformat(),
        )


@app.post("/api/control/payment-callback")
async def payment_callback(request: Request):
    from starlette.concurrency import run_in_threadpool

    import providers

    check(training() and bool(os.getenv("TEST_PAYMENT_SECRET")), "Unavailable", 404)
    raw = await request.body()
    return await run_in_threadpool(
        providers.receive,
        raw,
        request.headers.get("x-razorpay-signature", ""),
        request.headers.get("x-razorpay-event-id", ""),
        os.environ["TEST_PAYMENT_SECRET"].encode(),
    )


@app.get("/api/live")
def live():
    return {"alive": True}


@app.get("/api/health")
def health():
    with connect() as c:
        row = c.execute("""select exists(select 1 from heartbeat where last_seen>now()-interval '90 seconds') ok,
          count(*) filter(where state in ('failed','dead','unknown')) failures,
          coalesce(extract(epoch from now()-min(created) filter(where state in ('queued','leased','retry')))::int,0) oldest_seconds from outbox""").fetchone()
        if not row["ok"]:
            raise HTTPException(503, "Worker heartbeat missing")
    return {"ready": True, "queue_age": row["oldest_seconds"], "failures": row["failures"]}


app.mount(
    "/",
    StaticFiles(directory=Path(__file__).resolve().parent / "dist", html=True, check_dir=False),
)
