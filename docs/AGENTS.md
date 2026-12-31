# MedLoop engineering work

- The Git root is the parent directory. The application is MedLoop-Test, and Render configuration belongs at the Git root with the application rootDir.
- Keep Supabase application data and LangGraph checkpoints in the same private schema. Preserve PostgreSQL document bytes and transaction boundaries when changing storage.
- Use direct or session-mode database pooling for checkpoint workflows. Keep runtime roles separate from the migration owner.
- Read HANDOFF.md at session start and update it after each milestone. Preserve historical evidence in STATUS.md. Publication and resource creation require the consolidated deployment approval.

When working on this assignment, read the supplied master prompt at `../MedLoop-Master-Prompt.md` and the local `README.md`. The approved visuals and original brief live in `../reference/` in the complete handoff. If those files are absent, use the supplied prompt and available source. Respect the user's current scope and environment permissions.

- At the start, inspect `STATUS.md` if present and verify the previous result before resuming.
- Apply the engineering skills in the prompt as needed. Keep one active outcome. Use the smallest test that can disprove your current assumption.
- Work with synthetic data and isolated databases. Do not point the test suite at personal, shared or production records. The browser walkthrough modifies its seeded database.
- Keep the offline example separate from the connected application. Use the connected app to verify workflows.
- Track M01–M14 with `python tools/check_acceptance.py --init` and `python tools/check_acceptance.py`. Run actual tests separately. Update evidence and the next step after each milestone.
- Keep external communication, paid integrations and live deployment disabled until authorised. Never expose credentials, raw patient information or private reasoning.
- Use console diagnostics only. Never redirect, tee, take transcripts, save traces or write debug files in the project or workspace root. Use the OS temporary directory outside the workspace for disposable test fixtures. For persistent diagnostics use only the filtered MedLoop handler under %LOCALAPPDATA%\MedLoop\logs. Never record secrets, patient records, medical data, request bodies, URLs, inboxes or private terminal output. Keep deliberate, reviewed acceptance evidence separate.
- Run `python tools/check_diagnostics.py` after testing. For the MedLoop development workspace use `--workspace` to include the parent directory. Verify the origin of any match before taking action. See [development logging](DEVELOPMENT-LOGGING.md).
