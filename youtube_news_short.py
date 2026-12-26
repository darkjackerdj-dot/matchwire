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

# ==========================================
# MATCHWIRE — STUDIO BROADCAST v4 (STORYTELLER)
# ==========================================

WIDTH = 1080
HEIGHT = 1920
FPS = 30
XFADE_DUR = 0.35

TTS_VOICE = "en-GB-RyanNeural"
TTS_RATE = "+9%"

OUTPUT = "matchwire_news_short.mp4"
BGM_PATH = Path(__file__).resolve().parent / "music" / "matchwire_bgm.mp3"
LOGO_PATH = Path(__file__).resolve().parent / "assets" / "matchwire_logo.png"

FEEDS = [
    ("BBC Sport", "https://feeds.bbci.co.uk/sport/football/rss.xml"),
    ("ESPN", "https://www.espn.com/espn/rss/soccer/news"),
    ("The Guardian", "https://www.theguardian.com/football/rss"),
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
    """Extract meta tags, JSON-LD, inline images, and all article <p> paragraphs."""

    def __init__(self):
        super().__init__()
        self.meta: dict[str, str] = {}
        self.paragraphs: list[str] = []
        self.images: list[str] = []
        self.json_ld: list[str] = []
        self._in_p = False
        self._in_ld = False
        self._in_skip = 0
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

        if tag == "img" and self._in_skip == 0:
            src = (attr_map.get("src") or attr_map.get("data-src") or "").strip()
            if src:
                self.images.append(html.unescape(src))
            return

        if tag in ("nav", "header", "footer", "aside", "script", "style", "noscript", "figcaption"):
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
        if tag in ("nav", "header", "footer", "aside", "script", "style", "noscript", "figcaption"):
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
        if self._in_p or self._in_ld:
            self._buf.append(data)


def _is_valid_paragraph(text: str, title: str) -> bool:
    if len(text) < 40 or len(text) > 550:
        return False
    if text.count("|") >= 2:
        return False
    lower = text.lower()
    if any(pat in lower for pat in BOILERPLATE_PATTERNS) or any(nav in lower for nav in ("live scores", "top scorers", "mail us", "premier league table")):
        return False
    if lower.strip(" .:-") == title.lower().strip(" .:-"):
        return False
    return True


def _image_dedup_key(url: str) -> str:
    # Collapse different sizes of same BBC/Guardian/ESPN photo into one key
    m = re.search(r"([a-f0-9-]{16,})", url.lower())
    if m:
        return m.group(1)
    return url.split("?")[0].rsplit("/", 1)[-1].lower()


def _is_good_image_url(url: str) -> bool:
    low = url.lower()
    if not low.startswith(("http://", "https://")):
        return False
    if any(bad in low for bad in ("logo", "icon", "avatar", "sprite", "favicon", "placeholder", "default-image", "width=140", "width=300", "/240/", "/320/", "overlay", ".svg", ".gif")):
        return False
    return True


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
    """Fetch complete article paragraphs + up to 3 distinct high-res images."""
    result: dict = {"images": [], "paragraphs": []}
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

    def _add_image(u: str):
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

    if raw_html:
        parser = _ArticleHTMLParser()
        try:
            parser.feed(raw_html)
        except Exception:
            pass

        ld_imgs, ld_desc = _extract_json_ld_fields(parser.json_ld)
        for key in ("og:image:secure_url", "og:image", "twitter:image", "twitter:image:src"):
            _add_image(parser.meta.get(key, ""))
        for u in ld_imgs:
            _add_image(u)
        for u in parser.images:
            _add_image(u)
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
        for u in espn_info.get("images", []):
            _add_image(u)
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
        return text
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
    for idx, url in enumerate(urls[:5]):
        try:
            req = urllib.request.Request(
                url,
                headers={
                    "User-Agent": BROWSER_HEADERS["User-Agent"],
                    "Accept": "image/avif,image/webp,image/jpeg,image/png,*/*",
                    "Referer": referer,
                },
            )
            with urllib.request.urlopen(req, timeout=12) as resp:
                ctype = (resp.headers.get("Content-Type") or "").lower()
                if ctype and not ctype.startswith("image/"):
                    continue
                data = resp.read(10 * 1024 * 1024)

            out_path = Path(f"matchwire_src_{idx}.jpg")
            out_path.write_bytes(data)
            with Image.open(out_path) as im:
                rgb = im.convert("RGB")
                w, h = rgb.size
                if w < 380 or h < 220:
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


def enrich_article(article: dict) -> dict:
    enriched = dict(article)
    title = clean_text(enriched.get("title", ""))
    link = enriched.get("link", "")

    details = fetch_article_details(link, title)
    candidate_urls = list(details.get("images") or [])
    rss_image = enriched.get("image")
    if rss_image and "width=140" not in rss_image:
        rss_clean = html.unescape(str(rss_image).strip())
        if _is_good_image_url(rss_clean) and rss_clean not in candidate_urls:
            candidate_urls.append(rss_clean)

    paragraphs = details.get("paragraphs") or []
    existing_summary = clean_text(enriched.get("summary", ""))
    if existing_summary and not paragraphs:
        paragraphs = [existing_summary]
    enriched["paragraphs"] = paragraphs

    classification = classify_story(title, " ".join(paragraphs[:2]) or existing_summary)
    enriched["classification"] = classification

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
    replacements = (
        (r"\bvs\.?\b", "versus"),
        (r"\bv\b", "versus"),
        (r"\bMan Utd\b", "Manchester United"),
        (r"\bMan City\b", "Manchester City"),
        (r"\bU\.S\.\b", "US"),
        (r"\bEFL\b", "E F L"),
        (r"\bUWCL\b", "Women's Champions League"),
        (r"\bPSG\b", "P S G"),
        (r"\s*[-–—]\s*live\b", ""),
    )
    for pat, repl in replacements:
        text = re.sub(pat, repl, text, flags=re.I)
    text = text.replace("...", ".").strip(" '\"“”‘’")
    return re.sub(r"\s+", " ", text).strip()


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


async def _synth_clip(text: str, out_path: Path) -> None:
    import edge_tts

    comm = edge_tts.Communicate(text, TTS_VOICE, rate=TTS_RATE)
    await comm.save(str(out_path))


def generate_voiceover(beats: list[dict]) -> dict | None:
    """Synthesize British sports-anchor narration per beat so cuts lock to speech."""
    paths = [Path(f"matchwire_vo_{i}.mp3") for i in range(len(beats))]
    try:
        import edge_tts  # noqa: F401

        async def _run_all():
            for beat, path in zip(beats, paths):
                await _synth_clip(beat["speech"], path)

        asyncio.run(_run_all())
        durations = [_probe_duration(p) for p in paths]
        return {"paths": paths, "durations": durations}
    except Exception as exc:
        print(f"⚠️ Voiceover skipped (falling back to BGM only): {exc}")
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


def _draw_pill(
    draw: ImageDraw.ImageDraw,
    xy: tuple[int, int],
    text: str,
    fnt: ImageFont.FreeTypeFont,
    bg_color: tuple[int, int, int, int],
    text_color: tuple[int, int, int, int],
    pad_x: int = 24,
    pad_y: int = 12,
    outline: tuple[int, int, int, int] | None = None,
    dot_color: tuple[int, int, int, int] | None = None,
) -> int:
    x, y = xy
    bbox = draw.textbbox((0, 0), text, font=fnt)
    tw = bbox[2] - bbox[0]
    th = bbox[3] - bbox[1]
    dot_offset = 24 if dot_color else 0
    pw = tw + pad_x * 2 + dot_offset
    ph = th + pad_y * 2

    draw.rounded_rectangle((x, y, x + pw, y + ph), radius=ph // 2, fill=bg_color, outline=outline, width=2 if outline else 0)
    if dot_color:
        r = 7
        cx = x + pad_x + r
        cy = y + ph // 2
        draw.ellipse((cx - r, cy - r, cx + r, cy + r), fill=dot_color)

    tx = x + pad_x + dot_offset
    ty = y + (ph - th) // 2 - bbox[1]
    draw.text((tx, ty), text, font=fnt, fill=text_color)
    return x + pw


def _draw_header(draw: ImageDraw.ImageDraw, badge_text: str, accent: tuple[int, int, int], right_tag: str | None = None):
    brand_font = load_font("black", 24)
    badge_font = load_font("bold", 24)

    next_x = _draw_pill(
        draw,
        (68, 150),
        "MATCHWIRE",
        brand_font,
        bg_color=(12, 19, 30, 232),
        text_color=(248, 250, 252, 255),
        outline=(*accent, 220),
        dot_color=(255, 59, 92, 255),
        pad_x=22,
        pad_y=12,
    )

    _draw_pill(
        draw,
        (next_x + 14, 150),
        badge_text.upper(),
        badge_font,
        bg_color=(*accent, 245),
        text_color=(8, 13, 20, 255),
        pad_x=22,
        pad_y=12,
    )

    if right_tag:
        tag_font = load_font("bold", 22)
        bbox = draw.textbbox((0, 0), right_tag, font=tag_font)
        tw = bbox[2] - bbox[0]
        _draw_pill(
            draw,
            (932 - (tw + 36), 152),
            right_tag,
            tag_font,
            bg_color=(12, 19, 30, 215),
            text_color=(215, 225, 235, 255),
            outline=(255, 255, 255, 65),
            pad_x=18,
            pad_y=11,
        )


def _draw_subtle_grid(img: Image.Image, accent: tuple[int, int, int]) -> Image.Image:
    overlay = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(overlay)
    for x in range(0, WIDTH, 90):
        d.line((x, 0, x, HEIGHT), fill=(255, 255, 255, 8), width=1)
    for y in range(0, HEIGHT, 90):
        d.line((0, y, WIDTH, y), fill=(255, 255, 255, 8), width=1)
    d.line((0, 320, WIDTH, 160), fill=(*accent, 22), width=3)
    return Image.alpha_composite(img.convert("RGBA"), overlay).convert("RGB")


def prepare_beat_visuals(image_paths: list[str], num_beats: int, accent: tuple[int, int, int]) -> list[dict]:
    """Prepare distinct photo crops & ambient studio backgrounds for every beat."""
    opened = [Image.open(p).convert("RGB") for p in image_paths]
    crop_centers = [(0.5, 0.28), (0.5, 0.18), (0.28, 0.35), (0.72, 0.35)]

    visuals = []
    for i in range(num_beats):
        src = opened[i % len(opened)]
        c = crop_centers[i % len(crop_centers)]

        hero = ImageOps.fit(src, (864, 504), method=Image.Resampling.LANCZOS, centering=c)
        hero_path = Path(f"matchwire_beat_hero_{i}.jpg")
        hero.save(hero_path, "JPEG", quality=93)

        bg = ImageOps.fit(src, (540, 960), method=Image.Resampling.LANCZOS, centering=(0.5, 0.5))
        bg = bg.filter(ImageFilter.GaussianBlur(24 if i < num_beats - 1 else 32))
        alpha = 185 if i == 0 else (196 if i < num_beats - 1 else 210)
        bg = Image.alpha_composite(bg.convert("RGBA"), Image.new("RGBA", (540, 960), (8, 13, 22, alpha))).convert("RGB")

        if i == num_beats - 1:
            glow = Image.new("RGBA", (540, 960), (0, 0, 0, 0))
            ImageDraw.Draw(glow).ellipse((60, 120, 480, 560), fill=(*accent, 58))
            glow = glow.filter(ImageFilter.GaussianBlur(55))
            bg = Image.alpha_composite(bg.convert("RGBA"), glow).convert("RGB")

        bg_path = Path(f"matchwire_beat_bg_{i}.jpg")
        bg.save(bg_path, "JPEG", quality=90)

        visuals.append({"hero": hero_path, "bg": bg_path})
    return visuals


def _build_photo_bezel_frame(accent: tuple[int, int, int], badge_text: str, right_tag: str, source: str) -> Image.Image:
    frame = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
    df = ImageDraw.Draw(frame)
    df.rectangle((0, 0, WIDTH, 8), fill=(255, 255, 255, 45))
    _draw_header(df, badge_text, accent, right_tag=right_tag)

    hx0, hy0, hx1, hy1 = 68, 244, 932, 748
    corner_mask = Image.new("L", (WIDTH, HEIGHT), 0)
    ImageDraw.Draw(corner_mask).rectangle((hx0, hy0, hx1, hy1), fill=255)
    ImageDraw.Draw(corner_mask).rounded_rectangle((hx0, hy0, hx1, hy1), radius=26, fill=0)
    bezel = Image.new("RGBA", (WIDTH, HEIGHT), (10, 16, 26, 255))
    bezel.putalpha(corner_mask)
    frame = Image.alpha_composite(frame, bezel)

    df = ImageDraw.Draw(frame)
    df.rounded_rectangle((hx0, hy0, hx1, hy1), radius=26, outline=(*accent, 215), width=4)
    _draw_pill(
        df,
        (hx0 + 18, hy1 - 56),
        source,
        load_font("bold", 19),
        bg_color=(8, 13, 22, 215),
        text_color=(240, 245, 250, 255),
        pad_x=16,
        pad_y=7,
    )
    return frame


def create_beat_huds(article: dict) -> list[dict]:
    cls = article["classification"]
    accent = cls["accent"]
    badge = cls["badge"]
    title = clean_text(article["title"])
    source = clean_text(article["source"]).upper()
    beats = article["beats"]

    huds = []
    for idx, beat in enumerate(beats):
        kind = beat["kind"]

        if kind == "hook":
            frame_img = _build_photo_bezel_frame(accent, badge, "BREAKING", source)
            frame_path = Path(f"matchwire_hud_{idx}_frame.png")
            frame_img.save(frame_path)

            card = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
            dc = ImageDraw.Draw(card)
            h_font, h_lines, h_step = _fit_text_block(dc, title, "black", (54, 48, 43, 38), 780, 4)
            card_top = 788
            text_h = len(h_lines) * h_step
            card_bottom = min(1495, max(1170, card_top + 78 + text_h + 106))

            dc.rounded_rectangle((68, card_top, 932, card_bottom), radius=28, fill=(10, 17, 28, 232), outline=(*accent, 155), width=3)
            dc.rounded_rectangle((100, card_top + 32, 215, card_top + 40), radius=4, fill=(*accent, 255))
            y_cur = card_top + 64
            dc.rounded_rectangle((100, y_cur + 6, 108, y_cur + text_h - 8), radius=4, fill=(*accent, 255))
            for line in h_lines:
                dc.text((130, y_cur + 3), line, font=h_font, fill=(0, 0, 0, 190))
                dc.text((128, y_cur), line, font=h_font, fill=(248, 250, 252, 255))
                y_cur += h_step

            ticker_y0 = card_bottom - 68
            dc.rounded_rectangle((96, ticker_y0, 904, card_bottom - 22), radius=14, fill=(*accent, 34), outline=(*accent, 115), width=2)
            dc.text((118, ticker_y0 + 11), f"MATCHWIRE LIVE   •   {badge}   •   VIA {source}", font=load_font("bold", 21), fill=(*accent, 255))

            card_path = Path(f"matchwire_hud_{idx}_card.png")
            card.save(card_path)
            huds.append({"kind": "hook", "frame": frame_path, "card": card_path})

        elif kind == "story":
            step = beat["step"]
            total_steps = beat["total_steps"]
            frame_img = _build_photo_bezel_frame(accent, beat["label"], f"PART {step}/{total_steps}", source)
            frame_path = Path(f"matchwire_hud_{idx}_frame.png")
            frame_img.save(frame_path)

            card = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
            dc = ImageDraw.Draw(card)
            s_font, s_lines, s_step = _fit_text_block(dc, beat["text"], "bold", (42, 38, 34, 30), 776, 6)
            recap_font = load_font("semibold", 24)
            recap_short = title if len(title) <= 58 else title[:55].rsplit(" ", 1)[0] + "..."

            card_top = 788
            text_h = len(s_lines) * s_step
            card_bottom = min(1495, max(1170, card_top + 118 + text_h + 106))

            dc.rounded_rectangle((68, card_top, 932, card_bottom), radius=28, fill=(10, 17, 28, 232), outline=(*accent, 155), width=3)

            # Story step badge + compact headline context bar
            nx = _draw_pill(
                dc,
                (100, card_top + 30),
                f"0{step} / 0{total_steps}",
                load_font("black", 21),
                bg_color=(*accent, 42),
                text_color=(*accent, 255),
                outline=(*accent, 200),
                pad_x=18,
                pad_y=8,
            )
            dc.text((nx + 18, card_top + 38), recap_short, font=recap_font, fill=(185, 198, 212, 255))
            dc.rectangle((100, card_top + 90, 900, card_top + 92), fill=(255, 255, 255, 32))

            _draw_highlighted_lines(
                dc,
                104,
                card_top + 118,
                s_lines,
                s_font,
                s_step,
                (244, 248, 252, 255),
                accent,
            )

            # Bottom step progress indicator dots + Matchwire tag
            footer_y = card_bottom - 58
            dc.text((100, footer_y), f"MATCHWIRE STORY   •   {source}", font=load_font("bold", 20), fill=(175, 190, 205, 255))
            dot_x = 890 - (total_steps * 26)
            for d_idx in range(1, total_steps + 1):
                fill_c = (*accent, 255) if d_idx == step else (255, 255, 255, 55)
                w_dot = 26 if d_idx == step else 12
                dc.rounded_rectangle((dot_x, footer_y + 6, dot_x + w_dot, footer_y + 18), radius=6, fill=fill_c)
                dot_x += w_dot + 10

            card_path = Path(f"matchwire_hud_{idx}_card.png")
            card.save(card_path)
            huds.append({"kind": "story", "frame": frame_path, "card": card_path})

        else:
            hud3 = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
            d3 = ImageDraw.Draw(hud3)
            d3.rectangle((0, 0, WIDTH, 8), fill=(255, 255, 255, 45))

            center_x = 520
            if LOGO_PATH.exists():
                logo_size = 480
                logo_img = Image.open(LOGO_PATH).convert("RGBA").resize(
                    (logo_size, logo_size), Image.Resampling.LANCZOS
                )
                badge_glow = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
                ImageDraw.Draw(badge_glow).ellipse(
                    (center_x - 255, 210, center_x + 255, 720),
                    fill=(*accent, 80),
                )
                badge_glow = badge_glow.filter(ImageFilter.GaussianBlur(55))
                hud3 = Image.alpha_composite(hud3, badge_glow)
                hud3.alpha_composite(logo_img, (center_x - logo_size // 2, 225))
                d3 = ImageDraw.Draw(hud3)
                outro_top = 770
            else:
                outro_top = 740

            d3.rounded_rectangle((88, outro_top, 952, outro_top + 520), radius=30, fill=(10, 17, 28, 232), outline=(*accent, 160), width=3)

            # Debate prompt pill + question (centered cleanly)
            q_font, q_lines, q_step = _fit_text_block(d3, beat["text"], "black", (38, 34, 30), 760, 2)
            pill_fnt = load_font("black", 22)
            pb = d3.textbbox((0, 0), "JOIN THE DEBATE", font=pill_fnt)
            pill_w = (pb[2] - pb[0]) + 48
            _draw_pill(
                d3,
                (center_x - pill_w // 2, outro_top + 42),
                "JOIN THE DEBATE",
                pill_fnt,
                bg_color=(*accent, 245),
                text_color=(8, 13, 20, 255),
                pad_x=24,
                pad_y=10,
            )

            qy = outro_top + 118
            for ql in q_lines:
                qb = d3.textbbox((0, 0), ql, font=q_font)
                d3.text((center_x - (qb[2] - qb[0]) // 2, qy), ql, font=q_font, fill=(248, 250, 252, 255))
                qy += q_step

            d3.rectangle((148, outro_top + 245, 892, outro_top + 247), fill=(255, 255, 255, 35))

            for txt, y_off, fnt, col in (
                ("Follow @matchwirenews", 282, load_font("bold", 38), (248, 250, 252, 255)),
                (f"Full story link in description  •  {source}", 354, load_font("medium", 26), (195, 208, 222, 255)),
                ("Subscribe for daily football updates", 424, load_font("bold", 28), (*accent, 255)),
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

        if hud["kind"] in ("hook", "story"):
            bg_i = idx_cursor
            hero_i = idx_cursor + 1
            frm_i = idx_cursor + 2
            crd_i = idx_cursor + 3
            idx_cursor += 4

            inputs += [
                "-i", str(vis["bg"]),
                "-i", str(vis["hero"]),
                "-loop", "1", "-framerate", str(FPS), "-t", str(dur), "-i", str(hud["frame"]),
                "-loop", "1", "-framerate", str(FPS), "-t", str(dur), "-i", str(hud["card"]),
            ]

            z_expr, x_expr, y_expr = motion_presets[i % len(motion_presets)]
            x_expr = x_expr.format(f=max(1, frames))

            filters += [
                f"[{bg_i}:v]scale=810:1440,zoompan=z='min(zoom+0.0003,1.06)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={frames}:s={WIDTH}x{HEIGHT}:fps={FPS},setsar=1[bg_{i}]",
                f"[{hero_i}:v]scale=1296:756,zoompan=z='{z_expr}':x='{x_expr}':y='{y_expr}':d={frames}:s=864x504:fps={FPS},setsar=1[hero_{i}]",
                f"[bg_{i}][hero_{i}]overlay=x=68:y=244:shortest=1[ph_{i}]",
                f"[ph_{i}][{frm_i}:v]overlay=0:0:shortest=1[fr_{i}]",
                f"[fr_{i}][{crd_i}:v]overlay=x=0:y='if(lt(t,0.38),130*pow(1-t/0.38,3),0)':shortest=1,format=yuv420p[sc_{i}]",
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
                f"[bg_{i}][out_f_{i}]overlay=0:0:shortest=1,format=yuv420p[sc_{i}]",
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
        f"color=c={accent_hex}:s={WIDTH}x8:d={total_dur}:r={FPS}[pbar]",
        f"[{cur_v}][pbar]overlay=x='-{WIDTH}+{WIDTH}*(t/{total_dur})':y=0:shortest=1,format=yuv420p[outv]",
    ]

    # Audio mixing (per-beat delayed Voiceover + Sidechain-Ducked BGM)
    map_args = ["-map", "[outv]"]
    if voiceover:
        vo_labels = []
        for i, v_idx in enumerate(vo_indices):
            delay_ms = int(round((beat_starts[i] + (0.25 if i == 0 else 0.35)) * 1000))
            filters.append(f"[{v_idx}:a]adelay={delay_ms}|{delay_ms},aresample=44100[vo_a_{i}]")
            vo_labels.append(f"[vo_a_{i}]")

        vo_mix_inputs = "".join(vo_labels)
        filters.append(f"{vo_mix_inputs}amix=inputs={len(vo_labels)}:normalize=0,volume=1.6,apad=whole_dur={total_dur}[voice_raw]")

        if bgm_idx is not None:
            filters += [
                "[voice_raw]asplit=2[voice_sc][voice_mix]",
                f"[{bgm_idx}:a]aresample=44100,volume=0.25,atrim=duration={total_dur},"
                f"afade=t=in:st=0:d=0.6,afade=t=out:st={max(0.5, total_dur - 1.5)}:d=1.5[bgm_trim]",
                "[bgm_trim][voice_sc]sidechaincompress=threshold=0.015:ratio=5:attack=35:release=350:makeup=1[bgm_duck]",
                "[bgm_duck][voice_mix]amix=inputs=2:duration=first:normalize=0,alimiter=limit=0.95[outa]",
            ]
        else:
            filters.append("[voice_raw]alimiter=limit=0.95[outa]")
        map_args += ["-map", "[outa]", "-c:a", "aac", "-b:a", "192k"]

    elif bgm_idx is not None:
        filters.append(
            f"[{bgm_idx}:a]volume=0.22,atrim=duration={total_dur},"
            f"afade=t=in:st=0:d=0.8,afade=t=out:st={max(0.5, total_dur - 1.6)}:d=1.6[outa]"
        )
        map_args += ["-map", "[outa]", "-c:a", "aac", "-b:a", "192k"]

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
    return total_dur


def main():
    print("=================================")
    print("MATCHWIRE STUDIO BROADCAST v4")
    print("=================================")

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
