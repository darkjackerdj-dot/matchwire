import fcntl
import html
import json
import os
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime
from pathlib import Path

import httplib2
from google.auth.exceptions import RefreshError
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_httplib2 import AuthorizedHttp
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
from googleapiclient.http import MediaFileUpload

from news_filter import (
    classify_story,
    evaluate_main_football_news,
    extract_proper_nouns,
    extract_story_entities,
    extract_story_tokens,
    extract_topic_buckets,
    is_similar_event,
    load_seen_events,
    normalize_title,
    parse_published_dt,
    save_seen_events,
)
from youtube_i18n import (
    clip_yt_title,
    upload_multilang_captions,
)
from match_stats import (
    fetch_completed_matchday_tables,
    fetch_live_match_updates,
    fetch_recent_finished_matches,
    render_full_standings_telegram_card,
    render_goal_telegram_card,
    render_halftime_telegram_card,
    render_match_telegram_card,
    send_goal_to_telegram,
    send_halftime_to_telegram,
    send_match_to_telegram,
    send_table_to_telegram,
    send_telegram_photo,
    send_telegram_photo_broadcast,
)

BASE_DIR = Path(__file__).resolve().parent
PYTHON_BIN = sys.executable

VIDEO = BASE_DIR / "matchwire_news_short.mp4"
SEEN_FILE = BASE_DIR / "youtube_seen.json"
TITLE_SEEN_FILE = BASE_DIR / "youtube_seen_titles.json"
EVENTS_SEEN_FILE = BASE_DIR / "youtube_seen_events.json"
MATCH_SEEN_FILE = BASE_DIR / "match_seen.json"
MATCH_JSON_FILE = BASE_DIR / "matchwire_match.json"
MATCH_CARD_FILE = BASE_DIR / "matchwire_tg_match.png"
GOAL_CARD_FILE = BASE_DIR / "matchwire_tg_goal.png"
HT_CARD_FILE = BASE_DIR / "matchwire_tg_ht.png"
TABLE_JSON_FILE = BASE_DIR / "matchwire_table.json"
TABLE_CARD_FILE = BASE_DIR / "matchwire_tg_table.png"
TG_NEWS_CARD_FILE = BASE_DIR / "matchwire_tg_news.png"
METADATA_FILE = BASE_DIR / "matchwire_latest.json"
MAX_STORIES_PER_RUN = 5

QUEUE_URL = "https://matchwire.darkjackerdj.workers.dev/youtube-queue"
SUBSCRIBERS_URL = "https://matchwire.darkjackerdj.workers.dev/subscribers"
QUEUE_TOKEN_FILE = BASE_DIR / ".youtube_queue_token"
QUEUE_STORY_FILE = BASE_DIR / "matchwire_queue_story.json"
TOKEN_FILE = BASE_DIR / "youtube_token.json"
LOCK_FILE = BASE_DIR / ".matchwire_youtube.lock"
LOCAL_DISABLE_FILE = BASE_DIR / ".disable_local_uploader"

COOLDOWN_FILE = BASE_DIR / ".youtube_upload_cooldown.json"
POLL_INTERVAL_SECONDS = 20

SCOPES = [
    "https://www.googleapis.com/auth/youtube.upload",
]


def log(message: str = "") -> None:
    if not message:
        print("", flush=True)
        return
    stamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    print(f"[{stamp}] {message}", flush=True)


def acquire_single_instance_lock():
    """Ensure only one instance of matchwire_auto_youtube.py runs at a time."""
    lock_fh = LOCK_FILE.open("w")
    try:
        fcntl.flock(lock_fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        lock_fh.write(f"{datetime.now().isoformat()}\n")
        lock_fh.flush()
        return lock_fh
    except BlockingIOError:
        lock_fh.close()
        return None


def _load_json_list(path: Path, strict: bool = False) -> list:
    if not path.exists():
        return []
    try:
        data = json.loads(path.read_text())
        return data if isinstance(data, list) else []
    except Exception:
        if strict:
            raise
        return []


def _save_json_list(path: Path, items: list) -> None:
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(items, indent=2))
    tmp.replace(path)


def get_queue_token() -> str:
    if not QUEUE_TOKEN_FILE.exists():
        raise FileNotFoundError(f"Queue token file not found: {QUEUE_TOKEN_FILE}")
    return QUEUE_TOKEN_FILE.read_text().strip()


def fetch_youtube_queue() -> list[dict]:
    token = get_queue_token()
    request = urllib.request.Request(
        QUEUE_URL,
        headers={
            "X-Matchwire-Queue-Token": token,
            "User-Agent": "Mozilla/5.0",
            "Accept": "application/json",
        },
        method="GET",
    )
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            data = json.loads(response.read().decode("utf-8"))
        if not data.get("ok"):
            raise RuntimeError(f"Queue API error: {data}")
        return data.get("queue", [])
    except urllib.error.HTTPError as exc:
        raise RuntimeError(f"Queue HTTP error: {exc.code} {exc.reason}") from exc


def acknowledge_queue_story(key: str) -> None:
    token = get_queue_token()
    payload = json.dumps({"action": "ack", "key": key}).encode("utf-8")
    request = urllib.request.Request(
        QUEUE_URL,
        data=payload,
        headers={
            "Content-Type": "application/json",
            "X-Matchwire-Queue-Token": token,
            "User-Agent": "Mozilla/5.0",
            "Accept": "application/json",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            data = json.loads(response.read().decode("utf-8"))
        if not data.get("ok"):
            raise RuntimeError(f"Queue ACK failed: {data}")
        log(f"✅ Queue ACK successful. Remaining: {data.get('remaining', '?')}")
    except urllib.error.HTTPError as exc:
        raise RuntimeError(f"Queue ACK HTTP error: {exc.code} {exc.reason}") from exc


def create_news_short(queue_story: dict) -> None:
    log("🎬 Creating Matchwire Broadcast Short...")
    QUEUE_STORY_FILE.write_text(json.dumps(queue_story, indent=2))
    subprocess.run(
        [PYTHON_BIN, str(BASE_DIR / "youtube_news_short.py"), "--story-file", str(QUEUE_STORY_FILE)],
        cwd=str(BASE_DIR),
        check=True,
    )
    log("✅ Short created!")


def _load_youtube_credentials() -> Credentials:
    creds = Credentials.from_authorized_user_file(str(TOKEN_FILE), SCOPES)
    if creds.expired and creds.refresh_token:
        log("🔄 Refreshing YouTube OAuth token...")
        creds.refresh(Request())
        TOKEN_FILE.write_text(creds.to_json())
    return creds


def _build_youtube_metadata(story: dict) -> tuple[str, str, list[str]]:
    title = story["title"].strip()
    source = story["source"].strip()
    link = story["link"].strip()

    latest_meta = {}
    if METADATA_FILE.exists():
        try:
            latest_meta = json.loads(METADATA_FILE.read_text())
        except Exception:
            latest_meta = {}

    bullets = latest_meta.get("bullets") or []
    summary = (latest_meta.get("summary") or "").strip()
    cls = classify_story(title, summary)
    badge = latest_meta.get("badge") or cls["badge"]
    hashtags = latest_meta.get("hashtags") or cls["hashtags"]
    tags = latest_meta.get("tags") or cls["tags"]

    suffix = " | Football News #Shorts"
    if len(title) + len(suffix) <= 100:
        youtube_title = f"{title}{suffix}"
    else:
        youtube_title = clip_yt_title(title)

    highlights_block = ""
    if bullets:
        highlights_block = "📌 Key Updates:\n" + "\n".join(f"• {b}" for b in bullets) + "\n\n"
    elif summary:
        highlights_block = f"{summary}\n\n"

    eng_description = (
        f"⚽ MATCHWIRE — {badge}\n\n"
        f"📰 {title}\n\n"
        f"{highlights_block}"
        f"🔗 Full story: {link}\n\n"
        "📲 Follow Matchwire for main football news:\n"
        "@matchwirenews\n\n"
        f"{' '.join(hashtags)}"
    )

    return youtube_title, eng_description[:4900], tags


def upload_to_youtube(story: dict) -> str:
    if not VIDEO.exists():
        raise FileNotFoundError(f"Video not found: {VIDEO}")

    creds = _load_youtube_credentials()
    raw_http = httplib2.Http(timeout=120)
    raw_http.redirect_codes = raw_http.redirect_codes - {308}
    http = AuthorizedHttp(creds, http=raw_http)
    youtube = build("youtube", "v3", http=http, cache_discovery=False)

    youtube_title, description, tags = _build_youtube_metadata(story)

    log(f"🚀 Uploading to YouTube: {youtube_title}")

    max_attempts = 3
    last_err = None
    for attempt in range(1, max_attempts + 1):
        try:
            body_payload = {
                "snippet": {
                    "title": youtube_title,
                    "description": description,
                    "tags": tags,
                    "categoryId": "17",
                    "defaultLanguage": "en",
                    "defaultAudioLanguage": "en",
                },
                "status": {
                    "privacyStatus": "public",
                    "selfDeclaredMadeForKids": False,
                },
            }
            request = youtube.videos().insert(
                part="snippet,status",
                body=body_payload,
                media_body=MediaFileUpload(
                    str(VIDEO),
                    mimetype="video/mp4",
                    chunksize=8 * 1024 * 1024,
                    resumable=True,
                ),
            )

            response = None
            while response is None:
                status, response = request.next_chunk(num_retries=5)
                if status:
                    progress = int(status.progress() * 100)
                    log(f"📤 Upload progress: {progress}%")

            video_id = response["id"]
            log(f"✅ YOUTUBE UPLOAD SUCCESS | ID={video_id} | https://www.youtube.com/watch?v={video_id}")
            upload_multilang_captions(youtube, video_id, BASE_DIR / "matchwire_beats.json", log_fn=log)
            return video_id

        except HttpError as exc:
            err_text = str(exc)
            if (
                "uploadLimitExceeded" in err_text
                or "number of videos they may upload" in err_text
                or "rateLimitExceeded" in err_text
                or "Video Uploads per day" in err_text
                or "Quota exceeded for quota metric" in err_text
            ):
                raise
            last_err = exc
            if exc.resp.status in (500, 502, 503, 504) and attempt < max_attempts:
                wait = attempt * 10
                log(f"⚠️ Transient YouTube HTTP {exc.resp.status}; retrying in {wait}s...")
                time.sleep(wait)
                continue
            raise
        except (TimeoutError, socket.timeout, httplib2.HttpLib2Error, OSError) as exc:
            last_err = exc
            if attempt < max_attempts:
                wait = attempt * 10
                log(f"⚠️ Upload network timeout ({exc}); retrying in {wait}s (attempt {attempt}/{max_attempts})...")
                time.sleep(wait)
                continue
            raise

    raise RuntimeError(f"Upload failed after retries: {last_err}")


def _select_next_story(queue: list[dict], seen: list, seen_titles: list, seen_events: list) -> dict | None:
    """Filter stale/duplicate/non-main stories (ACKing rejected ones) and return top priority newest story."""
    eligible: list[tuple[int, float, dict]] = []

    for story in queue:
        required = ("key", "title", "source", "link")
        if not all(field in story for field in required):
            log("⚠️ Skipping malformed queue item.")
            continue

        key = story["key"]
        title = story["title"]
        norm_title = normalize_title(title)

        if key in seen:
            log(f"⏭️ Already uploaded (key): {title}")
            acknowledge_queue_story(key)
            continue

        if norm_title in seen_titles:
            log(f"⏭️ Already uploaded (title): {title}")
            acknowledge_queue_story(key)
            continue

        similar, matched_title = is_similar_event(title, seen_events, summary=story.get("summary", ""))
        if similar:
            log(f"⏭️ Cross-source duplicate of '{matched_title}': {title}")
            acknowledge_queue_story(key)
            continue

        ok, score, reason = evaluate_main_football_news(story)
        if not ok:
            log(f"🚫 Filtered out [{reason}]: {title}")
            acknowledge_queue_story(key)
            continue

        pub_dt = parse_published_dt(story.get("published") or story.get("queued_at"))
        pub_ts = pub_dt.timestamp() if pub_dt else 0.0
        eligible.append((score, pub_ts, story))

    if not eligible:
        return None

    # Prioritize latest breaking main news first (newest + highest main-news score)
    eligible.sort(key=lambda item: (item[1], item[0]), reverse=True)
    top_score, _, top_story = eligible[0]
    log(f"🎯 Selected latest main story (score={top_score}): {top_story['title']}")
    return top_story


def _get_telegram_bot_token() -> str:
    env_tok = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    if env_tok:
        return env_tok
    env_file = BASE_DIR / ".env"
    if env_file.exists():
        for line in env_file.read_text().splitlines():
            line = line.strip()
            if line.startswith("BOT_TOKEN="):
                return line.split("=", 1)[1].strip().strip('"').strip("'")
    return ""


def process_live_match_updates(max_ht_yt_per_run: int = 2) -> None:
    """Poll live major matches for instant GOAL alerts and HALF TIME stats (Telegram + YouTube Shorts)."""
    bot_token = _get_telegram_bot_token()
    seen_matches = _load_json_list(MATCH_SEEN_FILE)
    try:
        live_data = fetch_live_match_updates()
    except Exception as exc:
        log(f"⚠️ Live match poll failed: {exc}")
        return

    subscribers = fetch_bot_subscribers() if bot_token else []
    changed = False

    # 1. Live Goal Alerts (Telegram)
    if bot_token:
        for goal in live_data.get("goals", []):
            uid = goal.get("uid")
            if not uid or uid in seen_matches:
                continue
            try:
                card_path = render_goal_telegram_card(goal, GOAL_CARD_FILE)
                ok = send_goal_to_telegram(goal, card_path, bot_token, "@matchwirenews")
                log(f"⚽ Live GOAL card sent={ok}: {goal['scorer']} ({goal['team']['short']} {goal.get('minute', '')})")
                for sub_id in subscribers:
                    send_goal_to_telegram(goal, card_path, bot_token, str(sub_id))
                if ok:
                    seen_matches.append(uid)
                    changed = True
            except Exception as exc:
                log(f"⚠️ Live goal send error: {exc}")

    # 2. Half-Time Stats Reports (YouTube Shorts + Telegram)
    ht_yt_count = 0
    for ht in live_data.get("halftimes", []):
        ht_uid = f"ht:{ht['event_id']}"
        if ht_uid in seen_matches:
            continue
        h, a = ht["home"], ht["away"]
        league = ht.get("league", "Football")
        headline = f"{h['short']} {h['score']}-{a['score']} {a['short']} | {league} Half-Time Stats"
        youtube_url = None

        if ht_yt_count < max_ht_yt_per_run:
            try:
                MATCH_JSON_FILE.write_text(json.dumps(ht, indent=2))
                bullets = []
                if ht.get("motm"):
                    motm = ht["motm"]
                    bullets.append(f"First-Half Star: {motm['name']} ({motm['rating']:.1f} • {motm.get('highlights') or 'Top Star'})")
                if ht.get("underrated"):
                    und = ht["underrated"]
                    bullets.append(f"Key Performer: {und['name']} ({und['rating']:.1f} • {und.get('highlights') or 'Unsung Hero'})")

                METADATA_FILE.write_text(json.dumps({
                    "title": headline,
                    "source": "Matchwire",
                    "link": "https://www.youtube.com/@matchwirenews-m1z",
                    "summary": f"Half Time: {h['short']} {h['score']} - {a['score']} {a['short']}",
                    "bullets": bullets,
                    "badge": f"{league.upper()} HALF TIME",
                    "hashtags": ["#Matchwire", "#HalfTime", "#Football", "#FootballStats", "#Shorts"],
                    "tags": ["football", "soccer", "half time", h["short"], a["short"], league, "stats"],
                }, indent=2))

                subprocess.run(
                    [PYTHON_BIN, str(BASE_DIR / "youtube_news_short.py"), "--match-file", str(MATCH_JSON_FILE)],
                    check=True,
                    cwd=str(BASE_DIR),
                )

                ht_story = {
                    "title": headline,
                    "source": "Matchwire",
                    "link": "https://www.youtube.com/@matchwirenews-m1z",
                }
                video_id = upload_to_youtube(ht_story)
                youtube_url = f"https://www.youtube.com/shorts/{video_id}"
                ht_yt_count += 1
                log(f"🎬 Half-Time Short uploaded: {youtube_url}")
            except HttpError as exc:
                err_text = str(exc)
                log(f"YOUTUBE HALFTIME UPLOAD ERROR: {exc}")
                if not (
                    "uploadLimitExceeded" in err_text
                    or "number of videos they may upload" in err_text
                    or "rateLimitExceeded" in err_text
                    or "Video Uploads per day" in err_text
                    or "Quota exceeded for quota metric" in err_text
                ):
                    log(f"⚠️ Skipping HT YT error and continuing Telegram: {exc}")
            except Exception as exc:
                log(f"⚠️ Half-Time YouTube generation error: {exc}")

        ok_tg = False
        if bot_token:
            try:
                card_path = render_halftime_telegram_card(ht, HT_CARD_FILE)
                ok_tg = send_halftime_to_telegram(ht, card_path, bot_token, "@matchwirenews", youtube_url=youtube_url)
                log(f"⏸️ Half-Time stats card sent={ok_tg}: {h['short']} {h['score']}-{a['score']} {a['short']}")
                for sub_id in subscribers:
                    send_halftime_to_telegram(ht, card_path, bot_token, str(sub_id), youtube_url=youtube_url)
            except Exception as exc:
                log(f"⚠️ Half-Time Telegram send error: {exc}")

        if ok_tg or youtube_url or not bot_token:
            seen_matches.append(ht_uid)
            changed = True

    if changed:
        _save_json_list(MATCH_SEEN_FILE, seen_matches[-400:])


def process_finished_matches(max_tg_per_run: int = 16, max_yt_per_run: int = 4) -> None:
    """Fetch all global finished matches, send Matchwire Telegram cards, and upload top recap Shorts."""
    seen_matches = _load_json_list(MATCH_SEEN_FILE)
    try:
        matches = fetch_recent_finished_matches(max_age_hours=24.0)
    except Exception as exc:
        log(f"⚠️ Match stats poll failed: {exc}")
        process_end_of_day_tables()
        return

    pending = [m for m in matches if m.get("event_id") and m["event_id"] not in seen_matches]
    if not pending:
        log("⚽ No new match results pending.")
        process_end_of_day_tables()
        return

    bot_token = _get_telegram_bot_token()
    subscribers = fetch_bot_subscribers() if bot_token else []
    tg_sent_count = 0
    yt_sent_count = 0

    for match in pending:
        if tg_sent_count >= max_tg_per_run:
            break
        eid = match["event_id"]
        home = match["home"]
        away = match["away"]
        league = match.get("league", "Football")
        headline = f"{home['short']} {home['score']}-{away['score']} {away['short']} | {league} Stats & MOTM"
        log(f"🏟️ Processing match result: {headline} (event={eid})")

        youtube_url = None
        if yt_sent_count < max_yt_per_run:
            MATCH_JSON_FILE.write_text(json.dumps(match, indent=2))
            bullets = []
            if match.get("motm"):
                motm = match["motm"]
                bullets.append(f"MOTM: {motm['name']} ({motm['rating']:.1f} • {motm.get('highlights') or 'Top Star'})")
            if match.get("underrated"):
                und = match["underrated"]
                bullets.append(f"Underrated Star: {und['name']} ({und['rating']:.1f} • {und.get('highlights') or 'Unsung Hero'})")

            METADATA_FILE.write_text(json.dumps({
                "title": headline,
                "source": "Matchwire",
                "link": "https://www.youtube.com/@matchwirenews-m1z",
                "summary": f"Full Time: {home['short']} {home['score']} - {away['score']} {away['short']}",
                "bullets": bullets,
                "badge": f"{league.upper()} RECAP",
                "hashtags": ["#Matchwire", "#Football", "#FootballStats", "#PlayerRatings", "#Shorts"],
                "tags": ["football", "soccer", home["short"], away["short"], league, "player ratings", "motm"],
            }, indent=2))

            subprocess.run(
                [PYTHON_BIN, str(BASE_DIR / "youtube_news_short.py"), "--match-file", str(MATCH_JSON_FILE)],
                check=True,
                cwd=str(BASE_DIR),
            )

            match_story = {
                "title": headline,
                "source": "Matchwire",
                "link": "https://www.youtube.com/@matchwirenews-m1z",
            }
            try:
                video_id = upload_to_youtube(match_story)
                youtube_url = f"https://www.youtube.com/shorts/{video_id}"
                yt_sent_count += 1
            except (HttpError, RefreshError) as exc:
                err_text = str(exc)
                log(f"YOUTUBE MATCH UPLOAD ERROR: {exc}")
                if not (
                    isinstance(exc, RefreshError)
                    or "invalid_grant" in err_text
                    or "uploadLimitExceeded" in err_text
                    or "number of videos they may upload" in err_text
                    or "rateLimitExceeded" in err_text
                    or "Video Uploads per day" in err_text
                    or "Quota exceeded for quota metric" in err_text
                ):
                    log("⚠️ Continuing Telegram match card despite YouTube error.")

        sent_tg = False
        if bot_token:
            try:
                card_path = render_match_telegram_card(match, MATCH_CARD_FILE)
                sent_tg = send_match_to_telegram(match, card_path, bot_token, "@matchwirenews", youtube_url=youtube_url)
                log(f"📲 Telegram match card sent={sent_tg} (event={eid})")
                for sub_id in subscribers:
                    send_match_to_telegram(match, card_path, bot_token, str(sub_id), youtube_url=youtube_url)
            except Exception as exc:
                log(f"⚠️ Telegram match card send error: {exc}")

        if sent_tg or youtube_url or not bot_token:
            seen_matches.append(eid)
            _save_json_list(MATCH_SEEN_FILE, seen_matches[-400:])
            tg_sent_count += 1

    process_end_of_day_tables()


def process_end_of_day_tables(max_tg_per_run: int = 4, max_yt_per_run: int = 2) -> None:
    """When all fixtures of a matchday for a league are completed, upload full standings to YouTube & Telegram."""
    seen_matches = _load_json_list(MATCH_SEEN_FILE)
    try:
        tables = fetch_completed_matchday_tables(max_age_hours=24.0)
    except Exception as exc:
        log(f"⚠️ End-of-day standings check failed: {exc}")
        return

    pending = [t for t in tables if t.get("uid") and t["uid"] not in seen_matches]
    if not pending:
        return

    bot_token = _get_telegram_bot_token()
    subscribers = fetch_bot_subscribers() if bot_token else []
    tg_sent = 0
    yt_sent = 0

    for pkg in pending:
        if tg_sent >= max_tg_per_run:
            break
        uid = pkg["uid"]
        league = pkg["league"]
        headline = f"{league} Points Table After Matchday ({pkg['date_label']}) | Full Standings"
        log(f"📊 Full matchday finished — publishing table: {uid} ({pkg['match_count']} matches)")

        youtube_url = None
        if yt_sent < max_yt_per_run:
            try:
                TABLE_JSON_FILE.write_text(json.dumps(pkg, indent=2))
                rows = pkg.get("table") or []
                bullets = [f"#{r['rank']} {r['name']} — {r['points']} pts ({r['gd']})" for r in rows[:3]]
                METADATA_FILE.write_text(json.dumps({
                    "title": headline,
                    "source": "Matchwire",
                    "link": "https://www.youtube.com/@matchwirenews-m1z",
                    "summary": f"Updated {league} Full Points Table after {pkg['match_count']} completed match(es).",
                    "bullets": bullets,
                    "badge": f"{league.upper()} TABLE",
                    "hashtags": ["#Matchwire", "#PointsTable", "#Standings", "#Football", "#Shorts"],
                    "tags": ["football", "points table", "standings", league, "Matchwire"],
                }, indent=2))
                subprocess.run(
                    [PYTHON_BIN, str(BASE_DIR / "youtube_news_short.py"), "--table-file", str(TABLE_JSON_FILE)],
                    check=True,
                    cwd=str(BASE_DIR),
                )
                tbl_story = {
                    "title": headline,
                    "source": "Matchwire",
                    "link": "https://www.youtube.com/@matchwirenews-m1z",
                }
                video_id = upload_to_youtube(tbl_story)
                youtube_url = f"https://www.youtube.com/shorts/{video_id}"
                yt_sent += 1
                log(f"🎬 Full Table Short uploaded: {youtube_url}")
            except HttpError as exc:
                err_text = str(exc)
                log(f"YOUTUBE TABLE UPLOAD ERROR: {exc}")
                if not (
                    "uploadLimitExceeded" in err_text
                    or "number of videos they may upload" in err_text
                    or "rateLimitExceeded" in err_text
                    or "Video Uploads per day" in err_text
                    or "Quota exceeded for quota metric" in err_text
                ):
                    log(f"⚠️ Skipping Table YT error and continuing Telegram: {exc}")
            except Exception as exc:
                log(f"⚠️ Table YouTube generation error: {exc}")

        ok_tg = False
        if bot_token:
            try:
                card_path = render_full_standings_telegram_card(pkg, TABLE_CARD_FILE)
                ok_tg = send_table_to_telegram(pkg, card_path, bot_token, "@matchwirenews", youtube_url=youtube_url)
                log(f"📲 Telegram Full Table sent={ok_tg} ({uid})")
                for sub_id in subscribers:
                    send_table_to_telegram(pkg, card_path, bot_token, str(sub_id), youtube_url=youtube_url)
            except Exception as exc:
                log(f"⚠️ Telegram table send error: {exc}")

        if ok_tg or youtube_url or not bot_token:
            seen_matches.append(uid)
            _save_json_list(MATCH_SEEN_FILE, seen_matches[-400:])
            tg_sent += 1


def fetch_bot_subscribers() -> list:
    """Fetch active @Matchwire_bot /start subscriber chat IDs from Cloudflare Worker KV."""
    try:
        req = urllib.request.Request(
            SUBSCRIBERS_URL,
            headers={
                "X-Matchwire-Queue-Token": get_queue_token(),
                "User-Agent": "MatchwireAutoYouTube/1.0",
            },
            method="GET",
        )
        with urllib.request.urlopen(req, timeout=15) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        return data.get("subscribers", [])
    except Exception as exc:
        log(f"⚠️ Could not fetch bot subscribers: {exc}")
        return []


def send_news_to_telegram(story: dict, youtube_url: str | None = None, chat_id: str = "@matchwirenews") -> bool:
    """Send 1080x1350 Status-Ready Matchwire News Card PNG + full story breakdown + YouTube link to channel & bot subscribers."""
    bot_token = _get_telegram_bot_token()
    if not bot_token or not TG_NEWS_CARD_FILE.exists():
        return False

    latest_meta = {}
    if METADATA_FILE.exists():
        try:
            latest_meta = json.loads(METADATA_FILE.read_text())
        except Exception:
            latest_meta = {}

    title = (story.get("title") or "").strip()
    source = (story.get("source") or "Matchwire").strip()
    link = (story.get("link") or "").strip()
    badge = latest_meta.get("badge") or "FOOTBALL NEWS"
    summary = (latest_meta.get("summary") or story.get("summary") or "").strip()
    bullets = latest_meta.get("bullets") or []

    lines = [
        f"🔥 <b>MATCHWIRE  •  {html.escape(badge)}</b>",
        "",
        f"📰 <b>{html.escape(title)}</b>",
    ]
    if summary and summary.lower() != title.lower():
        if len(summary) > 220:
            summary = summary[:217].rsplit(" ", 1)[0] + "..."
        lines.extend(["", html.escape(summary)])

    if bullets:
        lines.extend(["", "<b>📌 Key Details:</b>"])
        for b in bullets[:2]:
            b_clean = b[:160].rsplit(" ", 1)[0] + "..." if len(b) > 160 else b
            lines.append(f"▸ {html.escape(b_clean)}")

    lines.append("")
    if youtube_url:
        lines.append(f"🎬 <a href=\"{html.escape(youtube_url)}\">Watch Video Short on YouTube</a>")
    else:
        lines.append("📺 <a href=\"https://www.youtube.com/@matchwirenews-m1z\">Matchwire YouTube Shorts</a>")
    lines.append(f"🔗 <a href=\"{html.escape(link)}\">Read Full Story →</a>")
    lines.append("📲 @matchwirenews")

    caption = "\n".join(lines)
    return send_telegram_photo_broadcast(
        TG_NEWS_CARD_FILE,
        caption,
        bot_token,
        chat_id,
        fetch_bot_subscribers(),
    )


def main() -> None:
    once_mode = "--once" in sys.argv
    is_ci = os.environ.get("GITHUB_ACTIONS") == "true"

    if not is_ci and LOCAL_DISABLE_FILE.exists() and "--force" not in sys.argv:
        return

    lock_fh = acquire_single_instance_lock()
    if lock_fh is None:
        # Another instance is already active; exit quietly so cron/timer stays silent.
        return

    try:
        # Remove any legacy cooldown marker; no 24h lock is enforced.
        COOLDOWN_FILE.unlink(missing_ok=True)

        log("=================================")
        log("MATCHWIRE AUTO YOUTUBE STARTED" + (" (ONCE)" if once_mode else ""))
        log("=================================")

        if once_mode:
            process_live_match_updates()

        idle_announced = False
        stories_processed = 0

        while True:
            if not once_mode:
                process_live_match_updates()
            if once_mode and stories_processed >= MAX_STORIES_PER_RUN:
                process_finished_matches()
                log(f"✅ Reached per-run cap ({MAX_STORIES_PER_RUN}); remaining items run next cycle.")
                return
            try:
                queue = fetch_youtube_queue()
            except Exception as exc:
                log(f"⚠️ Could not read YouTube queue: {exc}")
                if once_mode:
                    process_finished_matches()
                    return
                time.sleep(POLL_INTERVAL_SECONDS)
                continue

            if not queue:
                process_finished_matches()
                if once_mode:
                    log("📭 Queue empty. Exiting single-pass run.")
                    return
                if not idle_announced:
                    log("📭 Queue empty. Waiting for fresh football news...")
                    idle_announced = True
                time.sleep(POLL_INTERVAL_SECONDS)
                continue

            idle_announced = False
            log(f"📦 YouTube queue fetched: {len(queue)} items")

            seen = _load_json_list(SEEN_FILE)
            try:
                seen_titles = _load_json_list(TITLE_SEEN_FILE, strict=True)
            except Exception:
                log("❌ Cannot read title history safely; pausing.")
                return
            seen_events = load_seen_events(EVENTS_SEEN_FILE)

            try:
                story = _select_next_story(queue, seen, seen_titles, seen_events)
            except Exception as exc:
                log(f"⚠️ Queue filtering/ACK error: {exc}")
                if once_mode:
                    process_finished_matches()
                    return
                time.sleep(POLL_INTERVAL_SECONDS)
                continue

            if story is None:
                process_finished_matches()
                if once_mode:
                    log("📭 No eligible main football news remaining. Exiting.")
                    return
                log("📭 No eligible main football news remaining; waiting for new stories...")
                time.sleep(POLL_INTERVAL_SECONDS)
                continue

            story_key = story["key"]
            norm_title = normalize_title(story["title"])

            try:
                create_news_short(story)
            except Exception as exc:
                log(f"❌ Video generation failed: {exc}")
                if once_mode:
                    raise
                time.sleep(POLL_INTERVAL_SECONDS)
                continue

            youtube_url = None
            quota_blocked = False
            auth_expired = False
            try:
                video_id = upload_to_youtube(story)
                youtube_url = f"https://www.youtube.com/shorts/{video_id}"
            except (HttpError, RefreshError) as exc:
                err_text = str(exc)
                log(f"YOUTUBE API ERROR: {exc}")
                if isinstance(exc, RefreshError) or "invalid_grant" in err_text:
                    log("⚠️ YouTube OAuth token expired (`invalid_grant`); still delivering Telegram Card! Run `python youtube_oauth.py` to renew YouTube uploads.")
                    auth_expired = True
                    quota_blocked = True
                elif (
                    "uploadLimitExceeded" in err_text
                    or "number of videos they may upload" in err_text
                    or "rateLimitExceeded" in err_text
                    or "Video Uploads per day" in err_text
                    or "Quota exceeded for quota metric" in err_text
                ):
                    log("⚠️ YouTube daily limit/quota hit; still posting Status Card to Telegram.")
                    quota_blocked = True
                else:
                    log("⚠️ YouTube upload error; still delivering Telegram Card so news never stalls.")
                    quota_blocked = True
            except Exception as exc:
                log(f"❌ YouTube upload failed: {exc}; still delivering Telegram Card so news never stalls.")
                quota_blocked = True

            try:
                tg_ok = send_news_to_telegram(story, youtube_url=youtube_url)
                log(f"📲 Telegram Status News Card sent={tg_ok}: {story['title']}")
            except Exception as exc:
                log(f"⚠️ Telegram Status News Card error: {exc}")

            if quota_blocked:
                # Avoid infinite retries while still marking story sent to Telegram
                seen.append(story_key)
                _save_json_list(SEEN_FILE, seen[-500:])
                acknowledge_queue_story(story_key)
                if once_mode:
                    process_finished_matches()
                    return
                time.sleep(POLL_INTERVAL_SECONDS)
                continue

            # Persist duplicate protection after successful processing
            seen.append(story_key)
            _save_json_list(SEEN_FILE, seen[-500:])

            if norm_title not in seen_titles:
                seen_titles.append(norm_title)
                _save_json_list(TITLE_SEEN_FILE, seen_titles)

            seen_events.append({
                "key": story_key,
                "title": story["title"],
                "summary": (story.get("summary") or "")[:300],
                "norm_title": norm_title,
                "tokens": extract_story_tokens(story["title"]),
                "entities": extract_story_entities(story["title"], story.get("summary", "")),
                "proper": extract_proper_nouns(story["title"]),
                "topics": extract_topic_buckets(f"{story['title']} {story.get('summary', '')}"),
                "ts": time.time(),
            })
            save_seen_events(EVENTS_SEEN_FILE, seen_events)

            try:
                acknowledge_queue_story(story_key)
            except Exception as exc:
                log(f"⚠️ Upload succeeded but queue ACK failed: {exc}")
                return

            stories_processed += 1
            log("➡️ Ready for next fresh story.")
    finally:
        try:
            fcntl.flock(lock_fh.fileno(), fcntl.LOCK_UN)
            lock_fh.close()
        except Exception:
            pass


if __name__ == "__main__":
    main()
