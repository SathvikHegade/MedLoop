"""Run only in a dedicated, fresh Compose training project with disposable records.
No screenshots, traces, cookies, passwords or mail content in reports.
"""

import json
import os
import secrets
import subprocess
import sys
import time
import traceback
from pathlib import Path

from playwright.sync_api import sync_playwright

root = Path(__file__).resolve().parents[2] / "production"
sys.path.insert(0, str(root))
import setup_local as launch  # noqa: E402


def docker(*args, script=""):
    result = subprocess.run(
        ["docker", "compose", *args],
        cwd=root,
        input=script,
        capture_output=True,
        text=True,
        check=True,
        timeout=60,
    )
    return result.stdout.strip()


def private(script):
    return docker(
        "exec",
        "-T",
        "api",
        "python",
        "-",
        script="from settings import training\nassert training()\n" + script,
    )


def mailbox(address, event):
    for _ in range(18):
        raw = private(f"""
from account_delivery import directory
from db import digest
import json
items=sorted((directory()/digest({address!r})).glob('*.json'),key=lambda p:p.stat().st_mtime_ns,reverse=True)
for item in items:
    record=json.loads(item.read_text())
    if record['event']=={event!r}:
        print(json.dumps(record))
        break
""")
        if raw:
            return json.loads(raw)
        time.sleep(1)
    raise AssertionError("Local delivery deadline")


def button(page, name):
    return page.get_by_role("button", name=name, exact=True)


def field(page, name):
    return page.locator(f"input[name={name}]")


def sign(page, user, value, factor=""):
    if user:
        field(page, "login").fill(user)
        field(page, "factor").fill(factor)
    field(page, "secret").fill(value)
    field(page, "secret").press("Enter")


def finish(page, pw, code=""):
    field(page, "secret").fill(pw)
    field(page, "repeat").fill(pw)
    if code:
        field(page, "factor").fill(code)
    field(page, "secret").press("Enter")


def run(b):
    assert os.environ.get("RC3_DISPOSABLE") == "yes"
    cfg = launch.settings(False, root)
    url = "http://127.0.0.1:" + cfg["MEDLOOP_PORT"] + "/"
    assert url == os.environ["MEDLOOP_URL"]
    assert docker("port", "api", "8000") == "127.0.0.1:" + cfg["MEDLOOP_PORT"]
    assert private("import os;print(os.environ['ACCOUNT_ORIGIN'])") == url[:-1]
    launch.ready(url)
    problems = []

    def page(route, width=390):
        p = b.new_page(viewport={"width": width, "height": 860})
        p.on("pageerror", lambda e: problems.append(type(e).__name__))
        p.set_default_timeout(8500)
        p.goto(url + "#" + route)
        return p

    def empty_screen(p):
        assert p.request.get(url + "api/work").status == 401
        assert p.evaluate("document.documentElement.scrollWidth<=innerWidth")

    address = secrets.token_hex(9) + "@example.test"
    p = page("staff")
    p.get_by_role("link", name="Request access").press("Enter")
    field(p, "email").wait_for()
    assert p.evaluate("document.activeElement.tagName") == "H1"
    p.keyboard.press("Tab")
    assert field(p, "email").evaluate("e=>e===document.activeElement")
    p.keyboard.type(address)
    p.keyboard.press("Tab")
    p.keyboard.type("Indiranagar")
    p.keyboard.press("Enter")
    p.get_by_role("status").wait_for()
    empty_screen(p)
    docker("restart", "api", "worker")
    launch.ready(url)
    p.reload()
    empty_screen(p)
    field(p, "email").fill(address.upper())
    field(p, "organisation").fill("Indiranagar")
    button(p, "Send request").click()
    p.get_by_role("status").wait_for()
    print("A01 pending after restart, no session. A02 duplicate submitted.", flush=True)
    key = private("""import os
from accounts import reviewer_key
from db import connect
with connect() as c:
    print(reviewer_key(c,os.environ['REVIEWER_TENANT'],os.environ['REVIEWER_ADDRESS'],'clinic'))
""")
    op = page("review", 1440)
    op.on("dialog", lambda d: d.accept())
    field(op, "key").fill(key)
    button(op, "Open review queue").click()
    row = op.locator(".review article").filter(has_text=address)
    row.wait_for()
    assert row.count() == 1
    button(row, "Verify and approve").click()
    op.locator("ol code").first.wait_for()
    codes = op.locator("ol code").all_text_contents()
    assert len(codes) == 10
    button(op, "Hide codes and return to queue").click()
    row.get_by_text("invited", exact=False).wait_for()
    email = mailbox(address, "activate")
    user = email["login"]
    old, new = secrets.token_urlsafe(22), secrets.token_urlsafe(22)
    assert email["link"].startswith(url + "#activate/")
    p.goto(email["link"])
    field(p, "repeat").wait_for()
    assert p.url == url + "#activate"
    finish(p, old, codes[0])
    p.get_by_role("status").wait_for()
    empty_screen(p)
    p.get_by_text("Back to staff sign-in").click()
    sign(p, user, old, codes[1])
    p.get_by_text("Patient directory", exact=True).wait_for()
    data = p.request.get(url + "api/work").json()
    assert data["user"]["role"] == "clinic" and not data["patients"]
    assert p.request.get(url + "api/1/details").status == 404
    print("A01 independent review, activation and scoped browser sign-in passed.", flush=True)
    other = page("staff", 1440)
    other.get_by_text("Forgot password?", exact=True).press("Enter")
    field(other, "login").fill(user)
    field(other, "login").press("Enter")
    other.get_by_role("status").wait_for()
    msg = other.get_by_role("status").inner_text()
    button(other, "Request another link").click()
    field(other, "login").fill(secrets.token_hex(8))
    field(other, "login").press("Enter")
    other.get_by_role("status").wait_for()
    assert other.get_by_role("status").inner_text() == msg
    reset = mailbox(address, "reset")["link"]
    assert reset.startswith(url + "#reset/")
    preview = page("staff")
    preview.goto(reset)
    field(preview, "repeat").wait_for()
    assert preview.url == url + "#reset"
    other.goto(reset)
    field(other, "secret").fill(new)
    field(other, "repeat").fill(old)
    button(other, "Change password").press("Enter")
    other.get_by_role("alert").wait_for()
    assert other.evaluate("document.activeElement.classList.contains('access-result')")
    finish(other, new)
    other.get_by_role("status").wait_for()
    assert p.request.get(url + "api/work").status == 401
    finish(preview, new)
    preview.get_by_role("alert").wait_for()
    assert "already used" in preview.get_by_role("alert").inner_text()
    other.get_by_text("Back to staff sign-in").click()
    for value, code in [(old, codes[2]), (new, "")]:
        sign(other, user, value, code)
        other.get_by_role("alert").wait_for()
    sign(other, user, new, codes[2])
    other.get_by_text("Patient directory", exact=True).wait_for()
    assert mailbox(address, "password changed")["login"] == user
    print(
        "A03 old password, missing factor and other session denied. New sign-in and owner notice verified. A04 neutral response, preview, mismatch focus and reuse passed.",
        flush=True,
    )
    assist = page("help")
    field(assist, "login").fill("clinic")
    field(assist, "organisation").fill("Indiranagar")
    button(assist, "Request help").click()
    assist.get_by_role("status").wait_for()
    button(op, "Refresh").click()
    support = op.locator(".review article").filter(has_text="password").first
    support.wait_for()
    button(support, "Record resolution").click()
    op.get_by_text("Support review closed.").wait_for()
    for action, outcome in [("Reject", "rejected"), ("Revoke", "revoked")]:
        applicant = page("request", 1440)
        addr = secrets.token_hex(8) + "@example.test"
        field(applicant, "email").fill(addr)
        field(applicant, "organisation").fill("Indiranagar")
        button(applicant, "Send request").click()
        applicant.get_by_role("status").wait_for()
        button(op, "Refresh").click()
        row = op.locator(".review article").filter(has_text=addr)
        if action == "Revoke":
            button(row, "Verify and approve").click()
            operator_code = op.locator("ol code").first.inner_text()
            button(op, "Hide codes and return to queue").click()
        button(row, action).click()
        row.get_by_text(outcome, exact=False).wait_for()
        if action == "Revoke":
            invitation = mailbox(addr, "activate")["link"]
            assert invitation.startswith(url + "#activate/")
            applicant.goto(invitation)
            finish(applicant, secrets.token_urlsafe(22), operator_code)
            applicant.get_by_role("alert").wait_for()
        empty_screen(applicant)
    print("A02 browser rejection and revocation persisted. Revoked activation refused.", flush=True)
    button(op, "End review").click()
    field(op, "login").wait_for()
    print("A06 legacy support request reached operator.", flush=True)
    button(other, "Invite patient").click()
    field(other, "name").fill("Fictional browser fixture")
    button(other, "Create invitation").click()
    original = other.locator("dialog code").inner_text()
    button(other, "Close").click()
    record = other.locator("button.record").first
    record.click()
    other.on("dialog", lambda d: d.accept())
    button(other, "Reissue patient code").click()
    replacement = other.locator("dialog code").inner_text()
    patient = page("staff")
    patient.get_by_role("link", name="Use an invitation").click()
    patient.locator(".code-help summary").press("Enter")
    patient.locator(".code-help p[lang=kn]").wait_for()
    sign(patient, "", original)
    patient.get_by_role("alert").wait_for()
    sign(patient, "", replacement)
    button(patient, "Agree to sharing").wait_for()
    again = page("simulator")
    sign(again, "", replacement)
    again.get_by_role("alert").wait_for()
    assert not problems
    print(
        "A05 clinic reissued an invitation, old and reused codes denied. Bilingual help and consent visible. No script errors.",
        flush=True,
    )


if __name__ == "__main__":
    try:
        with sync_playwright() as pw:
            b = pw.chromium.launch(channel="chrome")
            run(b)
            b.close()
    except Exception as exc:
        frames = [
            t.lineno for t in traceback.extract_tb(exc.__traceback__) if t.filename == __file__
        ]
        sys.exit(f"Stopped safely: {type(exc).__name__} at browser check lines {frames}")
