# Google Drive setup for Black Flash AutoClip

The Cloudflare dashboard stores metadata only. GitHub Actions runs FFmpeg and uploads finished MP4s to Drive. The original creator-provided VOD is never deleted.

## 1. Prepare Drive folders

In the primary Google Drive account, create:

- Black Flash AutoClip/Original Livestreams
- Black Flash AutoClip/Processing
- Black Flash AutoClip/Finished Shorts
- Black Flash AutoClip/Approved Shorts

Create Black Flash AutoClip/Finished Shorts in the backup account too. The processor uploads each complete MP4 to the primary account first. It uses the backup only if the primary has insufficient storage. It never splits a file and never deletes originals.

For a creator-supplied VOD, have the creator upload it to Drive or share an existing video file with the primary Drive account. Copy the file ID from the Drive URL. Do not submit a YouTube/Twitch channel URL or a public stream page.

## 2. Create Google OAuth credentials

1. In Google Cloud Console, select the project used for the Drive integration.
2. Enable Google Drive API.
3. Configure the OAuth consent screen and add your Google account as a test user while testing.
4. Create an OAuth 2.0 Client ID of type **Desktop app**.
5. Generate an offline refresh token for the Google account with the Drive scope https://www.googleapis.com/auth/drive.
6. Repeat the consent flow for the backup account if you want automatic overflow storage.

The full Drive scope is used because creator-shared input files and the output folders must be accessible to the processor. Keep the OAuth client secret and refresh tokens private. Never commit them to the repository or paste them into chat.

**Important:** Google OAuth apps left in Testing commonly issue refresh tokens that expire after 7 days. That is unsuitable for unattended scheduled processing. Move the consent screen to Production when ready, and complete any Google verification that Google requires for your app/scopes. If you keep the app in Testing, expect to re-authorise when the refresh token expires.

## 3. Add GitHub repository Actions secrets

Open the repository Settings → Secrets and variables → Actions → New repository secret. Add:

Required:
- DASHBOARD_TOKEN (the same value already configured as the Cloudflare Pages secret)
- GOOGLE_CLIENT_ID
- GOOGLE_CLIENT_SECRET
- GOOGLE_PRIMARY_REFRESH_TOKEN
- GOOGLE_PRIMARY_OUTPUT_FOLDER_ID (ID of the primary Finished Shorts folder)

Optional overflow account:
- GOOGLE_BACKUP_REFRESH_TOKEN
- GOOGLE_BACKUP_OUTPUT_FOLDER_ID (ID of the backup Finished Shorts folder)

Do not send any of these values to ChatGPT. The backup account is optional, but if it is not configured and the primary Drive is full, the job pauses safely.

## 4. Queue a video

1. Open https://blackflash-autoclip.pages.dev/ and enter the dashboard key.
2. Under **Queue an authorised VOD**, select one of the registered creators.
3. Paste the Google Drive file ID for a video that creator supplied or explicitly authorised for editing.
4. Confirm permission for that exact file and queue it.
5. The scheduled GitHub Actions workflow checks for one queued job every 15 minutes. You can also run **Black Flash authorised VOD clipping** manually from the Actions tab.

The processor downloads the video through the Google Drive API, scores audio peaks and scene changes, optionally transcribes speech for captions, renders up to five 1080×1920 MP4 drafts, checks dimensions/audio/duration, uploads each complete file to Drive, and registers it in the dashboard review queue.

No stream recording, platform scraping, automatic publishing, source deletion, or watermark removal is performed. Source audio is retained. Every draft remains in review until you approve it.

## 5. Current limitations

- The 33 creator records are user-attested permission records. Keep the actual creator agreements/messages separately.
- This first processor handles one queued VOD per workflow run and accepts Drive video files up to 4 GB by default.
- Highlight scoring is a heuristic, not a guarantee of viral performance. Inspect every draft for context, captions, and rights before use.
- The GitHub Actions schedule is periodic, not an always-on live-stream recorder.
