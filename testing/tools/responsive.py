"""Check public and authorised screens in the local fictional training stack."""

from access_browser import button, docker, launch, private, root, sign
from playwright.sync_api import sync_playwright

settings = launch.settings(False, root)
origin = "http://127.0.0.1:" + settings["MEDLOOP_PORT"]
if docker("port", "api", "8000") != origin[7:]:
    raise SystemExit("Use the active loopback training stack")
if private("from settings import training; print(training())") != "True":
    raise SystemExit("Training only")


def no_horizontal_overflow(page, width):
    page.set_viewport_size({"width": width, "height": 960})
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1")
    assert page.evaluate("document.querySelectorAll('main').length > 0")


with sync_playwright() as pw:
    browser = pw.chromium.launch(channel="chrome")
    widths = (390, 768, 820, 1024, 1366, 1440, 1920)
    for role in ("public", "clinic", "pharmacy", "ops", "manager", "platform"):
        context = browser.new_context(reduced_motion="reduce")
        page = context.new_page()
        errors = []
        page.on("pageerror", lambda _: errors.append(True))
        if role == "public":
            page.goto(origin + "/")
            page.get_by_role("main").first.wait_for()
        else:
            page.goto(origin + "/#staff")
            sign(page, role, settings["DEMO_SECRET"])
            button(page, "Sign out").wait_for()
        for width in widths:
            no_horizontal_overflow(page, width)
        assert not errors, "Browser error"
        print(role, "passed at", *widths, flush=True)
        context.close()
    browser.close()
