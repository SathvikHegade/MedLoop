# MedLoop RC5 Handoff

Updated 26 December 2026. Git root is D:/MediCare. Application source is MedLoop-Test.

Active milestone is M3 verification/M4 deployment preparation. Starting HEAD is 753f467, beyond the supplied 831dccc baseline. Existing Dockerfile changes now include stable package upgrade, pip 26.3.1 and removal of build-only tooling. Additional RC5 work includes `staging_db.py` in the image and migration 012.

Render and Supabase MCP read-only discovery succeeded. Two Render workspaces are available and the intended workspace is awaiting the user's selection. Supabase has five existing unrelated projects and no medloop-staging project. No resources were changed. There is no Git remote.

Current changes add a configurable PORT, bounded database pools, a private schema for database and LangGraph checkpoints, an asynchronous Supabase private archive through migration 012, a restart-safe cloud secret entry point and a root Render Blueprint. The exact candidate image is `sha256:c8aa4f5dd510480236a9a92f5f1d669c5bc935bdc54978c27196f9d93e619244`; final Trivy CRITICAL/HIGH scan is clean.

The current stable advisories still list Pillow 13.0.0 and Trixie libxml2 as open. Preserve the user's decision to wait for a stable fix. Do not use testing packages or waive the gate. See acceptance/evidence/2026-12-26-security-review.md. Docker Desktop was started successfully and reports 29.7.2, enabling the pending exact-image build and scan.

Next steps: resolve the host Tesseract prerequisite, run the full disposable-database suite with visible warnings, complete the headed fictional lifecycle on an isolated RC5 stack, finish private-schema grant validation, and review secrets/diffs. Then assemble the publication and provisioning approval request. No push, Render/Supabase resource creation or deployment is authorized.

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
