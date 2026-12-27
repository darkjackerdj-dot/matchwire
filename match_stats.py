import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta, timezone
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps

from media_assets import download_crest, espn_crest_url, fetch_player_portrait

HEADERS = {
    "User-Agent": "Matchwire/1.0 (https://github.com/darkjackerdj-dot/matchwire)",
    "Accept": "application/json,image/*,*/*",
}

BIG_LEAGUES: tuple[tuple[str, str, int], ...] = (
    # (espn_slug, display_name, youtube_priority: 3=top, 2=major, 1=global)
    ("eng.1", "PREMIER LEAGUE", 3),
    ("esp.1", "LA LIGA", 3),
    ("uefa.champions", "CHAMPIONS LEAGUE", 3),
    ("ita.1", "SERIE A", 3),
    ("ger.1", "BUNDESLIGA", 3),
    ("fra.1", "LIGUE 1", 3),
    ("fifa.world", "WORLD CUP", 3),
    ("uefa.euro", "UEFA EURO", 3),
    ("conmebol.america", "COPA AMERICA", 3),
    ("uefa.europa", "EUROPA LEAGUE", 3),
    ("uefa.nations", "NATIONS LEAGUE", 3),
    ("fifa.cwc", "CLUB WORLD CUP", 3),
    ("eng.fa", "FA CUP", 3),
    ("eng.league_cup", "CARABAO CUP", 2),
    ("esp.copa_del_rey", "COPA DEL REY", 2),
    ("ita.coppa_italia", "COPPA ITALIA", 2),
    ("ger.dfb_pokal", "DFB-POKAL", 2),
    ("fra.coupe_de_france", "COUPE DE FRANCE", 2),
    ("uefa.europa.conf", "CONFERENCE LEAGUE", 2),
    ("caf.nations", "AFCON", 2),
    ("ksa.1", "SAUDI PRO LEAGUE", 2),
    ("usa.1", "MLS", 2),
    ("ned.1", "EREDIVISIE", 2),
    ("por.1", "PRIMEIRA LIGA", 2),
    ("bra.1", "BRASILEIRAO", 2),
    ("arg.1", "LIGA PROFESIONAL", 2),
    ("eng.2", "CHAMPIONSHIP", 1),
    ("esp.2", "LALIGA 2", 1),
    ("tur.1", "SUPER LIG", 1),
    ("sco.1", "SCOTTISH PREMIERSHIP", 1),
    ("bel.1", "BELGIAN PRO LEAGUE", 1),
    ("mex.1", "LIGA MX", 1),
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

    # Goal scorers + structured goal & assist alerts
    home_goals, away_goals = [], []
    home_goal_rows, away_goal_rows = [], []
    goal_events = []
    for idx_g, ke in enumerate(summary.get("keyEvents", [])):
        t_txt = ((ke.get("type") or {}).get("text") or "").lower()
        if not (ke.get("scoringPlay") or "goal" in t_txt):
            continue
        if "disallowed" in t_txt or "no goal" in t_txt:
            continue
        clk = (ke.get("clock") or {}).get("displayValue", "")
        parts = ke.get("participants") or []
        scorer = ((parts[0].get("athlete") or {}).get("displayName")) if parts else ""
        ev_text = str(ke.get("text") or "")
        if not scorer and "own goal by " in ev_text.lower():
            m_og = re.search(r"own goal by\s+([^.,;]+)", ev_text, re.I)
            if m_og:
                scorer = m_og.group(1).strip()
        if not scorer:
            continue

        assist = ""
        m_asst = re.search(
            r"assisted by\s+([^.,;]+?)(?:\s+(?:with|following|after|from|via|by)\b|\.|,|$)",
            ev_text,
            re.I,
        )
        if m_asst:
            assist = m_asst.group(1).strip(" ,.")

        is_pen = "penalty" in t_txt or "converts penalty" in ev_text.lower()
        is_og = "own goal" in t_txt or "own goal" in ev_text.lower()
        tag_extra = " (P)" if is_pen else (" (OG)" if is_og else "")
        scorer_disp = f"{scorer}{tag_extra}"
        label = f"{scorer_disp} {clk}".strip()
        if assist:
            label = f"{label} (Asst: {assist})"

        row_obj = {"scorer": scorer_disp, "minute": clk, "assist": assist}
        tid = str((ke.get("team") or {}).get("id", ""))
        if tid == home_id:
            home_goals.append(label)
            home_goal_rows.append(row_obj)
            scoring_team = home_info
        elif tid == away_id:
            away_goals.append(label)
            away_goal_rows.append(row_obj)
            scoring_team = away_info
        else:
            scoring_team = home_info

        goal_events.append({
            "uid": f"{event_id}:goal:{idx_g}:{clk}",
            "event_id": str(event_id),
            "league": league_name,
            "minute": clk,
            "scorer": scorer_disp,
            "assist": assist,
            "team": scoring_team,
            "home": home_info,
            "away": away_info,
            "text": ev_text,
        })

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
            smap = _parse_stat_map(p.get("stats", []))
            all_rated.append({
                "id": str(athlete.get("id") or ""),
                "headshot": (athlete.get("headshot") or {}).get("href") or "",
                "name": name,
                "team_abbr": t_short,
                "team_name": t_name,
                "team_id": tid,
                "pos": ((p.get("position") or {}).get("abbreviation") or ""),
                "rating": rating,
                "highlights": " • ".join(tags),
                "zero_goal": is_zero_goal,
                "key_stats": {
                    "goals": int(_num(smap.get("totalGoals"))),
                    "assists": int(_num(smap.get("goalAssists"))),
                    "shots": int(_num(smap.get("totalShots"))),
                    "sot": int(_num(smap.get("shotsOnTarget"))),
                    "saves": int(_num(smap.get("saves"))),
                    "fouls_won": int(_num(smap.get("foulsSuffered"))),
                },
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
    st_type = (comp.get("status") or {}).get("type") or {}
    status_state = st_type.get("state", "")
    status_detail = st_type.get("shortDetail") or st_type.get("description") or ""
    status_desc = (st_type.get("description") or "").lower()
    is_halftime = (
        status_state == "in"
        and (
            status_detail.upper() == "HT"
            or "halftime" in status_desc
            or any(((ke.get("type") or {}).get("text") or "").lower() == "halftime" for ke in summary.get("keyEvents", []))
        )
        and not any(((ke.get("type") or {}).get("text") or "").lower() == "start 2nd half" for ke in summary.get("keyEvents", []))
    )

    return {
        "event_id": str(event_id),
        "league_slug": league_slug,
        "league": league_name,
        "venue": venue,
        "date": match_date,
        "status_state": status_state,
        "status_detail": status_detail,
        "is_halftime": is_halftime,
        "home": home_info,
        "away": away_info,
        "home_goals": home_goals,
        "away_goals": away_goals,
        "home_goal_rows": home_goal_rows,
        "away_goal_rows": away_goal_rows,
        "goal_events": goal_events,
        "stats": stat_rows,
        "motm": motm,
        "underrated": underrated,
        "top_ratings": all_rated[:4],
        "standings_top4": fetch_league_top4(league_slug) if status_state == "post" else [],
    }


def fetch_league_top4(league_slug: str) -> list[dict]:
    """Fetch current Top 4 standings rows (`rank, name, abbr, played, points, logo`) for league matches."""
    if any(x in league_slug for x in ("champions", "europa", "cup", "fa", "pokal", "coppa", "coupe", "copa", "world", "euro", "afcon", "nations")):
        return []
    try:
        st = _get_json(f"https://site.api.espn.com/apis/v2/sports/soccer/{league_slug}/standings")
        entries = ((st.get("children") or [{}])[0].get("standings") or {}).get("entries", [])
        top4 = []
        for idx, e in enumerate(entries[:4], start=1):
            t = e.get("team") or {}
            smap = {s.get("name"): s.get("displayValue") for s in e.get("stats", [])}
            tid = str(t.get("id") or "")
            top4.append({
                "rank": idx,
                "name": t.get("shortDisplayName") or t.get("displayName") or "",
                "abbr": (t.get("abbreviation") or "")[:4],
                "played": str(smap.get("gamesPlayed") or "0"),
                "points": str(smap.get("points") or "0"),
                "logo": ((t.get("logos") or [{}])[0].get("href")) or (espn_crest_url(tid) if tid else ""),
            })
        return top4
    except Exception:
        return []


def _collect_league_events(slug: str, include_yesterday: bool = True) -> list[dict]:
    """Query default ESPN scoreboard + single date scoreboards (never hyphenated ranges which return 400)."""
    now = datetime.now(timezone.utc)
    urls = [f"https://site.api.espn.com/apis/site/v2/sports/soccer/{slug}/scoreboard"]
    urls.append(f"https://site.api.espn.com/apis/site/v2/sports/soccer/{slug}/scoreboard?dates={now.strftime('%Y%m%d')}")
    if include_yesterday:
        yest = (now - timedelta(days=1)).strftime("%Y%m%d")
        urls.append(f"https://site.api.espn.com/apis/site/v2/sports/soccer/{slug}/scoreboard?dates={yest}")

    events: list[dict] = []
    seen: set[str] = set()
    for u in urls:
        try:
            sb = _get_json(u)
        except Exception:
            continue
        for ev in sb.get("events", []):
            eid = str(ev.get("id", ""))
            if eid and eid not in seen:
                seen.add(eid)
                events.append(ev)
    return events


def fetch_recent_finished_matches(max_age_hours: float = 18.0) -> list[dict]:
    """Concurrently poll all global leagues & cups for recently completed football matches."""
    now = datetime.now(timezone.utc)
    candidates: list[tuple[int, str, str, str, str]] = []

    def _scan(item):
        slug, league_name, prio = item
        out = []
        for ev in _collect_league_events(slug, include_yesterday=True):
            eid = str(ev.get("id", ""))
            state = ((ev.get("status") or {}).get("type") or {}).get("state", "")
            if state != "post":
                continue
            raw_date = ev.get("date") or ""
            if raw_date:
                try:
                    dt = datetime.fromisoformat(raw_date.replace("Z", "+00:00"))
                    if (now - dt).total_seconds() / 3600.0 > max_age_hours:
                        continue
                except Exception:
                    pass
            out.append((prio, raw_date, slug, league_name, eid))
        return out

    with ThreadPoolExecutor(max_workers=10) as pool:
        futs = [pool.submit(_scan, item) for item in BIG_LEAGUES]
        for fut in as_completed(futs):
            try:
                candidates.extend(fut.result())
            except Exception:
                pass

    # Prioritize top-tier leagues & newest matches first
    candidates.sort(key=lambda x: (x[0], x[1]), reverse=True)
    seen_eids: set[str] = set()
    results: list[dict] = []
    for prio, raw_date, slug, league_name, eid in candidates:
        if eid in seen_eids:
            continue
        seen_eids.add(eid)
        report = build_match_report(slug, league_name, eid)
        if report:
            report["league_priority"] = prio
            results.append(report)
    return results


def fetch_live_match_updates() -> dict:
    """Concurrently poll live global matches (`state == 'in'`) for live Goal alerts & Half-Time stats reports."""
    live_refs: list[tuple[str, str, str]] = []

    def _scan_live(item):
        slug, league_name, _ = item
        out = []
        for ev in _collect_league_events(slug, include_yesterday=False):
            eid = str(ev.get("id", ""))
            state = ((ev.get("status") or {}).get("type") or {}).get("state", "")
            if state == "in":
                out.append((slug, league_name, eid))
        return out

    with ThreadPoolExecutor(max_workers=10) as pool:
        for fut in as_completed([pool.submit(_scan_live, item) for item in BIG_LEAGUES]):
            try:
                live_refs.extend(fut.result())
            except Exception:
                pass

    goals: list[dict] = []
    halftimes: list[dict] = []
    seen_eids: set[str] = set()
    for slug, league_name, eid in live_refs:
        if eid in seen_eids:
            continue
        seen_eids.add(eid)
        report = build_match_report(slug, league_name, eid)
        if not report:
            continue
        for ge in report.get("goal_events", []):
            goals.append(ge)
        if report.get("is_halftime"):
            halftimes.append(report)

    return {"goals": goals, "halftimes": halftimes}


def _rating_color(val: float) -> tuple[int, int, int, int]:
    if val >= 8.3:
        return (16, 185, 129, 255)   # Emerald elite
    if val >= 7.5:
        return (34, 197, 94, 255)    # Green strong
    if val >= 6.8:
        return (224, 178, 62, 255)   # Gold solid
    return (148, 163, 184, 255)


def _paste_bright_crest(canvas: Image.Image, crest_path: Path | None, cx: int, cy: int, size: int) -> Image.Image:
    """Composite a club crest centered at (cx, cy) with subtle soft frost halo so dark navy crests pop clearly."""
    from PIL import ImageOps
    if not crest_path or not crest_path.exists():
        return canvas
    try:
        c = ImageOps.contain(Image.open(crest_path).convert("RGBA"), (size, size), method=Image.Resampling.LANCZOS)
    except Exception:
        return canvas
    r = size // 2 + 12
    halo = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    ImageDraw.Draw(halo).ellipse((cx - r, cy - r, cx + r, cy + r), fill=(226, 234, 245, 36))
    halo = halo.filter(ImageFilter.GaussianBlur(14))
    canvas = Image.alpha_composite(canvas, halo)
    ImageDraw.Draw(canvas).ellipse((cx - r + 4, cy - r + 4, cx + r - 4, cy + r - 4), fill=(240, 245, 252, 24), outline=(255, 255, 255, 42), width=1)
    canvas.alpha_composite(c, (cx - c.width // 2, cy - c.height // 2))
    return canvas


def _paste_circular_inset(canvas: Image.Image, img_path: Path | None, cx: int, cy: int, diameter: int, border_color=(245, 248, 252, 235)) -> Image.Image:
    """Paste a crisp white-ringed circular portrait inset (like 433/SofaScore cards)."""
    if not img_path or not img_path.exists():
        return canvas
    try:
        src = ImageOps.fit(Image.open(img_path).convert("RGBA"), (diameter, diameter), method=Image.Resampling.LANCZOS, centering=(0.5, 0.20))
    except Exception:
        return canvas
    mask = Image.new("L", (diameter, diameter), 0)
    ImageDraw.Draw(mask).ellipse((0, 0, diameter - 1, diameter - 1), fill=255)
    bg = Image.new("RGBA", (diameter, diameter), (16, 24, 38, 255))
    bg.alpha_composite(src)
    bg.putalpha(mask)

    x0 = cx - diameter // 2
    y0 = cy - diameter // 2
    canvas.alpha_composite(bg, (x0, y0))
    ImageDraw.Draw(canvas).ellipse((x0 - 3, y0 - 3, x0 + diameter + 3, y0 + diameter + 3), outline=border_color, width=4)
    return canvas


def render_match_telegram_card(match: dict, out_path: Path = Path("matchwire_tg_match.png")) -> Path:
    """Render a pro 433 + SofaScore style Matchwire Full-Time Stats, Goals/Assists, MOTM Portrait & Table card."""
    h_rows = match.get("home_goal_rows") or [
        {"scorer": g, "minute": "", "assist": ""} for g in match.get("home_goals", [])
    ]
    a_rows = match.get("away_goal_rows") or [
        {"scorer": g, "minute": "", "assist": ""} for g in match.get("away_goals", [])
    ]
    max_g_rows = max(1, min(5, max(len(h_rows), len(a_rows))))
    goals_box_h = 74 + max_g_rows * 54

    standings = (match.get("standings_top4") or [])[:4]
    table_h = 236 if standings else 0

    W = 1080
    H = 1480 + goals_box_h + table_h
    img = Image.new("RGBA", (W, H), (8, 12, 19, 255))

    motm = match.get("motm")
    underrated = match.get("underrated")

    # Fetch MOTM & Underrated Star real portraits (Wikipedia + ESPN athlete cutout fallback)
    motm_img_path = None
    if motm:
        motm_img_path = fetch_player_portrait(
            motm["name"],
            Path("matchwire_motm_portrait.png"),
            headshot_url=motm.get("headshot"),
            athlete_id=motm.get("id"),
        )
    und_img_path = None
    if underrated:
        und_img_path = fetch_player_portrait(
            underrated["name"],
            Path("matchwire_und_portrait.png"),
            headshot_url=underrated.get("headshot"),
            athlete_id=underrated.get("id"),
        )

    h_crest = download_crest(match["home"]["logo"], Path("matchwire_home_crest.png"))
    a_crest = download_crest(match["away"]["logo"], Path("matchwire_away_crest.png"))

    # 1. Top 433 Hero Stage (y=0..460): stadium spotlight + faint crests + crisp non-cropped MOTM player hero
    hero_h = 460
    scrim = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ds = ImageDraw.Draw(scrim)
    ds.ellipse((140, -140, 940, 420), fill=(16, 185, 129, 44))
    ds.ellipse((-120, -60, 480, 360), fill=(59, 130, 246, 30))
    img = Image.alpha_composite(img, scrim)

    for cp, cx_wm in ((h_crest, 160), (a_crest, W - 160)):
        if cp and cp.exists():
            try:
                wm = Image.open(cp).convert("RGBA").resize((240, 240), Image.Resampling.LANCZOS)
                r, g, b, al = wm.split()
                wm = Image.merge("RGBA", (r, g, b, al.point(lambda p: int(p * 0.14))))
                img.alpha_composite(wm, (cx_wm - 120, 48))
            except Exception:
                pass

    if motm_img_path and motm_img_path.exists():
        try:
            mp = Image.open(motm_img_path).convert("RGBA")
            # Check if official transparent cutout (ESPN PNG) or full opaque photo (Wikipedia)
            corners = [mp.getpixel((0, 0))[3], mp.getpixel((mp.width - 1, 0))[3], mp.getpixel((0, mp.height - 1))[3]]
            is_cutout = any(a < 30 for a in corners)
            if is_cutout:
                target_h = 268
                target_w = max(120, int(mp.width * (target_h / max(1, mp.height))))
                mp_r = mp.resize((target_w, target_h), Image.Resampling.LANCZOS)
                px = (W - target_w) // 2
                img.alpha_composite(mp_r, (px, 28))
            else:
                # Feather opaque portrait smoothly into a wide studio plate instead of chopping off forehead
                p_fit = ImageOps.fit(mp.convert("RGB"), (420, 272), method=Image.Resampling.LANCZOS, centering=(0.5, 0.08)).convert("RGBA")
                mask = Image.new("L", (420, 272), 255)
                md = ImageDraw.Draw(mask)
                for edge in range(60):
                    val = int(255 * (edge / 60.0))
                    md.line((edge, 0, edge, 272), fill=min(val, 255))
                    md.line((419 - edge, 0, 419 - edge, 272), fill=min(val, 255))
                p_arr = p_fit.split()
                new_a = Image.composite(mask, Image.new("L", (420, 272), 0), mask)
                p_fit = Image.merge("RGBA", (p_arr[0], p_arr[1], p_arr[2], new_a))
                img.alpha_composite(p_fit, ((W - 420) // 2, 18))
        except Exception:
            pass

    fade = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    df = ImageDraw.Draw(fade)
    for y in range(0, 74):
        df.line((0, y, W, y), fill=(8, 12, 19, int(130 * (1 - y / 74))))
    for y in range(215, 290):
        ratio = (y - 215) / 75.0
        df.line((0, y, W, y), fill=(8, 12, 19, int(230 * (ratio ** 1.2))))
    img = Image.alpha_composite(img, fade)

    # Top-right circular inset portrait of Underrated Star (433 style dual spotlight!)
    if und_img_path and und_img_path.exists():
        img = _paste_circular_inset(img, und_img_path, cx=W - 140, cy=188, diameter=136)

    d = ImageDraw.Draw(img)
    # Top Masthead
    d.rectangle((0, 0, W, 6), fill=(16, 185, 129, 255))
    d.rectangle((54, 42, 68, 56), fill=(220, 38, 38, 255))
    d.text((82, 34), "MATCHWIRE", font=_font(FONT_BLACK, 25), fill=(246, 248, 251, 255))
    lg_txt = f"{match['league']}  •  FULL TIME"
    lb = d.textbbox((0, 0), lg_txt, font=_font(FONT_COND, 22))
    d.rounded_rectangle((W - 54 - (lb[2] - lb[0]) - 30, 30, W - 54, 68), radius=8, fill=(10, 16, 26, 225), outline=(16, 185, 129, 175), width=1)
    d.text((W - 54 - (lb[2] - lb[0]) - 15, 38), lg_txt, font=_font(FONT_COND, 22), fill=(16, 185, 129, 255))

    # 433-Style Scoreboard Strip Overlaid cleanly (y=268..480)
    sb_y0, sb_y1 = 272, 476
    d.rounded_rectangle((46, sb_y0, W - 46, sb_y1), radius=20, fill=(12, 18, 29, 232), outline=(255, 255, 255, 48), width=1)
    d.rectangle((46, sb_y0, W - 46, sb_y0 + 4), fill=(16, 185, 129, 250))

    img = _paste_bright_crest(img, h_crest, 212, sb_y0 + 88, 118)
    img = _paste_bright_crest(img, a_crest, W - 212, sb_y0 + 88, 118)
    d = ImageDraw.Draw(img)

    score_txt = f"{match['home']['score']}  -  {match['away']['score']}"
    sf = _font(FONT_BLACK, 88)
    sb = d.textbbox((0, 0), score_txt, font=sf)
    d.text(((W - (sb[2] - sb[0])) // 2, sb_y0 + 38), score_txt, font=sf, fill=(248, 250, 252, 255))

    nf = _font(FONT_BOLD, 26)
    for txt, cx in ((match["home"]["short"], 212), (match["away"]["short"], W - 212)):
        short_t = txt[:16]
        nb = d.textbbox((0, 0), short_t, font=nf)
        d.text((cx - (nb[2] - nb[0]) // 2, sb_y0 + 162), short_t, font=nf, fill=(240, 245, 251, 255))

    if match.get("venue"):
        vf = _font(FONT_MED, 18)
        vtxt = str(match["venue"])[:34]
        vb = d.textbbox((0, 0), vtxt, font=vf)
        d.text(((W - (vb[2] - vb[0])) // 2, sb_y0 + 148), vtxt, font=vf, fill=(142, 158, 178, 255))

    # 2. Dedicated GOALS & ASSISTS Card
    gy0 = sb_y1 + 18
    gy1 = gy0 + goals_box_h
    d.rounded_rectangle((46, gy0, W - 46, gy1), radius=18, fill=(12, 18, 29, 238), outline=(255, 255, 255, 36), width=1)
    d.text((82, gy0 + 18), "GOALS & ASSISTS", font=_font(FONT_COND, 21), fill=(16, 185, 129, 255))
    d.line((W // 2, gy0 + 52, W // 2, gy1 - 16), fill=(255, 255, 255, 24), width=1)

    sc_font = _font(FONT_BOLD, 21)
    as_font = _font(FONT_MED, 17)
    row_y = gy0 + 54
    for idx_row in range(max_g_rows):
        if idx_row < len(h_rows):
            gr = h_rows[idx_row]
            main_txt = f"{gr['minute']}  {gr['scorer']}".strip() if gr.get("minute") else gr["scorer"]
            d.text((82, row_y), main_txt[:28], font=sc_font, fill=(240, 245, 251, 255))
            if gr.get("assist"):
                d.text((82, row_y + 24), f"Asst: {gr['assist'][:28]}", font=as_font, fill=(56, 189, 248, 255))
        elif idx_row == 0 and not h_rows:
            d.text((82, row_y + 8), "No goals", font=as_font, fill=(125, 140, 158, 255))

        if idx_row < len(a_rows):
            gr = a_rows[idx_row]
            main_txt = f"{gr['minute']}  {gr['scorer']}".strip() if gr.get("minute") else gr["scorer"]
            d.text((W // 2 + 28, row_y), main_txt[:28], font=sc_font, fill=(240, 245, 251, 255))
            if gr.get("assist"):
                d.text((W // 2 + 28, row_y + 24), f"Asst: {gr['assist'][:28]}", font=as_font, fill=(56, 189, 248, 255))
        elif idx_row == 0 and not a_rows:
            d.text((W // 2 + 28, row_y + 8), "No goals", font=as_font, fill=(125, 140, 158, 255))
        row_y += 54

    # 3. SofaScore-Style MAN OF THE MATCH + UNDERRATED STAR Showcase
    sp_y0 = gy1 + 18
    sp_y1 = sp_y0 + 300
    left_w = 574
    d.rounded_rectangle((46, sp_y0, 46 + left_w, sp_y1), radius=18, fill=(13, 20, 33, 242), outline=(59, 130, 246, 135), width=1)
    d.rectangle((46, sp_y0, 46 + left_w, sp_y0 + 5), fill=(59, 130, 246, 255))
    d.text((74, sp_y0 + 20), "MAN OF THE MATCH", font=_font(FONT_COND, 20), fill=(96, 165, 250, 255))

    if motm:
        # Vibrant SofaScore Blue Rating Badge
        r_str = f"{motm['rating']:.1f}"
        d.rounded_rectangle((74, sp_y0 + 54, 178, sp_y0 + 124), radius=12, fill=(37, 99, 235, 255))
        rb = d.textbbox((0, 0), r_str, font=_font(FONT_BLACK, 40))
        d.text((74 + (104 - (rb[2] - rb[0])) // 2, sp_y0 + 66), r_str, font=_font(FONT_BLACK, 40), fill=(255, 255, 255, 255))

        d.text((196, sp_y0 + 56), motm["name"][:20], font=_font(FONT_BLACK, 28), fill=(246, 248, 251, 255))
        d.text((196, sp_y0 + 94), f"{motm['team_name']}  •  {motm.get('pos') or 'STAR'}", font=_font(FONT_SEMI, 20), fill=(168, 182, 200, 255))

        # SofaScore Tabular Stat Rows with 1px hairline dividers
        ks = motm.get("key_stats") or {}
        tab_rows = [
            ("GOALS / ASSISTS", f"{ks.get('goals', 0)}G  /  {ks.get('assists', 0)}A"),
            ("SHOTS (ON TARGET)", f"{ks.get('shots', 0)} ({ks.get('sot', 0)})"),
            ("HIGHLIGHTS", (motm.get("highlights") or "Top Performer")[:22]),
        ]
        ty = sp_y0 + 148
        for idx_t, (k_lbl, v_lbl) in enumerate(tab_rows):
            d.line((74, ty, 46 + left_w - 28, ty), fill=(255, 255, 255, 26), width=1)
            d.text((74, ty + 11), k_lbl, font=_font(FONT_COND, 18), fill=(150, 166, 186, 255))
            vb = d.textbbox((0, 0), v_lbl, font=_font(FONT_BOLD, 20))
            d.text((46 + left_w - 28 - (vb[2] - vb[0]), ty + 9), v_lbl, font=_font(FONT_BOLD, 20), fill=(244, 248, 252, 255))
            ty += 46

    # Right Side: UNDERRATED STAR Card + optional portrait inset
    ux0 = 46 + left_w + 18
    ux1 = W - 46
    d.rounded_rectangle((ux0, sp_y0, ux1, sp_y1), radius=18, fill=(12, 19, 30, 242), outline=(16, 185, 129, 135), width=1)
    d.rectangle((ux0, sp_y0, ux1, sp_y0 + 5), fill=(16, 185, 129, 255))
    d.text((ux0 + 24, sp_y0 + 20), "UNDERRATED STAR", font=_font(FONT_COND, 20), fill=(16, 185, 129, 255))
    if underrated:
        ur_str = f"{underrated['rating']:.1f}"
        d.rounded_rectangle((ux0 + 24, sp_y0 + 54, ux0 + 122, sp_y0 + 118), radius=12, fill=(16, 185, 129, 255))
        urb = d.textbbox((0, 0), ur_str, font=_font(FONT_BLACK, 36))
        d.text((ux0 + 24 + (98 - (urb[2] - urb[0])) // 2, sp_y0 + 65), ur_str, font=_font(FONT_BLACK, 36), fill=(7, 11, 17, 255))
        if und_img_path and und_img_path.exists():
            img = _paste_circular_inset(img, und_img_path, cx=ux1 - 74, cy=sp_y0 + 92, diameter=88, border_color=(16, 185, 129, 230))
            d = ImageDraw.Draw(img)

        d.text((ux0 + 24, sp_y0 + 150), underrated["name"][:20], font=_font(FONT_BLACK, 27), fill=(246, 248, 251, 255))
        d.text((ux0 + 24, sp_y0 + 188), f"{underrated['team_name']}  •  {underrated.get('pos') or 'KEY'}", font=_font(FONT_SEMI, 20), fill=(168, 182, 198, 255))
        d.line((ux0 + 24, sp_y0 + 228, ux1 - 24, sp_y0 + 228), fill=(255, 255, 255, 26), width=1)
        d.text((ux0 + 24, sp_y0 + 244), (underrated.get("highlights") or "Unsung Hero")[:28], font=_font(FONT_BOLD, 21), fill=(16, 185, 129, 255))

    # 4. Team Match Stats Card
    st_y0 = sp_y1 + 18
    st_y1 = st_y0 + 372
    d.rounded_rectangle((46, st_y0, W - 46, st_y1), radius=18, fill=(12, 18, 29, 238), outline=(255, 255, 255, 36), width=1)
    d.text((82, st_y0 + 20), "MATCH STATS", font=_font(FONT_COND, 22), fill=(16, 185, 129, 255))

    sy = st_y0 + 66
    val_f = _font(FONT_BLACK, 24)
    lbl_f = _font(FONT_SEMI, 21)
    for row in match.get("stats", [])[:5]:
        hv, av, lbl = row["home"], row["away"], row["label"]
        hn, an = row["h_num"], row["a_num"]
        tot = (hn + an) if (hn + an) > 0 else 1.0
        h_ratio = hn / tot

        d.text((82, sy), hv, font=val_f, fill=(246, 248, 251, 255))
        lb = d.textbbox((0, 0), lbl, font=lbl_f)
        d.text(((W - (lb[2] - lb[0])) // 2, sy + 2), lbl, font=lbl_f, fill=(175, 190, 206, 255))
        ab = d.textbbox((0, 0), av, font=val_f)
        d.text((W - 82 - (ab[2] - ab[0]), sy), av, font=val_f, fill=(246, 248, 251, 255))

        bar_y = sy + 35
        bar_w = W - 164
        split_x = 82 + int(bar_w * h_ratio)
        d.rounded_rectangle((82, bar_y, W - 82, bar_y + 11), radius=5, fill=(56, 189, 248, 215))
        d.rounded_rectangle((82, bar_y, max(94, split_x), bar_y + 11), radius=5, fill=(16, 185, 129, 250))
        sy += 58

    # 5. Top Player Ratings Strip
    tp_y0 = st_y1 + 18
    tp_y1 = tp_y0 + 160
    d.rounded_rectangle((46, tp_y0, W - 46, tp_y1), radius=16, fill=(12, 18, 29, 238), outline=(255, 255, 255, 34), width=1)
    d.text((82, tp_y0 + 16), "TOP PLAYER RATINGS", font=_font(FONT_COND, 20), fill=(168, 182, 198, 255))

    top_players = match.get("top_ratings", [])[:4]
    col_w = (W - 164 - 36) // 4
    for i, tp in enumerate(top_players):
        px0 = 82 + i * (col_w + 12)
        d.rounded_rectangle((px0, tp_y0 + 50, px0 + col_w, tp_y1 - 18), radius=12, fill=(18, 26, 40, 230), outline=(255, 255, 255, 26), width=1)
        r_txt = f"{tp['rating']:.1f}"
        r_fill = (37, 99, 235, 255) if i == 0 else _rating_color(tp["rating"])
        r_text_col = (255, 255, 255, 255) if i == 0 else (7, 11, 17, 255)
        d.rounded_rectangle((px0 + 12, tp_y0 + 62, px0 + 72, tp_y0 + 94), radius=6, fill=r_fill)
        d.text((px0 + 23, tp_y0 + 66), r_txt, font=_font(FONT_BLACK, 20), fill=r_text_col)
        d.text((px0 + 82, tp_y0 + 67), tp["team_abbr"], font=_font(FONT_COND, 19), fill=(168, 182, 198, 255))
        sn = tp["name"].split()[-1][:14]
        d.text((px0 + 12, tp_y0 + 104), sn, font=_font(FONT_BOLD, 21), fill=(240, 245, 250, 255))

    # 6. Optional Top 4 League Table (433 style bottom table!)
    cur_bottom = tp_y1
    if standings:
        tb_y0 = cur_bottom + 18
        tb_y1 = tb_y0 + 218
        d.rounded_rectangle((46, tb_y0, W - 46, tb_y1), radius=16, fill=(12, 18, 29, 238), outline=(255, 255, 255, 34), width=1)
        d.text((82, tb_y0 + 14), f"{match['league']}  •  TOP 4", font=_font(FONT_COND, 19), fill=(16, 185, 129, 255))
        d.text((W - 210, tb_y0 + 14), "P", font=_font(FONT_COND, 18), fill=(140, 156, 175, 255))
        d.text((W - 130, tb_y0 + 14), "PTS", font=_font(FONT_COND, 18), fill=(140, 156, 175, 255))

        ry = tb_y0 + 48
        for idx_s, srow in enumerate(standings):
            if idx_s > 0:
                d.line((82, ry - 4, W - 82, ry - 4), fill=(255, 255, 255, 20), width=1)
            d.text((82, ry + 6), str(srow["rank"]), font=_font(FONT_BLACK, 20), fill=(16, 185, 129, 255) if idx_s == 0 else (180, 194, 210, 255))
            tc = download_crest(srow.get("logo") or "", Path(f"matchwire_tbl_crest_{idx_s}.png"))
            if tc and tc.exists():
                img = _paste_bright_crest(img, tc, 134, ry + 17, 26)
                d = ImageDraw.Draw(img)
            d.text((160, ry + 6), srow["name"][:24], font=_font(FONT_BOLD, 21), fill=(244, 247, 251, 255))
            d.text((W - 212, ry + 6), str(srow["played"]), font=_font(FONT_MED, 20), fill=(180, 194, 210, 255))
            d.text((W - 130, ry + 6), str(srow["points"]), font=_font(FONT_BLACK, 21), fill=(246, 248, 251, 255))
            ry += 40
        cur_bottom = tb_y1

    # Footer
    fy = cur_bottom + 24
    d.text((54, fy), "MATCHWIRE", font=_font(FONT_BLACK, 22), fill=(220, 228, 238, 255))
    cb = d.textbbox((0, 0), "@matchwirenews", font=_font(FONT_BOLD, 22))
    d.text((W - 54 - (cb[2] - cb[0]), fy - 2), "@matchwirenews", font=_font(FONT_BOLD, 22), fill=(16, 185, 129, 255))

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
    for attempt in range(2):
        try:
            with urllib.request.urlopen(req, timeout=25) as resp:
                res = json.loads(resp.read().decode("utf-8"))
            return bool(res.get("ok"))
        except urllib.error.HTTPError as exc:
            if exc.code == 403:
                return False
            print(f"⚠️ Telegram photo send failed: {exc}")
            return False
        except Exception as exc:
            if attempt == 0:
                time.sleep(1.5)
                continue
            print(f"⚠️ Telegram photo send failed: {exc}")
            return False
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


def render_goal_telegram_card(goal: dict, out_path: Path = Path("matchwire_tg_goal.png")) -> Path:
    """Render a crisp 1080x960 Matchwire GOAL Alert graphic PNG for Telegram Status & Channel."""
    from PIL import ImageOps

    W, H = 1080, 960
    img = Image.new("RGBA", (W, H), (8, 12, 19, 255))

    glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)
    gd.ellipse((140, -140, 940, 560), fill=(16, 185, 129, 55))
    gd.ellipse((-80, 420, 420, 920), fill=(245, 158, 11, 35))
    glow = glow.filter(ImageFilter.GaussianBlur(70))
    img = Image.alpha_composite(img, glow)
    d = ImageDraw.Draw(img)

    # Top accent bar + Masthead
    d.rectangle((0, 0, W, 6), fill=(16, 185, 129, 255))
    d.rectangle((54, 42, 68, 56), fill=(220, 38, 38, 255))
    d.text((84, 34), "MATCHWIRE", font=_font(FONT_BLACK, 26), fill=(246, 248, 251, 255))

    lg_txt = f"{goal['league']}  •  LIVE GOAL"
    lf = _font(FONT_COND, 22)
    lb = d.textbbox((0, 0), lg_txt, font=lf)
    lw = lb[2] - lb[0]
    d.rounded_rectangle((W - 54 - lw - 34, 30, W - 54, 70), radius=8, fill=(14, 21, 33, 235), outline=(16, 185, 129, 175), width=1)
    d.text((W - 54 - lw - 17, 38), lg_txt, font=lf, fill=(16, 185, 129, 255))

    # Hero Goal Spotlight Box
    d.rounded_rectangle((46, 102, W - 46, 565), radius=20, fill=(13, 20, 32, 238), outline=(16, 185, 129, 165), width=2)
    d.rectangle((46, 102, W - 46, 108), fill=(16, 185, 129, 255))

    # Giant GOAL! + Minute Pill
    d.text((84, 138), "GOAL!", font=_font(FONT_BLACK, 84), fill=(16, 185, 129, 255))
    m_txt = goal.get("minute") or "LIVE"
    mf = _font(FONT_BLACK, 42)
    mb = d.textbbox((0, 0), m_txt, font=mf)
    mw = max(116, mb[2] - mb[0] + 44)
    d.rounded_rectangle((W - 84 - mw, 146, W - 84, 222), radius=14, fill=(245, 158, 11, 255))
    d.text((W - 84 - mw + (mw - (mb[2] - mb[0])) // 2, 160), m_txt, font=mf, fill=(7, 11, 17, 255))

    # Scoring Club Crest + Scorer Name + Assist
    team = goal["team"]
    crest_path = download_crest(team.get("logo") or espn_crest_url(team["id"]), Path(f"matchwire_goal_team_{team['id']}.png"))
    if crest_path and crest_path.exists():
        img = _paste_bright_crest(img, crest_path, 161, 382, 142)
        d = ImageDraw.Draw(img)

    sx = 272 if crest_path and crest_path.exists() else 84
    d.text((sx, 312), goal["scorer"][:24], font=_font(FONT_BLACK, 54), fill=(246, 248, 251, 255))
    sub_line = f"{team['name']}"
    if goal.get("assist"):
        sub_line += f"  •  Assist: {goal['assist']}"
    d.text((sx, 392), sub_line[:44], font=_font(FONT_SEMI, 29), fill=(182, 196, 214, 255))

    # Live Scoreboard Card underneath
    h = goal["home"]
    a = goal["away"]
    d.rounded_rectangle((46, 598, W - 46, 860), radius=18, fill=(13, 20, 32, 235), outline=(255, 255, 255, 36), width=1)
    hc_p = download_crest(h.get("logo") or espn_crest_url(h["id"]), Path(f"matchwire_goal_h_{h['id']}.png"))
    ac_p = download_crest(a.get("logo") or espn_crest_url(a["id"]), Path(f"matchwire_goal_a_{a['id']}.png"))
    img = _paste_bright_crest(img, hc_p, 210, 695, 112)
    img = _paste_bright_crest(img, ac_p, W - 210, 695, 112)

    d = ImageDraw.Draw(img)
    sc_txt = f"{h['score']}  -  {a['score']}"
    sc_f = _font(FONT_BLACK, 82)
    sb = d.textbbox((0, 0), sc_txt, font=sc_f)
    d.text((W // 2 - (sb[2] - sb[0]) // 2, 650), sc_txt, font=sc_f, fill=(248, 250, 252, 255))

    tf = _font(FONT_BOLD, 28)
    for nm, cx in ((h["short"], 210), (a["short"], W - 210)):
        nb = d.textbbox((0, 0), nm[:15], font=tf)
        d.text((cx - (nb[2] - nb[0]) // 2, 782), nm[:15], font=tf, fill=(228, 236, 245, 255))

    # Footer
    d.text((54, 898), "MATCHWIRE", font=_font(FONT_BLACK, 22), fill=(220, 228, 238, 255))
    cb = d.textbbox((0, 0), "@matchwirenews", font=_font(FONT_BOLD, 22))
    d.text((W - 54 - (cb[2] - cb[0]), 896), "@matchwirenews", font=_font(FONT_BOLD, 22), fill=(16, 185, 129, 255))

    img.convert("RGB").save(out_path, "PNG")
    return out_path


def render_halftime_telegram_card(match: dict, out_path: Path = Path("matchwire_tg_ht.png")) -> Path:
    """Render a crisp 1080x1140 Matchwire HALF TIME Stats Graphic PNG for Telegram."""
    from PIL import ImageOps

    W, H = 1080, 1140
    img = Image.new("RGBA", (W, H), (8, 12, 19, 255))

    glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)
    gd.ellipse((140, -140, 940, 520), fill=(245, 158, 11, 45))
    gd.ellipse((160, 560, 920, 1140), fill=(16, 185, 129, 32))
    glow = glow.filter(ImageFilter.GaussianBlur(70))
    img = Image.alpha_composite(img, glow)
    d = ImageDraw.Draw(img)

    d.rectangle((0, 0, W, 6), fill=(245, 158, 11, 255))
    d.rectangle((54, 42, 68, 56), fill=(220, 38, 38, 255))
    d.text((84, 34), "MATCHWIRE", font=_font(FONT_BLACK, 26), fill=(246, 248, 251, 255))

    lg_txt = f"{match['league']}  •  HALF TIME"
    lf = _font(FONT_COND, 22)
    lb = d.textbbox((0, 0), lg_txt, font=lf)
    lw = lb[2] - lb[0]
    d.rounded_rectangle((W - 54 - lw - 34, 30, W - 54, 70), radius=8, fill=(14, 21, 33, 235), outline=(245, 158, 11, 175), width=1)
    d.text((W - 54 - lw - 17, 38), lg_txt, font=lf, fill=(245, 158, 11, 255))

    # Scoreboard Card
    h = match["home"]
    a = match["away"]
    d.rounded_rectangle((46, 102, W - 46, 430), radius=20, fill=(13, 20, 32, 235), outline=(255, 255, 255, 36), width=1)
    hc_p = download_crest(h.get("logo") or espn_crest_url(h["id"]), Path(f"matchwire_ht_h_{h['id']}.png"))
    ac_p = download_crest(a.get("logo") or espn_crest_url(a["id"]), Path(f"matchwire_ht_a_{a['id']}.png"))
    img = _paste_bright_crest(img, hc_p, 220, 208, 128)
    img = _paste_bright_crest(img, ac_p, W - 220, 208, 128)

    d = ImageDraw.Draw(img)
    sc_txt = f"{h['score']}  -  {a['score']}"
    sc_f = _font(FONT_BLACK, 88)
    sb = d.textbbox((0, 0), sc_txt, font=sc_f)
    d.text((W // 2 - (sb[2] - sb[0]) // 2, 162), sc_txt, font=sc_f, fill=(248, 250, 252, 255))

    tf = _font(FONT_BOLD, 30)
    for nm, cx in ((h["short"], 220), (a["short"], W - 220)):
        nb = d.textbbox((0, 0), nm[:15], font=tf)
        d.text((cx - (nb[2] - nb[0]) // 2, 300), nm[:15], font=tf, fill=(244, 247, 251, 255))

    d.line((82, 355, W - 82, 355), fill=(255, 255, 255, 26), width=1)
    gf = _font(FONT_MED, 22)
    hg_txt = ", ".join(match["home_goals"][:3]) if match.get("home_goals") else "No goals"
    ag_txt = ", ".join(match["away_goals"][:3]) if match.get("away_goals") else "No goals"
    d.text((82, 376), hg_txt[:42], font=gf, fill=(195, 210, 225, 255))
    ab = d.textbbox((0, 0), ag_txt[:42], font=gf)
    d.text((W - 82 - (ab[2] - ab[0]), 376), ag_txt[:42], font=gf, fill=(195, 210, 225, 255))

    # Half-Time Stats Bars
    d.rounded_rectangle((46, 458, W - 46, 1048), radius=18, fill=(13, 20, 32, 232), outline=(255, 255, 255, 34), width=1)
    d.text((82, 488), "HALF TIME STATS", font=_font(FONT_COND, 22), fill=(245, 158, 11, 255))

    sy = 545
    sf_num = _font(FONT_BLACK, 28)
    sf_lbl = _font(FONT_SEMI, 23)
    for row in (match.get("stats") or [])[:5]:
        d.text((82, sy), str(row["home"]), font=sf_num, fill=(244, 247, 251, 255))
        ab = d.textbbox((0, 0), str(row["away"]), font=sf_num)
        d.text((W - 82 - (ab[2] - ab[0]), sy), str(row["away"]), font=sf_num, fill=(244, 247, 251, 255))
        lb = d.textbbox((0, 0), row["label"], font=sf_lbl)
        d.text((W // 2 - (lb[2] - lb[0]) // 2, sy + 2), row["label"], font=sf_lbl, fill=(182, 196, 212, 255))

        bx0, bx1, by = 82, W - 82, sy + 42
        bw = bx1 - bx0
        tot = max(row["h_num"] + row["a_num"], 1.0)
        hw = int(bw * (row["h_num"] / tot))
        hw = max(18, min(bw - 18, hw))
        d.rounded_rectangle((bx0, by, bx1, by + 13), radius=6, fill=(24, 34, 48, 255))
        d.rounded_rectangle((bx0, by, bx0 + hw - 3, by + 13), radius=6, fill=(16, 185, 129, 255))
        d.rounded_rectangle((bx0 + hw + 3, by, bx1, by + 13), radius=6, fill=(56, 189, 248, 255))
        sy += 96

    # Footer
    d.text((54, 1082), "MATCHWIRE", font=_font(FONT_BLACK, 22), fill=(220, 228, 238, 255))
    cb = d.textbbox((0, 0), "@matchwirenews", font=_font(FONT_BOLD, 22))
    d.text((W - 54 - (cb[2] - cb[0]), 1080), "@matchwirenews", font=_font(FONT_BOLD, 22), fill=(16, 185, 129, 255))

    img.convert("RGB").save(out_path, "PNG")
    return out_path


def send_goal_to_telegram(goal: dict, card_path: Path, bot_token: str, chat_id: str = "@matchwirenews") -> bool:
    """Send live Goal Alert graphic + caption to Telegram."""
    if not bot_token or not card_path.exists():
        return False
    h, a = goal["home"], goal["away"]
    lines = [
        f"🚨 <b>GOAL!  {goal['league']} ({goal.get('minute') or 'LIVE'})</b>",
        "",
        f"⚽ <b>{goal['scorer']}</b> ({goal['team']['short']})",
    ]
    if goal.get("assist"):
        lines.append(f"🎯 Assist: <b>{goal['assist']}</b>")
    lines.extend([
        "",
        f"📊 <b>{h['name']} {h['score']} - {a['score']} {a['name']}</b>",
        "",
        "📲 @matchwirenews",
    ])
    return send_telegram_photo(card_path, "\n".join(lines), bot_token, chat_id)


def send_halftime_to_telegram(match: dict, card_path: Path, bot_token: str, chat_id: str = "@matchwirenews") -> bool:
    """Send Half-Time Match Stats card + caption to Telegram."""
    if not bot_token or not card_path.exists():
        return False
    h, a = match["home"], match["away"]
    lines = [
        f"⏸️ <b>{match['league']} — HALF TIME</b>",
        "",
        f"<b>{h['name']} {h['score']} - {a['score']} {a['name']}</b>",
    ]
    if match.get("home_goals"):
        lines.append(f"🥅 {h['abbr']}: {', '.join(match['home_goals'][:4])}")
    if match.get("away_goals"):
        lines.append(f"🥅 {a['abbr']}: {', '.join(match['away_goals'][:4])}")
    if match.get("stats"):
        lines.extend(["", "📊 <b>Half-Time Stats:</b>"])
        for s in match["stats"][:3]:
            lines.append(f"• {s['label']}: <b>{s['home']}</b> vs <b>{s['away']}</b>")
    lines.extend(["", "📲 @matchwirenews"])
    return send_telegram_photo(card_path, "\n".join(lines), bot_token, chat_id)
