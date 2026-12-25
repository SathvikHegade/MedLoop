# MedLoop architecture map

Reviewed 25 December 2026 against Git HEAD `831dccc590a9038bfb22d37d6ce22ca46984ef87`.
The code knowledge graph is [graphify-out/graph.json](../graphify-out/graph.json), generated with Graphify 0.9.112 in code-only mode: 1,431 nodes and 3,656 edges. SQL extraction was enabled with the optional tree-sitter SQL parser. Graphify excluded 34 documentation files and 36 image assets; the architecture below is based on direct source tracing as well as that structural graph.

## Request and trust boundaries

- The React/Vite SPA is rooted in [web/main.tsx](../web/main.tsx). Its shared `api()` helper sends same-origin requests to FastAPI. `Public.tsx` and `reminders.ts` provide the public/refill experience; `Clinical.tsx` and `StaffPreview.tsx` provide clinic and pharmacy views; `Delivery.tsx` handles contact and parcel screens; `Operations.tsx` and `Accounts.tsx` handle governance and staff access.
- [app.py](../app.py) creates the FastAPI application, installs request/security headers and size checks, and mounts the account, parcel, governance and inventory routers. The application lifespan calls `settings.validate()` before serving requests.
- `app.user()` resolves the hashed session cookie into a role, tenant and optional patient, then checks organisation permission. [service.py](../service.py)'s `lock()` is the common record boundary: it checks tenant, patient ownership, active assignment, consent and the scoped delivery team. Governance approval and membership are managed separately in [governance.py](../governance.py) and [accounts.py](../accounts.py). Queries and mutations use parameterized SQL in the owning transaction; [db.py](../db.py) supplies the pool and migration runner, not an ORM.
- [settings.py](../settings.py) rejects production startup pending release approvals. Provider activation is independently gated; training cannot enable live communication, payment or courier flags.

## Prescription and refill lifecycle

1. Clinic upload enters `app.upload()`, requires clinic access and active consent, and caps the upload at 4 MB. [flows.py](../flows.py) invokes [private_docs.py](../private_docs.py) in a subprocess to validate and normalize PNG/JPEG input, then invokes Tesseract with a timeout. The original, normalized image, OCR text and version are stored in PostgreSQL by `private_docs.documents`.
2. `flows.review()` checkpoints a LangGraph pharmacist review in PostgreSQL. Approval validates the prescription lines and expiry and creates versioned refill items; clarification and rejection return the case for clinic action. `service.change()` checks the submitted version on every action so stale prescriptions cannot create new orders.
3. The worker's `service.tick()` expires/reconciles reservations, marks expiry holds, schedules due reminders and records its heartbeat. Reminder and outbox changes share PostgreSQL state with the application.

## Reservation, inventory and order state

- Patient confirmation is handled in `service.change()` in the request transaction. It validates consent, version, item cycle, assignment, price and delivery window; decrements aggregate stock; creates the order and payment intent; reserves a batch; and records the stock movement and notification.
- [inventory.py](../inventory.py) selects one unexpired batch under row lock and records `lot_reservations`. Cancellation returns aggregate and batch stock and releases the reservation. Packing verifies that the assigned batch and expiry match the reservation.
- Order state and delivery events are separate but coordinated ledgers. [parcels.py](../parcels.py) publishes parcel events and outbox work in the order transaction; migrations add append-only order history, stock movement, payment, governance and lot journals.
- `delivery_api.transition()` in [delivery_api.py](../delivery_api.py) checks the active tenant/pharmacy/desk scope and an explicit state-to-action allowlist before dispatch, retry, failure, partial or delivered transitions. Signed synthetic callbacks are time-bounded, idempotent and sequence-checked. [delivery_contacts.py](../delivery_contacts.py) owns contact verification, consent and scoped routing.

## Workers and external adapters

- [service.py](../service.py) runs the worker loop. It drains staff-account requests and the private SMTP spool, calls `tick()`, then drains the notification and delivery queues. `channels.py` and `delivery_channels.py` own retry, suppression, idempotency and uncertain-outcome handling.
- [fulfilment.py](../fulfilment.py) supplies simulated cash and courier implementations behind narrow protocols. [providers.py](../providers.py) contains Twilio, Shiprocket and Razorpay contracts; [provider_http.py](../provider_http.py) enforces activation flags, fixed HTTPS hostnames, TLS, no redirects and bounded timeouts. Contract code is not proof of an approved live integration.
- [ops_agent.py](../ops_agent.py) sends aggregate health alerts only when explicitly activated. Linux backup and alert timers live under `deploy/`; they have not been installed or enabled on this development machine.

## Persistence, deployment and tests

- [db.py](../db.py) owns the bounded psycopg connection pool and migration runner. `schema.sql` creates the initial staff, patient, document, item, order and outbox records. Sorted migrations `002_access.sql` through `011_operational_alerts.sql` add access, fulfilment, parcels, governance, inventory, backup, account mail and alert records. Applied migration checksums prevent silently changing an applied migration.
- [deploy/aws.yaml](../deploy/aws.yaml) is a CloudFormation proposal for private PostgreSQL, separate ECS API/worker/migration tasks and an HTTPS entry point. Its service count defaults to zero. A local `cfn-lint` pass does not validate target account configuration or authorise deployment.
- Backend test coverage is organized in `test_app.py`, `test_access.py`, `test_controls.py`, `test_lifecycle.py`, `test_delivery.py`, `test_operations.py`, `test_operational_adapters.py`, `test_provider_contracts.py`, `test_safety.py`, `test_settings.py`, `test_launcher.py` and related focused modules. `web/reminders.test.mjs` covers frontend date and deferral-risk logic. Historical full-suite counts are recorded in [acceptance/rc4.md](../acceptance/rc4.md); they were not rerun as part of this documentation and static-validation pass.

## Graph limitations

This is a deterministic code graph, not a semantic documentation graph. Graphify intentionally did not ingest docs, screenshots or environment files; unsupported configuration files and `pyproject.toml` do not contribute symbols. Its health diagnostic found no missing or dangling endpoints, but did report 64 same-endpoint relationship-variant groups and 3 self-loops; the simple directed query projection reduces the 3,656 extracted edges to 3,589. Use source code to confirm any edge whose relation matters. `graphify-out/graph.json` is useful for source symbol/import navigation, while this page records cross-layer trust boundaries and workflows that require reading runtime code.
