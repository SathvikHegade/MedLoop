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
    guest = b.new_page()
    guest.goto(url + "#staff")
    guest.get_by_text("Welcome back").wait_for(timeout=5000)
    assert guest.locator("[name=login]").is_visible()
    assert not guest.get_by_text("Patient directory").count()
    guest.close()
    p.get_by_text("Try a sample refill").first.click()
    p.get_by_role("button", name="Remind in 7 days").click()
    p.get_by_text("Defer Medicine A?").wait_for()
    preview = p.locator(".refill .response .problem")
    preview.wait_for()
    preview_text = preview.inner_text()
    assert "3 July" in preview_text and "1 July" in preview_text
    assert "2 days after" in preview_text
    assert p.get_by_role("button", name="Keep reminder").is_visible()
    assert p.get_by_role("button", name="Pause instead").is_visible()
    assert p.get_by_role("button", name="Defer anyway").is_visible()
    assert not p.get_by_text("Medicine A reminder deferred").count()
    p.get_by_role("button", name="Keep reminder").click()
    p.get_by_role("heading", name="Refill Medicine A?").wait_for()
    p.get_by_role("button", name="Remind in 7 days").click()
    p.get_by_role("button", name="Defer anyway").click()
    p.get_by_text("Medicine A reminder deferred").wait_for()
    post = p.locator(".refill .response .problem")
    post.wait_for()
    response_text = p.locator(".refill .response").inner_text()
    assert "3 July" in response_text and "2 days after" in post.inner_text()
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
    p.get_by_role("heading", name="Patient simulator").wait_for()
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
    deferred_context = b.new_context(viewport={"width": 390, "height": 920})
    deferred = deferred_context.new_page()
    deferred.on("pageerror", lambda err: errors.append(type(err).__name__))
    deferred.goto(url + "#simulator")
    deferred.fill("[name=secret]", os.environ["DEMO_SECRET"] + "5")
    deferred.get_by_text("Sign in", exact=True).click()
    skip = deferred.get_by_role("button", name="Remind in 7 days")
    skip.wait_for()
    dialog_message = []

    def dismiss(dialog):
        dialog_message.append(dialog.message)
        dialog.dismiss()

    deferred.once("dialog", dismiss)
    skip.click()
    message = dialog_message[0]
    assert "Remind in 7 days on" in message and "may run out" in message
    assert "Pause instead" in message
    skip.wait_for()
    assert not deferred.get_by_text("Deferred", exact=True).count()
    deferred_context.close()
    assert not errors
    print("All four roles verified")
