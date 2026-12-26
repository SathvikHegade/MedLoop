# MedLoop

MedLoop is a college portfolio project for coordinating prescription review, pharmacy fulfilment, delivery updates and recurring refills. It demonstrates how clinic, pharmacy and dispatch staff can work from one order record while keeping their permissions separate.

**Fictional demonstration only. Do not enter real patient information or use this application for healthcare decisions.** Messaging, payments, phone verification and courier updates use local simulations. Real healthcare production remains disabled.

## Release status

Source: [SathvikHegade/MedLoop](https://github.com/SathvikHegade/MedLoop). Published publicly on 26 December 2026; anonymous repository access and the pushed source commit were verified.

Live application and backend URLs: **not deployed**. Public hosting is blocked by the current image security gate and unavailable Supabase free-project capacity. No hosted demo credentials have been issued. The existing root `render.yaml` describes an earlier **paid staging proposal**, not an authorised free portfolio deployment; do not apply it for the free demo.

## Features

- Staff access requests, independent organisation review, activation and account recovery workflows.
- Assigned clinic records, consent, versioned prescription review and pharmacy approval.
- Inventory, stock reservation, packing, dispatch and delivery exception handling.
- Patient updates through simulated SMS and WhatsApp, without requiring a patient app.
- Per-medicine depletion dates, refill reminders and a warning when deferral would pass estimated run-out.
- Tenant and staff-assignment checks, audit records and durable background jobs.
- Organisation and platform administration, with administrator access kept private.

## Technology and architecture

FastAPI, Python 3.12, PostgreSQL, LangGraph checkpoints, React, TypeScript, Vite and Docker Compose. The application is a modular monolith; PostgreSQL stores orders, document bytes, audit history and queued work.

```mermaid
flowchart LR
    Staff[Clinic / pharmacy / dispatch staff] --> UI[React frontend]
    UI --> API[FastAPI and session authentication]
    API --> DB[(PostgreSQL: records, documents, outbox, checkpoints)]
    Worker[Background worker] --> DB
    Worker --> Simulation[Private simulated notifications and courier events]
    Worker -. Optional private archival .-> Storage[Supabase private storage]
```

The API commits business changes and notification jobs together. The worker processes durable jobs separately. Document access passes through authenticated API routes. Supabase integration preparation uses a private application schema, direct or session pooling, TLS verification and separate migration/runtime roles; hosted migration and storage checks remain pending.

## Application workflow

1. Clinic staff register a fictional case, record consent and submit a sample prescription.
2. Assigned pharmacy staff review the prescription and approve the supply plan.
3. A confirmed refill reserves inventory; pharmacy staff pack the order.
4. Dispatch staff record handover, reported progress and delivery outcomes.
5. The worker updates simulated notification history and schedules the next refill.

## Run locally

Prerequisites: Docker Desktop with Linux containers and Python 3.12. Node 24 is needed only for native frontend development.

```powershell
git clone https://github.com/SathvikHegade/MedLoop.git
cd MedLoop/MedLoop-Test
python setup_local.py start
```

The launcher creates a private `.env`, chooses a local port and starts the API, worker and PostgreSQL. Open the address printed by the launcher. Run `python setup_local.py stop` to stop services while preserving the database. See the [application guide](MedLoop-Test/README.md) for the fictional walkthrough and local credential retrieval.

Do not commit `.env`, connection strings, uploaded documents or credentials. The [.env.example](MedLoop-Test/.env.example) contains placeholders for secure deployment; the local launcher generates its own training configuration. Use only synthetic records and keep external providers disabled. Diagnostics go to the console.

## Demo access

Local staff usernames are `clinic` (clinic), `pharmacy` (pharmacy) and `ops` (dispatch). The local launcher provides the generated staff password through its private terminal shortcuts. `manager` (organisation administrator) and `platform` (platform administrator) are operator-only training accounts. Do not share their passwords or publish administrator credentials.

There is currently no public application login. A hosted release must use separately generated, restricted demonstration credentials and a secure local handoff. Public account creation, arbitrary uploads and real patient onboarding require explicit demo restrictions before exposure; the local training configuration must not be published as a hosted service.

## Verification and limitations

Historical RC5 verification records **140 backend tests passed**, five frontend tests, a production build and bundle inspection. Earlier browser evidence covers role workflows and responsive layouts. These are historical results, not proof of a hosted deployment. See [HANDOFF](MedLoop-Test/HANDOFF.md), [STATUS](MedLoop-Test/STATUS.md), [acceptance evidence](MedLoop-Test/acceptance/results.json) and the [security review](MedLoop-Test/acceptance/evidence/2026-12-26-security-review.md).

Publication checks passed on 26 December: full-history and staged-change secret scans, production build, bundle inspection, Python lint and diagnostic-file hygiene. One disposable PostgreSQL smoke check applied the 12 migration records through 012 and verified API/worker startup, frontend/health responses, five role logins and authentication/CSRF rejection. It did not use a hosted database or repeat the full regression suite. Publication commits skip automatic heavy CI as requested; no new hosted Actions result is claimed.

The latest exact-image scan records 1 critical and 94 high findings, with no listed fixes in that scan. The release gate remains closed. Supabase currently has two active Free projects, exhausting the documented free-project allowance. Existing unrelated projects will not be paused or repurposed. There is no paid infrastructure approval.

Twilio, real SMS/email, payment gateways, external couriers and AWS deployment are deferred. A free Render service sleeps when idle, so a future single-service demo must supervise the existing worker and preserve queued work in PostgreSQL; uninterrupted reminders cannot be promised on a sleeping free service.

See [architecture](MedLoop-Test/docs/architecture-overview.md), [operations](MedLoop-Test/docs/release-operations.md) and the [database and API notes](MedLoop-Test/ENGINEERING.md).
