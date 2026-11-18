# Cloudflare free-tier dashboard setup

Pages settings:
- Framework preset: None
- Build command: blank
- Build output directory: public
- Root directory: blank

Create a D1 binding named DB for the existing database. Add DASHBOARD_TOKEN as a Pages secret. Use a long random value and enter it in the dashboard prompt. The same value must be stored as a GitHub Actions repository secret.

## Active endpoints

- GET /api/health
- GET/POST /api/sources
- POST /api/sources/bulk
- GET/POST /api/jobs
- POST /api/jobs/next (worker-only)
- PATCH /api/jobs/:id (worker-only)
- GET/POST /api/clips
- PATCH /api/clips/:id

All dashboard and worker endpoints require the Bearer DASHBOARD_TOKEN.

## Processing

The authorised VOD processor is scripts/process_drive_job.py and runs through .github/workflows/authorized-vod-clipping.yml. It processes creator-supplied Google Drive video files only. Configure the Google OAuth and folder secrets described in GOOGLE_DRIVE_SETUP.md before queuing real jobs.

The scheduled worker runs every 15 minutes and processes at most one queued VOD per run. FFmpeg runs on GitHub Actions, not inside Pages Functions. Pages Functions only handle metadata and queue operations.

No live stream capture, channel-page downloading, auto-publishing, or source deletion is implemented. The old Render Blueprint is not part of the strict-$0 deployment and should not be deployed.
