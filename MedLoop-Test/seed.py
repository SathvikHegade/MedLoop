import datetime
import io

from PIL import Image, ImageDraw, ImageFont

from db import account, connect, digest, init, os
from flows import scan
from service import Action, change, tick


def sample():
    im = Image.new("RGB", (780, 420), "white")
    draw = ImageDraw.Draw(im)
    for j, text in enumerate(
        [
            "DEMO CLINIC     /     SAMPLE ONLY",
            "Synthetic supply record",
            "ML-001     30 days     3 left",
            "ML-002     45 days     18 left",
        ]
    ):
        draw.text(
            (35, 40 + j * 85),
            text,
            fill="#123931",
            font=ImageFont.load_default(size=32),
        )
    b = io.BytesIO()
    im.save(b, format="PNG")
    return b.getvalue()


def seed(secret):
    from settings import training

    if not training():
        raise RuntimeError("Seeding requires training mode")
    init()
    tenant = "Indiranagar"
    with connect() as c:
        existing = c.execute("select 1 from staff where tenant=%s", (tenant,)).fetchone()
        for login, role, org in (
            ("platform", "platform", "Training platform"),
            ("manager", "org_admin", tenant),
        ):
            if not c.execute("select 1 from staff where login=%s", (login,)).fetchone():
                account(c, org, role, login, secret)
                c.execute(
                    "update staff set verified_email=%s where login=%s",
                    (login + "@admin.example.test", login),
                )
        if existing:
            allow_sample_partner(c, tenant)
            return
        for role in ["clinic", "pharmacy", "ops"]:
            account(c, tenant, role, role, secret)
        allow_sample_partner(c, tenant)
        for j in range(1, 5):
            c.execute("insert into stock values(%s,%s,20,%s)", (tenant, f"ML-00{j}", 120 * j))
        doc = scan(sample())
        for j, name in enumerate(
            [
                "Meera Rao",
                "Ravi Kumar",
                "Anita Das",
                "Vijay Nair",
                "Kavya R",
                "Arun Shah",
                "Nisha Pai",
                "Dev Iyer",
            ]
        ):
            p = c.execute(
                "insert into patients(tenant,name,language,access_hash) values(%s,%s,'English',%s) returning id",
                (tenant, name, digest(secret + str(j))),
            ).fetchone()["id"]

            c.execute("update patients set reusable_demo=true where id=%s", (p,))
            c.execute(
                """insert into assignments(tenant,patient,login,role,granted_by)
              select tenant,%s,login,role,'clinic' from staff where tenant=%s and login=role""",
                (p, tenant),
            )

            def act(role, op, v, **kw):
                return change(
                    c,
                    dict(tenant=tenant, role=role, login=role, patient=p),
                    p,
                    Action(op=op, version=v, **kw),
                    doc,
                )

            if j == 1:
                continue
            act("patient", "consent", 0, messaging=True)
            if j == 3:
                continue
            act("clinic", "upload", 0)
            if j in [2, 7]:
                continue
            if j == 4:
                act("pharmacy", "clarify", 1, text="Please provide a clearer copy.")
                continue
            act(
                "pharmacy",
                "approve",
                1,
                expiry=datetime.date.today() + datetime.timedelta(days=90),
                lines=[
                    dict(sku="ML-001", days=30, remaining=3),
                    dict(sku="ML-002", days=45, remaining=18),
                ],
            )
    tick()


def allow_sample_partner(c, tenant):
    c.execute(
        """insert into delivery_partners(tenant,pharmacy,desk,active)
        select s.tenant,s.login,d.login,true from staff s join staff d using(tenant)
        where s.tenant=%s and s.role='pharmacy' and s.login='pharmacy' and d.role='ops' and d.login='ops'
        on conflict do nothing""",
        (tenant,),
    )


if __name__ == "__main__":
    from diagnostics import configure

    configure("init")
    seed(os.environ["DEMO_SECRET"])
