import os

from playwright.sync_api import sync_playwright

with sync_playwright() as a:
    b = a.chromium.launch(headless=True, executable_path=os.getenv("CHROMIUM_PATH"))
    p = b.new_page()
    errors = []
    p.on("pageerror", lambda err: errors.append(type(err).__name__))
    url = os.getenv("MEDLOOP_URL", "http://127.0.0.1:8002/")
    p.goto(url)
    p.get_by_text("Try a sample refill").first.wait_for()
    p.get_by_role("link", name="Staff sign in").first.click()
    p.fill("[name=login]", "clinic")
    p.fill("[name=secret]", os.environ["DEMO_SECRET"])
    p.get_by_text("Sign in", exact=True).click()
    p.get_by_text("Patient directory").wait_for(timeout=5000)
    p.get_by_text("Dev Iyer", exact=False).click()
    p.get_by_text("Original prescription").wait_for(timeout=3000)
    assert p.locator("img").first.evaluate(
        "async image => {await image.decode(); return image.naturalWidth > 0}", timeout=3000
    )
    p.get_by_text("Close", exact=True).click()
    p.get_by_text("Sign out").click()
    p.get_by_text("Welcome back").wait_for(timeout=4000)
    p.get_by_text("Need help signing in?").click()
    p.get_by_role("link", name="Open the patient simulator").click()
    p.fill("[name=secret]", os.environ["DEMO_SECRET"] + "0")
    p.get_by_text("Sign in", exact=True).click()
    p.get_by_text("Confirm ₹120").wait_for(timeout=4000)
    print("browser success")
    p.set_default_timeout(12000)
    p.on("dialog", lambda d: d.accept())
    p.get_by_text("Confirm ₹120").click()
    p.get_by_text("Cancel reservation").wait_for()

    def login(role):
        p.get_by_text("Sign out").click()
        p.locator("[name=secret]").wait_for()
        p.goto(url + "#staff")
        p.fill("[name=login]", role)
        p.fill("[name=secret]", os.environ["DEMO_SECRET"])
        p.get_by_text("Sign in", exact=True).click()

    login("pharmacy")
    p.get_by_text("To pack", exact=True).click()
    p.fill("[name=text]", "test")
    p.fill("[name=expiry]", "2035-01-01")
    p.get_by_text("Approve & pack").click()
    p.get_by_text("Packed", exact=True).wait_for()
    p.get_by_text("Close", exact=True).click()
    login("ops")
    p.get_by_role("button", name="Dispatch", exact=True).last.click()
    p.get_by_text("Mark delivered").click()
    p.get_by_text("Delivered", exact=True).wait_for()
    p.get_by_text("Sign out").click()
    p.get_by_text("Welcome back").wait_for()
    assert not errors
    print("All four roles verified")
