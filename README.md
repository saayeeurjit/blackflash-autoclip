# Black Flash AutoClip 2.0 · GTA VI Edition

A mobile-friendly review dashboard and a free-tier VOD processing workflow. Every generated Short remains a draft until manually approved. Nothing is automatically published.

## Active deployment

- Dashboard: https://blackflash-autoclip.pages.dev/
- Repository branch: free-tier-migration
- Dashboard/API: Cloudflare Pages Functions
- Metadata and queue: Cloudflare D1
- Scheduled processing: GitHub Actions + FFmpeg
- Video storage: Google Drive primary account, with optional second-account overflow

The root Flask/SQLAlchemy app, worker.py, Dockerfiles, and render.yaml are a legacy prototype. They are **not** the active Cloudflare free-tier deployment. Do not deploy render.yaml for the strict-$0 setup; it provisions paid Render resources.

## Implemented in the active branch

- Creator registry with 33 YouTube/Twitch source records. Their permission status is explicitly labelled user-attested.
- Creator permission gate: a source must be enabled and have a permission record before a job can be queued.
- Mobile dashboard form to queue a creator-supplied Google Drive video file by its Drive file ID.
- D1 job queue and worker endpoints.
- GitHub Actions workflow that checks for one queued VOD every 15 minutes, or can be started manually.
- FFmpeg processing: audio energy peaks, scene-change analysis, optional Faster-Whisper captions, bold hook text, blurred 9:16 background with fitted original footage, source audio retained.
- Output QC: exact 1080×1920 frame, 15–45 second duration, audio track and minimum file-size checks.
- Primary Drive upload with optional backup Drive overflow. Each complete clip goes to one account; originals are never deleted.
- Draft registration in the dashboard review queue. Approval remains manual.

## Official Twitch clip helper\n\n- Dashboard includes an optional Twitch OAuth connection requesting only `clips:edit`.\n- A user can explicitly request a clip from a currently live Twitch channel through Twitch's official Create Clip API. This action creates/publishes a Twitch clip; it is never run automatically.\n- Twitch may reject a channel if clips are disabled or restricted. The returned edit link opens Twitch's own editor. Downloading the resulting clip for further editing remains a manual action through Twitch's supported controls.\n- This helper does not record the player, download full streams, auto-detect moments, or create clips from YouTube.\n\n## Not implemented / important limits

- **No live stream recording.** The current workflow processes creator-supplied VOD files only.
- It does not download from YouTube/Twitch watch pages or scrape streams. The input must be a video file accessible through the Google Drive account.
- Metadata discovery finds possible live listings only. It does not verify gameplay visually or prove creator permission.
- The 33 creator permission records are based on the user's attestation. Keep actual creator agreements/messages separately.
- Google Drive OAuth secrets still need to be configured in GitHub Actions before the worker can process real files.
- Highlight scoring is heuristic. Review every result for context, caption accuracy, framing, and rights.
- No AI voiceover, auto-publishing, watermark removal, or source-file deletion.

## Setup

1. Confirm the 33 sources appear in the dashboard.
2. Follow [GOOGLE_DRIVE_SETUP.md](GOOGLE_DRIVE_SETUP.md) to create the Drive folders, OAuth credentials, and GitHub Actions secrets.
3. Have a creator supply or share an authorised VOD file with the primary Drive account.
4. In the dashboard, select the registered creator, paste the Google Drive file ID, confirm permission for that exact file, and queue it.
5. The scheduled workflow processes one queued job per run. Finished drafts appear in the dashboard queue and the Drive Finished Shorts folder.

Never paste credentials, refresh tokens, API keys, or dashboard secrets into ChatGPT or commit them to GitHub.
