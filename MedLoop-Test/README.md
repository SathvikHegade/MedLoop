# MedLoop | Local release candidate

The [repository README](../README.md) describes the system architecture, workflows and development status. This guide covers local training with synthetic records.

RC5 deployment preparation targets Render and a new isolated Supabase project. The [operations guide](docs/release-operations.md) covers the root Blueprint, private database schema, migration roles and private document archival. [HANDOFF.md](HANDOFF.md) records the current task and verification state. Security release gates remain closed.

**RC3 account access** is available in the connected app. See the [account walkthrough and evidence](ACCOUNT-ACCESS.md) and [A01–A06 results](acceptance/access.json). The report below records RC2. For the new browser checks use a fresh test project, separate from any existing installation.

[Verification report](REPORT.md) · [Architecture and API](ENGINEERING.md) · [Operator guide](OPERATIONS.md) · [Scenario evidence](acceptance/results.json)

This package connects the approved frontend to FastAPI, PostgreSQL, LangGraph and the background worker. Use fictional records only. Messages, payments and deliveries are simulated. Do not use this training app for patient care.

## Start on Windows

1. Extract the entire ZIP into a fresh folder separate from your current MedLoop installation. Leave the old installation and its .env alone.
2. Start Docker Desktop with Linux containers and make sure Python 3.9 or later is installed. The first run downloads the container images and dependencies. Node and PostgreSQL run inside Docker.
3. Double-click **Start MedLoop.cmd**. Keep the window open. The launcher creates .env before validating Compose. It chooses a separate project name, database volume and session cookie. It uses 127.0.0.1 on port 8002 if available on first launch, otherwise it selects another free port.
4. When the API is ready, your browser opens the homepage. Choose **Staff sign in**. The homepage sample refill remains an independent preview. Use the patient simulator for a database-backed order.

The terminal can copy test credentials while it is open. Enter **S** and press Enter for the staff password. Enter **P** and press Enter for Meera’s code. Paste with Ctrl+V. Use a private computer and clear the clipboard after the test. You can also open the local .env in a text editor. The staff password is the value after DEMO_SECRET= and Meera’s code is that same value followed by the digit 0 with no spaces. Keep .env private.

## Five-minute demonstration

Spend the first minute on **Try a sample refill**. Select the three medicines and defer A to see the difference between estimated depletion and the next reminder. When a reminder would fall after estimated run-out, the sample previews the risk and lets you keep the reminder, pause instead or defer anyway. Those choices stay on the page and appear in the staff preview. Spend the next three minutes on the connected order below. Use the last minute for the version conflict.

Sign out before switching roles. Each account has its own permissions.

| Step | Sign in | What to do | Check |
| --- | --- | --- | --- |
| 1 | Staff username `clinic` and the copied staff password | Open Meera Rao, inspect the prescription and close the record. Sign out. | The patient directory loads. |
| 2 | Expand **Need help signing in?**, choose **Open the patient simulator** and paste the copied patient code | Choose **Confirm ₹120**, accept the simulation and sign out. | The order is reserved. |
| 3 | Choose **Back to staff sign-in**, then use `pharmacy` with the staff password | Open Meera’s **To pack** row, enter DEMO42 for the batch and choose a future expiry. Approve and pack. Close the record and sign out. | The order is packed. |
| 4 | Staff username `ops` with the staff password | Choose **Dispatch**, then **Mark delivered**. Accept the simulated updates. | The order reads Delivered. |
| 5 | Sign out, return to the simulator and paste Meera’s code | Check both supply estimates. | Only the delivered item has moved forward. |

S and P are launcher shortcuts. Paste the copied values into the browser. The first sample order can be confirmed once per cycle. The sample image example.png is available for testing a new fictional enrolment.

**Version conflict.** Use a separate private browser window for the patient. For the sixth seeded example, use the local demo secret followed by the digit 5. Keep the offer open. In the clinic window, open ML-0006, select example.png and replace the prescription. Wait for v2 in review. Confirm the old offer in the private window. Expect a review notice, no order and no stock change. The clinic can reopen the case and compare revisions. Run this on untouched fictional data.

## QR payment on delivery

Use a fictional order and sign in as `ops`. Once the parcel is **In transit**, open **QR payment on delivery**, select the number of packs being handed over and generate the QR. For the default local address, click **Open training checkout** on the same computer. A phone cannot reach the computer's loopback address.

Choose **Simulate UPI payment** in the checkout. Once the dispatch screen shows **Payment confirmed**, record the matching full or partial delivery. Payment covers only the selected packs. If delivery fails or is stopped before handover, the simulation reverses the payment. An unused code expires in five minutes.

Sign in as `pharmacy`, open **QR settlements**, and enter the agreed courier payout and MedLoop fee. The remaining amount is assigned to the pharmacy before its costs. For example, a ₹120 collection with ₹15 to the courier and ₹5 to MedLoop leaves ₹100 for the pharmacy. This records a simulated distribution. A live UPI gateway, pharmacy merchant onboarding and real fund transfers are outside this training workflow.

## Stop and resume

Run **Stop MedLoop.cmd** to stop this test project and keep its database. Double-click **Start MedLoop.cmd** again in the same folder to resume. Keep the original .env alongside compose.yaml. A new extraction into an empty folder creates a separate demonstration on first launch.

If a launcher closes unexpectedly, open PowerShell in the extracted project folder and run the relevant command.

```powershell
python setup_local.py start
python setup_local.py logs
python setup_local.py stop
```

- If the saved port becomes busy, stop the test package, edit only MEDLOOP_PORT in its .env to an unused port such as 8015 and start again.
- If settings are missing for a previously used demo, restore its own original .env before starting. Generating a different file will create a different test project.
- If the browser shows the old layout, use the exact address printed by the new launcher. Port 8001 can still lead to the old project.
- Append /api/health to the address to check the database and worker. Look for ready set to true, queue age in seconds and a failure count.

## Development

The editable React source is in web/. Use Node 24 with `npm ci` then `npm run build:training` for the simulator. Run `npm run lint` and `npm run test:web` before building; `test:web` runs five date and refill-risk tests. Training Compose builds this variant automatically. FastAPI serves dist/. Use `npm run build` then `node tools/bundle_check.mjs` for a non-training client. The separate `npm run demo` command creates an isolated single-file preview with fictional data. See the [architecture map](docs/architecture-overview.md) and [RC4 release operations](docs/release-operations.md) for source boundaries, dependencies and release gates.

For native tests, install Python 3.12, PostgreSQL 16 or 18 and Tesseract with English data. The Linux CI runner installs `requirements-test.lock`. Set MEDLOOP_MODE to training. Use a newly created disposable database. Only set TEST_EMPTY_DB to yes after verifying the target and the absence of tables. The tests seed fictional records and change stock. Never use a shared database. Follow the [operator guide](OPERATIONS.md) for commands and the [RC4 operations guide](docs/release-operations.md) for deployment, recovery and architecture.

The optional browser_check.py walkthrough uses Playwright and Chromium with a separately seeded fresh server. Set MEDLOOP_URL to the server address including the trailing slash, and DEMO_SECRET to that instance’s staff secret. It performs a simulated delivery. The launcher tests use mocked Docker commands.


## Connected application installation

For a new local installation with no saved `.env`, run `python setup_local.py start-empty`. This applies migrations and starts the application without sample business records. Create the initial platform administrator in a private interactive terminal with `docker compose exec api python bootstrap.py platform`. Store its one-use sign-in codes privately. Subsequent users register their organisations and receive independently approved access through the browser. No legal-document upload is required in the new registration flow.

Existing sample-installation settings and data are preserved. `start-empty` refuses to convert them silently. Continue using `python setup_local.py start` for that installation. Do not delete `.env` or database volumes to switch modes.

Organisation owners manage profiles, staff, pharmacy partnerships, fees and virtual funding through their workspace. Pharmacies add medicines and batches in Inventory. Patients confirm orders and pay with persistent virtual funds. Delivery staff accept assigned deliveries and update dispatch and handover. Earnings, refunds, receipts and notification history are stored in PostgreSQL. The payment and delivery charges come from the organisation's saved policy. Real money movement remains outside this application scope.

The notification centre supports unread filters and read/unread management. Pharmacy overview figures come from stock, batch and assigned-order queries. A new order's financial terms remain fixed after confirmation. For restricted staging, explicit patient invitations require `PATIENT_ACCESS=invitation`; the production startup lock remains in effect. External sends stay disabled until approved provider access is configured.
