# CyberShield OS v0.5 — Supabase setup

## 1. Create and initialize your project
Open your existing Supabase project dashboard. In SQL Editor, create a new query, open `supabase/schema.sql` in VS Code, copy the entire file and run it. Confirm the public.cybershield_records table in Table Editor. The SQL transaction grants only SELECT / INSERT for authenticated users and enables row-level security. Run only in your intended project. Do not disable row-level security.

## 2. Create the application user
In Authentication > Users, add a user with your own email and a strong unique password (create and confirm the user; use dashboard confirmation for your own account if available). This is an application user, distinct from your Supabase dashboard login and the database password. For a private demonstration, disable public signup if desired; do not disable email verification as a workaround.

## 3. Copy the connection details
In project Settings > API Keys, copy the publishable key starting sb_publishable_. The project URL is shown on the project overview or Connect dialog. Never paste a database password, service_role key or sb_secret_ key into the desktop app. Do not share credentials in messages or screenshots. This version accepts only the hosted HTTPS *.supabase.co URL and publishable keys. The Data API must be enabled.

Official references:
- https://supabase.com/docs/guides/getting-started/api-keys
- https://supabase.com/docs/guides/database/postgres/row-level-security
- https://supabase.com/docs/guides/auth/managing-user-data

## 4. Install v0.5
Extract into a new folder C:\Projects\CyberShield-OS-v0.5 (the directory containing requirements.txt). In PowerShell:

    cd "C:\Projects\CyberShield-OS-v0.5"
    py -m venv .venv
    .\.venv\Scripts\python.exe -m pip install -r requirements.txt
    .\.venv\Scripts\python.exe -m app.main

The local event and benchmark database is shared across releases under %LOCALAPPDATA%\CyberShieldOS\events.db. Keep your previous releases.

## 5. Sign in and verify
Open Cloud sync. Enter URL, publishable key, confirmed AUTH user email/password. Sign in. Select one local benchmark (Ctrl-click for multiple); Queue selected; approve the confirmation; Sync queued records. Check Queued=0, Uploaded=1 (or your selected total). Open Cloud archive > Refresh cloud history and check the record. Confirm the same row in Table Editor. You can optionally select Auto-retry queued uploads after authenticating; it checks the queue every 30 seconds. Only explicitly queued records will be uploaded. Disable it to pause automated retries. Disconnect is local sign-out, not server token revocation.

If testing offline, queue a record while signed in, disconnect your network, attempt sync, and confirm that the record remains pending. Restore networking and retry. A previously acknowledged row is not queued again for that account/project. To demonstrate RLS with a second user, create a separate confirmed user, sign in, open Cloud archive and verify the first user's records are not shown.

## 6. Data minimization and limitations
Payloads contain numeric experiment medians, selected call counters, aggregate trace counts when available, workload size and units, software version, time and random record ID. Collector data includes timings and field coverage, not inventories. The optional event-count snapshot sends category totals, not event messages. No process names, PIDs, command lines, file paths, raw traces or machine identifiers are included. Note local timestamps and aggregated resource measurements are still personal project data. Network credentials are used only for authentication; passwords and tokens are not saved to disk by this feature. All cloud data is account scoped but local history is not per-account encrypted. This is not a security product or cloud backup. Local queue acknowledgements do not continuously check if remote records were deleted by a dashboard owner.

## Validation
28 automated tests ran in development: 27 passed, one skipped (Windows-specific). Cloud tests exercise the sanitizer, queue deduplication, scope isolation, batch bounds and mocked REST/refresh calls. The current environment lacks PyQt6, so v0.5 GUI runtime and actual Supabase responses/RLS require user-machine verification. Existing v0.4 native labs have been verified on the user's WSL2 system. No live Supabase credentials were used and no records were uploaded during development.
