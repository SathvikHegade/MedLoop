# Operations and verification

For RC3 use the [account operator instructions](ACCOUNT-ACCESS.md). Manage staff only on a trusted console. Password recovery revokes links and sessions while preserving the second factor. Issue replacement factors only after a separate identity check. The isolated worker needs read access to staff login, enabled status, tenant and verified address, plus account jobs, delivery grants, help, rate limits and audit writes. Keep password and factor material inaccessible to the worker. Operator responsibilities and non-training delivery remain staging dependencies.

## Local training

Use the [Windows quick start](README.md) in a fresh folder. Docker Desktop must be running in Linux container mode. The project creates a private .env with a unique Compose name, database password, demo secret and loopback port. Keep it in that folder. Reopening the launcher shows the clipboard menu. Stop MedLoop.cmd stops this project and preserves its volume. Avoid printing expanded Compose configuration or inspecting container environments in a shared terminal.

For a noninteractive launch from that folder in PowerShell, with Python on PATH, use the following. The printed address is authoritative.

```powershell
python setup_local.py
docker compose config --quiet
$env:MEDLOOP_NO_OPEN = "1"
python setup_local.py start
docker compose ps
python setup_local.py logs
python setup_local.py stop
```

If the API fails, compare the published port with the generated settings. Inspect init and worker exit states before retrying. A database mismatch requires locating the original folder and credentials. Never reset a volume to repair authentication. A new extraction creates another project.

## Reproduce local evidence

Install Node 24, Python 3.12 and matching PostgreSQL client utilities. Native OCR needs the tesseract executable with English data. The Windows native run used a temporary executable wrapper around tesserocr with English trained data. The clean Docker run used the actual Tesseract CLI. Use a separate virtual environment outside the release directory. If PowerShell blocks npm.ps1, use npm.cmd.

```powershell
python -m pip install -r requirements-test.txt
python -m pip install playwright==1.66.1 ruff==0.17.8
python -m playwright install chromium
npm.cmd ci
npm.cmd run lint
npm.cmd run build
node tools/bundle_check.mjs
python -m ruff check .
python -m ruff format --check .
```

For pytest, use a dedicated, newly created synthetic database on a local verification cluster. Inject DATABASE_URL through the process environment. Unset inherited DATABASE_URL_FILE and any unrelated Compose or tracing settings. The following guard prints only the database name and count. Independently verify that the named target is the new disposable database.

```powershell
$env:MEDLOOP_MODE = "training"
@'
import os, psycopg
with psycopg.connect(os.environ["DATABASE_URL"]) as db:
    info = db.execute("select current_database(),count(*) from pg_tables where schemaname='public'").fetchone()
    print(info)
    assert info[1] == 0
'@ | python -
if ($LASTEXITCODE -ne 0) { throw "Stop and verify the database" }
$env:TEST_EMPTY_DB = "yes"
python -m pytest -q -vv
```

Use another fresh database for tools/workload.py with the same environment checks. It inserts 1,000 records and 100 jobs. Its timings include in-process directory reads and worker calls. The CI definition is .github/workflows/test.yml. The hosted job has not been run from this workspace.

Use a **separate fresh training copy** for browser verification. No .env may exist. Run npm.cmd ci for axe-core. Set CHROMIUM_PATH to an installed Chrome executable only when using it instead of the Playwright browser. Choose a new evidence folder. The first command occupies free 8000 and 8001 sockets during the check, verifies existing listeners, runs the real Python launcher and browser_check.py and restarts this project. It skips the interactive clipboard menu. The scripts below mutate fictional data. Never aim them at a shared system.

```powershell
$env:EVIDENCE = (New-Item -ItemType Directory -Path ".\verification-output").FullName
python tools/windows_check.py
if ($LASTEXITCODE -ne 0) { throw "Check the first failure before continuing" }
$env:MEDLOOP_URL = "http://127.0.0.1:" + (Get-Content .env | Where-Object { $_ -like "MEDLOOP_PORT=*" }).Split("=")[1] + "/"
$env:DEMO_SECRET = (Get-Content .env | Where-Object { $_ -like "DEMO_SECRET=*" }).Split("=")[1]
python tools/conflict.py
python tools/restart_review.py
python tools/screens.py
Get-Content -Raw -Encoding UTF8 tools/second_cycle.py | docker compose exec -T api python -
python tools/returns.py
[Environment]::SetEnvironmentVariable("DEMO_SECRET", $null, "Process")
python setup_local.py stop
python tools/check_acceptance.py --require-pass
```

The checker reads the saved report only. Review test output and screenshots before changing the matrix. Use new synthetic fixtures for another run. The clock patch in second_cycle.py lives in that one test process and may make other synthetic items eligible.

## Monitoring and incident triage

* Check /api/live and /api/health separately. Missing heartbeat beyond 90 seconds returns 503. Check database access, worker health and recent migrations. Compare oldest queue age across polls. Escalate increasing age with no progress or any unknown outcome to the duty operator.
* In the local training folder use `docker compose exec worker python channels.py` for redacted failed job IDs. Only a known unsent, opted-in local dead letter can be retried through `python channels.py replay JOB_ID` inside the worker container. A timeout after acceptance requires inbox or provider evidence. Never blindly resend it.
* On inventory discrepancy, stop new releases for the affected case. Compare orders, movement deltas, batch records and cash receipts. An assigned pharmacist must physically account for released goods before recording quarantine. Inspect the movement and receipt discrepancy count in Inventory. This check does not count physical stock or historical orders that predate the ledger.
* For suspected disclosure, isolate the affected service and disable the account. Preserve timestamped request IDs and audit records. Escalate to the privacy and security owners. Do not paste patient names, secrets, images, raw callbacks or database URLs into tickets. For incorrect handover, stop dispatch, contact the responsible pharmacist through approved channels and preserve the case history. No external notification is automated.
* An assigned clinic can reissue a single-use patient code after verifying identity in person. This revokes existing sessions. A decline stays final. The clinic routes correction and deletion requests to a privacy reviewer. Verify identity, legal retention duties, contractual recipients and backup scope before acting. Record the response and close the request only after review. There is no automatic deletion or legal retention schedule. Withdrawn patients need the clinic's offline request route.
* Staff enrollment requires an operator to verify employment, organisation and role. In an interactive admin environment run `python db.py TENANT ROLE LOGIN` once and `python manage.py factors LOGIN` in a private terminal. Hand over one-time factors separately. Recovery requires `python manage.py recover LOGIN` followed by new factors. Use `revoke` for all sessions or `disable` to bar access. This is a local operational model. Target identity proofing, phishing-resistant MFA enrollment and recovery controls need security review.

## Migration, backup and rollback

db.init checks migration digests and serialises schema changes. Start one migration job before the API and worker. For a local drill, supply DRILL_ADMIN from a private secret store pointing to a disposable PostgreSQL administrator on 127.0.0.1, with PG utilities on PATH. Set MEDLOOP_MODE to training and run `python tools/drill.py`. The drill creates new random database names, loads the supplied schema and a synthetic record, dumps before and after the upgrade, restores both archives separately and checks the image digest, versions, inventory, holds and pending work. It does not drop databases.

For a target rehearsal, quiesce writes and transport, take an encrypted custom-format dump and retain the prior image, config and migration manifest. Restore to a new isolated database with pg_restore using exit-on-error, no-owner and no-privileges. Reapply audited grants and compare counts, hashes, open cases and provider receipts before switching traffic. To roll back, keep the failed database intact and point the previous image at the verified pre-upgrade restore. Account for any writes since the snapshot before switching. Reconcile unknown sends before re-enabling workers. Define recovery objectives with the operator. Local single-case timings cannot establish them.

## Target deployment boundary

```powershell
docker compose --env-file deployment.example -f compose.secure.yaml config --quiet
$env:MEDLOOP_MODE = "production"
docker compose --env-file deployment.example -f compose.secure.yaml config --quiet
```

These commands render configuration only. Keep training and secure projects separate. The target needs a private network named medloop-db-private, external PostgreSQL with encrypted volumes and backups, verified TLS database connections, a trusted TLS certificate for PUBLIC_ORIGIN and separately mounted owner, api and worker DSN files, certificate and key. The target secret manager must control injection and rotation. Ensure the non-root container identities can read only their own files. The internal Caddy listener terminates HTTPS on 8443. Port 443 is the only edge exposure. Validate host routing, egress denial, certificate renewal and secret file permissions before a rehearsal.

Provision an owner only for schema work. Grant application identities only the statements and sequences used by their services. The API needs case data, sessions, checkpoints, inventory and command writes. The worker needs scoped patient scheduling, expiry, inventory, consent, heartbeat, session cleanup and delivery queue access. Deny schema changes and password/factor reads to the worker. Database roles, grants, target secret injection, load limits and restore must be independently tested. No external infrastructure was created.

After target validation, use the secure Compose file with staged settings for an authorised synthetic rehearsal. Production startup is intentionally locked in settings.validate. Its release requires remediation or signed security disposition of image findings, target exercises, authorised provider contracts, operational ownership and qualified clinical, pharmacy, privacy and legal approval. No compliance certification is claimed.
