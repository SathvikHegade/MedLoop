"""M05 on a fresh Compose training project, after browser_check.py."""

import json
import os
import subprocess
from pathlib import Path

from playwright.sync_api import sync_playwright

url = os.environ["MEDLOOP_URL"]
secret = os.environ["DEMO_SECRET"]
out = Path(os.environ.get("EVIDENCE", "acceptance/evidence"))
out.mkdir(parents=True, exist_ok=True)
target = int(os.getenv("CASE_ID", "6"))


def sql(query):
    return subprocess.check_output(
        [
            "docker",
            "compose",
            "exec",
            "-T",
            "db",
            "psql",
            "-U",
            "medloop",
            "-AtX",
            "-v",
            "ON_ERROR_STOP=1",
            "-c",
            query,
        ],
        text=True,
        encoding="utf-8",
    ).strip()


def snapshot():
    return sql(f"""select json_build_object(
        'orders',(select count(*) from orders o join items i on i.id=o.item where i.patient={target}),
        'stock',(select array_agg(qty order by sku) from stock),
        'messages',(select count(*) from outbox where patient={target}),
        'reserved',(select count(*) from orders o join items i on i.id=o.item where i.patient={target} and o.status='Reserved'),
        'audit',(select count(*) from events where patient={target}))""")


def login(b, staff=False):
    page = b.new_context(viewport={"width": 1440 if staff else 390, "height": 920}).new_page()
    page.set_default_timeout(8000)
    page.on("dialog", lambda d: d.accept())
    page.goto(url + ("#staff" if staff else "#simulator"))
    if staff:
        page.fill("[name=login]", "clinic")
    page.fill("[name=secret]", secret + ("" if staff else str(target - 1)))
    page.locator("[name=secret]").press("Enter")
    return page


with sync_playwright() as a:
    browser = a.chromium.launch(executable_path=os.getenv("CHROMIUM_PATH"))
    user = login(browser)
    button = user.get_by_text("Confirm ₹120")
    button.wait_for()
    clinic = login(browser, True)
    clinic.locator("button.record").filter(has_text=f"ML-{target:04}").click()
    clinic.locator("input[type=file]").set_input_files("example.png")
    with clinic.expect_response(lambda r: "/upload?" in r.url) as commit:
        clinic.get_by_text("Replace prescription").click()
    assert commit.value.ok
    clinic.get_by_text(f"PATIENT #{target} · V2", exact=False).wait_for()
    assert sql(f"select version,review from patients where id={target}") == "2|In review"
    before = snapshot()
    with user.expect_response(lambda r: r.url.endswith("/action")) as attempt:
        button.press("Enter")
    assert attempt.value.status == 409
    notice = attempt.value.json()["detail"]
    user.get_by_role("alert").first.wait_for()
    after = snapshot()
    assert before == after and json.loads(after)["orders"] == 0
    assert not user.get_by_text("Cancel reservation").count()
    print("M05 stale offer 409, orders zero, inventory and event counts unchanged.")
    clinic.reload()
    row = clinic.locator("button.record").filter(has_text=f"ML-{target:04}")
    row.wait_for()
    user.reload()
    user.get_by_text("In review", exact=True).first.wait_for()
    assert button.count() == 0
    assert "prescription" in notice.lower() and "review" in notice.lower()
    assert "v2" in row.inner_text().lower()
    user.get_by_text("pharmacist", exact=False).first.wait_for()
    print("M05 refresh verified in two separate contexts")
    browser.close()
