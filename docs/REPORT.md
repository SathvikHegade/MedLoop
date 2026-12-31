# MedLoop RC2 verification · 20 December 2026

**Local demonstration passed.** A fresh Windows Docker Desktop project served the connected app at http://127.0.0.1:8002/ with a separate worker and a healthy PostgreSQL 16.16 database. The final project was left with the first ₹120 offer available and zero orders. A new extraction may choose a different port.

**Staging is blocked.** Secure Compose configuration rendered locally. Infrastructure, storage encryption, database principals, secrets, TLS and recovery have not been exercised on a staging host. The API image scan still reports one critical and 84 high package findings. The production process refuses to start.

**Live patient use is blocked.** All participating records were synthetic. No external sends, real payment, provider sandbox, live callback, delivery partner, clinical validation or external deployment was exercised. The local results do not establish compliance or certification.

## What changed

The release adds scoped case assignments, one-time invitations, separate messaging consent, recovery, preserved revisions and assigned review. A stale confirmation reloads the case and explains the new review. Inventory reservations, slot proposals, whole-pack partial handover, local cash receipts and quarantine now have explicit transitions. The worker uses leased jobs, a durable local inbox and reconciliation. Readiness includes heartbeat and queue state. Migrations, process controls, non-training frontend builds and a secure deployment template are included.

## Results

The [machine-readable matrix](acceptance/results.json) contains the per-case environment, procedure and evidence path. [Operations](OPERATIONS.md) describes prerequisites, isolation and the required order of browser scripts. Commands in this table are relative to the project. Each pytest invocation requires a new verified empty database. The full recorded run used `python -m pytest -q --tb=short -vv` and passed 32 tests in 29.55 seconds. TestClient and direct service tests used real PostgreSQL 18.4 on Windows. Browser and restart checks used Docker PostgreSQL 16.16 and Chrome 159.0.8154.110.

| Case | Local result | Procedure and observed evidence |
| --- | --- | --- |
| M01 | passed | [Windows check](acceptance/evidence/windows.txt) · `python tools/windows_check.py` occupied 8000, preserved the listener on 8001 and six previously running containers, verified 8002, credential stability, delivery and restart. The real launcher ran without clipboard prompts. Batch-file clicks were not automated. |
| M02 | passed | [Case tests](acceptance/evidence/pytest.txt) · `pytest -k m02` exercised two tenants and patients, unassigned staff, file and action denial, revocation and the delivery projection. |
| M03 | passed | [Restart](acceptance/evidence/browser.txt) · `python tools/restart_review.py` declined upload, clarified v1, replaced it and restarted API and worker at the v2 interrupt. One approved item survived. Replay got 409. |
| M04 | passed | [Date assertions](test_lifecycle.py) · `pytest -k m04` verified July 1, July 16 and August 30 depletion, June 26, July 11 and August 25 offers and the early A handover carrying forward to July 31. |
| M05 | passed | [Two browser contexts](acceptance/evidence/browser.txt) · `python tools/conflict.py` waited for v2 commit. The old offer got 409. Zero orders, zero reservations, stock, audit and message counts stayed unchanged. Both browsers refreshed. |
| M06 | passed | [Concurrent database checks](acceptance/evidence/pytest.txt) · `pytest -k m06` synchronised separate connections. Repeated confirmation used one reservation and one audit entry. Two buyers contending for one pack produced one winner. |
| M07 | passed | [Terms and expiry](test_lifecycle.py) · `pytest -k m07` rejected changed price and unavailable window, then synchronised a packing attempt against expiry of a due reservation. Expiry won once and net debit was zero. |
| M08 | passed | [Partial handover](acceptance/evidence/browser.txt) · `pytest -k m08` and `python tools/returns.py` verified fail, retry, one of two packs delivered, one ₹120 receipt and no second advance. Replay was a duplicate local service command. |
| M09 | passed | [Return queue](acceptance/evidence/returns.png) · `pytest -k "m09 or hold_resolution"` and the mobile return check verified suppression, single cancellation and a restricted quarantine task after withdrawal. |
| M10 | passed | [Process and provider fixtures](acceptance/evidence/pytest.txt) · `pytest -k m10` exited after lease acquisition, reclaimed abandoned work and reconciled an ambiguous simulated acceptance. Signed callback fixtures included repeated STOP and late receipt states. |
| M11 | passed | [Conversation tests](test_lifecycle.py) · `pytest -k m11` exercised both languages, model-free handoff and rejected changed-order and replayed tokens. The mobile check confirmed an evening window. |
| M12 | passed | [Second cycle](acceptance/evidence/browser.txt) · After the Windows walkthrough, run `Get-Content -Raw tools/second_cycle.py | docker compose exec -T api python -`. Two ₹120 deliveries, two reminders, no stale reservation. Cycle two used an injected clock and service commands. |
| M13 | passed | [Recovery](acceptance/evidence/recovery.txt) · `python tools/drill.py` upgraded twice and restored a single populated case. Restore verification took 1.50 s and prior-schema rollback 1.25 s. Stock, image digest, holds and pending work matched. |
| M14 | passed | [Release gate](acceptance/evidence/build.txt) · `pytest -k m14` and `npm.cmd run build` followed by `node tools/bundle_check.mjs` blocked unsafe modes and checked non-training client markers. No successful live startup is claimed. |

## Design and review evidence

* Compare the [original conflict](acceptance/evidence/conflict-6.png) to the [current explanation](acceptance/evidence/conflict-final.png). The review notice stays visible after refresh. A stale action cannot create a reservation.
* [390](acceptance/evidence/home-390.png), [820](acceptance/evidence/home-820.png), [1024](acceptance/evidence/home-1024.png) and [1440](acceptance/evidence/home-1440.png) show the original artwork, band, local typography, faces and parcel. See the [clinic](acceptance/evidence/clinic-1440.png), [sign-in](acceptance/evidence/sign-in-390.png) and [patient offer](acceptance/evidence/fresh-offer.png).
* `python tools/screens.py` found no axe violations on the nine checked views. Keyboard checks include opening and dismissing the menu, selecting a sample item, signing in and returning focus to a record. The patient view had zero horizontal overflow at 200% body font. `python tools/kannada_layout.py` used synthetic client responses and confirmed [Kannada glyphs and long-name wrapping](acceptance/evidence/kannada-390.png). Whole-site accessibility and native-language review are outstanding.
* [Load check](acceptance/evidence/recovery.txt) on Windows AMD64 with eight logical cores added 1,000 records and 100 queue entries. Eighty directory calls at concurrency four took 0.140 s. Eight worker ticks at concurrency two took 0.183 s. Both had zero observed errors. These local in-process times are not service targets.
* [Build checks](acceptance/evidence/build.txt) include TypeScript, Prettier, Ruff, npm audit, direct Python dependency audit and Compose rendering. The Lucide directive warnings were nonfatal. CI was configured and its YAML parsed. No hosted run or cloud publication was attempted.

## Remaining release decisions

| Owner | Smallest next action |
| --- | --- |
| Security and infrastructure | Triage the [Trivy findings](acceptance/evidence/image-scan.txt), starting with libxml2 CVE-2026-6653. The scanned Debian 13 API layers reduced four critical and 117 high package findings to one critical and 84 high. No fix was listed for these entries in that database. Rescan patched images and assess actual exposure, including PostgreSQL and the edge proxy. |
| Platform operator | Provide a dedicated staging host and verify TLS, MFA enrollment, scoped roles, network policy, managed secrets, log redaction, encrypted backups and restore under load. Rehearse cutover without live sends. |
| Integration owner | Obtain provider selection and permission for a sandbox. Bind verified recipients, webhook subscription and approved English and Kannada templates. Validate ambiguous outcomes and independent settlement with the selected courier and payment partners. Current transports are local. |
| Product and accessibility | Review partial Kannada coverage, small-screen tasks, full keyboard and assistive technology paths, page-limited directory filtering and one-desk assignment assumptions with staff. |
| Qualified clinical, pharmacy, privacy and legal reviewers | Review identity verification, permitted pack quantities, consent language, retention and correction handling, recall and custody procedures before any patient pilot. |

See [architecture](ENGINEERING.md), [runbook](OPERATIONS.md) and [current state](STATUS.md). The acceptance checker validates report structure and file presence. The underlying tests provide the behavioural evidence.
