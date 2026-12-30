## Provider and delivery completion, 30 December 2026

Approved-staging messaging, signed callback handling, encrypted verified contacts, STOP opt-out and uncertain-send safeguards are implemented and covered by the backend suite. Staff-assisted virtual COD checks the current payable total; pharmacy pickup has its own persistent record. No real money movement or external provider calls were used.

Verified: backend **200 passed**; frontend lint, **5 web tests**, production build and bundle check; Ruff; acceptance evidence **M01–M14 passed**; workspace diagnostics **0 files**. See the latest [handoff](HANDOFF.md) for exact commands and limitations. Twilio account credentials, approved templates and private managed files remain external staging dependencies. Production stays locked; no deployment is authorized.

## Connected redesign integration check, 29 December 2026

The current uncommitted frontend design was built in training mode and verified against a fresh synthetic Compose/PostgreSQL database. The full project browser walkthrough passed across all four roles; the outdated sample refill name in its assertions was aligned with Metformin. Lint, all five web tests and the connected training build passed. An unauthenticated workspace request still returns 401. The temporary test database and volumes were removed; a separate synthetic-only connected preview remains available locally for review. Backend contracts, real data, external messaging and real payments were not changed or used. No commit or push was made. See HANDOFF.md and acceptance/evidence/2026-12-29-design-integration.md.

## Requested local review verified, 29 December 2026

The three local implementation commits are under focused testing followed by the complete CI sequence. Existing focused checks passed. Two added regressions demonstrated incorrect virtual debits after reservation or pack expiry before the worker processed them. The payment endpoints now check expiry under the order lock. Ten affected tests passed on fresh PostgreSQL. Owner registration, verification and resend now preserve password spaces, matching sign-in. All 20 registration/access checks passed. The focused browser controls, full empty-install journey and complete Compose browser sequence passed. The earlier upload timeout did not recur after the harness began waiting explicitly for the upload response. Frontend CI and database recovery passed. The complete backend suite passed 192 tests in 315.90 seconds. The Python dependency gate reports the existing Pillow finding, and the current release-image gate fails with 1 CRITICAL and 94 HIGH findings. No listed fixed versions were reported. Fix commits a9fad70 and 0fa73b9 are local. Exact commands and results are in acceptance/evidence/2026-12-29-local-verification.md. Functional verification passed, while overall CI remains failed at its dependency and image gates. No push, merge or deployment has been made.

## New-control integration saved

Opening inventory, delivery acceptance/totals, notification read/unread controls and saved communication mappings are implemented in the UI and PostgreSQL. Their focused API and browser checks passed. The new settings fit desktop, tablet and mobile widths. A reproduced navigation overlap was corrected. External messaging activation and public deployment remain disabled. No repeated broad suite or security scan was used for this feature pass.

## Opening inventory and delivery totals

New pharmacies can explicitly record a medicine's initial stock once. Duplicate opening entries are rejected; receipts and adjustments remain available afterward. Dispatch users now see persisted-workspace counts for awaiting dispatch, in-transit, failed, completed and held deliveries. Related focused checks passed. Main milestones are saved locally as 1bd50fa and 9ec7b51; no push or deployment occurred.

## Communication configuration implemented

Organisation owners can now save SMS/WhatsApp template mappings by event and language in their browser. The account/service IDs and mappings persist in PostgreSQL through migration 022 with ownership checks and revision conflicts. This prepares the existing Twilio contract. External sending remains disabled and authentication secrets stay in private operator configuration. The main connected-application milestone is committed locally as 1bd50fa.

## Active implementation, 28 December 2026

The latest owner instruction prioritises missing application features and focused checks. Dynamic organisation, pharmacy, virtual finance and connected-delivery workflows are implemented. Latest additions include notification read/unread filtering, approval notices, pharmacy totals and immutable delivery acceptance through migration 021. Four related checks and TypeScript compilation passed. The broad run was stopped on instruction. Existing completed checks remain baseline evidence; do not repeatedly rerun them. No source was pushed and no public service was deployed. See HANDOFF.md for the next implementation step.

## Current completion integration

The empty-database API journey passed across an independently registered clinic and pharmacy, dynamic staff and medicine setup, genuine virtual debit and delivery settlement. Finance and RC4 regression modules passed 19 tests after the membership join correction. The new bootstrap and reports require their next focused rerun. New UI compilation passes, but browser and real process restart verification are pending. See the current milestone at the top of HANDOFF.md for exact state and next steps.

## Completion assignment Phase A

Explicit proxy trust, client/account login throttling and HTTP validation feedback are implemented. Settings/proxy tests passed 48 checks. Account-access tests passed 13 checks in disposable PostgreSQL. The active brief now requires persistent virtual accounting, with live payment integration outside scope. Next milestone is empty-database organisation onboarding and dynamic catalogue setup.

## Public product work ? 28 December 2026

Integrated reviewed follow-up 08d6bc3 on release/public-readiness with the existing QR changes preserved. Implemented patient worker savepoints, filtered failure metadata and expired opening-lot handling. The combined-branch run finished with 161 passes and one QR regression assertion failure. The QR test omitted the return reason now required by the reviewed parcel flow; its input was corrected and all 19 delivery tests passed on a fresh database. The two new worker and expired-stock regressions passed separately. Four diagnostic tests, five frontend tests, frontend lint, Ruff and the production build passed. The application is still under development for public release. Live payments, authentication hardening, administrative workflows and deployed release verification remain outstanding.

# MedLoop publication, 26 December 2026

## Training QR payment

- Implemented an order-specific QR, simulated payment confirmation, quantity matching at handover and a pharmacy distribution record. Existing cash-on-delivery orders use their original flow.
- Verified PostgreSQL migration and delivery regression tests in an isolated training database. Passed 13 delivery tests and a Chrome walkthrough across desktop, tablet and mobile viewport sizes. The example recorded ₹120 collected, ₹15 for the courier, ₹5 for MedLoop and ₹100 remaining for the pharmacy.
- Verified five frontend tests, the training build and the production bundle filter. The focused formatting check passed for all edited frontend files. Full frontend formatting still reports a pre-existing issue in `web/Delivery.tsx`.
- The full backend suite passed 142 tests. Restarted the local training stack on port 8002, verified migration 013 and the new UI, and confirmed that the existing delivered training order was preserved. Diagnostics found zero project log files.

## Current outcome

Public GitHub publication is verified: https://github.com/SathvikHegade/MedLoop, branch `master`, source release commit `16c95d483c070dc8fbce562e7b1059610d7b9eab`. Anonymous API/page access returned HTTP 200 and the remote source commit matched local HEAD. All seven source-history commits and staged changes passed redacted Gitleaks scans. Generated local Graphify files are excluded from the new source tree without deleting the local graph. Twilio work is deferred and preserved outside the release candidate; external messaging remains simulated/off. This documentation follow-up advances HEAD; publication commits skip heavy CI and do not claim a fresh hosted Actions result.

Essential publication checks passed: production frontend build, bundle inspection, Ruff and workspace diagnostic scan (zero generated diagnostic files). The previous full-suite and browser results below remain historical; those runs were not repeated.

One isolated deployment smoke check passed on disposable PostgreSQL 16: 12 migration records through 012 via the actual cloud migration entrypoint, private schema, API and worker startup, homepage/health responses, all five staff-role logins, unauthenticated access rejection and CSRF-header enforcement. Temporary processes and database were removed. No hosted migration or credentials are implied.

Cloud release is blocked. The selected Supabase Free organisation already has two active projects, `DataForge` and `Secure_Note`, matching the published active-free limit. No unrelated project has been changed and no subscription purchase is authorised. The existing image security gate also remains closed (latest exact-image scan: 1 CRITICAL / 94 HIGH; stable upstream fixes remain unavailable). No hosted migrations, demo accounts, Render service or live application URL exist. The current root Blueprint is an earlier paid staging proposal, excluded from free-resource authorisation.

Render workspace `sathvik` was checked; no MedLoop service exists and unrelated services remain unchanged. No infrastructure cost was incurred. A free-only demo targets $0 within quotas once capacity and security blockers are resolved; the historical paid Blueprint is not an authorised or completed free-demo configuration. No usable hosted account credentials have been issued.

Next: owner resolution of free Supabase capacity, then stable security remediation and a restricted free-demo launcher/configuration before cloud provisioning. Do not repeat full suites, provision paid resources, bypass security gates or expose the local training configuration publicly.

## Historical RC5 engineering

## RC5 active milestone

Current Git HEAD: `82f31ac`. Existing RC5 changes remain uncommitted; preserve the staged workflow rename and other worktree changes. Migration history is through 012.

Latest verified: full backend suite **140 passed in 273.06 seconds** on fresh PostgreSQL 16 tmpfs; frontend lint, **5 tests**, production TypeScript/Vite build and bundle check passed; Ruff check/format passed for both changed Python files. Render's official JSON Schema 2020-12 accepts the updated Blueprint. The production-UI candidate `sha256:69b8c55ffe66219a6508079d035e1f2666a75f1ed9bbc577c92e18947c87fa89` contains no training marker.

Unfiltered Trivy 0.77.0 scan of that exact image: **1 CRITICAL, 94 HIGH, 200 MEDIUM, 175 LOW, 32 UNKNOWN**; no CRITICAL/HIGH finding has a listed fix. Debian Trixie libxml2 CVE-2026-6653 and Pillow 13.0.0 CVE-2026-137940 remain unresolved. Exact scan rows and SBOM are `acceptance/evidence/2026-12-26-rc5-image-findings.csv` and `acceptance/evidence/2026-12-26-rc5-image-sbom.cdx.json`. Keep staging and production security gates closed.

The root `render.yaml` now uses distinct API/worker/migration DSNs and runs `python -B cloud_entry.py migrate` in the paid API pre-deploy phase. No remote workspace was selected; no source was published, no resources were created, and no charges or deployment occurred. Planning cost is about $14/month for Render plus eligible free Supabase, or around $34/month with an additional paid Supabase project in an existing Pro organisation, before usage/tax.

Next: verify the 16-step headed fictional RC5 lifecycle on a fresh isolated Compose project (not port 8003); run the migration launcher against disposable PostgreSQL; then review diffs and prepare exact destination/cost/security approvals. Production approval remains separate.

## Takeover verification checkpoint, late 25 December

- At takeover, Git HEAD was baseline `831dccc590a9038bfb22d37d6ce22ca46984ef87` on `master`, with no later commit. This checkpoint changes no application code; the Dockerfile modification was already present and remains untouched.
- Graphify 0.9.112 produced a code-only graph with 1,431 nodes and 3,656 edges in `graphify-out/graph.json`, including SQL migration extraction. See [the architecture map](docs/architecture-overview.md). Documentation and image files were manually traced rather than semantically extracted.
- Graph health check found no missing/dangling endpoints, but 64 same-endpoint relation-variant groups and 3 self-loops; query projection reduces 3,656 raw edges to 3,589. Confirm relation semantics in source.
- `pip-audit 2.10.1 -r requirements.lock` reports one known issue: Pillow 13.0.0 / CVE-2026-137940, with no patched PyPI release available at check time. The app's PNG/JPEG-only path and lack of ImageMath use reduce the advisory's reachability but do not clear the dependency finding.
- Current saved image evidence remains unresolved and inconsistent: `rc4-security.csv` has 1 critical / 94 high (85 open, 10 new) for its candidate digest; the 19 December `image-scan.txt` reports 1 critical / 84 high. The current Dockerfile has not been built or scanned because the Docker Desktop Linux engine is unavailable. Debian's tracker still marks the flagged Trixie libxml2 version vulnerable.
- Targeted remediation of critical `libxml2` CVE-2026-6653 is blocked: Debian marks Trixie (current stable) vulnerable and lists the fix only for Forky/testing or Sid; no `python:3.12-slim-forky` tag was found. Do not switch to testing or mix unstable libraries without an approved, buildable path.
- User decision: wait for a Trixie stable security update; do not pursue a custom backport or testing-base migration. Production remains locked.
- `cfn-lint 1.64.0 deploy/aws.yaml` passed with no findings. This is static lint only; no AWS account validation, change set or deployment was performed. Production remains locked.
- Details and source links: [release check evidence](acceptance/evidence/2026-12-25-release-check.md). No application code changed, so backend/frontend regressions were not rerun.

### Next task

Obtain a maintained, stable Python 3.12 base containing the Trixie libxml2 fix (or wait for a Trixie backport). Then restore the isolated Docker build/scanner capability, build the release image from the reviewed source, bind the SBOM and scan report to its exact digest, reconcile the saved 84-vs-94 HIGH discrepancy, and disposition every remaining image finding. Re-audit when Pillow publishes a patched release. Keep production disabled; run regression suites only after code or dependency remediation and use a disposable synthetic database.

## Previous RC4 verification, 25 December 2026

## Full regression and frontend verification (earlier on 25 December)

At the earlier 25 December checkpoint, the application source passed the backend regression suite on a freshly emptied disposable PostgreSQL 16-bookworm database: **118 passed, 1 warning in 58.54 seconds**. The frontend checks passed: Prettier lint, 5 Node date/refill tests in `npm run test:web`, TypeScript, Vite production build and `node tools/bundle_check.mjs`. `ruff check .` passed; the repository-wide `ruff format --check .` still flags the pre-existing, unedited `tools/scan_delta.py`.

The RC4 hardening changes are implemented and verified:

- Finding A: `settings.py` now fails closed on invalid mode, reminder/follow-up day bounds, file-log toggle, activation flags, SMTP port and unreadable managed database configuration. `setup_local.py` preserves an existing empty `.env` and reports safe launcher errors without printing secrets or paths. New tests cover these cases in `test_settings.py` and `test_launcher.py`.
- Finding B: `web/reminders.ts` provides UTC-safe date arithmetic and deferral risk calculation, with 5 tests. The homepage sample refill now previews the run-out risk when deferring, lets the user keep the reminder, pause or defer anyway, and shows the warning after deferral. Staff preview, assisted staff choices, connected patient actions and the `/api/{p}/details` response (`today` from the database) use the same dates. `browser_check.py` now covers the sample preview/confirm/defer flow, the unauthenticated `#staff` sign-in recovery and the connected deferral preview without mutating the shared seed offer.
- Finding C was already correct: unauthenticated `GET /api/work` returns the documented 401 and the browser lands on sign-in; this is now covered in browser QA as well.

Isolated browser QA on port 8015 passed `browser_check.py` (`browser success`, all four roles verified). The standalone `MedLoop.html` and the connected patient view were verified, including the prominent run-out warnings. Evidence and screenshots are in [rc4-verification.txt](acceptance/evidence/rc4-verification.txt), [rc4-deferred-warning-390.png](acceptance/evidence/rc4-deferred-warning-390.png) and [rc4-standalone-preview-390.png](acceptance/evidence/rc4-standalone-preview-390.png). Browser QA containers, volume and temporary config were removed, and `dist` is restored to the production build (no `dist/training`).

Release remains blocked. The dependency audit still reports Pillow `CVE-2026-137940` with no fixed release listed, and the image scan remains at 1 critical and 94 high findings. Local mitigations reduce exposure (PNG/JPEG uploads only, single frame, 8,000,000-pixel cap, RGB conversion and metadata stripping; no `ImageMath` usage found) but do not constitute a fix. External providers, payment transactions, live messaging/delivery and target deployment are disabled or unverified. See [the RC4 acceptance record](acceptance/rc4.md), [release operations](docs/release-operations.md) and [HANDOFF.md](HANDOFF.md).

## Historical implementation and verification notes

The sections below retain earlier implementation and verification records. Where counts or status conflict, the current verified state above is authoritative.

## Earlier implementation and verification status

The latest implementation adds private administrator provisioning, a transactional mail grant check before SMTP delivery, conservative handling of uncertain provider responses, daily backup and minute-level alert timers, and a 22-resource AWS CloudFormation proposal. Source lint, frontend production build, asset checks and three focused operational adapter tests passed. The proposal parsed locally. The final PostgreSQL regression run passed all 68 collected tests in 205.78 seconds. The three new operational adapter tests passed separately after the final atomic-spool adjustment in 2.88 seconds.

The release image rescan completed. It retains 1 critical and 94 high findings. Its CycloneDX inventory is stored outside the project in the private Windows temporary scan directory. The security release gate remains blocked. Installation of timers, cloud provisioning, approved provider credentials, live patient contact routing and professional approvals remain outstanding.

The implementation pass now includes queued SMTP account mail, managed provider HTTP transports, a CloudFormation proposal with separate migration/API/worker tasks, operational alert delivery and Linux backup/alert schedules. Migrations 009–011 add backup, account mail and alert records. The new implementation awaits the final verification pass. External activation still requires verified credentials, provider approvals and deployment authorisation. Real patient messaging routing, contact verification with an approved provider and target infrastructure execution remain externally dependent.

The user requested completion of the remaining implementation before the next verification cycle. Repeated regression, performance and browser runs are paused during this implementation pass. The incomplete work includes production provider routing and callbacks, approved account mail, target infrastructure configuration, backup scheduling and external alert delivery. Provider credentials, deployment authorisation and professional approvals remain external dependencies.

Added a private initial administrator provisioning command with mandatory factors, approved-organisation checks and a governance entry. This addition is implemented and awaits the final verification cycle. It closes the gap between organisation approval and provisioning the first authorised organisation administrator.

Added migration 009 and an operational backup command with exclusive archive creation, external storage, checksum sidecars and persisted completion status. The operator guide covers scheduling and retention ownership. Migration 009 and this command await the final verification pass.

## Verification update, 25 December

Migrations 007 and 008 are applied in the local training instance on port 8003. RC4 adds independent organisation review, scoped membership and partner management, an assisted patient workflow, batch reservation, carrier assignment, settlement history and provider contracts. The React production build and locked Python image built successfully. The runtime image user is `medloop`.

The latest full PostgreSQL run passed 67 tests in 594.74 seconds. The focused staging TLS and production-lock test passed separately. Chromium passed the homepage, clinic, pharmacy, dispatch and two administrator roles at widths 390, 768, 820, 1024, 1366, 1440 and 1920 pixels. The interactive local and AWS diagrams passed Archify validation. The visible browser resumed at pharmacy review after the first upload waiter timed out. The database confirmed version 1 was saved and in review.

The restore drill upgraded two fictional organisations twice, restored the upgraded database in 15.56 seconds and restored the legacy rollback point in 5.11 seconds. Stock, prescription digest, versions, stock holds, pending jobs and order history matched. The first release-image scan timed out. The updated advisory scan against the existing training image completed.

The local workload read 80 directory pages from 1,000 synthetic records with four concurrent callers. Median/P95/P99 were 40.21/126.53/246.14 ms. Eight worker calls with two concurrent callers took 2.125 seconds, with 100 simulated deliveries recorded once. Both workloads reported zero errors. These figures measure code paths on this Windows machine with test load, without a network or production sizing conclusion.

The current advisory database dated 24 December identified 1 critical and 94 high findings in the training image. npm audit found no vulnerabilities. The PyPI audit reported CVE-2026-137940 in Pillow 13.0.0 with no fix listed. The production gate remains closed. [Acceptance evidence](acceptance/rc4.md) · [Security findings](acceptance/rc4-security.csv) · [Release operations](docs/release-operations.md).

Baseline rerun completed. 58 tests passed in 321.38 seconds on fresh PostgreSQL. Port 8003 passed API, heartbeat and four container logging checks. Migration 007 and staff screens implemented. Original 58 tests passed again in 53.52 seconds. Production build and asset checks passed. New test cases in verification. The two source manifests matched RC3 f402a965307335e12cf3f6ae1a453aab9b7ebcd4083ca024cbe9438bad6d1898. The workspace has no Git metadata. Preserve migrations through 006, environment files, volumes and historical evidence.

* Implemented and verified in preflight — six launcher, privacy and release checks, type check, Ruff and frontend formatting. Collected 58 tests. Recorded M01–M14 and A01–A06 passed their evidence check.
* Implemented but unverified on the current environment — connected refill, checkpoint recovery, account activation and delivery. The previous walkthrough closed during a WhatsApp test code request.
* Partial — staff-only organisational review, pharmacy access by assignment, stock movements, local backups and operations reporting.
* Simulated — account mail, phone verification, outbound delivery, courier reports and cash collection.
* Missing at baseline — organisation lifecycle, role administration, independent partner controls, batch receipts, provider contracts, deployment automation and multi-organisation restore evidence.
* Externally blocked — provider approval, target validation and professional review. Production startup stays locked. The historical scan contains 85 package findings, 39 distinct CVEs and 32 packages. No current disposition inferred.

Next prove baseline, test fail-closed permissions and add new migrations. No real data or external deployment.

# MedLoop RC3 delivery updates, 20 December 2026

Starting revision d93a0bbb158baedf1a2544111d9e83185c5f91426ded469ffaf956f0731fc262. Both report checkers passed before editing. The earlier dispatch path sent a generic account prompt and the local courier only recorded handover. The new [delivery workflow](DELIVERY.md) provides direct simulated updates. No live provider or independent Kannada review is available.

The connected parcel checks passed in training. The first focused run exposed a D07 check that ran before reconciliation was due. The corrected test asserts the delay and advances only the fictional job. The clinic, pharmacy and dispatch keyboard checks passed at 390, 820 and 1440. Both private inboxes matched the expected content after the worker restart with no patient session or duplicate. Live channels, staging and production stay blocked.

## Development diagnostics

Verified and moved 19 historical build, database, suite, browser and dependency diagnostics to the user-local MedLoop logs archive with matching SHA-256 hashes. No acceptance evidence moved. The initial 43 evidence files and M01–M14 report have combined digest 746af2839d349ac51374940a36f81931402cb52f2ab4e2ec2783fab3da42adff.

Console defaults, masking and real rollover passed. Two full runs each passed all 58 suite checks. Both frontend builds, bundle inspection and lint passed. Recreated the four existing training services on 8003. All nine table counts matched across restart. All four containers use a 5 MB limit with three backups. Read-only scan found zero diagnostic files with no skipped directories. Running API probes, access and recovery, four roles, M03, M05, M12, M13 upgrade twice and restore in both directions, partial return and quarantine passed.

Verified revision f402a965307335e12cf3f6ae1a453aab9b7ebcd4083ca024cbe9438bad6d1898 in the source and running training folder. See [D01–D08 and regression evidence](acceptance/delivery.md), the [M01–M14 matrix](acceptance/results.json), [A01–A06](acceptance/access.json) and [logging instructions](DEVELOPMENT-LOGGING.md). The earlier account and RC2 sections below are historical. The current training instance is on 8003. Preserve existing volumes and do not replay seed-dependent checks there. Next release work needs independent Kannada and provider eligibility review as well as the unresolved RC2 security and target gates. No live channel or deployment was enabled.

## Account access baseline

RC2 manifest f4e9c416e9800d57206addcafbd03d447bd2829667faaaa7808df481d586a609 matched all shipped files. The recorded M01–M14 evidence check passed. Signed out at 127.0.0.1:8002, Chrome 390 and 1440 showed no staff application, activation or reset, and no lost-code help. Local passwords only. CLI provisioning and assigned clinic reissue already exist.

Access revision d93a0bbb158baedf1a2544111d9e83185c5f91426ded469ffaf956f0731fc262. [A01–A06](acceptance/access.json) passed locally. 44 tests passed including 32 RC2 regressions. The isolated Docker project on port 8003 passed the account, four-role and M05 browser checks. After moving Request access above the mobile form, 16 signed-out layout and accessibility checks passed. See [account verification](ACCOUNT-ACCESS.md) for the review process, failed attempts, commands and remaining dependencies. Training mail only.

The separate demo at http://127.0.0.1:8004/#staff passed the same 16 signed-out checks. RC2 remains on 8002. Next run `python tools/check_access.py --require-pass` before changing the tested revision. Validate authenticated operator provisioning and real tenant mapping before a staging rehearsal. No live messaging or deployment authorised.

## RC2 evidence and independent release blockers

The local demonstration is verified. Production startup is locked. No real data, live transport, external deployment or charges. Starting source manifest SHA-256 405C5B59743692243F08C25F3B354EF6086B82ED2EC6C17E220EEB4C0ED39E5E. Handoff arrived extracted without Git metadata.

* 32 pytest checks passed against disposable PostgreSQL 18.4. All M01–M14 results, procedures and evidence are in [the matrix](acceptance/results.json) and [report](REPORT.md).
* Fresh Windows Docker PG16.16 launch on 8002, restart persistence, two browser contexts for M05, live process restart during review, second timed cycle, partial handover and restricted quarantine passed. The working demo has the first offer available.
* The Debian 13 API image still has 1 critical and 84 high scanner findings. [Findings](acceptance/evidence/image-scan.txt) and [target gates](OPERATIONS.md) remain open. Local simulation and a one-case restore cannot establish target readiness.

Active follow-up is security triage. First rerun `python tools/check_acceptance.py --require-pass` and inspect the recorded libxml2 finding against the current base image. Queue an authorised staging restore with isolated credentials, then provider sandbox validation and qualified clinical, pharmacy, privacy and legal review. No external changes are authorised.

To reproduce locally, use a fresh copy and `python tools/windows_check.py` with the [documented prerequisites](OPERATIONS.md). Keep existing .env files and volumes. Never run mutating browser scripts against shared records.
