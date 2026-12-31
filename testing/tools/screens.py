"""Keyboard, viewport, accessibility and focus regressions on fictional records."""

import os
from pathlib import Path

from playwright.sync_api import sync_playwright

url = os.environ["MEDLOOP_URL"]
assert url.startswith("http://127.0.0.1:")
out = Path(os.getenv("EVIDENCE", "acceptance/evidence"))
out.mkdir(parents=True, exist_ok=True)
axe = (
    Path(__file__).resolve().parents[2] / "production/node_modules/axe-core/axe.min.js"
).read_text(encoding="utf8")
issues = []


def inspect(p, name):
    p.evaluate("document.fonts.ready")
    if name.startswith(("home-", "sign-in-")):
        p.screenshot(
            path=out / (name + ".png"), full_page=name not in ("home-1440", "home-1024", "home-820")
        )
    assert p.evaluate("document.documentElement.scrollWidth <= innerWidth"), name
    data = p.evaluate(
        """async () => (await axe.run(document,{runOnly:{type:'tag',values:['wcag2a','wcag2aa','wcag21aa','wcag22aa']}})).violations.map(v=>[v.id,v.nodes.map(n=>n.target)])"""
    )
    print(name, "violations", data)
    issues.extend(data)


with sync_playwright() as pw:
    b = pw.chromium.launch(executable_path=os.getenv("CHROMIUM_PATH"))
    print("Chromium", b.version)
    for width in [390, 820, 1024, 1440]:
        p = b.new_page(viewport={"width": width, "height": 930}, reduced_motion="reduce")
        p.set_default_timeout(10000)
        p.add_init_script(script=axe)
        p.goto(url)
        p.get_by_text("Try a sample refill").first.wait_for()
        inspect(p, "home-" + str(width))
        if width == 390:
            menu = p.get_by_role("button", name="Menu")
            menu.press("Enter")
            p.keyboard.press("Escape")
            assert menu.evaluate("e=>document.activeElement===e")
        p.get_by_text("Try a sample refill").first.press("Enter")
        p.get_by_text("Confirm refill").press("Enter")
        p.get_by_text("Metformin confirmed").wait_for()
        if width in [820, 1024]:
            p.close()
            continue
        p.goto(url + "#staff")
        p.locator("[name=login]").wait_for()
        inspect(p, "sign-in-" + str(width))
        p.fill("[name=login]", "clinic")
        p.fill("[name=secret]", os.environ["DEMO_SECRET"])
        p.locator("[name=secret]").press("Enter")
        row = p.locator("button.record").filter(has_text="ML-0008")
        row.wait_for()
        inspect(p, "clinic-" + str(width))
        row.press("Enter")
        p.locator("dialog").wait_for()
        p.keyboard.press("Escape")
        p.locator("dialog").wait_for(state="detached")
        p.wait_for_function("document.activeElement?.matches('button.record')")
        assert row.evaluate("e=>e===document.activeElement")
        print("drawer returned focus", True)
        p.close()
    p = b.new_page(viewport={"width": 390, "height": 850})
    p.add_init_script(script=axe)
    p.goto(url + "#simulator")
    p.fill("[name=secret]", os.environ["DEMO_SECRET"] + "0")
    p.locator("[name=secret]").press("Enter")
    p.get_by_text("Withdraw consent").wait_for()
    inspect(p, "patient-390")
    p.evaluate("document.body.style.fontSize='200%'")
    print("200% body font overflow", p.evaluate("document.documentElement.scrollWidth-innerWidth"))
    b.close()
assert not issues, issues
