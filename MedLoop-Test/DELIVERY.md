# Parcel updates in the connected training app

The recipient reads a short status directly in a simulated SMS, WhatsApp message or both. A public parcel reference cannot open a record. The workflow sends no link, map, account prompt or invitation. Refills, clinical consent, document review and account recovery retain their own controls.

## Operator rehearsal

Use the existing disposable training installation. The verified instance runs at [staff sign-in](http://127.0.0.1:8003/#staff). Use only fictional data and a private terminal. Never share the terminal, record it or paste credentials into scripts.

1. An approved, assigned clinic user opens the record and expands **Delivery updates**. Confirm the requested channel. Enter the fictional prefix shown on the form followed by four test digits. Real phone numbers are refused.
2. Request a code. On the private training host run `docker compose exec api python delivery_admin.py`. Supply the organisation, fictional mobile and channel interactively. Read the code privately and verify it in the clinic form. Codes expire in five minutes with five attempts. There are three requests per 15 minutes per channel for each record, destination and staff identity.
3. Verify each requested channel separately. Both permissions start off. Record the preferred language and the requested permissions, then save. A number change invalidates the old route, clears permissions and requires new verification. The database keeps a keyed lookup, two-digit suffix, verification times, version and choice history with purpose, actor and time.
4. The assigned partner pharmacy approves and packs the existing reservation. The assigned dispatch operator uses the public parcel reference. Enter a confirmed coarse area and the original courier observation time in IST, with an optional future estimate. Leave the area unavailable if unknown. Confirm dispatch. For later changes, record a report, failed attempt, authorised retry, partial result, cancellation or confirmed handover as appropriate. Never infer successful handover from a message receipt.
5. Use the same private command to inspect the fictional inboxes. Staff see individual channel states and **Delivery follow-up**. Check missing permissions with the recipient, reconcile uncertain submissions with the provider and investigate persistent failures. Never substitute another channel without independent permission. A staff opt-out takes effect on save. An authenticated STOP or ನಿಲ್ಲಿಸಿ applies to the matching channel on that shared handset in the tenant. Clinical withdrawal suppresses pending work.
6. Review the worker heartbeat, queued age, retry counts, unknown outcomes and failure categories. Use only aggregate operational data. Investigate repeated failures and stale observations with the assigned team. A failed delivery requires authorised retry. A partial delivery creates a separately referenced outstanding parcel on hold. Pharmacy must reconcile custody before any further supply.

## Transport and data boundaries

The training clinic, pharmacy and dispatch desk must be enabled, assigned and linked by an active delivery partner. Only the known training partner is seeded. The clinic manages verification and choices. Dispatch views omit clinical information. The worker rechecks the current contact version, permission, scope, parcel, event and stop switch. It renders the approved set of fields at send time. Parcel outbox bodies remain empty.

A dispatch transition commits the observation, state and eligible jobs in one transaction. The database enforces one job per tenant, parcel, event and channel. Repeated same-area scans are coalesced. Superseded, held or terminal work suppresses older pending movement. Four attempts are allowed for confirmed transient errors. Backoff starts at four seconds. Timeout after submission enters unknown. Check the private provider record after 30 seconds and never blindly resend. Provider acceptance, delivery receipt, simulated submission and parcel delivery have separate meanings.

The **simulator contract only** uses POST `/api/parcel/hooks/{provider}` for sms, whatsapp or courier. The sender supplies X-Tenant, X-Sent-At as Unix seconds, X-Signature as hexadecimal HMAC-SHA256 over the timestamp, a literal dot and the original request bytes. X-Desk binds courier reports to an assigned desk. Keys are tenant and provider specific, with the desk included for the courier. Refuse clock skew over 300 seconds. Deduplicate by tenant, provider scope and event ID. Receipt lookup includes tenant, channel and provider message ID. Courier events include event ID, occurrence time, shipment, sequence, action and optional confirmed report. Persist receipt time and reject future or out-of-order observations. The local allowlist accepts coarse areas only. No coordinates or free-form message fields are accepted.

## Runtime configuration and stop switches

The launcher preserves COMPOSE_PROJECT_NAME, MEDLOOP_PORT, DB_PASSWORD and DEMO_SECRET. Service configuration uses MEDLOOP_MODE, DATABASE_URL, DATABASE_URL_FILE, DELIVERY_PRIVATE_DIR, DELIVERY_SMS, DELIVERY_WHATSAPP, DELIVERY_STAFF_FRESH_MINUTES and DELIVERY_COURIER_FRESH_MINUTES. Retain the existing account and cookie configuration. Never commit environment files or simulator keys.

In training Compose, both channels default to simulation. Set the affected channel to `off` and recreate the API and worker in the same project with `docker compose up -d --no-deps --force-recreate api worker`. Verify heartbeat and the review queue before continuing. Suppressed work is never automatically replayed. The freshness thresholds default to 15 minutes and allow 1 through 60 minutes. Stale observations remain explicitly dated and lose the estimate. Raw timestamps require a time zone. Simulation is forbidden outside training and live settings fail startup.

## Template catalogue and release gates

[The closed catalogue](delivery_text.py) defines the full English and Kannada text and approved coarse-area list for both simulated channels. Each event below needs separate provider, language and channel approval before real use. No live templates or senders have been approved.

| Events | SMS and WhatsApp content in both languages |
|---|---|
| pack | Ready for collection |
| dispatch, move, retry, delay | Status with dated last report or location unavailable. A fresh future ETA is optional. |
| fail | Unsuccessful attempt, without an invented next step |
| partial | Partial handover and outstanding packs |
| deliver, cancel | One final status without location |

Independent Kannada language and clinical privacy review remain open. The length check uses single and concatenated GSM-7 and Unicode segment limits from [the SMS segment reference](https://www.twilio.com/docs/glossary/what-sms-character-limit). Actual carrier encoding, billing, template substitution and handset rendering are untested.

No provider has been selected. Obtain written eligibility for the precise healthcare use case against the [WhatsApp Business Messaging Policy](https://business.whatsapp.com/policy). Confirm the appropriate business account, opt-in evidence, sender registration, message category and outbound template approvals. If ineligible, leave WhatsApp disabled. Offer separately authorised SMS or a staff call. Have local compliance reviewers confirm applicable Indian sender, DLT registration, template, consent, opt-out and retention requirements before any live use. Integrate a selected provider's documented SDK verification, replay protection, route protection, sandbox receipts, opt-outs, reconciliation and incident procedures before enabling it. The local signing scheme cannot authenticate a commercial provider.

## Migration, rollback and retention

Before an authorised upgrade, pause producers and consumers, record pending work, back up the database and private key volume separately, and validate restore in isolation. Run `python db.py` as the existing migration principal. Training Compose uses its initialization service. Migration 006 adds partner scope, contact choices, parcel events, receipt deduplication, private simulated inboxes and review state. It extends the existing outbox and backfills supported order states without granting permissions or sending retrospective notices. Verify migration checksums, assignments, active partners and ledger totals before resuming.

For rollback, stop submissions and workers, retain the upgraded records and reconcile all unknown outcomes. Restore a validated pre-upgrade snapshot with its matching build in isolation. Compare audit, consent, inventory, custody and pending-work counts and reconcile intervening events before switching traffic. Do not attach an older worker to the upgraded outbox. Never drop live tables or volumes to undo a migration.

Training messages, route keys and code files stay private to the designated volume or database. Expiry invalidates a challenge and does not certify physical erasure. Protect backups and apply an approved purge schedule before any real use. Audit and business records follow their own retention requirements. Production and staging release gates in [operations](OPERATIONS.md) remain open, including image findings, real provider approval, security and privacy review, an authorised restore rehearsal, clinical review and independent translation review. See [verification](acceptance/delivery.md) and [development logging](DEVELOPMENT-LOGGING.md).
