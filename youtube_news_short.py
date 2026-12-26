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
)

# ==========================================
# MATCHWIRE — STUDIO BROADCAST SHORT v3
# ==========================================

WIDTH = 1080
HEIGHT = 1920
FPS = 30

DEFAULT_D1 = 7.5
DEFAULT_D2 = 8.5
DEFAULT_D3 = 5.0
XFADE_DUR = 0.45

TTS_VOICE = "en-GB-RyanNeural"
TTS_RATE = "+6%"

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
)


def load_font(weight: str, size: int) -> ImageFont.FreeTypeFont:
    for path in FONT_PATHS.get(weight, FONT_PATHS["medium"]):
        if Path(path).exists():
            return ImageFont.truetype(path, size)
    return ImageFont.load_default()


# ==========================================
# ARTICLE PARSING & ENRICHMENT
# ==========================================

class _ArticleHTMLParser(HTMLParser):
    """Lightweight HTML parser to extract meta tags, JSON-LD, and lead paragraphs."""

    def __init__(self):
        super().__init__()
        self.meta: dict[str, str] = {}
        self.paragraphs: list[str] = []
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


def _is_valid_summary_sentence(text: str, title: str) -> bool:
    if len(text) < 42 or len(text) > 360:
        return False
    lower = text.lower()
    if any(pat in lower for pat in BOILERPLATE_PATTERNS):
        return False
    if lower.strip(" .:-") == title.lower().strip(" .:-"):
        return False
    return True


def _extract_json_ld_fields(json_blobs: list[str]) -> tuple[str | None, str | None]:
    image_url = None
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
            if not image_url:
                img = item.get("image")
                if isinstance(img, str):
                    image_url = html.unescape(img.strip())
                elif isinstance(img, dict) and isinstance(img.get("url"), str):
                    image_url = html.unescape(img["url"].strip())
                elif isinstance(img, list) and img:
                    first = img[0]
                    if isinstance(first, str):
                        image_url = html.unescape(first.strip())
                    elif isinstance(first, dict) and isinstance(first.get("url"), str):
                        image_url = html.unescape(first["url"].strip())
    return image_url, desc


def _fetch_espn_api_details(article_url: str, title: str) -> dict:
    """Fallback for ESPN articles where HTML scraping hits Akamai HTTP 202."""
    out = {"image": None, "summary": ""}
    id_match = re.search(r"/id/(\d+)", article_url or "")
    story_id = id_match.group(1) if id_match else None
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
            images = item.get("images") or []
            if images and isinstance(images[0], dict):
                out["image"] = images[0].get("url")
            out["summary"] = clean_text(item.get("description", ""))
            return out
    except Exception:
        pass
    return out


def fetch_article_details(article_url: str, title: str) -> dict:
    """Fetch article page once to retrieve high-res image and clean summary paragraphs."""
    result = {"image": None, "summary": "", "bullets": []}
    if not article_url:
        return result

    raw_html = ""
    try:
        req = urllib.request.Request(article_url, headers=BROWSER_HEADERS)
        with urllib.request.urlopen(req, timeout=12) as resp:
            if getattr(resp, "status", 200) == 200:
                raw_html = resp.read(1_500_000).decode("utf-8", errors="ignore")
    except Exception as exc:
        print(f"⚠️ Article page fetch skipped: {exc}")

    if raw_html:
        parser = _ArticleHTMLParser()
        try:
            parser.feed(raw_html)
        except Exception:
            pass

        ld_image, ld_desc = _extract_json_ld_fields(parser.json_ld)

        for key in ("og:image:secure_url", "og:image", "twitter:image", "twitter:image:src"):
            candidate = parser.meta.get(key)
            if candidate:
                if candidate.startswith("//"):
                    candidate = "https:" + candidate
                elif candidate.startswith("/"):
                    candidate = urljoin(article_url, candidate)
                if not any(bad in candidate.lower() for bad in ("logo", "favicon", "placeholder", "default-image")):
                    result["image"] = html.unescape(candidate)
                    break

        if not result["image"] and ld_image:
            result["image"] = urljoin(article_url, ld_image)

        meta_desc = clean_text(
            parser.meta.get("og:description")
            or parser.meta.get("description")
            or parser.meta.get("twitter:description")
            or ld_desc
            or ""
        )

        candidates: list[str] = []
        if _is_valid_summary_sentence(meta_desc, title):
            candidates.append(meta_desc)

        def _too_similar(a: str, b: str) -> bool:
            ta = {w for w in re.findall(r"[a-z0-9]+", a.lower()) if len(w) > 3}
            tb = {w for w in re.findall(r"[a-z0-9]+", b.lower()) if len(w) > 3}
            if not ta or not tb:
                return False
            return (len(ta & tb) / len(ta | tb)) >= 0.45

        for para in parser.paragraphs[:15]:
            if _is_valid_summary_sentence(para, title):
                if not any(_too_similar(para, existing) for existing in candidates):
                    candidates.append(para)
            if len(candidates) >= 3:
                break

        result["summary"] = candidates[0] if candidates else ""
        result["bullets"] = _format_bullets(candidates)

    if (not result["image"] or not result["bullets"]) and "espn." in article_url.lower():
        espn_info = _fetch_espn_api_details(article_url, title)
        if not result["image"] and espn_info.get("image"):
            result["image"] = espn_info["image"]
        if not result["summary"] and espn_info.get("summary"):
            result["summary"] = espn_info["summary"]
            result["bullets"] = _format_bullets([espn_info["summary"]])

    return result


def _truncate_sentence(text: str, max_chars: int = 210) -> str:
    text = clean_text(text)
    if len(text) <= max_chars:
        return text
    sentences = re.split(r"(?<=[.!?])\s+", text)
    if sentences and 40 <= len(sentences[0]) <= max_chars:
        return sentences[0]
    cut = text[: max_chars - 1].rsplit(" ", 1)[0].rstrip(" ,;:-")
    return cut + "..."


def _format_bullets(paragraphs: list[str]) -> list[str]:
    bullets: list[str] = []
    for para in paragraphs:
        sentences = re.split(r"(?<=[.!?])\s+", clean_text(para))
        for sentence in sentences:
            if len(sentence) < 32:
                continue
            bullets.append(_truncate_sentence(sentence, 210))
            if len(bullets) >= 3:
                return bullets
    return bullets


def _download_image(url: str, referer: str | None = None) -> Path | None:
    if not url:
        return None
    clean_url = html.unescape(str(url)).strip()
    if clean_url.startswith("//"):
        clean_url = "https:" + clean_url

    headers = {
        "User-Agent": BROWSER_HEADERS["User-Agent"],
        "Accept": "image/avif,image/webp,image/jpeg,image/png,*/*",
    }
    if referer:
        headers["Referer"] = referer

    try:
        req = urllib.request.Request(clean_url, headers=headers)
        with urllib.request.urlopen(req, timeout=14) as resp:
            ctype = (resp.headers.get("Content-Type") or "").lower()
            if ctype and not ctype.startswith("image/"):
                return None
            data = resp.read(10 * 1024 * 1024)

        out_path = Path("matchwire_article_image.jpg")
        out_path.write_bytes(data)

        with Image.open(out_path) as im:
            im_rgb = im.convert("RGB")
            w, h = im_rgb.size
            if w < 300 or h < 180:
                print(f"⚠️ Image too small ({w}x{h}), seeking higher-res og:image.")
                return None
            im_rgb.save(out_path, "JPEG", quality=92)
        return out_path
    except Exception as exc:
        print(f"⚠️ Image download skipped: {exc}")
        return None


def _build_stadium_fallback(accent: tuple[int, int, int]) -> Path:
    """Create a rich procedural stadium floodlight backdrop if article image is unavailable."""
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

    out_path = Path("matchwire_article_image.jpg")
    img.save(out_path, "JPEG", quality=92)
    return out_path


def enrich_article(article: dict) -> dict:
    """Enrich queued/RSS story with high-res image, summary, bullets, and classification."""
    enriched = dict(article)
    title = clean_text(enriched.get("title", ""))
    link = enriched.get("link", "")

    rss_image = enriched.get("image")
    img_path = None

    if rss_image and "width=140" not in rss_image:
        img_path = _download_image(rss_image, referer=link)

    details = fetch_article_details(link, title)

    if img_path is None and details.get("image"):
        img_path = _download_image(details["image"], referer=link)

    if img_path is None and rss_image:
        img_path = _download_image(rss_image, referer=link)

    existing_summary = clean_text(enriched.get("summary", ""))
    if not existing_summary and details.get("summary"):
        enriched["summary"] = details["summary"]

    bullets = details.get("bullets") or []
    if not bullets and enriched.get("summary"):
        bullets = _format_bullets([enriched["summary"]])
    enriched["bullets"] = bullets

    classification = classify_story(title, enriched.get("summary", ""))
    enriched["classification"] = classification

    if img_path is None:
        img_path = _build_stadium_fallback(classification["accent"])
        print("🏟️ Using procedural stadium backdrop.")
    else:
        print("🖼️ High-resolution article image ready.")

    enriched["_image_path"] = str(img_path)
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


def generate_voiceover(article: dict) -> dict | None:
    """Synthesize British sports-anchor narration clips for Scenes 1-3."""
    badge = article["classification"]["badge"].title()
    headline = _clean_for_speech(article["title"])
    source = clean_text(article["source"])

    bullets = article.get("bullets") or []
    spoken_bullets = [_clean_for_speech(b) for b in bullets[:2] if b]
    if spoken_bullets:
        body_script = " ".join(spoken_bullets)
    else:
        body_script = f"{source} reports major developments on this {badge.lower()} story. Check the link in the description for full coverage."

    scripts = [
        f"{badge}. {headline}.",
        body_script,
        "Follow Matchwire for more football updates.",
    ]

    paths = [Path("matchwire_vo_1.mp3"), Path("matchwire_vo_2.mp3"), Path("matchwire_vo_3.mp3")]

    try:
        import edge_tts  # noqa: F401

        async def _run_all():
            for txt, path in zip(scripts, paths):
                await _synth_clip(txt, path)

        asyncio.run(_run_all())
        durations = [_probe_duration(p) for p in paths]
        return {"paths": paths, "durations": durations}
    except Exception as exc:
        print(f"⚠️ Voiceover skipped (falling back to BGM only): {exc}")
        return None


# ==========================================
# GRAPHICS & HUD RENDERING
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


def _fit_headline(draw: ImageDraw.ImageDraw, text: str, max_width: int, max_lines: int = 4):
    for size in (56, 50, 45, 41, 37):
        fnt = load_font("black", size)
        lines = _wrap_for_pixel_width(draw, text, fnt, max_width)
        if len(lines) <= max_lines:
            return fnt, lines, int(size * 1.18)
    fnt = load_font("black", 37)
    lines = _wrap_for_pixel_width(draw, text, fnt, max_width)[:max_lines]
    return fnt, lines, 44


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
    d.line((0, 320, WIDTH, 160), fill=(*accent, 24), width=3)
    d.line((0, 1560, WIDTH, 1400), fill=(*accent, 20), width=3)
    return Image.alpha_composite(img.convert("RGBA"), overlay).convert("RGB")


def prepare_media_layers(image_path: str, accent: tuple[int, int, int]) -> dict:
    src = Image.open(image_path).convert("RGB")

    # Sharp 16:9-ish framed hero photo (864x504) keeping full width of match action visible
    hero = ImageOps.fit(src, (864, 504), method=Image.Resampling.LANCZOS, centering=(0.5, 0.30))
    hero_path = Path("matchwire_hero_1.jpg")
    hero.save(hero_path, "JPEG", quality=94)

    # Ambient blurred Scene 1 backdrop (540x960 for fast smooth zoompan)
    bg1 = ImageOps.fit(src, (540, 960), method=Image.Resampling.LANCZOS, centering=(0.5, 0.4))
    bg1 = bg1.filter(ImageFilter.GaussianBlur(22))
    bg1 = Image.alpha_composite(bg1.convert("RGBA"), Image.new("RGBA", (540, 960), (8, 13, 22, 180))).convert("RGB")
    bg1_path = Path("matchwire_bg_1.jpg")
    bg1.save(bg1_path, "JPEG", quality=90)

    # Scene 2 blurred dark broadcast studio backdrop
    bg2 = ImageOps.fit(src, (WIDTH, HEIGHT), method=Image.Resampling.LANCZOS, centering=(0.5, 0.5))
    bg2 = bg2.filter(ImageFilter.GaussianBlur(28))
    bg2 = Image.alpha_composite(bg2.convert("RGBA"), Image.new("RGBA", (WIDTH, HEIGHT), (8, 13, 22, 196))).convert("RGB")
    bg2 = _draw_subtle_grid(bg2, accent).resize((540, 960), Image.Resampling.LANCZOS)
    bg2_path = Path("matchwire_bg_2.jpg")
    bg2.save(bg2_path, "JPEG", quality=90)

    # Scene 3 stadium emerald spotlight backdrop
    bg3 = ImageOps.fit(src, (WIDTH, HEIGHT), method=Image.Resampling.LANCZOS, centering=(0.5, 0.5))
    bg3 = bg3.filter(ImageFilter.GaussianBlur(36))
    glow = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
    ImageDraw.Draw(glow).ellipse((120, 260, 960, 1120), fill=(*accent, 58))
    glow = glow.filter(ImageFilter.GaussianBlur(110))
    bg3 = Image.alpha_composite(bg3.convert("RGBA"), Image.new("RGBA", (WIDTH, HEIGHT), (7, 11, 19, 208)))
    bg3 = Image.alpha_composite(bg3, glow).convert("RGB").resize((540, 960), Image.Resampling.LANCZOS)
    bg3_path = Path("matchwire_bg_3.jpg")
    bg3.save(bg3_path, "JPEG", quality=90)

    return {"hero1": hero_path, "bg1": bg1_path, "bg2": bg2_path, "bg3": bg3_path}


def _draw_emblem(size: int, accent: tuple[int, int, int]) -> Image.Image:
    scale = 4
    s = size * scale
    emblem = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(emblem)
    cx, cy = s // 2, s // 2
    r_outer = int(s * 0.44)
    d.ellipse((cx - r_outer, cy - r_outer, cx + r_outer, cy + r_outer), fill=(12, 20, 32, 240), outline=(*accent, 255), width=14)
    pts = [
        (cx - int(s * 0.22), cy + int(s * 0.12)),
        (cx - int(s * 0.12), cy - int(s * 0.14)),
        (cx, cy + int(s * 0.05)),
        (cx + int(s * 0.12), cy - int(s * 0.14)),
        (cx + int(s * 0.22), cy + int(s * 0.12)),
    ]
    d.line(pts, fill=(*accent, 255), width=22, joint="curve")
    return emblem.resize((size, size), Image.Resampling.LANCZOS)


def create_hud_overlays(article: dict) -> dict:
    cls = article["classification"]
    accent = cls["accent"]
    badge = cls["badge"]
    title = clean_text(article["title"])
    source = clean_text(article["source"]).upper()
    bullets = article.get("bullets") or []

    # ------------------------------------------
    # SCENE 1 TOP FRAME (Header + Rounded Bezel Window around 864x504 hero at x=68, y=246)
    # ------------------------------------------
    hud1_frame = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
    df = ImageDraw.Draw(hud1_frame)
    df.rectangle((0, 0, WIDTH, 8), fill=(255, 255, 255, 45))
    _draw_header(df, badge, accent, right_tag="BREAKING")

    # Mask square corners of hero photo (68, 246, 932, 750) using rounded bezel frame
    hx0, hy0, hx1, hy1 = 68, 246, 932, 750
    corner_mask = Image.new("L", (WIDTH, HEIGHT), 0)
    ImageDraw.Draw(corner_mask).rectangle((hx0, hy0, hx1, hy1), fill=255)
    ImageDraw.Draw(corner_mask).rounded_rectangle((hx0, hy0, hx1, hy1), radius=26, fill=0)
    bezel_patch = Image.new("RGBA", (WIDTH, HEIGHT), (10, 16, 26, 255))
    bezel_patch.putalpha(corner_mask)
    hud1_frame = Image.alpha_composite(hud1_frame, bezel_patch)

    df = ImageDraw.Draw(hud1_frame)
    df.rounded_rectangle((hx0, hy0, hx1, hy1), radius=26, outline=(*accent, 210), width=4)

    # Small source watermark inside bottom-left of photo frame
    _draw_pill(
        df,
        (hx0 + 18, hy1 - 56),
        source,
        load_font("bold", 19),
        bg_color=(8, 13, 22, 210),
        text_color=(240, 245, 250, 255),
        pad_x=16,
        pad_y=7,
    )

    hud1_frame_path = Path("matchwire_hud_1_frame.png")
    hud1_frame.save(hud1_frame_path)

    # ------------------------------------------
    # SCENE 1 ANIMATED LOWER-THIRD HEADLINE CARD
    # ------------------------------------------
    hud1_card = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
    dc = ImageDraw.Draw(hud1_card)

    headline_font, headline_lines, line_step = _fit_headline(dc, title, max_width=780, max_lines=4)
    card_top = 790
    text_block_h = len(headline_lines) * line_step
    card_bottom = min(1495, max(1180, card_top + 78 + text_block_h + 106))

    dc.rounded_rectangle((68, card_top, 932, card_bottom), radius=28, fill=(10, 17, 28, 232), outline=(*accent, 150), width=3)
    # Top accent bar
    dc.rounded_rectangle((100, card_top + 32, 215, card_top + 40), radius=4, fill=(*accent, 255))

    y_cur = card_top + 64
    dc.rounded_rectangle((100, y_cur + 6, 108, y_cur + text_block_h - 8), radius=4, fill=(*accent, 255))
    for line in headline_lines:
        dc.text((130, y_cur + 3), line, font=headline_font, fill=(0, 0, 0, 190))
        dc.text((128, y_cur), line, font=headline_font, fill=(248, 250, 252, 255))
        y_cur += line_step

    # Studio lower-third ticker bar inside bottom of card
    ticker_y0 = card_bottom - 68
    dc.rounded_rectangle((96, ticker_y0, 904, card_bottom - 22), radius=14, fill=(*accent, 34), outline=(*accent, 110), width=2)
    ticker_font = load_font("bold", 21)
    dc.text((118, ticker_y0 + 11), f"MATCHWIRE LIVE   •   {badge}   •   VIA {source}", font=ticker_font, fill=(*accent, 255))

    hud1_card_path = Path("matchwire_hud_1_card.png")
    hud1_card.save(hud1_card_path)

    # ------------------------------------------
    # SCENE 2 BASE + STAGGERED BULLET OVERLAYS
    # ------------------------------------------
    hud2_base = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
    d2 = ImageDraw.Draw(hud2_base)
    d2.rectangle((0, 0, WIDTH, 8), fill=(255, 255, 255, 45))
    _draw_header(d2, "WHAT HAPPENED", accent, right_tag=source)

    if not bullets:
        bullets = [
            f"{source} reports major developments in this {badge.lower()} story.",
            "Tap the link in the description for the complete official article and full match coverage.",
        ]
    bullets = bullets[:3]

    recap_font = load_font("bold", 34)
    recap_lines = _wrap_for_pixel_width(d2, title, recap_font, 780)[:3]
    header_h = 46 + len(recap_lines) * 44 + 16 + 44
    max_card_bottom = 1495
    avail_h = max_card_bottom - (256 + header_h + 95)

    bullet_font_size = 34 if len(bullets) == 1 else (31 if len(bullets) == 2 else 28)
    while bullet_font_size >= 23:
        b_font = load_font("medium", bullet_font_size)
        b_line_h = int(bullet_font_size * 1.36)
        rendered_bullets = [_wrap_for_pixel_width(d2, b, b_font, 695)[:5] for b in bullets]
        total_est = sum(max(len(lines) * b_line_h, 54) + 34 for lines in rendered_bullets)
        if total_est <= avail_h:
            break
        bullet_font_size -= 2

    content_h = sum(max(len(lines) * b_line_h, 54) + 34 for lines in rendered_bullets)
    card_h = min(max_card_bottom - 256, max(480, header_h + content_h + 96))
    card_top = 256 + max(0, (1220 - card_h) // 4)
    card_bottom = min(max_card_bottom, card_top + card_h)

    d2.rounded_rectangle((68, card_top, 932, card_bottom), radius=30, fill=(11, 18, 30, 228), outline=(*accent, 145), width=3)

    cy = card_top + 46
    for line in recap_lines:
        d2.text((108, cy), line, font=recap_font, fill=(248, 250, 252, 255))
        cy += 44

    cy += 16
    d2.rounded_rectangle((108, cy, 248, cy + 6), radius=3, fill=(*accent, 255))
    d2.rectangle((258, cy + 2, 892, cy + 4), fill=(255, 255, 255, 35))
    cy += 38

    # Broadcast footer inside Scene 2 card
    d2.rounded_rectangle((104, card_bottom - 66, 896, card_bottom - 24), radius=12, fill=(255, 255, 255, 14))
    d2.text((124, card_bottom - 56), f"MATCHWIRE REPORT   •   SOURCE: {source}", font=load_font("bold", 20), fill=(*accent, 255))

    hud2_base_path = Path("matchwire_hud_2_base.png")
    hud2_base.save(hud2_base_path)

    bullet_paths: list[Path] = []
    num_font = load_font("black", 22)
    for idx, wrapped in enumerate(rendered_bullets, start=1):
        b_img = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
        bd = ImageDraw.Draw(b_img)

        badge_box = (108, cy + 4, 160, cy + 48)
        bd.rounded_rectangle(badge_box, radius=12, fill=(*accent, 42), outline=(*accent, 215), width=2)
        num_str = f"0{idx}"
        nb = bd.textbbox((0, 0), num_str, font=num_font)
        bd.text(
            (108 + (52 - (nb[2] - nb[0])) // 2, cy + 4 + (44 - (nb[3] - nb[1])) // 2 - nb[1]),
            num_str,
            font=num_font,
            fill=(*accent, 255),
        )

        text_y = cy
        for line in wrapped:
            bd.text((182, text_y), line, font=b_font, fill=(234, 240, 246, 255))
            text_y += b_line_h

        bp = Path(f"matchwire_hud_2_b{idx}.png")
        b_img.save(bp)
        bullet_paths.append(bp)

        cy = max(text_y + 30, cy + 78)
        if cy > card_bottom - 95:
            break

    # ------------------------------------------
    # SCENE 3 — MATCHWIRE OFFICIAL LOGO OUTRO
    # ------------------------------------------
    hud3 = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
    d3 = ImageDraw.Draw(hud3)
    d3.rectangle((0, 0, WIDTH, 8), fill=(255, 255, 255, 45))

    center_x = 520
    if LOGO_PATH.exists():
        logo_size = 520
        logo_img = Image.open(LOGO_PATH).convert("RGBA").resize(
            (logo_size, logo_size), Image.Resampling.LANCZOS
        )
        badge_glow = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
        ImageDraw.Draw(badge_glow).ellipse(
            (center_x - 275, 255, center_x + 275, 805),
            fill=(*accent, 80),
        )
        badge_glow = badge_glow.filter(ImageFilter.GaussianBlur(55))
        hud3 = Image.alpha_composite(hud3, badge_glow)
        hud3.alpha_composite(logo_img, (center_x - logo_size // 2, 270))
        d3 = ImageDraw.Draw(hud3)
        outro_card_top = 860
    else:
        emblem = _draw_emblem(190, accent)
        hud3.alpha_composite(emblem, (center_x - 95, 390))
        brand_big = load_font("black", 76)
        bw = d3.textbbox((0, 0), "MATCHWIRE", font=brand_big)
        d3.text((center_x - (bw[2] - bw[0]) // 2, 625), "MATCHWIRE", font=brand_big, fill=(248, 250, 252, 255))
        outro_card_top = 840

    d3.rounded_rectangle((100, outro_card_top, 940, outro_card_top + 440), radius=30, fill=(12, 20, 32, 228), outline=(*accent, 155), width=3)

    cta_h = load_font("bold", 40)
    cta_b = load_font("medium", 30)
    for txt, y_off, fnt, col in (
        ("Follow @matchwirenews", 58, cta_h, (248, 250, 252, 255)),
        (f"Source: {source}", 150, cta_b, (205, 216, 226, 255)),
        ("Full article link in description", 218, cta_b, (205, 216, 226, 255)),
        ("Subscribe for daily football updates", 318, load_font("bold", 30), (*accent, 255)),
    ):
        bb = d3.textbbox((0, 0), txt, font=fnt)
        d3.text((center_x - (bb[2] - bb[0]) // 2, outro_card_top + y_off), txt, font=fnt, fill=col)

    hud3_path = Path("matchwire_hud_3.png")
    hud3.save(hud3_path)

    return {
        "hud1_frame": hud1_frame_path,
        "hud1_card": hud1_card_path,
        "hud2_base": hud2_base_path,
        "hud2_bullets": bullet_paths,
        "hud3": hud3_path,
    }


# ==========================================
# VIDEO RENDERING WITH FFMPEG
# ==========================================

def create_video(media: dict, huds: dict, accent: tuple[int, int, int], voiceover: dict | None) -> float:
    if voiceover:
        d1 = round(max(6.0, voiceover["durations"][0] + 0.9), 2)
        d2 = round(max(6.5, voiceover["durations"][1] + 1.0), 2)
        d3 = round(max(4.5, voiceover["durations"][2] + 1.1), 2)
    else:
        d1, d2, d3 = DEFAULT_D1, DEFAULT_D2, DEFAULT_D3

    total_dur = round(d1 + d2 + d3 - (2 * XFADE_DUR), 2)
    f1 = int(round(d1 * FPS))
    f2 = int(round(d2 * FPS))
    f3 = int(round(d3 * FPS))
    accent_hex = "0x{:02x}{:02x}{:02x}".format(*accent)

    inputs = [
        "-i", str(media["bg1"]),
        "-i", str(media["hero1"]),
        "-loop", "1", "-framerate", str(FPS), "-t", str(d1), "-i", str(huds["hud1_frame"]),
        "-loop", "1", "-framerate", str(FPS), "-t", str(d1), "-i", str(huds["hud1_card"]),
        "-i", str(media["bg2"]),
        "-loop", "1", "-framerate", str(FPS), "-t", str(d2), "-i", str(huds["hud2_base"]),
    ]

    bullet_inputs: list[int] = []
    next_idx = 6
    for bp in huds["hud2_bullets"]:
        inputs += ["-loop", "1", "-framerate", str(FPS), "-t", str(d2), "-i", str(bp)]
        bullet_inputs.append(next_idx)
        next_idx += 1

    bg3_idx = next_idx
    hud3_idx = next_idx + 1
    inputs += [
        "-i", str(media["bg3"]),
        "-loop", "1", "-framerate", str(FPS), "-t", str(d3), "-i", str(huds["hud3"]),
    ]
    next_idx += 2

    bgm_idx = None
    if BGM_PATH.exists():
        bgm_idx = next_idx
        inputs += ["-stream_loop", "-1", "-i", str(BGM_PATH)]
        next_idx += 1

    vo_indices: list[int] = []
    if voiceover:
        for vp in voiceover["paths"]:
            inputs += ["-i", str(vp)]
            vo_indices.append(next_idx)
            next_idx += 1

    offset_1 = round(d1 - XFADE_DUR, 2)
    offset_2 = round(offset_1 + d2 - XFADE_DUR, 2)

    filters = [
        # Scene 1: Ambient zoom bg + Ken Burns sharp hero window + bezel frame + animated lower-third slide-up
        f"[0:v]scale=810:1440,zoompan=z='min(zoom+0.0004,1.08)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={f1}:s={WIDTH}x{HEIGHT}:fps={FPS},setsar=1[bg0]",
        f"[1:v]scale=1296:756,zoompan=z='min(zoom+0.0005,1.10)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={f1}:s=864x504:fps={FPS},setsar=1[hero0]",
        "[bg0][hero0]overlay=x=68:y=246:shortest=1[s0_photo]",
        "[s0_photo][2:v]overlay=0:0:shortest=1[s0_framed]",
        "[s0_framed][3:v]overlay=x=0:y='if(lt(t,0.45),150*pow(1-t/0.45,3),0)':shortest=1,format=yuv420p[s0]",

        # Scene 2: Studio grid backdrop + base glass card + staggered bullet fade-ins
        f"[4:v]scale=810:1440,zoompan=z='1.03+0.04*(on/{f2})':x='(iw-iw/zoom)*0.5':y='(ih-ih/zoom)*0.5':d={f2}:s={WIDTH}x{HEIGHT}:fps={FPS},setsar=1[bg1]",
        "[bg1][5:v]overlay=0:0:shortest=1[s1_cur0]",
    ]

    cur_label = "s1_cur0"
    n_bullets = max(1, len(bullet_inputs))
    for i, b_idx in enumerate(bullet_inputs):
        delay = round(0.15 + i * ((d2 - 1.4) / n_bullets), 2)
        next_label = f"s1_cur{i + 1}"
        filters.append(f"[{b_idx}:v]format=rgba,fade=t=in:st={delay}:d=0.35:alpha=1[b_anim_{i}]")
        filters.append(f"[{cur_label}][b_anim_{i}]overlay=0:0:shortest=1[{next_label}]")
        cur_label = next_label
    filters.append(f"[{cur_label}]format=yuv420p[s1]")

    # Scene 3: Zoom-out emerald spotlight + official Matchwire logo outro fade-in
    filters += [
        f"[{bg3_idx}:v]scale=810:1440,zoompan=z='max(1.10-0.0007*on,1.0)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={f3}:s={WIDTH}x{HEIGHT}:fps={FPS},setsar=1[bg2]",
        f"[{hud3_idx}:v]format=rgba,fade=t=in:st=0.05:d=0.40:alpha=1[hud3_fade]",
        "[bg2][hud3_fade]overlay=0:0:shortest=1,format=yuv420p[s2]",

        # Cross-slide transitions + live top progress bar
        f"[s0][s1]xfade=transition=smoothleft:duration={XFADE_DUR}:offset={offset_1}[x01]",
        f"[x01][s2]xfade=transition=smoothleft:duration={XFADE_DUR}:offset={offset_2}[merged]",
        f"color=c={accent_hex}:s={WIDTH}x8:d={total_dur}:r={FPS}[pbar]",
        f"[merged][pbar]overlay=x='-{WIDTH}+{WIDTH}*(t/{total_dur})':y=0:shortest=1,format=yuv420p[outv]",
    ]

    # Audio mixing (Voiceover + Sidechain-Ducked BGM)
    map_args = ["-map", "[outv]"]
    if voiceover and bgm_idx is not None:
        d1_ms = 300
        d2_ms = int((offset_1 + 0.40) * 1000)
        d3_ms = int((offset_2 + 0.35) * 1000)
        filters += [
            f"[{vo_indices[0]}:a]adelay={d1_ms}|{d1_ms},aresample=44100[v1]",
            f"[{vo_indices[1]}:a]adelay={d2_ms}|{d2_ms},aresample=44100[v2]",
            f"[{vo_indices[2]}:a]adelay={d3_ms}|{d3_ms},aresample=44100[v3]",
            f"[v1][v2][v3]amix=inputs=3:normalize=0,volume=1.55,apad=whole_dur={total_dur}[voice_raw]",
            "[voice_raw]asplit=2[voice_sc][voice_mix]",
            f"[{bgm_idx}:a]aresample=44100,volume=0.25,atrim=duration={total_dur},"
            f"afade=t=in:st=0:d=0.6,afade=t=out:st={max(0.5, total_dur - 1.5)}:d=1.5[bgm_trim]",
            "[bgm_trim][voice_sc]sidechaincompress=threshold=0.015:ratio=5:attack=35:release=350:makeup=1[bgm_duck]",
            "[bgm_duck][voice_mix]amix=inputs=2:duration=first:normalize=0,alimiter=limit=0.95[outa]",
        ]
        map_args += ["-map", "[outa]", "-c:a", "aac", "-b:a", "192k"]
    elif voiceover:
        d1_ms = 300
        d2_ms = int((offset_1 + 0.40) * 1000)
        d3_ms = int((offset_2 + 0.35) * 1000)
        filters += [
            f"[{vo_indices[0]}:a]adelay={d1_ms}|{d1_ms},aresample=44100[v1]",
            f"[{vo_indices[1]}:a]adelay={d2_ms}|{d2_ms},aresample=44100[v2]",
            f"[{vo_indices[2]}:a]adelay={d3_ms}|{d3_ms},aresample=44100[v3]",
            f"[v1][v2][v3]amix=inputs=3:normalize=0,volume=1.45,apad=whole_dur={total_dur},alimiter=limit=0.95[outa]",
        ]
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
    print("MATCHWIRE STUDIO BROADCAST v3")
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
    print(f"🏷️ Category: {cls['badge']} | Source: {enriched['source']}")

    media = prepare_media_layers(enriched["_image_path"], cls["accent"])
    huds = create_hud_overlays(enriched)
    voiceover = generate_voiceover(enriched)
    if voiceover:
        print(f"🎙️ Sports anchor voiceover ready ({sum(voiceover['durations']):.1f}s speech)")

    print(f"🎬 Rendering Studio Broadcast Short (1080x1920 @ {FPS}fps)...")
    total_dur = create_video(media, huds, cls["accent"], voiceover)
    print(f"✅ Matchwire Short ready: {OUTPUT} ({total_dur:.1f}s)")


if __name__ == "__main__":
    main()
