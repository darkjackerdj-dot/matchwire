import html
import json
import re
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path

MAX_STORY_AGE_HOURS = 14
MIN_MAIN_NEWS_SCORE = 2
EVENT_DEDUP_WINDOW_HOURS = 48

# Only hard junk / betting / quiz / gossip roundups are blocked;
# transfer news, club updates, manager talk, and match stories all qualify.
RUMOUR_PHRASES = (
    "paper talk",
    "gossip column",
)

LOW_VALUE_PHRASES = (
    "power ranking",
    "power rankings",
    "ranked",
    "100 best",
    "50 best",
    "best female footballers",
    "best footballers",
    "grades for",
    "player ratings",
    "ratings:",
    "team of the week",
    "player of the week",
    "prediction",
    "predictions",
    "predicted xi",
    "predicted lineup",
    "quiz",
    "podcast",
    "live blog",
    "live updates",
    "matchday live",
    "buildup",
    "as it happened",
    "tell us your stories",
    "cult heroes",
    "alternative",
    "urges",
    "dreaming of",
    "teething troubles",
    "salvage",
    "minute-by-minute",
    "how to watch",
    "tv channel",
    "live stream",
    "kick-off time",
    "kickoff time",
    "odds:",
    "betting odds",
    "betting tips",
    "best bets",
    "fantasy",
    "fpl",
    "roundup",
    "round-up",
    "talking points",
    "things we learned",
    "winners and losers",
    "mailbag",
    "q&a",
    "opinion",
    "editorial",
    "column:",
    "letters",
    "tactics board",
    "explainer",
    "explained",
    "everything you need to know",
    "all you need to know",
    "five things",
    "10 things",
    "things to look out for",
    "key questions",
    "questions answered",
    "what are the",
    "how does it work",
    "all the goals",
)

LOWER_TIER_PHRASES = (
    "u17",
    "u18",
    "u19",
    "u20",
    "u21",
    "u23",
    "youth",
    "academy",
    "reserves",
    "national league",
    "league one",
    "league two",
    "scottish championship",
    "championship roundup",
    "wsl 2",
)

TOP_COMPETITIONS = (
    "premier league",
    "champions league",
    "europa league",
    "conference league",
    "afc champions",
    "saudi pro league",
    "copa libertadores",
    "mls",
    "world cup",
    "world cup qualifiers",
    "international friendly",
    "asian cup",
    "gold cup",
    "euros",
    "euro 2024",
    "euro 2028",
    "copa america",
    "afcon",
    "nations league",
    "la liga",
    "serie a",
    "bundesliga",
    "ligue 1",
    "fa cup",
    "carabao cup",
    "efl cup",
    "copa del rey",
    "club world cup",
    "ballon d'or",
    "fifa",
    "uefa",
)

MAJOR_CLUBS = (
    "arsenal",
    "chelsea",
    "liverpool",
    "manchester united",
    "man utd",
    "man united",
    "manchester city",
    "man city",
    "tottenham",
    "spurs",
    "newcastle",
    "aston villa",
    "real madrid",
    "barcelona",
    "barca",
    "atletico madrid",
    "bayern",
    "bayern munich",
    "borussia dortmund",
    "dortmund",
    "bayer leverkusen",
    "leverkusen",
    "rb leipzig",
    "psg",
    "paris saint-germain",
    "juventus",
    "inter milan",
    "ac milan",
    "napoli",
    "as roma",
    "roma",
    "atalanta",
    "lazio",
    "fiorentina",
    "monaco",
    "marseille",
    "lyon",
    "benfica",
    "sporting",
    "porto",
    "ajax",
    "psv",
    "galatasaray",
    "fenerbahce",
    "al-nassr",
    "al nassr",
    "al-hilal",
    "al hilal",
    "al-ittihad",
    "al ittihad",
    "al-ahli",
    "al ahli",
    "inter miami",
    "argentina",
    "brazil",
    "portugal",
    "england",
    "france",
    "spain",
    "germany",
    "italy",
)

MAJOR_FIGURES = (
    "fabrizio romano",
    "here we go",
    "mbappe",
    "haaland",
    "salah",
    "vinicius",
    "vini jr",
    "bellingham",
    "yamal",
    "lamine yamal",
    "messi",
    "ronaldo",
    "cristiano ronaldo",
    "cristiano",
    "palmer",
    "saka",
    "rodri",
    "kane",
    "wirtz",
    "musiala",
    "pedri",
    "gavi",
    "raphinha",
    "lewandowski",
    "balde",
    "pulisic",
    "osimhen",
    "kvaratskhelia",
    "lautaro",
    "dybala",
    "rodrygo",
    "valverde",
    "camavinga",
    "nico williams",
    "olmo",
    "saliba",
    "marmoush",
    "mane",
    "benzema",
    "kante",
    "mahrez",
    "mitrovic",
    "alexander-arnold",
    "trent",
    "rashford",
    "fernandes",
    "gyokeres",
    "isak",
    "van dijk",
    "alisson",
    "donnarumma",
    "courtois",
    "ter stegen",
    "modric",
    "kroos",
    "dembele",
    "slot",
    "guardiola",
    "arteta",
    "amorim",
    "flick",
    "ancelotti",
    "alonso",
    "xabi alonso",
    "maresca",
    "pochettino",
    "tuchel",
    "klopp",
    "mourinho",
    "luis enrique",
    "inzaghi",
    "conte",
    "kompany",
    "emery",
    "rooney",
    "neymar",
    "richarlison",
    "odegaard",
    "rice",
    "foden",
    "son",
)

HARD_NEWS_SIGNALS = (
    "here we go",
    "fabrizio romano",
    "personal terms",
    "medical",
    "release clause",
    "done deal",
    "official",
    "confirmed",
    "confirms",
    "announces",
    "announced",
    "signs",
    "signed",
    "signing",
    "joins",
    "joined",
    "leaves",
    "left",
    "sacked",
    "dismissed",
    "appointed",
    "resigns",
    "resigned",
    "retires",
    "retired",
    "injury",
    "injured",
    "ruled out",
    "surgery",
    "suspended",
    "suspension",
    "banned",
    "ban",
    "red card",
    "contract",
    "extension",
    "deal agreed",
    "deal",
    "move",
    "agrees",
    "agree",
    "transfer",
    "bid",
    "scores",
    "scored",
    "record",
    "milestone",
    "cup",
    "beats",
    "beat",
    "defeats",
    "defeated",
    "thrashes",
    "stuns",
    "shocks",
    "wins",
    "win",
    "draw",
    "draws",
    "semi-final",
    "semifinal",
    "final",
    "trophy",
    "title",
    "comeback",
    "hat-trick",
    "penalty",
    "var",
    "knockout",
    "qualified",
    "qualifies",
    "eliminated",
)

SOURCE_BONUS = {
    "BBC Sport": 2,
    "Sky Sports Football": 2,
    "ESPN": 2,
    "The Guardian": 1,
    "90min": 2,
    "Football Italia": 2,
    "Football Espana": 2,
    "Bulinews": 1,
    "TalkSport Football": 1,
    "Football365": 1,
    "SoccerNews": 0,
}

STOP_WORDS = {
    "the", "a", "an", "and", "or", "but", "in", "on", "at", "to", "for",
    "of", "with", "by", "from", "as", "is", "are", "was", "were", "be",
    "been", "has", "have", "had", "will", "would", "after", "over", "into",
    "amid", "says", "say", "said", "over", "after", "against", "vs", "v",
    "new", "latest", "football", "soccer", "news", "report", "update",
}

NON_ENGLISH_PHRASES = (
    "fichajes",
    "noticias",
    "rumores",
    "rechaza",
    "felicita",
    "estallar",
    "burbuja",
    "insistiría",
    "sigue siendo",
    "mejor liga",
    "para el",
    "sobre el",
    "contra el",
    "por su",
    "del mundo",
)


def is_non_english(title: str) -> bool:
    if any(ch in title for ch in ("¿", "¡")):
        return True
    lower = clean_text(title).lower()
    return any(_contains_phrase(lower, p) for p in NON_ENGLISH_PHRASES)


def clean_text(text: str) -> str:
    text = html.unescape(text or "")
    text = text.replace("\u00ad", "").replace("\u200b", "").replace("\u2060", "").replace("\ufeff", "").replace("\ufe0f", "")
    text = re.sub(r"[\U00010000-\U0010ffff\u2600-\u27bf]", "", text)
    text = re.sub(r"<[^>]+>", " ", text)
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def normalize_title(title: str) -> str:
    title = clean_text(title).lower()
    title = re.sub(r"[^a-z0-9]+", " ", title)
    return " ".join(title.split())


def _contains_phrase(text: str, phrase: str) -> bool:
    escaped = re.escape(phrase)
    return bool(re.search(rf"(?<![a-z0-9]){escaped}(?![a-z0-9])", text))


def parse_published_dt(value) -> datetime | None:
    if not value:
        return None
    raw = str(value).strip()
    if not raw:
        return None
    try:
        dt = parsedate_to_datetime(raw)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except Exception:
        pass
    try:
        dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except Exception:
        return None


def story_age_hours(story: dict) -> float | None:
    dt = parse_published_dt(story.get("published") or story.get("queued_at"))
    if dt is None:
        return None
    return (datetime.now(timezone.utc) - dt).total_seconds() / 3600.0


def evaluate_main_football_news(
    story: dict,
    max_age_hours: float = MAX_STORY_AGE_HOURS,
    min_score: int = MIN_MAIN_NEWS_SCORE,
) -> tuple[bool, int, str]:
    """Return (accepted, score, reason) for whether a story is main football news."""
    title = clean_text(story.get("title", ""))
    summary = clean_text(story.get("summary", ""))
    source = clean_text(story.get("source", ""))

    if not title:
        return False, 0, "Empty title"

    if is_non_english(title):
        return False, 0, "Non-English article filtered"

    link_lower = str(story.get("link") or "").lower()
    title_lower = title.lower()
    if (
        "/live/" in link_lower
        or "/live-blog" in link_lower
        or "/womens" in link_lower
        or "team news live" in title_lower
        or title_lower.startswith(("live ", "live:"))
        or " live:" in title_lower
        or title_lower.endswith(("– live", "- live", "live!"))
    ):
        return False, 0, "Live blog URL/headline filtered"

    age = story_age_hours(story)
    if age is not None and age > max_age_hours:
        return False, 0, f"Stale story ({age:.1f}h old > {max_age_hours}h)"

    text = f"{title} {summary}".lower()

    for phrase in RUMOUR_PHRASES:
        if _contains_phrase(title_lower, phrase):
            return False, 0, f"Roundup filtered ({phrase})"

    for phrase in (
        "quiz",
        "puzzle",
        "betting",
        "odds boost",
        "how to follow",
        "how to watch",
        "where to watch",
        "transfer needs for all",
        "all 20 premier league",
        "power ranking",
        "power rankings",
        "running stats",
        "market bubble",
        "still the best around",
        "sponsors",
        "gambling",
        "podcast",
        "indian football",
        "aiff",
        "usmnt",
    ):
        if _contains_phrase(text, phrase):
            return False, 0, f"Low-value/non-main content filtered ({phrase})"

    for phrase in LOWER_TIER_PHRASES:
        if _contains_phrase(text, phrase):
            return False, 0, f"Youth/women/lower-tier filtered ({phrase})"

    if title_lower.endswith("history?"):
        return False, 0, "Trivia/history feature filtered"

    pinnacle_comps = (
        "champions league",
        "europa league",
        "world cup",
        "ballon d'or",
        "copa america",
        "nations league",
        "euro 202",
        "uefa euro",
    )
    pinnacle_hits = sum(1 for c in pinnacle_comps if _contains_phrase(text, c))
    comp_hits = sum(1 for c in TOP_COMPETITIONS if _contains_phrase(text, c))
    club_hits = sum(1 for c in MAJOR_CLUBS if _contains_phrase(text, c))
    figure_hits = sum(1 for f in MAJOR_FIGURES if _contains_phrase(text, f))
    signal_hits = sum(1 for s in HARD_NEWS_SIGNALS if _contains_phrase(text, s))

    if pinnacle_hits == 0 and club_hits == 0 and figure_hits == 0 and not (comp_hits > 0 and signal_hits > 0):
        return False, 0, "Not a major club, star, competition, or transfer/breaking football story"

    score = 2
    score += min(comp_hits, 2) * 4
    score += min(club_hits, 2) * 4
    score += min(figure_hits, 2) * 4
    score += min(signal_hits, 3) * 3
    score += SOURCE_BONUS.get(source, 0)

    if len(title) >= 40:
        score += 1

    if age is not None:
        if age <= 2:
            score += 3
        elif age <= 6:
            score += 1

    if score < min_score:
        return False, score, f"Below main-news score threshold ({score} < {min_score})"

    return True, score, "Main football news"


def _detect_badge_and_palette(text: str) -> tuple[str, tuple[int, int, int], tuple[int, int, int]] | None:
    if any(_contains_phrase(text, w) for w in ("sacked", "dismissed", "resigns", "resigned", "appointed", "new coach", "manager", "head coach")):
        return "MANAGERIAL NEWS", (228, 162, 52), (210, 110, 32)
    if any(_contains_phrase(text, w) for w in ("injury", "injured", "ruled out", "surgery", "suspended", "red card")):
        return "INJURY & TEAM NEWS", (225, 58, 78), (235, 120, 82)
    if any(_contains_phrase(text, w) for w in ("beats", "beat", "defeats", "defeated", "win", "wins", "draw", "draws", "thrash", "stuns", "shocks", "scores", "scored", "goal", "goals", "semi-final", "final", "cup", "trophy", "title")):
        return "MATCH REPORT", (16, 185, 129), (45, 212, 191)
    if any(_contains_phrase(text, w) for w in ("official", "confirmed", "signs", "signed", "signing", "joins", "joined", "move", "transfer", "contract", "deal agreed")):
        return "TRANSFER UPDATE", (224, 178, 62), (16, 185, 129)
    if _contains_phrase(text, "champions league"):
        return "CHAMPIONS LEAGUE", (56, 189, 248), (99, 102, 241)
    if _contains_phrase(text, "premier league"):
        return "PREMIER LEAGUE", (16, 185, 129), (168, 85, 247)
    if _contains_phrase(text, "world cup"):
        return "WORLD CUP", (224, 178, 62), (16, 185, 129)
    if any(_contains_phrase(text, w) for w in ("ban", "banned")):
        return "FOOTBALL NEWS", (225, 58, 78), (235, 120, 82)
    return None


def classify_story(title: str, summary: str = "") -> dict:
    """Determine broadcast badge label, accent palette, and dynamic hashtags."""
    title_low = clean_text(title).lower()
    text = f"{title} {summary}".lower()

    detected = _detect_badge_and_palette(title_low) or _detect_badge_and_palette(text)
    if detected:
        badge, accent, accent_alt = detected
    else:
        badge = "FOOTBALL NEWS"
        accent = (16, 185, 129)
        accent_alt = (56, 189, 248)

    hashtags = ["#Football", "#FootballNews", "#Shorts", "#Matchwire"]
    tags = [
        "football",
        "football news",
        "latest football news",
        "soccer",
        "soccer news",
        "football shorts",
        "Matchwire",
    ]

    entity_tags = []
    for item in TOP_COMPETITIONS + MAJOR_CLUBS:
        if _contains_phrase(text, item):
            clean_tag = "".join(word.capitalize() for word in re.split(r"[^a-z0-9]+", item) if word)
            if clean_tag and f"#{clean_tag}" not in hashtags:
                hashtags.append(f"#{clean_tag}")
                entity_tags.append(item.title())
            if len(hashtags) >= 8:
                break

    tags.extend(entity_tags)
    return {
        "badge": badge,
        "accent": accent,
        "accent_alt": accent_alt,
        "hashtags": hashtags[:8],
        "tags": list(dict.fromkeys(tags))[:15],
    }


DEDUP_ENTITIES = MAJOR_CLUBS + MAJOR_FIGURES + (
    "leeds", "wolves", "fulham", "bournemouth", "brentford", "crystal palace",
    "sunderland", "ipswich", "burnley", "southampton", "leicester", "monaco",
    "lyon", "marseille", "lille", "sevilla", "valencia", "villarreal", "real sociedad",
    "athletic bilbao", "atalanta", "lazio", "fiorentina", "sporting", "celtic", "rangers",
)


def extract_story_entities(title: str) -> list[str]:
    lower = clean_text(title).lower()
    return [ent for ent in DEDUP_ENTITIES if _contains_phrase(lower, ent)]


def extract_story_tokens(title: str) -> list[str]:
    norm = normalize_title(title)
    tokens = [t for t in norm.split() if len(t) > 2 and t not in STOP_WORDS]
    return list(dict.fromkeys(tokens))


def is_similar_event(title: str, events: list[dict], now_ts: float | None = None) -> tuple[bool, str | None]:
    """Check if title describes the same football event uploaded recently from another source."""
    import time as _time

    if now_ts is None:
        now_ts = _time.time()

    norm = normalize_title(title)
    tokens = set(extract_story_tokens(title))
    entities = set(extract_story_entities(title))
    if not tokens:
        return False, None

    window_sec = EVENT_DEDUP_WINDOW_HOURS * 3600
    for event in reversed(events):
        ts = float(event.get("ts", 0))
        if ts and (now_ts - ts) > window_sec:
            continue

        prev_norm = event.get("norm_title", "")
        if prev_norm == norm:
            return True, event.get("title", prev_norm)

        prev_entities = set(event.get("entities") or extract_story_entities(event.get("title", "")))
        if len(entities & prev_entities) >= 2 and (not ts or (now_ts - ts) <= 24 * 3600):
            return True, event.get("title", prev_norm)

        prev_tokens = set(event.get("tokens", []))
        if not prev_tokens:
            continue

        overlap = tokens & prev_tokens
        union = tokens | prev_tokens
        jaccard = len(overlap) / len(union) if union else 0.0

        # Same match/transfer across two outlets
        if jaccard >= 0.45 or (len(overlap) >= 4 and jaccard >= 0.30):
            return True, event.get("title", prev_norm)

    return False, None


def load_seen_events(path: Path) -> list[dict]:
    if not path.exists():
        return []
    try:
        data = json.loads(path.read_text())
        return data if isinstance(data, list) else []
    except Exception:
        return []


def save_seen_events(path: Path, events: list[dict], limit: int = 300) -> None:
    trimmed = events[-limit:]
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(trimmed, indent=2))
    tmp.replace(path)
