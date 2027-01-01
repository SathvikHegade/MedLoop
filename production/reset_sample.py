"""Reset the public beta sample data. Private operator command; requires PUBLIC_DEMO=1.

Run with the public beta database connection settings in the private environment:
    python reset_sample.py

The command refuses to run unless PUBLIC_DEMO=1, the mode is staging or test,
and the database holds no other organisations, administrators or patients.
"""

import hashlib
import io
import secrets
import sys
from datetime import timedelta
from uuid import uuid4

from PIL import Image, ImageDraw, ImageFont

import public_demo
from db import account, connect, digest, init
from diagnostics import configure
from inventory import StockEntry, adjust
from service import Action, change, tick
from settings import mode, validate

STOCK = (
    ("ML-001", "Metformin 500 mg", 120, 60, "BETA-2601"),
    ("ML-002", "Amlodipine 5 mg", 150, 60, "BETA-2602"),
    ("ML-003", "Atorvastatin 10 mg", 200, 40, "BETA-2603"),
)


def sample_document():
    lines = [
        "SAMPLE CLINIC   /   SAMPLE DATA ONLY",
        "Synthetic supply record",
        "ML-001     30 days     3 left",
        "ML-002     45 days     18 left",
    ]
    image = Image.new("RGB", (780, 420), "white")
    draw = ImageDraw.Draw(image)
    for index, text in enumerate(lines):
        draw.text((35, 40 + index * 85), text, fill="#123931", font=ImageFont.load_default(size=32))
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    raw = buffer.getvalue()
    return raw, "\n".join(lines), raw


def foreign_data(c):
    return c.execute(
        """select (select count(*) from organisations where name not in (%s,%s))
        + (select count(*) from staff where tenant<>%s or role in ('platform','org_admin'))
        + (select count(*) from patients where tenant<>%s) n""",
        (public_demo.TENANT, public_demo.PHARMACY, public_demo.TENANT, public_demo.TENANT),
    ).fetchone()["n"]


def wipe(c):
    names = [
        row["tablename"]
        for row in c.execute(
            """select tablename from pg_tables where schemaname=current_schema()
            and tablename<>'migrations'"""
        ).fetchall()
    ]
    if names:
        c.execute(
            "truncate table "
            + ",".join('"' + name.replace('"', '""') + '"' for name in names)
            + " restart identity cascade"
        )


def reset():
    validate()
    if not public_demo.enabled():
        raise RuntimeError("Set PUBLIC_DEMO=1 before resetting public beta sample data")
    if mode() not in ("staging", "test"):
        raise RuntimeError("Public beta sample data requires a separate managed database")
    init()
    with connect() as c:
        if foreign_data(c):
            raise RuntimeError(
                "This database holds other organisations, staff or patients. "
                "Use a separate database for the public beta."
            )
        wipe(c)
    init()
    tenant = public_demo.TENANT
    logins = {item["role"]: item["login"] for item in public_demo.ACCOUNTS}
    raw, text, original = sample_document()
    with connect() as c:
        today = c.execute("select current_date d").fetchone()["d"]
        c.execute(
            """insert into organisations(name,kind,contact,address,representative,registration,
            licence,proof,proof_hash,state,revision)
            values(%s,'clinic','clinic@example.test','Sample address, Bengaluru',
            'Sample representative','SAMPLE-BETA-1','',%s,%s,'approved',1)""",
            (tenant, raw, hashlib.sha256(raw).hexdigest()),
        )
        c.execute(
            """insert into organisations(name,kind,contact,address,representative,registration,
            licence,proof,proof_hash,state,revision)
            values(%s,'pharmacy','pharmacy@example.test','Sample address, Bengaluru',
            'Sample representative','SAMPLE-BETA-2','SAMPLE-PHARM-1',%s,%s,'approved',1)""",
            (public_demo.PHARMACY, raw, hashlib.sha256(raw).hexdigest()),
        )
        for item in public_demo.ACCOUNTS:
            account(c, tenant, item["role"], item["login"], item["password"])
        c.execute(
            "insert into delivery_partners(tenant,pharmacy,desk,active) values(%s,%s,%s,true)",
            (tenant, logins["pharmacy"], logins["ops"]),
        )
        c.execute(
            """insert into partnerships(tenant,pharmacy,desk,partner,approved_by)
            values(%s,%s,%s,%s,%s)""",
            (tenant, logins["pharmacy"], logins["ops"], public_demo.PHARMACY, logins["clinic"]),
        )
        for sku, name, price, qty, _ in STOCK:
            c.execute(
                "insert into stock(tenant,sku,qty,price) values(%s,%s,%s,%s)",
                (tenant, sku, qty, price),
            )
            c.execute(
                """insert into medicine_catalogue(tenant,sku,name,pack_size,unit,active,revision,changed_by)
                values(%s,%s,%s,30,'tablets',true,1,%s)""",
                (tenant, sku, name, logins["pharmacy"]),
            )
    pharmacy = dict(tenant=tenant, role="pharmacy", login=logins["pharmacy"], patient=None)
    with connect() as c:
        today = c.execute("select current_date d").fetchone()["d"]
        for sku, _, _, qty, batch in STOCK:
            adjust(
                c,
                pharmacy,
                StockEntry(
                    key=uuid4(),
                    sku=sku,
                    batch=batch,
                    expiry=today + timedelta(days=180),
                    delta=qty,
                    minimum=5,
                    reason="opening",
                ),
            )

    def actor(role, p):
        return dict(
            tenant=tenant,
            role=role,
            login="patient" if role == "patient" else logins[role],
            patient=p if role == "patient" else None,
        )

    def new_patient(name, code=None):
        with connect() as c:
            p = c.execute(
                """insert into patients(tenant,name,language,access_hash)
                values(%s,%s,'English',%s) returning id""",
                (tenant, name, digest(code or secrets.token_urlsafe(24))),
            ).fetchone()["id"]
            for role, login in (
                ("clinic", logins["clinic"]),
                ("pharmacy", logins["pharmacy"]),
                ("ops", logins["ops"]),
            ):
                c.execute(
                    """insert into assignments(tenant,patient,role,login,granted_by)
                values(%s,%s,%s,%s,'beta sample')""",
                    (tenant, p, role, login),
                )
        return p

    def act(role, p, op, **kw):
        document = kw.pop("document", None)
        with connect() as c:
            return change(c, actor(role, p), p, Action(op=op, **kw), document)

    offered = new_patient(public_demo.PATIENT_NAME, public_demo.PATIENT_CODE)
    waiting = new_patient("Ravi Kumar")
    reviewing = new_patient("Anita Das")
    for p in (offered, waiting, reviewing):
        act("patient", p, "consent", version=0, messaging=True)
    act("clinic", offered, "upload", version=0, document=(raw, text, original))
    act(
        "pharmacy",
        offered,
        "approve",
        version=1,
        expiry=today + timedelta(days=90),
        lines=[
            dict(sku="ML-001", days=30, remaining=3),
            dict(sku="ML-002", days=45, remaining=18),
        ],
    )
    act("clinic", reviewing, "upload", version=0, document=(raw, text, original))
    tick()
    return (
        "Sample data reset: 1 clinic, 1 pharmacy, 1 delivery account and 3 sample patients. "
        "Use the sign-in details shown in the app bar."
    )


if __name__ == "__main__":
    configure("operator")
    try:
        print(reset())
    except (RuntimeError, ValueError, OSError) as error:
        print("Reset failed: " + str(error), file=sys.stderr)
        sys.exit(1)
    except Exception:
        print("Reset failed. Check the private operator configuration.", file=sys.stderr)
        sys.exit(1)
