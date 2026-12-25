r"""Narrated, visible RC4 rehearsal. Run from a disposable local training directory.

    ..\.venv\Scripts\python.exe -B tools\live_demo.py --step

Remove --step for automatic pacing. Close Chrome to finish. The only writes are
ordinary UI actions on a fresh fictional application and case, including one
stock reservation. Keep this tool outside production images.
"""

import argparse
import html
import json
import re
import secrets
import sys
import time
import traceback
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from access_browser import button, docker, field, finish, launch, mailbox, private, root, sign
from playwright.sync_api import Error, sync_playwright

IST = timezone(timedelta(hours=5, minutes=30))
TENANT = "Indiranagar"
CHANNELS = ("sms", "whatsapp")


def ensure(ok, reason):
    if not ok:
        raise CheckFailed(reason)


class CheckFailed(Exception):
    """Only static descriptions may reach the console."""


def preflight():
    ensure(__debug__, "Run without Python optimisation so training checks remain active.")
    ensure(Path.cwd().resolve() == root, "Start from the selected training folder.")
    cfg = launch.settings(False, root)
    origin = "http://127.0.0.1:" + cfg["MEDLOOP_PORT"]
    ensure(docker("port", "api", "8000") == origin[7:], "Check the local Docker port.")
    ready = private(f"""
import os
from settings import training
print(training() and os.environ.get('ACCOUNT_ORIGIN')=={origin!r}
      and bool(os.environ.get('ACCOUNT_INBOX'))
      and all(os.environ.get(k)=='simulate' for k in ('DELIVERY_SMS','DELIVERY_WHATSAPP')))
""")
    ensure(ready == "True", "Requires local training mail and both simulated transports.")
    launch.ready(origin + "/")
    return origin + "/", cfg["DEMO_SECRET"]


def pause():
    time.sleep(3.2)


def show(locator):
    locator.wait_for()
    locator.scroll_into_view_if_needed()
    pause()


def wait_for(read):
    end = time.monotonic() + 65
    while True:
        result = read()
        if result:
            return result
        if time.monotonic() >= end:
            raise CheckFailed("The expected worker result did not arrive in time.")
        time.sleep(2)


def open_section(section):
    if not section.evaluate("node=>node.open"):
        section.locator("summary").first.click()


def as_json(page, path):
    response = page.request.get(path, max_redirects=0)
    ensure(response.ok, "The signed-in workspace could not load this record.")
    return response.json()


def explain_error(exc):
    if isinstance(exc, CheckFailed):
        return str(exc)
    frames = [f.lineno for f in traceback.extract_tb(exc.__traceback__) if f.filename == __file__]
    return f"{type(exc).__name__} at rehearsal lines {frames}"


class Tour:
    def __init__(self, browser, url, secret):
        self.browser = browser
        self.url = url
        self.secret = secret
        self.nonce = secrets.token_hex(5)
        self.name = "Training Case " + self.nonce
        self.address = "training-" + self.nonce + "@example.test"
        self.errors = 0

    def on_error(self, _):
        self.errors += 1

    def page(self, route=""):
        page = self.browser.new_page(
            viewport={"width": 1260, "height": 795},
            accept_downloads=False,
            locale="en-IN",
            timezone_id="Asia/Kolkata",
            service_workers="block",
        )
        page.set_default_timeout(20000)
        page.set_default_navigation_timeout(30000)
        page.on("pageerror", self.on_error)
        page.on("dialog", lambda d: d.accept() if d.type == "confirm" else d.dismiss())
        page.route(
            "**/*", lambda r: r.continue_() if r.request.url.startswith(self.url) else r.abort()
        )
        # Obscure one-use codes on the shared display, without changing their values.
        page.add_init_script("""
          new MutationObserver(() => {
            document.querySelectorAll('.review ol li, dialog code').forEach(node => {
              if (!node.style.filter) node.style.filter = 'blur(12px)';
            });
          }).observe(document, {childList:true, subtree:true});
        """)
        page.goto(self.url + route)
        page.bring_to_front()
        return page

    def staff(self, role):
        page = self.page("#staff")
        sign(page, role, self.secret)
        show(button(page, "Sign out"))
        return page

    def open_case(self, page):
        page.bring_to_front()
        page.reload()
        row = page.locator("button.record").filter(has_text=self.name)
        show(row)
        ensure(row.count() == 1, "Expected one new case in the assigned queue.")
        row.click()
        show(page.locator("dialog").get_by_text(self.name, exact=True))

    def details(self, page):
        return as_json(page, self.url + f"api/{self.patient}/details")

    def homepage(self):
        self.home = self.page()
        show(self.home.get_by_text("Try a sample refill").first)
        self.home.locator('a[href="#workflow"]').last.click()
        show(self.home.locator("#workflow h2"))
        self.home.keyboard.press("Home")
        pause()

    def request(self):
        p = self.applicant = self.page("#staff")
        p.get_by_role("link", name="Request access").click()
        show(field(p, "email"))
        field(p, "email").fill(self.address)
        field(p, "organisation").fill(TENANT)
        pause()
        button(p, "Send request").click()
        show(p.get_by_role("status"))
        ensure(
            p.request.get(self.url + "api/work").status == 401, "Pending applicant gained access."
        )

    def approve(self):
        p = self.manager = self.staff("manager")
        button(p, "Access requests").click()
        p.get_by_label("Role to approve").select_option("pharmacy")
        button(p, "Open review queue").click()
        review = p.locator(".review article").filter(has_text=self.address)
        show(review)
        ensure(review.count() == 1, "Could not isolate this training request.")
        button(review, "Verify and approve").click()
        codes = p.locator(".review ol li")
        codes.first.wait_for()
        self.codes = [v.strip() for v in codes.all_text_contents()]
        ensure(len(self.codes) == 10, "Expected ten single-use factors.")
        button(p, "Hide codes").click()
        show(button(p, "End review"))
        button(p, "End review").click()

    def complete_link(self, p, event, password, code=""):
        mail = mailbox(self.address, event)
        ensure(
            mail["link"].startswith(self.url + "#" + event + "/"), "Unexpected mail destination."
        )
        p.bring_to_front()
        # Paste the private URL into the app's masked field. Never put a bearer
        # token in the address bar, even briefly during a screen share.
        p.goto(self.url + "#" + event)
        field(p, "token").fill(mail["link"])
        show(field(p, "repeat"))
        ensure(p.url == self.url + "#" + event, "One-time link remained visible.")
        finish(p, password, code)
        show(p.get_by_role("status"))
        p.get_by_text("Back to staff sign-in", exact=True).click()
        return mail["login"]

    def recovery(self):
        old, new = secrets.token_urlsafe(24), secrets.token_urlsafe(24)
        user = self.complete_link(self.applicant, "activate", old, self.codes[0])
        sign(self.applicant, user, old, self.codes[1])
        show(button(self.applicant, "Sign out"))
        ensure(
            not self.applicant.locator("button.record").count(), "Unassigned account saw records."
        )
        p = self.page("#staff")
        p.get_by_role("link", name="Forgot password?", exact=True).click()
        show(field(p, "login"))
        field(p, "login").fill(user)
        field(p, "login").press("Enter")
        show(p.get_by_role("status"))
        self.complete_link(p, "reset", new)
        ensure(
            self.applicant.request.get(self.url + "api/work").status == 401,
            "Reset left an old session active.",
        )
        sign(p, user, old, self.codes[2])
        show(p.get_by_role("alert"))
        sign(p, user, new, self.codes[2])
        show(button(p, "Sign out"))
        ensure(mailbox(self.address, "password changed")["login"] == user, "Missing owner notice.")
        self.codes.clear()
        button(p, "Sign out").click()
        p.close()
        self.applicant.close()

    def directory(self):
        self.clinic = self.staff("clinic")
        show(self.clinic.get_by_text("Patient directory", exact=True))

    def assisted(self, op, evidence):
        form = self.clinic.locator("details.assisted")
        open_section(form)
        form.locator('[name="op"]').select_option(op)
        form.locator('[name="evidence"]').select_option(evidence)
        if op == "consent":
            field(form, "messaging").check()
        field(form, "confirmed").check()
        pause()
        with self.clinic.expect_response(lambda r: "/api/control/assisted/" in r.url) as response:
            button(form, "Save patient choice").click()
        ensure(response.value.ok, "The clinic could not record the assisted choice.")
        pause()

    def register(self):
        p = self.clinic
        button(p, "Invite patient").click()
        field(p, "name").fill(self.name)
        field(p, "record_key").fill("REG-" + self.nonce)
        p.locator("select[name=language]").select_option("English")
        p.locator("select[name=pharmacy]").select_option("pharmacy")
        pause()
        with p.expect_response(lambda r: r.url.endswith("/api/invite")) as response:
            button(p, "Create invitation").click()
        ensure(response.value.ok, "The new synthetic case could not be registered.")
        self.patient = response.value.json()["id"]
        ensure(type(self.patient) is int and self.patient > 0, "Missing registration ID.")
        p.locator("dialog code").wait_for()
        button(p.locator("dialog"), "Close").click()
        self.open_case(p)
        self.assisted("consent", "in_person")
        show(p.locator(".parcel-contact summary"))

    def contact(self):
        form = self.clinic.locator(".parcel-contact")
        open_section(form)
        mobile = "+91000000" + f"{secrets.randbelow(10000):04d}"
        for ch in CHANNELS:
            ensure(
                field(form, ch).is_disabled() and not field(form, ch).is_checked(),
                "Permission was already selected.",
            )
            field(form, "mobile").fill(mobile)
            form.locator("[name=channel]").select_option(ch)
            field(form, "requested").check()
            pause()
            button(form, "Send verification code").click()
            show(field(form, "code"))
            otp = private(f"""
from delivery_contacts import directory,route
print((directory()/(route({TENANT!r},{mobile!r})+'.{ch}')).read_text())
""")
            ensure(re.fullmatch("[0-9]{6}", otp), "Missing private verification code.")
            field(form, "code").fill(otp)
            button(form, "Verify code").click()
            field(form, "code").wait_for(state="hidden")
            show(form.get_by_text("Channel verified.", exact=False))
        for ch in CHANNELS:
            field(form, ch).check()
        pause()
        button(form, "Save delivery choices").click()
        show(form.get_by_text("Delivery choices saved."))
        ensure(
            all(field(form, ch).is_checked() for ch in CHANNELS),
            "Delivery choices did not persist.",
        )

    def upload(self):
        self.open_case(self.clinic)
        show(button(self.clinic, "Upload for review"))
        field(self.clinic, "file").set_input_files(root / "example.png")
        pause()
        with self.clinic.expect_response(
            lambda r: r.request.method == "POST" and "/upload?" in r.url,
            timeout=60000,
        ) as response:
            button(self.clinic, "Upload for review").click()
        ensure(response.value.ok, f"The sample upload returned HTTP {response.value.status}.")
        show(self.clinic.get_by_text("Original prescription", exact=True))

    def review(self):
        p = self.pharmacy = self.staff("pharmacy")
        self.open_case(p)
        show(p.locator("dialog").get_by_text("Original prescription", exact=True))
        form = p.locator("form").filter(has=button(p, "Verify"))
        field(form, "reason").fill("Checked both lines against the synthetic source.")
        field(form, "expiry").fill(str(datetime.now(IST).date() + timedelta(days=100)))
        button(form, "Add item").click()
        for index, (sku, days, left) in enumerate([("ML-001", 30, 3), ("ML-002", 45, 18)]):
            form.locator(f"[name=s{index}]").select_option(sku)
            field(form, "d" + str(index)).fill(str(days))
            field(form, "r" + str(index)).fill(str(left))
        form.get_by_role("checkbox").check()
        pause()
        button(form, "Verify").click()
        show(p.locator("dialog").get_by_text("Verified", exact=True))
        self.before = {i["sku"]: i for i in self.details(p)["items"]}
        ensure(set(self.before) == {"ML-001", "ML-002"}, "Both prescription lines must be present.")

    def stock(self):
        data = as_json(self.pharmacy, self.url + "api/control/inventory")
        return next(r["usable"] for r in data if r["sku"] == "ML-001")

    def inventory(self):
        p = self.pharmacy
        button(p.locator("dialog"), "Close").click()
        button(p, "Inventory").first.click()
        show(p.locator(".inventory h2").filter(has_text="ML-001"))
        ensure(self.stock() > 0, "No eligible training stock. No stock was added.")

    def confirm(self):
        p = self.clinic
        wait_for(
            lambda: any(
                i["status"] == "Offered" and i["sku"] == "ML-001" for i in self.details(p)["items"]
            )
        )
        self.open_case(p)
        show(p.locator("dialog").get_by_text("Offered", exact=True).first)
        start = self.stock()
        self.assisted("confirm", "verified_call")
        show(p.locator("dialog").get_by_text("Reserved", exact=True).first)
        orders = self.details(self.pharmacy)["orders"]
        ensure(
            len(orders) == 1 and orders[0]["sku"] == "ML-001" and orders[0]["status"] == "Reserved",
            "The order did not reserve the selected pack.",
        )
        self.order = orders[0]
        ensure(self.stock() == start - 1, "Expected one unit to leave available inventory.")

    def pack(self):
        p = self.pharmacy
        self.open_case(p)
        form = p.locator("form").filter(has_text="Approve & pack")
        show(form)
        field(form, "text").fill(self.order.get("reserved_batch") or ("TRAIN-" + self.nonce))
        expiry = self.order.get("reserved_expiry") or str(
            datetime.now(IST).date() + timedelta(days=90)
        )
        field(form, "expiry").fill(expiry)
        pause()
        button(form, "Approve & pack").click()
        show(p.locator("dialog").get_by_text("Packed", exact=True).first)
        order = self.details(p)["orders"][0]
        self.ref = order["parcel"]["ref"]
        ensure(
            order["id"] == self.order["id"] and re.fullmatch("ML-[A-F0-9]{12}", self.ref),
            "Unexpected parcel.",
        )

    def checkpoint(self, area, minutes, delayed=False):
        card = self.card
        card.get_by_label("Courier-reported area").select_option(area)
        seen = datetime.now(IST) - timedelta(minutes=1)
        for key, stamp in (("observed", seen), ("eta", seen + timedelta(minutes=minutes))):
            field(card, key).fill(stamp.strftime("%Y-%m-%dT%H:%M"))
        if delayed:
            field(card, "delayed").check()
        field(card, "confirmed").check()
        pause()

    def dispatch(self):
        p = self.ops = self.staff("ops")
        self.card = card = p.locator("article").filter(has_text=self.ref)
        show(card)
        ensure(card.count() == 1, "Could not isolate the new parcel.")
        section = card.locator("details.carrier")
        open_section(section)
        shipment = "TEST-" + self.nonce
        field(section, "carrier").fill("Training courier")
        field(section, "shipment").fill(shipment)
        button(section, "Save assignment").click()
        show(card.get_by_text(shipment, exact=False))
        self.checkpoint("Indiranagar", 28)
        button(card, "Dispatch").click()
        show(button(card, "Mark delivered"))

    def progress(self):
        self.checkpoint("Domlur", 42, delayed=True)
        button(self.card, "Record report").click()
        show(self.card.get_by_text("Last report near Domlur", exact=False))

    def messages(self, kind):
        # A read-only test viewer. No application session, recipient or route is exposed.
        def entries():
            rows = json.loads(
                private(f"""
from db import connect
import json
with connect() as c:
    c.execute('set transaction read only')
    rows=c.execute('''select m.channel,m.content from parcel_inbox m
        join outbox o on m.job=o.id join parcel_events e on o.parcel_event=e.id
        where e.ref=%s and e.patient=%s and e.tenant=%s and e.kind=%s order by m.channel''',
        ({self.ref!r},{self.patient},{TENANT!r},{kind!r})).fetchall()
    print(json.dumps(rows))
""")
            )
            ensure(len(rows) <= 2, "Duplicate transport receipts.")
            return rows if len(rows) == 2 else None

        rows = wait_for(entries)
        ensure(
            tuple(r["channel"] for r in rows) == CHANNELS
            and all(self.ref in r["content"] for r in rows),
            "The expected SMS and WhatsApp messages were not both recorded.",
        )
        if not hasattr(self, "inbox"):
            self.inbox = self.browser.new_page(viewport={"width": 1260, "height": 795})
        self.inbox.bring_to_front()
        cards = "".join(
            "<article><h2>"
            + ("SMS" if r["channel"] == "sms" else "WhatsApp")
            + "</h2><p>"
            + html.escape(r["content"])
            + "</p></article>"
            for r in rows
        )
        self.inbox.set_content(
            """<!doctype html><html lang="en"><meta charset="utf-8">
<title>Local test inboxes</title><style>
body {font:20px/1.5 system-ui;color:#1B2150;background:#F3F6FF;margin:64px auto;max-width:900px}
h1 {font-size:32px} h2 {font-size:21px;color:#4338CA} p {max-width:65ch}
article {border:1px solid #D6DCF2;border-radius:14px;padding:8px 32px;margin:24px 0;background:white}
</style><main><h1>Local test inboxes</h1>
<p>This read-only viewer shows simulated messages from the training database.
No message was sent to a phone.</p>"""
            + cards
            + "</main></html>"
        )
        pause()

    def inboxes(self):
        self.messages("delay")

    def retry(self):
        self.ops.bring_to_front()
        card = self.card
        card.locator("select[name=result]").select_option("fail")
        card.locator("select[name=reason]").select_option("unavailable")
        pause()
        button(card, "Record exception").click()
        show(button(card, "Retry"))
        self.checkpoint("Domlur", 18)
        button(card, "Retry").click()
        show(button(card, "Mark delivered"))

    def handover(self):
        self.ops.bring_to_front()
        button(self.card, "Mark delivered").click()
        show(self.card.get_by_text("Delivered", exact=True))
        order = self.details(self.clinic)["orders"][0]
        ensure(
            order["status"] == "Delivered" and order["delivered"] == 1, "Handover was not recorded."
        )

    def schedule(self):
        p = self.clinic
        self.open_case(p)
        show(p.locator("dialog").get_by_text("Estimated run-out", exact=False).first)
        items = {i["sku"]: i for i in self.details(p)["items"]}
        first, second = items["ML-001"], items["ML-002"]
        prior = date.fromisoformat(self.before["ML-001"]["depletion"])
        ensure(
            first["status"] == "Scheduled"
            and first["cycle"] == self.before["ML-001"]["cycle"] + 1
            and date.fromisoformat(first["depletion"]) == prior + timedelta(days=30),
            "The delivered pack did not advance one refill cycle.",
        )
        ensure(
            second["depletion"] == self.before["ML-002"]["depletion"]
            and second["cycle"] == self.before["ML-002"]["cycle"],
            "The other refill changed.",
        )

    def administration(self):
        self.platform = self.staff("platform")
        show(self.platform.get_by_role("heading", name="Organisation verification", exact=True))

    def monitoring(self):
        button(self.platform, "Service health").click()
        show(self.platform.get_by_role("heading", name="Service health", exact=True))
        metrics = as_json(self.platform, self.url + "api/control/overview")["health"]
        ensure(
            metrics["worker"] and "pending" in metrics and "failures" in metrics,
            "Check the worker heartbeat or queue metrics.",
        )


STEPS = [
    ("homepage", (), "Explore the homepage and the workflow section."),
    ("request", (), "Request a fictional staff account and check it has no access."),
    (
        "approve",
        (2,),
        "An independent manager checks the pharmacy request and issues an invitation.",
    ),
    (
        "recovery",
        (3,),
        "Activate, sign in, reset the password through private training mail and test session revocation.",
    ),
    ("directory", (), "Sign in as the clinic and open the assigned patient directory."),
    ("register", (5,), "Register a new case, assign the pharmacy and record in-person consent."),
    ("contact", (6,), "Verify SMS and WhatsApp separately using the local code simulator."),
    ("upload", (6,), "Upload a synthetic two-line prescription."),
    (
        "review",
        (8,),
        "A pharmacist checks both lines, supply days and validity against the uploaded image.",
    ),
    ("inventory", (9,), "Inspect available stock. The reservation follows confirmation."),
    (
        "confirm",
        (7, 9),
        "Record a verified telephone confirmation and check the single stock debit.",
    ),
    ("pack", (11,), "Record the batch and expiry and approve the pack."),
    ("dispatch", (12,), "Assign a training courier and enter a manual checkpoint and ETA."),
    ("progress", (13,), "Report a delay, a new area and a revised ETA. This is a manual report."),
    ("inboxes", (14,), "Open the read-only test viewer for both simulated inboxes."),
    ("retry", (13,), "Record an unavailable recipient and schedule a retry."),
    ("handover", (16,), "Confirm successful handover with simulated cash collection."),
    ("schedule", (17,), "Check the new refill date and verify the second line stayed unchanged."),
    ("administration", (), "Open the independent platform administrator dashboard."),
    ("monitoring", (19,), "Inspect the worker heartbeat, queue, failures and operational alerts."),
]


def run(tour, manual, completed=None):
    completed = set(completed or ())
    for number, (name, depends, summary) in enumerate(STEPS, 1):
        if number in completed:
            continue
        if not tour.browser.is_connected():
            print("Stopped because Chrome closed.", flush=True)
            break
        if set(depends) - completed:
            print(f"BLOCKED {number} {name}, earlier check incomplete.", flush=True)
            continue
        print(f"NEXT {number} {summary}", flush=True)
        if manual:
            try:
                if input("Enter to continue, q to stop. ").strip().lower() == "q":
                    break
            except EOFError:
                manual = False
        if not manual and number > 1:
            pause()
        errors = tour.errors
        try:
            getattr(tour, name)()
            ensure(tour.errors == errors, "JavaScript reported an error during this step.")
        except Exception as exc:
            print(f"FAIL {number} {name}. {explain_error(exc)}", flush=True)
            time.sleep(5)
        else:
            completed.add(number)
            print(f"PASS {number} {name}", flush=True)
    print(
        f"Verified {len(completed)} of {len(STEPS)} steps. Close the browser to exit.", flush=True
    )
    while tour.browser.is_connected():
        pages = [p for context in tour.browser.contexts for p in context.pages if not p.is_closed()]
        if not pages:
            break
        try:
            pages[0].wait_for_timeout(1200)
        except Error:
            time.sleep(0.2)
    return 0 if len(completed) == len(STEPS) else 1


def main():
    parser = argparse.ArgumentParser(description="Local training walkthrough")
    parser.add_argument("--step", action="store_true", help="Wait for Enter before each step")
    parser.add_argument(
        "--resume-upload", action="store_true", help="Continue the latest unfinished synthetic case"
    )
    args = parser.parse_args()
    url, secret = preflight()
    print("Training preflight passed at", url, flush=True)
    with sync_playwright() as pw:
        browser = pw.chromium.launch(
            channel="chrome",
            headless=False,
            slow_mo=1200,
            args=[
                "--disable-background-networking",
                "--no-first-run",
                "--disable-save-password-bubble",
                "--window-position=25,25",
                "--window-size=1340,920",
            ],
        )
        tour = Tour(browser, url, secret)
        completed = set()
        if args.resume_upload:
            data = private(
                """
import json
from db import connect
with connect() as c:
    r=c.execute("""
                + repr("""select p.id,p.name,p.version,p.review from patients p
      join delivery_contacts r on r.patient=p.id
      where p.tenant='Indiranagar' and p.consent='Active' and p.name ~ '^Training Case [a-f0-9]{10}$'
      and r.sms and r.whatsapp and p.review in ('Needs upload','In review')
      order by p.id desc limit 1""")
                + """).fetchone()
print(json.dumps(r))
"""
            )
            row = json.loads(data)
            ensure(row is not None, "No verified synthetic case is waiting for upload or review.")
            tour.patient = row["id"]
            tour.name = row["name"]
            tour.nonce = tour.name.split()[-1]
            tour.clinic = tour.staff("clinic")
            completed.update(range(1, 8))
            if row["review"] == "In review":
                completed.add(8)
            print("Resuming after the checks completed in the original browser run.", flush=True)
        return run(tour, args.step, completed)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as exc:
        sys.exit("Training walkthrough could not start. " + explain_error(exc))
