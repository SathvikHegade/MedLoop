"""Additional custody check after second_cycle.py in an isolated training project."""

import os
from datetime import date, timedelta
from pathlib import Path

from playwright.sync_api import sync_playwright

url = os.environ["MEDLOOP_URL"]
assert url.startswith("http://127.0.0.1:")
out = Path(os.getenv("EVIDENCE", "acceptance/evidence"))


def open_role(browser, role):
    page = browser.new_page(viewport={"width": 390 if not role else 1280, "height": 920})
    page.on("dialog", lambda d: d.accept())
    page.set_default_timeout(15000)
    page.goto(url + ("#staff" if role else "#simulator"))
    if role:
        page.fill("[name=login]", role)
    page.fill("[name=secret]", os.environ["DEMO_SECRET"] + ("" if role else "6"))
    page.locator("[name=secret]").press("Enter")
    return page


with sync_playwright() as pw:
    browser = pw.chromium.launch(executable_path=os.getenv("CHROMIUM_PATH"))
    x = open_role(browser, "")
    line = x.locator("article").filter(has_text="ML-001").first
    line.get_by_text("Edit packs or delivery window").press("Enter")
    line.locator("select[name=quantity]").select_option("2")
    with x.expect_response(lambda r: r.url.endswith("/action")) as edit:
        line.get_by_text("Review updated total").press("Enter")
    assert edit.value.ok
    x.locator('.shell[aria-busy="false"]').wait_for()
    line.get_by_text("Confirm ₹240", exact=True).press("Enter")
    x.get_by_text("Switch to evening").press("Enter")
    x.get_by_text("Switch to morning").wait_for()
    pharmacy = open_role(browser, "pharmacy")
    pharmacy.locator("button.record").filter(has_text="ML-0007").click()
    pack = pharmacy.locator("form").filter(has_text="Approve & pack")
    pack.locator("[name=text]").fill("SAMPLE")
    pack.locator("[name=expiry]").fill(str(date.today() + timedelta(days=90)))
    pack.get_by_text("Approve & pack").press("Enter")
    pharmacy.get_by_text("Packed", exact=True).wait_for()
    ops = open_role(browser, "ops")
    order = ops.locator("article").filter(has_text="2 packs").filter(has_text="Evening").first
    order.get_by_text("Dispatch", exact=True).press("Enter")
    order.locator("select[name=reason]").select_option("unavailable")
    order.get_by_text("Record exception").press("Enter")
    order.get_by_text("Retry", exact=True).press("Enter")
    order.locator("select[name=result]").select_option("partial")
    order.locator("select[name=reason]").select_option("returned")
    order.get_by_text("Record exception").press("Enter")
    order.get_by_text("On hold", exact=True).wait_for()
    x.get_by_text("Withdraw consent").press("Enter")
    x.get_by_text("Closed", exact=True).first.wait_for()
    pharmacy.reload()
    pharmacy.get_by_text("Returns on hold").wait_for()
    assert not pharmacy.locator("button.record").filter(has_text="ML-0007").count()
    pharmacy.get_by_text("Record quarantine").press("Enter")
    pharmacy.get_by_text("Return recorded. No stock added.").wait_for()
    pharmacy.get_by_text("Inventory", exact=True).first.click()
    pharmacy.get_by_text("0 discrepancies", exact=False).wait_for()
    print(
        "Mobile keyboard edit, evening slot, failure, retry, partial handover, withdrawal and restricted quarantine passed. Zero ledger discrepancies."
    )
    browser.close()
