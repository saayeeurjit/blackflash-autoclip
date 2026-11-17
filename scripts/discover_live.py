#!/usr/bin/env python3
"""Metadata-only discovery for GTA VI live streams.

This script NEVER downloads, records, or edits streams. A listing is only a
candidate; it is not evidence of permission or proof that the stream is genuine
GTA VI gameplay. Creator-authorised footage must enter through a separate,
explicit consent workflow.
"""
from __future__ import annotations

import json
import os
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

import requests

YOUTUBE_KEY = os.environ.get("YOUTUBE_API_KEY", "")
TWITCH_ID = os.environ.get("TWITCH_CLIENT_ID", "")
TWITCH_SECRET = os.environ.get("TWITCH_CLIENT_SECRET", "")
OUT = Path("discovery-results.json")

EXCLUDE = re.compile(
    r"\b(gta\s*v|gta\s*5|grand theft auto v|grand theft auto 5|"
    r"countdown|leak|leaked|rumou?r|speculation|theory|trailer|"
    r"reaction|news|review|modded|fan.?made|fake|concept|"
    r"online lobby|role.?play|rp)\b",
    re.IGNORECASE,
)
INCLUDE = re.compile(r"\b(gta\s*vi|gta\s*6|grand theft auto vi)\b", re.I)
TIMEOUT = 20


def youtube_candidates() -> list[dict]:
    if not YOUTUBE_KEY:
        print("YouTube: skipped (YOUTUBE_API_KEY missing)")
        return []
    url = "https://www.googleapis.com/youtube/v3/search"
    params = {
        "part": "snippet",
        "q": '"GTA VI" OR "GTA 6" gameplay',
        "type": "video",
        "eventType": "live",
        "maxResults": 25,
        "order": "relevance",
        "key": YOUTUBE_KEY,
    }
    response = requests.get(url, params=params, timeout=TIMEOUT)
    response.raise_for_status()
    data = response.json()
    items = []
    for item in data.get("items", []):
        snippet = item.get("snippet", {})
        title = snippet.get("title", "")
        if not INCLUDE.search(title) or EXCLUDE.search(title):
            continue
        video_id = item.get("id", {}).get("videoId")
        if not video_id:
            continue
        items.append({
            "platform": "youtube",
            "title": title,
            "creator": snippet.get("channelTitle", "Unknown creator"),
            "channel_id": snippet.get("channelId"),
            "url": f"https://www.youtube.com/watch?v={video_id}",
            "started_at": snippet.get("publishedAt"),
            "verification": "unverified_metadata_only",
            "permission_confirmed": False,
        })
    print(f"YouTube: {len(items)} candidate listing(s)")
    return items


def twitch_candidates() -> list[dict]:
    if not (TWITCH_ID and TWITCH_SECRET):
        print("Twitch: skipped (Client ID or Client Secret missing)")
        return []
    token_response = requests.post(
        "https://id.twitch.tv/oauth2/token",
        data={
            "client_id": TWITCH_ID,
            "client_secret": TWITCH_SECRET,
            "grant_type": "client_credentials",
        },
        timeout=TIMEOUT,
    )
    token_response.raise_for_status()
    token = token_response.json()["access_token"]
    headers = {"Client-ID": TWITCH_ID, "Authorization": f"Bearer {token}"}

    game_response = requests.get(
        "https://api.twitch.tv/helix/games",
        headers=headers,
        params={"name": "Grand Theft Auto VI"},
        timeout=TIMEOUT,
    )
    game_response.raise_for_status()
    games = game_response.json().get("data", [])
    if not games:
        print("Twitch: GTA VI category not currently returned by Helix; no category guessed.")
        return []

    game = next(
        (g for g in games if g.get("name", "").strip().casefold() == "grand theft auto vi"),
        None,
    )
    if not game:
        print("Twitch: exact GTA VI category not found; no category guessed.")
        return []

    streams_response = requests.get(
        "https://api.twitch.tv/helix/streams",
        headers=headers,
        params={"game_id": game["id"], "first": 100},
        timeout=TIMEOUT,
    )
    streams_response.raise_for_status()
    items = []
    for stream in streams_response.json().get("data", []):
        title = stream.get("title", "")
        if EXCLUDE.search(title):
            continue
        items.append({
            "platform": "twitch",
            "title": title,
            "creator": stream.get("user_name", "Unknown creator"),
            "channel_id": stream.get("user_id"),
            "url": f"https://www.twitch.tv/{stream.get('user_login', '')}",
            "started_at": stream.get("started_at"),
            "viewer_count": stream.get("viewer_count", 0),
            "verification": "unverified_metadata_only",
            "permission_confirmed": False,
        })
    print(f"Twitch: {len(items)} candidate listing(s)")
    return items


def main() -> int:
    candidates: list[dict] = []
    errors: list[str] = []
    for label, fn in (("YouTube", youtube_candidates), ("Twitch", twitch_candidates)):
        try:
            candidates.extend(fn())
        except requests.HTTPError as exc:
            status = exc.response.status_code if exc.response is not None else "unknown"
            message = f"{label} API HTTP {status}"
            print(message, file=sys.stderr)
            errors.append(message)
        except (requests.RequestException, KeyError, ValueError) as exc:
            message = f"{label} API error: {type(exc).__name__}"
            print(message, file=sys.stderr)
            errors.append(message)

    payload = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "mode": "metadata_discovery_only",
        "candidate_count": len(candidates),
        "candidates": candidates,
        "errors": errors,
        "important": (
            "Listings are unverified. Discovery does not grant permission. "
            "Do not download, record, or edit until the creator has explicitly authorised it."
        ),
    }
    OUT.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Wrote {len(candidates)} candidate(s) to {OUT}")
    # Fail only if both APIs errored and no candidates could be retrieved.
    if errors and len(errors) == 2 and not candidates:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
