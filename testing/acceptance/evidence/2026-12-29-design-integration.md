# Connected design integration verification

Environment: connected training build, fresh isolated Compose/PostgreSQL instance, synthetic seed data and simulated external delivery channels.

Checks:

- `npm run lint` passed.
- `npm run test:web` passed: 5 tests.
- `npm run build:training` passed.
- The staff password field suppresses Edge's native `::-ms-reveal`; MedLoop's accessible show/hide button remains the single reveal control.
- `browser_check.py` passed with installed Edge: public refill deferral, clinic prescription viewing, patient simulator, pharmacy packing and operations delivery; all four roles verified. The script's stale sample-name assertions were updated from Medicine A to Metformin.
- The command menu and staff sign-in view were opened in the connected preview. Unauthenticated `GET /api/work` returned HTTP 401.
- After the password reveal CSS change, the connected preview API container was rebuilt from the current training UI. Homepage HTTP 200 and unauthenticated workspace HTTP 401 were reconfirmed.
- The existing acceptance report checker verified its recorded evidence; it does not execute the M01-M14 tests.

Playwright's bundled Chromium failed to launch on this host, so the browser walkthrough used installed Edge. The temporary end-to-end project and its volumes were removed. A separate local connected preview remains running with synthetic training data. No secrets, URLs, personal data or production data were recorded. No external messages, real payments, commit, push or deployment occurred.
