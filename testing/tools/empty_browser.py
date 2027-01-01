"""Fresh-install browser acceptance. Synthetic data, private inboxes and no seed().

Requires TEST_EMPTY_DB=yes, a disposable DATABASE_URL and MEDLOOP_UI_TEST_DIST
pointing to a training Vite build outside the repository. Use --headed to watch.
The API and worker really stop and restart while browser sessions remain open.
"""

import json
import os
import re
import secrets
import socket
import subprocess
import sys
import tempfile
import time
import traceback
from datetime import date, timedelta
from pathlib import Path

import httpx
from PIL import Image, ImageDraw
from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[2] / "production"
sys.path.insert(0, str(ROOT))
PASSWORD = "Synthetic-browser-password-2026"
phase = "initialisation"


def run():
    global phase
    assert os.environ.get("TEST_EMPTY_DB") == "yes", "Disposable database confirmation required"
    assets = Path(os.environ["MEDLOOP_UI_TEST_DIST"]).resolve()
    assert assets.is_dir() and not assets.is_relative_to(ROOT.parent)
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
    origin = f"http://127.0.0.1:{port}"
    with tempfile.TemporaryDirectory(prefix="MedLoop-empty-browser-") as private:
        os.environ.update(
            MEDLOOP_MODE="training",
            MEDLOOP_EMPTY="1",
            VIRTUAL_FINANCE="1",
            LOCAL_HTTP="1",
            DATABASE_SCHEMA="browser_" + secrets.token_hex(6),
            ACCOUNT_ORIGIN=origin,
            ACCOUNT_INBOX=str(Path(private) / "accounts"),
            DELIVERY_PRIVATE_DIR=str(Path(private) / "delivery"),
            EXTERNAL_COMMUNICATIONS="off",
            PAYMENT_TRANSACTIONS="off",
            COURIER_TRACKING="off",
            DELIVERY_SMS="off",
            DELIVERY_WHATSAPP="off",
        )
        from bootstrap import provision
        from db import connect, digest, init, pool

        init()
        with connect() as connection:
            assert connection.execute("select count(*) n from patients").fetchone()["n"] == 0
            assert connection.execute("select count(*) n from organisations").fetchone()["n"] == 0
            codes = provision(
                connection,
                "platform",
                "Installation owner",
                "Platform",
                "operator",
                "operator@example.test",
                PASSWORD,
            )

        def latest(email, event):
            files = (Path(private) / "accounts" / digest(email)).glob("*.json")
            items = [
                json.loads(path.read_text())
                for path in sorted(files, key=lambda p: p.stat().st_mtime_ns)
            ]
            return [item for item in items if item["event"] == event][-1]

        processes = []

        def start():
            command = (
                "import os,uvicorn;from app import app;"
                "mount=app.routes[-1].app;mount.directory=os.environ['MEDLOOP_UI_TEST_DIST'];"
                "mount.all_directories=[mount.directory];"
                f"uvicorn.run(app,host='127.0.0.1',port={port},access_log=False,log_level='error')"
            )
            processes.extend(
                [
                    subprocess.Popen([sys.executable, "-B", "-c", command], cwd=ROOT),
                    subprocess.Popen([sys.executable, "-B", "service.py"], cwd=ROOT),
                ]
            )
            for _ in range(150):
                try:
                    if (
                        httpx.get(origin + "/api/health", trust_env=False, timeout=1).status_code
                        == 200
                    ):
                        return
                except httpx.HTTPError:
                    pass
                assert all(p.poll() is None for p in processes), "Service exited before readiness"
                time.sleep(0.2)
            raise AssertionError("Services did not become ready")

        def stop():
            for process in processes:
                if process.poll() is None:
                    process.terminate()
            for process in processes:
                process.wait(timeout=20)
            processes.clear()

        def client(login="", factor=""):
            c = httpx.Client(
                base_url=origin + "/api/", headers={"X-MedLoop": "1"}, trust_env=False, timeout=30
            )
            if login:
                assert c.post(
                    "login", json=dict(login=login, secret=PASSWORD, factor=factor)
                ).is_success
            return c

        def post(c, path, body):
            response = c.post(path, json=body)
            assert response.is_success, f"HTTP operation failed ({response.status_code})"
            return response.json()

        def get(c, path):
            response = c.get(path)
            assert response.is_success, f"HTTP read failed ({response.status_code})"
            return response.json()

        try:
            start()
            operator = client("operator", codes[0])
            with sync_playwright() as playwright:
                browser = playwright.chromium.launch(
                    headless="--headed" not in sys.argv, executable_path=os.getenv("CHROMIUM_PATH")
                )
                errors = []

                def page(width=1280):
                    p = browser.new_context(viewport=dict(width=width, height=920)).new_page()
                    p.set_default_timeout(15000)
                    p.on("dialog", lambda dialog: dialog.accept())

                    def browser_error(error):
                        code = re.search(r"Minified React error #[0-9]+", error.message)
                        diagnostic = code.group(0) if code else type(error).__name__
                        errors.append(diagnostic)
                        print("Browser runtime / " + diagnostic, flush=True)

                    p.on("pageerror", browser_error)
                    return p

                def sign_in(p, login, factor="", patient=False):
                    p.goto(origin + ("/#simulator" if patient else "/#staff"))
                    if not patient:
                        p.locator("[name=login]").fill(login)
                        p.locator("[name=factor]").fill(factor)
                    p.locator("[name=secret]").fill(login if patient else PASSWORD)
                    with p.expect_response(
                        lambda response: response.url.endswith("/api/login")
                    ) as login_response:
                        p.get_by_role("button", name="Sign in", exact=True).click()
                    assert login_response.value.ok, "Browser sign-in HTTP " + str(
                        login_response.value.status
                    )
                    workspace = p.request.get(origin + "/api/work")
                    assert workspace.ok, "Browser workspace HTTP " + str(workspace.status)
                    print("Browser role loaded / " + workspace.json()["user"]["role"], flush=True)
                    expect(
                        p.get_by_role("button", name="Sign out", exact=True, include_hidden=True)
                    ).to_be_attached()

                def tab(p, label):
                    toggle = p.get_by_role("button", name="Menu", exact=True)
                    if toggle.count() and toggle.is_visible():
                        toggle.click()
                    p.get_by_role("button", name=label, exact=True).first.click()

                def fill(p, values):
                    for name, value in values.items():
                        p.locator('[name="' + name + '"]').fill(str(value))

                phase = "public registration and contact verification"
                visitor = page(390)
                owners = []
                for name, kind, login in (
                    ("Browser Clinic", "clinic", "browser-clinic"),
                    ("Browser Pharmacy", "pharmacy", "browser-pharmacy"),
                ):
                    email = login + "@example.test"
                    visitor.goto(origin + "/#organisation")
                    fill(
                        visitor.locator("form").first,
                        dict(
                            name=name,
                            representative="Synthetic Owner",
                            contact=email,
                            mobile="+910000001234",
                            address="Synthetic business address",
                            service_location="Training area",
                            login=login,
                            secret=PASSWORD,
                        ),
                    )
                    visitor.locator("[name=kind]").select_option(kind)
                    visitor.get_by_role("button", name="Register and verify contact").click()
                    expect(visitor.get_by_role("status")).to_contain_text(
                        "Check your contact inbox"
                    )
                    visitor.goto(latest(email, "organisation-verify")["link"])
                    visitor.locator("[name=secret]").fill(PASSWORD)
                    visitor.get_by_role("button", name="Verify contact", exact=True).click()
                    expect(
                        visitor.get_by_role("heading", name="Private one-use sign-in codes")
                    ).to_be_visible()
                    private_codes = visitor.locator("li code").all_text_contents()
                    assert len(private_codes) == 10
                    visitor.get_by_role("button", name="I have saved my codes").click()
                    for state, revision in (("review", 1), ("approved", 2)):
                        post(
                            operator,
                            "control/decision",
                            dict(name=name, state=state, revision=revision, verified=True),
                        )
                    owners.append((client(login, private_codes[0]), login, private_codes[1]))
                clinic_owner, pharmacy_owner = owners[0][0], owners[1][0]
                print(
                    "PASS fresh organisation registration and recipient verification in mobile browser",
                    flush=True,
                )

                phase = "independent staff approval and activation"
                staff = []
                for owner, organisation, role in (
                    (clinic_owner, "Browser Clinic", "clinic"),
                    (pharmacy_owner, "Browser Pharmacy", "pharmacy"),
                    (pharmacy_owner, "Browser Pharmacy", "ops"),
                ):
                    c = client()
                    email = role + "-browser@example.test"
                    post(c, "accounts/request", dict(email=email, organisation=organisation))
                    ticket = post(owner, "control/ticket", dict(role=role))["key"]
                    queue = owner.post(
                        "accounts/queue", json={}, headers={"X-Review": ticket}
                    ).json()
                    item = next(row["id"] for row in queue["applications"] if row["email"] == email)
                    approval = owner.post(
                        "accounts/decision",
                        json=dict(item=item, action="approve", verified=True),
                        headers={"X-Review": ticket},
                    )
                    assert approval.is_success and "codes" not in approval.json()
                    invitation = latest(email, "activate")
                    factors = latest(email, "verification codes")["codes"]
                    post(
                        c,
                        "accounts/finish",
                        dict(
                            purpose="activate",
                            token=invitation["link"].split("/")[-1],
                            secret=PASSWORD,
                            factor=factors[0],
                        ),
                    )
                    staff.append((invitation["login"], factors[1]))
                clinic, pharmacy, courier = page(), page(), page(768)
                for p, identity in zip((clinic, pharmacy, courier), staff):
                    sign_in(p, *identity)
                partnership = post(clinic_owner, "partners", dict(partner="Browser Pharmacy"))["id"]
                post(
                    pharmacy_owner,
                    "partners/" + str(partnership),
                    dict(action="accept", pharmacy=staff[1][0], desk=staff[2][0]),
                )
                for p in (pharmacy, courier):
                    p.reload()
                    expect(
                        p.get_by_role("button", name="Sign out", exact=True, include_hidden=True)
                    ).to_be_attached()
                    print("Switching assigned browser workspace", flush=True)
                    assert p.request.get(origin + "/api/partners/contexts").json()["items"], (
                        "No permitted workspace"
                    )
                    menu = p.get_by_role("button", name="Menu", exact=True)
                    if menu.is_visible():
                        menu.click()
                    p.locator("#navigation label").filter(has_text="Workspace").locator(
                        "select"
                    ).select_option("Browser Clinic")
                    expect(
                        p.locator("#navigation label")
                        .filter(has_text="Workspace")
                        .locator("select")
                    ).to_have_value("Browser Clinic")
                print("PASS private staff activation and separate role sessions", flush=True)

                phase = "dynamic medicine and batch setup"
                tab(pharmacy, "Inventory")
                pharmacy.get_by_text("Set up your first medicine", exact=True).click()
                fill(
                    pharmacy,
                    dict(
                        sku="BROWSE-42",
                        name="Synthetic browser medicine",
                        pack_size=30,
                        unit="tablets",
                        price=500,
                    ),
                )
                pharmacy.get_by_role("button", name="Save medicine", exact=True).click()
                expect(
                    pharmacy.get_by_role("heading", name="Synthetic browser medicine")
                ).to_be_visible()
                pharmacy.get_by_text("Record stock movement", exact=True).click()
                expiry = str(date.today() + timedelta(days=180))
                fill(pharmacy, dict(batch="BROWSER42", expiry=expiry, packs=10))
                pharmacy.get_by_role("button", name="Save movement", exact=True).click()
                expect(pharmacy.get_by_text("10 available", exact=True)).to_be_visible()
                pharmacy.get_by_text("Stock movement history", exact=True).click()
                expect(pharmacy.locator("li").filter(has_text="BROWSER42")).to_contain_text(
                    "+10 packs"
                )
                print("PASS medicine, batch receipt and persistent movement history", flush=True)
                if "--new-controls" in sys.argv:
                    phase = "new communication and notification controls"
                    owner_page = page()
                    sign_in(owner_page, owners[0][1], owners[0][2])
                    tab(owner_page, "Communication settings")
                    fill(
                        owner_page,
                        dict(account_sid="AC" + "0" * 32, messaging_service="MG" + "0" * 32),
                    )
                    owner_page.get_by_role(
                        "button", name="Add template mapping", exact=True
                    ).click()
                    owner_page.get_by_label("Content SID").fill("HX" + "0" * 32)
                    owner_page.get_by_role(
                        "button", name="Save communication settings", exact=True
                    ).click()
                    expect(owner_page.get_by_role("status")).to_contain_text("settings saved")
                    assert (
                        get(clinic_owner, "organisation/communications")["templates"][0][
                            "content_sid"
                        ]
                        == "HX" + "0" * 32
                    )
                    for width in (1280, 768, 390):
                        owner_page.set_viewport_size(dict(width=width, height=920))
                        assert owner_page.evaluate(
                            "document.documentElement.scrollWidth <= innerWidth"
                        ), "Communication settings overflow"
                    owner_page.screenshot(
                        path=str(
                            Path(tempfile.gettempdir())
                            / "MedLoop-communication-settings-mobile.png"
                        ),
                        full_page=True,
                    )
                    tab(owner_page, "Notifications")
                    owner_page.get_by_role("button", name="Mark as read", exact=True).first.click()
                    owner_page.get_by_role(
                        "button", name="Mark as unread", exact=True
                    ).first.click()
                    owner_page.get_by_label("Unread only").check()
                    expect(
                        owner_page.get_by_role("button", name="Mark as read", exact=True).first
                    ).to_be_visible()
                    expect(
                        courier.locator('section[aria-label="Delivery dashboard"]')
                    ).to_contain_text("Awaiting dispatch")
                    expect(
                        pharmacy.locator('section[aria-label="Pharmacy dashboard"]')
                    ).to_contain_text("10")
                    workspace_box = (
                        pharmacy.locator("#navigation label")
                        .filter(has_text="Workspace")
                        .bounding_box()
                    )
                    signout_box = pharmacy.get_by_role(
                        "button", name="Sign out", exact=True
                    ).bounding_box()
                    assert workspace_box and signout_box
                    assert (
                        workspace_box["x"] + workspace_box["width"] <= signout_box["x"]
                        or workspace_box["y"] + workspace_box["height"] <= signout_box["y"]
                        or signout_box["y"] + signout_box["height"] <= workspace_box["y"]
                    ), "Workspace overlaps sign-out"
                    pharmacy.screenshot(
                        path=str(
                            Path(tempfile.gettempdir()) / "MedLoop-opening-inventory-desktop.png"
                        ),
                        full_page=True,
                    )
                    assert not errors, "Browser runtime errors occurred"
                    print(
                        "PASS new opening inventory, communication settings, notification toggles and delivery totals; desktop/tablet/mobile settings fit",
                        flush=True,
                    )
                    browser.close()
                    return

                phase = "clinic patient onboarding and consent"
                clinic.get_by_role("button", name="Refresh", exact=True).click()
                clinic.get_by_role("button", name="Invite patient", exact=True).click()
                fill(clinic, dict(name="Fictional Browser Patient", record_key="BROWSER-CASE42"))
                clinic.get_by_role("button", name="Create invitation", exact=True).click()
                code = clinic.locator("dialog code").inner_text()
                clinic.get_by_role("button", name="Close", exact=False).click()
                patient = page(390)
                sign_in(patient, code, patient=True)
                current = patient.request.get(origin + "/api/work").json()
                print("Patient directory rows / " + str(len(current["patients"])), flush=True)
                assert len(current["patients"]) == 1
                print("Patient consent state / " + current["patients"][0]["consent"], flush=True)
                print(
                    "Patient identity types / "
                    + type(current["user"]["patient"]).__name__
                    + " / "
                    + type(current["patients"][0]["id"]).__name__,
                    flush=True,
                )
                patient.get_by_role("button", name="Refresh", exact=True).click()
                detail_response = patient.request.get(
                    origin + "/api/" + str(current["user"]["patient"]) + "/details"
                )
                assert detail_response.ok, "Patient details read failed"
                patient.screenshot(
                    path=str(Path(tempfile.gettempdir()) / "MedLoop-empty-consent.png"),
                    full_page=True,
                )
                print(
                    "Patient page headings / "
                    + " / ".join(patient.get_by_role("heading").all_text_contents()),
                    flush=True,
                )
                try:
                    patient.locator("[name=messaging]").check()
                except Exception:
                    patient.screenshot(
                        path=str(Path(tempfile.gettempdir()) / "MedLoop-empty-consent.png"),
                        full_page=True,
                    )
                    raise
                patient.get_by_role("button", name="Agree to sharing", exact=True).click()
                expect(
                    patient.get_by_role("button", name="Stop optional messages", exact=True)
                ).to_be_visible()
                clinic.get_by_role("button", name="Refresh", exact=True).click()
                clinic.locator("button.record").filter(has_text="Fictional Browser Patient").click()
                image = Image.new("RGB", (650, 240), "white")
                ImageDraw.Draw(image).text(
                    (20, 40), "SYNTHETIC RECORD ONLY BROWSE-42 30 days 2 left", fill="black"
                )
                prescription = Path(private) / "synthetic.png"
                image.save(prescription)
                clinic.locator("[name=file]").set_input_files(prescription)
                with clinic.expect_response(lambda response: "/upload?" in response.url) as upload:
                    clinic.get_by_role("button", name="Upload for review", exact=True).click()
                assert upload.value.ok, "Prescription upload HTTP " + str(upload.value.status)
                try:
                    expect(clinic.get_by_text("In review", exact=True).last).to_be_visible()
                except AssertionError:
                    clinic.screenshot(
                        path=str(Path(tempfile.gettempdir()) / "MedLoop-qa-upload.png"),
                        full_page=True,
                    )
                    raise
                print("PASS patient invitation, mobile consent and prescription upload", flush=True)

                phase = "human prescription review and refill offer"
                tab(pharmacy, "Patients")
                pharmacy.get_by_role("button", name="Refresh", exact=True).click()
                pharmacy.locator("button.record").filter(
                    has_text="Fictional Browser Patient"
                ).click()
                fill(pharmacy, dict(reason="Checked synthetic source", expiry=expiry, d0=30, r0=2))
                pharmacy.locator("[name=s0]").select_option("BROWSE-42")
                pharmacy.get_by_label("Fixed supply verified for every item").check()
                pharmacy.get_by_role("button", name="Verify", exact=True).click()
                expect(pharmacy.get_by_text("Verified", exact=True).last).to_be_visible()
                post(
                    clinic_owner,
                    "finance/policy",
                    dict(
                        tenant="Browser Clinic",
                        delivery_paise=1500,
                        platform_paise=500,
                        funding_limit_paise=200000,
                        opening_paise=0,
                        revision=0,
                    ),
                )
                for _ in range(15):
                    patient.get_by_role("button", name="Refresh", exact=True).click()
                    if patient.get_by_role("button", name="Confirm", exact=False).count():
                        break
                    time.sleep(1)
                expect(patient.get_by_role("button", name="Confirm", exact=False)).to_contain_text(
                    "520.00"
                )
                patient.get_by_role("button", name="Confirm", exact=False).click()
                expect(
                    patient.get_by_role("button", name="Pay with virtual wallet", exact=True)
                ).to_be_visible()
                print(
                    "PASS human review, worker-generated offer and reservation with configured fees",
                    flush=True,
                )

                phase = "virtual funding and genuine wallet debit"
                with connect() as connection:
                    identifier = connection.execute("select id from patients").fetchone()["id"]
                post(
                    clinic_owner,
                    "finance/fund",
                    dict(key=str(secrets.token_hex(16)), patient=identifier, amount_paise=100000),
                )
                patient.get_by_role("button", name="Pay with virtual wallet", exact=True).click()
                expect(
                    patient.get_by_role("status").filter(has_text="Payment paid")
                ).to_be_visible()
                print("PASS persistent virtual payment with actual balance debit", flush=True)

                phase = "packing and delivery"
                pharmacy.get_by_role("button", name="Close", exact=False).click()
                pharmacy.get_by_role("button", name="Refresh", exact=True).click()
                pharmacy.locator("button.record").filter(
                    has_text="Fictional Browser Patient"
                ).click()
                fill(pharmacy, dict(text="BROWSER42", expiry=expiry))
                pharmacy.get_by_role("button", name="Approve & pack", exact=True).click()
                expect(pharmacy.get_by_text("Packed", exact=True).last).to_be_visible()
                courier.get_by_role("button", name="Refresh", exact=True).click()
                dashboard = courier.locator('section[aria-label="Delivery dashboard"]')
                expect(
                    dashboard.locator("div")
                    .filter(has=courier.get_by_text("Awaiting dispatch", exact=True))
                    .locator("dd")
                ).to_have_text("1")
                courier.get_by_role("button", name="Accept delivery", exact=True).click()
                expect(courier.get_by_text("Delivery accepted /", exact=False)).to_be_visible()
                courier.reload()
                expect(courier.get_by_text("Delivery accepted /", exact=False)).to_be_visible()
                expect(
                    courier.get_by_role("button", name="Accept delivery", exact=True)
                ).to_have_count(0)
                courier.get_by_role("button", name="Record pharmacy pickup", exact=True).click()
                expect(
                    courier.get_by_text("Collected from pharmacy /", exact=False)
                ).to_be_visible()
                courier.get_by_role("button", name="Dispatch", exact=True).last.click()
                expect(
                    dashboard.locator("div")
                    .filter(has=courier.get_by_text("In transit", exact=True))
                    .locator("dd")
                ).to_have_text("1")
                courier.get_by_role("button", name="Mark delivered", exact=True).click()
                expect(courier.get_by_text("Delivered", exact=True).last).to_be_visible()
                expect(
                    dashboard.locator("div")
                    .filter(has=courier.get_by_text("Completed", exact=True))
                    .locator("dd")
                ).to_have_text("1")
                print(
                    "PASS assigned pharmacy packing, persistent courier acceptance and live dashboard totals",
                    flush=True,
                )

                phase = "role wallets, reports and restart persistence"
                pharmacy.get_by_role("button", name="Close", exact=False).click()
                for p, amount in ((patient, "480.00"), (pharmacy, "500.00"), (courier, "15.00")):
                    tab(p, "Virtual wallet")
                    expect(p.get_by_role("heading").filter(has_text=amount)).to_be_visible()
                    assert p.get_by_text("Transaction history", exact=True).is_visible()
                    assert p.get_by_role("button", name="Mark as read", exact=True).count() > 0
                    p.get_by_role("button", name="Mark as read", exact=True).first.click()
                report = get(clinic_owner, "finance/reports")
                assert report["discrepancies"] == 0
                assert report["totals"]["paid_paise"] == report["totals"]["settled_paise"] == 52000
                stop()
                start()
                for p in (patient, pharmacy, courier):
                    p.reload()
                    expect(
                        p.get_by_role("button", name="Sign out", exact=True, include_hidden=True)
                    ).to_be_attached()
                assert get(operator, "finance/wallet")["balance_paise"] == 500
                with connect() as connection:
                    assert (
                        connection.execute(
                            "select sum(balance_paise) n from virtual_accounts"
                        ).fetchone()["n"]
                        == 0
                    )
                    assert (
                        connection.execute(
                            "select count(*) n from orders where status='Delivered'"
                        ).fetchone()["n"]
                        == 1
                    )
                    assert (
                        connection.execute("select status from items").fetchone()["status"]
                        == "Scheduled"
                    )
                    assert (
                        connection.execute("select count(*) n from delivery_pickups").fetchone()[
                            "n"
                        ]
                        == 1
                    )
                    assert connection.execute("select qty from stock").fetchone()["qty"] == 9
                assert not errors, "Browser runtime errors occurred"
                print(
                    "PASS balanced settlement, notifications and real API/worker restart persistence",
                    flush=True,
                )
                browser.close()
        finally:
            stop()
            if pool.cache_info().currsize:
                pool().close()
            pool.cache_clear()


if __name__ == "__main__":
    try:
        run()
    except Exception as error:
        print("FAIL " + phase + " / " + type(error).__name__, flush=True)
        for frame in traceback.extract_tb(error.__traceback__):
            if frame.filename == __file__:
                print("Acceptance line " + str(frame.lineno), flush=True)
        raise SystemExit(1) from None
