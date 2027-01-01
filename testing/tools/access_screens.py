"""Read-only Chrome checks at two widths. Only capture blank signed-out screens."""

import os
from pathlib import Path
from urllib.parse import urlsplit

from playwright.sync_api import sync_playwright

root = Path(__file__).resolve().parents[1]
out = root / "acceptance/evidence"
url = os.environ["MEDLOOP_URL"]
assert urlsplit(url).hostname == "127.0.0.1" and url.endswith("/")
axe = (
    Path(__file__).resolve().parents[2] / "production/node_modules/axe-core/axe.min.js"
).read_text(encoding="utf8")

with sync_playwright() as pw:
    browser = pw.chromium.launch(channel="chrome")
    print("Chrome", browser.version)
    for width in (390, 1440):
        p = browser.new_page(viewport={"width": width, "height": 850})
        p.set_default_timeout(8000)
        p.add_init_script(script=axe)
        for name in (
            "staff",
            "request",
            "activate",
            "forgot",
            "reset",
            "help",
            "review",
            "simulator",
        ):
            p.goto(url + "#" + name)
            p.locator(".access form").wait_for()
            if name == "staff":
                assert p.get_by_role("link", name="Request access").bounding_box()["y"] < 700
            if name == "simulator":
                p.locator(".code-help summary").press("Enter")
                p.locator(".code-help p[lang=kn]").wait_for()
            p.evaluate("document.fonts.ready")
            assert not p.evaluate(
                "Array.from(document.querySelectorAll('input')).some(el=>el.value)"
            )
            assert p.evaluate("document.documentElement.scrollWidth<=innerWidth")
            issues = p.evaluate(
                """async () => (await axe.run(document,{runOnly:{type:'tag',values:['wcag2a','wcag2aa','wcag21aa','wcag22aa']}})).violations.map(v=>[v.id,v.nodes.map(n=>n.target)])"""
            )
            print(width, name, "overflow 0, axe", issues, flush=True)
            if os.getenv("SKIP_SCREENSHOTS") != "1" and name in (
                "staff",
                "request",
                "forgot",
                "activate",
                "simulator",
                "review",
            ):
                p.screenshot(path=out / f"access-{name}-{width}.png", full_page=True)
            assert not issues
            p.goto("about:blank")
        p.close()
    browser.close()
