"""Headed staff lifecycle on an explicitly selected disposable RC5 Compose stack."""

import argparse
import os
import subprocess
import sys
from pathlib import Path

import access_browser as host
from playwright.sync_api import sync_playwright


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--compose", type=Path, required=True)
    parser.add_argument("--environment", type=Path, required=True)
    args = parser.parse_args()
    cfg = dict(
        line.split("=", 1) for line in args.environment.read_text().splitlines()
        if line and not line.startswith("#")
    )
    project = cfg["COMPOSE_PROJECT_NAME"]
    if not project.startswith("medloop-rc5-qa-") or cfg.get("MEDLOOP_MODE") != "training":
        raise ValueError("A disposable RC5 training configuration is required")
    executable = os.getenv("DOCKER_EXECUTABLE", "docker")

    def docker(*arguments, script=""):
        result = subprocess.run(
            [executable, "compose", "-f", str(args.compose), "--env-file",
             str(args.environment), "-p", project, *arguments],
            input=script, capture_output=True, text=True, check=True, timeout=90,
        )
        return result.stdout.strip()

    host.docker = docker
    host.launch.settings = lambda *_: cfg
    from live_demo import Tour, explain_error, pause, preflight

    origin, secret = preflight()
    checks = [
        ("directory", "Sign in as clinic staff and open assigned records."),
        ("register", "Register a fictional case and record in-person consent."),
        ("contact", "Verify SMS and WhatsApp independently through the private simulator."),
        ("upload", "Upload the fictional prescription for pharmacy review."),
        ("review", "Review and approve the prescription as the assigned pharmacist."),
        ("inventory", "Inspect available inventory before reservation."),
        ("confirm", "Record a verified patient phone confirmation and reserve stock."),
        ("pack", "Pack the reserved order and record its batch and expiry."),
        ("dispatch", "Assign the courier and dispatch the order."),
        ("progress", "Record the reported delivery checkpoint and estimated arrival."),
        ("inboxes", "Inspect the two private simulated notification inboxes."),
        ("retry", "Record a failed delivery attempt and an authorised retry."),
        ("handover", "Confirm handover and the simulated cash collection."),
        ("schedule", "Verify the next refill and unchanged unrelated prescription line."),
        ("administration", "Inspect the platform administration workspace."),
        ("monitoring", "Inspect actual queue and worker health."),
    ]
    passed = 0
    blocked = False
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(
            channel="chrome", headless=False, slow_mo=1200,
            args=["--no-first-run", "--disable-save-password-bubble"],
        )
        tour = Tour(browser, origin, secret)
        for name, explanation in checks:
            if blocked and name not in ("administration", "monitoring"):
                print("BLOCKED", name, flush=True)
                continue
            print(explanation, flush=True)
            pause()
            try:
                before = tour.errors
                getattr(tour, name)()
                if tour.errors != before:
                    raise RuntimeError("Browser script error")
            except Exception as error:
                print("FAIL", name, explain_error(error), flush=True)
                blocked = True
            else:
                passed += 1
                print("PASS", name, flush=True)
        print(f"Verified {passed} of {len(checks)} staff lifecycle checks.", flush=True)
        browser.close()
    return 0 if passed == len(checks) else 1


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:
        sys.exit("RC5 staff lifecycle could not finish. Check the isolated test stack.")
