# Development diagnostics

Start the existing training stack with `python setup_local.py start`. Run `python setup_local.py logs` for a bounded console view. For a native API with an already configured training environment, use `python serve.py`. The native worker command is `python service.py`. Do not wrap these commands with file redirection, Tee-Object or transcripts.

## What writes where

| Producer | Output and controls |
|---|---|
| FastAPI and Uvicorn | The supported server entry point disables access logs and replaces the default logging configuration before importing the application. API requests use a server-generated correlation ID, HTTP status and elapsed milliseconds. No request lines, headers, body, query, exception text or stack. |
| Python workers, seed, migrations, database client and operator commands | A common formatter allows fixed event names and bounded numeric fields only. Library warnings and errors become fixed categories. Worker retries are separate events. Private interactive provisioning and simulator tools require a terminal. Never capture that terminal or its clipboard. |
| Training PostgreSQL | No collector files, statement logging, timing logs or parameter values. Terse fatal diagnostics go to stderr. The server data directory, WAL, database audit and consent records remain independent. For native disposable tests omit pg_ctl's file switch and keep the cluster attached to the console until graceful shutdown. See [PostgreSQL logging controls](https://www.postgresql.org/docs/16/runtime-config-logging.html). |
| Docker and edge | Services write to the console. The [Docker local driver](https://docs.docker.com/engine/logging/drivers/local/) bounds engine-managed console history outside the checkout at 5 MB per file and four files total per container, including the active file. No log bind mount. The secure edge excludes request and access logs. Managed PostgreSQL and host infrastructure need separate target review. |
| npm, TypeScript, Vite and build scripts | Console build output. The project npm configuration disables npm debug files. The bundle and static training assets are build products. |
| pytest, Playwright, automation and agents | Failure output is limited to avoid dumping bodies, local variables, browser state or captured streams. Use assertions, aggregate counts and public-screen accessibility checks. The basic walkthrough no longer writes a root screenshot. Existing reviewed acceptance evidence stays in place. No browser traces, temporary scripts or debug files in the project. Use OS temporary storage outside the workspace for synthetic test fixtures. |

The previous workspace files came from manually redirected Compose/build runs (seven), native database starts (three), pytest runs (five), a Vite build (one), browser verification (one) and dependency audits (two, including an empty pip report). The verified originals were moved once into `%LOCALAPPDATA%\MedLoop\logs\archive-20261220-193445` with matching SHA-256 checksums. Treat that historical archive as private. It predates filtering and is separate from rolling output. No audit, database, evidence or application files were classified by extension and moved automatically.

## Optional native file output

With training mode set, set `MEDLOOP_FILE_LOGS` to `1` in the native process environment and restart that process. Remove the variable to return to console only. Each component uses one writer under `%LOCALAPPDATA%\MedLoop\logs` and the same allowlist as the console. The [rotating handler](https://docs.python.org/3/library/logging.handlers.html#rotatingfilehandler) uses 5 × 1024 × 1024 bytes with up to three backups per component. An invalid, missing or in-workspace location falls back to the console. Docker has no opt-in application file sink. Do not redirect Docker's output into a second log file.

## Verification

Run `python -m pytest -q test_diagnostics.py` for isolated console, exception, path and rollover tests. Run `python tools/check_diagnostics.py` for a read-only scan of the checkout or add `--workspace` for the parent development directory. CI runs the checkout check even after a failed step. It fails on a matching file or unreadable directory and never moves or prints the contents of any file.

After a change, restart only the selected training stack, confirm initialization succeeded and compare database counts across restart. In the existing training folder, run `python tools/check_service_logging.py` to check all four rotation policies, health, worker heartbeat, valid and invalid requests, request IDs and the absence of synthetic markers. The check examines up to 2,000 recent output lines per service in memory. Repeat the workspace scan afterward. Never paste raw Docker output, database contents, private inboxes, credentials or medical information into a report.
