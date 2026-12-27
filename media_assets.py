import json
import re
import urllib.parse
import urllib.request
from pathlib import Path

from PIL import Image

from news_filter import clean_text

HEADERS = {
    "User-Agent": "Matchwire/1.0 (https://github.com/darkjackerdj-dot/matchwire)",
    "Accept": "application/json,image/*,*/*",
}

# Verified ESPN 500x500 transparent PNG club & national team IDs
TEAM_CREST_MAP: dict[str, tuple[str, str]] = {
    "arsenal": ("Arsenal", "359"),
    "aston villa": ("Aston Villa", "362"),
    "chelsea": ("Chelsea", "363"),
    "liverpool": ("Liverpool", "364"),
    "manchester city": ("Manchester City", "382"),
    "man city": ("Manchester City", "382"),
    "manchester united": ("Manchester United", "360"),
    "man utd": ("Manchester United", "360"),
    "man united": ("Manchester United", "360"),
    "newcastle": ("Newcastle United", "361"),
    "tottenham": ("Tottenham Hotspur", "367"),
    "spurs": ("Tottenham Hotspur", "367"),
    "brighton": ("Brighton", "331"),
    "everton": ("Everton", "368"),
    "west ham": ("West Ham", "371"),
    "real madrid": ("Real Madrid", "86"),
    "barcelona": ("Barcelona", "83"),
    "barca": ("Barcelona", "83"),
    "atletico madrid": ("Atletico Madrid", "1068"),
    "bayern munich": ("Bayern Munich", "132"),
    "bayern": ("Bayern Munich", "132"),
    "borussia dortmund": ("Borussia Dortmund", "124"),
    "dortmund": ("Borussia Dortmund", "124"),
    "bayer leverkusen": ("Bayer Leverkusen", "131"),
    "leverkusen": ("Bayer Leverkusen", "131"),
    "paris saint-germain": ("Paris Saint-Germain", "160"),
    "psg": ("Paris Saint-Germain", "160"),
    "juventus": ("Juventus", "111"),
    "inter milan": ("Inter Milan", "110"),
    "ac milan": ("AC Milan", "103"),
    "napoli": ("Napoli", "114"),
    "roma": ("AS Roma", "104"),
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

# Star players, legends, and managers -> (Wikipedia slug, fallback club key)
PERSON_INFO_MAP: dict[str, tuple[str, str | None]] = {
    "ronaldo nazario": ("Ronaldo_(Brazilian_footballer)", "real madrid"),
    "r9": ("Ronaldo_(Brazilian_footballer)", "brazil"),
    "cristiano ronaldo": ("Cristiano_Ronaldo", "al nassr"),
    "cr7": ("Cristiano_Ronaldo", "al nassr"),
    "ronaldo": ("Cristiano_Ronaldo", "al nassr"),
    "lionel messi": ("Lionel_Messi", "inter miami"),
    "messi": ("Lionel_Messi", "inter miami"),
    "neymar": ("Neymar", "brazil"),
    "kylian mbappe": ("Kylian_Mbapp%C3%A9", "real madrid"),
    "mbappe": ("Kylian_Mbapp%C3%A9", "real madrid"),
    "erling haaland": ("Erling_Haaland", "manchester city"),
    "haaland": ("Erling_Haaland", "manchester city"),
    "lamine yamal": ("Lamine_Yamal", "barcelona"),
    "yamal": ("Lamine_Yamal", "barcelona"),
    "vinicius": ("Vin%C3%ADcius_J%C3%BAnior", "real madrid"),
    "bellingham": ("Jude_Bellingham", "real madrid"),
    "salah": ("Mohamed_Salah", "liverpool"),
    "mohamed salah": ("Mohamed_Salah", "liverpool"),
    "raphinha": ("Raphinha_(footballer,_born_1996)", "barcelona"),
    "harry kane": ("Harry_Kane", "bayern munich"),
    "kane": ("Harry_Kane", "bayern munich"),
    "cole palmer": ("Cole_Palmer", "chelsea"),
    "palmer": ("Cole_Palmer", "chelsea"),
    "bukayo saka": ("Bukayo_Saka", "arsenal"),
    "saka": ("Bukayo_Saka", "arsenal"),
    "rodri": ("Rodri_(footballer,_born_1996)", "manchester city"),
    "pedri": ("Pedri", "barcelona"),
    "lewandowski": ("Robert_Lewandowski", "barcelona"),
    "musiala": ("Jamal_Musiala", "bayern munich"),
    "wirtz": ("Florian_Wirtz", "bayer leverkusen"),
    "richarlison": ("Richarlison", "tottenham"),
    "ronaldinho": ("Ronaldinho", "barcelona"),
    "maradona": ("Diego_Maradona", "argentina"),
    "pele": ("Pel%C3%A9", "brazil"),
    "zidane": ("Zinedine_Zidane", "real madrid"),
    "guardiola": ("Pep_Guardiola", "manchester city"),
    "pep guardiola": ("Pep_Guardiola", "manchester city"),
    "hansi flick": ("Hansi_Flick", "barcelona"),
    "flick": ("Hansi_Flick", "barcelona"),
    "arteta": ("Mikel_Arteta", "arsenal"),
    "arne slot": ("Arne_Slot", "liverpool"),
    "slot": ("Arne_Slot", "liverpool"),
    "ancelotti": ("Carlo_Ancelotti", "real madrid"),
    "xabi alonso": ("Xabi_Alonso", "bayer leverkusen"),
    "amorim": ("Ruben_Amorim", "manchester united"),
    "mourinho": ("Jos%C3%A9_Mourinho", None),
    "luis enrique": ("Luis_Enrique", "psg"),
    "klopp": ("J%C3%BCrgen_Klopp", "liverpool"),
    "maresca": ("Enzo_Maresca", "chelsea"),
    "pochettino": ("Mauricio_Pochettino", "manchester united"),
    "emery": ("Unai_Emery", "aston villa"),
    "unai emery": ("Unai_Emery", "aston villa"),
    "de zerbi": ("Roberto_De_Zerbi", "tottenham"),
    "lampard": ("Frank_Lampard", "chelsea"),
    "rooney": ("Wayne_Rooney", "manchester united"),
    "balde": ("Alejandro_Balde", "barcelona"),
    "alejandro balde": ("Alejandro_Balde", "barcelona"),
    "gavi": ("Gavi_(footballer)", "barcelona"),
    "bruno fernandes": ("Bruno_Fernandes", "manchester united"),
    "fernandes": ("Bruno_Fernandes", "manchester united"),
    "rashford": ("Marcus_Rashford", "manchester united"),
    "donnarumma": ("Gianluigi_Donnarumma", "manchester city"),
    "szoboszlai": ("Dominik_Szoboszlai", "liverpool"),
    "alexander-arnold": ("Trent_Alexander-Arnold", "liverpool"),
    "van dijk": ("Virgil_van_Dijk", "liverpool"),
    "alisson": ("Alisson_Becker", "liverpool"),
    "courtois": ("Thibaut_Courtois", "real madrid"),
    "isak": ("Alexander_Isak", "newcastle"),
    "gyokeres": ("Viktor_Gy%C3%B6keres", "arsenal"),
    "odegaard": ("Martin_%C3%98degaard", "arsenal"),
    "rice": ("Declan_Rice", "arsenal"),
    "pulisic": ("Christian_Pulisic", "ac milan"),
    "modric": ("Luka_Modri%C4%87", "real madrid"),
    "dembele": ("Ousmane_Demb%C3%A9l%C3%A9", "psg"),
    "nuno mendes": ("Nuno_Mendes_(footballer,_born_2002)", "psg"),
}


def _contains_key(text: str, key: str) -> bool:
    esc = re.escape(key)
    return bool(re.search(rf"(?<![a-z0-9]){esc}(?![a-z0-9])", text))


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


def _fetch_wiki_portrait_url(slug: str) -> str | None:
    try:
        url = f"https://en.wikipedia.org/api/rest_v1/page/summary/{slug}"
        req = urllib.request.Request(url, headers=HEADERS)
        with urllib.request.urlopen(req, timeout=8) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        src = (data.get("originalimage") or data.get("thumbnail") or {}).get("source")
        if src and not src.lower().endswith(".svg"):
            return src
    except Exception:
        pass
    return None


def fetch_player_portrait(
    name: str,
    out_path: Path,
    headshot_url: str | None = None,
    athlete_id: str | None = None,
) -> Path | None:
    """Download a player/manager portrait, preferring official ESPN cutouts before Wikipedia fallback."""
    candidates: list[str] = []
    if headshot_url:
        candidates.append(headshot_url)
    if athlete_id:
        espn_hs = f"https://a.espncdn.com/i/headshots/soccer/players/full/{athlete_id}.png"
        if espn_hs not in candidates:
            candidates.append(espn_hs)

    clean_n = clean_text(name)
    if clean_n:
        wiki_src = None
        slug_direct = urllib.parse.quote(clean_n.replace(" ", "_"))
        wiki_src = _fetch_wiki_portrait_url(slug_direct)
        if not wiki_src:
            try:
                q = urllib.parse.quote(f"{clean_n} footballer")
                s_url = f"https://en.wikipedia.org/w/api.php?action=opensearch&search={q}&limit=2&namespace=0&format=json"
                req = urllib.request.Request(s_url, headers=HEADERS)
                with urllib.request.urlopen(req, timeout=6) as resp:
                    res = json.loads(resp.read().decode("utf-8"))
                titles = res[1] if len(res) > 1 else []
                for t in titles:
                    wiki_src = _fetch_wiki_portrait_url(urllib.parse.quote(t.replace(" ", "_")))
                    if wiki_src:
                        break
            except Exception:
                pass
        if wiki_src:
            candidates.append(wiki_src)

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


def resolve_story_assets(title: str, summary: str = "") -> dict:
    """Detect primary club crest and up to 2 player/legend/manager portrait URLs from story text."""
    title_low = clean_text(title).lower()
    full_low = f"{title_low} {clean_text(summary).lower()}"

    club_name = None
    club_id = None
    # Prefer longest matching club key in title first, then full text
    for scope in (title_low, full_low):
        for key in sorted(TEAM_CREST_MAP.keys(), key=len, reverse=True):
            if _contains_key(scope, key):
                club_name, club_id = TEAM_CREST_MAP[key]
                break
        if club_id:
            break

    portrait_urls: list[str] = []
    seen_slugs: set[str] = set()
    fallback_club_key = None
    for scope in (title_low, full_low):
        for pkey in sorted(PERSON_INFO_MAP.keys(), key=len, reverse=True):
            if _contains_key(scope, pkey):
                wiki_slug, fb_club = PERSON_INFO_MAP[pkey]
                if wiki_slug in seen_slugs:
                    continue
                seen_slugs.add(wiki_slug)
                if not fallback_club_key and fb_club:
                    fallback_club_key = fb_club
                p_url = _fetch_wiki_portrait_url(wiki_slug)
                if p_url and p_url not in portrait_urls:
                    portrait_urls.append(p_url)
                if len(portrait_urls) >= 2:
                    break
        if len(portrait_urls) >= 2:
            break

    # If article only mentioned a player/manager (e.g. Lamine Yamal or Flick), resolve their club crest
    if not club_id and fallback_club_key and fallback_club_key in TEAM_CREST_MAP:
        club_name, club_id = TEAM_CREST_MAP[fallback_club_key]

    crest_path = None
    if club_id:
        crest_path = download_crest(espn_crest_url(club_id), Path("matchwire_crest.png"))

    inset_path = None
    if len(portrait_urls) >= 2:
        inset_path = download_crest(portrait_urls[1], Path("matchwire_inset_portrait.png"))

    return {
        "club_name": club_name,
        "club_id": club_id,
        "crest_path": str(crest_path) if crest_path else None,
        "portrait_url": portrait_urls[0] if portrait_urls else None,
        "secondary_portrait_url": portrait_urls[1] if len(portrait_urls) >= 2 else None,
        "inset_portrait_path": str(inset_path) if inset_path else None,
    }
