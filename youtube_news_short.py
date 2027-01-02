import asyncio
import html
import json
import re
import subprocess
import sys
import urllib.request
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin

import feedparser
from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps

from news_filter import (
    clean_text,
    classify_story,
    evaluate_main_football_news,
    MAJOR_CLUBS,
    MAJOR_FIGURES,
)
from media_assets import (
    resolve_story_assets,
    download_crest,
    espn_crest_url,
    fetch_player_portrait,
    is_clean_photo_url,
    strip_accents,
    PERSON_INFO_MAP,
)

# ==========================================
# MATCHWIRE — STUDIO BROADCAST v4 (STORYTELLER)
# ==========================================

WIDTH = 1080
HEIGHT = 1920
FPS = 30
XFADE_DUR = 0.35

TTS_VOICES = ("en-US-AndrewNeural", "en-US-BrianNeural", "en-GB-RyanNeural")
TTS_RATE = "+0%"

OUTPUT = "matchwire_news_short.mp4"
BGM_PATH = Path(__file__).resolve().parent / "music" / "matchwire_bgm.mp3"
LOGO_PATH = Path(__file__).resolve().parent / "assets" / "matchwire_logo.png"

FEEDS = [
    ("BBC Sport", "https://feeds.bbci.co.uk/sport/football/rss.xml"),
    ("ESPN", "https://www.espn.com/espn/rss/soccer/news"),
    ("Sky Sports Football", "https://www.skysports.com/rss/12040"),
    ("The Guardian", "https://www.theguardian.com/football/rss"),
    ("90min", "https://www.90min.com/posts.rss"),
    ("Football Italia", "https://football-italia.net/feed/"),
    ("Football Espana", "https://www.football-espana.net/feed"),
    ("Bulinews", "https://bulinews.com/rss.xml"),
    ("TalkSport Football", "https://talksport.com/football/feed/"),
    ("Football365", "https://www.football365.com/feed"),
    ("SoccerNews", "https://www.soccernews.com/feed"),
]

BROWSER_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
}

FONT_PATHS = {
    "black": [
        "/usr/share/fonts/truetype/noto/NotoSans-Black.ttf",
        "/usr/share/fonts/truetype/noto/NotoSans-ExtraBold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    ],
    "condensed": [
        "/usr/share/fonts/truetype/noto/NotoSans-CondensedBold.ttf",
        "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    ],
    "bold": [
        "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    ],
    "semibold": [
        "/usr/share/fonts/truetype/noto/NotoSans-SemiBold.ttf",
        "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    ],
    "medium": [
        "/usr/share/fonts/truetype/noto/NotoSans-Medium.ttf",
        "/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ],
}

BOILERPLATE_PATTERNS = (
    "cookie",
    "privacy policy",
    "sign up",
    "newsletter",
    "subscribe",
    "follow us",
    "read more",
    "advertisement",
    "all rights reserved",
    "photograph:",
    "getty images",
    "reuters",
    "pa media",
    "related:",
    "listen to",
    "watch:",
    "javascript",
    "download the",
    "bbc sport app",
    "comments can not be loaded",
    "last updated",
    "published",
    "document.getelementby",
    "setattribute",
    "comment *",
    "your email address will not",
    "save my name",
    "required fields are marked",
    "leave a reply",
    "ak_js",
)

HIGHLIGHT_ENTITIES = {w.lower() for w in (MAJOR_CLUBS + MAJOR_FIGURES)}


def load_font(weight: str, size: int) -> ImageFont.FreeTypeFont:
    for path in FONT_PATHS.get(weight, FONT_PATHS["medium"]):
        if Path(path).exists():
            return ImageFont.truetype(path, size)
    return ImageFont.load_default()


# ==========================================
# FULL ARTICLE EXTRACTION (HTML + ESPN API)
# ==========================================

class _ArticleHTMLParser(HTMLParser):
    """Extract meta tags, JSON-LD, article body images (with alt text), and <p> paragraphs."""

    def __init__(self):
        super().__init__()
        self.meta: dict[str, str] = {}
        self.paragraphs: list[str] = []
        self.images: list[tuple[str, str, bool]] = []
        self.json_ld: list[str] = []
        self._in_p = False
        self._in_ld = False
        self._in_skip = 0
        self._in_article = 0
        self._buf: list[str] = []

    def handle_starttag(self, tag, attrs):
        tag = tag.lower()
        attr_map = {k.lower(): (v or "") for k, v in attrs}

        if tag == "meta":
            key = (attr_map.get("property") or attr_map.get("name") or "").lower().strip()
            content = attr_map.get("content", "").strip()
            if key and content and key not in self.meta:
                self.meta[key] = html.unescape(content)
            return

        if tag in ("article", "main"):
            self._in_article += 1

        if tag == "img" and self._in_skip == 0:
            src = (attr_map.get("src") or attr_map.get("data-src") or "").strip()
            alt = clean_text(html.unescape(attr_map.get("alt") or ""))
            try:
                w_attr = int(attr_map.get("width") or 0)
                h_attr = int(attr_map.get("height") or 0)
            except Exception:
                w_attr, h_attr = 0, 0
            if (w_attr and w_attr < 280) or (h_attr and h_attr < 180):
                return
            if src:
                self.images.append((html.unescape(src), alt, self._in_article > 0))
            return

        if tag in ("nav", "header", "footer", "aside", "script", "style", "noscript", "figcaption", "form", "textarea", "button", "select", "label"):
            if tag == "script" and "ld+json" in attr_map.get("type", "").lower():
                self._in_ld = True
                self._buf = []
            else:
                self._in_skip += 1
            return

        if tag == "p" and self._in_skip == 0:
            self._in_p = True
            self._buf = []

    def handle_endtag(self, tag):
        tag = tag.lower()
        if tag in ("article", "main") and self._in_article > 0:
            self._in_article -= 1
        if tag in ("nav", "header", "footer", "aside", "script", "style", "noscript", "figcaption", "form", "textarea", "button", "select", "label"):
            if tag == "script" and self._in_ld:
                raw = "".join(self._buf).strip()
                if raw:
                    self.json_ld.append(raw)
                self._in_ld = False
                self._buf = []
            elif self._in_skip > 0:
                self._in_skip -= 1
            return

        if tag == "p" and self._in_p:
            text = clean_text("".join(self._buf))
            if text:
                self.paragraphs.append(text)
            self._in_p = False
            self._buf = []

    def handle_data(self, data):
        if (self._in_p and self._in_skip == 0) or self._in_ld:
            self._buf.append(data)


def _is_valid_paragraph(text: str, title: str) -> bool:
    if len(text) < 40 or len(text) > 550:
        return False
    if text.count("|") >= 2:
        return False
    lower = text.lower()
    if any(pat in lower for pat in BOILERPLATE_PATTERNS) or any(nav in lower for nav in ("live scores", "top scorers", "mail us", "premier league table")):
        return False
    if "{" in text or ");" in text or "=>" in text or "document." in lower:
        return False
    if lower.strip(" .:-") == title.lower().strip(" .:-"):
        return False
    return True


def _image_dedup_key(url: str) -> str:
    low = url.lower()
    bm = re.search(r"bing\.com/th\?id=([^&]+)", low)
    if bm:
        return bm.group(1)
    # Collapse different WordPress/CDN sizes of same photo (e.g. -190x125.jpg vs .jpg)
    clean_path = low.split("?")[0]
    clean_path = re.sub(r"-\d{2,4}x\d{2,4}(?:-[a-z0-9]+)?(?=\.(?:jpg|jpeg|png|webp)$)", "", clean_path)
    m = re.search(r"([a-f0-9-]{16,})", clean_path)
    if m:
        return m.group(1)
    return clean_path.rsplit("/", 1)[-1]


def _is_good_image_url(url: str) -> bool:
    return is_clean_photo_url(url)


def _extract_json_ld_fields(json_blobs: list[str]) -> tuple[list[str], str | None]:
    images: list[str] = []
    desc = None
    for blob in json_blobs:
        try:
            data = json.loads(blob)
        except Exception:
            continue
        items = data if isinstance(data, list) else [data]
        for item in items:
            if not isinstance(item, dict):
                continue
            if not desc and isinstance(item.get("description"), str):
                desc = clean_text(item["description"])
            img = item.get("image")
            if isinstance(img, str):
                images.append(html.unescape(img.strip()))
            elif isinstance(img, dict) and isinstance(img.get("url"), str):
                images.append(html.unescape(img["url"].strip()))
            elif isinstance(img, list):
                for entry in img:
                    if isinstance(entry, str):
                        images.append(html.unescape(entry.strip()))
                    elif isinstance(entry, dict) and isinstance(entry.get("url"), str):
                        images.append(html.unescape(entry["url"].strip()))
    return images, desc


def _fetch_espn_full_article(article_url: str, title: str) -> dict:
    """Fetch complete ESPN article body + multiple images via ESPN content/site APIs."""
    out = {"images": [], "paragraphs": []}
    id_match = re.search(r"/id/(\d+)", article_url or "")
    story_id = id_match.group(1) if id_match else None

    if story_id:
        try:
            req = urllib.request.Request(
                f"https://content.core.api.espn.com/v1/sports/news/{story_id}",
                headers={"User-Agent": BROWSER_HEADERS["User-Agent"], "Accept": "application/json"},
            )
            with urllib.request.urlopen(req, timeout=10) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            headlines = data.get("headlines") or []
            if headlines:
                h = headlines[0]
                for im in h.get("images") or []:
                    u = im.get("url")
                    if u and _is_good_image_url(u):
                        out["images"].append(u)
                story_html = h.get("story") or ""
                if story_html:
                    p = _ArticleHTMLParser()
                    p.feed(story_html)
                    out["paragraphs"] = [para for para in p.paragraphs if _is_valid_paragraph(para, title)]
                desc = clean_text(h.get("description") or "")
                if desc and not out["paragraphs"]:
                    out["paragraphs"] = [desc]
                if out["paragraphs"] or out["images"]:
                    return out
        except Exception:
            pass

    # Secondary fallback via site API list
    norm_target = clean_text(title).lower()
    try:
        req = urllib.request.Request(
            "https://site.api.espn.com/apis/site/v2/sports/soccer/all/news?limit=50",
            headers={"User-Agent": BROWSER_HEADERS["User-Agent"], "Accept": "application/json"},
        )
        with urllib.request.urlopen(req, timeout=10) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        for item in data.get("articles", []):
            web_url = ((item.get("links") or {}).get("web") or {}).get("href", "")
            headline = clean_text(item.get("headline", "")).lower()
            if not ((story_id and story_id in web_url) or (norm_target and norm_target == headline)):
                continue
            for im in item.get("images") or []:
                u = im.get("url")
                if u and _is_good_image_url(u):
                    out["images"].append(u)
            desc = clean_text(item.get("description", ""))
            if desc:
                out["paragraphs"].append(desc)
            return out
    except Exception:
        pass
    return out


def fetch_article_details(article_url: str, title: str) -> dict:
    """Fetch complete article paragraphs + verified meta/article images with alt labels."""
    result: dict = {"images": [], "meta_images": [], "inline_images": [], "image_alts": {}, "paragraphs": []}
    if not article_url:
        return result

    raw_html = ""
    if "espn." not in article_url.lower():
        try:
            req = urllib.request.Request(article_url, headers=BROWSER_HEADERS)
            with urllib.request.urlopen(req, timeout=12) as resp:
                if getattr(resp, "status", 200) == 200:
                    raw_html = resp.read(1_800_000).decode("utf-8", errors="ignore")
        except Exception as exc:
            print(f"⚠️ Article page fetch skipped: {exc}")

    seen_img_keys: set[str] = set()

    def _add_image(u: str, bucket: str = "meta", alt: str = ""):
        if not u:
            return
        if u.startswith("//"):
            u = "https:" + u
        elif u.startswith("/"):
            u = urljoin(article_url, u)
        u = html.unescape(u.strip())
        if not _is_good_image_url(u):
            return
        k = _image_dedup_key(u)
        if k not in seen_img_keys:
            seen_img_keys.add(k)
            result["images"].append(u)
            if bucket == "meta":
                result["meta_images"].append(u)
            else:
                result["inline_images"].append(u)
            if alt:
                result["image_alts"][u] = alt

    if raw_html:
        parser = _ArticleHTMLParser()
        try:
            parser.feed(raw_html)
        except Exception:
            pass

        ld_imgs, ld_desc = _extract_json_ld_fields(parser.json_ld)
        for key in ("og:image:secure_url", "og:image", "twitter:image", "twitter:image:src"):
            _add_image(parser.meta.get(key, ""), bucket="meta")
        for u in ld_imgs:
            _add_image(u, bucket="meta")
        # Only pull inline <img> from inside <article>/<main> (avoids sidebar related-post thumbnails)
        article_imgs = [(u, alt) for (u, alt, in_art) in parser.images if in_art]
        if not article_imgs and not result["meta_images"]:
            article_imgs = [(u, alt) for (u, alt, _) in parser.images]
        for u, alt in article_imgs:
            _add_image(u, bucket="inline", alt=alt)
            if len(result["images"]) >= 4:
                break

        meta_desc = clean_text(
            parser.meta.get("og:description")
            or parser.meta.get("description")
            or parser.meta.get("twitter:description")
            or ld_desc
            or ""
        )

        paras: list[str] = []
        for p_text in parser.paragraphs[:30]:
            if _is_valid_paragraph(p_text, title):
                paras.append(p_text)
        if not paras and _is_valid_paragraph(meta_desc, title):
            paras.append(meta_desc)
        result["paragraphs"] = paras

    if "espn." in article_url.lower() or not result["paragraphs"]:
        espn_info = _fetch_espn_full_article(article_url, title)
        for idx_im, u in enumerate(espn_info.get("images", [])):
            _add_image(u, bucket="meta" if idx_im == 0 else "inline")
        if not result["paragraphs"] and espn_info.get("paragraphs"):
            result["paragraphs"] = espn_info["paragraphs"]

    return result


# ==========================================
# FULL NEWS CONDENSED STORYTELLER (RAF TALKS STYLE)
# ==========================================

def _token_similarity(a: str, b: str) -> float:
    ta = {w for w in re.findall(r"[a-z0-9]+", a.lower()) if len(w) > 3}
    tb = {w for w in re.findall(r"[a-z0-9]+", b.lower()) if len(w) > 3}
    if not ta or not tb:
        return 0.0
    return len(ta & tb) / len(ta | tb)


def _trim_sentence(text: str, max_chars: int = 185) -> str:
    text = clean_text(text)
    if len(text) <= max_chars:
        return text if text.endswith((".", "!", "?")) else text.rstrip(" ,;:-") + "."
    head = text[:max_chars]
    # Prefer ending cleanly at a full sentence or clause boundary instead of mid-phrase ellipsis
    for sep in (". ", "; ", " — ", " - ", ", "):
        pos = head.rfind(sep)
        if pos >= int(max_chars * 0.58):
            chunk = head[:pos].rstrip(" ,;:-")
            return chunk + ("." if sep != ". " else ".")
    cut = text[: max_chars - 1].rsplit(" ", 1)[0].rstrip(" ,;:-")
    return cut + "..."


def _score_sentence(sentence: str, idx: int) -> int:
    low = sentence.lower()
    score = 0
    if idx <= 2:
        score += 4
    if re.search(r"(\d+|£|€|\$|million|billion|percent|%)", low):
        score += 4
    if any(q in sentence for q in ('"', "“", "”", "'said", "said ", "added", "confirmed", "revealed", "insisted")):
        score += 3
    if any(k in low for k in ("contract", "deal", "fee", "loan", "injury", "return", "goal", "goals", "win", "defeat", "semi-final", "final", "table", "title", "january", "summer", "next", "season", "manager")):
        score += 2
    if 55 <= len(sentence) <= 175:
        score += 2
    return score


def _beat_labels_for_category(badge: str) -> tuple[str, str, str, str]:
    if "TRANSFER" in badge:
        return "THE DEAL", "KEY DETAILS", "THE IMPACT", "Smart move or risky signing?"
    if "INJURY" in badge:
        return "THE UPDATE", "RECOVERY TIMELINE", "SQUAD IMPACT", "How big a miss is this?"
    if "MANAGER" in badge:
        return "THE NEWS", "INSIDE DETAILS", "WHAT'S NEXT", "Right call by the club?"
    if "MATCH" in badge:
        return "WHAT HAPPENED", "KEY MOMENT", "THE BIG PICTURE", "Fair result? Drop your take!"
    return "THE STORY", "KEY DETAILS", "WHAT IT MEANS", "What do you think? Comment below!"


def build_story_beats(article: dict) -> dict:
    """Distill full article into fast-paced Hook + 3 Story Beats + Debate Outro."""
    title = clean_text(article["title"])
    source = clean_text(article["source"])
    cls = article["classification"]
    badge = cls["badge"]
    paragraphs = article.get("paragraphs") or []

    # Flatten clean sentences from the full article
    all_sentences: list[str] = []
    for para in paragraphs:
        for s in re.split(r"(?<=[.!?])\s+", clean_text(para)):
            if 38 <= len(s) <= 230 and not any(b in s.lower() for b in BOILERPLATE_PATTERNS):
                all_sentences.append(s)

    selected: list[str] = []
    if all_sentences:
        # Always include the lead sentence first
        lead = all_sentences[0]
        selected.append(lead)

        # Rank remaining sentences across the article for numbers, quotes, and next-step context
        ranked = sorted(
            enumerate(all_sentences[1:], start=1),
            key=lambda item: _score_sentence(item[1], item[0]),
            reverse=True,
        )
        picked_indices = [0]
        for orig_idx, sent in ranked:
            if any(_token_similarity(sent, prev) >= 0.42 for prev in selected):
                continue
            selected.append(sent)
            picked_indices.append(orig_idx)
            if len(selected) >= 3:
                break

        # Order selected beats chronologically as they appear in the article
        ordered_pairs = sorted(zip(picked_indices, selected), key=lambda x: x[0])
        selected = [_trim_sentence(s, 185) for _, s in ordered_pairs]
    elif article.get("summary"):
        selected = [_trim_sentence(article["summary"], 185)]
    else:
        selected = [f"{source} has broken major football news regarding this developing story."]

    l1, l2, l3, debate_q = _beat_labels_for_category(badge)
    beat_labels = [l1, l2, l3]

    # Build spoken Hook (Beat 0)
    hook_prefix = {
        "TRANSFER UPDATE": "Big transfer news.",
        "MATCH REPORT": "Full-time football update.",
        "INJURY & TEAM NEWS": "Major team news just in.",
        "MANAGERIAL NEWS": "Breaking managerial news.",
    }.get(badge, "Latest football news.")

    beats = [
        {
            "kind": "hook",
            "label": badge,
            "text": title,
            "speech": f"{hook_prefix} {_clean_for_speech(title)}.",
        }
    ]

    for idx, sent in enumerate(selected[:3]):
        beats.append({
            "kind": "story",
            "step": idx + 1,
            "total_steps": len(selected[:3]),
            "label": beat_labels[idx],
            "text": sent,
            "speech": _clean_for_speech(sent),
        })

    beats.append({
        "kind": "outro",
        "label": "JOIN THE DEBATE",
        "text": debate_q,
        "speech": f"{_clean_for_speech(debate_q)} Follow Matchwire for daily football updates.",
    })

    return {
        "beats": beats,
        "summary": selected[0],
        "bullets": selected,
        "debate_question": debate_q,
    }


def _download_images(urls: list[str], referer: str, accent: tuple[int, int, int]) -> list[Path]:
    saved: list[Path] = []
    seen_keys: set[str] = set()
    for idx, url in enumerate(urls[:9]):
        k = _image_dedup_key(url)
        if k in seen_keys:
            continue
        seen_keys.add(k)
        try:
            low_u = url.lower()
            is_wiki_or_cdn = any(h in low_u for h in ("wikimedia.org", "wikipedia.org", "espncdn.com", "bing.com"))
            headers = {
                "User-Agent": (
                    "MatchwireFootballBot/1.0 (https://github.com/darkjackerdj-dot/matchwire)"
                    if any(h in low_u for h in ("wikimedia.org", "wikipedia.org"))
                    else BROWSER_HEADERS["User-Agent"]
                ),
                "Accept": "image/avif,image/webp,image/jpeg,image/png,*/*",
            }
            if referer and not is_wiki_or_cdn:
                headers["Referer"] = referer
            req = urllib.request.Request(url, headers=headers)
            with urllib.request.urlopen(req, timeout=12) as resp:
                ctype = (resp.headers.get("Content-Type") or "").lower()
                if ctype and not ctype.startswith("image/"):
                    continue
                data = resp.read(10 * 1024 * 1024)

            out_path = Path(f"matchwire_src_{len(saved)}.jpg")
            out_path.write_bytes(data)
            with Image.open(out_path) as im:
                rgb = im.convert("RGB")
                w, h = rgb.size
                ratio = w / float(max(1, h))
                if w < 380 or h < 220 or not (0.38 <= ratio <= 2.8):
                    out_path.unlink(missing_ok=True)
                    continue
                rgb.save(out_path, "JPEG", quality=92)
            saved.append(out_path)
            if len(saved) >= 3:
                break
        except Exception:
            continue

    if not saved:
        saved.append(_build_stadium_fallback(accent))
        print("🏟️ Using procedural stadium backdrop.")
    else:
        print(f"🖼️ Loaded {len(saved)} high-resolution article photo(s).")
    return saved


def _build_stadium_fallback(accent: tuple[int, int, int]) -> Path:
    img = Image.new("RGB", (WIDTH, HEIGHT), (8, 13, 22))
    glow = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
    gdraw = ImageDraw.Draw(glow)
    gdraw.ellipse((140, -180, 940, 680), fill=(*accent, 65))
    gdraw.ellipse((240, 260, 840, 920), fill=(16, 85, 70, 50))
    glow = glow.filter(ImageFilter.GaussianBlur(95))
    img = Image.alpha_composite(img.convert("RGBA"), glow).convert("RGB")

    pdraw = ImageDraw.Draw(img, "RGBA")
    line_col = (255, 255, 255, 24)
    pdraw.rectangle((80, 180, WIDTH - 80, 1280), outline=line_col, width=3)
    pdraw.line((80, 730, WIDTH - 80, 730), fill=line_col, width=3)
    pdraw.ellipse((390, 580, 690, 880), outline=line_col, width=3)

    out_path = Path("matchwire_src_0.jpg")
    img.save(out_path, "JPEG", quality=92)
    return out_path


def _url_text_signature(url: str, alt: str = "") -> str:
    slug = url.split("?")[0].rsplit("/", 1)[-1]
    return strip_accents(f"{slug} {alt}").lower().replace("-", " ").replace("_", " ")


def _url_mentions_person(url: str, alt: str, full_name: str) -> bool:
    sig = _url_text_signature(url, alt)
    parts = [w for w in strip_accents(full_name).lower().split() if len(w) >= 4]
    return any(re.search(rf"(?<![a-z]){re.escape(w)}(?![a-z])", sig) for w in parts)


def _url_mentions_unrelated_star(url: str, alt: str, story_text_norm: str) -> bool:
    sig = _url_text_signature(url, alt)
    for k in PERSON_INFO_MAP:
        toks = [w for w in strip_accents(k).lower().split() if len(w) >= 5]
        for tok in toks:
            if re.search(rf"(?<![a-z]){re.escape(tok)}(?![a-z])", sig):
                if not re.search(rf"(?<![a-z]){re.escape(tok)}(?![a-z])", story_text_norm):
                    return True
    return False


def enrich_article(article: dict) -> dict:
    enriched = dict(article)
    title = clean_text(enriched.get("title", ""))
    link = enriched.get("link", "")

    details = fetch_article_details(link, title)
    paragraphs = details.get("paragraphs") or []
    existing_summary = clean_text(enriched.get("summary", ""))
    if existing_summary and not paragraphs:
        paragraphs = [existing_summary]
    enriched["paragraphs"] = paragraphs

    classification = classify_story(title, " ".join(paragraphs[:2]) or existing_summary)
    enriched["classification"] = classification

    story_assets = resolve_story_assets(
        title,
        existing_summary,
        paragraphs=paragraphs,
    )
    enriched["_story_assets"] = story_assets

    people = story_assets.get("people") or []
    person_photos = list(story_assets.get("person_photos") or [])
    news_photos = list(story_assets.get("news_photos") or [])
    image_alts = details.get("image_alts") or {}
    story_text_norm = strip_accents(f"{title} {existing_summary} {' '.join(paragraphs[:3])}").lower()

    clean_meta_urls: list[str] = []
    for u in details.get("meta_images") or []:
        if _is_good_image_url(u) and not _url_mentions_unrelated_star(u, image_alts.get(u, ""), story_text_norm):
            clean_meta_urls.append(u)

    rss_image = enriched.get("image")
    if rss_image:
        rss_clean = html.unescape(str(rss_image).strip())
        if _is_good_image_url(rss_clean) and not _url_mentions_unrelated_star(rss_clean, "", story_text_norm):
            if rss_clean not in clean_meta_urls:
                clean_meta_urls.append(rss_clean)

    clean_inline_urls: list[str] = []
    for u in details.get("inline_images") or []:
        if _is_good_image_url(u) and not _url_mentions_unrelated_star(u, image_alts.get(u, ""), story_text_norm):
            if u not in clean_meta_urls:
                clean_inline_urls.append(u)

    candidate_urls: list[str] = []

    def _push_unique(urls_list: list[str]):
        seen_k = {_image_dedup_key(x) for x in candidate_urls}
        for u in urls_list:
            k = _image_dedup_key(u)
            if k not in seen_k:
                seen_k.add(k)
                candidate_urls.append(u)

    # Prioritize verified full-name player/manager photos when a person is the story focus
    primary_person = people[0] if people else None
    has_headline_person = bool(primary_person and (primary_person.get("in_title") or len(people) == 1))

    if has_headline_person and person_photos:
        primary_name = primary_person["full_name"]
        matching_article_hero = [
            u for u in clean_meta_urls
            if _url_mentions_person(u, image_alts.get(u, ""), primary_name)
        ]
        if matching_article_hero:
            # Article already provides a verified photo naming this exact player (e.g. Luka-Modric-warm-up-1.jpg)
            _push_unique(matching_article_hero)
            _push_unique(person_photos)
            _push_unique(news_photos)
            _push_unique(clean_meta_urls)
        else:
            # Generic / opaque / mismatching article image -> use verified full-name online photo FIRST
            _push_unique(person_photos)
            _push_unique(news_photos)
            _push_unique(clean_meta_urls)
            _push_unique(clean_inline_urls)
    else:
        # Club / multi-player / league story: verified news hero + news-matching online photos + extracted stars
        _push_unique(clean_meta_urls)
        _push_unique(news_photos)
        _push_unique(person_photos)
        _push_unique(clean_inline_urls)

    if people:
        print(f"🧑 Resolved full-name entities: {[p['full_name'] for p in people]}")

    story_plan = build_story_beats(enriched)
    enriched.update(story_plan)
    enriched["_image_paths"] = [str(p) for p in _download_images(candidate_urls, link, classification["accent"])]
    return enriched


# ==========================================
# RSS STANDALONE FALLBACK MODE
# ==========================================

def extract_entry_image(entry) -> str | None:
    def clean_url(value):
        if not value:
            return None
        value = html.unescape(str(value)).strip()
        if value.startswith("//"):
            value = "https:" + value
        return value

    for field in ("media_content", "media_thumbnail", "image"):
        val = entry.get(field)
        if isinstance(val, list) and val and isinstance(val[0], dict):
            url = clean_url(val[0].get("url") or val[0].get("href"))
            if url:
                return url
        elif isinstance(val, dict):
            url = clean_url(val.get("url") or val.get("href"))
            if url:
                return url

    for item in entry.get("links") or []:
        if isinstance(item, dict) and str(item.get("type", "")).startswith("image/"):
            url = clean_url(item.get("href"))
            if url:
                return url
    return None


def get_latest_news() -> dict:
    articles = []
    print("📰 Checking Matchwire RSS sources...")

    for source, url in FEEDS:
        try:
            feed = feedparser.parse(url)
            for entry in feed.entries[:20]:
                title = clean_text(entry.get("title", ""))
                summary = clean_text(entry.get("summary", "") or entry.get("description", ""))
                link = entry.get("link", "")
                if not title or not link:
                    continue

                story = {
                    "source": source,
                    "title": title,
                    "summary": summary,
                    "link": link,
                    "published": entry.get("published") or entry.get("updated"),
                    "image": extract_entry_image(entry),
                }

                if "--skip-seen" in sys.argv:
                    seen_file = Path("youtube_seen.json")
                    if seen_file.exists():
                        try:
                            seen = json.loads(seen_file.read_text())
                        except Exception:
                            seen = []
                        if (title.lower() + "|" + link.strip()) in seen:
                            continue

                ok, score, _ = evaluate_main_football_news(story)
                if ok:
                    story["score"] = score
                    articles.append(story)
            print(f"   ✅ {source}")
        except Exception as exc:
            print(f"   ⚠️ {source}: {exc}")

    if not articles:
        raise RuntimeError("No suitable main football news found.")

    articles.sort(key=lambda a: a["score"], reverse=True)
    selected = articles[0]
    print(f"   🎯 Selected main story (score={selected['score']})")
    return selected


# ==========================================
# SPORTS ANCHOR VOICEOVER (EDGE-TTS)
# ==========================================

def _clean_for_speech(text: str) -> str:
    text = clean_text(text)
    # Remove parenthetical multi-currency conversions like ", (£10m, $13m)" so TTS flows naturally
    text = re.sub(r"\s*,?\s*\([^)]*[£€$][^)]*\)", "", text)
    # Expand currency shorthand into natural spoken words
    text = re.sub(r"€\s*(\d+(?:\.\d+)?)\s*m\b", r"\1 million euros", text, flags=re.I)
    text = re.sub(r"£\s*(\d+(?:\.\d+)?)\s*m\b", r"\1 million pounds", text, flags=re.I)
    text = re.sub(r"\$\s*(\d+(?:\.\d+)?)\s*m\b", r"\1 million dollars", text, flags=re.I)
    text = re.sub(r"€\s*(\d+(?:\.\d+)?)\s*(million|billion)\b", r"\1 \2 euros", text, flags=re.I)
    text = re.sub(r"£\s*(\d+(?:\.\d+)?)\s*(million|billion)\b", r"\1 \2 pounds", text, flags=re.I)
    text = re.sub(r"\$\s*(\d+(?:\.\d+)?)\s*(million|billion)\b", r"\1 \2 dollars", text, flags=re.I)
    text = re.sub(r"€\s*(\d+(?:\.\d+)?)", r"\1 euros", text)
    text = re.sub(r"£\s*(\d+(?:\.\d+)?)", r"\1 pounds", text)
    text = re.sub(r"\$\s*(\d+(?:\.\d+)?)", r"\1 dollars", text)

    replacements = (
        (r"\bvs\.?\b", "versus"),
        (r"\bv\b", "versus"),
        (r"\bMan Utd\b", "Manchester United"),
        (r"\bMan City\b", "Manchester City"),
        (r"\bSuper Lig\b", "Super League"),
        (r"\bU\.S\.\b", "US"),
        (r"\bEFL\b", "E F L"),
        (r"\bUWCL\b", "Women's Champions League"),
        (r"\bPSG\b", "P S G"),
        (r"\s*[-–—]\s*live\b", ""),
    )
    for pat, repl in replacements:
        text = re.sub(pat, repl, text, flags=re.I)
    text = text.replace('"', "").replace("“", "").replace("”", "")
    text = text.replace("—", ", ").replace("–", ", ").replace("...", ".")
    text = re.sub(r"\s+,", ",", text)
    return re.sub(r"\s+", " ", text).strip(" '\"‘’")


def _probe_duration(media_path: Path) -> float:
    out = subprocess.check_output(
        [
            "ffprobe",
            "-v", "error",
            "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1",
            str(media_path),
        ],
        text=True,
    ).strip()
    return float(out)


async def _synth_clip(text: str, out_path: Path, voice: str) -> None:
    import edge_tts

    comm = edge_tts.Communicate(text, voice, rate=TTS_RATE)
    await comm.save(str(out_path))


def generate_voiceover(beats: list[dict]) -> dict | None:
    """Synthesize clear studio narration per beat with automatic voice fallback."""
    paths = [Path(f"matchwire_vo_{i}.mp3") for i in range(len(beats))]
    try:
        import edge_tts  # noqa: F401
    except Exception as exc:
        print(f"⚠️ Voiceover skipped (edge-tts unavailable): {exc}")
        return None

    last_err = None
    for voice in TTS_VOICES:
        try:
            async def _run_all():
                for beat, path in zip(beats, paths):
                    await _synth_clip(beat["speech"], path, voice)

            asyncio.run(_run_all())
            durations = [_probe_duration(p) for p in paths]
            print(f"🎙️ Voice ready ({voice})")
            return {"paths": paths, "durations": durations, "speeches": [b["speech"] for b in beats]}
        except Exception as exc:
            last_err = exc
            print(f"⚠️ Voice {voice} failed ({exc}), trying fallback...")

    print(f"⚠️ All TTS voices failed (falling back to BGM only): {last_err}")
    return None


# ==========================================
# GRAPHICS & KINETIC CAPTION RENDERING
# ==========================================

def _wrap_for_pixel_width(draw: ImageDraw.ImageDraw, text: str, fnt: ImageFont.FreeTypeFont, max_width: int) -> list[str]:
    words = text.split()
    lines: list[str] = []
    current = ""
    for word in words:
        candidate = f"{current} {word}".strip()
        bbox = draw.textbbox((0, 0), candidate, font=fnt)
        if (bbox[2] - bbox[0]) <= max_width:
            current = candidate
        else:
            if current:
                lines.append(current)
            current = word
    if current:
        lines.append(current)
    return lines


def _fit_text_block(draw: ImageDraw.ImageDraw, text: str, weight: str, sizes: tuple[int, ...], max_width: int, max_lines: int):
    for size in sizes:
        fnt = load_font(weight, size)
        lines = _wrap_for_pixel_width(draw, text, fnt, max_width)
        if len(lines) <= max_lines:
            return fnt, lines, int(size * 1.24)
    fnt = load_font(weight, sizes[-1])
    lines = _wrap_for_pixel_width(draw, text, fnt, max_width)[:max_lines]
    return fnt, lines, int(sizes[-1] * 1.24)


def _is_highlight_word(word: str) -> bool:
    stripped = re.sub(r"('s|’s)$", "", word.lower())
    clean = re.sub(r"[^a-z0-9£€$%.-]", "", stripped)
    if not clean:
        return False
    if re.search(r"(\d|£|€|\$|%)", clean):
        return True
    if clean in HIGHLIGHT_ENTITIES:
        return True
    return False


def _draw_highlighted_lines(
    draw: ImageDraw.ImageDraw,
    x_start: int,
    y_start: int,
    lines: list[str],
    fnt: ImageFont.FreeTypeFont,
    line_step: int,
    base_color: tuple[int, int, int, int],
    highlight_color: tuple[int, int, int],
) -> int:
    """Draw multi-line text highlighting numbers, fees, scores, and club/star names."""
    space_w = draw.textbbox((0, 0), " ", font=fnt)[2]
    y = y_start
    for line in lines:
        x = x_start
        for word in line.split(" "):
            col = (*highlight_color, 255) if _is_highlight_word(word) else base_color
            draw.text((x + 2, y + 2), word, font=fnt, fill=(0, 0, 0, 175))
            draw.text((x, y), word, font=fnt, fill=col)
            wb = draw.textbbox((0, 0), word, font=fnt)
            x += (wb[2] - wb[0]) + space_w
        y += line_step
    return y


def _draw_tracked_text(
    draw: ImageDraw.ImageDraw,
    xy: tuple[int, int],
    text: str,
    fnt: ImageFont.FreeTypeFont,
    fill: tuple[int, int, int, int],
    tracking: int = 3,
) -> int:
    """Draw uppercase editorial text with crisp letter-spacing and return right x."""
    x, y = xy
    for ch in text:
        draw.text((x, y), ch, font=fnt, fill=fill)
        cb = draw.textbbox((0, 0), ch, font=fnt)
        x += (cb[2] - cb[0]) + tracking
    return x


def _draw_masthead(draw: ImageDraw.ImageDraw, right_label: str, accent: tuple[int, int, int]) -> None:
    """Minimal classic broadcast masthead: live square + tracked MATCHWIRE + subtle right tag."""
    # Top scrim for readability
    for y in range(0, 210):
        alpha = int(175 * (1 - y / 210) ** 1.3)
        draw.line((0, y, WIDTH, y), fill=(7, 11, 17, alpha))

    draw.rectangle((0, 0, WIDTH, 5), fill=(255, 255, 255, 38))

    # Crisp crimson live square + tracked MATCHWIRE wordmark
    draw.rectangle((56, 145, 68, 157), fill=(220, 38, 38, 255))
    brand_font = load_font("black", 24)
    _draw_tracked_text(draw, (82, 136), "MATCHWIRE", brand_font, (246, 248, 251, 255), tracking=4)

    # Subtle right metadata tag with 1px platinum hairline (symmetric 54px top margin)
    tag_font = load_font("condensed", 21)
    tag_txt = right_label.upper()
    tb = draw.textbbox((0, 0), tag_txt, font=tag_font)
    tw = tb[2] - tb[0]
    px0 = 1026 - (tw + 32)
    draw.rounded_rectangle((px0, 132, 1026, 170), radius=6, fill=(10, 15, 23, 195), outline=(255, 255, 255, 42), width=1)
    draw.text((px0 + 16, 139), tag_txt, font=tag_font, fill=(195, 206, 220, 255))


def prepare_beat_visuals(image_paths: list[str], num_beats: int, accent: tuple[int, int, int]) -> list[dict]:
    """Prepare full-bleed cover visuals with adaptive portrait/landscape face-safe framing."""
    opened = [Image.open(p).convert("RGB") for p in image_paths]

    def _safe_center(im: Image.Image, idx_b: int) -> tuple[float, float]:
        w, h = im.size
        ratio = w / float(max(1, h))
        if ratio <= 1.15:
            # Portrait / square player headshot: keep headroom clear near top
            return (0.5, 0.13 if idx_b % 2 == 0 else 0.17)
        return (0.5, 0.18 if idx_b % 2 == 0 else 0.22)

    visuals = []
    for i in range(num_beats):
        src = opened[i % len(opened)]
        c = _safe_center(src, i)

        if i == 0:
            # Beat 0 (Hook): Full-bleed edge-to-edge editorial top cover photo (1080x980)
            hero = ImageOps.fit(src, (1080, 980), method=Image.Resampling.LANCZOS, centering=c)
            hero_path = Path(f"matchwire_beat_hero_{i}.jpg")
            hero.save(hero_path, "JPEG", quality=94)

            bg = Image.new("RGB", (540, 960), (7, 11, 17))
            bg_path = Path(f"matchwire_beat_bg_{i}.jpg")
            bg.save(bg_path, "JPEG", quality=90)
        elif i < num_beats - 1:
            # Story beats (Part 1 / Part 2 / Part 3): Full-bleed 1080x880 top stage photo (no small cropped box!)
            hero = ImageOps.fit(src, (1080, 880), method=Image.Resampling.LANCZOS, centering=c)
            hero_path = Path(f"matchwire_beat_hero_{i}.jpg")
            hero.save(hero_path, "JPEG", quality=94)

            bg = Image.new("RGB", (540, 960), (7, 11, 17))
            bg_path = Path(f"matchwire_beat_bg_{i}.jpg")
            bg.save(bg_path, "JPEG", quality=90)
        else:
            # Outro beat: Deep blurred studio backdrop with subtle accent aura
            hero_path = Path(f"matchwire_beat_hero_{i}.jpg")
            ImageOps.fit(src, (540, 960), method=Image.Resampling.LANCZOS, centering=(0.5, 0.5)).save(hero_path, "JPEG", quality=85)

            bg = ImageOps.fit(src, (540, 960), method=Image.Resampling.LANCZOS, centering=(0.5, 0.5))
            bg = bg.filter(ImageFilter.GaussianBlur(34))
            bg = Image.alpha_composite(bg.convert("RGBA"), Image.new("RGBA", (540, 960), (7, 11, 17, 222))).convert("RGB")
            glow = Image.new("RGBA", (540, 960), (0, 0, 0, 0))
            ImageDraw.Draw(glow).ellipse((70, 110, 470, 520), fill=(*accent, 44))
            glow = glow.filter(ImageFilter.GaussianBlur(60))
            bg = Image.alpha_composite(bg.convert("RGBA"), glow).convert("RGB")

            bg_path = Path(f"matchwire_beat_bg_{i}.jpg")
            bg.save(bg_path, "JPEG", quality=90)

        visuals.append({"hero": hero_path, "bg": bg_path})
    return visuals


def _build_cinema_frame_hud(accent: tuple[int, int, int], right_tag: str, source: str) -> Image.Image:
    """Full-bleed velvety gradient frame + masthead for Story beats (matches Hook scale 100%)."""
    frame = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
    df = ImageDraw.Draw(frame)

    for y in range(440, HEIGHT):
        if y < 880:
            ratio = (y - 440) / 440.0
            alpha = int(255 * (ratio ** 1.45))
        else:
            alpha = 255
        df.line((0, y, WIDTH, y), fill=(7, 11, 17, alpha))

    _draw_masthead(df, right_tag, accent)
    return frame


def _paste_crest_medallion(
    canvas: Image.Image,
    crest_img: Image.Image,
    x: int,
    y: int,
    box_size: int,
    accent: tuple[int, int, int],
    club_label: str = "",
) -> None:
    """Paste a classic circular obsidian glass medallion holding the club crest cleanly."""
    pad = max(12, box_size // 7)
    crest = ImageOps.contain(crest_img, (box_size - pad * 2, box_size - pad * 2), method=Image.Resampling.LANCZOS)

    glow = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    ImageDraw.Draw(glow).ellipse((x - 10, y - 10, x + box_size + 10, y + box_size + 10), fill=(*accent, 52))
    glow = glow.filter(ImageFilter.GaussianBlur(14))
    canvas.alpha_composite(glow)

    dc = ImageDraw.Draw(canvas)
    dc.ellipse((x, y, x + box_size, y + box_size), fill=(10, 15, 24, 232), outline=(255, 255, 255, 68), width=2)
    dc.arc((x + 2, y + 2, x + box_size - 2, y + box_size - 2), start=210, end=340, fill=(*accent, 235), width=2)

    cx = x + (box_size - crest.width) // 2
    cy = y + (box_size - crest.height) // 2
    canvas.alpha_composite(crest, (cx, cy))

    if club_label:
        lbl_font = load_font("condensed", 17)
        txt = club_label.upper()[:16]
        tb = dc.textbbox((0, 0), txt, font=lbl_font)
        tw = tb[2] - tb[0]
        pw = max(box_size - 8, tw + 20)
        px0 = x + (box_size - pw) // 2
        py0 = y + box_size - 12
        dc.rounded_rectangle((px0, py0, px0 + pw, py0 + 26), radius=5, fill=(7, 11, 17, 240), outline=(*accent, 210), width=1)
        dc.text((x + (box_size - tw) // 2, py0 + 4), txt, font=lbl_font, fill=(240, 244, 249, 255))


def _paste_crest_watermark(canvas: Image.Image, crest_img: Image.Image, x: int, y: int, size: int, alpha: int = 20) -> None:
    wm = ImageOps.contain(crest_img, (size, size), method=Image.Resampling.LANCZOS).convert("RGBA")
    r, g, b, a = wm.split()
    a = a.point(lambda p: (p * alpha) // 255)
    wm.putalpha(a)
    canvas.alpha_composite(wm, (x, y))


def create_beat_huds(article: dict) -> list[dict]:
    cls = article["classification"]
    accent = cls["accent"]
    badge = cls["badge"]
    title = clean_text(article["title"])
    source = clean_text(article["source"]).upper()
    beats = article["beats"]
    story_assets = article.get("_story_assets") or {}
    crest_path_str = story_assets.get("crest_path")
    club_name = story_assets.get("club_name") or ""
    crest_img = None
    if crest_path_str and Path(crest_path_str).exists():
        try:
            crest_img = Image.open(crest_path_str).convert("RGBA")
        except Exception:
            crest_img = None

    huds = []
    for idx, beat in enumerate(beats):
        kind = beat["kind"]

        if kind == "hook":
            # Full-bleed cinema scrim + top masthead
            frame_img = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
            df = ImageDraw.Draw(frame_img)

            # Velvety multi-stop gradient melting top cover photo (y=0..980) smoothly into obsidian (7,11,17)
            for y in range(520, HEIGHT):
                if y < 990:
                    ratio = (y - 520) / 470.0
                    alpha = int(255 * (ratio ** 1.45))
                else:
                    alpha = 255
                df.line((0, y, WIDTH, y), fill=(7, 11, 17, alpha))

            _draw_masthead(df, badge, accent)
            frame_path = Path(f"matchwire_hud_{idx}_frame.png")
            frame_img.save(frame_path)

            # Borderless Editorial Typography Block + Classic Lower-Third Studio Bar
            card = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
            dc = ImageDraw.Draw(card)

            h_font, h_lines, h_step = _fit_text_block(dc, title, "black", (54, 48, 43, 38), 870, 4)
            text_h = len(h_lines) * h_step
            headline_y = max(920, min(1090, 1340 - text_h))

            people_list = story_assets.get("people") or []
            inset_p = story_assets.get("inset_portrait_path")
            if inset_p and Path(inset_p).exists() and len(people_list) >= 2:
                try:
                    in_im = ImageOps.fit(
                        Image.open(inset_p).convert("RGB"),
                        (166, 166),
                        method=Image.Resampling.LANCZOS,
                        centering=(0.5, 0.16),
                    ).convert("RGBA")
                    mask = Image.new("L", (166, 166), 0)
                    ImageDraw.Draw(mask).ellipse((0, 0, 166, 166), fill=255)
                    ix, iy = 812, 208
                    sdw = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
                    ImageDraw.Draw(sdw).ellipse((ix - 6, iy - 4, ix + 172, iy + 174), fill=(0, 0, 0, 155))
                    sdw = sdw.filter(ImageFilter.GaussianBlur(8))
                    card = Image.alpha_composite(card, sdw)
                    card.paste(in_im, (ix, iy), mask)
                    ImageDraw.Draw(card).ellipse((ix - 3, iy - 3, ix + 169, iy + 169), outline=(246, 248, 251, 240), width=4)
                    dc = ImageDraw.Draw(card)
                except Exception:
                    pass

            if crest_img is not None:
                _paste_crest_medallion(
                    card,
                    crest_img,
                    x=832,
                    y=max(735, headline_y - 168),
                    box_size=122,
                    accent=accent,
                    club_label=club_name,
                )
                dc = ImageDraw.Draw(card)

            # Sleek 56x4 editorial accent rule + tracked uppercase kicker
            dc.rectangle((54, headline_y - 58, 114, headline_y - 54), fill=(*accent, 255))
            kicker_font = load_font("condensed", 23)
            hook_kicker = "BREAKING FOOTBALL UPDATE" if badge.upper() == "BREAKING" else f"{badge}  •  MATCHWIRE"
            _draw_tracked_text(dc, (130, headline_y - 68), hook_kicker, kicker_font, (*accent, 255), tracking=2)

            y_cur = headline_y
            for line in h_lines:
                dc.text((56, y_cur + 3), line, font=h_font, fill=(0, 0, 0, 195))
                dc.text((54, y_cur), line, font=h_font, fill=(246, 248, 251, 255))
                y_cur += h_step

            # Classic two-tone Lower-Third Broadcast Studio Bar (y=1412..1468)
            bar_y0, bar_y1 = 1412, 1468
            dc.rectangle((54, bar_y0, 962, bar_y1), fill=(15, 22, 34, 240))
            dc.rectangle((54, bar_y0, 236, bar_y1), fill=(*accent, 255))
            dc.line((54, bar_y0, 962, bar_y0), fill=(255, 255, 255, 48), width=1)
            dc.line((54, bar_y1, 962, bar_y1), fill=(255, 255, 255, 32), width=1)

            primary_subj = club_name or (people_list[0]["full_name"] if people_list else "")
            right_meta = (
                f"{primary_subj.upper()[:24]}  •  @matchwirenews"
                if primary_subj
                else "VERIFIED FOOTBALL DESK  •  @matchwirenews"
            )
            dc.text((74, bar_y0 + 15), "MATCHWIRE", font=load_font("black", 22), fill=(7, 11, 17, 255))
            dc.text((258, bar_y0 + 16), right_meta, font=load_font("condensed", 22), fill=(210, 220, 232, 255))

            card_path = Path(f"matchwire_hud_{idx}_card.png")
            card.save(card_path)
            huds.append({"kind": "hook", "frame": frame_path, "card": card_path})

        elif kind == "story":
            step = beat["step"]
            total_steps = beat["total_steps"]
            frame_img = _build_cinema_frame_hud(accent, f"PART 0{step} / 0{total_steps}", source)
            frame_path = Path(f"matchwire_hud_{idx}_frame.png")
            frame_img.save(frame_path)

            card = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
            dc = ImageDraw.Draw(card)
            s_font, s_lines, s_step = _fit_text_block(dc, beat["text"], "semibold", (44, 40, 36, 32), 836, 6)
            recap_font = load_font("medium", 24)
            recap_short = title if len(title) <= 62 else title[:59].rsplit(" ", 1)[0] + "..."

            card_top = 790
            text_h = len(s_lines) * s_step
            card_bottom = min(1485, max(1250, card_top + 140 + text_h + 102))

            if crest_img is not None:
                _paste_crest_medallion(
                    card,
                    crest_img,
                    x=832,
                    y=638,
                    box_size=118,
                    accent=accent,
                    club_label=club_name,
                )
                dc = ImageDraw.Draw(card)

            # Classic obsidian glass panel centered safely (x=54..962) with 1px hairline + 4px accent stripe
            dc.rounded_rectangle((54, card_top, 962, card_bottom), radius=14, fill=(10, 15, 24, 236), outline=(255, 255, 255, 38), width=1)
            dc.rectangle((54, card_top, 962, card_top + 4), fill=(*accent, 245))

            if crest_img is not None:
                _paste_crest_watermark(card, crest_img, x=724, y=card_top + 135, size=205, alpha=20)
                dc = ImageDraw.Draw(card)

            # Tracked kicker row: "01  •  THE DEAL"
            kicker_font = load_font("condensed", 24)
            _draw_tracked_text(dc, (90, card_top + 32), f"0{step}  •  {beat['label']}", kicker_font, (*accent, 255), tracking=2)

            # Segmented progress bar in top-right of panel
            seg_x = 926 - (total_steps * 36)
            for d_idx in range(1, total_steps + 1):
                fill_c = (*accent, 255) if d_idx <= step else (255, 255, 255, 42)
                dc.rectangle((seg_x, card_top + 41, seg_x + 28, card_top + 45), fill=fill_c)
                seg_x += 36

            dc.text((90, card_top + 70), recap_short, font=recap_font, fill=(160, 174, 192, 255))
            dc.line((90, card_top + 112, 926, card_top + 112), fill=(255, 255, 255, 28), width=1)

            _draw_highlighted_lines(
                dc,
                90,
                card_top + 138,
                s_lines,
                s_font,
                s_step,
                (244, 247, 251, 255),
                accent,
            )

            # Clean editorial attribution line at panel bottom
            footer_y = card_bottom - 52
            dc.line((90, footer_y - 16, 926, footer_y - 16), fill=(255, 255, 255, 22), width=1)
            dc.text((90, footer_y), "MATCHWIRE", font=load_font("condensed", 20), fill=(158, 172, 190, 255))

            card_path = Path(f"matchwire_hud_{idx}_card.png")
            card.save(card_path)
            huds.append({"kind": "story", "frame": frame_path, "card": card_path})

        else:
            hud3 = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
            d3 = ImageDraw.Draw(hud3)
            d3.rectangle((0, 0, WIDTH, 5), fill=(255, 255, 255, 38))

            center_x = WIDTH // 2
            if LOGO_PATH.exists():
                logo_size = 480
                logo_img = Image.open(LOGO_PATH).convert("RGBA").resize(
                    (logo_size, logo_size), Image.Resampling.LANCZOS
                )
                badge_glow = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
                ImageDraw.Draw(badge_glow).ellipse(
                    (center_x - 250, 200, center_x + 250, 700),
                    fill=(*accent, 52),
                )
                badge_glow = badge_glow.filter(ImageFilter.GaussianBlur(60))
                hud3 = Image.alpha_composite(hud3, badge_glow)
                hud3.alpha_composite(logo_img, (center_x - logo_size // 2, 210))
                d3 = ImageDraw.Draw(hud3)
                outro_top = 755
            else:
                outro_top = 735

            # Symmetrically centered outro panel (center_x = 540) with inner safe text padding
            d3.rounded_rectangle((76, outro_top, 1004, outro_top + 510), radius=14, fill=(10, 15, 24, 232), outline=(255, 255, 255, 36), width=1)
            d3.rectangle((76, outro_top, 1004, outro_top + 4), fill=(*accent, 245))

            k_font = load_font("condensed", 23)
            k_txt = "JOIN THE DEBATE"
            kw = sum((d3.textbbox((0, 0), c, font=k_font)[2] - d3.textbbox((0, 0), c, font=k_font)[0]) + 4 for c in k_txt) - 4
            _draw_tracked_text(d3, (center_x - kw // 2, outro_top + 46), k_txt, k_font, (*accent, 255), tracking=4)

            q_font, q_lines, q_step = _fit_text_block(d3, beat["text"], "black", (38, 34, 30), 780, 2)
            qy = outro_top + 102
            for ql in q_lines:
                qb = d3.textbbox((0, 0), ql, font=q_font)
                d3.text((center_x - (qb[2] - qb[0]) // 2, qy), ql, font=q_font, fill=(246, 248, 251, 255))
                qy += q_step

            d3.line((136, outro_top + 234, 944, outro_top + 234), fill=(255, 255, 255, 30), width=1)

            for txt, y_off, fnt, col in (
                ("Follow @matchwirenews", 272, load_font("bold", 38), (246, 248, 251, 255)),
                ("Full story link in description", 346, load_font("medium", 25), (178, 192, 208, 255)),
                ("Subscribe for daily football updates", 412, load_font("semibold", 28), (*accent, 255)),
            ):
                bb = d3.textbbox((0, 0), txt, font=fnt)
                d3.text((center_x - (bb[2] - bb[0]) // 2, outro_top + y_off), txt, font=fnt, fill=col)

            outro_path = Path(f"matchwire_hud_{idx}_outro.png")
            hud3.save(outro_path)
            huds.append({"kind": "outro", "outro": outro_path})

    return huds


# ==========================================
# VIDEO RENDERING WITH FFMPEG
# ==========================================

def create_video(visuals: list[dict], huds: list[dict], accent: tuple[int, int, int], voiceover: dict | None) -> float:
    n = len(huds)
    if voiceover:
        durations = [round(max(3.8, d + 0.65), 2) for d in voiceover["durations"]]
        durations[0] = round(max(4.8, durations[0]), 2)
        durations[-1] = round(max(4.5, durations[-1] + 0.35), 2)
    else:
        durations = [6.0] + [6.5] * max(0, n - 2) + [4.8]

    total_dur = round(sum(durations) - (n - 1) * XFADE_DUR, 2)
    accent_hex = "0x{:02x}{:02x}{:02x}".format(*accent)

    inputs: list[str] = []
    filters: list[str] = []
    scene_labels: list[str] = []
    idx_cursor = 0

    motion_presets = (
        ("min(zoom+0.0005,1.10)", "iw/2-(iw/zoom/2)", "ih/2-(ih/zoom/2)"),
        ("1.08", "(iw-iw/zoom)*on/{f}", "(ih-ih/zoom)*0.4"),
        ("1.08", "(iw-iw/zoom)*(1-on/{f})", "(ih-ih/zoom)*0.4"),
        ("max(1.10-0.0005*on,1.0)", "iw/2-(iw/zoom/2)", "ih/2-(ih/zoom/2)"),
    )

    for i, (vis, hud, dur) in enumerate(zip(visuals, huds, durations)):
        frames = int(round(dur * FPS))

        if hud["kind"] == "hook":
            bg_i = idx_cursor
            hero_i = idx_cursor + 1
            frm_i = idx_cursor + 2
            crd_i = idx_cursor + 3
            idx_cursor += 4

            inputs += [
                "-loop", "1", "-framerate", str(FPS), "-t", str(dur), "-i", str(vis["bg"]),
                "-i", str(vis["hero"]),
                "-loop", "1", "-framerate", str(FPS), "-t", str(dur), "-i", str(hud["frame"]),
                "-loop", "1", "-framerate", str(FPS), "-t", str(dur), "-i", str(hud["card"]),
            ]

            filters += [
                f"[{bg_i}:v]scale={WIDTH}:{HEIGHT},fps={FPS},setsar=1[bg_{i}]",
                f"[{hero_i}:v]scale=1620:1470,zoompan=z='min(zoom+0.0005,1.10)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={frames}:s=1080x980:fps={FPS},setsar=1[hero_{i}]",
                f"[bg_{i}][hero_{i}]overlay=x=0:y=0:shortest=1[ph_{i}]",
                f"[ph_{i}][{frm_i}:v]overlay=0:0:shortest=1[fr_{i}]",
                f"[fr_{i}][{crd_i}:v]overlay=x=0:y='if(lt(t,0.38),90*pow(1-t/0.38,3),0)':shortest=1,fps={FPS},settb=1/{FPS},format=yuv420p[sc_{i}]",
            ]
            scene_labels.append(f"sc_{i}")

        elif hud["kind"] == "story":
            bg_i = idx_cursor
            hero_i = idx_cursor + 1
            frm_i = idx_cursor + 2
            crd_i = idx_cursor + 3
            idx_cursor += 4

            inputs += [
                "-loop", "1", "-framerate", str(FPS), "-t", str(dur), "-i", str(vis["bg"]),
                "-i", str(vis["hero"]),
                "-loop", "1", "-framerate", str(FPS), "-t", str(dur), "-i", str(hud["frame"]),
                "-loop", "1", "-framerate", str(FPS), "-t", str(dur), "-i", str(hud["card"]),
            ]

            z_expr, x_expr, y_expr = motion_presets[i % len(motion_presets)]
            x_expr = x_expr.format(f=max(1, frames))

            filters += [
                f"[{bg_i}:v]scale={WIDTH}:{HEIGHT},fps={FPS},setsar=1[bg_{i}]",
                f"[{hero_i}:v]scale=1620:1320,zoompan=z='{z_expr}':x='{x_expr}':y='{y_expr}':d={frames}:s=1080x880:fps={FPS},setsar=1[hero_{i}]",
                f"[bg_{i}][hero_{i}]overlay=x=0:y=0:shortest=1[ph_{i}]",
                f"[ph_{i}][{frm_i}:v]overlay=0:0:shortest=1[fr_{i}]",
                f"[fr_{i}][{crd_i}:v]overlay=x=0:y='if(lt(t,0.38),90*pow(1-t/0.38,3),0)':shortest=1,fps={FPS},settb=1/{FPS},format=yuv420p[sc_{i}]",
            ]
            scene_labels.append(f"sc_{i}")

        elif hud["kind"] == "match_panel":
            bg_i = idx_cursor
            frm_i = idx_cursor + 1
            crd_i = idx_cursor + 2
            idx_cursor += 3

            inputs += [
                "-i", str(vis["bg"]),
                "-loop", "1", "-framerate", str(FPS), "-t", str(dur), "-i", str(hud["frame"]),
                "-loop", "1", "-framerate", str(FPS), "-t", str(dur), "-i", str(hud["card"]),
            ]
            filters += [
                f"[{bg_i}:v]scale=810:1440,zoompan=z='min(zoom+0.0003,1.06)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={frames}:s={WIDTH}x{HEIGHT}:fps={FPS},setsar=1[bg_{i}]",
                f"[bg_{i}][{frm_i}:v]overlay=0:0:shortest=1[fr_{i}]",
                f"[fr_{i}][{crd_i}:v]overlay=x=0:y='if(lt(t,0.38),85*pow(1-t/0.38,3),0)':shortest=1,fps={FPS},settb=1/{FPS},format=yuv420p[sc_{i}]",
            ]
            scene_labels.append(f"sc_{i}")

        else:
            bg_i = idx_cursor
            out_i = idx_cursor + 1
            idx_cursor += 2

            inputs += [
                "-i", str(vis["bg"]),
                "-loop", "1", "-framerate", str(FPS), "-t", str(dur), "-i", str(hud["outro"]),
            ]
            filters += [
                f"[{bg_i}:v]scale=810:1440,zoompan=z='max(1.10-0.0006*on,1.0)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={frames}:s={WIDTH}x{HEIGHT}:fps={FPS},setsar=1[bg_{i}]",
                f"[{out_i}:v]format=rgba,fade=t=in:st=0.05:d=0.35:alpha=1[out_f_{i}]",
                f"[bg_{i}][out_f_{i}]overlay=0:0:shortest=1,fps={FPS},settb=1/{FPS},format=yuv420p[sc_{i}]",
            ]
            scene_labels.append(f"sc_{i}")

    bgm_idx = None
    if BGM_PATH.exists():
        bgm_idx = idx_cursor
        inputs += ["-stream_loop", "-1", "-i", str(BGM_PATH)]
        idx_cursor += 1

    vo_indices: list[int] = []
    if voiceover:
        for vp in voiceover["paths"]:
            inputs += ["-i", str(vp)]
            vo_indices.append(idx_cursor)
            idx_cursor += 1

    # Chain xfade transitions cleanly across all beats
    transitions = ("smoothleft", "fade", "wipeleft", "smoothleft")
    cur_v = scene_labels[0]
    beat_starts = [0.0]
    running_offset = durations[0] - XFADE_DUR
    for i in range(1, n):
        beat_starts.append(round(running_offset, 2))
        next_v = f"xf_{i}"
        tr = transitions[(i - 1) % len(transitions)]
        filters.append(f"[{cur_v}][{scene_labels[i]}]xfade=transition={tr}:duration={XFADE_DUR}:offset={round(running_offset, 2)}[{next_v}]")
        cur_v = next_v
        running_offset += durations[i] - XFADE_DUR

    filters += [
        f"color=c={accent_hex}:s={WIDTH}x5:d={total_dur}:r={FPS}[pbar]",
        f"[{cur_v}][pbar]overlay=x='-{WIDTH}+{WIDTH}*(t/{total_dur})':y=0:shortest=1,format=yuv420p[outv]",
    ]

    # Audio mixing (Studio Stereo Voiceover + Cleanly Carved & Ducked BGM)
    map_args = ["-map", "[outv]"]
    if voiceover:
        vo_labels = []
        for i, v_idx in enumerate(vo_indices):
            delay_ms = int(round((beat_starts[i] + (0.20 if i == 0 else 0.30)) * 1000))
            filters.append(
                f"[{v_idx}:a]aresample=44100,aformat=sample_rates=44100:channel_layouts=stereo,"
                f"adelay={delay_ms}:all=1[vo_a_{i}]"
            )
            vo_labels.append(f"[vo_a_{i}]")

        vo_mix_inputs = "".join(vo_labels)
        filters.append(
            f"{vo_mix_inputs}amix=inputs={len(vo_labels)}:normalize=0,"
            f"highpass=f=85,equalizer=f=3200:t=q:w=1.2:g=2.5,"
            f"dynaudnorm=f=150:g=11:p=0.88,aresample=44100,apad=whole_dur={total_dur}[voice_raw]"
        )

        if bgm_idx is not None:
            filters += [
                "[voice_raw]asplit=2[voice_sc][voice_mix]",
                f"[{bgm_idx}:a]aresample=44100,aformat=sample_rates=44100:channel_layouts=stereo,"
                f"equalizer=f=1800:t=q:w=1.2:g=-4,volume=0.13,atrim=duration={total_dur},"
                f"afade=t=in:st=0:d=0.6,afade=t=out:st={max(0.5, total_dur - 1.5)}:d=1.5[bgm_trim]",
                "[bgm_trim][voice_sc]sidechaincompress=threshold=0.012:ratio=6:attack=25:release=380:makeup=1[bgm_duck]",
                "[bgm_duck][voice_mix]amix=inputs=2:duration=first:normalize=0,alimiter=limit=0.95[outa]",
            ]
        else:
            filters.append("[voice_raw]alimiter=limit=0.95[outa]")
        map_args += ["-map", "[outa]", "-c:a", "aac", "-ar", "44100", "-b:a", "192k"]

    elif bgm_idx is not None:
        filters.append(
            f"[{bgm_idx}:a]aresample=44100,aformat=sample_rates=44100:channel_layouts=stereo,"
            f"volume=0.20,atrim=duration={total_dur},"
            f"afade=t=in:st=0:d=0.8,afade=t=out:st={max(0.5, total_dur - 1.6)}:d=1.6[outa]"
        )
        map_args += ["-map", "[outa]", "-c:a", "aac", "-ar", "44100", "-b:a", "192k"]

    command = [
        "ffmpeg",
        "-hide_banner",
        "-loglevel", "warning",
        "-y",
        "-threads", "2",
        *inputs,
        "-filter_complex", ";".join(filters),
        *map_args,
        "-t", str(total_dur),
        "-c:v", "libx264",
        "-threads", "2",
        "-preset", "fast",
        "-crf", "20",
        "-pix_fmt", "yuv420p",
        "-movflags", "+faststart",
        OUTPUT,
    ]

    subprocess.run(command, check=True)
    if voiceover and voiceover.get("speeches"):
        beats_meta = []
        for i, sp in enumerate(voiceover["speeches"]):
            if i >= len(beat_starts):
                break
            st = round(beat_starts[i] + (0.20 if i == 0 else 0.30), 2)
            ed = round(min(total_dur, st + voiceover["durations"][i] + 0.15), 2)
            beats_meta.append({"start": st, "end": ed, "speech": sp})
        Path("matchwire_beats.json").write_text(json.dumps(beats_meta, indent=2))
    return total_dur


def _load_team_crest(team: dict, out_path: Path) -> Image.Image | None:
    url = team.get("logo") or (espn_crest_url(team["id"]) if team.get("id") else "")
    if not url:
        return None
    p = download_crest(url, out_path)
    if p and p.exists():
        try:
            return Image.open(p).convert("RGBA")
        except Exception:
            return None
    return None


def _paste_bright_crest_yt(canvas: Image.Image, crest_img: Image.Image | None, cx: int, cy: int, size: int) -> Image.Image:
    if not crest_img:
        return canvas
    try:
        plate = size + 16
        pad = Image.new("RGBA", (plate, plate), (0, 0, 0, 0))
        ImageDraw.Draw(pad).ellipse((0, 0, plate - 1, plate - 1), fill=(242, 246, 252, 244))
        canvas.alpha_composite(pad, (cx - plate // 2, cy - plate // 2))
        cr = ImageOps.contain(crest_img, (size - 8, size - 8), method=Image.Resampling.LANCZOS)
        canvas.alpha_composite(cr, (cx - cr.width // 2, cy - cr.height // 2))
    except Exception:
        pass
    return canvas


def _paste_circle_inset_yt(
    canvas: Image.Image,
    img_path: Path | None,
    cx: int,
    cy: int,
    diameter: int,
    border_color=(245, 248, 252, 238),
) -> Image.Image:
    if not img_path or not img_path.exists():
        return canvas
    try:
        im = ImageOps.fit(
            Image.open(img_path).convert("RGB"),
            (diameter, diameter),
            method=Image.Resampling.LANCZOS,
            centering=(0.5, 0.16),
        ).convert("RGBA")
        mask = Image.new("L", (diameter, diameter), 0)
        ImageDraw.Draw(mask).ellipse((0, 0, diameter, diameter), fill=255)
        x0, y0 = cx - diameter // 2, cy - diameter // 2
        shadow = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
        ImageDraw.Draw(shadow).ellipse((x0 - 6, y0 - 4, x0 + diameter + 6, y0 + diameter + 8), fill=(0, 0, 0, 150))
        shadow = shadow.filter(ImageFilter.GaussianBlur(7))
        canvas = Image.alpha_composite(canvas, shadow)
        canvas.paste(im, (x0, y0), mask)
        ImageDraw.Draw(canvas).ellipse((x0 - 3, y0 - 3, x0 + diameter + 3, y0 + diameter + 3), outline=border_color, width=4)
    except Exception:
        pass
    return canvas


def _paste_hero_portrait_yt(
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
            tw = max(120, min(wide_w, int(mp.width * (th / max(1, mp.height)))))
            th = int(mp.height * (tw / max(1, mp.width)))
            mp_r = mp.resize((tw, th), Image.Resampling.LANCZOS)
            canvas.alpha_composite(mp_r, (cx - tw // 2, top_y + max(0, max_h - th)))
        else:
            p_fit = ImageOps.fit(
                mp.convert("RGB"),
                (wide_w, max_h),
                method=Image.Resampling.LANCZOS,
                centering=(0.5, 0.10),
            ).convert("RGBA")
            mask = Image.new("L", (wide_w, max_h), 255)
            md = ImageDraw.Draw(mask)
            edge_w = max(48, wide_w // 6)
            for edge in range(edge_w):
                val = int(255 * (edge / float(edge_w)))
                md.line((edge, 0, edge, max_h), fill=min(val, 255))
                md.line((wide_w - 1 - edge, 0, wide_w - 1 - edge, max_h), fill=min(val, 255))
            # Soft bottom fade so portrait blends smoothly into panel below
            bot_h = max(36, max_h // 6)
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


def _motm_headline(motm: dict) -> str:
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


def _build_match_recap_package(match: dict) -> tuple[list[dict], list[dict], list[dict], tuple[int, int, int]]:
    """Build dead-center (CX=540) 433 + SofaScore style 4-beat match recap (Full-Time or Half-Time) Shorts package."""
    is_ht = bool(match.get("is_halftime") or match.get("status_state") == "in")
    stage_label = "HALF TIME" if is_ht else "FULL TIME"
    accent = (245, 158, 11) if is_ht else (16, 185, 129)
    CX = WIDTH // 2  # 540
    X0, X1 = 58, 1022  # Symmetrical 58px side margins -> exact center 540
    IX0, IX1 = 96, 964  # Safe interior text bounds

    home = match["home"]
    away = match["away"]
    league = str(match.get("league", "FOOTBALL")).upper()
    home_crest = _load_team_crest(home, Path("matchwire_home_crest.png"))
    away_crest = _load_team_crest(away, Path("matchwire_away_crest.png"))

    stats = match.get("stats") or []
    motm = match.get("motm") or {}
    underrated = match.get("underrated") or {}
    top_ratings = match.get("top_ratings") or []
    standings = [] if is_ht else (match.get("standings_top4") or [])[:4]

    motm_img_path = None
    if motm.get("name"):
        motm_img_path = fetch_player_portrait(
            motm["name"],
            Path("matchwire_motm_portrait.png"),
            headshot_url=motm.get("headshot"),
            athlete_id=motm.get("id"),
        )
    und_img_path = None
    if underrated.get("name"):
        und_img_path = fetch_player_portrait(
            underrated["name"],
            Path("matchwire_und_portrait.png"),
            headshot_url=underrated.get("headshot"),
            athlete_id=underrated.get("id"),
        )

    # 1. Spoken script beats
    if is_ht:
        if home["score"] > away["score"]:
            res_line = f"Half time in the {match.get('league', 'league')}! {home['short']} lead {away['short']} {home['score']} to {away['score']} at the break."
        elif away["score"] > home["score"]:
            res_line = f"Half time in the {match.get('league', 'league')}! {away['short']} lead {home['short']} {away['score']} to {home['score']} at the break."
        else:
            res_line = f"Half time in the {match.get('league', 'league')}! {home['short']} and {away['short']} are level at {home['score']} apiece at the break."
    elif home["score"] > away["score"]:
        res_line = f"Full time in the {match.get('league', 'league')}! {home['short']} defeat {away['short']} {home['score']} to {away['score']}."
    elif away["score"] > home["score"]:
        res_line = f"Full time in the {match.get('league', 'league')}! {away['short']} beat {home['short']} {away['score']} to {home['score']}."
    else:
        res_line = f"Full time in the {match.get('league', 'league')}! {home['short']} and {away['short']} share the points in a {home['score']} to {away['score']} draw."

    stat_speech_parts = []
    for row in stats[:3]:
        if "Possession" in row["label"]:
            dom = home["short"] if row["h_num"] >= row["a_num"] else away["short"]
            pct = row["home"] if row["h_num"] >= row["a_num"] else row["away"]
            stat_speech_parts.append(f"{dom} dominated {'the first half ' if is_ht else ''}with {pct} possession")
        elif "Total Shots" in row["label"]:
            stat_speech_parts.append(f"firing {row['home']} shots versus {row['away']}")
        elif "Shots on Target" in row["label"]:
            stat_speech_parts.append(f"and {row['home']} to {row['away']} on target")
    stats_speech = (". ".join(stat_speech_parts) + ".") if stat_speech_parts else f"{home['short']} versus {away['short']} delivered an intense tactical battle."

    if motm and underrated:
        if is_ht:
            stars_speech = (
                f"Leading the first half so far is {motm['name']} with a {motm['rating']:.1f} rating, "
                f"while {underrated['name']} is shining at {underrated['rating']:.1f}."
            )
        else:
            stars_speech = (
                f"{motm['name']} wins Man of the Match with a {motm['rating']:.1f} rating, "
                f"while {underrated['name']} is our Underrated Star at {underrated['rating']:.1f}."
            )
    elif motm:
        stars_speech = f"{motm['name']} leads the match so far with a {motm['rating']:.1f} rating." if is_ht else f"{motm['name']} takes Man of the Match with an impressive {motm['rating']:.1f} rating."
    else:
        stars_speech = f"Key performances shaped the {'first half' if is_ht else 'clash'} between {home['short']} and {away['short']}."

    outro_speech = (
        "How will the second half play out? Drop your predictions below and follow Matchwire!"
        if is_ht
        else "Who was your Man of the Match? Drop your ratings below and follow Matchwire!"
    )
    beats = [
        {"kind": "hook", "speech": _clean_for_speech(res_line)},
        {"kind": "story", "speech": _clean_for_speech(stats_speech)},
        {"kind": "story", "speech": _clean_for_speech(stars_speech)},
        {"kind": "outro", "speech": _clean_for_speech(outro_speech)},
    ]

    # 2. Deep studio backdrop images per beat
    visuals = []
    for i in range(4):
        bg = Image.new("RGB", (540, 960), (7, 11, 17))
        glow = Image.new("RGBA", (540, 960), (0, 0, 0, 0))
        gd = ImageDraw.Draw(glow)
        gd.ellipse((-80, 70 + i * 35, 340, 480 + i * 35), fill=(*accent, 44))
        gd.ellipse((220, 290 - i * 25, 620, 680 - i * 25), fill=(37, 99, 235, 38))
        glow = glow.filter(ImageFilter.GaussianBlur(55))
        bg = Image.alpha_composite(bg.convert("RGBA"), glow).convert("RGB")
        bg_path = Path(f"matchwire_match_bg_{i}.jpg")
        bg.save(bg_path, "JPEG", quality=92)
        visuals.append({"bg": bg_path})

    huds: list[dict] = []

    # --- BEAT 0: 433 SCOREBOARD HERO + SPACIOUS GOALS & ASSISTS ---
    frm0 = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
    _draw_masthead(ImageDraw.Draw(frm0), f"{league} • {stage_label}", accent)
    frm0_path = Path("matchwire_hud_0_frame.png")
    frm0.save(frm0_path)

    crd0 = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
    # Faint Home & Away Crest Watermarks on Hero Stage (y=200..450)
    for cp_wm, cx_wm in ((home_crest, 200), (away_crest, WIDTH - 200)):
        if cp_wm:
            try:
                wm = ImageOps.contain(cp_wm, (220, 220), method=Image.Resampling.LANCZOS)
                r, g, b, al = wm.split()
                wm = Image.merge("RGBA", (r, g, b, al.point(lambda p: int(p * 0.16))))
                crd0.alpha_composite(wm, (cx_wm - wm.width // 2, 205))
            except Exception:
                pass

    # Hero MOTM Portrait Centered above Scoreboard + Underrated Inset top-right
    crd0 = _paste_hero_portrait_yt(crd0, motm_img_path, cx=CX, top_y=194, max_h=286, wide_w=460)
    crd0 = _paste_circle_inset_yt(crd0, und_img_path, cx=930, cy=325, diameter=132)

    d0 = ImageDraw.Draw(crd0)
    # Symmetrical 433 Scoreboard Box (58..1022, y=452..724)
    sb_y0, sb_y1 = 452, 724
    d0.rounded_rectangle((X0, sb_y0, X1, sb_y1), radius=20, fill=(10, 15, 24, 240), outline=(255, 255, 255, 48), width=1)
    d0.rectangle((X0, sb_y0, X1, sb_y0 + 5), fill=(*accent, 255))

    pill_f = load_font("condensed", 23)
    _draw_tracked_text(d0, (IX0, sb_y0 + 22), f"{stage_label}  •  {league}", pill_f, (*accent, 255), tracking=2)
    if match.get("venue"):
        vf = load_font("medium", 20)
        vtxt = str(match["venue"])[:34]
        vb = d0.textbbox((0, 0), vtxt, font=vf)
        d0.text((984 - (vb[2] - vb[0]), sb_y0 + 24), vtxt, font=vf, fill=(155, 170, 188, 255))
    d0.line((IX0, sb_y0 + 62, 984, sb_y0 + 62), fill=(255, 255, 255, 24), width=1)

    crd0 = _paste_bright_crest_yt(crd0, home_crest, 224, sb_y0 + 144, 130)
    crd0 = _paste_bright_crest_yt(crd0, away_crest, WIDTH - 224, sb_y0 + 144, 130)
    d0 = ImageDraw.Draw(crd0)

    sc_txt = f"{home['score']}  -  {away['score']}"
    sc_f = load_font("black", 104)
    sb = d0.textbbox((0, 0), sc_txt, font=sc_f)
    d0.text((CX - (sb[2] - sb[0]) // 2, sb_y0 + 86), sc_txt, font=sc_f, fill=(248, 250, 252, 255))

    tn_f = load_font("bold", 32)
    for tname, cx in ((home["short"], 224), (away["short"], WIDTH - 224)):
        short_n = tname if len(tname) <= 14 else tname[:13] + "."
        tb = d0.textbbox((0, 0), short_n, font=tn_f)
        d0.text((cx - (tb[2] - tb[0]) // 2, sb_y0 + 220), short_n, font=tn_f, fill=(244, 247, 251, 255))

    # Dedicated Spacious GOALS & ASSISTS Panel (58..1022, y=746..1370)
    gy0, gy1 = 746, 1370
    d0.rounded_rectangle((X0, gy0, X1, gy1), radius=20, fill=(10, 15, 24, 238), outline=(255, 255, 255, 40), width=1)
    _draw_tracked_text(d0, (IX0, gy0 + 26), "FIRST HALF GOALS" if is_ht else "GOALS & ASSISTS", load_font("condensed", 25), (*accent, 255), tracking=2)
    d0.line((IX0, gy0 + 68, IX1, gy0 + 68), fill=(255, 255, 255, 26), width=1)
    d0.line((CX, gy0 + 82, CX, gy1 - 24), fill=(255, 255, 255, 24), width=1)

    h_rows = match.get("home_goal_rows") or [{"scorer": g, "minute": "", "assist": ""} for g in (match.get("home_goals") or [])]
    a_rows = match.get("away_goal_rows") or [{"scorer": g, "minute": "", "assist": ""} for g in (match.get("away_goals") or [])]
    gf = load_font("bold", 25)
    af = load_font("medium", 21)

    max_rows = max(len(h_rows[:6]), len(a_rows[:6]), 1)
    row_pitch = 94 if max_rows <= 4 else (78 if max_rows == 5 else 68)

    gy = gy0 + 96
    if not h_rows:
        d0.text((IX0, gy), "No goals", font=gf, fill=(135, 150, 170, 255))
    for gr in h_rows[:6]:
        lbl = f"{gr['minute']}  {gr['scorer']}".strip() if gr.get("minute") else gr["scorer"]
        d0.text((IX0, gy), lbl[:24], font=gf, fill=(242, 246, 252, 255))
        if gr.get("assist"):
            d0.text((IX0, gy + 32), f"Asst: {gr['assist'][:24]}", font=af, fill=(56, 189, 248, 255))
        gy += row_pitch

    gy = gy0 + 96
    ax0 = CX + 28
    if not a_rows:
        d0.text((ax0, gy), "No goals", font=gf, fill=(135, 150, 170, 255))
    for gr in a_rows[:6]:
        lbl = f"{gr['minute']}  {gr['scorer']}".strip() if gr.get("minute") else gr["scorer"]
        d0.text((ax0, gy), lbl[:24], font=gf, fill=(242, 246, 252, 255))
        if gr.get("assist"):
            d0.text((ax0, gy + 32), f"Asst: {gr['assist'][:24]}", font=af, fill=(56, 189, 248, 255))
        gy += row_pitch

    # Studio lower third bar (symmetric 58..1022)
    bar_y0, bar_y1 = 1410, 1470
    d0.rectangle((X0, bar_y0, X1, bar_y1), fill=(15, 22, 34, 242))
    d0.rectangle((X0, bar_y0, X0 + 188, bar_y1), fill=(*accent, 255))
    d0.text((X0 + 22, bar_y0 + 16), "MATCHWIRE", font=load_font("black", 22), fill=(7, 11, 17, 255))
    d0.text((X0 + 210, bar_y0 + 17), f"{stage_label}  |  {league}", font=load_font("condensed", 22), fill=(210, 220, 232, 255))

    crd0_path = Path("matchwire_hud_0_card.png")
    crd0.save(crd0_path)
    huds.append({"kind": "match_panel", "frame": frm0_path, "card": crd0_path})

    # --- BEAT 1: 433 MATCH STATS + OPTIONAL TOP 4 STANDINGS ---
    frm1 = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
    _draw_masthead(ImageDraw.Draw(frm1), "PART 02 / 04", accent)
    frm1_path = Path("matchwire_hud_1_frame.png")
    frm1.save(frm1_path)

    crd1 = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
    d1 = ImageDraw.Draw(crd1)
    # Symmetrical Header Bar (58..1022)
    d1.rounded_rectangle((X0, 214, X1, 352), radius=16, fill=(10, 15, 24, 238), outline=(255, 255, 255, 40), width=1)
    d1.rectangle((X0, 214, X1, 219), fill=(*accent, 255))
    crd1 = _paste_bright_crest_yt(crd1, home_crest, 146, 283, 84)
    crd1 = _paste_bright_crest_yt(crd1, away_crest, WIDTH - 146, 283, 84)
    d1 = ImageDraw.Draw(crd1)
    h_txt = f"{home['abbr']}   {home['score']} - {away['score']}   {away['abbr']}"
    hf = load_font("black", 46)
    hb = d1.textbbox((0, 0), h_txt, font=hf)
    d1.text((CX - (hb[2] - hb[0]) // 2, 255), h_txt, font=hf, fill=(246, 248, 251, 255))

    stats_bottom = 1018 if standings else 1370
    d1.rounded_rectangle((X0, 374, X1, stats_bottom), radius=18, fill=(10, 15, 24, 238), outline=(255, 255, 255, 40), width=1)
    _draw_tracked_text(d1, (IX0, 408), "HALF TIME STATS" if is_ht else "TEAM MATCH STATISTICS", load_font("condensed", 24), (*accent, 255), tracking=2)
    d1.line((IX0, 452, IX1, 452), fill=(255, 255, 255, 24), width=1)

    sf_num = load_font("black", 32 if standings else 35)
    sf_lbl = load_font("semibold", 25 if standings else 27)
    row_step = 108 if standings else 166
    row_y = 478 if standings else 504
    for row in stats[:5]:
        d1.text((IX0, row_y), str(row["home"]), font=sf_num, fill=(246, 248, 251, 255))
        ab = d1.textbbox((0, 0), str(row["away"]), font=sf_num)
        d1.text((IX1 - (ab[2] - ab[0]), row_y), str(row["away"]), font=sf_num, fill=(246, 248, 251, 255))
        lb = d1.textbbox((0, 0), row["label"], font=sf_lbl)
        d1.text((CX - (lb[2] - lb[0]) // 2, row_y + 4), row["label"], font=sf_lbl, fill=(182, 196, 212, 255))

        bx0, bx1, by = IX0, IX1, row_y + (50 if standings else 58)
        bw = bx1 - bx0
        tot = max(row["h_num"] + row["a_num"], 1.0)
        hw = int(bw * (row["h_num"] / tot))
        hw = max(24, min(bw - 24, hw))
        d1.rounded_rectangle((bx0, by, bx1, by + 14), radius=7, fill=(24, 34, 48, 255))
        d1.rounded_rectangle((bx0, by, bx0 + hw - 3, by + 14), radius=7, fill=(16, 185, 129, 255))
        d1.rounded_rectangle((bx0 + hw + 3, by, bx1, by + 14), radius=7, fill=(56, 189, 248, 255))
        row_y += row_step

    if standings:
        ty0, ty1 = 1040, 1370
        d1.rounded_rectangle((X0, ty0, X1, ty1), radius=18, fill=(10, 15, 24, 240), outline=(255, 255, 255, 40), width=1)
        _draw_tracked_text(d1, (IX0, ty0 + 22), f"{league}  •  TABLE IMPACT", load_font("condensed", 23), (*accent, 255), tracking=2)
        d1.text((796, ty0 + 24), "P", font=load_font("condensed", 21), fill=(145, 160, 178, 255))
        d1.text((898, ty0 + 24), "PTS", font=load_font("condensed", 21), fill=(145, 160, 178, 255))
        d1.line((IX0, ty0 + 62, IX1, ty0 + 62), fill=(255, 255, 255, 24), width=1)

        ry = ty0 + 78
        for idx_s, srow in enumerate(standings):
            prev_rank = standings[idx_s - 1]["rank"] if idx_s > 0 else srow["rank"]
            has_gap = idx_s > 0 and (srow["rank"] - prev_rank > 1)
            if idx_s > 0:
                d1.line((IX0, ry - 8, IX1, ry - 8), fill=(56, 189, 248, 95) if has_gap else (255, 255, 255, 18), width=2 if has_gap else 1)

            is_mt = bool(srow.get("is_match_team"))
            if is_mt:
                d1.rounded_rectangle((IX0 - 12, ry - 2, IX1 + 12, ry + 50), radius=10, fill=(22, 42, 66, 235), outline=(59, 130, 246, 130), width=1)

            mv = int(srow.get("move") or 0)
            rk_col = (16, 185, 129, 255) if (is_mt and mv > 0) else ((248, 113, 113, 255) if (is_mt and mv < 0) else ((248, 250, 252, 255) if is_mt else (178, 192, 210, 255)))
            d1.text((IX0, ry + 8), str(srow["rank"]), font=load_font("black", 26), fill=rk_col)

            tc = download_crest(srow.get("logo") or "", Path(f"matchwire_yt_tbl_crest_{idx_s}.png"))
            if tc and tc.exists():
                try:
                    tci = Image.open(tc).convert("RGBA")
                    crd1 = _paste_bright_crest_yt(crd1, tci, 164, ry + 22, 34)
                    d1 = ImageDraw.Draw(crd1)
                except Exception:
                    pass
            d1.text((204, ry + 8), str(srow["name"])[:19], font=load_font("black" if is_mt else "bold", 26), fill=(250, 252, 255, 255) if is_mt else (222, 230, 242, 255))

            mx = 682
            my = ry + 24
            if mv > 0:
                d1.polygon([(mx, my + 6), (mx + 14, my + 6), (mx + 7, my - 7)], fill=(16, 185, 129, 255))
                d1.text((mx + 19, ry + 10), f"+{mv}", font=load_font("black", 21), fill=(16, 185, 129, 255))
            elif mv < 0:
                d1.polygon([(mx, my - 7), (mx + 14, my - 7), (mx + 7, my + 6)], fill=(239, 68, 68, 255))
                d1.text((mx + 19, ry + 10), f"{mv}", font=load_font("black", 21), fill=(239, 68, 68, 255))
            elif is_mt:
                d1.rectangle((mx + 2, my - 2, mx + 16, my + 2), fill=(148, 163, 184, 220))

            d1.text((794, ry + 8), str(srow["played"]), font=load_font("medium", 25), fill=(182, 196, 212, 255))
            d1.text((902, ry + 8), str(srow["points"]), font=load_font("black", 27), fill=(246, 248, 251, 255))
            ry += 62

    bar_y0, bar_y1 = 1410, 1470
    d1.rectangle((X0, bar_y0, X1, bar_y1), fill=(15, 22, 34, 242))
    d1.rectangle((X0, bar_y0, X0 + 188, bar_y1), fill=(*accent, 255))
    d1.text((X0 + 22, bar_y0 + 16), "MATCHWIRE", font=load_font("black", 22), fill=(7, 11, 17, 255))
    d1.text((X0 + 210, bar_y0 + 17), f"MATCH STATS  |  {league}", font=load_font("condensed", 22), fill=(210, 220, 232, 255))

    crd1_path = Path("matchwire_hud_1_card.png")
    crd1.save(crd1_path)
    huds.append({"kind": "match_panel", "frame": frm1_path, "card": crd1_path})

    # --- BEAT 2: SOFASCORE MOTM SPOTLIGHT + UNDERRATED STAR + TOP PLAYER RATINGS ---
    frm2 = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
    _draw_masthead(ImageDraw.Draw(frm2), "PART 03 / 04", accent)
    frm2_path = Path("matchwire_hud_2_frame.png")
    frm2.save(frm2_path)

    crd2 = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
    d2 = ImageDraw.Draw(crd2)

    # Card A: SofaScore Electric-Blue MAN OF THE MATCH Spotlight (58..1022, y=214..686)
    d2.rounded_rectangle((X0, 214, X1, 686), radius=20, fill=(10, 15, 24, 242), outline=(59, 130, 246, 165), width=2)
    d2.rectangle((X0, 214, X1, 220), fill=(37, 99, 235, 255))

    # Right half player portrait cutout inside MOTM Spotlight
    crd2 = _paste_hero_portrait_yt(crd2, motm_img_path, cx=815, top_y=252, max_h=418, wide_w=360)
    d2 = ImageDraw.Draw(crd2)

    _draw_tracked_text(d2, (IX0, 246), "FIRST-HALF STANDOUT" if is_ht else "MAN OF THE MATCH", load_font("condensed", 22), (96, 165, 250, 255), tracking=2)
    if motm:
        headline_str = _motm_headline(motm)
        d2.text((IX0, 282), headline_str, font=load_font("black", 46), fill=(248, 250, 252, 255))

        # Electric-Blue SofaScore Rating Badge
        d2.rounded_rectangle((IX0, 356, IX0 + 132, 444), radius=14, fill=(37, 99, 235, 255))
        rt = f"{motm['rating']:.1f}"
        rf = load_font("black", 48)
        rb = d2.textbbox((0, 0), rt, font=rf)
        d2.text((IX0 + 66 - (rb[2] - rb[0]) // 2, 372), rt, font=rf, fill=(255, 255, 255, 255))

        d2.text((IX0 + 150, 358), motm["name"][:20], font=load_font("black", 33), fill=(246, 248, 251, 255))
        d2.text((IX0 + 150, 404), f"{motm['team_name']}  •  {motm.get('pos') or 'STAR'}", font=load_font("semibold", 23), fill=(168, 184, 204, 255))

        # Crisp Hairline-Divided Tabular Stat Rows (SofaScore style!)
        ks = motm.get("key_stats") or {}
        tab_rows = [
            ("GOALS / ASSISTS", f"{ks.get('goals', 0)}G  /  {ks.get('assists', 0)}A"),
            ("SHOTS (ON TARGET)", f"{ks.get('shots', 0)} ({ks.get('sot', 0)})"),
            ("SAVES" if ks.get("saves", 0) > 0 else "HIGHLIGHTS", f"{ks['saves']} Saves" if ks.get("saves", 0) > 0 else (motm.get("highlights") or "Top Performer")[:20]),
        ]
        ty = 472
        for k_lbl, v_lbl in tab_rows:
            d2.line((IX0, ty, 610, ty), fill=(255, 255, 255, 30), width=1)
            d2.text((IX0, ty + 16), k_lbl, font=load_font("condensed", 21), fill=(154, 170, 190, 255))
            vb = d2.textbbox((0, 0), v_lbl, font=load_font("bold", 24))
            d2.text((610 - (vb[2] - vb[0]), ty + 13), v_lbl, font=load_font("bold", 24), fill=(244, 248, 252, 255))
            ty += 62

    # Card B: Emerald UNDERRATED STAR (58..1022, y=708..924)
    d2.rounded_rectangle((X0, 708, X1, 924), radius=18, fill=(10, 15, 24, 240), outline=(16, 185, 129, 165), width=2)
    d2.rectangle((X0, 708, X1, 714), fill=(16, 185, 129, 255))
    _draw_tracked_text(d2, (IX0, 734), "UNDERRATED STAR", load_font("condensed", 22), (16, 185, 129, 255), tracking=2)
    if underrated:
        d2.rounded_rectangle((IX0, 774, IX0 + 124, 854), radius=12, fill=(16, 185, 129, 255))
        rt = f"{underrated['rating']:.1f}"
        rf = load_font("black", 44)
        rb = d2.textbbox((0, 0), rt, font=rf)
        d2.text((IX0 + 62 - (rb[2] - rb[0]) // 2, 788), rt, font=rf, fill=(7, 11, 17, 255))

        d2.text((IX0 + 144, 774), underrated["name"][:22], font=load_font("black", 33), fill=(246, 248, 251, 255))
        d2.text((IX0 + 144, 822), f"{underrated['team_name']}  •  {underrated.get('pos') or 'KEY'}", font=load_font("semibold", 22), fill=(176, 192, 210, 255))
        d2.text((IX0, 874), (underrated.get("highlights") or "Unsung Hero")[:34], font=load_font("bold", 24), fill=(16, 185, 129, 255))
        crd2 = _paste_circle_inset_yt(crd2, und_img_path, cx=910, cy=816, diameter=134, border_color=(16, 185, 129, 235))
        d2 = ImageDraw.Draw(crd2)

    # Card C: TOP PLAYER RATINGS 2x2 Grid (58..1022, y=946..1370)
    d2.rounded_rectangle((X0, 946, X1, 1370), radius=18, fill=(10, 15, 24, 238), outline=(255, 255, 255, 40), width=1)
    _draw_tracked_text(d2, (IX0, 974), "TOP PLAYER RATINGS", load_font("condensed", 23), (*accent, 255), tracking=2)
    d2.line((IX0, 1014, IX1, 1014), fill=(255, 255, 255, 24), width=1)

    grid_gap = 20
    tile_w = (IX1 - IX0 - grid_gap) // 2
    tile_h = 148
    for idx_r, pr in enumerate(top_ratings[:4]):
        col_i = idx_r % 2
        row_i = idx_r // 2
        px0 = IX0 + col_i * (tile_w + grid_gap)
        py0 = 1034 + row_i * (tile_h + 18)
        d2.rounded_rectangle((px0, py0, px0 + tile_w, py0 + tile_h), radius=14, fill=(17, 24, 36, 235), outline=(255, 255, 255, 28), width=1)
        pill_col = (37, 99, 235, 255) if idx_r == 0 else ((16, 185, 129, 255) if pr["rating"] >= 7.8 else (245, 158, 11, 255))
        pill_fg = (255, 255, 255, 255) if idx_r == 0 else (7, 11, 17, 255)
        d2.rounded_rectangle((px0 + 18, py0 + 20, px0 + 104, py0 + 68), radius=8, fill=pill_col)
        rt = f"{pr['rating']:.1f}"
        rf = load_font("black", 27)
        rb = d2.textbbox((0, 0), rt, font=rf)
        d2.text((px0 + 61 - (rb[2] - rb[0]) // 2, py0 + 28), rt, font=rf, fill=pill_fg)
        d2.text((px0 + 120, py0 + 28), f"{pr['team_abbr']}  •  {pr.get('pos') or ''}", font=load_font("condensed", 21), fill=(168, 182, 198, 255))
        d2.text((px0 + 18, py0 + 80), pr["name"][:20], font=load_font("bold", 25), fill=(244, 247, 251, 255))
        d2.text((px0 + 18, py0 + 112), (pr.get("highlights") or "Solid display")[:24], font=load_font("medium", 19), fill=(148, 164, 184, 255))

    bar_y0, bar_y1 = 1410, 1470
    d2.rectangle((X0, bar_y0, X1, bar_y1), fill=(15, 22, 34, 242))
    d2.rectangle((X0, bar_y0, X0 + 188, bar_y1), fill=(*accent, 255))
    d2.text((X0 + 22, bar_y0 + 16), "MATCHWIRE", font=load_font("black", 22), fill=(7, 11, 17, 255))
    d2.text((X0 + 210, bar_y0 + 17), f"PLAYER RATINGS  |  {league}", font=load_font("condensed", 22), fill=(210, 220, 232, 255))

    crd2_path = Path("matchwire_hud_2_card.png")
    crd2.save(crd2_path)
    huds.append({"kind": "match_panel", "frame": frm2_path, "card": crd2_path})

    # --- BEAT 3: OFFICIAL OUTRO ---
    hud3 = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
    d3 = ImageDraw.Draw(hud3)
    d3.rectangle((0, 0, WIDTH, 5), fill=(255, 255, 255, 38))
    center_x = WIDTH // 2
    if LOGO_PATH.exists():
        logo_size = 480
        logo_img = Image.open(LOGO_PATH).convert("RGBA").resize((logo_size, logo_size), Image.Resampling.LANCZOS)
        badge_glow = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
        ImageDraw.Draw(badge_glow).ellipse((center_x - 250, 200, center_x + 250, 700), fill=(*accent, 52))
        badge_glow = badge_glow.filter(ImageFilter.GaussianBlur(60))
        hud3 = Image.alpha_composite(hud3, badge_glow)
        hud3.alpha_composite(logo_img, (center_x - logo_size // 2, 210))
        d3 = ImageDraw.Draw(hud3)
        outro_top = 755
    else:
        outro_top = 735

    d3.rounded_rectangle((76, outro_top, 1004, outro_top + 510), radius=14, fill=(10, 15, 24, 232), outline=(255, 255, 255, 36), width=1)
    d3.rectangle((76, outro_top, 1004, outro_top + 4), fill=(*accent, 245))
    k_font = load_font("condensed", 23)
    k_txt = "JOIN THE DEBATE"
    kw = sum((d3.textbbox((0, 0), c, font=k_font)[2] - d3.textbbox((0, 0), c, font=k_font)[0]) + 4 for c in k_txt) - 4
    _draw_tracked_text(d3, (center_x - kw // 2, outro_top + 46), k_txt, k_font, (*accent, 255), tracking=4)

    q_prompt = "How will the second half play out?" if is_ht else "Who was your real Man of the Match?"
    q_font, q_lines, q_step = _fit_text_block(d3, q_prompt, "black", (38, 34, 30), 780, 2)
    qy = outro_top + 102
    for ql in q_lines:
        qb = d3.textbbox((0, 0), ql, font=q_font)
        d3.text((center_x - (qb[2] - qb[0]) // 2, qy), ql, font=q_font, fill=(246, 248, 251, 255))
        qy += q_step

    d3.line((136, outro_top + 234, 944, outro_top + 234), fill=(255, 255, 255, 30), width=1)
    for txt, y_off, fnt, col in (
        ("Follow @matchwirenews", 272, load_font("bold", 38), (246, 248, 251, 255)),
        ("Full match stats card on Telegram @matchwirenews", 346, load_font("medium", 24), (178, 192, 208, 255)),
        ("Subscribe for daily football updates", 412, load_font("semibold", 28), (*accent, 255)),
    ):
        bb = d3.textbbox((0, 0), txt, font=fnt)
        d3.text((center_x - (bb[2] - bb[0]) // 2, outro_top + y_off), txt, font=fnt, fill=col)

    outro_path = Path("matchwire_hud_3_outro.png")
    hud3.save(outro_path)
    huds.append({"kind": "outro", "outro": outro_path})

    return beats, visuals, huds, accent


def render_news_telegram_card(enriched: dict, out_path: Path = Path("matchwire_tg_news.png")) -> Path:
    """Render a crisp 1152x1536 (3:4) Matchwire Broadcast News Card PNG for Telegram."""
    W, H = 1152, 1536  # Exact 3:4 portrait poster
    cls = enriched["classification"]
    accent = cls["accent"]
    badge = cls["badge"]
    title = clean_text(enriched.get("title", ""))

    img_paths = enriched.get("_image_paths") or []
    src_img = None
    for p in img_paths:
        if Path(p).exists():
            src_img = Image.open(p).convert("RGB")
            break
    if src_img is None:
        src_img = Image.open(_build_stadium_fallback(accent)).convert("RGB")

    canvas = Image.new("RGBA", (W, H), (7, 11, 17, 255))
    # Top hero visual stage (1152x790 -> ~1.45:1 framing prevents face/forehead crop)
    hero_h = 790
    hero = ImageOps.fit(src_img, (W, hero_h), method=Image.Resampling.LANCZOS, centering=(0.5, 0.14)).convert("RGBA")
    canvas.alpha_composite(hero, (0, 0))

    # Top masthead scrim + velvety bottom fade into obsidian
    overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    do = ImageDraw.Draw(overlay)
    for y in range(0, 150):
        a = int(175 * (1 - y / 150) ** 1.3)
        do.line((0, y, W, y), fill=(7, 11, 17, a))
    for y in range(380, hero_h + 15):
        ratio = (y - 380) / float(hero_h + 15 - 380)
        a = int(255 * (ratio ** 1.42))
        do.line((0, y, W, y), fill=(7, 11, 17, a))
    do.rectangle((0, hero_h + 15, W, H), fill=(7, 11, 17, 255))
    canvas = Image.alpha_composite(canvas, overlay)

    story_assets = enriched.get("_story_assets") or {}

    # Top-right circular inset portrait (e.g. Manager / 2nd key person)
    inset_p = story_assets.get("inset_portrait_path")
    if inset_p and Path(inset_p).exists():
        try:
            in_im = ImageOps.fit(
                Image.open(inset_p).convert("RGB"),
                (184, 184),
                method=Image.Resampling.LANCZOS,
                centering=(0.5, 0.16),
            ).convert("RGBA")
            mask = Image.new("L", (184, 184), 0)
            ImageDraw.Draw(mask).ellipse((0, 0, 184, 184), fill=255)
            ix, iy = W - 242, 122
            sdw = Image.new("RGBA", (W, H), (0, 0, 0, 0))
            ImageDraw.Draw(sdw).ellipse((ix - 6, iy - 4, ix + 190, iy + 192), fill=(0, 0, 0, 150))
            sdw = sdw.filter(ImageFilter.GaussianBlur(8))
            canvas = Image.alpha_composite(canvas, sdw)
            canvas.paste(in_im, (ix, iy), mask)
            ImageDraw.Draw(canvas).ellipse((ix - 3, iy - 3, ix + 187, iy + 187), outline=(246, 248, 251, 240), width=4)
        except Exception:
            pass

    # Optional club crest medallion integrated below top-right inset
    crest_path = story_assets.get("crest_path")
    club_name = story_assets.get("club_name") or ""
    if crest_path and Path(crest_path).exists():
        try:
            crest_img = Image.open(crest_path).convert("RGBA")
            _paste_crest_medallion(canvas, crest_img, x=W - 186, y=545, box_size=128, accent=accent, club_label=club_name)
        except Exception:
            pass

    d = ImageDraw.Draw(canvas)
    d.rectangle((0, 0, W, 6), fill=(*accent, 255))

    # Top Masthead
    d.rectangle((54, 46, 68, 60), fill=(220, 38, 38, 255))
    _draw_tracked_text(d, (84, 38), "MATCHWIRE", load_font("black", 26), (246, 248, 251, 255), tracking=4)

    tag_f = load_font("condensed", 22)
    pill_txt = badge.upper()
    tb = d.textbbox((0, 0), pill_txt, font=tag_f)
    tw = tb[2] - tb[0]
    d.rounded_rectangle((W - 54 - tw - 32, 34, W - 54, 74), radius=7, fill=(10, 15, 24, 215), outline=(255, 255, 255, 45), width=1)
    d.text((W - 54 - tw - 16, 42), pill_txt, font=tag_f, fill=(210, 220, 232, 255))

    # High-contrast Accent Kicker Pill
    pill_fill = (250, 204, 21, 255) if badge.upper() in ("BREAKING", "TRANSFER", "OFFICIAL", "INJURY") else (*accent, 255)
    kick_txt = "BREAKING NEWS  •  MATCHWIRE" if badge.upper() in ("BREAKING", "FOOTBALL NEWS") else f"{badge.upper()}  •  MATCHWIRE"
    kf = load_font("condensed", 24)
    kb = d.textbbox((0, 0), kick_txt, font=kf)
    d.rounded_rectangle((54, 658, 54 + (kb[2] - kb[0]) + 32, 700), radius=7, fill=pill_fill)
    d.text((70, 666), kick_txt, font=kf, fill=(10, 14, 20, 255))

    # Bold Uppercase Condensed/Black Headline
    h_font, h_lines, h_step = _fit_text_block(d, title.upper(), "black", (54, 48, 42, 36), W - 108, 3)
    hy = 724
    for line in h_lines:
        d.text((54, hy), line, font=h_font, fill=(246, 248, 251, 255))
        hy += h_step

    # Story breakdown glass box (crisp scannable highlights instead of cramped wall of text)
    bullets = [clean_text(b) for b in (enriched.get("bullets") or []) if clean_text(b) and clean_text(b).lower() != title.lower()]
    if not bullets:
        fb_sum = clean_text(enriched.get("summary", ""))
        if fb_sum and fb_sum.lower() != title.lower():
            bullets = [fb_sum]
        else:
            paragraphs = enriched.get("paragraphs") or []
            bullets = [paragraphs[0]] if paragraphs else ["Latest verified football update from Matchwire."]
    key_points = [_trim_sentence(b, 148) for b in bullets[:2]]

    box_top = max(926, hy + 28)
    box_bottom = 1424
    d.rounded_rectangle((54, box_top, W - 54, box_bottom), radius=16, fill=(13, 20, 32, 245), outline=(255, 255, 255, 38), width=1)
    d.rectangle((54, box_top + 14, 59, box_bottom - 14), fill=(*accent, 255))

    _draw_tracked_text(d, (84, box_top + 26), "KEY STORY HIGHLIGHTS", load_font("condensed", 22), (*accent, 255), tracking=2)
    sy = box_top + 72
    max_text_w = W - 200
    for kp_idx, kp in enumerate(key_points):
        max_l = 3 if len(key_points) == 2 else 5
        s_font, s_lines, s_step = _fit_text_block(d, kp, "medium", (31, 28, 25), max_text_w, max_l)
        if sy + len(s_lines) * s_step > box_bottom - 18:
            break
        d.rounded_rectangle((84, sy + 9, 94, sy + 19), radius=3, fill=(*accent, 255))
        for sline in s_lines:
            d.text((112, sy), sline, font=s_font, fill=(228, 236, 245, 255))
            sy += s_step
        if kp_idx == 0 and len(key_points) > 1 and sy + 20 < box_bottom - 40:
            sy += 12
            d.line((84, sy, W - 84, sy), fill=(255, 255, 255, 24), width=1)
            sy += 18

    # Bottom Footer
    d.text((54, 1468), "MATCHWIRE", font=load_font("black", 24), fill=(220, 228, 238, 255))
    ch_txt = "@matchwirenews"
    cb = d.textbbox((0, 0), ch_txt, font=load_font("bold", 25))
    d.text((W - 54 - (cb[2] - cb[0]), 1466), ch_txt, font=load_font("bold", 25), fill=(*accent, 255))

    canvas.convert("RGB").save(out_path, "PNG")
    return out_path


def _build_full_table_package(table_pkg: dict) -> tuple[list[dict], list[dict], list[dict], tuple[int, int, int]]:
    """Build 3-beat dead-center (CX=540) Full League Standings Update YouTube Short."""
    accent = (16, 185, 129)
    CX = WIDTH // 2
    X0, X1 = 58, 1022
    IX0, IX1 = 96, 984

    league = str(table_pkg.get("league", "LEAGUE")).upper()
    rows = (table_pkg.get("table") or [])[:20]
    date_label = table_pkg.get("date_label") or ""
    m_count = int(table_pkg.get("match_count") or 0)
    results = table_pkg.get("matches_summary") or []

    # Download crests concurrently for clean rows
    from concurrent.futures import ThreadPoolExecutor
    crest_imgs: dict[str, Image.Image | None] = {}
    def _dl_row(r):
        p = download_crest(r.get("logo") or "", Path(f"matchwire_yt_ftbl_{r['rank']}.png"))
        if p and p.exists():
            try:
                return str(r["rank"]), Image.open(p).convert("RGBA")
            except Exception:
                pass
        return str(r["rank"]), None
    with ThreadPoolExecutor(max_workers=8) as pool:
        for rk_s, cim in pool.map(_dl_row, rows):
            crest_imgs[rk_s] = cim

    # Voiceover beats
    top1 = rows[0] if rows else {"name": "Leaders", "points": "0"}
    top2 = rows[1] if len(rows) > 1 else None
    gap_txt = ""
    if top2:
        try:
            diff = int(top1["points"]) - int(top2["points"])
            gap_txt = (
                f"leading {top2['name']} by {diff} points"
                if diff > 0
                else f"level on {top1['points']} points with {top2['name']}"
            )
        except Exception:
            pass

    s0 = f"{table_pkg.get('league', 'League')} points table update! With all {m_count} matches completed, {top1['name']} sit top with {top1['points']} points"
    if gap_txt:
        s0 += f", {gap_txt}."
    else:
        s0 += "."

    if len(rows) > 10:
        b3 = ", ".join(r["name"] for r in rows[-3:])
        s1 = f"In the lower half and relegation zone, {b3} face a huge battle for survival."
    elif results:
        s1 = f"Key scores included {', '.join(results[:2])}."
    else:
        s1 = f"Every club in the {table_pkg.get('league', 'league')} knows where they stand after tonight's action."

    s2 = f"Where does your club finish this season? Comment below and follow Matchwire for full tables and match stats!"

    beats = [
        {"kind": "hook", "speech": _clean_for_speech(s0)},
        {"kind": "story", "speech": _clean_for_speech(s1)},
        {"kind": "outro", "speech": _clean_for_speech(s2)},
    ]

    visuals = []
    for i in range(3):
        bg = Image.new("RGB", (540, 960), (7, 11, 17))
        glow = Image.new("RGBA", (540, 960), (0, 0, 0, 0))
        gd = ImageDraw.Draw(glow)
        gd.ellipse((-80, 70 + i * 45, 340, 480 + i * 45), fill=(*accent, 42))
        gd.ellipse((220, 290 - i * 25, 620, 680 - i * 25), fill=(37, 99, 235, 36))
        glow = glow.filter(ImageFilter.GaussianBlur(55))
        bg = Image.alpha_composite(bg.convert("RGBA"), glow).convert("RGB")
        bg_path = Path(f"matchwire_tbl_bg_{i}.jpg")
        bg.save(bg_path, "JPEG", quality=92)
        visuals.append({"bg": bg_path})

    def _draw_table_beat(slice_rows: list[dict], title_sub: str, part_lbl: str, idx_b: int, total_teams: int) -> dict:
        frm = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
        _draw_masthead(ImageDraw.Draw(frm), part_lbl, accent)
        frm_path = Path(f"matchwire_tbl_hud_{idx_b}_frame.png")
        frm.save(frm_path)

        crd = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
        d = ImageDraw.Draw(crd)
        d.rounded_rectangle((X0, 214, X1, 1370), radius=20, fill=(10, 15, 24, 242), outline=(255, 255, 255, 42), width=1)
        d.rectangle((X0, 214, X1, 220), fill=(*accent, 255))

        _draw_tracked_text(d, (IX0, 246), f"{league}  •  {title_sub}", load_font("condensed", 24), (*accent, 255), tracking=2)
        d.text((IX0, 282), f"All {m_count} Matches Completed ({date_label})", font=load_font("medium", 21), fill=(158, 174, 194, 255))

        hdr_y = 332
        hf = load_font("condensed", 21)
        d.text((IX0, hdr_y), "#", font=hf, fill=(145, 160, 178, 255))
        d.text((IX0 + 114, hdr_y), "CLUB", font=hf, fill=(145, 160, 178, 255))
        for lbl, cx in (("P", 705), ("GD", 810), ("PTS", 924)):
            hb = d.textbbox((0, 0), lbl, font=hf)
            d.text((cx - (hb[2] - hb[0]) // 2, hdr_y), lbl, font=hf, fill=(145, 160, 178, 255))
        d.line((IX0, 368, IX1, 368), fill=(255, 255, 255, 28), width=1)

        ry = 384
        pitch = min(94, (1350 - 384) // max(1, len(slice_rows)))
        for idx_r, srow in enumerate(slice_rows):
            rk = int(srow["rank"])
            if idx_r % 2 == 0:
                d.rounded_rectangle((IX0 - 12, ry + 2, IX1 + 12, ry + pitch - 6), radius=10, fill=(16, 24, 38, 185))
            zone_col = None
            if rk <= 4:
                zone_col = (16, 185, 129, 255)
            elif rk <= 6:
                zone_col = (56, 189, 248, 255)
            elif total_teams >= 14 and rk > total_teams - 3:
                zone_col = (239, 68, 68, 255)
            if zone_col:
                d.rounded_rectangle((IX0 - 12, ry + 10, IX0 - 6, ry + pitch - 14), radius=3, fill=zone_col)

            rk_col = zone_col if zone_col else (188, 200, 216, 255)
            d.text((IX0 + 2, ry + (pitch - 28) // 2), str(rk), font=load_font("black", 26), fill=rk_col)

            cim = crest_imgs.get(str(rk))
            if cim:
                crd = _paste_bright_crest_yt(crd, cim, IX0 + 76, ry + pitch // 2 - 2, 36)
                d = ImageDraw.Draw(crd)

            d.text((IX0 + 114, ry + (pitch - 28) // 2), str(srow["name"])[:19], font=load_font("black" if rk <= 4 else "bold", 27), fill=(248, 250, 252, 255))
            for val, cx, col, fnt in (
                (srow["played"], 705, (186, 200, 216, 255), load_font("medium", 25)),
                (srow["gd"], 810, (56, 189, 248, 255) if str(srow["gd"]).startswith("+") else (196, 208, 222, 255), load_font("semibold", 25)),
                (srow["points"], 924, (248, 250, 252, 255), load_font("black", 28)),
            ):
                vb = d.textbbox((0, 0), str(val), font=fnt)
                d.text((cx - (vb[2] - vb[0]) // 2, ry + (pitch - 28) // 2), str(val), font=fnt, fill=col)
            ry += pitch

        bar_y0, bar_y1 = 1410, 1470
        d.rectangle((X0, bar_y0, X1, bar_y1), fill=(15, 22, 34, 242))
        d.rectangle((X0, bar_y0, X0 + 188, bar_y1), fill=(*accent, 255))
        d.text((X0 + 22, bar_y0 + 16), "MATCHWIRE", font=load_font("black", 22), fill=(7, 11, 17, 255))
        d.text((X0 + 210, bar_y0 + 17), f"STANDINGS  |  {league}", font=load_font("condensed", 22), fill=(210, 220, 232, 255))

        crd_path = Path(f"matchwire_tbl_hud_{idx_b}_card.png")
        crd.save(crd_path)
        return {"kind": "match_panel", "frame": frm_path, "card": crd_path}

    huds: list[dict] = []
    top_slice = rows[:10]
    huds.append(_draw_table_beat(top_slice, "POINTS TABLE (TOP 10)", f"{league} • TABLE", 0, len(rows)))

    if len(rows) > 10:
        bot_slice = rows[10:20]
        huds.append(_draw_table_beat(bot_slice, f"STANDINGS (11 - {rows[-1]['rank']})", "PART 02 / 03", 1, len(rows)))
    else:
        # Show latest matchday scores if <= 10 teams
        frm1 = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
        _draw_masthead(ImageDraw.Draw(frm1), "PART 02 / 03", accent)
        frm1_path = Path("matchwire_tbl_hud_1_frame.png")
        frm1.save(frm1_path)
        crd1 = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
        d1 = ImageDraw.Draw(crd1)
        d1.rounded_rectangle((X0, 214, X1, 1370), radius=20, fill=(10, 15, 24, 242), outline=(255, 255, 255, 42), width=1)
        _draw_tracked_text(d1, (IX0, 250), f"{league}  •  TODAY'S RESULTS", load_font("condensed", 25), (*accent, 255), tracking=2)
        sy = 330
        for res in results[:8]:
            d1.rounded_rectangle((IX0, sy, IX1, sy + 96), radius=12, fill=(17, 24, 36, 230), outline=(255, 255, 255, 24), width=1)
            d1.text((IX0 + 28, sy + 30), res[:36], font=load_font("bold", 30), fill=(246, 248, 251, 255))
            sy += 116
        crd1_path = Path("matchwire_tbl_hud_1_card.png")
        crd1.save(crd1_path)
        huds.append({"kind": "match_panel", "frame": frm1_path, "card": crd1_path})

    # Beat 2: Official Matchwire Outro
    hud2 = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
    d2 = ImageDraw.Draw(hud2)
    d2.rectangle((0, 0, WIDTH, 5), fill=(255, 255, 255, 38))
    if LOGO_PATH.exists():
        logo_img = Image.open(LOGO_PATH).convert("RGBA").resize((480, 480), Image.Resampling.LANCZOS)
        badge_glow = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
        ImageDraw.Draw(badge_glow).ellipse((CX - 250, 200, CX + 250, 700), fill=(*accent, 52))
        badge_glow = badge_glow.filter(ImageFilter.GaussianBlur(60))
        hud2 = Image.alpha_composite(hud2, badge_glow)
        hud2.alpha_composite(logo_img, (CX - 240, 210))
        d2 = ImageDraw.Draw(hud2)
        outro_top = 755
    else:
        outro_top = 735
    d2.rounded_rectangle((76, outro_top, 1004, outro_top + 480), radius=14, fill=(10, 15, 24, 232), outline=(255, 255, 255, 36), width=1)
    d2.rectangle((76, outro_top, 1004, outro_top + 4), fill=(*accent, 245))
    k_txt = "FULL TABLE UPDATES"
    kf = load_font("condensed", 23)
    kw = sum((d2.textbbox((0, 0), c, font=kf)[2] - d2.textbbox((0, 0), c, font=kf)[0]) + 4 for c in k_txt) - 4
    _draw_tracked_text(d2, (CX - kw // 2, outro_top + 46), k_txt, kf, (*accent, 255), tracking=4)
    q_font, q_lines, q_step = _fit_text_block(d2, "Where does your club finish?", "black", (40, 34, 30), 780, 2)
    qy = outro_top + 106
    for ql in q_lines:
        qb = d2.textbbox((0, 0), ql, font=q_font)
        d2.text((CX - (qb[2] - qb[0]) // 2, qy), ql, font=q_font, fill=(246, 248, 251, 255))
        qy += q_step
    cta_txt = "Follow @matchwirenews"
    cf = load_font("bold", 34)
    cb = d2.textbbox((0, 0), cta_txt, font=cf)
    d2.text((CX - (cb[2] - cb[0]) // 2, outro_top + 270), cta_txt, font=cf, fill=(246, 248, 251, 255))
    sub_txt = "Instant full league tables & ratings after every matchday"
    sf = load_font("medium", 24)
    sb = d2.textbbox((0, 0), sub_txt, font=sf)
    d2.text((CX - (sb[2] - sb[0]) // 2, outro_top + 332), sub_txt, font=sf, fill=(168, 182, 198, 255))

    hud2_path = Path("matchwire_tbl_hud_2_outro.png")
    hud2.save(hud2_path)
    huds.append({"kind": "outro", "outro": hud2_path})

    return beats, visuals, huds, accent


def main():
    print("=================================")
    print("MATCHWIRE STUDIO BROADCAST v5")
    print("=================================")

    if "--table-file" in sys.argv:
        idx = sys.argv.index("--table-file")
        if idx + 1 >= len(sys.argv):
            raise RuntimeError("Missing table file path")
        table_file = Path(sys.argv[idx + 1])
        table_pkg = json.loads(table_file.read_text())
        beats, visuals, huds, accent = _build_full_table_package(table_pkg)
        print(f"📊 Full Standings Short: {table_pkg.get('league')} ({table_pkg.get('date_label')})")
        voiceover = generate_voiceover(beats)
        if voiceover:
            print(f"🎙️ Sports anchor voiceover ready ({sum(voiceover['durations']):.1f}s across {len(beats)} beats)")
        print(f"🎬 Rendering Matchwire Table Short (1080x1920 @ {FPS}fps)...")
        total_dur = create_video(visuals, huds, accent, voiceover)
        print(f"✅ Matchwire Short ready: {OUTPUT} ({total_dur:.1f}s)")
        return

    if "--match-file" in sys.argv:
        idx = sys.argv.index("--match-file")
        if idx + 1 >= len(sys.argv):
            raise RuntimeError("Missing match file path")
        match_file = Path(sys.argv[idx + 1])
        match = json.loads(match_file.read_text())
        beats, visuals, huds, accent = _build_match_recap_package(match)
        home = match["home"]
        away = match["away"]
        print(f"⚽ Match Recap: {home['short']} {home['score']}-{away['score']} {away['short']} ({match.get('league', 'Football')})")
        voiceover = generate_voiceover(beats)
        if voiceover:
            print(f"🎙️ Sports anchor voiceover ready ({sum(voiceover['durations']):.1f}s across {len(beats)} beats)")
        print(f"🎬 Rendering Matchwire Match Recap Short (1080x1920 @ {FPS}fps)...")
        total_dur = create_video(visuals, huds, accent, voiceover)
        print(f"✅ Matchwire Short ready: {OUTPUT} ({total_dur:.1f}s)")
        return

    if "--story-file" in sys.argv:
        idx = sys.argv.index("--story-file")
        if idx + 1 >= len(sys.argv):
            raise RuntimeError("Missing story file path")
        story_file = Path(sys.argv[idx + 1])
        article = json.loads(story_file.read_text())
        for field in ("title", "source", "link"):
            if field not in article:
                raise RuntimeError(f"Queued story missing field: {field}")
        print("📦 Queue story loaded.")
    else:
        article = get_latest_news()

    if "--metadata-only" in sys.argv:
        Path("matchwire_latest.json").write_text(
            json.dumps(
                {
                    "title": article["title"],
                    "source": article["source"],
                    "link": article["link"],
                },
                indent=2,
            )
        )
        return

    enriched = enrich_article(article)
    cls = enriched["classification"]
    beats = enriched["beats"]

    tg_card = render_news_telegram_card(enriched, Path("matchwire_tg_news.png"))
    print(f"🖼️ Telegram Share Card ready: {tg_card}")

    Path("matchwire_latest.json").write_text(
        json.dumps(
            {
                "title": enriched["title"],
                "source": enriched["source"],
                "link": enriched["link"],
                "summary": enriched.get("summary", ""),
                "bullets": enriched.get("bullets", []),
                "badge": cls["badge"],
                "hashtags": cls["hashtags"],
                "tags": cls["tags"],
                "tg_card": str(tg_card),
            },
            indent=2,
        )
    )

    print(f"📰 Story: {enriched['title']}")
    print(f"🏷️ Category: {cls['badge']} | Source: {enriched['source']} | Beats: {len(beats)}")

    visuals = prepare_beat_visuals(enriched["_image_paths"], len(beats), cls["accent"])
    huds = create_beat_huds(enriched)
    voiceover = generate_voiceover(beats)
    if voiceover:
        print(f"🎙️ Sports anchor voiceover ready ({sum(voiceover['durations']):.1f}s across {len(beats)} beats)")

    print(f"🎬 Rendering Storyteller Broadcast Short (1080x1920 @ {FPS}fps)...")
    total_dur = create_video(visuals, huds, cls["accent"], voiceover)
    print(f"✅ Matchwire Short ready: {OUTPUT} ({total_dur:.1f}s)")


if __name__ == "__main__":
    main()
