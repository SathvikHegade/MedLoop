# MedLoop publication handoff

## Provider and delivery completion, 30 December 2026

The approved-staging messaging path is implemented: encrypted verified destinations, organization/template approval checks, SMS and WhatsApp submission, signed Twilio callbacks, STOP opt-out, and notification/delivery status handling. Worker submissions are recorded before network I/O; uncertain outcomes are held for callback/operator review rather than automatically resent. Staff can record virtual COD only after confirming the current order total, and pharmacy pickup is recorded separately from courier acceptance. No real funds are moved.

Verification completed: `TEST_EMPTY_DB=yes python -m pytest -q` passed **200 tests in 217.56 seconds** on disposable PostgreSQL 16. Frontend `npm run lint`, `npm run test:web` (**5 passed**), `npm run build`, and `node tools/bundle_check.mjs` passed. `python -m ruff check .`, `python tools/check_acceptance.py` (**M01–M14 passed**) and `python tools/check_diagnostics.py --workspace` (**0 diagnostic files**) passed. The browser build reported only the existing Lucide `"use client"` bundler warnings.

The messaging tests use an in-process transport; approved Twilio credentials, templates and secret files were unavailable, so no external delivery was attempted. Production deployment remains locked and unauthorized. See [messaging operations](docs/messaging.md) for staging prerequisites.

## Connected design integration verification, 29 December 2026

The current uncommitted UI refresh was built in connected training mode and tested against a newly seeded, isolated Compose/PostgreSQL database. The project browser walkthrough passed for all four roles, covering the public refill deferral, clinic prescription viewing, patient simulator, pharmacy packing and operations delivery. Its outdated sample-name assertions were updated from Medicine A to Metformin. The command menu, staff sign-in surface and unauthenticated `GET /api/work` response (`401`) were also verified.

The staff password field now hides Edge's built-in reveal control so only MedLoop's own show/hide button appears. `npm run lint`, `npm run test:web` (5 tests) and `npm run build:training` passed, and the connected preview was rebuilt; its homepage returns HTTP 200 and unauthenticated `GET /api/work` remains HTTP 401. The browser walkthrough used installed Edge because Playwright's bundled Chromium failed to launch on this host. The end-to-end test database and its volumes were removed afterward; the separate connected preview uses synthetic training data. No backend API or storage contracts changed. No commit, push or deployment was made. See [integration evidence](acceptance/evidence/2026-12-29-design-integration.md).

## Interactive frontend preview, 29 December 2026

Open the local demo at `http://127.0.0.1:5175/`. Choose a sample refill, then follow **Staff preview** and open Anu Rao. The six sample records are fictional. Reloading the page clears the choices. Press Ctrl+K or Command+K to search the available actions. On a phone, open Menu to change the theme.

The frontend now shares light, dark and device themes, navigation, accessible dialogs and loading states. The connected workspace includes a collapsible sidebar, directory filters, prescription upload and image zoom. Pharmacy stock totals count packs nearing expiry only once. The demo opens a single record dialog and has no connected data dependency. No API or storage contracts changed.

Run `npm run dev -- --host 127.0.0.1 --port 5175 --mode demo` from MedLoop-Test to restart the demo. The standalone build for review is in the OS temporary directory under `medloop-ui/MedLoop.html`. The tracked offline file is unchanged.

The production build, lint, CSS formatting and five web tests passed. Chrome checks covered 320, 390, 768, 960, 1024, 1280 and 1440 pixel widths on the landing page and sample directory. The standalone refill walkthrough made no HTTP requests. Browser tests with simulated API responses covered sign-in layout, clinic record loading and retry, image controls, stock and delivery charts, and administration navigation. These checks did not sign in to a live service or upload a real prescription. The build still reports Lucide module directive warnings. Review locally before any commit or deployment.

## Full application design preview, 29 December 2026

The public refill flow, staff workspace and administration-facing surfaces received a distinct sea-glass and deep-teal visual system with coral accents, clear text/status colors, responsive navigation, consistent controls and restrained surfaces. The existing React screens, routes, authentication, API behavior and local assets remain in place. The synthetic staff preview no longer mounts the organization-context selector, preventing a backend request from leaking into the standalone demo.

The built Vite preview is running at `http://127.0.0.1:5175/`. Open `http://127.0.0.1:5175/#directory` for the six fictional staff records. Start it with `npm run dev -- --host 127.0.0.1 --port 5175 --mode demo` from `MedLoop-Test` if the server is no longer running.

Verification passed: `npm run lint`, `npm run test:web` (5 tests), `npm run build`, `npx prettier --check web/design-refresh.css` and `git diff --check`. Browser checks covered 1440px and 390px CSS viewports, the expanding mobile menu, the refill deferral warning (next reminder 18 July, two days after the 16 July run-out estimate), and reduced-motion button transitions (`0s`). No horizontal overflow appeared. These are local UI checks, not backend-connected or production-flow verification.

Desktop and mobile preview screenshots were shown inline during the session. The browser host's file screenshot operation restored its default viewport before capture, so the resulting PNGs did not represent the responsive view and were removed rather than kept as misleading evidence. No commit, push or deployment was made.

## Design refinement preview, 29 December 2026

The shared web theme now uses semantic brand, text, surface, border, focus and status colors; a spacing/radius scale; keyboard-scrollable safe-area-aware dialogs; logical alignment; and pending/pressed feedback. Existing concise headings, Lucide icons, local delivery image, synthetic staff records and flat content sections were retained. The public refill example now uses named sample medicines and clearly states that it is not a prescription or care recommendation.

The local Vite preview is at `http://127.0.0.1:5174/`. Desktop and 390px browser checks passed without horizontal overflow, the sample deferral-risk warning appeared with the expected dates, and reduced-motion mode disables button transitions. `npm run lint`, `npm run test:web` (5 tests) and `npm run build` passed. No backend, real-data, production or hardware-keyboard workflow was exercised. Leave this change uncommitted until the owner reviews the preview.

## Local verification completed, 29 December 2026

The current instruction is to test commits 1bd50fa, 9ec7b51 and 8451658 on release/public-readiness, fix reproduced defects and run the complete CI sequence after focused checks. This supersedes the earlier instruction to avoid broad testing. No push, merge or deployment is authorised.

The initial worktree was clean. Focused registration/access passed 18 checks, inventory passed 7, finance passed 6, courier/dashboard integration passed 2 and notifications/templates passed 2. All used separate disposable PostgreSQL databases. New regressions reproduced wallet debits for an overdue reservation and an expired pack before worker processing. Payment eligibility now checks persisted expiry, consent, review and order state under the order lock. All 10 affected finance and cross-organisation integration tests passed after the fix.

Docker stopped across the interruption and removed the prior disposable database container. A new medloop-qa-1229-db container uses loopback port 64603. The original saved installation and its data were not reset or migrated. Functional fixes are committed as a9fad70 and 0fa73b9. See acceptance/evidence/2026-12-29-local-verification.md for exact commands, failed reproductions and passing reruns. Owner passwords with surrounding spaces previously registered successfully but failed sign-in. The onboarding models now preserve exact password bytes. Both the original and spaced-password API journeys pass, and all 20 registration/access checks passed. The targeted browser controls and the full empty-install journey passed, including acceptance reload, dashboard changes, balanced settlement and API/worker restart. An earlier upload UI timeout did not recur with an explicit upload-response wait. The complete Compose browser sequence also passed. Frontend CI, the recovery drill and Gitleaks passed. Two import-order defects found by CI are corrected. The complete backend suite passed all 192 tests in 315.90 seconds. The Python audit reports Pillow CVE-2026-137940 with no listed fix. The current image scan reports 1 CRITICAL and 94 HIGH findings with no listed fixed version. Its image ID is sha256:91eb8ca7d4960f40359bd6d974abdb8bb1793a5a70a0f4ee7597af6d323b0ecb. The complete CI Compose test project medloop-test-c08bc73992 on port 64605 was stopped with its volumes retained. Temporary evidence is under %TEMP%/MedLoop-qa-1229-ci/evidence. The disposable native-test PostgreSQL container remains separate on port 64603. External sending stays disabled, funds remain virtual and the production lock remains enabled. The application regression checks pass, but the overall release gates remain failed. No unresolved reproducible application defect was found after the fixes. The first browser upload timeout did not recur and its original cause remains unconfirmed.


## Active development checkpoint, 28 December 2026

Branch `release/public-readiness`, starting checkpoint `751e5ee`. The latest instruction is `C:/Users/sathv/.codex/attachments/0b76c649-004c-4558-9b59-8d85037e3a0e/Pasted text.txt`. Implement missing features first, use focused verification and brief notes. Stop repeating broad suites, browser journeys, scans and documentation. Preserve the earlier product requirements and security gates. No push or deployment is authorised.

Implemented across the connected application: independent clinic/hospital/pharmacy registration and private owner verification/recovery, staff activation and roles, profiles and bilateral partnerships, medicine catalogue and batch inventory, persistent virtual funding/payment/QR/COD/settlement/refunds, receipts, notification history, financial reports and cross-organisation workspaces. A genuine empty-database browser journey completed delivery and API/worker restart before the strategy update. New explicit patient invitation access outside training is opt-in with PATIENT_ACCESS=invitation. Default non-training patient access remains closed. Production is still locked.

Latest vertical features: read/unread notification controls and unread filtering for every role, organisation approval notices, pharmacy inventory/fulfilment totals and persistent courier acceptance. Migration 021 adds the immutable delivery acceptance record. Migrations 014-020 cover organisation onboarding, catalogue, virtual ledgers, QR selection, care memberships, pharmacy earnings ownership and service areas. Prior migration files and schema.sql were preserved. Only disposable databases have received these changes.

Focused verification: four checks passed in 22.38 seconds for notification ownership/read state, acceptance assignment/idempotency, cross-organisation integration and restricted onboarding. TypeScript compilation passed. Earlier full integration had 183 passes. The subsequent broad run was interrupted on the owner's instruction and is not evidence of completion. The earlier CI returns workflow and recovery drill finished successfully. Do not repeat them without a relevant change.

Current runtime fixtures: disposable PostgreSQL container medloop-completion-db on loopback 64603, isolated CI stack medloop-completion-ci-1228 on loopback 64604. Its private settings and screenshots are outside the repository in the OS temporary directory. The original installation and volumes were not reset. Never print settings or inbox contents.

Local implementation checkpoint: 1bd50fa. Provider preparation now adds a saved organisation-owned Twilio account/service/template profile, owner-only browser settings, optimistic revision checks and a loader for the existing adapter. Migration 022 stores configuration; it never stores auth tokens or sends messages. Live contact routing, provider callbacks and live delivery remain disabled pending approved access and a separate activation milestone. Account email transport already has the managed SMTP adapter.

The focused communication configuration check passed in 7.53 seconds, and the frontend compiles.

Local provider-configuration checkpoint: 9ec7b51. Newly added opening inventory now records a medicine's initial stock once, with later receipts/adjustments kept separate from legacy opening-lot reconciliation. Delivery dashboards now show assigned-workspace status totals across all pages. The focused opening inventory check passed in 5.69 seconds and the delivery totals/acceptance check passed in 8.90 seconds. The focused browser check passed for new opening stock, saved communication mappings, read/unread toggles and dashboard controls. Communication settings fit desktop, tablet and mobile widths. Fixed a reproduced workspace/sign-out overlap and verified that the two controls no longer overlap. Dashboard totals now use a dedicated responsive grid. No complete patient/refill walkthrough was repeated for this final feature check.

The local implementation milestones are complete for this pass. Preserve the existing source and use focused checks for future changes. External provider delivery/contact routing and live callback verification remain disabled and need approved access plus an activation implementation milestone. Do not claim these are already connected. Public release remains gated and no push/deployment has occurred. The temporary regression API/worker can be stopped without deleting its volumes. The user's original installation is unchanged. Continue only genuinely missing product functionality; do not repeat completed audits or walkthroughs. Use approved access later, keep live sends off. Continue any remaining UI-backed functionality, then one integration check at the final milestone. Keep local commits focused. Public hosting remains blocked by image findings and occupied Supabase free slots; no resource changes or repeated scans are needed now.

The older sections below are historical and may describe work now completed.


## Completion milestone in progress

Working branch release/public-readiness, latest local checkpoint 751e5ee. User brief remains C:/Users/sathv/.codex/attachments/3df6e3bc-ea9a-4a6e-8164-0eff9d894f8f/Pasted text.txt. Commercial launch and real payment integration are outside scope. Only virtual money is used.

New sequential migrations are 014 organisation owner/contact verification, 015 dynamic medicine catalogue, 016 persistent balanced virtual transfers and notifications, 017 explicit QR-at-delivery selection, and 018 care memberships and pharmacy stock ownership. Earlier migrations, including 013, were preserved. These new migrations have run only on disposable test databases, not the user's installation.

Implemented code includes empty startup via start-empty, owner registration without document uploads, recipient-only staff sign-in factors, catalogue and prices, virtual wallets/funding/fees/payment/QR/COD/refunds/settlement, receipts, notifications, financial reports, profile editing, team reassignment, bilateral partnerships and explicit staff workspaces. These are under integration verification. The two organisations have independent accounts and pharmacy-owned stock.

Verified results this turn:
- 48 settings/proxy tests and 13 initial account-access tests.
- 9 onboarding/launcher/organisation checks before membership work.
- 16 account-access and onboarding checks after recipient-only factor delivery.
- 8 finance/reliability checks before membership integration.
- Initial membership regression had 14 failures from one ambiguous SQL role column. Qualified that column and reran finance plus RC4: 19 passed.
- Empty-database onboarding module: 4 passed, including separate clinic/pharmacy registration, staff activation, bilateral acceptance, new medicine and lots, patient consent/upload/human review, refill, virtual debit, delivery, recipient credits and notifications without seed(). This test has since been upgraded to use the actual secure bootstrap function and check reports; rerun it.
- TypeScript compilation passes. Browser and restart verification of the new full flow are still pending. Earlier browser checks are historical evidence.

The isolated Docker container medloop-completion-db was created by this task, ID 8d2d9cf433302ae18534876096f06f52d3b6445a7df4041a2585df52151bd433, loopback port 64603, PostgreSQL 16. Its credential is an explicitly synthetic fixture supplied in tool calls, never a production secret. Disposable databases created during testing remain in it. Each new pytest invocation must use a fresh database because test_app.secret is generated once per process and seed() preserves existing accounts. Reusing a seeded database across processes produces misleading authentication failures.

Exact next steps:
1. Rerun test_onboarding.py after bootstrap/report changes. Test fresh finance+RC4 result is already 19 passes after the join fix.
2. Add focused profile/reassignment/multiple-delivery and cross-organisation revocation/returns tests, stock history/pagination and remaining report checks.
3. Build a training client outside the workspace, run browser workflows with separate contexts and a real process restart. Run existing CI browser scripts in order against an isolated sample stack.
4. Complete remaining configuration/data gaps, run final full suite once stable, current image/security scan, deployment preparation and documentation.
5. Commit verified milestones locally. Do not push or deploy. Keep STATUS.md current and distinguish implemented from verified.

Known remaining work includes browser verification, real restart evidence, complete service-location configuration, report/dashboard review and pagination, advanced partnership/offboarding edge cases, current image findings, optional live messaging access, hosted capacity check and free deployment preparation. Do not describe this branch as finished or production-ready.


## Active completion assignment

The current brief is the owner's attachment at C:/Users/sathv/.codex/attachments/3df6e3bc-ea9a-4a6e-8164-0eff9d894f8f/Pasted text.txt, read in full on 28 December 2026. It supersedes live Razorpay plans. Complete the persistent application with virtual money only, dynamic empty-database onboarding, organisation administration, catalogue, delivery, notifications and accounting. Commercial launch and public deployment are outside scope pending explicit approval.

Branch release/public-readiness contains the reviewed 08d6bc3 baseline and local integration checkpoint 37c4021. Architecture remains FastAPI, PostgreSQL, React/Vite, a durable worker and transactional outbox. Migration 013 is preserved. Existing seed-based tests remain regression evidence, not the required final empty-database acceptance.

Phase A now adds explicit TRUSTED_PROXY_IPS validation, Uvicorn trusted-address configuration, client/account login throttles with successful-attempt reset, and specific HTTP validation feedback. Verified 48 settings/proxy tests and 13 account-access tests against disposable PostgreSQL. Existing worker-isolation and expired-opening regressions passed in the prior turn.

Next milestones in order:
1. Finish dynamic organisation onboarding without legal-document uploads, private administrator activation and staff management.
2. Add configurable medicine catalogue and prices, inventory history and safe assignment management.
3. Replace success-only QR rehearsal with persistent wallets, balanced transfers, configurable fees, settlement, refunds and receipts.
4. Connect in-app notifications, dashboards and reports to stored events and finance.
5. Run the required 27-step empty-database acceptance, existing CI browser scripts, recovery and security checks, then prepare the zero-cost deployment configuration and final report.

External messaging credentials can block live transport verification only. No provider account is required for internal accounting. Real money and real outbound sending remain disabled. The deployment and regulatory gates remain in effect.


## Public product work started on 28 December 2026

The current objective is a publicly releasable product. The local release/public-readiness branch integrates reviewed commit 08d6bc3 and preserves the QR payment work. The original QR work is also retained in a Git stash. The remote review was read in full. Its advice to stop at an internship demonstration is superseded by the owner's public-product objective.

Worker processing now uses a savepoint per patient, with scan rotation outside the savepoint and safe error metadata. Expired opening lots can be recorded at their actual expiry and written off. The worker and expired-stock regression tests passed. The combined run finished with 161 passes and one incompatible QR test input, corrected to include the required return reason. All 19 delivery tests passed after correcting that input. Four diagnostic tests, five frontend tests, lint, Ruff and the production build passed. Earlier browser and image scan results remain historical.

Remaining release work includes trusted proxy and account throttling, independent staff authentication factors, stock and pricing setup, staff reassignment, active dispatch pagination, live payment and messaging integration, failure recovery, image security triage and a verified deployment. The QR checkout remains a local simulation. A live payment provider and pharmacy merchant onboarding are required for actual collection. The owner selected Razorpay and confirmed that the pharmacy merchant account still needs setup. Merchant activation and private credentials are an external dependency for live collection.

Release evidence must distinguish code checks, provider sandbox transactions, and the deployed product. Public readiness requires the real user journeys to pass in the target environment, protected accounts, payment and refund reconciliation, operating documentation, backup restoration and the existing security gates. No numeric quality rating or production readiness has been established.


## Local QR payment and distribution

Migration 013 adds expiring checkout quotes and pharmacy distribution records. The assigned dispatch operator opens **QR payment on delivery** for an in-transit parcel. The local payer page confirms the fixed amount. Handover must match the paid quantity, and an interruption before handover reverses the simulated payment. The assigned pharmacy can record the agreed distribution once after handover. [Training steps](README.md#qr-payment-on-delivery)

The Chrome walkthrough passed at desktop, tablet and mobile viewport sizes. The 13 delivery tests passed on isolated PostgreSQL, including partial handover, repeated confirmation, payout limits, failed delivery and retry. The production assets exclude the training checkout. Live provider integration and fund movement remain outside this change.

## Repository documentation

The root README describes the implemented architecture, fulfilment workflow and database relationships. It links to the local walkthrough and release records. The three diagrams are based on the application source and SQL migrations. Historical publication and deployment evidence follows below.

## Publication checkpoint — 26 December 2026

The final publication brief supersedes the earlier Twilio and paid-staging plans. Public GitHub publication under `SathvikHegade/MedLoop` and isolated free resources are authorised. Paid resources, live providers and real healthcare activation are not authorised.

- Verified GitHub identity: `SathvikHegade`. Created the previously absent public repository at https://github.com/SathvikHegade/MedLoop and pushed `master`. Source release commit `16c95d483c070dc8fbce562e7b1059610d7b9eab` exactly matched the remote branch; anonymous API and repository page both returned HTTP 200. This documentation follow-up will advance HEAD without changing application code.
- Gitleaks 8.30.0 scanned all six existing commits with full history and redacted output: zero findings using the reviewed SHA-256 cache-value allowlist. Generated Graphify output is now untracked and ignored, preserved locally. Source, migrations and historical acceptance evidence remain intact.
- The completed seven-commit source history and staged publication changes also passed Gitleaks with zero findings. The only environment file in the published tree is `.env.example`. The first publication attempt was rejected before execution by automatic approval review; after checking the final brief's explicit destination/history authorisation, the same action was accepted. No force push or unrelated repository change occurred. Publication commits use `[skip ci]` to avoid repeating the full automated suite; no hosted CI pass is claimed.
- Essential current checks passed: TypeScript/Vite production build, production asset inspection, Ruff and workspace diagnostics (zero diagnostic files). No full suite, browser walkthrough or performance benchmark was repeated for publication. Earlier 140 backend passes and five frontend passes remain historical evidence.
- A single disposable PostgreSQL 16 smoke check passed the real `cloud_entry.py migrate` entrypoint (12 migration records through 012), private-schema preparation, API and worker startup, frontend/health HTTP 200, five fictional staff-role logins, unauthenticated HTTP 401 and missing-CSRF-header HTTP 403. The temporary database and processes were stopped; this does not establish hosted readiness or issue usable hosted credentials.
- Twilio is deferred. Its unfinished changes were preserved outside the repository in the OS temporary directory and removed from the release candidate. The interrupted focused run was not accepted as release evidence. Simulation and migration history through 012 are retained.
- Supabase MCP access works for `SathvikHegade's Org` (`rascbguzklfdykjropqp`, Free). `DataForge` and `Secure_Note` are both active. The documented two-active-free-project allowance is exhausted; the generic $0 project quote does not establish capacity. No existing project was changed. Do not upgrade, pause or repurpose projects.
- Reconfirmed Render workspaces; retain the earlier user selection `sathvik` (`tea-d4o1p7q4d50c73a6dbhg`). The current root Blueprint is the historical paid staging proposal and must not be applied for this free portfolio request. No Render service has been created.
- Public runtime exposure remains blocked by the exact-image security gate: 1 CRITICAL / 94 HIGH in the latest scan. Current Debian and Pillow advisories still show no compatible stable fix. Commercial integration and clinical-production reviews are deferred and are not additional blockers for a fictional demo.

Current cloud status: no MedLoop Supabase project, hosted migration, hosted credentials or Render service exists. The selected Render workspace still contains only its unrelated `secure_pad` and `secure_pad_pro` services; they were not changed. Current incurred infrastructure cost is $0. A free-only demo would target $0 within quotas, but no deployable free capacity is available in the selected Supabase organisation. No create/upgrade/pause request was made there.

Next: after the owner resolves free database capacity and compatible stable security fixes clear the release gate, prepare a restricted fictional demo with private administrator credentials, controlled uploads, no public onboarding and a single free web process supervising the durable worker. The current paid staging Blueprint is not a completed free-demo configuration. Do not deploy the current local training configuration publicly or silently omit worker processing. The user explicitly instructed reporting these blockers rather than modifying unrelated projects or bypassing security restrictions.

The RC5 notes below are historical and do not authorise the earlier paid architecture or additional full walkthroughs.

Updated 26 December 2026. Git root is `D:\MediCare`; application source is `D:\MediCare\MedLoop-Test`.

Current Git HEAD is `82f31ac`, beyond the supplied `831dccc` baseline. Preserve the existing RC5 worktree, including the staged workflow rename; no remote is configured. The latest deployment changes are uncommitted and scoped to `cloud_entry.py`, root `render.yaml`, deployment tests, and release evidence/docs.

## Latest verified milestone

- `cloud_entry.py` now selects a distinct API, worker, or migration DSN, strips all database secrets from the child process environment, and routes migration through `staging_db.py migrate`. `render.yaml` uses the paid API plan required for pre-deploy migrations, sets `python -B cloud_entry.py migrate`, and gives API, worker and migration separate credentials. Automatic deploys remain off.
- Six focused launcher regressions passed. The full backend suite passed **140 tests in 273.06 seconds** against a fresh PostgreSQL 16 container using tmpfs; no pytest warnings were emitted. The earlier failed attempt used an incorrect test mode and exposed DSN test-environment leakage; the test now restores `DATABASE_URL_FILE`, and the rerun passed.
- Frontend Prettier lint, **5 Node tests**, TypeScript/Vite production build and asset bundle check passed. The production build emitted two non-fatal upstream `"use client"` bundler notices. Ruff check and format check passed on both changed Python files.
- The Render Blueprint passed the current official Render JSON Schema 2020-12 fetched on 26 December. CLI semantic validation was not run because no Render workspace is selected in the CLI.
- Local production-UI image digest: `sha256:69b8c55ffe66219a6508079d035e1f2666a75f1ed9bbc577c92e18947c87fa89`; built with `UI_BUILD=build`, with no training marker. Exact Trivy 0.77.0 scan used the current DB and no `--ignore-unfixed`: **502 findings (1 CRITICAL, 94 HIGH, 200 MEDIUM, 175 LOW, 32 UNKNOWN)**. No CRITICAL/HIGH result lists a fixed version. Current full CSV and CycloneDX SBOM are in `acceptance/evidence/2026-12-26-rc5-image-findings.csv` and `acceptance/evidence/2026-12-26-rc5-image-sbom.cdx.json`.
- `CVE-2026-6653` remains on Trixie libxml2 `2.12.7+dfsg+really2.9.14-2.1+deb13u3`; Debian still marks Trixie vulnerable and lists no stable fix. Pillow `13.0.0` remains affected by `CVE-2026-137940`; GitHub lists no patched release. The prior wait-for-stable-fix decision stands. Production and staging security gates stay closed.
- No migration was run against a hosted target; no GitHub publication, Render/Supabase project, charge or deployment occurred. Proposed Render compute is about $14/month; Supabase may be $0 only if a Free slot/quota is available, otherwise budget roughly $20/month incremental for an additional project in an existing Pro organisation. See `docs/release-operations.md`.

## Exact next action

Run the 16-step headed RC5 fictional staff lifecycle only on a fresh isolated Compose project and synthetic env file, never port 8003. Then review the complete diff, validate the actual migration entrypoint on disposable PostgreSQL, and prepare the consolidated approval request covering Render workspace, Supabase destination/quota and cost, private GitHub destination, exact release commit, and open vulnerabilities. Do not publish, provision, spend, or deploy before approval; production remains separately locked.

## Historical RC4 handoff

Date: 25 December 2026 (late-day recovery checkpoint)
Source: `D:\MediCare\MedLoop-Test` (git root `D:\MediCare`)
At takeover, verified Git HEAD was `831dccc590a9038bfb22d37d6ce22ca46984ef87` on `master`, matching the supplied baseline; no later commit existed.
Working tree: a pre-existing `MedLoop-Test/Dockerfile` change was present at takeover and has not been modified. This checkpoint adds architecture/release evidence and Graphify output in a separate documentation-only commit.
State: RC4 local hardening reports remain historical; current release gate remains closed.

## Latest takeover checkpoint

- Graphify 0.9.112 generated `graphify-out/graph.json` with 1,431 nodes and 3,656 edges, including SQL migrations. The graph is code-only; docs and images were excluded, and `.env` was ignored by repository rules. See [architecture overview](docs/architecture-overview.md).
- Graph diagnostics found no dangling/missing endpoints; 64 relation-variant groups share endpoints and 3 self-loops are present. The CLI's simple directed projection reduces the graph to 3,589 edges, so verify ambiguous relation variants in source.
- Current lockfile audit found Pillow 13.0.0 / CVE-2026-137940. GitHub's advisory still has no first patched release; the upstream fix PR is merged, but PyPI still reports 13.0.0 as latest. The PNG/JPEG-only processing path and absence of ImageMath reduce the advisory's direct reachability; this is not a dependency fix.
- The saved candidate comparison reports 1 CRITICAL / 94 HIGH (85 open, 10 new), while the 19 December saved image scan reports 1 CRITICAL / 84 HIGH. The candidate digest in the CSV is not tied to a build of the pre-existing modified Dockerfile. The Docker Desktop Linux engine was unavailable, so no current image was built or rescanned.
- Debian's current tracker lists the candidate Trixie libxml2 version under CVE-2026-6653 as vulnerable and does not list a fixed Trixie package. `apt-get upgrade` in the modified Dockerfile is not accepted as a fix absent a patched package and exact-image rescan.
- User selected waiting for a Trixie stable security update. No custom backport or testing-base migration is authorized; keep production locked.
- Targeted remediation found no safe stable base change: Debian still identifies Trixie as stable, the fixed package is listed only in Forky/testing or Sid, and Docker Hub returned no `python:3.12-slim-forky` tag. Do not mix unstable packages into the current image or change the base to testing without an approved, reproducible build/test path.
- `cfn-lint 1.64.0` passed `deploy/aws.yaml` with no findings. This was local static lint only; no AWS account validation, change set or deployment occurred.
- See [release check evidence](acceptance/evidence/2026-12-25-release-check.md). The earlier full suite, browser and frontend results below are historical and were not rerun in this documentation/static-analysis pass.

## Next actions

1. Wait for a Trixie stable libxml2 security update. Do not pursue a custom backport, Forky/testing or Sid packages without explicit approval and a compatible build/test path.
2. Restore isolated Docker build and scanner capability. Build from the reviewed tree, record image/base digests, generate an SBOM, rescan that exact digest, and reconcile the saved 84-vs-94 HIGH count before disposition.
3. Keep the release blocked while awaiting a Trixie stable security update. Re-audit Pillow after a fixed package release; do not treat upload restrictions as remediation.
4. Keep `deploy/aws.yaml` at zero desired service count. Before any authorized target change, validate account-specific networking, IAM, secrets, database roles/TLS, backups and change set. Do not deploy without explicit authorization.
5. After security/dependency fixes, run backend tests only against a fresh disposable PostgreSQL database, then rerun the documented frontend checks and image scan; update acceptance evidence with exact source/image digests.
6. Preserve the existing Dockerfile edit, environment files, databases and volumes. No push or deployment has been made; the documentation-only checkpoint leaves the Dockerfile edit uncommitted.

## Full regression and frontend verification (earlier on 25 December)

- Earlier backend result: **118 passed, 1 warning in 58.54s** on a freshly emptied disposable PostgreSQL 16-bookworm database (25 December 2026); not rerun in the late-day docs/static-validation pass.
- Frontend: Prettier lint, **5 Node tests** (`npm run test:web`), TypeScript, Vite production build and `node tools/bundle_check.mjs` passed.
- Python lint: `ruff check .` passed. `ruff format --check .` still reports only the pre-existing `tools/scan_delta.py` as unformatted; that file was not modified. CI runs `ruff check .`, not format check.
- Browser: `browser_check.py` passed on isolated training server `http://127.0.0.1:8015/` (`browser success`; all four roles verified). The final standalone `MedLoop.html` staff preview and connected patient deferral warning were verified in Chromium with no page errors.
- Evidence: [acceptance/evidence/rc4-verification.txt](acceptance/evidence/rc4-verification.txt), [patient deferral screenshot](acceptance/evidence/rc4-deferred-warning-390.png), [standalone staff preview screenshot](acceptance/evidence/rc4-standalone-preview-390.png), [acceptance/rc4.md](acceptance/rc4.md).
- Cleanup: isolated QA browser API/worker containers, `medloop-qa-browser-mail` volume and temporary `browser.env` were removed. `dist` is the production build; `dist/training` is absent. No commit was created.

## What changed

### Finding A: fail-closed configuration and launcher

- `settings.py`: validates mode at the start of `validate()`; validates `REMINDER_DAYS` (default 5) and `FOLLOW_UP_DAYS` (default 10) as ASCII digits in 1..365; validates `MEDLOOP_FILE_LOGS` (default `0`, allowed `0|1`); validates `EXTERNAL_COMMUNICATIONS`, `OPERATIONAL_ALERTS`, `PAYMENT_TRANSACTIONS` and `COURIER_TRACKING` (default `off`, allowed `off|approved`; `approved` rejected in training); validates `SMTP_PORT` (default 465, ASCII digits 1..65535); reads `DATABASE_URL_FILE` with safe error handling (`"Managed database configuration is unreadable"`) without exposing the path.
- `setup_local.py`: existing empty/whitespace-only `.env` is preserved with a static error explaining how to recover; `entry(action)` catches `RuntimeError` and `OSError`/`CalledProcessError`, emits safe messages to stderr and returns a nonzero code; Docker hint remains for infrastructure failures.
- Tests: new `test_settings.py`; extended `test_launcher.py` (empty `.env` bytes preservation and safe error output).

### Finding B: refill deferral dates and run-out warnings

- `web/reminders.ts`: UTC-safe strict date parsing/arithmetic, `formatDate`, `daysBetween`, `deferralRisk`, `refillTimeline`, `DEMO_MEDICINES`, `demoRefills`; constants `REMINDER_LEAD_DAYS=5`, `DEFER_DAYS=7`, `DEMO_START="2026-06-01"`. Five tests are in `web/reminders.test.mjs`.
- `web/Public.tsx`: demo uses computed dates; "Remind in 7 days" opens confirmation with risk preview and `Keep reminder`, `Pause instead`, `Defer anyway`; after deferring shows the warning and formatted next reminder/run-out.
- `web/StaffPreview.tsx`: sample staff preview shows the deferred warning with next reminder, run-out date and days after run-out.
- `web/Clinical.tsx`: staff `AssistedChoices` accepts optional `today`, computes skip risk from `offer.depletion`, shows the warning in the skip panel and adds the caveat to the confirmation summary.
- `web/main.tsx`: connected patient skip confirmation uses `today` and shows the run-out warning; connected deferred row shows a prominent `.problem` warning with help guidance; passes `today={detail.today}` to assisted choices. `api()` 401 behavior remains intentional: reload on 401 except `login` and `work`.
- `app.py`: `/api/{p}/details` now includes `today` as database `current_date` (`today_in_pilot(c).isoformat()`); covered in `test_app.py`.
- Tooling: `package.json` lint glob includes `web/*.ts`, `web/reminders.test.mjs` and `web/theme.css`; added `test:web`; `.github/workflows/test.yml` runs `npm run test:web` before build. `browser_check.py` adds unauthenticated `#staff` recovery, demo preview/keep/defer checks and a connected deferral dialog preview that is cancelled (so patient 6 remains available for downstream `tools/conflict.py`).

### Documentation updated

- `STATUS.md`, `acceptance/rc4.md`, `docs/rc4-report.md`, `docs/release-operations.md`, `README.md`.
- `MedLoop.html` regenerated by `npm run demo`; review its diff before commit.
- Historical `acceptance/results.json` and `acceptance/rc4-security.csv` intentionally left as historical evidence; do not overwrite them as if they certified the new source revision.

## Residual risks and mitigations

| Risk | Status | Mitigation already present | Residual risk / next action |
| --- | --- | --- | --- |
| Pillow 13.0.0 `CVE-2026-137940` (no fixed package listed) | Open; release blocked | `private_docs.py` accepts only PNG/JPEG, single frame, max 8,000,000 pixels, converts to RGB and strips metadata; no `ImageMath` use found | Upload parsing still runs in-process on untrusted files; a parser bug could cause CPU/memory denial or worse. Keep upload limits, isolate scanning if possible, watch for a fixed Pillow release and rescan; do not treat this as fixed. |
| Release image OS/package findings: 1 critical, 94 high (see `acceptance/rc4-security.csv`) | Open; release blocked | None approved in this pass | Triage libxml2 `CVE-2026-6653` and the remaining HIGH/CRITICAL entries, rebuild from patched bases, rescan, and record validated disposition before production. |
| `deploy/aws.yaml` validation | Unverified | Standalone demo and secure Compose render checks passed; template parses as plain YAML | Custom CloudFormation tags were not validated by PyYAML. Run CloudFormation-aware validation/change set review, verify private egress, RDS roles, secrets, CA/TLS and backup retention before any deployment. |
| Live providers and external actions | Intentionally disabled | Activation flags reject `approved` in training; provider transports restrict destinations and require activation; local training uses synthetic channels | No real SMS/WhatsApp, email, courier, payment or callback was exercised. Provider sandbox approval, template review, credentials and qualified review are required. |
| Staging/production infrastructure | Not exercised | Fail-closed mode validation, secure Compose templates and operational backup/alert timers are present | Dedicated target, target database roles/grants, TLS, restore drill under load, alert routing and human approvals remain open. Production startup stays intentionally blocked. |
| Unauthenticated `GET /api/work` returns 401 | Intentional and tested | Client reloads for 401 except `login` and `work`; unauthenticated browser route reaches sign-in; `test_app.py::test_access` asserts 401 | Do not weaken authentication; keep this documented as expected behavior. |
| `ruff format --check .` | Pre-existing tooling drift | `ruff check .` passes; modified Python files are formatted | `tools/scan_delta.py` was already unformatted; formatting it would be unrelated cleanup. CI does not gate on format check. |

## Verification notes and safe operation

- Full backend run requires a disposable empty database. Never point it at existing training data or port 8003's stack. On the disposable QA database, reset `public` schema to empty before `TEST_EMPTY_DB=yes`.
- Existing installation `D:\MediCare\medloop` has a 0-byte `.env`; preserve it. Existing stacks on 8003 and other ports were already running and were not modified. Keep `.env` files and volumes out of terminal output.
- `browser_check.py` expects a fresh training seed and `DEMO_SECRET`/`MEDLOOP_URL`/optional `CHROMIUM_PATH`. It mutates synthetic patient 1 through the four-role walkthrough. It cancels patient 6's connected deferral confirmation, leaving patient 6 intact for `tools/conflict.py`; do not change that to accept in the shared browser walkthrough.
- The last test database (`medloop-qa-pg`) is disposable and now contains test state after the 118-test run; reset it before reuse. Browser QA containers and temporary config were removed. The disposable `medloop-qa-pg` container may remain running as infrastructure; it is not needed for the final evidence.
- `MedLoop.html` is generated by `node web/standalone.mjs` (`npm run demo`) without using `dist`. Re-run it if frontend demo source changes.
- Final production build command used: `npm run build` then `node tools/bundle_check.mjs`; this removes any earlier `dist/training` marker.

## Next actions from the earlier checkpoint (historical)

1. Security and platform: resolve or obtain validated disposition for Pillow `CVE-2026-137940` and the 1 critical/94 high image findings; rebuild and rescan the release image. Do not enable production while the gate is blocked.
2. Cloud/infrastructure owner: validate `deploy/aws.yaml` with CloudFormation tooling, then exercise a disposable staging deployment with TLS, least-privilege database roles, secret injection, backup/restore and alert routing.
3. Integration owner: obtain provider approval and credentials, validate provider sandbox contracts (especially ambiguous outcomes, STOP handling and callback reconciliation), then approve activation only in an authorised environment.
4. Clinical, pharmacy, privacy and legal owners: review identity, consent, retention, correction, recall and Kannada language coverage before any real patient pilot.
5. Review `git diff` and generated evidence/screenshots; commit only when explicitly requested. Hosted GitHub Actions was not run from this workspace.

- Phase 1 / Allow retry of early scans and separate courier state from location ordering. Local focused tests passed.

- Phase 1 / Resume valid refill cycles only after pharmacy reconciliation. Local focused tests passed.

- Phase 1 / Attribute assisted consent and events to the clinician and record evidence. Local focused tests passed.

- Phase 1 / Require an explicit opening lot and reconcile lot and aggregate counts. Local focused tests passed.

- Phase 1 / Enforce versioned staff parcel commands and hold pharmacy returns. Local focused tests passed.

- Legacy stock follow-up. Withdrawals and expiry can release lot-backed holds without correcting an existing discrepancy. Added two PostgreSQL regression cases. Local simulation passed, database verification pending.

- Browser follow-up. Wait for the patient simulator heading before entering the code. Simulated form ordering passed. Full CI browser sequence pending.
