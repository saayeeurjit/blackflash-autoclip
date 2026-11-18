#!/usr/bin/env python3
"""High-precision, metadata-only discovery for possible GTA VI live gameplay.

A metadata match is NOT proof of genuine GTA VI footage or creator permission.
This job never opens, downloads, records, or edits a stream. Every result stays
in manual verification until a human confirms the actual game and permission.
"""
from __future__ import annotations

import json
import os
import re
import sys
from collections import Counter
from datetime import date, datetime, timezone
from zoneinfo import ZoneInfo
from pathlib import Path

import requests

YOUTUBE_KEY = os.environ.get("YOUTUBE_API_KEY", "")
TWITCH_ID = os.environ.get("TWITCH_CLIENT_ID", "")
TWITCH_SECRET = os.environ.get("TWITCH_CLIENT_SECRET", "")
OUT = Path("discovery-results.json")
TIMEOUT = 20
MAX_PER_PLATFORM = 30
# Rockstar announced GTA VI for 2026-11-19. Override only if the official date changes.
GTA6_RELEASE_DATE = date.fromisoformat(os.environ.get("GTA6_RELEASE_DATE", "2026-11-19"))

# Explicit GTA VI naming is required. Generic GTA streams are not enough.
GTA6 = re.compile(r"\b(?:gta\s*(?:vi|6)|grand theft auto\s*(?:vi|6))\b", re.I)
# Require an actual-play signal in the title, not just a GTA VI mention.
PLAY_CUE = re.compile(
    r"\b(gameplay|playthrough|walkthrough|story mode|mission|missions|"
    r"no commentary|just gameplay|playing|first play|full play)\b",
    re.I,
)
# Reject promotional, speculative, non-gameplay, and known adjacent-game noise.
# Keep the two language groups inside one explicitly closed outer group.
EXCLUDE = re.compile(
    r"(?:\b(?:gta\s*(?:v|5|online|iv|4)|grand theft auto\s*(?:v|5|iv|4)|"
    r"count.?down|waiting room|wait(?:ing)? for|coming soon|coming\s+(?:at\s+)?midnight|"
    r"stream\s+coming|premiere|pre.?launch|before launch|until launch|launch(?:es)? tomorrow|"
    r"release(?: date)?|giveaway|free key|twitch drops|badge|raffle|reaction|reacts?|"
    r"news|review|trailer|teaser|leak(?:ed)?|rumou?r|speculation|theor(?:y|ies)|"
    r"concept|fan.?made|fake|modded|role.?play|\brp\b|lobby|hype|preview|"
    r"before gta|until gta|pre.?load|early access|24\s*/\s*7|24.?hour|"
    r"test(?:ing)? stream|stream announcement|give.?away)\b"
    r"|\b(?:sorteo|regalo|cuenta regresiva|en breve|pronto|reacción|noticias|"
    r"teoría|teorias|rumores|sorteio|ao vivo ate|contagem regressiva|"
    r"プレゼント|カウントダウン|倒數|抽獎)\b)",
    re.I,
)


RELEASE_TIMEZONE = ZoneInfo(os.environ.get("GTA6_RELEASE_TIMEZONE", "Pacific/Auckland"))


def is_prelaunch(
    now: date | datetime | None = None,
    release_date: date = GTA6_RELEASE_DATE,
) -> bool:
    """Fail closed until midnight on the official release date in the first-release timezone."""
    if now is None:
        current_release_date = datetime.now(RELEASE_TIMEZONE).date()
    elif isinstance(now, datetime):
        current_release_date = (
            now.replace(tzinfo=timezone.utc) if now.tzinfo is None else now
        ).astimezone(RELEASE_TIMEZONE).date()
    else:
        # Keep date-only calls deterministic for unit tests.
        current_release_date = now
    return current_release_date < release_date


def classify_title(title: str) -> tuple[bool, str]:
    """Return a strict title-only decision and a machine-readable reason."""
    if not GTA6.search(title or ""):
        return False, "missing_explicit_gta_vi_name"
    if EXCLUDE.search(title or ""):
        return False, "promotional_or_non_gameplay_terms"
    if not PLAY_CUE.search(title or ""):
        return False, "missing_gameplay_signal"
    return True, "title_passed_metadata_filters"


def youtube_candidates(stats: Counter) -> list[dict]:
    if not YOUTUBE_KEY:
        print("YouTube: skipped (YOUTUBE_API_KEY missing)")
        return []
    endpoint = "https://www.googleapis.com/youtube/v3/search"
    queries = ("GTA VI gameplay", "GTA 6 gameplay", "Grand Theft Auto VI gameplay")
    found: dict[str, dict] = {}
    for query in queries:
        response = requests.get(
            endpoint,
            params={
                "part": "snippet",
                "q": query,
                "type": "video",
                "eventType": "live",
                "maxResults": 25,
                "order": "relevance",
                "key": YOUTUBE_KEY,
            },
            timeout=TIMEOUT,
        )
        response.raise_for_status()
        for item in response.json().get("items", []):
            video_id = item.get("id", {}).get("videoId")
            if not video_id or video_id in found:
                continue
            snippet = item.get("snippet", {})
            title = snippet.get("title", "")
            accepted, reason = classify_title(title)
            stats[f"youtube:{reason if not accepted else 'accepted'}"] += 1
            if not accepted:
                continue
            found[video_id] = {
                "platform": "youtube",
                "title": title,
                "creator": snippet.get("channelTitle", "Unknown creator"),
                "channel_id": snippet.get("channelId"),
                "url": f"https://www.youtube.com/watch?v={video_id}",
                "started_at": snippet.get("publishedAt"),
                "metadata_checks": {
                    "youtube_live_search_result": True,
                    "explicit_gta_vi_title": True,
                    "gameplay_wording_in_title": True,
                    "visual_gameplay_verified": False,
                },
                "verification": "needs_human_visual_verification",
                "permission_confirmed": False,
                "capture_allowed": False,
            }
            if len(found) >= MAX_PER_PLATFORM:
                break
        if len(found) >= MAX_PER_PLATFORM:
            break
    print(f"YouTube: {len(found)} high-precision metadata candidate(s)")
    return list(found.values())


def twitch_candidates(stats: Counter) -> list[dict]:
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
    game = next(
        (g for g in games if g.get("name", "").strip().casefold() == "grand theft auto vi"),
        None,
    )
    if not game:
        print("Twitch: exact GTA VI category not returned; no category guessed.")
        return []

    response = requests.get(
        "https://api.twitch.tv/helix/streams",
        headers=headers,
        params={"game_id": game["id"], "first": 100},
        timeout=TIMEOUT,
    )
    response.raise_for_status()
    found = []
    for stream in response.json().get("data", []):
        title = stream.get("title", "")
        accepted, reason = classify_title(title)
        stats[f"twitch:{reason if not accepted else 'accepted'}"] += 1
        if not accepted:
            continue
        login = stream.get("user_login", "")
        found.append({
            "platform": "twitch",
            "title": title,
            "creator": stream.get("user_name", "Unknown creator"),
            "channel_id": stream.get("user_id"),
            "url": f"https://www.twitch.tv/{login}",
            "started_at": stream.get("started_at"),
            "viewer_count": stream.get("viewer_count", 0),
            "metadata_checks": {
                "exact_twitch_game_category": True,
                "explicit_gta_vi_title": True,
                "gameplay_wording_in_title": True,
                "visual_gameplay_verified": False,
            },
            "verification": "needs_human_visual_verification",
            "permission_confirmed": False,
            "capture_allowed": False,
        })
        if len(found) >= MAX_PER_PLATFORM:
            break
    print(f"Twitch: {len(found)} high-precision metadata candidate(s)")
    return found


def main() -> int:
    candidates: list[dict] = []
    errors: list[str] = []
    stats: Counter = Counter()
    prelaunch_blocked = is_prelaunch()
    if prelaunch_blocked:
        print(f"GTA VI discovery paused until official release date {GTA6_RELEASE_DATE.isoformat()}.")
        stats["safety:prelaunch_blocked"] += 1
    else:
        for label, fn in (("YouTube", youtube_candidates), ("Twitch", twitch_candidates)):
            try:
                candidates.extend(fn(stats))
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
        "mode": (
            "prelaunch_blocked_metadata_discovery"
            if prelaunch_blocked
            else "metadata_discovery_only_manual_review_required"
        ),
        "official_release_date": GTA6_RELEASE_DATE.isoformat(),
        "prelaunch_blocked": prelaunch_blocked,
        "candidate_count": len(candidates),
        "counts_by_platform": {
            "youtube": sum(c["platform"] == "youtube" for c in candidates),
            "twitch": sum(c["platform"] == "twitch" for c in candidates),
        },
        "filter_stats": dict(sorted(stats.items())),
        "candidates": candidates,
        "errors": errors,
        "safety": {
            "prelaunch_blocked": prelaunch_blocked,
            "visual_gameplay_verified": False,
            "creator_permission_confirmed": False,
            "capture_allowed": False,
            "auto_publish": False,
            "rule": (
                "Before the official release date in the first-release timezone "
                "(Pacific/Auckland by default), discovery is paused and no candidates are accepted. "
                "After release, a title/category match is only a lead: a human must inspect the "
                "actual live content and separately confirm creator permission. "
                "This discovery job never captures, downloads, or edits streams."
            ),
        },
    }
    OUT.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Wrote {len(candidates)} candidate(s) to {OUT}")
    if errors and len(errors) == 2 and not candidates:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
