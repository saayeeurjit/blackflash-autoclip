# Black Flash AutoClip 2.0 · GTA VI Edition

A mobile-friendly approval dashboard plus a separate always-on cloud worker. It discovers GTA VI live listings through official metadata APIs, accepts creator-authorised recordings, analyses audio/scene/reaction/chat signals, and renders vertical Shorts drafts. Nothing is auto-published.

## What's implemented
- Always-on worker polls YouTube Live and Twitch Helix every 5 minutes (configurable).
- Strict GTA VI title filter rejects GTA V/5, countdowns, leaks, rumours, speculation, fake/fan-made and trailer reactions. Title metadata is not proof of genuine gameplay; human verification remains required.
- Creator-authorised footage ingestion through a token-protected API. The creator must confirm permission. No stream scraping, DRM bypass, platform login capture, or unauthorised recording.
- PostgreSQL job/source/clip records and S3-compatible object storage for source videos and finished MP4s.
- Analysis signals: audio energy spikes, scene-change intensity, optional faster-whisper transcription/reaction phrase detection, and creator-pushed chat activity counts.
- Shorts rendering: 1080x1920, 30fps, blurred full-frame background with fitted original footage to avoid destructive center-cropping, large hook text, burned-in captions when transcription is available, and loudness normalisation.
- Approval queue and gated download endpoint. Approval never publishes to YouTube/Twitch/Kick.

## Honest capability boundaries
- YouTube/Twitch APIs discover metadata only. They do not provide permission to download/record creator streams.
- Twitch discovery requires the official GTA VI game/category ID to be configured once it exists and is discoverable through Helix. If unavailable, Twitch discovery stays inactive rather than guessing.
- Kick is not auto-scanned in this release because no supported authorised live-discovery/ingest integration is configured. Do not scrape Kick.
- Chat signal support is an authenticated event-ingest endpoint; it requires a creator-owned bot/export that has permission to read and forward chat. It does not secretly collect chat.
- Whisper runs on CPU and can be slow on small cloud plans. The score is an explainable heuristic, not a trained virality prediction model. A person must review every result.
- Sound design is currently loudness normalisation and clean source audio. No copyrighted music or automatic publishing is added.

## Required external setup
1. YouTube API key: enable YouTube Data API v3 in Google Cloud and set `YOUTUBE_API_KEY`.
2. Twitch app: create a Twitch developer application and set `TWITCH_CLIENT_ID`, `TWITCH_CLIENT_SECRET`, and verified `TWITCH_GTA6_GAME_ID`.
3. S3-compatible object storage: create a bucket (Cloudflare R2 works) and set `S3_ENDPOINT_URL`, `S3_BUCKET`, `S3_ACCESS_KEY_ID`, `S3_SECRET_ACCESS_KEY`, `S3_REGION`.
4. Keep `APP_SECRET`, `INGEST_TOKEN`, and `DASHBOARD_PASSWORD` private. Render generates these in the Blueprint. The dashboard uses HTTP Basic Authentication (user `admin` by default).

Never paste secrets into ChatGPT or commit them to GitHub. Enter them only in Render environment settings.

## Deploy to Render
The root `render.yaml` creates a web dashboard, a separate worker, and PostgreSQL in Singapore. It uses paid Starter services and a Basic PostgreSQL plan; review the live plan/pricing in Render before approving. Object storage is external and must be configured with the S3 credentials above. The first Blueprint sync must be reviewed and approved in Render.

## Local development
- Install Docker Desktop, then configure environment variables from `.env.example`.
- Run PostgreSQL and an S3-compatible store (for example MinIO), then start the web and worker containers.
- Web: `docker build -t blackflash-web . && docker run --env-file .env -p 10000:10000 blackflash-web`
- Worker: `docker build -f Dockerfile.worker -t blackflash-worker . && docker run --env-file .env blackflash-worker`

## Creator ingest API
`POST /api/ingest` as `multipart/form-data`, fields `video`, `creator`, `platform`, `title`, `permission_confirmed=yes`; header `Authorization: Bearer <INGEST_TOKEN>`. Only send footage you own or have explicit permission to edit.

Optional chat activity: `POST /api/chat-events` JSON `{ "source_id": "...", "message_count": 25, "sample_text": "..." }` with the same Bearer token. Only forward chat under the platform's rules and creator consent.

## Dashboard
The dashboard refreshes every 30 seconds. A draft must be approved before its download endpoint works. Approval is a review/download gate only; no social account is connected and no publish action exists.
