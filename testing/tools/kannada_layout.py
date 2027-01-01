"""Client-only layout check. Route synthetic JSON instead of enrolling a patient."""

import os
from pathlib import Path

from playwright.sync_api import sync_playwright

base = os.environ["MEDLOOP_URL"]
assert base.startswith("http://127.0.0.1:")
out = Path(os.getenv("EVIDENCE", "acceptance/evidence"))
patient = dict(
    id=1000,
    version=0,
    consent="Pending",
    review="Awaiting consent",
    language="Kannada",
    name="Synthetic " + "LongName" * 7,
)
work = dict(user=dict(patient=1000, tenant="Example", role="patient"), patients=[patient])
detail = dict(version=0, items=[], orders=[], messages=[], events=[])

with sync_playwright() as pw:
    browser = pw.chromium.launch(executable_path=os.getenv("CHROMIUM_PATH"))
    page = browser.new_page(viewport={"width": 390, "height": 880})
    page.route("**/api/work", lambda route: route.fulfill(json=work))
    page.route("**/api/1000/details", lambda route: route.fulfill(json=detail))
    page.goto(base + "#simulator")
    page.locator("p[lang=kn]").wait_for(timeout=10000)
    page.evaluate("document.fonts.ready")
    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
    session = page.context.new_cdp_session(page)
    session.send("DOM.enable")
    session.send("CSS.enable")
    root = session.send("DOM.getDocument")["root"]["nodeId"]
    node = session.send("DOM.querySelector", {"nodeId": root, "selector": "p[lang=kn]"})
    fonts = session.send("CSS.getPlatformFontsForNode", node)["fonts"]
    print(
        "390px consent, synthetic fixture, no horizontal overflow",
        [(f["familyName"], f["glyphCount"]) for f in fonts],
    )
    page.screenshot(path=out / "kannada-390.png", full_page=True)
    browser.close()
