# MedLoop RC4 acceptance evidence

The original `results.json` and `evidence/` describe the earlier RC3 acceptance runs. `tools/check_acceptance.py` validated all 14 recorded scenarios. The fresh PostgreSQL regression rerun exercises the same workflows on the updated schema.

| Release gate | Verification |
| --- | --- |
| Existing behaviour and regression tests | 67 tests passed on PostgreSQL after migration 008. A focused staging TLS regression passed separately. |
| Frontend production build | TypeScript, Vite and `tools/bundle_check.mjs` passed. The image build also passed `pip check`. |
| Production configuration and startup | Secure Compose configuration validated. Production startup rejected incomplete settings. Running with an approved production configuration remains blocked. |
| Database migrations | 007 and 008 applied to fresh PostgreSQL. Local training migration preserved the existing database. |
| Restore and rollback | Two-organisation restore and legacy rollback passed. Target restore permissions and cutover remain unverified. |
| Staff and organisation controls | New tests cover manual review, verified approval, membership changes, access suspension, offboarding and denied privileged role changes. |
| Tenant and pharmacy controls | Regression tests cover scoped records. Revoking a linked pharmacy cancels held stock, holds packed orders and creates reconciliation tasks. |
| Patient consent | Assisted consent and withdrawal are tested with scoped identity, verified phone requirement and idempotency. Separate channel choices use the existing delivery suite. |
| Inventory and fulfilment | Two contenders competed for one pack. One reservation succeeded, the other rolled back. Packing checks the batch. The order ledger rejects writes to its history. |
| Notifications | The local worker handles retry, ambiguous outcomes and channel opt-out. A provider sandbox contract run still requires approved accounts. |
| Security remediation | Blocked. Track individual image findings in [the scan comparison](rc4-security.csv). Pillow CVE-2026-137940 had no fix listed at audit time. |
| Credentials and diagnostics | Training is controlled by mode and separate assets. Source diagnostics inventory found zero log, error and trace files. The service probe checks synthetic marker redaction. |
| Provider adapters | Contract methods and mock tests are in `providers.py` and `test_provider_contracts.py`. Live email, messaging, courier and online payments are disabled. |
| Simulation safeguards | Tests deny production startup and training toggles outside training. The visible demonstration uses test providers. |
| Deployment validation | Local image and Compose validation completed. The AWS diagram describes a proposal. Hosted CI and a target smoke test remain open. |
| Monitoring and alerting | Platform access shows active queue, failure counts, heartbeat, pool counts and restore warnings. External alarm routing remains open. |
| Performance | Directory and queue workload measurements are recorded in STATUS.md. Dedicated target capacity and saturation tests remain open. |
| Browser and accessibility | Seven-width Chromium layout checks ran on the homepage and five staff roles. Full accessibility review and independent Kannada verification remain open. |
| External approvals | Approved provider accounts, DLT registration, WhatsApp eligibility, infrastructure authorisation and legal, privacy, clinical and pharmacy sign-off remain open. |

## Original scenarios retained

| Scenario | Existing evidence verified |
| --- | --- |
| M01 | Windows launcher, port selection and restart persistence |
| M02 | Staff and organisation isolation |
| M03 | Consent, prescription revision and restart during review |
| M04 | Refill dates and due offer calculation |
| M05 | Stale prescription and offer rejected without side effects |
| M06 | Race-safe order and stock reservation |
| M07 | Price and slot changes, packing and expiry |
| M08 | Failure, retry, partial handover and cash collection |
| M09 | Consent withdrawal, notification suppression and return quarantine |
| M10 | Notifications and reconciliation |
| M11 | Bilingual menu, escalation and slot-change confirmation |
| M12 | Second refill cycle and unchanged unrelated supply |
| M13 | Restore and rollback |
| M14 | Fail-closed production safeguards |

Use the original scenario names and artifacts in `results.json` as the canonical historical record. A valid evidence file does not certify a new source revision.
