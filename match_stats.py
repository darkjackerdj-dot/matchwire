import io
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
    ("fifa.friendly", "INTERNATIONAL FRIENDLY", 3),
    ("fifa.worldq.uefa", "WORLD CUP QUALIFIERS", 3),
    ("fifa.worldq.conmebol", "WORLD CUP QUALIFIERS", 3),
    ("fifa.worldq.afc", "WORLD CUP QUALIFIERS", 3),
    ("fifa.worldq.caf", "WORLD CUP QUALIFIERS", 3),
    ("fifa.worldq.concacaf", "WORLD CUP QUALIFIERS", 2),
    ("fifa.worldq.ofc", "WORLD CUP QUALIFIERS", 2),
    ("uefa.euro", "UEFA EURO", 3),
    ("conmebol.america", "COPA AMERICA", 3),
    ("uefa.europa", "EUROPA LEAGUE", 3),
    ("uefa.nations", "NATIONS LEAGUE", 3),
    ("afc.cup", "ASIAN CUP", 2),
    ("concacaf.nations.league", "CONCACAF NATIONS", 2),
    ("concacaf.gold", "GOLD CUP", 2),
    ("fifa.cwc", "CLUB WORLD CUP", 3),
    ("eng.fa", "FA CUP", 3),
    ("afc.champions", "AFC CHAMPIONS LEAGUE", 3),
    ("ksa.1", "SAUDI PRO LEAGUE", 3),
    ("uefa.super_cup", "UEFA SUPER CUP", 3),
    ("conmebol.libertadores", "COPA LIBERTADORES", 2),
    ("conmebol.sudamericana", "COPA SUDAMERICANA", 2),
    ("concacaf.champions", "CONCACAF CHAMPIONS", 2),
    ("caf.champions", "CAF CHAMPIONS LEAGUE", 2),
    ("caf.confederation", "CAF CONFEDERATION CUP", 1),
    ("ksa.kings.cup", "KING'S CUP", 2),
    ("eng.league_cup", "CARABAO CUP", 2),
    ("esp.copa_del_rey", "COPA DEL REY", 2),
    ("ita.coppa_italia", "COPPA ITALIA", 2),
    ("ger.dfb_pokal", "DFB-POKAL", 2),
    ("fra.coupe_de_france", "COUPE DE FRANCE", 2),
    ("uefa.europa.conf", "CONFERENCE LEAGUE", 2),
    ("caf.nations", "AFCON", 2),
    ("usa.1", "MLS", 2),
    ("ned.1", "EREDIVISIE", 2),
    ("por.1", "PRIMEIRA LIGA", 2),
    ("bra.1", "BRASILEIRAO", 2),
    ("arg.1", "LIGA PROFESIONAL", 2),
    ("arg.copa", "COPA ARGENTINA", 1),
    ("eng.2", "CHAMPIONSHIP", 1),
    ("eng.trophy", "EFL TROPHY", 1),
    ("esp.2", "LALIGA 2", 1),
    ("tur.1", "SUPER LIG", 1),
    ("sco.1", "SCOTTISH PREMIERSHIP", 1),
    ("bel.1", "BELGIAN PRO LEAGUE", 1),
    ("mex.1", "LIGA MX", 1),
    ("jpn.1", "J1 LEAGUE", 1),
    ("aus.1", "A-LEAGUE", 1),
    ("chn.1", "CHINESE SUPER LEAGUE", 1),
)

MARQUEE_TEAMS = {
    "al nassr", "al-nassr", "al hilal", "al-hilal", "al ittihad", "al ahli",
    "inter miami", "inter miami cf",
    "real madrid", "barcelona", "manchester city", "man city", "arsenal",
    "liverpool", "chelsea", "manchester united", "man utd", "tottenham hotspur",
    "bayern munich", "paris saint-germain", "inter milan", "ac milan", "juventus",
    "atletico madrid", "borussia dortmund",
    "argentina", "brazil", "france", "portugal", "spain", "england",
    "germany", "netherlands", "italy", "croatia", "uruguay", "colombia",
    "morocco", "japan", "south korea",
}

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
    st_type_top = (comp.get("status") or {}).get("type") or {}
    st_desc_top = f"{st_type_top.get('description', '')} {st_type_top.get('shortDetail', '')} {st_type_top.get('name', '')}".lower()
    if any(w in st_desc_top for w in ("cancel", "postpon", "abandon", "suspend")):
        return None

    hdr_lg = (summary.get("header") or {}).get("league") or {}
    actual_slug = str(hdr_lg.get("slug") or league_slug).lower()
    actual_lg_name = str(hdr_lg.get("shortName") or hdr_lg.get("name") or league_name).upper()
    if league_slug == "all":
        league_slug = actual_slug
        league_name = actual_lg_name
    blocked_lg = ("women", "wsl", "nwsl", "u17", "u18", "u19", "u20", "u21", "u23", "youth", "ind.1", "indian super league")
    if any(b in actual_slug or b in league_name.lower() for b in blocked_lg):
        return None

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
        "standings_top4": (
            fetch_league_top4(
                league_slug,
                home_id=home_info["id"],
                away_id=away_info["id"],
                home_score=home_info["score"],
                away_score=away_info["score"],
            )
            if status_state == "post"
            else []
        ),
    }


def fetch_league_top4(
    league_slug: str,
    home_id: str | None = None,
    away_id: str | None = None,
    home_score: int = 0,
    away_score: int = 0,
) -> list[dict]:
    """Fetch league standings around the match teams with rank movement (+/- positions)."""
    if any(x in league_slug for x in ("champions", "europa", "cup", "fa", "pokal", "coppa", "coupe", "copa", "world", "euro", "afcon", "nations")):
        return []
    try:
        st = _get_json(f"https://site.api.espn.com/apis/v2/sports/soccer/{league_slug}/standings")
        entries = ((st.get("children") or [{}])[0].get("standings") or {}).get("entries", [])
        if not entries:
            return []

        rows: list[dict] = []
        for idx, e in enumerate(entries, start=1):
            t = e.get("team") or {}
            smap_disp = {s.get("name"): s.get("displayValue") for s in e.get("stats", [])}
            smap_val = {s.get("name"): s.get("value") for s in e.get("stats", []) if s.get("value") is not None}
            tid = str(t.get("id") or "")
            rank = int(smap_val.get("rank") or idx) or idx
            pts = int(smap_val.get("points") or 0)
            gd = int(smap_val.get("pointDifferential") or 0)
            gf = int(smap_val.get("pointsFor") or 0)
            rc = int(smap_val.get("rankChange") or 0)
            rows.append({
                "id": tid,
                "rank": rank,
                "name": t.get("shortDisplayName") or t.get("displayName") or "",
                "abbr": (t.get("abbreviation") or "")[:4],
                "played": str(smap_disp.get("gamesPlayed") or "0"),
                "points": str(pts),
                "pts_num": pts,
                "gd_num": gd,
                "gf_num": gf,
                "espn_rc": rc,
                "logo": ((t.get("logos") or [{}])[0].get("href")) or (espn_crest_url(tid) if tid else ""),
            })

        rows.sort(key=lambda r: r["rank"])

        # Compute pre-match rank -> post-match rank movement caused by this match
        pre_rank_map: dict[str, int] = {}
        hid = str(home_id or "")
        aid = str(away_id or "")
        if hid and aid:
            h_pts = 3 if home_score > away_score else (1 if home_score == away_score else 0)
            a_pts = 3 if away_score > home_score else (1 if home_score == away_score else 0)
            pre = []
            for r in rows:
                c = dict(r)
                if c["id"] == hid:
                    c["pts_num"] = max(0, c["pts_num"] - h_pts)
                    c["gd_num"] -= (home_score - away_score)
                    c["gf_num"] = max(0, c["gf_num"] - home_score)
                elif c["id"] == aid:
                    c["pts_num"] = max(0, c["pts_num"] - a_pts)
                    c["gd_num"] -= (away_score - home_score)
                    c["gf_num"] = max(0, c["gf_num"] - away_score)
                pre.append(c)
            pre_sorted = sorted(pre, key=lambda x: (-x["pts_num"], -x["gd_num"], -x["gf_num"]))
            pre_rank_map = {x["id"]: i for i, x in enumerate(pre_sorted, start=1)}

        for r in rows:
            r["is_match_team"] = bool(r["id"] and r["id"] in (hid, aid))
            if r["espn_rc"] != 0:
                r["move"] = r["espn_rc"]
            elif r["id"] in pre_rank_map:
                r["move"] = pre_rank_map[r["id"]] - r["rank"]
            else:
                r["move"] = 0

        # Select 4 informative rows showcasing the played teams & their exact table zone
        match_indices = [i for i, r in enumerate(rows) if r["is_match_team"]]
        if len(match_indices) == 2 and len(rows) > 4:
            lo, hi = min(match_indices), max(match_indices)
            if hi - lo <= 3:
                start = max(0, min(lo - (4 - (hi - lo + 1)) // 2, len(rows) - 4))
                selected = rows[start : start + 4]
            else:
                picks = {lo}
                picks.add(lo - 1 if lo > 0 else lo + 1)
                picks.add(hi)
                picks.add(hi + 1 if hi + 1 < len(rows) else hi - 1)
                selected = [rows[i] for i in sorted(picks)[:4]]
        elif len(match_indices) == 1 and len(rows) > 4:
            m_i = match_indices[0]
            start = max(0, min(m_i - 1, len(rows) - 4))
            selected = rows[start : start + 4]
        else:
            selected = rows[:4]

        return selected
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
            st_obj = (ev.get("status") or {}).get("type") or {}
            state = st_obj.get("state", "")
            if state != "post":
                continue
            desc = f"{st_obj.get('description', '')} {st_obj.get('name', '')}".lower()
            if any(w in desc for w in ("cancel", "postpon", "abandon")):
                continue
            raw_date = ev.get("date") or ""
            if raw_date:
                try:
                    dt = datetime.fromisoformat(raw_date.replace("Z", "+00:00"))
                    if (now - dt).total_seconds() / 3600.0 > max_age_hours:
                        continue
                except Exception:
                    pass
            ev_name_low = f"{ev.get('name', '')} {ev.get('shortName', '')}".lower()
            eff_prio = 4 if any(mt in ev_name_low for mt in MARQUEE_TEAMS) else prio
            out.append((eff_prio, raw_date, slug, league_name, eid))
        return out

    scan_list = list(BIG_LEAGUES) + [("all", "GLOBAL FOOTBALL", 1)]
    with ThreadPoolExecutor(max_workers=12) as pool:
        futs = [pool.submit(_scan, item) for item in scan_list]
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

    scan_list = list(BIG_LEAGUES) + [("all", "GLOBAL FOOTBALL", 1)]
    with ThreadPoolExecutor(max_workers=12) as pool:
        for fut in as_completed([pool.submit(_scan_live, item) for item in scan_list]):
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


def _motm_tagline(motm: dict) -> str:
    ks = motm.get("key_stats") or {}
    g = int(ks.get("goals") or 0)
    a = int(ks.get("assists") or 0)
    sv = int(ks.get("saves") or 0)
    pos = str(motm.get("pos") or "").upper()
    if sv >= 3 or pos == "G":
        return "Brick Wall"
    if g >= 2:
        return "Match Winner"
    if g >= 1 and a >= 1:
        return "Unstoppable"
    if g >= 1:
        return "Clinical Display"
    if a >= 1 or pos in ("AM", "CM", "LM", "RM", "LW", "RW"):
        return "Playmaker"
    return "Standout Star"


def _paste_tg_portrait(
    canvas: Image.Image,
    img_path: Path | None,
    cx: int,
    top_y: int,
    max_h: int,
    wide_w: int,
) -> Image.Image:
    if not img_path or not img_path.exists():
        return canvas
    try:
        mp = Image.open(img_path).convert("RGBA")
        corners = [mp.getpixel((0, 0))[3], mp.getpixel((mp.width - 1, 0))[3], mp.getpixel((0, mp.height - 1))[3]]
        is_cutout = any(a < 30 for a in corners)
        if is_cutout:
            th = max_h
            tw = max(90, min(wide_w, int(mp.width * (th / max(1, mp.height)))))
            th = int(mp.height * (tw / max(1, mp.width)))
            mp_r = mp.resize((tw, th), Image.Resampling.LANCZOS)
            canvas.alpha_composite(mp_r, (cx - tw // 2, top_y + max(0, max_h - th)))
        else:
            p_fit = ImageOps.fit(mp.convert("RGB"), (wide_w, max_h), method=Image.Resampling.LANCZOS, centering=(0.5, 0.08)).convert("RGBA")
            mask = Image.new("L", (wide_w, max_h), 255)
            md = ImageDraw.Draw(mask)
            edge_w = max(36, wide_w // 6)
            for edge in range(edge_w):
                val = int(255 * (edge / float(edge_w)))
                md.line((edge, 0, edge, max_h), fill=min(val, 255))
                md.line((wide_w - 1 - edge, 0, wide_w - 1 - edge, max_h), fill=min(val, 255))
            bot_h = max(28, max_h // 6)
            for dy in range(bot_h):
                yy = max_h - 1 - dy
                b_val = int(255 * (dy / float(bot_h)))
                for xx in range(wide_w):
                    cur = mask.getpixel((xx, yy))
                    if b_val < cur:
                        mask.putpixel((xx, yy), b_val)
            p_arr = p_fit.split()
            p_fit = Image.merge("RGBA", (p_arr[0], p_arr[1], p_arr[2], mask))
            canvas.alpha_composite(p_fit, (cx - wide_w // 2, top_y))
    except Exception:
        pass
    return canvas


def render_match_telegram_card(match: dict, out_path: Path = Path("matchwire_tg_match.png")) -> Path:
    """Render a 1152x1536 (3:4) Matchwire Full-Time Stats, Goals/Assists, MOTM Portrait & Table card."""
    W, H = 1152, 1536  # Exact 3:4 portrait broadcast poster
    img = Image.new("RGBA", (W, H), (8, 12, 19, 255))

    scrim = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ds = ImageDraw.Draw(scrim)
    ds.ellipse((140, -140, 1020, 460), fill=(16, 185, 129, 40))
    ds.ellipse((-120, 520, 540, 1140), fill=(37, 99, 235, 32))
    scrim = scrim.filter(ImageFilter.GaussianBlur(70))
    img = Image.alpha_composite(img, scrim)

    h_rows = match.get("home_goal_rows") or [{"scorer": g, "minute": "", "assist": ""} for g in match.get("home_goals", [])]
    a_rows = match.get("away_goal_rows") or [{"scorer": g, "minute": "", "assist": ""} for g in match.get("away_goals", [])]
    standings = (match.get("standings_top4") or [])[:4]
    motm = match.get("motm")
    underrated = match.get("underrated")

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

    # Top Masthead (y=0..68)
    d = ImageDraw.Draw(img)
    d.rectangle((0, 0, W, 5), fill=(16, 185, 129, 255))
    d.rectangle((48, 28, 62, 42), fill=(220, 38, 38, 255))
    d.text((76, 20), "MATCHWIRE", font=_font(FONT_BLACK, 25), fill=(246, 248, 251, 255))

    lg_txt = f"{match['league']}  •  FULL TIME"
    lb = d.textbbox((0, 0), lg_txt, font=_font(FONT_COND, 21))
    d.rounded_rectangle((W - 48 - (lb[2] - lb[0]) - 30, 17, W - 48, 54), radius=8, fill=(10, 16, 26, 225), outline=(16, 185, 129, 175), width=1)
    d.text((W - 48 - (lb[2] - lb[0]) - 15, 24), lg_txt, font=_font(FONT_COND, 21), fill=(16, 185, 129, 255))

    X0, X1 = 44, W - 44  # 44..1108, width 1064
    CX = W // 2  # 576

    # 1. Top Hero Portrait Stage + Scoreboard (y=70..412)
    d.rounded_rectangle((X0, 70, X1, 412), radius=20, fill=(12, 18, 29, 238), outline=(255, 255, 255, 42), width=1)
    d.rectangle((X0, 70, X1, 75), fill=(16, 185, 129, 255))

    for cp, cx_wm in ((h_crest, 185), (a_crest, W - 185)):
        if cp and cp.exists():
            try:
                wm = Image.open(cp).convert("RGBA").resize((148, 148), Image.Resampling.LANCZOS)
                r, g, b, al = wm.split()
                wm = Image.merge("RGBA", (r, g, b, al.point(lambda p: int(p * 0.14))))
                img.alpha_composite(wm, (cx_wm - 74, 80))
            except Exception:
                pass

    if motm_img_path and motm_img_path.exists():
        img = _paste_tg_portrait(img, motm_img_path, cx=CX, top_y=78, max_h=152, wide_w=300)
    if und_img_path and und_img_path.exists():
        img = _paste_circular_inset(img, und_img_path, cx=X1 - 76, cy=146, diameter=106)

    d = ImageDraw.Draw(img)
    d.line((X0 + 28, 226, X1 - 28, 226), fill=(255, 255, 255, 26), width=1)

    img = _paste_bright_crest(img, h_crest, 206, 294, 102)
    img = _paste_bright_crest(img, a_crest, W - 206, 294, 102)
    d = ImageDraw.Draw(img)

    score_txt = f"{match['home']['score']}  -  {match['away']['score']}"
    sf = _font(FONT_BLACK, 82)
    sb = d.textbbox((0, 0), score_txt, font=sf)
    d.text((CX - (sb[2] - sb[0]) // 2, 246), score_txt, font=sf, fill=(248, 250, 252, 255))

    nf = _font(FONT_BOLD, 25)
    for txt, cx in ((match["home"]["short"], 206), (match["away"]["short"], W - 206)):
        short_t = txt[:16]
        nb = d.textbbox((0, 0), short_t, font=nf)
        d.text((cx - (nb[2] - nb[0]) // 2, 360), short_t, font=nf, fill=(240, 245, 251, 255))

    if match.get("venue"):
        vf = _font(FONT_MED, 18)
        vtxt = str(match["venue"])[:34]
        vb = d.textbbox((0, 0), vtxt, font=vf)
        d.text((CX - (vb[2] - vb[0]) // 2, 366), vtxt, font=vf, fill=(142, 158, 178, 255))

    # 2. GOALS & ASSISTS Card (y=426..660)
    gy0, gy1 = 426, 660
    d.rounded_rectangle((X0, gy0, X1, gy1), radius=18, fill=(12, 18, 29, 238), outline=(255, 255, 255, 36), width=1)
    d.text((X0 + 30, gy0 + 14), "GOALS & ASSISTS", font=_font(FONT_COND, 20), fill=(16, 185, 129, 255))
    d.line((CX, gy0 + 46, CX, gy1 - 14), fill=(255, 255, 255, 24), width=1)

    sc_font = _font(FONT_BOLD, 20)
    as_font = _font(FONT_MED, 16)
    row_y = gy0 + 46
    for idx_row in range(4):
        if idx_row < len(h_rows):
            gr = h_rows[idx_row]
            main_txt = f"{gr['minute']} {gr['scorer']}".strip() if gr.get("minute") else gr["scorer"]
            d.text((X0 + 30, row_y), main_txt[:30], font=sc_font, fill=(240, 245, 251, 255))
            if gr.get("assist"):
                d.text((X0 + 30, row_y + 22), f"Asst: {gr['assist'][:28]}", font=as_font, fill=(56, 189, 248, 255))
        elif idx_row == 0 and not h_rows:
            d.text((X0 + 30, row_y + 8), "No goals", font=as_font, fill=(125, 140, 158, 255))

        if idx_row < len(a_rows):
            gr = a_rows[idx_row]
            main_txt = f"{gr['minute']} {gr['scorer']}".strip() if gr.get("minute") else gr["scorer"]
            d.text((CX + 26, row_y), main_txt[:30], font=sc_font, fill=(240, 245, 251, 255))
            if gr.get("assist"):
                d.text((CX + 26, row_y + 22), f"Asst: {gr['assist'][:28]}", font=as_font, fill=(56, 189, 248, 255))
        elif idx_row == 0 and not a_rows:
            d.text((CX + 26, row_y + 8), "No goals", font=as_font, fill=(125, 140, 158, 255))
        row_y += 46

    # 3. Electric-Blue MOTM Spotlight + Emerald UNDERRATED STAR (y=674..948)
    sp_y0, sp_y1 = 674, 948
    motm_x1 = 696
    d.rounded_rectangle((X0, sp_y0, motm_x1, sp_y1), radius=18, fill=(12, 19, 32, 242), outline=(59, 130, 246, 155), width=2)
    d.rectangle((X0, sp_y0, motm_x1, sp_y0 + 5), fill=(37, 99, 235, 255))

    if motm_img_path and motm_img_path.exists():
        img = _paste_tg_portrait(img, motm_img_path, cx=motm_x1 - 118, top_y=sp_y0 + 22, max_h=244, wide_w=220)
        d = ImageDraw.Draw(img)

    d.text((X0 + 26, sp_y0 + 18), "MAN OF THE MATCH", font=_font(FONT_COND, 19), fill=(96, 165, 250, 255))
    if motm:
        d.text((X0 + 26, sp_y0 + 42), _motm_tagline(motm), font=_font(FONT_BLACK, 32), fill=(248, 250, 252, 255))
        r_str = f"{motm['rating']:.1f}"
        d.rounded_rectangle((X0 + 26, sp_y0 + 88, X0 + 116, sp_y0 + 148), radius=10, fill=(37, 99, 235, 255))
        rb = d.textbbox((0, 0), r_str, font=_font(FONT_BLACK, 34))
        d.text((X0 + 26 + (90 - (rb[2] - rb[0])) // 2, sp_y0 + 99), r_str, font=_font(FONT_BLACK, 34), fill=(255, 255, 255, 255))

        d.text((X0 + 130, sp_y0 + 90), motm["name"][:19], font=_font(FONT_BLACK, 24), fill=(246, 248, 251, 255))
        d.text((X0 + 130, sp_y0 + 120), f"{motm['team_name']}  •  {motm.get('pos') or 'STAR'}", font=_font(FONT_SEMI, 17), fill=(168, 182, 200, 255))

        ks = motm.get("key_stats") or {}
        tab_rows = [
            ("GOALS / ASSISTS", f"{ks.get('goals', 0)}G / {ks.get('assists', 0)}A"),
            ("SHOTS (ON TARGET)", f"{ks.get('shots', 0)} ({ks.get('sot', 0)})"),
            ("SAVES" if ks.get("saves", 0) > 0 else "HIGHLIGHTS", f"{ks['saves']} Saves" if ks.get("saves", 0) > 0 else (motm.get("highlights") or "MVP")[:16]),
        ]
        ty = sp_y0 + 162
        tx_end = X0 + 382
        for k_lbl, v_lbl in tab_rows:
            d.line((X0 + 26, ty, tx_end, ty), fill=(255, 255, 255, 28), width=1)
            d.text((X0 + 26, ty + 8), k_lbl, font=_font(FONT_COND, 16), fill=(150, 166, 186, 255))
            vb = d.textbbox((0, 0), v_lbl, font=_font(FONT_BOLD, 17))
            d.text((tx_end - (vb[2] - vb[0]), ty + 7), v_lbl, font=_font(FONT_BOLD, 17), fill=(244, 248, 252, 255))
            ty += 36

    ux0 = motm_x1 + 16
    d.rounded_rectangle((ux0, sp_y0, X1, sp_y1), radius=18, fill=(12, 19, 30, 242), outline=(16, 185, 129, 145), width=1)
    d.rectangle((ux0, sp_y0, X1, sp_y0 + 5), fill=(16, 185, 129, 255))
    d.text((ux0 + 24, sp_y0 + 18), "UNDERRATED STAR", font=_font(FONT_COND, 19), fill=(16, 185, 129, 255))
    if underrated:
        ur_str = f"{underrated['rating']:.1f}"
        d.rounded_rectangle((ux0 + 24, sp_y0 + 54, ux0 + 114, sp_y0 + 116), radius=10, fill=(16, 185, 129, 255))
        urb = d.textbbox((0, 0), ur_str, font=_font(FONT_BLACK, 34))
        d.text((ux0 + 24 + (90 - (urb[2] - urb[0])) // 2, sp_y0 + 65), ur_str, font=_font(FONT_BLACK, 34), fill=(7, 11, 17, 255))
        if und_img_path and und_img_path.exists():
            img = _paste_circular_inset(img, und_img_path, cx=X1 - 66, cy=sp_y0 + 88, diameter=92, border_color=(16, 185, 129, 235))
            d = ImageDraw.Draw(img)

        d.text((ux0 + 24, sp_y0 + 144), underrated["name"][:20], font=_font(FONT_BLACK, 26), fill=(246, 248, 251, 255))
        d.text((ux0 + 24, sp_y0 + 180), f"{underrated['team_name']}  •  {underrated.get('pos') or 'KEY'}", font=_font(FONT_SEMI, 19), fill=(168, 182, 198, 255))
        d.line((ux0 + 24, sp_y0 + 216, X1 - 24, sp_y0 + 216), fill=(255, 255, 255, 24), width=1)
        d.text((ux0 + 24, sp_y0 + 230), (underrated.get("highlights") or "Unsung Hero")[:28], font=_font(FONT_BOLD, 20), fill=(16, 185, 129, 255))

    # 4. Full-Width MATCH STATS Card (y=962..1234)
    st_y0, st_y1 = 962, 1234
    d.rounded_rectangle((X0, st_y0, X1, st_y1), radius=18, fill=(12, 18, 29, 238), outline=(255, 255, 255, 36), width=1)
    d.text((X0 + 30, st_y0 + 14), "MATCH STATS", font=_font(FONT_COND, 20), fill=(16, 185, 129, 255))

    sy = st_y0 + 46
    val_f = _font(FONT_BLACK, 21)
    lbl_f = _font(FONT_SEMI, 19)
    for row in match.get("stats", [])[:5]:
        hv, av, lbl = row["home"], row["away"], row["label"]
        hn, an = row["h_num"], row["a_num"]
        tot = (hn + an) if (hn + an) > 0 else 1.0
        h_ratio = hn / tot

        d.text((X0 + 30, sy), hv, font=val_f, fill=(246, 248, 251, 255))
        lb = d.textbbox((0, 0), lbl, font=lbl_f)
        d.text((CX - (lb[2] - lb[0]) // 2, sy + 1), lbl, font=lbl_f, fill=(175, 190, 206, 255))
        ab = d.textbbox((0, 0), av, font=val_f)
        d.text((X1 - 30 - (ab[2] - ab[0]), sy), av, font=val_f, fill=(246, 248, 251, 255))

        bar_y = sy + 26
        bx0, bx1 = X0 + 30, X1 - 30
        bar_w = bx1 - bx0
        split_x = bx0 + max(18, min(bar_w - 18, int(bar_w * h_ratio)))
        d.rounded_rectangle((bx0, bar_y, bx1, bar_y + 10), radius=5, fill=(56, 189, 248, 215))
        d.rounded_rectangle((bx0, bar_y, split_x, bar_y + 10), radius=5, fill=(16, 185, 129, 250))
        sy += 44

    # 5. Bottom Strip (y=1248..1468): TOP PLAYER RATINGS (+ Optional TOP 4 STANDINGS side-by-side)
    bt_y0, bt_y1 = 1248, 1468
    top_players = match.get("top_ratings", [])[:4]
    if standings:
        tp_x1 = 588
        d.rounded_rectangle((X0, bt_y0, tp_x1, bt_y1), radius=16, fill=(12, 18, 29, 238), outline=(255, 255, 255, 34), width=1)
        d.text((X0 + 24, bt_y0 + 14), "TOP PLAYER RATINGS", font=_font(FONT_COND, 18), fill=(168, 182, 198, 255))
        col_w = (tp_x1 - X0 - 58) // 2
        for i, tp in enumerate(top_players):
            px0 = X0 + 22 + (i % 2) * (col_w + 12)
            py0 = bt_y0 + 48 + (i // 2) * 80
            d.rounded_rectangle((px0, py0, px0 + col_w, py0 + 70), radius=10, fill=(18, 26, 40, 230), outline=(255, 255, 255, 24), width=1)
            r_txt = f"{tp['rating']:.1f}"
            r_fill = (37, 99, 235, 255) if i == 0 else _rating_color(tp["rating"])
            r_col = (255, 255, 255, 255) if i == 0 else (7, 11, 17, 255)
            d.rounded_rectangle((px0 + 10, py0 + 16, px0 + 68, py0 + 52), radius=7, fill=r_fill)
            d.text((px0 + 19, py0 + 21), r_txt, font=_font(FONT_BLACK, 20), fill=r_col)
            sn = tp["name"].split()[-1][:12]
            d.text((px0 + 80, py0 + 12), sn, font=_font(FONT_BOLD, 20), fill=(240, 245, 250, 255))
            hl_short = str(tp.get("highlights") or tp.get("pos", "")).replace("Clean Sheet", "CS")
            d.text((px0 + 80, py0 + 38), f"{tp['team_abbr']} • {hl_short}"[:20], font=_font(FONT_MED, 14), fill=(148, 164, 184, 255))

        tb_x0 = tp_x1 + 16
        d.rounded_rectangle((tb_x0, bt_y0, X1, bt_y1), radius=16, fill=(12, 18, 29, 238), outline=(255, 255, 255, 34), width=1)
        d.text((tb_x0 + 22, bt_y0 + 14), f"{match['league']}  •  TABLE IMPACT", font=_font(FONT_COND, 18), fill=(16, 185, 129, 255))
        d.text((X1 - 122, bt_y0 + 14), "P", font=_font(FONT_COND, 17), fill=(140, 156, 175, 255))
        d.text((X1 - 66, bt_y0 + 14), "PTS", font=_font(FONT_COND, 17), fill=(140, 156, 175, 255))

        ry = bt_y0 + 48
        for idx_s, srow in enumerate(standings):
            prev_rank = standings[idx_s - 1]["rank"] if idx_s > 0 else srow["rank"]
            has_gap = idx_s > 0 and (srow["rank"] - prev_rank > 1)
            if idx_s > 0:
                line_col = (56, 189, 248, 85) if has_gap else (255, 255, 255, 18)
                d.line((tb_x0 + 18, ry - 4, X1 - 18, ry - 4), fill=line_col, width=2 if has_gap else 1)

            is_mt = bool(srow.get("is_match_team"))
            if is_mt:
                d.rounded_rectangle((tb_x0 + 12, ry - 1, X1 - 12, ry + 35), radius=8, fill=(22, 42, 66, 235), outline=(59, 130, 246, 125), width=1)

            rk_col = (16, 185, 129, 255) if (is_mt and srow.get("move", 0) > 0) else ((248, 113, 113, 255) if (is_mt and srow.get("move", 0) < 0) else ((246, 248, 251, 255) if is_mt else (175, 190, 208, 255)))
            d.text((tb_x0 + 22, ry + 6), str(srow["rank"]), font=_font(FONT_BLACK, 19), fill=rk_col)

            tc = download_crest(srow.get("logo") or "", Path(f"matchwire_tbl_crest_{idx_s}.png"))
            if tc and tc.exists():
                img = _paste_bright_crest(img, tc, tb_x0 + 68, ry + 16, 24)
                d = ImageDraw.Draw(img)
            d.text((tb_x0 + 92, ry + 6), srow["name"][:14], font=_font(FONT_BLACK if is_mt else FONT_BOLD, 18), fill=(250, 252, 255, 255) if is_mt else (218, 226, 238, 255))

            mv = int(srow.get("move") or 0)
            mx = X1 - 180
            my = ry + 16
            if mv > 0:
                d.polygon([(mx, my + 4), (mx + 10, my + 4), (mx + 5, my - 5)], fill=(16, 185, 129, 255))
                d.text((mx + 13, ry + 7), f"+{mv}", font=_font(FONT_BLACK, 15), fill=(16, 185, 129, 255))
            elif mv < 0:
                d.polygon([(mx, my - 4), (mx + 10, my - 4), (mx + 5, my + 5)], fill=(239, 68, 68, 255))
                d.text((mx + 13, ry + 7), f"{mv}", font=_font(FONT_BLACK, 15), fill=(239, 68, 68, 255))
            elif is_mt:
                d.rectangle((mx + 2, my - 1, mx + 12, my + 2), fill=(148, 163, 184, 220))

            d.text((X1 - 124, ry + 6), str(srow["played"]), font=_font(FONT_MED, 18), fill=(180, 194, 210, 255))
            d.text((X1 - 66, ry + 6), str(srow["points"]), font=_font(FONT_BLACK, 19), fill=(246, 248, 251, 255))
            ry += 41
    else:
        d.rounded_rectangle((X0, bt_y0, X1, bt_y1), radius=16, fill=(12, 18, 29, 238), outline=(255, 255, 255, 34), width=1)
        d.text((X0 + 28, bt_y0 + 18), "TOP PLAYER RATINGS", font=_font(FONT_COND, 20), fill=(168, 182, 198, 255))
        col_w = (X1 - X0 - 92) // 4
        for i, tp in enumerate(top_players):
            px0 = X0 + 28 + i * (col_w + 12)
            py0 = bt_y0 + 56
            d.rounded_rectangle((px0, py0, px0 + col_w, bt_y1 - 22), radius=12, fill=(18, 26, 40, 230), outline=(255, 255, 255, 26), width=1)
            r_txt = f"{tp['rating']:.1f}"
            r_fill = (37, 99, 235, 255) if i == 0 else _rating_color(tp["rating"])
            r_col = (255, 255, 255, 255) if i == 0 else (7, 11, 17, 255)
            d.rounded_rectangle((px0 + 14, py0 + 16, px0 + 82, py0 + 54), radius=8, fill=r_fill)
            d.text((px0 + 26, py0 + 21), r_txt, font=_font(FONT_BLACK, 23), fill=r_col)
            d.text((px0 + 96, py0 + 23), tp["team_abbr"], font=_font(FONT_COND, 20), fill=(168, 182, 198, 255))
            d.text((px0 + 14, py0 + 70), tp["name"].split()[-1][:14], font=_font(FONT_BOLD, 23), fill=(240, 245, 250, 255))
            hl_short = str(tp.get("highlights") or tp.get("pos", "")).replace("Clean Sheet", "CS")
            d.text((px0 + 14, py0 + 104), hl_short[:20], font=_font(FONT_MED, 17), fill=(148, 164, 184, 255))

    # Footer (y=1488)
    d.text((48, 1488), "MATCHWIRE", font=_font(FONT_BLACK, 22), fill=(220, 228, 238, 255))
    cb = d.textbbox((0, 0), "@matchwirenews", font=_font(FONT_BOLD, 22))
    d.text((W - 48 - (cb[2] - cb[0]), 1486), "@matchwirenews", font=_font(FONT_BOLD, 22), fill=(16, 185, 129, 255))

    img.convert("RGB").save(out_path, "PNG")
    return out_path


def _prepare_telegram_photo_payload(card_path: Path) -> tuple[bytes, str, str]:
    """Compress heavy PNG cards into crisp JPEG in-memory so Telegram uploads finish in <1s without timeouts."""
    raw = card_path.read_bytes()
    if card_path.suffix.lower() in (".jpg", ".jpeg") or len(raw) <= 450 * 1024:
        ctype = "image/jpeg" if card_path.suffix.lower() in (".jpg", ".jpeg") else "image/png"
        return raw, card_path.name, ctype
    try:
        with Image.open(io.BytesIO(raw)) as im:
            buf = io.BytesIO()
            im.convert("RGB").save(buf, format="JPEG", quality=92, optimize=True)
            return buf.getvalue(), card_path.with_suffix(".jpg").name, "image/jpeg"
    except Exception:
        return raw, card_path.name, "image/png"


def _send_telegram_text_fallback(caption: str, bot_token: str, chat_id: str) -> bool:
    payload = json.dumps({
        "chat_id": str(chat_id),
        "text": caption,
        "parse_mode": "HTML",
        "disable_web_page_preview": False,
    }).encode("utf-8")
    req = urllib.request.Request(
        f"https://api.telegram.org/bot{bot_token}/sendMessage",
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    for attempt in range(2):
        try:
            with urllib.request.urlopen(req, timeout=25) as resp:
                res = json.loads(resp.read().decode("utf-8"))
            return bool(res.get("ok"))
        except Exception as exc:
            if attempt == 0:
                time.sleep(1.5)
                continue
            print(f"⚠️ Telegram text fallback failed ({chat_id}): {exc}")
    return False


def send_telegram_photo(
    card_path: Path,
    caption: str,
    bot_token: str,
    chat_id: str = "@matchwirenews",
    return_file_id: bool = False,
    photo_file_id: str | None = None,
    allow_text_fallback: bool = True,
):
    """Send a compressed graphic card + HTML caption to Telegram with retries, optional file_id reuse & text fallback."""
    if not bot_token:
        return (False, None) if return_file_id else False

    if photo_file_id:
        payload = json.dumps({
            "chat_id": str(chat_id),
            "photo": photo_file_id,
            "caption": caption[:1020],
            "parse_mode": "HTML",
        }).encode("utf-8")
        req = urllib.request.Request(
            f"https://api.telegram.org/bot{bot_token}/sendPhoto",
            data=payload,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        for attempt in range(3):
            try:
                with urllib.request.urlopen(req, timeout=25) as resp:
                    res = json.loads(resp.read().decode("utf-8"))
                if res.get("ok"):
                    return (True, photo_file_id) if return_file_id else True
            except urllib.error.HTTPError as exc:
                if exc.code == 403:
                    return (False, None) if return_file_id else False
                if exc.code == 429 and attempt < 2:
                    time.sleep(3)
                    continue
                if attempt < 2:
                    time.sleep(1.5 * (attempt + 1))
                    continue
            except Exception:
                if attempt < 2:
                    time.sleep(1.5 * (attempt + 1))
                    continue
        ok_fb = _send_telegram_text_fallback(caption, bot_token, str(chat_id)) if allow_text_fallback else False
        return (ok_fb, None) if return_file_id else ok_fb

    if not card_path.exists():
        ok_fb = _send_telegram_text_fallback(caption, bot_token, str(chat_id)) if allow_text_fallback else False
        return (ok_fb, None) if return_file_id else ok_fb

    boundary = "----MatchwireBoundary7MA4YWxkTrZu0gW"
    photo_bytes, fname, ctype = _prepare_telegram_photo_payload(card_path)
    parts = [
        f"--{boundary}\r\nContent-Disposition: form-data; name=\"chat_id\"\r\n\r\n{chat_id}\r\n".encode(),
        f"--{boundary}\r\nContent-Disposition: form-data; name=\"parse_mode\"\r\n\r\nHTML\r\n".encode(),
        f"--{boundary}\r\nContent-Disposition: form-data; name=\"caption\"\r\n\r\n{caption[:1020]}\r\n".encode(),
        f"--{boundary}\r\nContent-Disposition: form-data; name=\"photo\"; filename=\"{fname}\"\r\nContent-Type: {ctype}\r\n\r\n".encode() + photo_bytes + b"\r\n",
        f"--{boundary}--\r\n".encode(),
    ]
    body = b"".join(parts)

    req = urllib.request.Request(
        f"https://api.telegram.org/bot{bot_token}/sendPhoto",
        data=body,
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
        method="POST",
    )
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=45) as resp:
                res = json.loads(resp.read().decode("utf-8"))
            if res.get("ok"):
                photos = (res.get("result") or {}).get("photo") or []
                fid = photos[-1].get("file_id") if photos else None
                return (True, fid) if return_file_id else True
            return (False, None) if return_file_id else False
        except urllib.error.HTTPError as exc:
            if exc.code == 403:
                return (False, None) if return_file_id else False
            if exc.code == 429 and attempt < 2:
                time.sleep(3)
                continue
            print(f"⚠️ Telegram photo send failed ({chat_id}): {exc}")
            if attempt == 2:
                break
            time.sleep(1.5 * (attempt + 1))
        except Exception as exc:
            if attempt < 2:
                time.sleep(1.5 * (attempt + 1))
                continue
            print(f"⚠️ Telegram photo send failed ({chat_id}): {exc}")
    ok_fb = _send_telegram_text_fallback(caption, bot_token, str(chat_id)) if allow_text_fallback else False
    return (ok_fb, None) if return_file_id else ok_fb


def send_telegram_photo_broadcast(
    card_path: Path,
    caption: str,
    bot_token: str,
    channel_id: str,
    subscriber_ids: list | tuple,
) -> bool:
    """Send card to channel first, capture Telegram file_id, and deliver cleanly to subscribers without re-uploading."""
    ok_ch, file_id = send_telegram_photo(card_path, caption, bot_token, channel_id, return_file_id=True)
    for sub_id in subscriber_ids:
        send_telegram_photo(card_path, caption, bot_token, str(sub_id), photo_file_id=file_id)
    return bool(ok_ch)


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

    table_teams = [s for s in (match.get("standings_top4") or []) if s.get("is_match_team")]
    if table_teams:
        imp_parts = []
        for s in table_teams:
            mv = int(s.get("move") or 0)
            arrow = f"▲+{mv}" if mv > 0 else (f"▼{mv}" if mv < 0 else "=")
            imp_parts.append(f"{s['name']} #{s['rank']} ({arrow}, {s['points']} pts)")
        lines.append(f"📈 <b>Table Impact:</b> {'  •  '.join(imp_parts)}")

    if youtube_url:
        lines.append("")
        lines.append(f"🎬 <a href=\"{youtube_url}\">Watch Match Recap Short on YouTube</a>")

    lines.append("")
    lines.append("📲 @matchwirenews")
    return send_telegram_photo(card_path, "\n".join(lines), bot_token, chat_id)


def render_goal_telegram_card(goal: dict, out_path: Path = Path("matchwire_tg_goal.png")) -> Path:
    """Render a crisp 1152x1536 (3:4) Matchwire GOAL Alert graphic PNG for Telegram."""
    W, H = 1152, 1536
    img = Image.new("RGBA", (W, H), (8, 12, 19, 255))

    glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)
    gd.ellipse((140, -140, 1012, 660), fill=(16, 185, 129, 55))
    gd.ellipse((-80, 680, 520, 1340), fill=(245, 158, 11, 35))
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

    # Hero Goal Spotlight Box (y=116..920)
    d.rounded_rectangle((46, 116, W - 46, 920), radius=24, fill=(13, 20, 32, 238), outline=(16, 185, 129, 165), width=2)
    d.rectangle((46, 116, W - 46, 124), fill=(16, 185, 129, 255))

    # Giant GOAL! + Minute Pill
    d.text((88, 172), "GOAL!", font=_font(FONT_BLACK, 108), fill=(16, 185, 129, 255))
    m_txt = goal.get("minute") or "LIVE"
    mf = _font(FONT_BLACK, 52)
    mb = d.textbbox((0, 0), m_txt, font=mf)
    mw = max(136, mb[2] - mb[0] + 52)
    d.rounded_rectangle((W - 88 - mw, 182, W - 88, 274), radius=16, fill=(245, 158, 11, 255))
    d.text((W - 88 - mw + (mw - (mb[2] - mb[0])) // 2, 198), m_txt, font=mf, fill=(7, 11, 17, 255))

    d.line((88, 340, W - 88, 340), fill=(255, 255, 255, 28), width=1)

    # Scoring Club Crest centered high + Big Bold Scorer Name + Assist
    team = goal["team"]
    crest_path = download_crest(team.get("logo") or espn_crest_url(team["id"]), Path(f"matchwire_goal_team_{team['id']}.png"))
    if crest_path and crest_path.exists():
        img = _paste_bright_crest(img, crest_path, W // 2, 488, 192)
        d = ImageDraw.Draw(img)

    sf_sc = _font(FONT_BLACK, 64)
    sc_txt = goal["scorer"][:24]
    sb_sc = d.textbbox((0, 0), sc_txt, font=sf_sc)
    d.text((W // 2 - (sb_sc[2] - sb_sc[0]) // 2, 650), sc_txt, font=sf_sc, fill=(246, 248, 251, 255))

    sub_line = f"{team.get('short') or team['name']}"
    if goal.get("assist"):
        sub_line += f"  •  Assist: {goal['assist']}"
    sf_sub = _font(FONT_SEMI, 32)
    sb_sub = d.textbbox((0, 0), sub_line[:48], font=sf_sub)
    d.text((W // 2 - (sb_sub[2] - sb_sub[0]) // 2, 750), sub_line[:48], font=sf_sub, fill=(56, 189, 248, 255))

    # Live Scoreboard Card underneath (y=960..1410)
    h = goal["home"]
    a = goal["away"]
    d.rounded_rectangle((46, 960, W - 46, 1410), radius=22, fill=(13, 20, 32, 235), outline=(255, 255, 255, 36), width=1)
    hc_p = download_crest(h.get("logo") or espn_crest_url(h["id"]), Path(f"matchwire_goal_h_{h['id']}.png"))
    ac_p = download_crest(a.get("logo") or espn_crest_url(a["id"]), Path(f"matchwire_goal_a_{a['id']}.png"))
    img = _paste_bright_crest(img, hc_p, 230, 1140, 148)
    img = _paste_bright_crest(img, ac_p, W - 230, 1140, 148)

    d = ImageDraw.Draw(img)
    sc_txt = f"{h['score']}  -  {a['score']}"
    sc_f = _font(FONT_BLACK, 108)
    sb = d.textbbox((0, 0), sc_txt, font=sc_f)
    d.text((W // 2 - (sb[2] - sb[0]) // 2, 1076), sc_txt, font=sc_f, fill=(248, 250, 252, 255))

    tf = _font(FONT_BOLD, 34)
    for nm, cx in ((h["short"], 230), (a["short"], W - 230)):
        nb = d.textbbox((0, 0), nm[:15], font=tf)
        d.text((cx - (nb[2] - nb[0]) // 2, 1280), nm[:15], font=tf, fill=(228, 236, 245, 255))

    # Footer
    d.text((54, 1474), "MATCHWIRE", font=_font(FONT_BLACK, 24), fill=(220, 228, 238, 255))
    cb = d.textbbox((0, 0), "@matchwirenews", font=_font(FONT_BOLD, 24))
    d.text((W - 54 - (cb[2] - cb[0]), 1472), "@matchwirenews", font=_font(FONT_BOLD, 24), fill=(16, 185, 129, 255))

    img.convert("RGB").save(out_path, "PNG")
    return out_path


def render_halftime_telegram_card(match: dict, out_path: Path = Path("matchwire_tg_ht.png")) -> Path:
    """Render a crisp 1152x1536 (3:4) Matchwire HALF TIME Stats Graphic PNG for Telegram."""
    W, H = 1152, 1536
    img = Image.new("RGBA", (W, H), (8, 12, 19, 255))

    glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)
    gd.ellipse((140, -140, 1012, 620), fill=(245, 158, 11, 45))
    gd.ellipse((160, 760, 990, 1536), fill=(16, 185, 129, 32))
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

    # Scoreboard Card (y=110..560)
    h = match["home"]
    a = match["away"]
    d.rounded_rectangle((46, 110, W - 46, 560), radius=22, fill=(13, 20, 32, 235), outline=(255, 255, 255, 36), width=1)
    hc_p = download_crest(h.get("logo") or espn_crest_url(h["id"]), Path(f"matchwire_ht_h_{h['id']}.png"))
    ac_p = download_crest(a.get("logo") or espn_crest_url(a["id"]), Path(f"matchwire_ht_a_{a['id']}.png"))
    img = _paste_bright_crest(img, hc_p, 235, 260, 148)
    img = _paste_bright_crest(img, ac_p, W - 235, 260, 148)

    d = ImageDraw.Draw(img)
    sc_txt = f"{h['score']}  -  {a['score']}"
    sc_f = _font(FONT_BLACK, 108)
    sb = d.textbbox((0, 0), sc_txt, font=sc_f)
    d.text((W // 2 - (sb[2] - sb[0]) // 2, 198), sc_txt, font=sc_f, fill=(248, 250, 252, 255))

    tf = _font(FONT_BOLD, 34)
    for nm, cx in ((h["short"], 235), (a["short"], W - 235)):
        nb = d.textbbox((0, 0), nm[:15], font=tf)
        d.text((cx - (nb[2] - nb[0]) // 2, 376), nm[:15], font=tf, fill=(244, 247, 251, 255))

    d.line((82, 444, W - 82, 444), fill=(255, 255, 255, 26), width=1)
    gf = _font(FONT_MED, 22)
    def _short_goals_line(rows, fallback_list):
        if rows:
            parts = [f"{r.get('minute', '')} {str(r.get('scorer', '')).split()[-1]}".strip() for r in rows[:3]]
            txt = ", ".join(p for p in parts if p)
            if len(txt) > 42 and "," in txt:
                txt = txt[:42].rsplit(",", 1)[0]
            return txt
        if fallback_list:
            parts = [str(g).split(" (Asst:")[0] for g in fallback_list[:2]]
            return ", ".join(parts)
        return "No goals"
    hg_txt = _short_goals_line(match.get("home_goal_rows"), match.get("home_goals"))
    ag_txt = _short_goals_line(match.get("away_goal_rows"), match.get("away_goals"))
    d.text((82, 476), hg_txt[:42], font=gf, fill=(195, 210, 225, 255))
    ab = d.textbbox((0, 0), ag_txt[:42], font=gf)
    d.text((W - 82 - (ab[2] - ab[0]), 476), ag_txt[:42], font=gf, fill=(195, 210, 225, 255))

    # Half-Time Stats Bars (y=590..1410)
    d.rounded_rectangle((46, 590, W - 46, 1410), radius=20, fill=(13, 20, 32, 232), outline=(255, 255, 255, 34), width=1)
    d.text((84, 628), "HALF TIME STATS", font=_font(FONT_COND, 24), fill=(245, 158, 11, 255))

    sy = 706
    sf_num = _font(FONT_BLACK, 32)
    sf_lbl = _font(FONT_SEMI, 26)
    for row in (match.get("stats") or [])[:5]:
        d.text((84, sy), str(row["home"]), font=sf_num, fill=(244, 247, 251, 255))
        ab = d.textbbox((0, 0), str(row["away"]), font=sf_num)
        d.text((W - 84 - (ab[2] - ab[0]), sy), str(row["away"]), font=sf_num, fill=(244, 247, 251, 255))
        lb = d.textbbox((0, 0), row["label"], font=sf_lbl)
        d.text((W // 2 - (lb[2] - lb[0]) // 2, sy + 2), row["label"], font=sf_lbl, fill=(182, 196, 212, 255))

        bx0, bx1, by = 84, W - 84, sy + 52
        bw = bx1 - bx0
        tot = max(row["h_num"] + row["a_num"], 1.0)
        hw = int(bw * (row["h_num"] / tot))
        hw = max(20, min(bw - 20, hw))
        d.rounded_rectangle((bx0, by, bx1, by + 16), radius=8, fill=(24, 34, 48, 255))
        d.rounded_rectangle((bx0, by, bx0 + hw - 3, by + 16), radius=8, fill=(16, 185, 129, 255))
        d.rounded_rectangle((bx0 + hw + 3, by, bx1, by + 16), radius=8, fill=(56, 189, 248, 255))
        sy += 136

    # Footer
    d.text((54, 1474), "MATCHWIRE", font=_font(FONT_BLACK, 24), fill=(220, 228, 238, 255))
    cb = d.textbbox((0, 0), "@matchwirenews", font=_font(FONT_BOLD, 24))
    d.text((W - 54 - (cb[2] - cb[0]), 1472), "@matchwirenews", font=_font(FONT_BOLD, 24), fill=(16, 185, 129, 255))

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


def send_halftime_to_telegram(
    match: dict,
    card_path: Path,
    bot_token: str,
    chat_id: str = "@matchwirenews",
    youtube_url: str | None = None,
) -> bool:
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
    if youtube_url:
        lines.extend(["", f"🎬 <a href=\"{youtube_url}\">Watch Half-Time Stats Short on YouTube</a>"])
    lines.extend(["", "📲 @matchwirenews"])
    return send_telegram_photo(card_path, "\n".join(lines), bot_token, chat_id)


def _is_standings_league(league_slug: str) -> bool:
    cup_tokens = (
        "champions", "europa", "cup", "fa", "pokal", "coppa", "coupe",
        "copa", "world", "euro", "afcon", "nations", "friendly", "trophy",
    )
    return not any(tok in league_slug for tok in cup_tokens)


def fetch_completed_matchday_tables(max_age_hours: float = 24.0) -> list[dict]:
    """Return full league standings ONLY for leagues where ALL fixtures on a matchday date have finished."""
    now = datetime.now(timezone.utc)
    ready: list[dict] = []

    def _check_league(item):
        slug, league_name, prio = item
        if not _is_standings_league(slug):
            return None
        events = _collect_league_events(slug, include_yesterday=True)
        if not events:
            return None

        by_day: dict[str, dict] = {}
        seen_eids: set[str] = set()
        for ev in events:
            eid = str(ev.get("id") or "")
            if not eid or eid in seen_eids:
                continue
            seen_eids.add(eid)
            raw_date = ev.get("date") or ""
            try:
                dt = datetime.fromisoformat(raw_date.replace("Z", "+00:00"))
            except Exception:
                continue
            day_key = dt.strftime("%Y-%m-%d")
            bucket = by_day.setdefault(day_key, {"finished": [], "pending": 0, "latest_dt": dt})
            if dt > bucket["latest_dt"]:
                bucket["latest_dt"] = dt

            st_obj = (ev.get("status") or {}).get("type") or {}
            state = st_obj.get("state", "")
            desc = f"{st_obj.get('description', '')} {st_obj.get('name', '')}".lower()
            if any(w in desc for w in ("cancel", "postpon", "abandon")):
                continue
            if state == "post":
                comp = (ev.get("competitions") or [{}])[0]
                comps = comp.get("competitors") or []
                h = next((c for c in comps if c.get("homeAway") == "home"), comps[0] if comps else {})
                a = next((c for c in comps if c.get("homeAway") == "away"), comps[1] if len(comps) > 1 else {})
                hn = ((h.get("team") or {}).get("shortDisplayName") or "HOM")[:12]
                an = ((a.get("team") or {}).get("shortDisplayName") or "AWY")[:12]
                bucket["finished"].append(f"{hn} {h.get('score', 0)}-{a.get('score', 0)} {an}")
            elif state in ("pre", "in"):
                bucket["pending"] += 1

        # Pick newest day where >=1 match finished, ALL scheduled/live matches that day are done, within 24h
        for day_key in sorted(by_day.keys(), reverse=True):
            b = by_day[day_key]
            age_h = (now - b["latest_dt"]).total_seconds() / 3600.0
            if b["finished"] and b["pending"] == 0 and 0 <= age_h <= max_age_hours:
                try:
                    st = _get_json(f"https://site.api.espn.com/apis/v2/sports/soccer/{slug}/standings")
                    entries = ((st.get("children") or [{}])[0].get("standings") or {}).get("entries", [])
                except Exception:
                    return None
                if not entries:
                    return None
                table = []
                for idx, e in enumerate(entries[:20], start=1):
                    t = e.get("team") or {}
                    sd = {s.get("name"): s.get("displayValue") for s in e.get("stats", [])}
                    sv = {s.get("name"): s.get("value") for s in e.get("stats", []) if s.get("value") is not None}
                    tid = str(t.get("id") or "")
                    table.append({
                        "rank": int(sv.get("rank") or idx) or idx,
                        "id": tid,
                        "name": t.get("shortDisplayName") or t.get("displayName") or "",
                        "abbr": (t.get("abbreviation") or "")[:4],
                        "played": str(sd.get("gamesPlayed") or "0"),
                        "wins": str(sd.get("wins") or "0"),
                        "draws": str(sd.get("ties") or "0"),
                        "losses": str(sd.get("losses") or "0"),
                        "gd": str(sd.get("pointDifferential") or "0"),
                        "points": str(int(sv.get("points") or 0)),
                        "logo": ((t.get("logos") or [{}])[0].get("href")) or (espn_crest_url(tid) if tid else ""),
                    })
                table.sort(key=lambda r: r["rank"])
                return {
                    "uid": f"daytbl:{slug}:{day_key}",
                    "league_slug": slug,
                    "league": league_name,
                    "date_label": day_key,
                    "match_count": len(b["finished"]),
                    "matches_summary": b["finished"][:8],
                    "table": table,
                    "priority": prio,
                }
        return None

    with ThreadPoolExecutor(max_workers=10) as pool:
        for fut in as_completed([pool.submit(_check_league, item) for item in BIG_LEAGUES]):
            try:
                res = fut.result()
                if res:
                    ready.append(res)
            except Exception:
                pass

    ready.sort(key=lambda x: (x["priority"], x["date_label"], x["match_count"]), reverse=True)
    return ready


def render_full_standings_telegram_card(table_pkg: dict, out_path: Path = Path("matchwire_tg_table.png")) -> Path:
    """Render a full 1152x1536 (3:4) League Points Table card at the end of a matchday."""
    W, H = 1152, 1536
    img = Image.new("RGBA", (W, H), (8, 12, 19, 255))

    glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)
    gd.ellipse((140, -140, 1012, 560), fill=(16, 185, 129, 42))
    gd.ellipse((140, 960, 1012, 1580), fill=(37, 99, 235, 32))
    glow = glow.filter(ImageFilter.GaussianBlur(70))
    img = Image.alpha_composite(img, glow)
    d = ImageDraw.Draw(img)

    d.rectangle((0, 0, W, 6), fill=(16, 185, 129, 255))
    d.rectangle((54, 38, 68, 52), fill=(220, 38, 38, 255))
    d.text((84, 30), "MATCHWIRE", font=_font(FONT_BLACK, 26), fill=(246, 248, 251, 255))

    lg_txt = f"{table_pkg['league']}  •  FULL STANDINGS"
    lf = _font(FONT_COND, 21)
    lb = d.textbbox((0, 0), lg_txt, font=lf)
    lw = lb[2] - lb[0]
    d.rounded_rectangle((W - 54 - lw - 32, 26, W - 54, 66), radius=8, fill=(14, 21, 33, 235), outline=(16, 185, 129, 175), width=1)
    d.text((W - 54 - lw - 16, 35), lg_txt, font=lf, fill=(16, 185, 129, 255))

    # Main Table Box (y=86..1452)
    X0, X1 = 44, W - 44
    d.rounded_rectangle((X0, 86, X1, 1452), radius=20, fill=(12, 18, 29, 238), outline=(255, 255, 255, 40), width=1)
    d.rectangle((X0, 86, X1, 91), fill=(16, 185, 129, 255))

    sub_txt = f"MATCHDAY COMPLETE ({table_pkg['date_label']}  •  {table_pkg['match_count']} MATCH{'ES' if table_pkg['match_count'] != 1 else ''})"
    d.text((X0 + 28, 108), sub_txt, font=_font(FONT_COND, 20), fill=(16, 185, 129, 255))

    # Columns header (y=144)
    hdr_f = _font(FONT_COND, 18)
    d.text((X0 + 28, 144), "#", font=hdr_f, fill=(142, 158, 178, 255))
    d.text((X0 + 112, 144), "CLUB", font=hdr_f, fill=(142, 158, 178, 255))
    for lbl, cx in (("P", 650), ("W", 726), ("D", 796), ("L", 866), ("GD", 944), ("PTS", 1044)):
        hb = d.textbbox((0, 0), lbl, font=hdr_f)
        d.text((cx - (hb[2] - hb[0]) // 2, 144), lbl, font=hdr_f, fill=(142, 158, 178, 255))
    d.line((X0 + 24, 174, X1 - 24, 174), fill=(255, 255, 255, 28), width=1)

    rows = (table_pkg.get("table") or [])[:20]
    n_rows = max(1, len(rows))
    row_h = min(64, (1436 - 182) // n_rows)
    crest_sz = max(24, min(32, row_h - 18))

    # Parallel download all crests quickly before compositing
    crest_map: dict[str, Path | None] = {}
    with ThreadPoolExecutor(max_workers=8) as pool:
        futs = {
            pool.submit(download_crest, r.get("logo") or "", Path(f"matchwire_fulltbl_{r['rank']}.png")): r["rank"]
            for r in rows
        }
        for fut, rk in futs.items():
            try:
                crest_map[str(rk)] = fut.result()
            except Exception:
                crest_map[str(rk)] = None

    ry = 184
    for idx_r, row in enumerate(rows):
        if idx_r > 0:
            d.line((X0 + 24, ry - 2, X1 - 24, ry - 2), fill=(255, 255, 255, 16), width=1)
        rk = int(row["rank"])
        if idx_r % 2 == 0:
            d.rounded_rectangle((X0 + 14, ry + 1, X1 - 14, ry + row_h - 3), radius=7, fill=(16, 24, 38, 165))

        # Zone bar (UCL Top 4 / Europa 5-6 / Relegation bottom 3)
        bar_col = None
        if rk <= 4:
            bar_col = (16, 185, 129, 255)
        elif rk <= 6:
            bar_col = (56, 189, 248, 255)
        elif n_rows >= 14 and rk > n_rows - 3:
            bar_col = (239, 68, 68, 255)
        if bar_col:
            d.rounded_rectangle((X0 + 14, ry + 7, X0 + 20, ry + row_h - 9), radius=2, fill=bar_col)

        rk_col = bar_col if bar_col else (188, 200, 216, 255)
        d.text((X0 + 30, ry + (row_h - 22) // 2), str(rk), font=_font(FONT_BLACK, 20), fill=rk_col)

        tc = crest_map.get(str(rk))
        if tc and tc.exists():
            img = _paste_bright_crest(img, tc, X0 + 82, ry + row_h // 2, crest_sz)
            d = ImageDraw.Draw(img)

        d.text((X0 + 112, ry + (row_h - 23) // 2), str(row["name"])[:22], font=_font(FONT_BLACK if rk <= 4 else FONT_BOLD, 21), fill=(246, 249, 252, 255))

        stat_f = _font(FONT_MED, 20)
        pts_f = _font(FONT_BLACK, 22)
        ty_num = ry + (row_h - 22) // 2
        for val, cx, col, fnt in (
            (row["played"], 650, (190, 204, 220, 255), stat_f),
            (row["wins"], 726, (190, 204, 220, 255), stat_f),
            (row["draws"], 796, (190, 204, 220, 255), stat_f),
            (row["losses"], 866, (190, 204, 220, 255), stat_f),
            (row["gd"], 944, (56, 189, 248, 255) if str(row["gd"]).startswith("+") else (200, 210, 224, 255), stat_f),
            (row["points"], 1044, (248, 250, 252, 255), pts_f),
        ):
            vb = d.textbbox((0, 0), str(val), font=fnt)
            d.text((cx - (vb[2] - vb[0]) // 2, ty_num), str(val), font=fnt, fill=col)

        ry += row_h

    # Footer
    d.text((54, 1478), "MATCHWIRE", font=_font(FONT_BLACK, 24), fill=(220, 228, 238, 255))
    cb = d.textbbox((0, 0), "@matchwirenews", font=_font(FONT_BOLD, 24))
    d.text((W - 54 - (cb[2] - cb[0]), 1476), "@matchwirenews", font=_font(FONT_BOLD, 24), fill=(16, 185, 129, 255))

    img.convert("RGB").save(out_path, "PNG")
    return out_path


def send_table_to_telegram(
    table_pkg: dict,
    card_path: Path,
    bot_token: str,
    chat_id: str = "@matchwirenews",
    youtube_url: str | None = None,
) -> bool:
    """Send end-of-day Full League Standings card + caption to Telegram."""
    if not bot_token or not card_path.exists():
        return False
    rows = table_pkg.get("table") or []
    top3 = "  •  ".join(f"#{r['rank']} {r['name']} ({r['points']}pts)" for r in rows[:3])
    lines = [
        f"📊 <b>{table_pkg['league']} — UPDATED POINTS TABLE</b>",
        f"All {table_pkg['match_count']} match{'es' if table_pkg['match_count'] != 1 else ''} completed ({table_pkg['date_label']})",
        "",
    ]
    if table_pkg.get("matches_summary"):
        lines.append("⚽ " + "  |  ".join(table_pkg["matches_summary"][:4]))
    if top3:
        lines.extend(["", f"🏆 <b>Top 3:</b> {top3}"])
    if youtube_url:
        lines.extend(["", f"🎬 <a href=\"{youtube_url}\">Watch Full Table Recap Short on YouTube</a>"])
    lines.extend(["", "📲 @matchwirenews"])
    return send_telegram_photo(card_path, "\n".join(lines), bot_token, chat_id)
