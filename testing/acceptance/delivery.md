# RC3 local verification, 20 December 2026

Runtime and test manifest `f402a965307335e12cf3f6ae1a453aab9b7ebcd4083ca024cbe9438bad6d1898` matched in the working source and existing training instance. No Git metadata was available. Tests used Windows, Python 3.12, disposable PostgreSQL 18, Docker training PostgreSQL 16 on loopback 8003, a separate worker process, fictional contacts, private database inboxes and Chrome 159. No real messages, provider calls, production or staging deployment.

## Delivery evidence

| ID | Result | Observations and repeatable evidence |
|---|---|---|
| D01 | Passed locally | `test_d01_two_direct_updates` and `tools/delivery_browser.py`. Clinic verified both channels, pharmacy packed, dispatch entered a courier report. Two private inbox records exactly matched the expected public reference, area, dated IST observation and ETA. No patient session. |
| D02 | Passed locally | The three `test_d02_*` cases checked default off, independent permission, single-channel and no-channel outcomes, verification limits, STOP on a shared route, withdrawal and number replacement. Old jobs were suppressed. |
| D03 | Passed locally | `test_d03_boundaries` checked tenant, role, unrelated pharmacy, unassigned staff and partner revocation. Loss of scope blocked inspection, submission and queued delivery. |
| D04 | Passed locally | `test_d04_replay_and_workers` checked signature rejection, replay, sequence regression, coalescing, changes and two synchronized drains. Chrome dispatched while the Compose worker was stopped. Starting it and restarting it again left exactly one dispatch copy in each inbox. |
| D05 | Passed locally | `test_d05_privacy_times_and_segments` and `test_d05_invalid_report` covered the date boundary, absent or stale observations, old estimates, bad input and private content. Across 45 event and area combinations per language, English measured 35–128 characters and one estimated segment. Kannada measured 35–121 characters and one or two estimated segments. The shared-handset opt-out was exercised in D02. Independent translation and real handset approval remain open. |
| D06 | Passed locally | `test_d06_terminal_and_hold` checked failed attempt, no movement before retry, original observation retained, partial balance with separate reference on hold, recall, cancellation, final delivery and rejection of late tracking. Chrome confirmed handover. The separate return walkthrough verified restricted quarantine and zero inventory discrepancies. |
| D07 | Passed locally | `test_d07_provider_and_receipts` exercised one-channel outage, timeout after submission, a future reconciliation deadline, lookup without resubmission, bounded retries, failed template, paused channel, signature, wrong tenant or channel, replay and receipt ordering. The clinic review queue populated. Inventory and item state stayed unchanged. |
| D08 | Passed locally | Chrome visited the three staff forms at 390, 820 and 1440 pixels, checked focus by Tab and Shift+Tab, used keyboard controls and checked overflow. No patient navigation. `test_d08_no_live` and M14 rejected unsafe activation. Reviewed live copy and release authorisation remain pending. |

## Regression and diagnostic checks

* Two complete runs passed 58 tests each. The final run took 109.87 seconds. The original M01–M14 report and all 43 original evidence files remain unchanged. The report checker validates recorded evidence independently from test execution.
* M13 passed against native disposable PostgreSQL with `python tools/drill.py` using DRILL_ADMIN supplied privately by the workspace test harness. The drill applied migrations twice, restored the upgraded backup, then restored and compared the original legacy snapshot in a separate database. The native test server was stopped after verification.
* A01–A06 training verification passed. Chrome covered review, activation, revocation, password change, reset, help and invitation reissue. All 16 signed-out layout and axe checks passed at 390 and 1440 pixels. Four roles, two-context M05, M03 restart during review, M12 second cycle and partial handover with quarantine passed.
* Both frontend builds, production bundle scan, Prettier, Ruff and Compose configuration checks passed. The bundler warned about module-level directives. The secure configuration was parsed only.
* All four existing training containers were recreated with volumes retained. The initializer exited successfully, PostgreSQL was healthy, and the API and worker were running. Pre/post counts matched for account audit, events, consent, movements, orders, migrations, delivery choices, parcel events and the simulated inbox. These were count comparisons, not a row-by-row audit.
* The three diagnostic tests verified safe console defaults, blocked in-project destinations, filtered exception data and real 5 MB rollover with three backups. The live probe checked the driver settings, worker heartbeat, health and invalid request, correlation IDs and absence of request marker values in Docker output. Raw logs, secrets, screenshots of records and inbox contents are deliberately excluded from evidence.

## Reproduction

From the existing source with dependencies installed, use the disposable PostgreSQL server and launcher supplied with this workspace. The launcher creates and checks an empty test database for each run. The pg_ctl command is only for the stopped, dedicated test cluster. Stop it after testing. Do not run against a shared cluster.

```powershell
$pg = 'C:\Program Files\PostgreSQL\18\bin\pg_ctl.exe'
& $pg -D 'D:\MediCare\pgdata' -o '-p 55487 -h 127.0.0.1 -c log_statement=none -c log_min_error_statement=panic -c log_error_verbosity=terse -c log_min_messages=fatal -c log_parameter_max_length_on_error=0 -c log_parameter_max_length=0 -c logging_collector=off -c log_destination=stderr' -w start
$env:PYTHONPATH = (Get-Location).Path
$env:PYTHONUTF8 = '1'
..\.venv\Scripts\python.exe ..\verify.py --tb=no --show-capture=no --disable-warnings test_delivery.py -x
..\.venv\Scripts\python.exe ..\verify.py --tb=no --show-capture=no --disable-warnings
& $pg -D 'D:\MediCare\pgdata' -m smart -w stop
..\.venv\Scripts\ruff.exe check .
npm.cmd run build
node tools/bundle_check.mjs
npm.cmd run lint
npm.cmd run build:training
..\.venv\Scripts\python.exe tools/check_acceptance.py --require-pass
..\.venv\Scripts\python.exe tools/check_access.py --require-pass
..\.venv\Scripts\python.exe tools/check_diagnostics.py --workspace
```

Use the existing disposable Compose training folder with the same source revision. Browser walkthroughs mutate seeded fixtures. The four-role, conflict and cycle scripts require the original seeded preconditions. Do not repeat them against advanced cases. The delivery check creates its own fictional case. Keep shell debugging and transcripts off. These are the service commands and browser entry points used, with the local launcher reading the training credential privately.

```powershell
Set-Location ..\Delivery-Test
$env:MEDLOOP_URL = 'http://127.0.0.1:8003/'
$env:CHROMIUM_PATH = 'C:\Program Files\Google\Chrome\Application\chrome.exe'
$env:RC3_DISPOSABLE = 'yes'
$env:DELIVERY_DISPOSABLE = 'yes'
docker compose config -q
docker compose build api worker init
docker compose up -d --force-recreate --no-build
..\.venv\Scripts\python.exe tools/check_service_logging.py
..\.venv\Scripts\python.exe tools/access_browser.py
..\.venv\Scripts\python.exe -c "import os,runpy,setup_local as s; os.environ['DEMO_SECRET']=s.settings(False)['DEMO_SECRET']; runpy.run_path('browser_check.py'); runpy.run_path('tools/conflict.py')"
..\.venv\Scripts\python.exe tools/delivery_browser.py
..\.venv\Scripts\python.exe -c "import os,runpy,setup_local as s; os.environ['DEMO_SECRET']=s.settings(False)['DEMO_SECRET']; runpy.run_path('tools/restart_review.py')"
Get-Content -Raw tools/second_cycle.py | docker compose exec -T api python -
..\.venv\Scripts\python.exe -c "import os,runpy,setup_local as s; os.environ['DEMO_SECRET']=s.settings(False)['DEMO_SECRET']; runpy.run_path('tools/returns.py')"
Set-Location ..\MedLoop-Test
$env:SKIP_SCREENSHOTS = '1'
..\.venv\Scripts\python.exe tools/access_screens.py
$env:MEDLOOP_MODE = 'staging'
docker compose --env-file deployment.example -f compose.secure.yaml config -q
```

The [operator handoff](../DELIVERY.md) covers migration, rollback, templates, provider prerequisites and remaining release gates. The [diagnostic guide](../DEVELOPMENT-LOGGING.md) describes the archive, rotation and ongoing checks.
