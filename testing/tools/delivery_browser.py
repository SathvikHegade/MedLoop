"""Keyboard-only delivery rehearsal with a new synthetic fixture in existing training DB."""

import os
import secrets
import sys
import time
import traceback
from datetime import date, datetime, timedelta, timezone

from access_browser import button, docker, launch, private, root
from playwright.sync_api import sync_playwright

# Precondition only. The earlier refill is confirmed directly by the test fixture.
# No patient session, patient pages or patient browser context are created.
FIXTURE = """
from db import connect,digest
from service import change,Action,tick
from seed import sample,scan
import secrets,datetime
tenant='Indiranagar'
def act(role,op,version,**fields):
    change(c,dict(tenant=tenant,role=role,login=role,patient=p),p,Action(op=op,version=version,**fields),doc)
with connect() as c:
    doc=scan(sample())
    p=c.execute("insert into patients(tenant,name,language,access_hash) values(%s,'Delivery fixture','English',%s) returning id",(tenant,digest(secrets.token_hex(24)))).fetchone()['id']
    c.execute("insert into assignments(tenant,patient,login,role,granted_by) select tenant,%s,login,role,'clinic' from staff where tenant=%s and login=role",(p,tenant))
    act('patient','consent',0,messaging=False)
    act('clinic','upload',0)
    act('pharmacy','approve',1,expiry=datetime.date.today()+datetime.timedelta(days=90),lines=[dict(sku='ML-001',days=30,remaining=3)])
tick()
with connect() as c:
    i=c.execute("select id,cycle from items where patient=%s and status='Offered'",(p,)).fetchone()
    act('patient','confirm',1,item=i['id'],cycle=i['cycle'])
    print(p)
"""


def layout(page, field):
    for width in (390, 820, 1440):
        page.set_viewport_size({"width": width, "height": 900})
        field.focus()
        page.keyboard.press("Tab")
        assert page.evaluate("""() => document.activeElement !== document.body &&
            document.documentElement.scrollWidth <= innerWidth &&
            [...document.querySelectorAll('dialog[open]')].every(d=>d.scrollWidth<=d.clientWidth+1)""")
        page.keyboard.press("Shift+Tab")
        assert field.evaluate("e=>e===document.activeElement")


def run(browser):
    cfg = launch.settings(False, root)
    url = "http://127.0.0.1:" + cfg["MEDLOOP_PORT"] + "/"
    assert os.environ.get("DELIVERY_DISPOSABLE") == "yes"
    assert url == os.environ["MEDLOOP_URL"]
    assert docker("port", "api", "8000") == "127.0.0.1:" + cfg["MEDLOOP_PORT"]
    assert private("import os;print(os.environ['ACCOUNT_ORIGIN'])") == url[:-1]
    p = int(private(FIXTURE))
    errors = []
    mobile = "+91000000" + f"{secrets.randbelow(10000):04d}"

    def staff(role):
        page = browser.new_page(viewport={"width": 390, "height": 900})
        page.set_default_timeout(13000)
        page.on("dialog", lambda d: d.accept())
        page.on("pageerror", lambda _: errors.append(True))
        page.on(
            "framenavigated",
            lambda frame: errors.append(True) if "#simulator" in frame.url else None,
        )
        page.goto(url + "#staff")
        page.locator("[name=login]").fill(role)
        password = page.locator("[name=secret]")
        password.fill(cfg["DEMO_SECRET"])
        password.press("Enter")
        if role != "ops":
            page.locator("button.record").filter(has_text=f"ML-{p:04}").press("Enter")
        return page

    clinic = staff("clinic")
    contact = clinic.locator(".parcel-contact")
    contact.locator("summary").press("Enter")
    layout(clinic, contact.locator("[name=mobile]"))
    for channel in ("sms", "whatsapp"):
        contact.locator("[name=mobile]").fill(mobile)
        contact.locator("[name=channel]").press("Home" if channel == "sms" else "End")
        contact.locator("[name=requested]").press("Space")
        button(contact, "Send verification code").press("Enter")
        field = contact.locator("[name=code]")
        field.wait_for()
        code = private(f"""
from delivery_contacts import directory,route
print((directory()/(route('Indiranagar',{mobile!r})+'.{channel}')).read_text())
""")
        field.fill(code)
        field.press("Enter")
        field.wait_for(state="hidden")
        contact.get_by_text("Channel verified.", exact=False).wait_for()
    for ch in ("sms", "whatsapp"):
        contact.locator(f"[name={ch}]").press("Space")
    button(contact, "Save delivery choices").press("Enter")
    contact.get_by_text("Delivery choices saved.").wait_for()
    print("Clinic keyboard and separate delivery choices passed", flush=True)
    pharmacy = staff("pharmacy")
    form = pharmacy.locator("form").filter(has_text="Approve & pack")
    form.locator("[name=text]").fill("Sample")
    form.locator("[name=expiry]").fill(str(date.today() + timedelta(days=90)))
    layout(pharmacy, form.locator("[name=text]"))
    button(form, "Approve & pack").press("Enter")
    pharmacy.get_by_text("Packed", exact=True).first.wait_for()
    ref = private(f"""
from db import connect
with connect() as c:
    print(c.execute("select ref from parcels where patient=%s",({p},)).fetchone()['ref'])
""")
    assert ref.startswith("ML-")
    ops = staff("ops")
    card = ops.locator("article").filter(has_text=ref)
    area = card.locator(".parcel select").first
    area.press("Home")
    area.press("ArrowDown")
    assert area.input_value() == "Indiranagar"
    layout(ops, area)
    print("D08 clinic, pharmacy and dispatch forms at 390/820/1440 passed", flush=True)
    seen = datetime.now(timezone(timedelta(hours=5, minutes=30))) - timedelta(minutes=1)
    eta = seen + timedelta(minutes=30)
    for key, value in [("observed", seen), ("eta", eta)]:
        card.locator(f"[name={key}]").fill(value.strftime("%Y-%m-%dT%H:%M"))
    card.locator("[name=confirmed]").press("Space")
    try:
        docker("stop", "worker")
        button(card, "Dispatch").press("Enter")
        button(card, "Mark delivered").wait_for()
    finally:
        docker("start", "worker")

    def check_pair():
        return (
            private(f"""
from db import connect
with connect() as c:
    assert not c.execute("select 1 from sessions where patient=%s",({p},)).fetchone()
    records=c.execute("select m.channel,m.content from parcel_inbox m join outbox o on o.id=m.job join parcel_events e on e.id=o.parcel_event where e.ref=%s and e.kind='dispatch'",({ref!r},)).fetchall()
    if records:
        expected="MedLoop {ref}. Out for delivery. Last reported near Indiranagar, {seen:%d/%m %H:%M} IST. Estimated arrival {eta:%d/%m %H:%M} IST."
        assert all(r['content']==expected for r in records)
        assert len(records)<=2
        if len(records)==2:
            assert sorted(r['channel'] for r in records)==['sms','whatsapp']
            print('ok')
""")
            == "ok"
        )

    for _ in range(20):
        if check_pair():
            break
        time.sleep(1)
    else:
        raise AssertionError("Delivery deadline")
    print("D01 exact dual-channel content and no patient session passed", flush=True)
    docker("restart", "worker")
    time.sleep(12)
    assert check_pair()
    print("D04 queued during stop, restart and second drain without duplicates passed", flush=True)
    button(card, "Mark delivered").press("Enter")
    card.get_by_text("Delivered", exact=True).wait_for()
    assert not errors
    print("D06 final state and navigation checks passed", flush=True)


if __name__ == "__main__":
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(channel="chrome")
            run(browser)
            browser.close()
    except Exception as exc:
        lines = [
            t.lineno for t in traceback.extract_tb(exc.__traceback__) if t.filename == __file__
        ]
        sys.exit(f"Delivery check stopped safely. {type(exc).__name__} at lines {lines}")
