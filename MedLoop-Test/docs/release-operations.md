# MedLoop RC4 release operations

This release adds manual organisation verification, organisation-scoped membership, recorded partner approval, assisted patient choices, batch inventory and a settlement ledger. The FastAPI application and worker share PostgreSQL. The React build is served by FastAPI. A single transaction updates the order, stock movement, settlement and outbox where those writes belong to the same operation.

## Run and verify locally

Use Node 24, Python 3.12, Docker Desktop with Linux containers, and Chrome or Playwright Chromium. Keep training in a dedicated workspace with synthetic records. Run the launcher from the application directory to generate a private training configuration, build the training image and start the existing Compose services.

```powershell
py -3.12 -B setup_local.py start
npm.cmd ci
npm.cmd run build
node tools/bundle_check.mjs
docker compose --env-file deployment.example -f compose.secure.yaml config -q
```

Install test dependencies from `requirements-test.lock` on the supported Linux CI runner. Set `MEDLOOP_MODE=training`, `DATABASE_URL` to a dedicated empty synthetic PostgreSQL database and `TEST_EMPTY_DB=yes`. Run `python -m pytest -q`. For the restore drill, set `DRILL_ADMIN` to a local disposable cluster administrator and run `python tools/drill.py`. The drill creates random database names and uses temporary archives outside the project.

The training launcher reports the active loopback URL. Run `python -B tools/live_demo.py --step` from the active training copy. The demo uses Chrome, an independent manager, a new synthetic patient, private test inboxes and simulated cash. Closing the browser ends the walkthrough.

## Hardening verification, 25 December 2026

The current working tree adds fail-closed checks for reminder and follow-up days, file logging, activation flags, SMTP port, mode and database configuration files. The launcher preserves an empty `.env` and reports static errors without secrets or paths. The refill demo and connected flows calculate UTC-safe dates, preview run-out risk when deferring, and warn when the next reminder falls after estimated run-out. Staff preview and assisted choices use the same logic.

Run the frontend tests with `npm run test:web`, the production build with `npm run build`, and the browser walkthrough with `browser_check.py` against an isolated seeded training server. The final local run passed 118 backend tests in 58.54 seconds, 5 Node tests, Prettier lint, TypeScript/Vite build, the production bundle scan and `browser_check.py` on port 8015. `MedLoop.html` and the connected patient deferral were also checked in Chromium. Results and screenshots are in [the verification record](../acceptance/evidence/rc4-verification.txt), [the patient warning](../acceptance/evidence/rc4-deferred-warning-390.png) and [the standalone staff preview](../acceptance/evidence/rc4-standalone-preview-390.png). Disposable QA containers, volume and temporary config were removed and the production `dist` build was restored.

The release gate is still closed. Pillow 13.0.0 is reported under CVE-2026-137940 with no fixed release listed; uploads are limited to PNG/JPEG, single frame, no more than 8,000,000 pixels, converted to RGB with metadata stripped, and `ImageMath` is not used. The saved candidate comparison reports 1 critical and 94 high findings, but a separate 19 December scan reports 1 critical and 84 high; neither is a scan of the current working tree. These mitigations reduce exposure but are not a remediation. The late-day review passed local `cfn-lint` but did not validate an AWS account, create a change set or deploy. Keep production disabled until security disposition, target validation and provider/professional approvals are complete; see [HANDOFF.md](../HANDOFF.md) for the residual-risk register and next actions.

### Late-day recovery check, 25 December 2026

The current lock audit with `pip-audit 2.10.1` reports Pillow 13.0.0 / CVE-2026-137940, with no patched PyPI release available at check time. The upstream fix is merged but not published as a fixed package. The app's PNG/JPEG-only processing path and lack of ImageMath use limit direct reachability; neither is a dependency remediation.

The saved candidate comparison reports 1 critical and 94 high entries, while the older 19 December image-scan evidence reports 1 critical and 84 high. The current Dockerfile was not built or rescanned because the Docker Desktop Linux engine was unavailable. The [Debian tracker](https://security-tracker.debian.org/tracker/CVE-2026-6653) still lists the recorded Trixie `libxml2` version as vulnerable; the pre-existing Dockerfile's `apt-get upgrade` is not evidence that this is fixed. Keep the production release blocked until an exact current image is scanned and every finding is dispositioned.

The Debian release page identifies Trixie as stable and Forky as testing; the fixed `libxml2` package is currently listed for Forky/Sid, not Trixie. A Docker Hub query found no `python:3.12-slim-forky` tag. Do not mix testing/unstable packages into the current image or switch the base without an approved, reproducible Python 3.12 build and regression path.

`cfn-lint 1.64.0 deploy/aws.yaml` passed with no findings. This is local static lint only; no AWS account validation, change set or deployment was performed. Keep service count at zero. Full commands, versions and limitations are in [the release check evidence](../acceptance/evidence/2026-12-25-release-check.md).

## Architecture

The deployable CloudFormation proposal is `deploy/aws.yaml`. It takes the existing VPC, public and private subnets, ACM certificate, HTTPS origin and immutable release-image digest as parameters. It provisions private RDS with encryption, 14-day backups, Multi-AZ and deletion protection, plus separate Fargate API, worker and migration definitions, HTTPS ingress, private object storage, logs and a low-storage alarm. The default service count is zero. The defaults of 0.5 vCPU, 1 GiB per task and db.t4g.small are initial configuration choices awaiting target measurements. The template passes local `cfn-lint`; target account validation and deployment remain outstanding.

Before an authorised deployment, arrange private-subnet access to ECR, CloudWatch and Secrets Manager using approved VPC endpoints or egress. Create distinct least-privilege database principals and DSN secrets after the RDS endpoint is available. Supply a trusted PostgreSQL CA through the release image or a managed file, and set `sslrootcert` accordingly in each DSN. Execute the migration task once and confirm successful completion before increasing service counts. Confirm subscriptions to the generated SNS topic through the organisation’s operations process. The template has been prepared locally and awaits final validation and deployment authorisation.

## Account email and provider configuration

For approved SMTP delivery, configure `ACCOUNT_EMAIL=smtp`, `EXTERNAL_COMMUNICATIONS=approved`, `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_FROM`, `SMTP_PASSWORD_FILE` and `ACCOUNT_MAIL_DIR`. Use an authenticated SMTP service over implicit TLS, normally port 465. The API and worker must share the same durable private mail spool, with restricted filesystem permissions and storage encryption. The API accepts a mail request only after persisting its private spool entry. The worker checks that activation or recovery grants committed and remain valid before submission. It commits an uncertain delivery record before network access and avoids automatic resubmission after ambiguous outcomes. Reconcile uncertain messages using the provider’s record before issuing a new invitation.

The existing Twilio, Razorpay and Shiprocket contract adapters can use `provider_http.ProviderTransport`. Managed secrets come from provider-specific files. The transport restricts destinations, verifies TLS, rejects redirects and applies a five-second timeout. Activation uses the corresponding approval setting in `.env.example`. The message and courier contracts still require provider account approval, recipient routing, approved content templates and sandbox end-to-end verification before connection to real patient workflows. Payment transport requires separate transaction authorisation. The current patient messaging flow uses private synthetic routing and remains the demonstration mode.

## Scheduled operations

The `deploy/medloop-backup.*` and `deploy/medloop-alerts.*` service and timer pairs target an authorised Linux operations host. Install the application at `/opt/medloop`, create a dedicated `medloop` account, provision a root-managed `/etc/medloop/operations.env`, and install PostgreSQL client tools in that host. Set the private backup directory to `/var/lib/medloop/backups` or update both the service write allowlist and environment together. The backup timer runs daily at 02:00 India time. The alert timer runs every minute.

Enable HTTPS alert delivery with `OPERATIONAL_ALERTS=approved` and an `ALERT_WEBHOOK_URL_FILE` containing the receiver URL. The payload contains aggregate health and fixed operational guidance. Identical alerts have a fifteen-minute cooldown. Confirm the receiver and its escalation policy before enabling the timer. These timer files are prepared for installation. They have not been installed or activated on this Windows development machine.

- [Interactive local training stack](local.html).
- [Interactive AWS proposal](aws-proposal.html).

The proposed AWS target uses a public HTTPS load balancer and private ECS Fargate API and worker tasks in Mumbai. A one-time migration task uses its own database principal. Private Amazon RDS stores application state. A future S3 adapter would use encryption, public access blocks and bucket policy restrictions. The current application stores documents in PostgreSQL. Estimate costs using measured request rates, worker hours, RDS storage, backup retention, log ingestion and outbound network needs before choosing a configuration. [AWS ECS region endpoints](https://docs.aws.amazon.com/general/latest/gr/ecs-service.html) · [AWS Fargate pricing](https://aws.amazon.com/fargate/pricing/) · [RDS automated backups](https://docs.aws.amazon.com/AmazonRDS/latest/UserGuide/USER_WorkingWithAutomatedBackups.html).

Azure Container Apps is an alternative if the operating team already uses Azure. Verify zone support in the selected region, configure a continuously available worker and compare managed PostgreSQL, network, retention and observability costs. [Azure Container Apps reliability](https://learn.microsoft.com/en-us/azure/reliability/reliability-container-apps).

Use `.env.example` for placeholders and `compose.secure.yaml` as the reference local staging profile. Provision a verified HTTPS origin, separate migration and runtime roles, managed secret files, private PostgreSQL connectivity, and a monitored backup schedule before target validation. Each PostgreSQL DSN must use `sslmode=verify-full`, a hostname that matches the certificate, and a readable CA bundle configured with `sslrootcert`. Restrict outbound access to approved destinations. Use a lower-privilege database role for runtime and verify required permissions against a restored copy before cutover. Production startup is gated in `settings.py`.

## Workflow and API map

Provision the initial platform administrator from an authorised private console with `python bootstrap.py platform`. The operator enters independently verified identity information and a password interactively. The command enables mandatory single-use factors and records the operator in the governance ledger. After the platform administrator approves an organisation, provision its first administrator with `python bootstrap.py org_admin`. Use the exact approved organisation name. Existing accounts are never promoted by this command. Subsequent clinic, pharmacy and dispatch memberships use the organisation administrator’s access review.

| Area | Code and records |
| --- | --- |
| Access | `accounts.py` manages independent review, activation, one-time verification, sessions and recovery. `governance.py` adds `/api/control` organisation registration, independent decisions, scoped membership and partnerships. |
| Clinic | `/api/directory` searches within assigned records. Clinic record numbers prevent duplicate registrations within the tenant. The assisted route records actor, choice and evidence when the patient gives consent or requests a refill by phone or in person. Phone-assisted changes require a verified number. |
| Pharmacy | `inventory.py` locks the stock row before reserving an eligible batch. Existing untracked stock requires reconciliation when adopting batch tracking. Packing uses the reserved batch. |
| Dispatch | The dispatcher attaches an assigned courier and shipment reference to a packed parcel. The existing parcel routes enforce assignment and ordered events. Location labels are reported checkpoints. |
| Reconciliation | Revocation cancels unpacked reservations and holds handled packs for physical reconciliation. All three ledgers preserve their transitions. An unresolved custody task stays open until a terminal state is recorded. |
| Review graph | OCR finds candidate stock codes. A pharmacy professional reviews the original. A document version owns its PostgreSQL checkpoint. A duplicate completion with the same decision is safe. Clarification returns the case to the clinic. |
| Providers | `providers.py` contains isolated contract methods and an authenticated synthetic payment callback. Twilio and Shiprocket transport credentials and live routing require approved integration. Existing SMS, WhatsApp, courier and cash simulation are training only. |

## Restore and rollback

Schedule `python -B tools/backup.py` on an authorised backup host with PostgreSQL client tools. Set `MEDLOOP_BACKUP_DIR` to a pre-created private directory outside the application folder on encrypted storage. Give the backup identity only the database access required to read the backup. The command creates a uniquely named custom archive, checks that PostgreSQL can read its inventory, writes a SHA-256 sidecar and records completion or failure in `backup_runs`. It captures database errors privately and emits a static failure message. A directory inventory check does not certify recovery. Perform the separate restore drill and monitor both backup age and restore age. Set the retention period with the institution before scheduling archive deletion.

Before migrations, rehearse on a separate restore. Record the image digest and database backup time, confirm independent access and consent data, and reconcile the last completed orders and outbox jobs. During an incident, pause the API and worker before changing databases. Restore a point in time to a separate database. Compare tenant counts, prescription hashes, stock balances and order history against the last safe state. Rehearse sign-in, refill confirmation and dispatch with fictional records before redirecting traffic.

Roll back the application by redeploying the last approved image digest. If its schema is incompatible, use the restore proved compatible with that digest. Copy and reconcile post-backup business records with an authorised database operator before retiring the newer database. Preserve the original source, database and audit records until verification finishes. [ECS deployment circuit breaker](https://docs.aws.amazon.com/AmazonECS/latest/developerguide/deployment-circuit-breaker.html).

## Privacy and incident handling

Draft policy for professional review. Collect contact and prescription data for the agreed refill and delivery purposes. Record consent and the purpose for each channel. A patient can withdraw consent through the clinic, or stop an eligible channel through its provider. Verify identity before corrections or deletion. Keep records only for documented purposes and periods agreed with the institution and required by law. Keep audit and clinical records protected from operational logs. Give patients a contact for access requests, correction, withdrawal or complaints.

Draft staff terms. Use assigned records for care coordination. Confirm identity before changing a contact or prescription. Record the reason for manual review. Share only the minimum necessary information with an assigned pharmacy or courier. Report suspected unauthorised access, disclosure or loss to the institution’s incident lead promptly. The lead isolates affected services, preserves evidence, measures exposure, evaluates reporting and notice duties, and documents recovery.

Obtain qualified Indian privacy, pharmacy and clinical review before handling real patient data. Confirm obligations and effective dates under the DPDP framework, incident reporting requirements, pharmacy licence checks, prescription handling and cross-border processing. Confirm SMS registration and template requirements with the provider. Review WhatsApp policy and local eligibility before requesting any commerce or healthcare use. [MeitY DPDP rules](https://www.meity.gov.in/documents/act-and-policies/digital-personal-data-protection-rules-2025-gDOxUjMtQWa) · [CERT-In directions](https://www.cert-in.org.in/PDF/CERT-In_Directions_70B_28.04.2022.pdf) · [CDSCO acts and rules](https://cdsco.gov.in/opencms/opencms/en/Acts-Rules/) · [TRAI sender guidance](https://www.trai.gov.in/advice-to-senders/) · [WhatsApp business policy](https://business.whatsapp.com/policy).
