# Cloudflare Pages migration foundation

Pages settings: Framework preset None; Build command blank; Build output directory `public`; Root directory blank.

Create a D1 binding named `DB` for the existing database and run `schema.sql` in its SQL console. Add `DASHBOARD_TOKEN` as a Pages secret. Use a long random value and enter it in the dashboard prompt.

API: `GET /api/health`, `GET /api/clips`, `PATCH /api/clips/:id`. The clip list and review actions require the dashboard token. There is no publishing endpoint.

Important: this is the Pages dashboard/API foundation only. The Python stream discovery, authorised footage ingestion, FFmpeg processing and Google Drive upload pipeline still need migration before real clips appear. Do not deploy the legacy Render Blueprint for the strict-free setup.