import html
import json
import re
import unicodedata
import urllib.parse
import urllib.request
from pathlib import Path

from PIL import Image

from news_filter import clean_text

HEADERS = {
    "User-Agent": "Matchwire/1.0 (https://github.com/darkjackerdj-dot/matchwire)",
    "Accept": "application/json,image/*,*/*",
}

BROWSER_UA = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)

# Verified ESPN 500x500 transparent PNG club & national team IDs
TEAM_CREST_MAP: dict[str, tuple[str, str]] = {
    "arsenal": ("Arsenal", "359"),
    "aston villa": ("Aston Villa", "362"),
    "bournemouth": ("AFC Bournemouth", "349"),
    "brentford": ("Brentford", "337"),
    "brighton": ("Brighton", "331"),
    "chelsea": ("Chelsea", "363"),
    "crystal palace": ("Crystal Palace", "384"),
    "everton": ("Everton", "368"),
    "fulham": ("Fulham", "370"),
    "hull city": ("Hull City", "306"),
    "ipswich": ("Ipswich Town", "373"),
    "leeds united": ("Leeds United", "357"),
    "leeds": ("Leeds United", "357"),
    "liverpool": ("Liverpool", "364"),
    "manchester city": ("Manchester City", "382"),
    "man city": ("Manchester City", "382"),
    "manchester united": ("Manchester United", "360"),
    "man utd": ("Manchester United", "360"),
    "man united": ("Manchester United", "360"),
    "newcastle united": ("Newcastle United", "361"),
    "newcastle": ("Newcastle United", "361"),
    "nottingham forest": ("Nottingham Forest", "393"),
    "sunderland": ("Sunderland", "366"),
    "tottenham hotspur": ("Tottenham Hotspur", "367"),
    "tottenham": ("Tottenham Hotspur", "367"),
    "spurs": ("Tottenham Hotspur", "367"),
    "west ham": ("West Ham", "371"),
    "real madrid": ("Real Madrid", "86"),
    "barcelona": ("Barcelona", "83"),
    "barca": ("Barcelona", "83"),
    "atletico madrid": ("Atletico Madrid", "1068"),
    "athletic club": ("Athletic Club", "93"),
    "athletic bilbao": ("Athletic Club", "93"),
    "real betis": ("Real Betis", "244"),
    "real sociedad": ("Real Sociedad", "89"),
    "sevilla": ("Sevilla", "243"),
    "valencia": ("Valencia", "94"),
    "villarreal": ("Villarreal", "102"),
    "bayern munich": ("Bayern Munich", "132"),
    "bayern": ("Bayern Munich", "132"),
    "borussia dortmund": ("Borussia Dortmund", "124"),
    "dortmund": ("Borussia Dortmund", "124"),
    "bayer leverkusen": ("Bayer Leverkusen", "131"),
    "leverkusen": ("Bayer Leverkusen", "131"),
    "rb leipzig": ("RB Leipzig", "11420"),
    "eintracht frankfurt": ("Eintracht Frankfurt", "125"),
    "stuttgart": ("VfB Stuttgart", "134"),
    "paris saint-germain": ("Paris Saint-Germain", "160"),
    "psg": ("Paris Saint-Germain", "160"),
    "monaco": ("AS Monaco", "174"),
    "marseille": ("Marseille", "176"),
    "lyon": ("Lyon", "167"),
    "lille": ("Lille", "166"),
    "juventus": ("Juventus", "111"),
    "inter milan": ("Inter Milan", "110"),
    "ac milan": ("AC Milan", "103"),
    "milan": ("AC Milan", "103"),
    "napoli": ("Napoli", "114"),
    "as roma": ("AS Roma", "104"),
    "roma": ("AS Roma", "104"),
    "atalanta": ("Atalanta", "105"),
    "bologna": ("Bologna", "107"),
    "fiorentina": ("Fiorentina", "109"),
    "lazio": ("Lazio", "112"),
    "parma": ("Parma", "115"),
    "como": ("Como", "2572"),
    "al nassr": ("Al Nassr", "817"),
    "al-nassr": ("Al Nassr", "817"),
    "al hilal": ("Al Hilal", "929"),
    "al-hilal": ("Al Hilal", "929"),
    "inter miami": ("Inter Miami", "20232"),
    "argentina": ("Argentina", "202"),
    "brazil": ("Brazil", "205"),
    "england": ("England", "448"),
    "france": ("France", "478"),
    "germany": ("Germany", "481"),
    "portugal": ("Portugal", "482"),
    "spain": ("Spain", "164"),
}

# Known star players, legends, pundits, and managers -> (Wikipedia slug, fallback club key)
PERSON_INFO_MAP: dict[str, tuple[str, str | None]] = {
    "ronaldo nazario": ("Ronaldo_(Brazilian_footballer)", "real madrid"),
    "r9": ("Ronaldo_(Brazilian_footballer)", "brazil"),
    "cristiano ronaldo": ("Cristiano_Ronaldo", "al nassr"),
    "cr7": ("Cristiano_Ronaldo", "al nassr"),
    "lionel messi": ("Lionel_Messi", "inter miami"),
    "messi": ("Lionel_Messi", "inter miami"),
    "neymar jr": ("Neymar", "brazil"),
    "neymar": ("Neymar", "brazil"),
    "kylian mbappe": ("Kylian_Mbapp%C3%A9", "real madrid"),
    "mbappe": ("Kylian_Mbapp%C3%A9", "real madrid"),
    "erling haaland": ("Erling_Haaland", "manchester city"),
    "haaland": ("Erling_Haaland", "manchester city"),
    "lamine yamal": ("Lamine_Yamal", "barcelona"),
    "yamal": ("Lamine_Yamal", "barcelona"),
    "vinicius junior": ("Vin%C3%ADcius_J%C3%BAnior", "real madrid"),
    "vini jr": ("Vin%C3%ADcius_J%C3%BAnior", "real madrid"),
    "vinicius": ("Vin%C3%ADcius_J%C3%BAnior", "real madrid"),
    "jude bellingham": ("Jude_Bellingham", "real madrid"),
    "bellingham": ("Jude_Bellingham", "real madrid"),
    "mohamed salah": ("Mohamed_Salah", "liverpool"),
    "salah": ("Mohamed_Salah", "liverpool"),
    "raphinha": ("Raphinha_(footballer,_born_1996)", "barcelona"),
    "harry kane": ("Harry_Kane", "bayern munich"),
    "kane": ("Harry_Kane", "bayern munich"),
    "cole palmer": ("Cole_Palmer", "chelsea"),
    "palmer": ("Cole_Palmer", "chelsea"),
    "bukayo saka": ("Bukayo_Saka", "arsenal"),
    "saka": ("Bukayo_Saka", "arsenal"),
    "rodri": ("Rodri_(footballer,_born_1996)", "manchester city"),
    "pedri": ("Pedri", "barcelona"),
    "robert lewandowski": ("Robert_Lewandowski", "barcelona"),
    "lewandowski": ("Robert_Lewandowski", "barcelona"),
    "jamal musiala": ("Jamal_Musiala", "bayern munich"),
    "musiala": ("Jamal_Musiala", "bayern munich"),
    "florian wirtz": ("Florian_Wirtz", "liverpool"),
    "wirtz": ("Florian_Wirtz", None),
    "richarlison": ("Richarlison", "tottenham"),
    "ronaldinho": ("Ronaldinho", "barcelona"),
    "maradona": ("Diego_Maradona", "argentina"),
    "pele": ("Pel%C3%A9", "brazil"),
    "zinedine zidane": ("Zinedine_Zidane", "real madrid"),
    "zidane": ("Zinedine_Zidane", "real madrid"),
    "pep guardiola": ("Pep_Guardiola", "manchester city"),
    "guardiola": ("Pep_Guardiola", "manchester city"),
    "hansi flick": ("Hansi_Flick", "barcelona"),
    "flick": ("Hansi_Flick", "barcelona"),
    "mikel arteta": ("Mikel_Arteta", "arsenal"),
    "arteta": ("Mikel_Arteta", "arsenal"),
    "arne slot": ("Arne_Slot", "liverpool"),
    "slot": ("Arne_Slot", "liverpool"),
    "carlo ancelotti": ("Carlo_Ancelotti", "brazil"),
    "ancelotti": ("Carlo_Ancelotti", None),
    "xabi alonso": ("Xabi_Alonso", None),
    "ruben amorim": ("Ruben_Amorim", "manchester united"),
    "amorim": ("Ruben_Amorim", "manchester united"),
    "jose mourinho": ("Jos%C3%A9_Mourinho", None),
    "mourinho": ("Jos%C3%A9_Mourinho", None),
    "luis enrique": ("Luis_Enrique", "psg"),
    "jurgen klopp": ("J%C3%BCrgen_Klopp", "liverpool"),
    "klopp": ("J%C3%BCrgen_Klopp", "liverpool"),
    "enzo maresca": ("Enzo_Maresca", "chelsea"),
    "maresca": ("Enzo_Maresca", "chelsea"),
    "mauricio pochettino": ("Mauricio_Pochettino", None),
    "pochettino": ("Mauricio_Pochettino", None),
    "unai emery": ("Unai_Emery", "aston villa"),
    "emery": ("Unai_Emery", "aston villa"),
    "roberto de zerbi": ("Roberto_De_Zerbi", None),
    "de zerbi": ("Roberto_De_Zerbi", None),
    "frank lampard": ("Frank_Lampard", "chelsea"),
    "lampard": ("Frank_Lampard", "chelsea"),
    "wayne rooney": ("Wayne_Rooney", "manchester united"),
    "rooney": ("Wayne_Rooney", "manchester united"),
    "jamie carragher": ("Jamie_Carragher", "liverpool"),
    "carra": ("Jamie_Carragher", "liverpool"),
    "gary neville": ("Gary_Neville", "manchester united"),
    "roy keane": ("Roy_Keane", "manchester united"),
    "alejandro balde": ("Alejandro_Balde", "barcelona"),
    "balde": ("Alejandro_Balde", "barcelona"),
    "gavi": ("Gavi_(footballer)", "barcelona"),
    "bruno fernandes": ("Bruno_Fernandes", "manchester united"),
    "marcus rashford": ("Marcus_Rashford", None),
    "rashford": ("Marcus_Rashford", None),
    "gianluigi donnarumma": ("Gianluigi_Donnarumma", "manchester city"),
    "donnarumma": ("Gianluigi_Donnarumma", "manchester city"),
    "dominik szoboszlai": ("Dominik_Szoboszlai", "liverpool"),
    "szoboszlai": ("Dominik_Szoboszlai", "liverpool"),
    "trent alexander-arnold": ("Trent_Alexander-Arnold", "real madrid"),
    "alexander-arnold": ("Trent_Alexander-Arnold", "real madrid"),
    "virgil van dijk": ("Virgil_van_Dijk", "liverpool"),
    "van dijk": ("Virgil_van_Dijk", "liverpool"),
    "alisson becker": ("Alisson_Becker", "liverpool"),
    "thibaut courtois": ("Thibaut_Courtois", "real madrid"),
    "courtois": ("Thibaut_Courtois", "real madrid"),
    "alexander isak": ("Alexander_Isak", None),
    "isak": ("Alexander_Isak", None),
    "viktor gyokeres": ("Viktor_Gy%C3%B6keres", "arsenal"),
    "gyokeres": ("Viktor_Gy%C3%B6keres", "arsenal"),
    "martin odegaard": ("Martin_%C3%98degaard", "arsenal"),
    "odegaard": ("Martin_%C3%98degaard", "arsenal"),
    "declan rice": ("Declan_Rice", "arsenal"),
    "christian pulisic": ("Christian_Pulisic", "ac milan"),
    "pulisic": ("Christian_Pulisic", "ac milan"),
    "luka modric": ("Luka_Modri%C4%87", "ac milan"),
    "modric": ("Luka_Modri%C4%87", "ac milan"),
    "ousmane dembele": ("Ousmane_Demb%C3%A9l%C3%A9", "psg"),
    "kevin de bruyne": ("Kevin_De_Bruyne", "napoli"),
    "de bruyne": ("Kevin_De_Bruyne", "napoli"),
    "kobbie mainoo": ("Kobbie_Mainoo", "manchester united"),
    "mainoo": ("Kobbie_Mainoo", "manchester united"),
    "marc guehi": ("Marc_Gu%C3%A9hi", None),
    "guehi": ("Marc_Gu%C3%A9hi", None),
    "kenan yildiz": ("Kenan_Y%C4%B1ld%C4%B1z", "juventus"),
    "yildiz": ("Kenan_Y%C4%B1ld%C4%B1z", "juventus"),
    "phil foden": ("Phil_Foden", "manchester city"),
    "foden": ("Phil_Foden", "manchester city"),
    "ollie watkins": ("Ollie_Watkins", "aston villa"),
    "nico williams": ("Nico_Williams", "athletic club"),
    "victor osimhen": ("Victor_Osimhen", None),
    "osimhen": ("Victor_Osimhen", None),
    "khvicha kvaratskhelia": ("Khvicha_Kvaratskhelia", "psg"),
    "kvaratskhelia": ("Khvicha_Kvaratskhelia", "psg"),
    "lautaro martinez": ("Lautaro_Mart%C3%ADnez", "inter milan"),
    "paulo dybala": ("Paulo_Dybala", "roma"),
    "dybala": ("Paulo_Dybala", "roma"),
    "rafael leao": ("Rafael_Le%C3%A3o", "ac milan"),
    "karim benzema": ("Karim_Benzema", None),
    "benzema": ("Karim_Benzema", None),
    "nuno mendes": ("Nuno_Mendes_(footballer,_born_2002)", "psg"),
    "eden hazard": ("Eden_Hazard", None),
    "philippe coutinho": ("Philippe_Coutinho", None),
    "giovanni leoni": ("Giovanni_Leoni", "liverpool"),
    "henrik rydstrom": ("Henrik_Rydstr%C3%B6m", None),
}

# Surname keys skipped if another "<FirstName> <Surname>" appears in the article text
PERSON_ALIAS_ONLY_IF_UNQUALIFIED: dict[str, tuple[str, str | None]] = {
    "ronaldo": ("Cristiano_Ronaldo", "al nassr"),
    "fernandes": ("Bruno_Fernandes", "manchester united"),
    "dembele": ("Ousmane_Demb%C3%A9l%C3%A9", "psg"),
    "martinez": ("Lautaro_Mart%C3%ADnez", "inter milan"),
}

NON_PERSON_PHRASES = {
    "premier league", "champions league", "europa league", "conference league",
    "world cup", "club world cup", "nations league", "fa cup", "efl cup",
    "carabao cup", "la liga", "serie a", "ligue 1", "saudi pro league",
    "copa del rey", "copa america", "copa libertadores", "afcon", "asian cup",
    "sky sports", "bbc sport", "football italia", "football espana",
    "evening standard", "caught offside", "premier sports", "talk sport",
    "transfer news", "transfer window", "breaking news", "football news",
    "match report", "injury news", "key details", "full story", "big picture",
    "young players", "world football", "best young", "pro bowl", "super bowl",
    "boxing day", "new year", "new years", "january transfer", "summer transfer",
    "premier league debut", "stamford bridge", "old trafford", "anfield",
    "bernabeu", "camp nou", "san siro", "etihad stadium", "emirates stadium",
    "south korea", "united kingdom", "united states", "saudi arabia",
    "north london", "manchester", "liverpool", "barcelona", "madrid",
    "transfer market", "deadline day", "open play", "set piece",
}

NON_PERSON_SINGLE_TOKENS = {
    "the", "and", "for", "with", "from", "into", "over", "under", "after",
    "before", "during", "despite", "against", "amid", "says", "said",
    "talks", "backs", "hits", "slams", "urges", "warns", "reveals", "eyes",
    "wants", "needs", "makes", "earns", "confirms", "claims", "drops",
    "joins", "leaves", "signs", "agrees", "offers", "rejects", "beats",
    "new", "old", "big", "top", "best", "first", "last", "next", "final",
    "latest", "breaking", "exclusive", "report", "reports", "update",
    "watch", "live", "full", "half", "time", "why", "how", "what", "when",
    "where", "who", "could", "would", "should", "must", "will", "just",
    "january", "february", "march", "april", "may", "june", "july",
    "august", "september", "october", "november", "december",
    "monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday",
    "premier", "league", "champions", "europa", "world", "cup", "city",
    "united", "athletic", "real", "inter", "villa", "palace", "forest",
    "spurs", "sport", "sports", "football", "soccer", "club", "team",
    "player", "players", "manager", "coach", "boss", "star", "stars",
    "striker", "forward", "midfielder", "defender", "keeper", "goalkeeper",
    "winger", "captain", "transfer", "transfers", "deal", "contract",
    "injury", "debut", "future", "match", "game", "goal", "goals",
    "innovative", "undecided", "frustrating", "acceptable", "critical",
    "relationism", "tactics", "boring", "hope", "reason", "disney",
    "milan", "parma", "hull", "chelsea", "arsenal", "liverpool", "barca",
    "bayern", "juventus", "napoli", "roma", "lazio", "everton", "fulham",
}

_FOOTBALL_BIO_KEYWORDS = (
    "footballer", "football player", "soccer player", "association football",
    "football manager", "head coach", "football coach", "soccer coach",
    "midfielder", "forward", "striker", "defender", "winger", "goalkeeper",
    "premier league", "la liga", "serie a", "bundesliga", "ligue 1",
    "champions league", "fifa", "uefa", "plays for", "currently manages",
    "is a manager", "former professional footballer",
    "futebolista", "futbolista", "calciatore", "fußballspieler", "footballeur",
    "goleiro", "arquero", "portiere", "guardameta", "treinador", "entrenador",
)

_STOCK_WATERMARK_HOSTS = (
    "alamy.", "gettyimages.", "shutterstock.", "istockphoto.", "dreamstime.",
    "123rf.", "depositphotos.", "vecteezy.", "imago-images.", "agefotostock.",
    "mediastorehouse.", "superstock.", "lookaside.instagram.com", "fbsbx.com",
    "tiktok.com", "pinterest.", "pinimg.",
)

_COMMONS_BAD_FILENAME_WORDS = (
    "signature", "autograph", "logo", "crest", "flag", "kit", "shirt",
    "jersey", "map", "grave", "statue", "plaque", "medal", "trophy",
    "coin", "cartoon", "caricature", "coat_of_arms", "seal", "badge",
    "emblem", "diagram", "formation", "chart", "ticket", "poster",
    "banner", "cover", ".svg", ".pdf", ".webm", ".ogv", ".gif",
)

_BAD_IMAGE_URL_TOKENS = (
    "logo", "icon", "avatar", "sprite", "favicon", "placeholder",
    "default-image", "default-hero", "fallback", "no-image", "noimage",
    "featuredhero-image-template", "featured_hero-image-template",
    "image-template", "hero-template", "cos-featured", "brand-banner",
    "podcast", "newsletter", "author", "pundit", "overlay",
    "width=140", "width=240", "width=300", "width=320", "width=400",
    "/75x75/", "/120/", "/150/", "/190x", "/240/", "/245x", "/300/", "/320/", "/400/",
    ".svg", ".gif",
)

# Small WordPress crops such as `-190x125.jpg`, `-310x203.jpg`, `-320x193.jpg`
_WP_DIM_RE = re.compile(r"-(\d{2,4})x(\d{2,4})(?:-[a-z0-9]+)?\.(?:jpg|jpeg|png|webp)(?:\?|$)", re.I)

_WIKI_PERSON_CACHE: dict[str, list[str]] = {}
_COMMONS_PERSON_CACHE: dict[str, list[str]] = {}
_ESPN_PERSON_CACHE: dict[str, dict | None] = {}
_BING_RSS_CACHE: dict[str, list[tuple[str, str]]] = {}
_BING_ASYNC_CACHE: dict[str, list[tuple[str, str, str]]] = {}


def strip_accents(text: str) -> str:
    if not text:
        return ""
    text = (
        text.replace("ı", "i")
        .replace("İ", "I")
        .replace("ø", "o")
        .replace("Ø", "O")
        .replace("ł", "l")
        .replace("Ł", "L")
        .replace("æ", "ae")
        .replace("Æ", "AE")
        .replace("ß", "ss")
        .replace("đ", "d")
        .replace("Đ", "D")
    )
    decomposed = unicodedata.normalize("NFKD", text)
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch))


def _norm_key(text: str) -> str:
    plain = strip_accents(clean_text(text)).lower()
    plain = plain.replace("-", " ").replace("'", " ").replace("’", " ")
    return re.sub(r"\s+", " ", plain).strip()


def _contains_key(text: str, key: str) -> bool:
    esc = re.escape(key)
    return bool(re.search(rf"(?<![a-z0-9]){esc}(?![a-z0-9])", text))


def is_clean_photo_url(url: str) -> bool:
    if not url:
        return False
    low = url.lower().strip()
    if not low.startswith(("http://", "https://")):
        return False
    if any(host in low for host in _STOCK_WATERMARK_HOSTS):
        return False
    if any(bad in low for bad in _BAD_IMAGE_URL_TOKENS):
        return False
    m_dim = _WP_DIM_RE.search(low)
    if m_dim:
        w, h = int(m_dim.group(1)), int(m_dim.group(2))
        if max(w, h) < 580 or min(w, h) < 320:
            return False
    return True


def espn_crest_url(team_id: str) -> str:
    return f"https://a.espncdn.com/i/teamlogos/soccer/500/{team_id}.png"


def download_crest(url: str, out_path: Path) -> Path | None:
    if not url:
        return None
    try:
        req = urllib.request.Request(url, headers=HEADERS)
        with urllib.request.urlopen(req, timeout=10) as resp:
            data = resp.read(4 * 1024 * 1024)
        out_path.write_bytes(data)
        with Image.open(out_path) as im:
            im.convert("RGBA").save(out_path, "PNG")
        return out_path
    except Exception:
        return None


def _wiki_slug_to_name(slug: str) -> str:
    decoded = urllib.parse.unquote(slug)
    decoded = re.sub(r"_\([^)]+\)$", "", decoded)
    return decoded.replace("_", " ").strip()


def _fetch_wiki_portrait_url(slug: str) -> str | None:
    try:
        url = f"https://en.wikipedia.org/api/rest_v1/page/summary/{slug}"
        req = urllib.request.Request(url, headers=HEADERS)
        with urllib.request.urlopen(req, timeout=8) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        src = (data.get("originalimage") or data.get("thumbnail") or {}).get("source")
        if src and is_clean_photo_url(src):
            return src
    except Exception:
        pass
    return None


def _is_clean_commons_title(title: str) -> bool:
    low = title.lower()
    if any(bad in low for bad in _COMMONS_BAD_FILENAME_WORDS):
        return False
    if not re.search(r"\.(jpg|jpeg|png|webp)$", low):
        return False
    return True


def _title_matches_full_name(page_title: str, full_name: str, extract_text: str = "") -> bool:
    stripped = re.sub(r"\s*\([^)]*\)\s*", " ", page_title)
    title_norm = _norm_key(stripped)
    name_norm = _norm_key(full_name)
    if not title_norm or not name_norm:
        return False
    # Reject lists, team season articles, disambiguation, clubs
    for bad in ("list of ", "season", "records and statistics", "disambiguation", " f.c.", " fc", "academy"):
        if bad in title_norm:
            return False
    if title_norm == name_norm:
        return True
    name_words = [w for w in name_norm.split() if len(w) > 1 and w not in {"da", "de", "do", "dos", "das", "di"}]
    title_words = [w for w in title_norm.split() if len(w) > 1 and w not in {"da", "de", "do", "dos", "das", "di"}]
    if len(name_words) >= 2:
        # Either title contains all key words (same length +-1), OR Brazilian/mononym title (e.g. "Diógenes") + extract confirms full name
        if all(w in title_words for w in name_words) and abs(len(title_words) - len(name_words)) <= 1:
            return True
        if len(title_words) == 1 and title_words[0] in name_words and extract_text:
            ext_norm = _norm_key(extract_text)
            if sum(1 for w in name_words if w in ext_norm.split()) >= min(2, len(name_words)):
                return True
        return False
    return name_words == title_words


def search_verified_wiki_photos(full_name: str, max_photos: int = 2) -> list[str]:
    """Search Wikipedia strictly by full name across EN and top football wikis, verifying bio."""
    key = _norm_key(full_name)
    if not key:
        return []
    if key in _WIKI_PERSON_CACHE:
        return _WIKI_PERSON_CACHE[key][:max_photos]

    results: list[str] = []
    matched_page_title: str | None = None
    matched_lang = "en"

    def _add(u: str | None):
        if u and is_clean_photo_url(u) and u not in results:
            results.append(u)

    lang_queries: list[tuple[str, str]] = [
        ("en", f"{full_name} footballer"),
        ("en", f"{full_name} football manager"),
        ("en", full_name),
        ("pt", full_name),
        ("es", full_name),
        ("it", full_name),
    ]
    for lang, q in lang_queries:
        if lang != "en" and results:
            break
        try:
            u = (
                f"https://{lang}.wikipedia.org/w/api.php?action=query&generator=search"
                f"&gsrsearch={urllib.parse.quote(q)}&gsrlimit=5"
                "&prop=pageimages|extracts&exintro=1&explaintext=1&exsentences=3"
                "&piprop=original|thumbnail&pithumbsize=1200&format=json"
            )
            with urllib.request.urlopen(urllib.request.Request(u, headers=HEADERS), timeout=7) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            pages = list((data.get("query") or {}).get("pages", {}).values())
            for p in pages:
                ptitle = p.get("title", "")
                extract = p.get("extract") or ""
                extract_low = extract.lower()
                if not _title_matches_full_name(ptitle, full_name, extract_text=extract):
                    continue
                if not any(kw in extract_low for kw in _FOOTBALL_BIO_KEYWORDS):
                    continue
                matched_page_title = ptitle
                matched_lang = lang
                src = (p.get("original") or p.get("thumbnail") or {}).get("source")
                _add(src)
                if src:
                    break
            if matched_page_title and results:
                break
        except Exception:
            continue

    # Pull additional clean non-SVG action photos directly from that verified player's Wikipedia page
    if matched_page_title and len(results) < max_photos:
        try:
            first_or_last = _norm_key(full_name).split()
            u_imgs = (
                f"https://{matched_lang}.wikipedia.org/w/api.php?action=query"
                f"&titles={urllib.parse.quote(matched_page_title)}"
                "&generator=images&gimlimit=15&prop=imageinfo&iiprop=url|size|mime&format=json"
            )
            with urllib.request.urlopen(urllib.request.Request(u_imgs, headers=HEADERS), timeout=7) as resp:
                idata = json.loads(resp.read().decode("utf-8"))
            for pg in (idata.get("query") or {}).get("pages", {}).values():
                ftitle = pg.get("title", "")
                if not _is_clean_commons_title(ftitle):
                    continue
                ftitle_norm = _norm_key(ftitle)
                if not any(len(tok) >= 3 and tok in ftitle_norm for tok in (first_or_last[0], first_or_last[-1])):
                    continue
                ii = (pg.get("imageinfo") or [{}])[0]
                w, h = ii.get("width") or 0, ii.get("height") or 0
                if w < 480 or h < 320:
                    continue
                ratio = w / float(h)
                if not (0.4 <= ratio <= 2.6):
                    continue
                _add(ii.get("url"))
                if len(results) >= max_photos + 1:
                    break
        except Exception:
            pass

    _WIKI_PERSON_CACHE[key] = results
    return results[:max_photos]


def search_commons_photos(full_name: str, max_photos: int = 2) -> list[str]:
    """Search Wikimedia Commons strictly by verified full name tokens."""
    key = _norm_key(full_name)
    name_words = [w for w in key.split() if len(w) > 1]
    if len(name_words) < 2:
        return []
    if key in _COMMONS_PERSON_CACHE:
        return _COMMONS_PERSON_CACHE[key][:max_photos]

    candidate_titles: list[str] = []
    try:
        u1 = (
            "https://commons.wikimedia.org/w/api.php?action=opensearch"
            f"&search={urllib.parse.quote('File:' + full_name)}&namespace=6&limit=6&format=json"
        )
        with urllib.request.urlopen(urllib.request.Request(u1, headers=HEADERS), timeout=7) as resp:
            d1 = json.loads(resp.read().decode("utf-8"))
        for t in (d1[1] if len(d1) > 1 else []):
            if t not in candidate_titles:
                candidate_titles.append(t)
    except Exception:
        pass

    try:
        u2 = (
            "https://commons.wikimedia.org/w/api.php?action=query&list=search"
            f"&srsearch={urllib.parse.quote(full_name)}&srnamespace=6&srwhat=text&srlimit=6&format=json"
        )
        with urllib.request.urlopen(urllib.request.Request(u2, headers=HEADERS), timeout=7) as resp:
            d2 = json.loads(resp.read().decode("utf-8"))
        for item in (d2.get("query") or {}).get("search", []):
            t = item.get("title", "")
            if t and t not in candidate_titles:
                candidate_titles.append(t)
    except Exception:
        pass

    filtered_titles: list[str] = []
    for t in candidate_titles:
        if not _is_clean_commons_title(t):
            continue
        tnorm = _norm_key(t.replace("_", " "))
        if all(w in tnorm for w in name_words):
            filtered_titles.append(t)
        if len(filtered_titles) >= 5:
            break

    urls: list[str] = []
    if filtered_titles:
        try:
            iu = (
                "https://commons.wikimedia.org/w/api.php?action=query"
                f"&titles={urllib.parse.quote('|'.join(filtered_titles))}"
                "&prop=imageinfo&iiprop=url|size|mime&format=json"
            )
            with urllib.request.urlopen(urllib.request.Request(iu, headers=HEADERS), timeout=8) as resp:
                idata = json.loads(resp.read().decode("utf-8"))
            for pg in (idata.get("query") or {}).get("pages", {}).values():
                ii = (pg.get("imageinfo") or [{}])[0]
                mime = (ii.get("mime") or "").lower()
                w, h = ii.get("width") or 0, ii.get("height") or 0
                if not mime.startswith("image/") or "svg" in mime:
                    continue
                if w < 480 or h < 320:
                    continue
                ratio = w / float(h)
                if not (0.4 <= ratio <= 2.6):
                    continue
                src = ii.get("url")
                if src and is_clean_photo_url(src) and src not in urls:
                    urls.append(src)
        except Exception:
            pass

    _COMMONS_PERSON_CACHE[key] = urls
    return urls[:max_photos]


def _espn_search_player(query: str, required_surname: str | None = None) -> dict | None:
    """Resolve full footballer name + current club via official ESPN soccer search API."""
    qkey = _norm_key(query)
    if not qkey:
        return None
    if qkey in _ESPN_PERSON_CACHE:
        return _ESPN_PERSON_CACHE[qkey]

    try:
        u = (
            "https://site.web.api.espn.com/apis/common/v3/search"
            f"?query={urllib.parse.quote(query)}&limit=5&type=player"
        )
        with urllib.request.urlopen(urllib.request.Request(u, headers=HEADERS), timeout=7) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        for item in data.get("items") or []:
            if item.get("sport") != "soccer":
                continue
            disp = clean_text(item.get("displayName") or "")
            if not disp:
                continue
            disp_words = _norm_key(disp).split()
            if required_surname:
                req_norm = _norm_key(required_surname)
                if req_norm not in disp_words:
                    continue
            else:
                qwords = [w for w in qkey.split() if len(w) > 1]
                if not all(w in disp_words for w in qwords):
                    continue

            aid = str(item.get("id") or "")
            label = clean_text(item.get("label") or "")
            club_name = label.split(" - ", 1)[1].strip() if " - " in label else ""
            res = {"full_name": disp, "id": aid, "club": club_name}
            _ESPN_PERSON_CACHE[qkey] = res
            return res
    except Exception:
        pass
    _ESPN_PERSON_CACHE[qkey] = None
    return None


def _wiki_resolve_surname_to_fullname(surname: str, club_hint: str | None = None) -> str | None:
    """Resolve a surname (e.g. 'Rydstrom') via Wikipedia when full name wasn't in article body."""
    s_norm = _norm_key(surname)
    if len(s_norm) < 3:
        return None
    q = f"{surname} {club_hint} footballer" if club_hint else f"{surname} footballer"
    try:
        u = (
            "https://en.wikipedia.org/w/api.php?action=query&generator=search"
            f"&gsrsearch={urllib.parse.quote(q)}&gsrlimit=4"
            "&prop=extracts&exintro=1&explaintext=1&exsentences=2&format=json"
        )
        with urllib.request.urlopen(urllib.request.Request(u, headers=HEADERS), timeout=7) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        for pg in (data.get("query") or {}).get("pages", {}).values():
            ptitle = re.sub(r"\s*\([^)]*\)\s*", "", pg.get("title", "")).strip()
            extract = (pg.get("extract") or "").lower()
            pwords = _norm_key(ptitle).split()
            if s_norm in pwords and len(pwords) >= 2 and any(kw in extract for kw in _FOOTBALL_BIO_KEYWORDS):
                return ptitle
    except Exception:
        pass
    return None


def search_bing_news_photos(
    query: str,
    required_all_tokens: list[str] | None = None,
    topic_tokens: set[str] | None = None,
    max_photos: int = 3,
) -> list[str]:
    """Fetch news-matching online photos via Bing News RSS with strict headline verification."""
    qclean = clean_text(query)
    if not qclean:
        return []

    if qclean in _BING_RSS_CACHE:
        items = _BING_RSS_CACHE[qclean]
    else:
        items = []
        try:
            u = f"https://www.bing.com/news/search?q={urllib.parse.quote(qclean)}&format=rss"
            req = urllib.request.Request(u, headers={"User-Agent": BROWSER_UA})
            with urllib.request.urlopen(req, timeout=8) as resp:
                xml_txt = resp.read(512 * 1024).decode("utf-8", errors="ignore")
            for block in re.findall(r"<item>(.*?)</item>", xml_txt, re.S):
                tm = re.search(r"<title>(.*?)</title>", block, re.S)
                im = re.search(r"<News:Image>(.*?)</News:Image>", block, re.S)
                if not im:
                    continue
                t = clean_text(html.unescape(tm.group(1))) if tm else ""
                iu = html.unescape(im.group(1)).strip()
                if iu.startswith("/th"):
                    iu = "https://www.bing.com" + iu
                iu = iu.replace("http://", "https://")
                if not iu.startswith("https://www.bing.com/th"):
                    continue
                iu = f"{iu}&w=1200"
                items.append((t, iu))
        except Exception:
            items = []
        _BING_RSS_CACHE[qclean] = items

    req_norm = [_norm_key(t) for t in (required_all_tokens or []) if len(_norm_key(t)) >= 2]
    top_norm = {_norm_key(t) for t in (topic_tokens or set()) if len(_norm_key(t)) >= 3}

    picked: list[str] = []
    for item_title, img_url in items:
        tnorm = _norm_key(item_title)
        twords = set(tnorm.split())
        if req_norm and not all(tok in twords for tok in req_norm):
            continue
        if top_norm:
            overlap = len(twords & top_norm)
            if overlap < min(2, len(top_norm)):
                continue
        if img_url not in picked:
            picked.append(img_url)
        if len(picked) >= max_photos:
            break
    return picked


def search_bing_async_photos(
    query: str,
    required_tokens: list[str] | None = None,
    max_photos: int = 3,
) -> list[str]:
    """Google-Images-style online photo search via Bing Images Async with caption & host verification."""
    qclean = clean_text(query)
    if not qclean:
        return []

    if qclean in _BING_ASYNC_CACHE:
        cards = _BING_ASYNC_CACHE[qclean]
    else:
        cards = []
        try:
            u = f"https://www.bing.com/images/async?q={urllib.parse.quote(qclean)}&first=1&count=12&adlt=strict"
            req = urllib.request.Request(u, headers={"User-Agent": BROWSER_UA})
            with urllib.request.urlopen(req, timeout=8) as resp:
                bhtml = resp.read(750 * 1024).decode("utf-8", errors="ignore")
            for raw_m in re.findall(r'class="iusc"[^>]*m="([^"]+)"', bhtml):
                try:
                    obj = json.loads(html.unescape(raw_m))
                except Exception:
                    continue
                murl = (obj.get("murl") or "").strip()
                purl = (obj.get("purl") or "").strip()
                desc = clean_text(obj.get("desc") or "")
                if murl:
                    cards.append((murl, purl, desc))
        except Exception:
            cards = []
        _BING_ASYNC_CACHE[qclean] = cards

    req_norm = [_norm_key(t) for t in (required_tokens or []) if len(_norm_key(t)) >= 3]
    picked: list[str] = []
    for murl, purl, desc in cards:
        if not is_clean_photo_url(murl):
            continue
        meta_norm = _norm_key(f"{desc} {purl} {murl.split('/')[-1]}")
        meta_words = set(re.findall(r"[a-z0-9]+", meta_norm))
        if req_norm and not all(tok in meta_words or tok in meta_norm for tok in req_norm):
            continue
        if murl not in picked:
            picked.append(murl)
        if len(picked) >= max_photos:
            break
    return picked


def _detect_club(title_low: str, full_low: str) -> tuple[str | None, str | None, str | None]:
    for scope in (title_low, full_low):
        for key in sorted(TEAM_CREST_MAP.keys(), key=len, reverse=True):
            if _contains_key(scope, key):
                cname, cid = TEAM_CREST_MAP[key]
                return cname, cid, key
    return None, None, None


_PROPER_NAME_RE = re.compile(
    r"\b([A-ZÀ-Ý][A-Za-zÀ-ÿ'’-]{1,20}"
    r"(?:(?:\s+(?:van|von|de|del|der|di|da|dos|das|el|al|bin|la|le))?\s+[A-ZÀ-Ý][A-Za-zÀ-ÿ'’-]{1,20}){1,2})\b"
)


def _is_plausible_person_candidate(cand: str) -> bool:
    cnorm = _norm_key(cand)
    if not cnorm or cnorm in NON_PERSON_PHRASES or cnorm in TEAM_CREST_MAP:
        return False
    words = cnorm.split()
    if len(words) < 2 or len(words) > 4:
        return False
    non_part_words = [w for w in words if w not in {"van", "von", "de", "del", "der", "di", "da", "dos", "das", "el", "al", "bin", "la", "le"}]
    if not non_part_words or any(w in NON_PERSON_SINGLE_TOKENS for w in non_part_words):
        return False
    return True


def _extract_capitalized_title_tokens(title: str) -> list[str]:
    tokens: list[str] = []
    for m in re.finditer(r"\b([A-ZÀ-Ý][A-Za-zÀ-ÿ'’-]{2,22})\b", clean_text(title)):
        tok = m.group(1)
        tnorm = _norm_key(tok)
        if tnorm in NON_PERSON_SINGLE_TOKENS or tnorm in TEAM_CREST_MAP:
            continue
        if tnorm not in tokens:
            tokens.append(tok)
    return tokens


def _verify_dynamic_football_person(cand: str, club_hint: str | None = None) -> tuple[str, str | None, str | None] | None:
    """Verify a dynamically extracted multi-word name is a real footballer/manager."""
    espn_hit = _espn_search_player(cand, required_surname=cand.split()[-1])
    if espn_hit:
        return espn_hit["full_name"], None, (espn_hit.get("club", "").lower() or None)
    if search_verified_wiki_photos(cand, max_photos=1):
        return cand, urllib.parse.quote(cand.replace(" ", "_")), None
    # Fallback verification via football news search using full name
    words = [w for w in _norm_key(cand).split() if len(w) >= 3 and w not in {"da", "de", "do", "dos", "das", "van", "von", "del", "di"}]
    if len(words) >= 2:
        q = f'"{cand}" {club_hint or "football"}'.strip()
        if search_bing_news_photos(q, required_all_tokens=words[:2], max_photos=1) or search_bing_async_photos(
            f'"{cand}" footballer', required_tokens=words[:2], max_photos=1
        ):
            return cand, None, None
    return None


def extract_story_people(
    title: str,
    summary: str = "",
    paragraphs: list[str] | None = None,
    club_name: str | None = None,
) -> list[dict]:
    """Resolve full names of primary players/managers featured in the story."""
    title_clean = clean_text(title)
    summary_clean = clean_text(summary)
    para_list = [clean_text(p) for p in (paragraphs or [])[:6] if p]

    title_norm = _norm_key(title_clean)
    body_text = " ".join([summary_clean] + para_list).strip()
    body_norm = _norm_key(body_text)
    full_norm = f"{title_norm} {body_norm}".strip()

    # 1. Extract multi-word Proper Names across title -> summary -> lead paragraphs
    raw_multi_candidates: list[tuple[str, bool]] = []
    seen_cnorm: set[str] = set()
    for text_block, in_title in [(title_clean, True), (summary_clean, False)] + [(p, False) for p in para_list]:
        if not text_block:
            continue
        for m in _PROPER_NAME_RE.finditer(text_block):
            cand = clean_text(m.group(1))
            cnorm = _norm_key(cand)
            if cnorm in seen_cnorm:
                continue
            if _is_plausible_person_candidate(cand):
                seen_cnorm.add(cnorm)
                raw_multi_candidates.append((cand, in_title))

    people: list[dict] = []
    added_norm: set[str] = set()
    multi_word_token_sets = [
        (_norm_key(c), set(_norm_key(c).split()))
        for c, _ in raw_multi_candidates
    ]

    def _add_person(full_name: str, wiki_slug: str | None, fb_club: str | None, in_title: bool):
        fn_norm = _norm_key(full_name)
        if not fn_norm or fn_norm in added_norm:
            return
        # Avoid adding a shorter subset if a fuller version (e.g. "Diógenes Vinicius da Silva" vs "Diógenes Vinicius") is already added
        fn_words = set(fn_norm.split())
        for prev in list(added_norm):
            prev_words = set(prev.split())
            if fn_words.issubset(prev_words) or prev_words.issubset(fn_words):
                if len(prev_words) >= len(fn_words):
                    return
        added_norm.add(fn_norm)
        people.append({
            "full_name": full_name,
            "wiki_slug": wiki_slug,
            "club_key": fb_club,
            "in_title": in_title,
        })

    # 2A. Priority #1: Multi-word Proper Names explicitly in the TITLE (left-to-right order!)
    # Prevents body/partial-alias matches (e.g. "vinicius" -> Vini Jr) from overriding headline subjects like "Diógenes Vinicius da Silva".
    for cand, in_t in raw_multi_candidates:
        if not in_t or len(people) >= 2:
            continue
        cnorm = _norm_key(cand)
        if cnorm in PERSON_INFO_MAP:
            slug, fb_club = PERSON_INFO_MAP[cnorm]
            _add_person(_wiki_slug_to_name(slug), slug, fb_club, in_title=True)
        else:
            verified = _verify_dynamic_football_person(cand, club_hint=club_name)
            if verified:
                _add_person(verified[0], verified[1], verified[2], in_title=True)

    # 2B. Expand headline surnames using full names extracted from summary/body (e.g. "Leoni" -> "Giovanni Leoni", "Obi" -> "Chido Obi")
    title_single_caps = _extract_capitalized_title_tokens(title_clean)
    for tok in title_single_caps:
        if len(people) >= 3:
            break
        tnorm = _norm_key(tok)
        matched_multi = [
            c for c, _ in raw_multi_candidates
            if tnorm in _norm_key(c).split()
        ]
        if matched_multi:
            # Prefer full name ending with the surname if available
            end_matches = [c for c in matched_multi if _norm_key(c).split()[-1] == tnorm]
            best = end_matches[0] if end_matches else matched_multi[0]
            bnorm = _norm_key(best)
            if bnorm in PERSON_INFO_MAP:
                slug, fb_club = PERSON_INFO_MAP[bnorm]
                _add_person(_wiki_slug_to_name(slug), slug, fb_club, in_title=True)
            else:
                verified = _verify_dynamic_football_person(best, club_hint=club_name)
                if verified:
                    _add_person(verified[0], verified[1], verified[2], in_title=True)

    # 3. Match known PERSON_INFO_MAP keys (multi-word first; single-word blocked if part of ANY other full name in text!)
    def _conflicts_with_other_fullname(pkey: str, canon_name: str) -> bool:
        if " " in pkey:
            return False
        cnorm = _norm_key(canon_name)
        for m_norm, m_words in multi_word_token_sets:
            if pkey in m_words and m_norm != cnorm and cnorm not in m_norm:
                return True
        for p in people:
            pnorm = _norm_key(p["full_name"])
            if pkey in pnorm.split() and pnorm != cnorm:
                return True
        return False

    for scope_norm, is_title_scope in ((title_norm, True), (full_norm, False)):
        for pkey in sorted(PERSON_INFO_MAP.keys(), key=len, reverse=True):
            if _contains_key(scope_norm, pkey):
                slug, fb_club = PERSON_INFO_MAP[pkey]
                canon = _wiki_slug_to_name(slug)
                if _conflicts_with_other_fullname(pkey, canon):
                    continue
                _add_person(canon, slug, fb_club, in_title=is_title_scope)
                if len(people) >= 3:
                    break
        if len(people) >= 3:
            break

    # Safe unqualified surnames only when no conflicting "<Other> <Surname>" appeared
    if len(people) < 2:
        for pkey, (slug, fb_club) in PERSON_ALIAS_ONLY_IF_UNQUALIFIED.items():
            canon = _wiki_slug_to_name(slug)
            if _contains_key(title_norm, pkey) and not _conflicts_with_other_fullname(pkey, canon):
                _add_person(canon, slug, fb_club, in_title=True)

    # 4. Verify remaining dynamic multi-word candidates from body (for lists/roundups like 25 Best Young Players)
    if len(people) < 3:
        checks = 0
        for cand, in_t in raw_multi_candidates:
            cnorm = _norm_key(cand)
            if cnorm in added_norm or any(cnorm == _norm_key(p["full_name"]) for p in people):
                continue
            if checks >= 3 or len(people) >= 3:
                break
            checks += 1
            verified = _verify_dynamic_football_person(cand, club_hint=club_name)
            if verified:
                _add_person(verified[0], verified[1], verified[2], in_title=in_t)

    # 5. If headline has a lone surname and still NO person matched, resolve Full Name online!
    if not people and title_single_caps:
        for tok in title_single_caps[:3]:
            q_espn = f"{tok} {club_name}".strip() if club_name else tok
            espn_hit = _espn_search_player(q_espn, required_surname=tok)
            if espn_hit:
                _add_person(espn_hit["full_name"], None, espn_hit.get("club", "").lower() or None, in_title=True)
                break
            wiki_full = _wiki_resolve_surname_to_fullname(tok, club_hint=club_name)
            if wiki_full:
                _add_person(wiki_full, urllib.parse.quote(wiki_full.replace(" ", "_")), None, in_title=True)
                break

    return people[:3]


def fetch_player_portrait(
    name: str,
    out_path: Path,
    headshot_url: str | None = None,
    athlete_id: str | None = None,
) -> Path | None:
    """Download a verified player/manager portrait by full name (ESPN cutout + strict Wiki/Commons)."""
    candidates: list[str] = []
    if headshot_url:
        candidates.append(headshot_url)
    if athlete_id:
        espn_hs = f"https://a.espncdn.com/i/headshots/soccer/players/full/{athlete_id}.png"
        if espn_hs not in candidates:
            candidates.append(espn_hs)

    clean_n = clean_text(name)
    if clean_n:
        for u in search_verified_wiki_photos(clean_n, max_photos=2):
            if u not in candidates:
                candidates.append(u)
        for u in search_commons_photos(clean_n, max_photos=2):
            if u not in candidates:
                candidates.append(u)
        if not candidates:
            key_toks = [w for w in _norm_key(clean_n).split() if len(w) >= 3 and w not in {"da", "de", "do", "dos", "das"}]
            candidates.extend(search_bing_async_photos(f'"{clean_n}" footballer', required_tokens=key_toks[:2], max_photos=2))

    for url in candidates:
        try:
            req = urllib.request.Request(url, headers=HEADERS)
            with urllib.request.urlopen(req, timeout=8) as resp:
                data = resp.read(6 * 1024 * 1024)
            out_path.write_bytes(data)
            with Image.open(out_path) as im:
                if im.width < 180 or im.height < 180:
                    out_path.unlink(missing_ok=True)
                    continue
                im.convert("RGBA").save(out_path, "PNG")
            return out_path
        except Exception:
            out_path.unlink(missing_ok=True)
            continue
    return None


def search_news_matching_online_photos(
    title: str,
    people: list[dict],
    club_name: str | None = None,
) -> dict:
    """Fetch online photos matching players' full names (Wiki + Commons + Google-style Bing Images/News)."""
    person_photos: list[str] = []
    for idx, person in enumerate(people[:2]):
        full_name = person["full_name"]
        wiki_slug = person.get("wiki_slug")
        p_urls: list[str] = []
        # 1. Verified Wikipedia page + embedded images (EN + PT/ES/IT)
        if wiki_slug:
            direct = _fetch_wiki_portrait_url(wiki_slug)
            if direct and is_clean_photo_url(direct):
                p_urls.append(direct)
        for wu in search_verified_wiki_photos(full_name, max_photos=2):
            if wu not in p_urls:
                p_urls.append(wu)
        # 2. Wikimedia Commons strictly matching full name
        if len(p_urls) < 2:
            for cu in search_commons_photos(full_name, max_photos=2):
                if cu not in p_urls:
                    p_urls.append(cu)
        # 3. Free Google-Images-style search + Bing News RSS strictly verified by full name
        club_q = club_name or (person.get("club_key") or "footballer")
        key_words = [
            w for w in _norm_key(full_name).split()
            if len(w) >= 3 and w not in {"da", "de", "do", "dos", "das", "van", "von", "del", "di"}
        ]
        req_toks = key_words[:2] if len(key_words) >= 2 else key_words
        if len(p_urls) < 3 or idx == 0:
            for au in search_bing_async_photos(
                f'"{full_name}" {club_q}'.strip(),
                required_tokens=req_toks,
                max_photos=3,
            ):
                if au not in p_urls:
                    p_urls.append(au)
            for bu in search_bing_news_photos(
                f'"{full_name}" {club_q}'.strip(),
                required_all_tokens=req_toks,
                max_photos=2,
            ):
                if bu not in p_urls:
                    p_urls.append(bu)
        person["_photos"] = p_urls
        for u in p_urls:
            if u not in person_photos:
                person_photos.append(u)

    # General news-matching online photos (multi-player stories, club/league updates, fallback)
    news_photos: list[str] = []
    title_words = [w for w in _norm_key(title).split() if len(w) >= 3 and w not in NON_PERSON_SINGLE_TOKENS]
    if title_words:
        q_news = " ".join(title_words[:6])
        news_photos.extend(
            search_bing_news_photos(
                q_news,
                topic_tokens=set(title_words[:6]),
                max_photos=3,
            )
        )
        if len(news_photos) < 2:
            news_photos.extend(
                search_bing_async_photos(
                    f"{q_news} football",
                    required_tokens=title_words[:2],
                    max_photos=2,
                )
            )
    if not news_photos and club_name:
        news_photos.extend(
            search_bing_news_photos(
                f"{club_name} football",
                topic_tokens={w for w in _norm_key(club_name).split() if len(w) >= 3},
                max_photos=2,
            )
        )

    return {"person_photos": person_photos, "news_photos": news_photos}


def resolve_story_assets(
    title: str,
    summary: str = "",
    paragraphs: list[str] | None = None,
) -> dict:
    """Detect club crest and resolve verified full-name player/news photos from story context."""
    title_low = _norm_key(title)
    summary_low = _norm_key(summary)
    para_low = _norm_key(" ".join((paragraphs or [])[:3]))
    full_low = f"{title_low} {summary_low} {para_low}".strip()

    club_name, club_id, _ = _detect_club(title_low, full_low)
    people = extract_story_people(title, summary=summary, paragraphs=paragraphs, club_name=club_name)

    # Only adopt a person's fallback club if neither article text nor headline named a club
    if not club_id:
        for p in people:
            fb_club = p.get("club_key")
            if fb_club and fb_club in TEAM_CREST_MAP:
                club_name, club_id = TEAM_CREST_MAP[fb_club]
                break

    online = search_news_matching_online_photos(title, people, club_name=club_name)
    person_photos = online["person_photos"]
    news_photos = online["news_photos"]

    primary_portrait = (people[0].get("_photos") or [None])[0] if people else None
    secondary_portrait = (people[1].get("_photos") or [None])[0] if len(people) >= 2 else None

    crest_path = None
    if club_id:
        crest_path = download_crest(espn_crest_url(club_id), Path("matchwire_crest.png"))

    inset_path = None
    if secondary_portrait:
        inset_path = download_crest(secondary_portrait, Path("matchwire_inset_portrait.png"))

    return {
        "club_name": club_name,
        "club_id": club_id,
        "crest_path": str(crest_path) if crest_path else None,
        "people": [
            {"full_name": p["full_name"], "in_title": p["in_title"], "photos": p.get("_photos", [])}
            for p in people
        ],
        "portrait_url": primary_portrait,
        "secondary_portrait_url": secondary_portrait,
        "person_photos": person_photos,
        "news_photos": news_photos,
        "inset_portrait_path": str(inset_path) if inset_path else None,
    }
