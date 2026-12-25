# Application map and design decisions

The [RC3 account workstream](ACCOUNT-ACCESS.md) adds a time-limited, operator-only review queue. Public applicants cannot assign roles. The earlier permissions table describes the RC2 baseline. The operator credential issuer, factor replacement, staff recovery and training mailbox remain private console functions.

## From a browser decision to a committed refill

The public example in web/Public.tsx keeps choices in React state. The single-file demo uses web/StaffPreview.tsx. Neither writes orders. Connected work starts in web/main.tsx. Workspace.act posts the current version and item cycle, then reloads work and details. An HTTP 409 triggers a reread and an explanation. The patient can review a changed quote through Edit packs or delivery window. There is no automatic order on silence.

app.user resolves an opaque cookie against an unexpired session and enabled staff membership. app.action calls service.change inside db.connect. The connection context commits before success is returned. service.lock serialises the patient and checks current assignment. A conditional stock update protects the last pack across different patient locks. A unique item and cycle identifies the order. Repeated confirmation while reserved returns the same ID before the confirmation audit insert. Later-cycle commands are stale. Returned packs never replenish stock automatically.

The separate service.tick selects at most 100 patient rows with SKIP LOCKED and rotates by scan time. It estimates dates, expires reservations, closes expired prescriptions, queues messages and advances the heartbeat. channels.claim leases 25 jobs. Database work is committed before calling the transport. The local inbox inserts once per outbox ID under the patient lock after checking consent and opt-in. A withdrawal suppresses unsent jobs. Delivery to the simulator can be reconciled against the inbox after a crash. A remote timeout would require proof from that provider before replay.

## Permissions

| Actor | Allowed | Boundary |
| --- | --- | --- |
| Assigned clinic | Invite, issue a new code after an identity check, replace or recall, review a data request | Same tenant. No packing or ordering for the patient |
| Assigned pharmacist | Inspect and decide, pack or cancel, resolve callbacks, inspect inventory, record returned goods | Active consent for clinical work. After withdrawal the return queue only shows order number, outstanding count and next action |
| Patient | Consent, optional messaging, supply correction, per-item choice, slot, withdrawal, data request | Only the session patient. No images, other cases, graph controls or audit feed |
| Assigned delivery desk | Dispatch, fail, retry, partial or full handover | Delivery projection only. No image, details, chat or prescription access |
| Operator | Admin console, schema, local job reconciliation | Separate host and DB access. No public administrative route |

A tenant represents one clinic and its partner team. The clinic assigns an individual pharmacist when inviting a patient. One enabled desk account is required for automatic routing. Composite foreign keys bind case and staff to tenant and role. Access is enforced through scoped service operations. Direct DB access is privileged. There is no cross-tenant pharmacy federation or general staff reassignment UI. The upgrade recognises only the supplied training tenant and named role accounts. Other legacy assignments require operator validation. A tenant-wide directory would simplify routing but would expose cases to unassigned staff, as reproduced in the baseline.

Invitations store only a digest, expire in 15 minutes and are consumed under a row lock. Recovery revokes patient sessions. The exception for reusable fictional codes requires training configuration and a marked seed row. Decline is terminal. Consent log rows record v2, actor, choice, messaging and database time. Optional messages default off on new invitations. Legacy consent is preserved without inferring a messaging choice.

## State transitions

| Actor and precondition | Transition | Effects and recovery |
| --- | --- | --- |
| Clinic, active consent | New upload → In review | Keep both sources, close old items, cancel reservations, hold released orders. Start a scoped interrupt |
| Assigned pharmacist, current interrupt | In review → Clarification, Rejected or Verified | Reason, time and reviewer persist. Replace to restart. Approval requires valid expiry, known distinct codes and fixed positive days |
| Worker, verified | Scheduled or due Deferred → Offered | Snapshot price. Opted-in reminder. Expiry blocks ordering independently of follow-up |
| Patient, current offer | Edit, defer, pause, decline, correct or confirm | Edit changes cycle. A pause can resume. Correction recomputes from remaining days. Confirmation reserves for 24 hours |
| Patient or pharmacist, Reserved | Cancelled | Return outstanding quantity once. Worker uses the same release path on expiry |
| Pharmacist, live reservation | Packed | Requires batch and future pack expiry. Units leave available stock only at reservation |
| Desk, Packed | In transit → Failed → In transit | Reason and retry queue. No supply movement on failure |
| Desk, In transit | Delivered or partial On hold | Collect exact whole-rupee simulated cash once. Only delivered packs add verified days |
| Withdrawal, recall, replacement or expiry | Released goods → On hold | Stop handover. Pharmacy records physical quarantine. The ledger records zero stock increase |

The first day without supply is the local date plus remaining days. A handover adds days per pack times confirmed packs to the later of prior depletion and the delivery date. The UI supports one or two whole packs, no fractional units and zero fees. Partial delivery means one of two packs. A partial balance requires manual review. Depletion is an estimate and does not establish adherence. REMINDER_DAYS defaults to 5 and FOLLOW_UP_DAYS to 10. Asia/Kolkata is set per pooled connection. The inherited documents.recalled flag means follow-up queued. A clinical recall uses patients.review instead.

## Storage, workflow and provider boundaries

private_docs.PostgresDocuments retains original bytes, a SHA-256 digest and a metadata-stripped preview in the same transaction. This keeps backup and rollback atomic at the cost of DB growth. Revisit private object storage before multi-page, high-volume use. Legacy images remain in place. PNG and JPEG decoding and OCR run in separate time-limited processes. A non-training image request requires a recent two-minute case view, current membership and consent. An image view is audited. Browser history uses the preview. Application access to raw originals is intentionally absent.

flows.review uses LangGraph PostgreSQL checkpoints on the business transaction. A new thread is keyed by tenant, patient and version. Legacy threads keep the original key. Checkpoints contain a document reference, detected ML codes and decision, with free text outside the graph. OCR text remains untrusted. The pharmacist enters verified fields and corrections manually. Variable supply needs clarification. A model is never required. The conversation graph routes track, menu, slot/refill choices or handoff. Slot proposals are ephemeral, single-use and bound in the order row for five minutes. A new proposal replaces the old one. Named windows use an availability flag, without a route or capacity optimiser.

The local interface uses channels.simulate. channels.WhatsApp builds an approved-template request for an injected transport, checks signed callback fixtures, deduplicates inbound IDs and protects delivered status from older events. It is deliberately disconnected from the running worker and has no public webhook. See [Meta template requests](https://www.postman.com/meta/whatsapp-business-platform/request/o65u5m5/send-message-template-text), [webhook validation](https://developers.facebook.com/docs/graph-api/webhooks/getting-started) and [receipt ordering](https://www.postman.com/meta/whatsapp-business-platform/http-request/13382743-6716a047-77e9-470c-af51-8a4f70f90ac3). Provider enrollment, verified recipient mapping, signed endpoint subscription, approved locale templates and external timeout reconciliation need an authorised sandbox. fulfilment.py defines local courier and payment contracts. No vendor selected, settlement, outbound messaging or real payment enabled.

## HTTP reference

Send JSON with X-MedLoop set to 1 on writes except for multipart uploads, which require the same header and a browser-generated boundary. Cookies are HttpOnly and SameSite Strict. The local HTTP exception is limited to training. Non-GET requests reject foreign origins. Authentication errors return 401. Access denial or hidden resources return 403 or 404. Conflicts return 409. Invalid fields or file input return 422, 400 or 413. Login throttling returns 429. Read current state before retrying an interrupted write.

| Method and path | Input and result |
| --- | --- |
| GET /api/live, /api/health | Process alive, or DB and worker readiness including queue age and failures |
| POST /api/login, /api/logout | Login and secret, empty login for a patient. Staff outside training supply factor. Logout revokes the current token |
| GET /api/work?before=ID | Scoped rows, descending keyset up to 100 patients. The UI searches loaded rows. Desk returns delivery tasks |
| POST /api/invite | name, English or Kannada language, pharmacy login. Returns id and one-time code |
| POST /api/{p}/recover | Reissue patient code after in-person verification |
| GET /api/{p}/details, /api/{p}/image?version=N | Current case projection or authorised PNG |
| POST /api/{p}/upload?version=N | Multipart file up to 4 MB and 8 MP. Returns draft stock codes |
| POST /api/{p}/action | op and version, plus item and cycle for refill actions or order for fulfilment. approve needs expiry and lines of sku, days, remaining. edit takes quantity and slot. propose returns the token for slot. confirm returns an order ID |
| POST /api/holds/{order}/quarantine | Assigned pharmacist confirms custody of all outstanding units. Cannot be repeated |

See service.Action and test_lifecycle.py for executable payloads. The patient menu and confirmation prompts are deterministic. Clinical questions request a pharmacist callback. There is no clinical decision automation.
