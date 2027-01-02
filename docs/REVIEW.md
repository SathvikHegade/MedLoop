# MedLoop — Company Review Pack

## Live link
- **Public beta URL:** https://medloop-0n1u.onrender.com/ (deployed from `render.free.yaml`, `production/` only, `PUBLIC_DEMO=1`).
- **Branch:** `review/company-beta`
- **Public beta accounts:** Shown directly in the permanent top beta bar when `PUBLIC_DEMO=1` is enabled (reusable credentials for `clinic`, `pharmacy`, `delivery`, and the sample patient `Meera Rao`). No admin access or password changes are available in public beta mode.

## Repository structure
Only `production/` is deployed to Render.

| Path | Purpose |
| --- | --- |
| `production/` | Deployable FastAPI API, durable worker (`service.py`), PostgreSQL schema & migrations (`migrations/`), `Dockerfile`, `hosted_demo.py`, `public_demo.py`, `reset_sample.py`, and React/TypeScript/Vite frontend (`web/`). |
| `testing/` | Pytest suite (`test_*.py`), state-machine verifier (`tools/state_machine_check.py`), browser/accessibility/bundle scripts (`tools/`), and historical acceptance evidence (`acceptance/`). |
| `docs/` | Architecture, operations, handoff, status, and this review guide. |
| `render.free.yaml` | Free-tier Render Blueprint for the `PUBLIC_DEMO=1` public beta (API + supervised worker in one container, external services and payments off). |
| `.github/workflows/medloop.yml` | CI workflow targeting `production/` and `testing/`. |

Note: `MedLoop-Test/README.md` is intentionally kept unchanged per repository rules.

## Verified test and build results
All checks below were executed on branch `review/company-beta` against fresh disposable PostgreSQL 18 clusters and clean builds:

| Check | Result | Notes |
| --- | --- | --- |
| Full backend suite (`TEST_EMPTY_DB=yes pytest -q`) | **218 passed** (471.43s, exit 0) | Run at commit `f1aaa3e` with uncommitted Phase 4 files present; includes `test_state_fixes.py` (8 tests) and `test_public_demo.py` (7 tests). |
| Phase 4 focused backend suite (`test_public_demo.py`, `test_hosted_demo.py`, `test_rc5_deployment.py`, `test_settings.py`) | **78 passed** (73.37s, exit 0) | Re-run after adding the `/api/{p}/recover` guard for the shared sample patient, `Dockerfile` copy fix, and `render.free.yaml` check. |
| Order state machine verifier (`testing/tools/state_machine_check.py`) | **194 / 194 passed** (exit 0) | `allowed` 40/40, `observations` 1/1, `worker` 5/5, `wrong_role` 38/38, `wrong_state` 86/86, `repeat` 10/10, `concurrent` 6/6, `freeze` 4/4, `virtual_finance` 4/4. |
| Frontend tests (`npm run test:web`) | **5 / 5 passed** (exit 0) | UTC-safe refill dates and deferral run-out risk calculation. |
| Frontend lint (`npm run lint`) | **Passed** (exit 0) | Prettier check including `web/beta.css`. |
| TypeScript & Vite production build (`npm run build`) | **Passed** (exit 0) | Emits 2 existing non-fatal Lucide `"use client"` bundler warnings. |
| Production bundle check (`testing/tools/bundle_check.mjs`) | **Passed** (exit 0) | 1 JS chunk verified free of training markers. |
| Python lint (`ruff check .`) | **Passed** (exit 0) | No warnings or errors. |
| Acceptance report check (`testing/tools/check_acceptance.py`) | **M01–M14 passed** (exit 0) | Report metadata check only. |
| Playwright browser check (`PUBLIC_DEMO=1`) | **Passed** (exit 0) | Verified beta bar copy, all 4 shared credential groups, 10 copy buttons + `Copied` feedback, minimize-to-strip persistence across reload, no close button, no horizontal overflow at 390px, all 7 closed routes (`#request`, `#activate`, `#forgot`, `#reset`, `#help`, `#review`, `#organisation`), clinic `Record patient choice` UI (`Withdraw consent` for `Ravi Kumar`, `Confirm refill` for `Meera Rao`), and logins for `clinic`, `pharmacy`, `delivery`, and `patient`. |

## Key fixes included on this branch
- **Batch shelf life (`production/inventory.py`):** Reservations now require a batch expiring **after** the full supply period (`max(depletion, today) + days × packs`), not just unexpired today.
- **Cancelled refill deferral (`production/service.py`):** Patient-cancelled refills move to `Deferred` with `remind_after = today + 7 days` instead of being re-offered immediately. Pharmacy cancellations remain eligible when due.
- **Delivery preserves patient choices (`production/service.py`):** Full and partial deliveries no longer reset the item's chosen `quantity` or `window_name`.
- **Clinic-assisted refill & consent (already implemented):** `POST /api/control/assisted/{patient}` and `AssistedChoices` (`production/web/Clinical.tsx`) let clinic staff record patient decisions (`consent`, `decline`, `confirm`, `skip`, `decline_item`, `messaging`, `withdraw`) with `in_person` or `verified_call` evidence, Notice v2 (English and Kannada), identity confirmation checkbox, idempotency key, and audit logging.
- **Public beta safety (`PUBLIC_DEMO=1`):**
  - Off by default; normal login flow is untouched when unset or `0`.
  - Fixed shared accounts only (`clinic`, `pharmacy`, `delivery`, sample patient `Meera Rao`); admin/org/account/registration endpoints return 404 and admin sessions are rejected.
  - `POST /api/{p}/recover` is blocked (403) for the shared sample patient code so visitors cannot rotate it out from under other reviewers.
  - Permanent, minimisable (never closable) sticky beta bar with exact banner copy and copy buttons for every credential.
  - Private operator reset (`production/reset_sample.py`) refuses to run unless `PUBLIC_DEMO=1`, `MEDLOOP_MODE` is `staging`/`test`, and the database contains no other organisations, admins, or patients.
  - Fixed a React Rules of Hooks crash in `production/web/main.tsx` where navigating to closed beta routes returned early before `useEffect`.
  - Updated `production/Dockerfile` to copy `public_demo.py` and `reset_sample.py`, and updated `render.free.yaml` to set `PUBLIC_DEMO: "1"` and `VIRTUAL_FINANCE: "0"`.

## What is simulated or turned off in public beta
- **Payments:** Off (`PAYMENT_TRANSACTIONS=off`, `VIRTUAL_FINANCE=0`). No real or virtual money moves.
- **External messaging:** Off (`EXTERNAL_COMMUNICATIONS=off`, `ACCOUNT_EMAIL=off`, `DELIVERY_SMS=off`, `DELIVERY_WHATSAPP=off`). No SMS, WhatsApp, or email is sent.
- **Courier tracking:** Off (`COURIER_TRACKING=off`). Delivery updates are performed manually by the shared `delivery` account.
- **Document storage:** External archive off (`DOCUMENT_ARCHIVE=off`). Prescriptions are fictional sample images stored in PostgreSQL.
- **Data:** Fictional sample records only (`Indiranagar` clinic, `Indiranagar Pharmacy`, `Meera Rao`, `Ravi Kumar`, `Anita Das`).

## Known limits
- **Free-tier sleep:** Render free web services sleep when idle; cold starts take tens of seconds and pause the supervised background worker until woken.
- **Shared state:** Because test accounts are shared, one visitor's actions are visible to others (including withdrawing `Meera Rao`'s consent, which blocks that sample patient code until `reset_sample.py` is run privately).
- **Historical container scan findings:** As recorded in `docs/STATUS.md`, previous scans of the `python:3.12-slim-trixie` base image reported unfixed upstream advisories for Debian `libxml2` and `Pillow 13.0.0` (no compatible stable patch listed at scan time). Docker Desktop was not running locally during this session, so the image was not rebuilt or rescanned here.
- **Local diagnostics check:** `testing/tools/check_diagnostics.py` currently reports 1 local file (`.pytest-pg/server.log`) from an earlier local dev PostgreSQL cluster (not tracked by git).
- **Live Render QA & follow-up fixes:** `https://medloop-0n1u.onrender.com/` was audited live across health (`ready: true`, `queue_age: 0`, `failures: 0`), security headers, blocked routes (404), CSRF (403), unauthenticated `/api/work` (401), all 7 closed routes, beta bar copy/minimize/persist, mobile overflow (0px), and all 4 shared accounts. Five issues found during the live audit were fixed and verified locally (30/30 focused backend tests, 5/5 web tests, lint, build, bundle check, and full Playwright E2E with 0 HTTP errors and 0 page errors):
  1. Stopped mounting `CareContext` (`/api/partners/contexts`) in `PUBLIC_DEMO` mode — removes 404 console errors and the `"Not available in this beta."` text from every staff sidebar.
  2. Added `protected_code` to `/api/work` so the clinic modal hides **Reissue patient code** for the shared sample patient (`Meera Rao`), while keeping it for newly invited patients.
  3. Subtracted `--beta-height` from `.shell > .nav` / `.operations > .nav` height so **Sign out** remains visible at the bottom of the left sidebar on desktop.
  4. Balanced the 7-card **Pharmacy overview** grid (4 + 3 instead of 6 + 1 orphan).
  5. Moved patient refill offers above **Refill support** so `ML-001 Offered` and order pricing appear right at the top.
  - *Push and trigger a Render deploy (since `autoDeployTrigger: "off"`) to make these 5 fixes live.*

## 3-minute demo script
1. **0:00–0:30 — Beta framing & public refill example**
   - Open the live link. Point out the permanent top bar (*"Beta version. Shared test accounts. Use sample data only. Payments are turned off."*) and click **Hide sign-in details** → show it collapses to a thin strip and cannot be closed, then reopen it.
   - Scroll to **Refill example** and defer an item to show the UTC-safe run-out warning.
2. **0:30–1:15 — Patient view (`PatientBeta2027!`)**
   - Open `#patient`, copy and paste the **Sample patient** code.
   - Show **Meera Rao**'s active refill offer (Metformin 500 mg / Amlodipine 5 mg). Confirm one refill (note: choosing 2 packs enforces batch shelf life across the full 60-day supply).
3. **1:15–2:00 — Clinic assisted flow (`clinic` / `ClinicBeta2027!` / `246810`)**
   - Sign in on `#staff` using the copy buttons.
   - Open **Ravi Kumar** → expand **Record patient choice** → show `in_person` / `verified_call` evidence, explicit consent/choice wording, and identity-confirmation checkbox (patients don't need to use the app).
   - Mention admin/onboarding routes (`#request`, `#organisation`, `#review`) are disabled in public beta.
4. **2:00–2:40 — Pharmacy & Delivery handoff**
   - Sign in as **Pharmacy** (`pharmacy` / `PharmacyBeta2027!` / `135790`) → pack the confirmed order using the reserved batch.
   - Sign in as **Delivery** (`delivery` / `DeliveryBeta2027!` / `864209`) → accept, dispatch, and mark delivered (note: chosen quantity and time window are preserved across cycles).
5. **2:40–3:00 — Reliability & close**
   - Highlight test coverage: **218** backend tests, **194/194** state-machine transitions (including wrong roles, wrong states, repeated and concurrent requests), **5/5** frontend tests, and **Playwright** verification of the beta UI.
   - Mention that all data is fictional, payments/messaging/tracking are off, and `reset_sample.py` resets the beta database privately between reviews.
