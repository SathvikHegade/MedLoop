# MedLoop

MedLoop connects clinics, pharmacies and dispatch teams in a shared prescription fulfilment workflow. It keeps the approved prescription, stock reservation, delivery outcome and next refill linked so that each team can act on the same record within its permissions.

## Key Features

- **Organisation and staff management** — organisation review, staff access and recovery, role-based permissions and record assignments.
- **Prescription management** — versioned uploads, OCR-assisted review, approval, clarification and recall.
- **Pharmacy coordination and inventory** — assigned pharmacy partners, stock levels, expiry-aware batch selection and transactional reservation.
- **Fulfilment and dispatch** — packing, delivery windows, courier checkpoints, estimated arrival, failed delivery, retry and partial handover.
- **Recurring refills** — per-item depletion estimates, scheduled offers, reminders and deferral warnings.
- **Background processing and notifications** — durable queues, consent checks and simulated SMS and WhatsApp updates.
- **Audit history** — order transitions, stock movements, consent choices and administrative actions.

## Technology Stack

| Layer | Technologies |
| --- | --- |
| Frontend | React, TypeScript, Vite |
| Backend | Python 3.12, FastAPI, Pydantic, Uvicorn |
| Data | PostgreSQL 16 in local Compose, psycopg connection pooling, SQL migrations |
| Workflow and documents | LangGraph with PostgreSQL checkpoints, Tesseract OCR, Pillow |
| Infrastructure | Docker and Docker Compose, separate API and worker processes |
| Testing and quality | pytest, Playwright, Node.js test runner, axe-core, Ruff, Prettier, GitHub Actions |

## System Architecture

```mermaid
flowchart TB
    UI["React frontend"] -->|"Same-origin HTTP"| API["FastAPI"]
    API --> Access["Session authentication<br/>and authorisation"]
    Access --> Domain["Prescriptions, refills, inventory,<br/>orders and dispatch"]
    Domain -->|"Persists business changes and jobs"| DB[("PostgreSQL<br/>Records and workflow checkpoints<br/>Private document bytes and transactional outbox")]
    DB <-->|"Claims jobs, schedules refills<br/>and records outcomes"| Worker["Background worker"]
    Worker --> Local["Local SMS and<br/>WhatsApp simulators"]
    Worker -.-> Archive["Supabase private archive<br/>Hosted validation pending"]
    Worker -.-> Providers["Live messaging providers<br/>Integration planned"]
```

The local stack runs the API, worker and database in Docker Compose. PostgreSQL is the authoritative document store. The optional Supabase archive adapter copies documents asynchronously. The dashed paths indicate integrations outside the default stack. See the [architecture map](MedLoop-Test/docs/architecture-overview.md) and [delivery design](MedLoop-Test/DELIVERY.md).

## Application Workflow

```mermaid
flowchart TD
    Submit["Clinic submits prescription"] --> Review{"Pharmacy review"}
    Review -->|"Clarification needed"| Submit
    Review -->|"Rejected"| Closed["Return to clinic for follow-up"]
    Review -->|"Approved"| Offer["Schedule a refill offer"]
    Offer -->|"Confirmed"| Reserve{"Stock and batch available?"}
    Offer -->|"Deferred"| Later["Revisit on the reminder date"]
    Later --> Offer
    Reserve -->|"No"| Recheck["Refresh offer or request assistance"]
    Recheck --> Offer
    Reserve -->|"Yes"| Reserved["Reserve inventory and create order"]
    Reserved -->|"Cancelled or expired before packing"| Release["Release reserved stock"]
    Reserved -->|"Batch and expiry verified"| Pack["Pack order"]
    Pack --> Dispatch["Dispatch"]
    Dispatch --> Track["Record courier checkpoints"]
    Track --> Outcome{"Delivery outcome"}
    Outcome -->|"Failed"| Retry["Arrange retry"]
    Retry --> Track
    Outcome -->|"Partial or cancelled"| Hold["Hold for pharmacy reconciliation"]
    Outcome -->|"Delivered"| Next["Update depletion and schedule next refill"]
    Next --> Offer
```

A completed handover advances the delivered item's refill schedule. Delivery exceptions retain an explicit state and next action.

## Database Design

The diagram shows selected foreign keys from the [base schema](MedLoop-Test/schema.sql) and [migrations](MedLoop-Test/migrations). Prescription lines reference a specific document revision through `(patient, version)`. Orders are unique per `(item, cycle)`. A lot reservation links an order to a tenant, SKU and batch.

```mermaid
erDiagram
    PATIENTS ||--o{ DOCUMENTS : has
    DOCUMENTS o|--o{ ITEMS : defines
    ITEMS o|--o{ ORDERS : generates
    ORDERS ||--o| LOT_RESERVATIONS : reserves
    STOCK ||--o{ STOCK_LOTS : tracks
    STOCK_LOTS ||--o{ LOT_RESERVATIONS : supplies
    ORDERS ||--o{ PARCELS : fulfils
    PARCELS ||--o{ PARCEL_EVENTS : records
    PARCEL_EVENTS o|--o{ OUTBOX : queues
    PATIENTS o|--o{ OUTBOX : receives
```

## Engineering Decisions

| Decision | Implementation |
| --- | --- |
| Modular monolith | A single FastAPI application separates accounts, governance, inventory and delivery into modules. The worker runs as a separate process against the same database. |
| Transactional consistency | Order confirmation commits stock, the batch reservation, the order, its stock movement and any eligible notice in one transaction. |
| Concurrency control | Row locks protect patient, order and batch changes. Conditional stock updates check quantity and quoted price. Worker scans use `FOR UPDATE SKIP LOCKED` to avoid claiming rows already being processed. |
| Idempotency | Repeated confirmations for the same item and cycle return the existing order. Unique keys deduplicate order cycles, parcel events and their channel jobs. |
| Transactional outbox | Eligible notices are queued with the business change. Workers process committed rows and recheck notification permission before submission. |
| Tenant isolation | Session roles, tenant-scoped queries and active assignments govern record access. Delivery actions also check the assigned pharmacy and dispatch desk. |
| Job recovery | Notification workers use durable states, bounded retries and local inbox reconciliation. Ambiguous parcel submissions stay pending review when their outcome cannot be verified. |

## Getting Started

Install Python 3.12 and Docker with Compose v2. On Windows, run Docker Desktop in Linux container mode. Use synthetic records and sample documents for all local evaluation.

```shell
git clone https://github.com/SathvikHegade/MedLoop.git
cd MedLoop/MedLoop-Test
python setup_local.py start
```

The launcher creates a private `.env`, selects a loopback port and builds and starts PostgreSQL, the seed job, the API and the worker. Open the address it prints. The seeded staff roles use `clinic`, `pharmacy` and `ops`. Use the launcher's local credential instructions and keep `.env` private. Run `python setup_local.py logs` for console diagnostics and `python setup_local.py stop` to stop the stack while retaining its database volume. See the [local walkthrough](MedLoop-Test/README.md).

For frontend development with Node.js 24, run the following from `MedLoop-Test`. Rebuild the Compose stack with the launcher to serve training assets with the connected API.

```shell
npm ci
npm run lint
npm run test:web
npm run build:training
```

`npm run build` builds the non-training frontend. Native backend development also needs PostgreSQL, Tesseract with English language data, and the Python packages from `requirements-test.lock`. The [operator guide](MedLoop-Test/OPERATIONS.md) covers native setup. The [.env.example](MedLoop-Test/.env.example) documents managed environment settings separately from the generated local configuration.

## Testing and Quality

The RC5 verification recorded **140 backend tests and five frontend tests passing**, with a successful production asset build. A later isolated startup check verified the migration entry point, API and worker startup, health responses and five staff roles. Browser acceptance evidence covers core role workflows. See the [verification history](MedLoop-Test/STATUS.md) and [acceptance scenarios](MedLoop-Test/acceptance/results.json).

## Development Status

MedLoop is under active development. Core operational workflows are implemented. Production hardening, external service integrations and deployment validation remain in progress. MedLoop is not approved for production healthcare operations. Use only synthetic data when evaluating it. Release gates and deployment details are recorded in the [release operations guide](MedLoop-Test/docs/release-operations.md).

## Roadmap

| Area | Next milestone |
| --- | --- |
| Security and hosting | Clear release security gates and validate a managed deployment. |
| Supabase | Verify hosted migrations, restricted database roles and private document archival end to end. |
| WhatsApp and SMS | Validate live delivery, consent and provider callbacks alongside the existing simulators. |
| Transactional email | Validate the SMTP transport and recovery flows with a managed mail service. |
| Courier services | Validate live carrier events and delivery exception reconciliation. |
| Observability | Extend existing health, heartbeat and queue indicators with managed monitoring and alerting. |
