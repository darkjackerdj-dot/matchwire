import json
import os
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

from media_assets import download_crest, espn_crest_url

HEADERS = {
    "User-Agent": "Matchwire/1.0 (https://github.com/darkjackerdj-dot/matchwire)",
    "Accept": "application/json,image/*,*/*",
}

BIG_LEAGUES: tuple[tuple[str, str, bool], ...] = (
    ("eng.1", "PREMIER LEAGUE", False),
    ("esp.1", "LA LIGA", False),
    ("uefa.champions", "CHAMPIONS LEAGUE", False),
    ("uefa.europa", "EUROPA LEAGUE", False),
    ("ita.1", "SERIE A", False),
    ("ger.1", "BUNDESLIGA", False),
    ("fra.1", "LIGUE 1", False),
    ("eng.fa", "FA CUP", False),
    ("eng.league_cup", "CARABAO CUP", False),
    ("fifa.world", "WORLD CUP", False),
    ("uefa.euro", "UEFA EURO", False),
    ("conmebol.america", "COPA AMERICA", False),
    ("ksa.1", "SAUDI PRO LEAGUE", True),
    ("usa.1", "MLS", True),
)

MARQUEE_TEAMS = {"al nassr", "al hilal", "inter miami", "inter miami cf"}

FONT_BLACK = "/usr/share/fonts/truetype/noto/NotoSans-Black.ttf"
FONT_COND = "/usr/share/fonts/truetype/noto/NotoSans-CondensedBold.ttf"
FONT_BOLD = "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf"
FONT_SEMI = "/usr/share/fonts/truetype/noto/NotoSans-SemiBold.ttf"
FONT_MED = "/usr/share/fonts/truetype/noto/NotoSans-Medium.ttf"


def _font(path: str, size: int) -> ImageFont.FreeTypeFont:
    for candidate in (path, "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"):
        if Path(candidate).exists():
            return ImageFont.truetype(candidate, size)
    return ImageFont.load_default()


def _get_json(url: str) -> dict:
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=12) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _parse_stat_map(stat_list: list[dict]) -> dict[str, str]:
    out = {}
    for item in stat_list or []:
        name = item.get("name")
        val = item.get("displayValue")
        if name is not None and val is not None:
            out[name] = str(val)
    return out


def _num(val: str | None) -> float:
    if not val:
        return 0.0
    try:
        return float(str(val).replace("%", "").strip())
    except Exception:
        return 0.0


def _compute_player_rating(player: dict, team_won: bool, team_drew: bool, team_conceded: int) -> tuple[float, list[str], bool]:
    """Compute realistic 5.2-9.9 OneFootball/SofaScore style rating from real ESPN boxscore stats."""
    stats = _parse_stat_map(player.get("stats", []))
    played = _num(stats.get("appearances")) > 0 or _num(stats.get("subIns")) > 0 or player.get("starter")
    if not played:
        return 0.0, [], False

    goals = int(_num(stats.get("totalGoals")))
    assists = int(_num(stats.get("goalAssists")))
    sot = int(_num(stats.get("shotsOnTarget")))
    shots = int(_num(stats.get("totalShots")))
    saves = int(_num(stats.get("saves")))
    conceded = int(_num(stats.get("goalsConceded")))
    fouls_won = int(_num(stats.get("foulsSuffered")))
    yellow = int(_num(stats.get("yellowCards")))
    red = int(_num(stats.get("redCards")))

    pos_abbr = ((player.get("position") or {}).get("abbreviation") or "").upper()
    is_gk = pos_abbr == "G" or pos_abbr == "GK"
    is_def = pos_abbr in ("D", "CD", "CB", "LB", "RB", "WB", "FB")

    rating = 6.4
    rating += goals * 1.05
    rating += assists * 0.72
    rating += min(sot, 4) * 0.22
    rating += min(max(0, shots - sot), 3) * 0.08
    rating += min(saves, 7) * 0.22
    rating += min(fouls_won, 4) * 0.07

    if team_conceded == 0 and (is_gk or is_def) and player.get("starter"):
        rating += 0.55 if is_gk else 0.45
    elif is_gk and conceded >= 2:
        rating -= min(conceded - 1, 3) * 0.25

    if team_won:
        rating += 0.30
    elif team_drew:
        rating += 0.10

    rating -= yellow * 0.22
    rating -= red * 1.25

    rating = round(max(5.2, min(9.8, rating)), 1)

    highlights = []
    if goals:
        highlights.append(f"{goals}G")
    if assists:
        highlights.append(f"{assists}A")
    if saves >= 2:
        highlights.append(f"{saves} Saves")
    if sot >= 2 and not goals:
        highlights.append(f"{sot} SOT")
    if team_conceded == 0 and (is_gk or is_def) and player.get("starter"):
        highlights.append("Clean Sheet")
    if not highlights and team_won:
        highlights.append("Key Impact")

    return rating, highlights, (goals == 0)


def build_match_report(league_slug: str, league_name: str, event_id: str) -> dict | None:
    """Fetch full ESPN match summary, team stats, goal scorers, ratings, MOTM, and underrated star."""
    url = f"https://site.api.espn.com/apis/site/v2/sports/soccer/{league_slug}/summary?event={event_id}"
    try:
        summary = _get_json(url)
    except Exception:
        return None

    comp = (summary.get("header") or {}).get("competitions", [{}])[0]
    competitors = comp.get("competitors") or []
    if len(competitors) < 2:
        return None

    home_raw = next((c for c in competitors if c.get("homeAway") == "home"), competitors[0])
    away_raw = next((c for c in competitors if c.get("homeAway") == "away"), competitors[1])

    home_team = home_raw.get("team", {})
    away_team = away_raw.get("team", {})
    home_id = str(home_team.get("id", ""))
    away_id = str(away_team.get("id", ""))

    home_score = int(_num(home_raw.get("score")))
    away_score = int(_num(away_raw.get("score")))

    home_info = {
        "id": home_id,
        "name": home_team.get("displayName", "Home"),
        "short": home_team.get("shortDisplayName") or home_team.get("abbreviation") or home_team.get("displayName", "HOM"),
        "abbr": (home_team.get("abbreviation") or "HOM")[:4],
        "score": home_score,
        "logo": (home_team.get("logos") or [{}])[0].get("href") or espn_crest_url(home_id),
    }
    away_info = {
        "id": away_id,
        "name": away_team.get("displayName", "Away"),
        "short": away_team.get("shortDisplayName") or away_team.get("abbreviation") or away_team.get("displayName", "AWY"),
        "abbr": (away_team.get("abbreviation") or "AWY")[:4],
        "score": away_score,
        "logo": (away_team.get("logos") or [{}])[0].get("href") or espn_crest_url(away_id),
    }

    # Team statistics comparison
    bs_teams = (summary.get("boxscore") or {}).get("teams", [])
    h_stats_raw, a_stats_raw = {}, {}
    for bt in bs_teams:
        tid = str((bt.get("team") or {}).get("id", ""))
        smap = _parse_stat_map(bt.get("statistics", []))
        if tid == home_id:
            h_stats_raw = smap
        elif tid == away_id:
            a_stats_raw = smap

    stat_rows = []
    if h_stats_raw and a_stats_raw:
        def _pair(key, label, suffix=""):
            hv = h_stats_raw.get(key, "0")
            av = a_stats_raw.get(key, "0")
            return {"label": label, "home": f"{hv}{suffix}", "away": f"{av}{suffix}", "h_num": _num(hv), "a_num": _num(av)}

        stat_rows.append(_pair("possessionPct", "Possession", "%"))
        stat_rows.append(_pair("totalShots", "Total Shots"))
        stat_rows.append(_pair("shotsOnTarget", "Shots on Target"))
        hp_acc = int(_num(h_stats_raw.get("accuratePasses")))
        hp_tot = int(_num(h_stats_raw.get("totalPasses")))
        ap_acc = int(_num(a_stats_raw.get("accuratePasses")))
        ap_tot = int(_num(a_stats_raw.get("totalPasses")))
        hp_pct = round((hp_acc / hp_tot) * 100) if hp_tot else 0
        ap_pct = round((ap_acc / ap_tot) * 100) if ap_tot else 0
        stat_rows.append({"label": "Pass Accuracy", "home": f"{hp_pct}%", "away": f"{ap_pct}%", "h_num": float(hp_pct), "a_num": float(ap_pct)})
        stat_rows.append(_pair("wonCorners", "Corners"))

    # Goal scorers
    home_goals, away_goals = [], []
    for ke in summary.get("keyEvents", []):
        t_txt = ((ke.get("type") or {}).get("text") or "").lower()
        if not (ke.get("scoringPlay") or "goal" in t_txt):
            continue
        if "disallowed" in t_txt or "no goal" in t_txt:
            continue
        clk = (ke.get("clock") or {}).get("displayValue", "")
        parts = ke.get("participants") or []
        scorer = ((parts[0].get("athlete") or {}).get("displayName")) if parts else ""
        if not scorer:
            continue
        label = f"{scorer} {clk}".strip()
        tid = str((ke.get("team") or {}).get("id", ""))
        if tid == home_id:
            home_goals.append(label)
        elif tid == away_id:
            away_goals.append(label)

    # Player ratings, MOTM, and Underrated Performer
    all_rated = []
    for roster_team in summary.get("rosters", []):
        rt_info = roster_team.get("team") or {}
        tid = str(rt_info.get("id", ""))
        t_short = home_info["abbr"] if tid == home_id else away_info["abbr"]
        t_name = home_info["short"] if tid == home_id else away_info["short"]
        won = (tid == home_id and home_score > away_score) or (tid == away_id and away_score > home_score)
        drew = home_score == away_score
        conceded = away_score if tid == home_id else home_score

        for p in roster_team.get("roster", []):
            rating, tags, is_zero_goal = _compute_player_rating(p, won, drew, conceded)
            if rating <= 0:
                continue
            athlete = p.get("athlete") or {}
            name = athlete.get("displayName") or athlete.get("shortName") or ""
            if not name:
                continue
            all_rated.append({
                "name": name,
                "team_abbr": t_short,
                "team_name": t_name,
                "team_id": tid,
                "pos": ((p.get("position") or {}).get("abbreviation") or ""),
                "rating": rating,
                "highlights": " • ".join(tags),
                "zero_goal": is_zero_goal,
            })

    all_rated.sort(key=lambda x: x["rating"], reverse=True)
    motm = all_rated[0] if all_rated else None

    # Underrated performer: highest rated non-MOTM player who didn't score (GK/DEF/Assister/Playmaker), fallback 2nd best
    underrated = None
    if len(all_rated) >= 2:
        non_scorers = [p for p in all_rated[1:] if p["zero_goal"]]
        underrated = non_scorers[0] if non_scorers else all_rated[1]

    venue = ((summary.get("gameInfo") or {}).get("venue") or {}).get("fullName", "")
    match_date = comp.get("date", "")

    return {
        "event_id": str(event_id),
        "league_slug": league_slug,
        "league": league_name,
        "venue": venue,
        "date": match_date,
        "home": home_info,
        "away": away_info,
        "home_goals": home_goals,
        "away_goals": away_goals,
        "stats": stat_rows,
        "motm": motm,
        "underrated": underrated,
        "top_ratings": all_rated[:4],
    }


def fetch_recent_finished_matches(max_age_hours: float = 14.0) -> list[dict]:
    """Poll major leagues for recently completed football matches (never ISL/minor tiers)."""
    now = datetime.now(timezone.utc)
    date_strs = [
        now.strftime("%Y%m%d"),
        (now - timedelta(days=1)).strftime("%Y%m%d"),
    ]
    date_param = f"{date_strs[1]}-{date_strs[0]}"

    results: list[dict] = []
    seen_ids: set[str] = set()

    for slug, league_name, marquee_only in BIG_LEAGUES:
        try:
            sb = _get_json(f"https://site.api.espn.com/apis/site/v2/sports/soccer/{slug}/scoreboard?dates={date_param}")
        except Exception:
            continue

        for ev in sb.get("events", []):
            eid = str(ev.get("id", ""))
            if not eid or eid in seen_ids:
                continue
            state = ((ev.get("status") or {}).get("type") or {}).get("state", "")
            if state != "post":
                continue

            # Age check
            raw_date = ev.get("date")
            if raw_date:
                try:
                    dt = datetime.fromisoformat(raw_date.replace("Z", "+00:00"))
                    age_h = (now - dt).total_seconds() / 3600.0
                    if age_h > max_age_hours:
                        continue
                except Exception:
                    pass

            if marquee_only:
                comp = (ev.get("competitions") or [{}])[0]
                names = {((c.get("team") or {}).get("displayName") or "").lower() for c in comp.get("competitors", [])}
                if not any(m in n for n in names for m in MARQUEE_TEAMS):
                    continue

            seen_ids.add(eid)
            report = build_match_report(slug, league_name, eid)
            if report:
                results.append(report)

    return results


def _rating_color(val: float) -> tuple[int, int, int, int]:
    if val >= 8.3:
        return (16, 185, 129, 255)   # Emerald elite
    if val >= 7.5:
        return (34, 197, 94, 255)    # Green strong
    if val >= 6.8:
        return (224, 178, 62, 255)   # Gold solid
    return (148, 163, 184, 255)


def render_match_telegram_card(match: dict, out_path: Path = Path("matchwire_tg_match.png")) -> Path:
    """Render a crisp 1080x1350 (4:5) 433 / OneFootball style match graphic PNG for Telegram."""
    W, H = 1080, 1350
    img = Image.new("RGBA", (W, H), (8, 12, 19, 255))

    # Subtle radial stadium spotlights
    glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)
    gd.ellipse((120, -120, 960, 520), fill=(16, 185, 129, 44))
    gd.ellipse((240, 820, 840, 1420), fill=(224, 178, 62, 24))
    glow = glow.filter(ImageFilter.GaussianBlur(95))
    img = Image.alpha_composite(img, glow)
    d = ImageDraw.Draw(img)

    # Top Masthead
    d.rectangle((0, 0, W, 5), fill=(16, 185, 129, 255))
    d.rectangle((54, 48, 66, 60), fill=(220, 38, 38, 255))
    d.text((78, 40), "MATCHWIRE", font=_font(FONT_BLACK, 24), fill=(246, 248, 251, 255))
    lg_txt = f"{match['league']}  •  FULL TIME"
    lb = d.textbbox((0, 0), lg_txt, font=_font(FONT_COND, 23))
    d.rounded_rectangle((W - 54 - (lb[2] - lb[0]) - 28, 36, W - 54, 72), radius=6, fill=(18, 26, 39, 230), outline=(255, 255, 255, 42), width=1)
    d.text((W - 54 - (lb[2] - lb[0]) - 14, 43), lg_txt, font=_font(FONT_COND, 23), fill=(16, 185, 129, 255))

    # Scoreboard Card (y=102..420)
    d.rounded_rectangle((48, 102, W - 48, 430), radius=18, fill=(12, 18, 29, 235), outline=(255, 255, 255, 36), width=1)
    d.rectangle((48, 102, W - 48, 106), fill=(16, 185, 129, 240))

    h_crest = download_crest(match["home"]["logo"], Path("matchwire_home_crest.png"))
    a_crest = download_crest(match["away"]["logo"], Path("matchwire_away_crest.png"))

    if h_crest:
        hc = Image.open(h_crest).convert("RGBA").resize((138, 138), Image.Resampling.LANCZOS)
        img.alpha_composite(hc, (150, 144))
    if a_crest:
        ac = Image.open(a_crest).convert("RGBA").resize((138, 138), Image.Resampling.LANCZOS)
        img.alpha_composite(ac, (W - 150 - 138, 144))
    d = ImageDraw.Draw(img)

    score_txt = f"{match['home']['score']}  -  {match['away']['score']}"
    sf = _font(FONT_BLACK, 84)
    sb = d.textbbox((0, 0), score_txt, font=sf)
    d.text(((W - (sb[2] - sb[0])) // 2, 168), score_txt, font=sf, fill=(248, 250, 252, 255))

    nf = _font(FONT_BOLD, 25)
    for txt, cx in ((match["home"]["short"], 219), (match["away"]["short"], W - 219)):
        nb = d.textbbox((0, 0), txt, font=nf)
        d.text((cx - (nb[2] - nb[0]) // 2, 296), txt, font=nf, fill=(235, 241, 248, 255))

    # Goal scorers row inside scoreboard bottom
    gf = _font(FONT_MED, 19)
    h_g = ", ".join(match.get("home_goals", [])[:3]) or "No goals"
    a_g = ", ".join(match.get("away_goals", [])[:3]) or "No goals"
    if len(h_g) > 36:
        h_g = h_g[:33] + "..."
    if len(a_g) > 36:
        a_g = a_g[:33] + "..."
    d.line((84, 344, W - 84, 344), fill=(255, 255, 255, 24), width=1)
    d.text((84, 364), h_g, font=gf, fill=(175, 188, 204, 255))
    ab = d.textbbox((0, 0), a_g, font=gf)
    d.text((W - 84 - (ab[2] - ab[0]), 364), a_g, font=gf, fill=(175, 188, 204, 255))

    # Match Stats Card (y=456..838)
    d.rounded_rectangle((48, 456, W - 48, 838), radius=18, fill=(12, 18, 29, 235), outline=(255, 255, 255, 34), width=1)
    d.text((82, 480), "MATCH STATS", font=_font(FONT_COND, 24), fill=(16, 185, 129, 255))

    sy = 528
    val_f = _font(FONT_BOLD, 24)
    lbl_f = _font(FONT_SEMI, 22)
    for row in match.get("stats", [])[:5]:
        hv, av, lbl = row["home"], row["away"], row["label"]
        hn, an = row["h_num"], row["a_num"]
        tot = (hn + an) if (hn + an) > 0 else 1.0
        h_ratio = hn / tot

        d.text((82, sy), hv, font=val_f, fill=(246, 248, 251, 255))
        lb = d.textbbox((0, 0), lbl, font=lbl_f)
        d.text(((W - (lb[2] - lb[0])) // 2, sy + 2), lbl, font=lbl_f, fill=(170, 184, 200, 255))
        ab = d.textbbox((0, 0), av, font=val_f)
        d.text((W - 82 - (ab[2] - ab[0]), sy), av, font=val_f, fill=(246, 248, 251, 255))

        bar_y = sy + 36
        bar_w = W - 164
        split_x = 82 + int(bar_w * h_ratio)
        d.rounded_rectangle((82, bar_y, W - 82, bar_y + 10), radius=5, fill=(56, 189, 248, 210))
        d.rounded_rectangle((82, bar_y, max(92, split_x), bar_y + 10), radius=5, fill=(16, 185, 129, 245))
        sy += 60

    # MOTM + Underrated Spotlight Cards (y=864..1074)
    motm = match.get("motm")
    underrated = match.get("underrated")
    half_w = (W - 96 - 20) // 2

    for idx, (card_title, player, accent_c) in enumerate((
        ("MAN OF THE MATCH", motm, (224, 178, 62)),
        ("UNDERRATED STAR", underrated, (16, 185, 129)),
    )):
        cx0 = 48 + idx * (half_w + 20)
        cx1 = cx0 + half_w
        d.rounded_rectangle((cx0, 864, cx1, 1068), radius=16, fill=(12, 18, 29, 235), outline=(255, 255, 255, 36), width=1)
        d.rectangle((cx0, 864, cx1, 868), fill=(*accent_c, 245))
        d.text((cx0 + 24, 886), card_title, font=_font(FONT_COND, 21), fill=(*accent_c, 255))

        if player:
            r_str = f"{player['rating']:.1f}"
            d.rounded_rectangle((cx1 - 92, 884, cx1 - 22, 932), radius=10, fill=_rating_color(player["rating"]))
            rb = d.textbbox((0, 0), r_str, font=_font(FONT_BLACK, 26))
            d.text((cx1 - 92 + (70 - (rb[2] - rb[0])) // 2, 892), r_str, font=_font(FONT_BLACK, 26), fill=(7, 11, 17, 255))

            pname = player["name"]
            if len(pname) > 22:
                pname = pname[:20] + ".."
            d.text((cx0 + 24, 944), pname, font=_font(FONT_BOLD, 28), fill=(246, 248, 251, 255))
            d.text((cx0 + 24, 984), f"{player['team_abbr']}  •  {player['pos']}", font=_font(FONT_SEMI, 21), fill=(168, 182, 198, 255))
            d.text((cx0 + 24, 1018), player["highlights"][:36], font=_font(FONT_MED, 21), fill=(*accent_c, 255))

    # Top Player Ratings Strip (y=1092..1262)
    d.rounded_rectangle((48, 1092, W - 48, 1260), radius=16, fill=(12, 18, 29, 235), outline=(255, 255, 255, 32), width=1)
    d.text((82, 1112), "TOP PLAYER RATINGS", font=_font(FONT_COND, 21), fill=(168, 182, 198, 255))

    top_players = match.get("top_ratings", [])[:4]
    col_w = (W - 164 - 36) // 4
    for i, tp in enumerate(top_players):
        px0 = 82 + i * (col_w + 12)
        d.rounded_rectangle((px0, 1152, px0 + col_w, 1240), radius=12, fill=(18, 26, 40, 225), outline=(255, 255, 255, 24), width=1)
        r_txt = f"{tp['rating']:.1f}"
        d.rounded_rectangle((px0 + 12, 1164, px0 + 72, 1196), radius=6, fill=_rating_color(tp["rating"]))
        d.text((px0 + 24, 1168), r_txt, font=_font(FONT_BLACK, 20), fill=(7, 11, 17, 255))
        d.text((px0 + 82, 1169), tp["team_abbr"], font=_font(FONT_COND, 19), fill=(168, 182, 198, 255))
        sn = tp["name"].split()[-1][:14]
        d.text((px0 + 12, 1206), sn, font=_font(FONT_BOLD, 21), fill=(240, 245, 250, 255))

    # Footer
    d.text((54, 1292), "MATCHWIRE  •  OFFICIAL MATCH CENTRE", font=_font(FONT_COND, 21), fill=(140, 156, 174, 255))
    cb = d.textbbox((0, 0), "@matchwirenews", font=_font(FONT_BOLD, 22))
    d.text((W - 54 - (cb[2] - cb[0]), 1290), "@matchwirenews", font=_font(FONT_BOLD, 22), fill=(16, 185, 129, 255))

    img.convert("RGB").save(out_path, "PNG")
    return out_path


def send_telegram_photo(card_path: Path, caption: str, bot_token: str, chat_id: str = "@matchwirenews") -> bool:
    """Send a PNG graphic card + HTML caption to a Telegram channel/chat."""
    if not bot_token or not card_path.exists():
        return False

    boundary = "----MatchwireBoundary7MA4YWxkTrZu0gW"
    photo_bytes = card_path.read_bytes()
    parts = [
        f"--{boundary}\r\nContent-Disposition: form-data; name=\"chat_id\"\r\n\r\n{chat_id}\r\n".encode(),
        f"--{boundary}\r\nContent-Disposition: form-data; name=\"parse_mode\"\r\n\r\nHTML\r\n".encode(),
        f"--{boundary}\r\nContent-Disposition: form-data; name=\"caption\"\r\n\r\n{caption[:1020]}\r\n".encode(),
        f"--{boundary}\r\nContent-Disposition: form-data; name=\"photo\"; filename=\"card.png\"\r\nContent-Type: image/png\r\n\r\n".encode() + photo_bytes + b"\r\n",
        f"--{boundary}--\r\n".encode(),
    ]
    body = b"".join(parts)

    req = urllib.request.Request(
        f"https://api.telegram.org/bot{bot_token}/sendPhoto",
        data=body,
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            res = json.loads(resp.read().decode("utf-8"))
        return bool(res.get("ok"))
    except Exception as exc:
        print(f"⚠️ Telegram photo send failed: {exc}")
        return False


def send_match_to_telegram(match: dict, card_path: Path, bot_token: str, chat_id: str = "@matchwirenews", youtube_url: str | None = None) -> bool:
    """Send Matchwire match graphic card + rich HTML stats/ratings/MOTM caption to Telegram."""
    if not bot_token or not card_path.exists():
        return False

    h = match["home"]
    a = match["away"]
    motm = match.get("motm")
    und = match.get("underrated")

    lines = [
        f"⚽ <b>{match['league']} — FULL TIME</b>",
        "",
        f"<b>{h['name']} {h['score']} - {a['score']} {a['name']}</b>",
    ]

    if match.get("home_goals"):
        lines.append(f"🥅 {h['abbr']}: {', '.join(match['home_goals'][:5])}")
    if match.get("away_goals"):
        lines.append(f"🥅 {a['abbr']}: {', '.join(match['away_goals'][:5])}")

    if match.get("stats"):
        lines.append("")
        lines.append("📊 <b>Match Stats:</b>")
        for s in match["stats"][:4]:
            lines.append(f"• {s['label']}: <b>{s['home']}</b> vs <b>{s['away']}</b>")

    if motm or und:
        lines.append("")
    if motm:
        lines.append(f"🏆 <b>MOTM:</b> {motm['name']} ({motm['team_abbr']}) — <b>★ {motm['rating']:.1f}</b> <i>({motm['highlights']})</i>")
    if und:
        lines.append(f"💎 <b>Underrated Star:</b> {und['name']} ({und['team_abbr']}) — <b>★ {und['rating']:.1f}</b> <i>({und['highlights']})</i>")

    if youtube_url:
        lines.append("")
        lines.append(f"🎬 <a href=\"{youtube_url}\">Watch Match Recap Short on YouTube</a>")

    lines.append("")
    lines.append("📲 @matchwirenews")
    return send_telegram_photo(card_path, "\n".join(lines), bot_token, chat_id)
