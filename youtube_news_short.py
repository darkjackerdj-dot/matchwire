import html
import json
import re
import subprocess
import sys
import textwrap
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
# MATCHWIRE — BROADCAST FOOTBALL SHORT
# ==========================================

WIDTH = 1080
HEIGHT = 1920
FPS = 30

# 3 scenes with 0.5s smoothleft xfade => 8.0 + 9.0 + 5.5 - 1.0 = 21.5s total
SCENE_1_DUR = 8.0
SCENE_2_DUR = 9.0
SCENE_3_DUR = 5.5
XFADE_DUR = 0.5
TOTAL_DUR = SCENE_1_DUR + SCENE_2_DUR + SCENE_3_DUR - (2 * XFADE_DUR)

OUTPUT = "matchwire_news_short.mp4"
BGM_PATH = Path("music/matchwire_bgm.mp3")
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
            matched = (story_id and story_id in web_url) or (norm_target and norm_target == headline)
            if not matched:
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


def _truncate_sentence(text: str, max_chars: int = 220) -> str:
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
            bullets.append(_truncate_sentence(sentence, 220))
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
    draw = ImageDraw.Draw(img, "RGBA")

    # Atmospheric top spotlight glow
    glow = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
    gdraw = ImageDraw.Draw(glow)
    gdraw.ellipse((140, -180, 940, 680), fill=(*accent, 55))
    gdraw.ellipse((240, 260, 840, 920), fill=(16, 85, 70, 45))
    glow = glow.filter(ImageFilter.GaussianBlur(95))
    img = Image.alpha_composite(img.convert("RGBA"), glow).convert("RGB")

    # Subtle tactical pitch lines
    pdraw = ImageDraw.Draw(img, "RGBA")
    line_col = (255, 255, 255, 18)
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

    # Skip tiny Guardian RSS thumbnails (?width=140) upfront so we get full og:image
    if rss_image and "width=140" not in rss_image:
        img_path = _download_image(rss_image, referer=link)

    details = fetch_article_details(link, title)

    if img_path is None and details.get("image"):
        img_path = _download_image(details["image"], referer=link)

    if img_path is None and rss_image:
        # Last chance with original RSS image if og:image failed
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


def _fit_headline(draw: ImageDraw.ImageDraw, text: str, max_width: int, max_lines: int = 5):
    for size in (60, 54, 48, 43, 38):
        fnt = load_font("black", size)
        lines = _wrap_for_pixel_width(draw, text, fnt, max_width)
        if len(lines) <= max_lines:
            return fnt, lines, int(size * 1.18)
    fnt = load_font("black", 38)
    lines = _wrap_for_pixel_width(draw, text, fnt, max_width)[:max_lines]
    return fnt, lines, 45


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
    """Draw a rounded broadcast badge pill and return its right x-coordinate."""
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
        (68, 156),
        "MATCHWIRE",
        brand_font,
        bg_color=(12, 19, 30, 225),
        text_color=(248, 250, 252, 255),
        outline=(*accent, 210),
        dot_color=(255, 59, 92, 255),
        pad_x=22,
        pad_y=12,
    )

    _draw_pill(
        draw,
        (next_x + 14, 156),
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
            (932 - (tw + 36), 158),
            right_tag,
            tag_font,
            bg_color=(12, 19, 30, 200),
            text_color=(210, 220, 230, 255),
            outline=(255, 255, 255, 55),
            pad_x=18,
            pad_y=11,
        )


def _draw_emblem(size: int, accent: tuple[int, int, int]) -> Image.Image:
    """Render an anti-aliased geometric Matchwire shield/pulse emblem using 4x supersampling."""
    scale = 4
    s = size * scale
    emblem = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(emblem)

    cx, cy = s // 2, s // 2
    r_outer = int(s * 0.44)
    r_inner = int(s * 0.36)

    d.ellipse((cx - r_outer, cy - r_outer, cx + r_outer, cy + r_outer), fill=(12, 20, 32, 240), outline=(*accent, 255), width=14)
    d.ellipse((cx - r_inner, cy - r_inner, cx + r_inner, cy + r_inner), outline=(255, 255, 255, 45), width=6)

    # Stylized broadcast M / pulse waveform inside emblem
    pts = [
        (cx - int(s * 0.22), cy + int(s * 0.12)),
        (cx - int(s * 0.12), cy - int(s * 0.14)),
        (cx, cy + int(s * 0.05)),
        (cx + int(s * 0.12), cy - int(s * 0.14)),
        (cx + int(s * 0.22), cy + int(s * 0.12)),
    ]
    d.line(pts, fill=(*accent, 255), width=22, joint="curve")

    return emblem.resize((size, size), Image.Resampling.LANCZOS)


def prepare_backgrounds(image_path: str, accent: tuple[int, int, int]) -> tuple[Path, Path, Path]:
    src = Image.open(image_path).convert("RGB")

    # BG 1: Clean upper-focused full-bleed crop for Scene 1 Hero
    bg1 = ImageOps.fit(src, (WIDTH, HEIGHT), method=Image.Resampling.LANCZOS, centering=(0.5, 0.28))
    bg1_path = Path("matchwire_bg_1.jpg")
    bg1.save(bg1_path, "JPEG", quality=92)

    # BG 2: Blurred, darkened atmospheric backdrop for Scene 2 Facts
    bg2 = ImageOps.fit(src, (WIDTH, HEIGHT), method=Image.Resampling.LANCZOS, centering=(0.5, 0.5))
    bg2 = bg2.filter(ImageFilter.GaussianBlur(28))
    dark2 = Image.new("RGBA", (WIDTH, HEIGHT), (8, 13, 22, 185))
    bg2 = Image.alpha_composite(bg2.convert("RGBA"), dark2).convert("RGB")
    bg2_path = Path("matchwire_bg_2.jpg")
    bg2.save(bg2_path, "JPEG", quality=90)

    # BG 3: Deep stadium spotlight backdrop for Scene 3 Outro
    bg3 = ImageOps.fit(src, (WIDTH, HEIGHT), method=Image.Resampling.LANCZOS, centering=(0.5, 0.5))
    bg3 = bg3.filter(ImageFilter.GaussianBlur(36))
    dark3 = Image.new("RGBA", (WIDTH, HEIGHT), (7, 11, 19, 205))
    glow = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
    ImageDraw.Draw(glow).ellipse((120, 320, 960, 1180), fill=(*accent, 52))
    glow = glow.filter(ImageFilter.GaussianBlur(110))
    bg3 = Image.alpha_composite(bg3.convert("RGBA"), dark3)
    bg3 = Image.alpha_composite(bg3, glow).convert("RGB")
    bg3_path = Path("matchwire_bg_3.jpg")
    bg3.save(bg3_path, "JPEG", quality=90)

    return bg1_path, bg2_path, bg3_path


def create_hud_overlays(article: dict) -> tuple[Path, Path, Path]:
    cls = article["classification"]
    accent = cls["accent"]
    badge = cls["badge"]
    title = clean_text(article["title"])
    source = clean_text(article["source"]).upper()
    bullets = article.get("bullets") or []

    # ------------------------------------------
    # HUD 1 — HERO BREAKING NEWS
    # ------------------------------------------
    hud1 = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
    d1 = ImageDraw.Draw(hud1)

    # Top contrast scrim
    for y in range(0, 300):
        alpha = int(205 * (1 - y / 300) ** 1.4)
        d1.line((0, y, WIDTH, y), fill=(8, 13, 22, alpha))

    # Bottom smooth fade scrim for headline card
    for y in range(680, HEIGHT):
        if y < 1040:
            ratio = (y - 680) / 360.0
            alpha = int(242 * (ratio ** 1.35))
        else:
            alpha = 242
        d1.line((0, y, WIDTH, y), fill=(8, 13, 22, alpha))

    # Progress bar dark track at top edge (y=0..8)
    d1.rectangle((0, 0, WIDTH, 8), fill=(255, 255, 255, 45))

    _draw_header(d1, badge, accent, right_tag="LATEST")

    headline_font, headline_lines, line_step = _fit_headline(d1, title, max_width=820, max_lines=5)
    total_text_h = len(headline_lines) * line_step
    start_y = max(920, min(1160, 1370 - total_text_h))

    # Glowing vertical accent bar next to headline
    d1.rounded_rectangle((68, start_y + 8, 78, start_y + total_text_h - 8), radius=5, fill=(*accent, 255))

    y_cur = start_y
    for line in headline_lines:
        d1.text((100, y_cur + 3), line, font=headline_font, fill=(0, 0, 0, 195))
        d1.text((98, y_cur), line, font=headline_font, fill=(248, 250, 252, 255))
        y_cur += line_step

    # Source bar inside safe zone
    meta_font = load_font("semibold", 26)
    _draw_pill(
        d1,
        (68, 1425),
        f"SOURCE: {source}",
        meta_font,
        bg_color=(18, 28, 44, 225),
        text_color=(215, 225, 235, 255),
        outline=(*accent, 140),
        pad_x=24,
        pad_y=13,
    )

    hud1_path = Path("matchwire_hud_1.png")
    hud1.save(hud1_path)

    # ------------------------------------------
    # HUD 2 — KEY DETAILS / WHAT HAPPENED
    # ------------------------------------------
    hud2 = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
    d2 = ImageDraw.Draw(hud2)

    d2.rectangle((0, 0, WIDTH, 8), fill=(255, 255, 255, 45))
    _draw_header(d2, "WHAT HAPPENED", accent, right_tag=source)

    # Frosted dark glass card inside safe zone — precompute bullets layout so card hugs content cleanly
    recap_font = load_font("bold", 34)
    recap_lines = _wrap_for_pixel_width(d2, title, recap_font, 780)[:3]

    if not bullets:
        bullets = [
            f"{source} reports major developments in this {badge.lower()} story.",
            "Tap the link in the description for the complete official article and full match coverage.",
        ]

    header_h = 46 + len(recap_lines) * 44 + 16 + 44
    max_card_bottom = 1495
    avail_h = max_card_bottom - (256 + header_h + 45)
    bullet_font_size = 35 if len(bullets) == 1 else (32 if len(bullets) == 2 else 29)
    num_font = load_font("black", 22)

    rendered_bullets: list[list[str]] = []
    b_font = load_font("medium", bullet_font_size)
    b_line_h = int(bullet_font_size * 1.36)

    while bullet_font_size >= 23:
        b_font = load_font("medium", bullet_font_size)
        b_line_h = int(bullet_font_size * 1.36)
        rendered_bullets = [_wrap_for_pixel_width(d2, b, b_font, 700)[:5] for b in bullets]
        total_est = sum(max(len(lines) * b_line_h, 52) + 36 for lines in rendered_bullets)
        if total_est <= avail_h:
            break
        bullet_font_size -= 2

    content_h = sum(max(len(lines) * b_line_h, 52) + 36 for lines in rendered_bullets)
    card_h = min(max_card_bottom - 256, max(540, header_h + content_h + 40))
    # Vertically balance the glass card inside the safe zone (y: 260..1495)
    card_top = 260 + max(0, (1220 - card_h) // 4)
    card_bottom = min(max_card_bottom, card_top + card_h)

    d2.rounded_rectangle((68, card_top, 932, card_bottom), radius=30, fill=(11, 18, 30, 224), outline=(*accent, 135), width=3)

    cy = card_top + 46
    for line in recap_lines:
        d2.text((108, cy), line, font=recap_font, fill=(248, 250, 252, 255))
        cy += 44

    cy += 16
    d2.rounded_rectangle((108, cy, 248, cy + 6), radius=3, fill=(*accent, 255))
    d2.rectangle((258, cy + 2, 892, cy + 4), fill=(255, 255, 255, 35))
    cy += 38

    for idx, wrapped in enumerate(rendered_bullets, start=1):
        badge_box = (108, cy + 4, 160, cy + 48)
        d2.rounded_rectangle(badge_box, radius=12, fill=(*accent, 38), outline=(*accent, 200), width=2)
        num_str = f"0{idx}"
        nb = d2.textbbox((0, 0), num_str, font=num_font)
        d2.text(
            (108 + (52 - (nb[2] - nb[0])) // 2, cy + 4 + (44 - (nb[3] - nb[1])) // 2 - nb[1]),
            num_str,
            font=num_font,
            fill=(*accent, 255),
        )

        text_y = cy
        for line in wrapped:
            d2.text((182, text_y), line, font=b_font, fill=(228, 236, 244, 255))
            text_y += b_line_h

        cy = max(text_y + 32, cy + 80)
        if cy > card_bottom - 40:
            break

    hud2_path = Path("matchwire_hud_2.png")
    hud2.save(hud2_path)

    # ------------------------------------------
    # HUD 3 — MATCHWIRE CTA OUTRO
    # ------------------------------------------
    hud3 = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
    d3 = ImageDraw.Draw(hud3)

    d3.rectangle((0, 0, WIDTH, 8), fill=(255, 255, 255, 45))

    center_x = 520  # Visually centered while staying clear of right-side Shorts buttons

    if LOGO_PATH.exists():
        logo_size = 520
        logo_img = Image.open(LOGO_PATH).convert("RGBA").resize(
            (logo_size, logo_size), Image.Resampling.LANCZOS
        )
        # Soft atmospheric glow behind the official Matchwire circular badge
        badge_glow = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
        ImageDraw.Draw(badge_glow).ellipse(
            (center_x - 275, 255, center_x + 275, 805),
            fill=(*accent, 75),
        )
        badge_glow = badge_glow.filter(ImageFilter.GaussianBlur(55))
        hud3 = Image.alpha_composite(hud3, badge_glow)
        hud3.alpha_composite(logo_img, (center_x - logo_size // 2, 270))
        d3 = ImageDraw.Draw(hud3)
        card_top = 860
    else:
        emblem = _draw_emblem(190, accent)
        hud3.alpha_composite(emblem, (center_x - 95, 390))

        brand_big = load_font("black", 76)
        bw = d3.textbbox((0, 0), "MATCHWIRE", font=brand_big)
        d3.text((center_x - (bw[2] - bw[0]) // 2, 625), "MATCHWIRE", font=brand_big, fill=(248, 250, 252, 255))

        sub_font = load_font("bold", 28)
        sub_text = "MAIN FOOTBALL NEWS  •  ZERO NOISE"
        sw = d3.textbbox((0, 0), sub_text, font=sub_font)
        d3.text((center_x - (sw[2] - sw[0]) // 2, 730), sub_text, font=sub_font, fill=(*accent, 255))
        card_top = 840

    # Clean glass CTA panel
    d3.rounded_rectangle((100, card_top, 940, card_top + 450), radius=30, fill=(12, 20, 32, 224), outline=(*accent, 145), width=3)

    cta_h = load_font("bold", 40)
    cta_b = load_font("medium", 30)
    for txt, y_off, fnt, col in (
        ("Follow @matchwirenews", 60, cta_h, (248, 250, 252, 255)),
        (f"Source: {source}", 155, cta_b, (205, 216, 226, 255)),
        ("Full article link in description", 225, cta_b, (205, 216, 226, 255)),
        ("Subscribe for daily football updates", 325, load_font("bold", 30), (*accent, 255)),
    ):
        bb = d3.textbbox((0, 0), txt, font=fnt)
        d3.text((center_x - (bb[2] - bb[0]) // 2, card_top + y_off), txt, font=fnt, fill=col)

    hud3_path = Path("matchwire_hud_3.png")
    hud3.save(hud3_path)

    return hud1_path, hud2_path, hud3_path


# ==========================================
# VIDEO RENDERING WITH FFMPEG
# ==========================================

def create_video(
    bg_paths: tuple[Path, Path, Path],
    hud_paths: tuple[Path, Path, Path],
    accent: tuple[int, int, int],
) -> None:
    bg1, bg2, bg3 = bg_paths
    hud1, hud2, hud3 = hud_paths

    f1 = int(SCENE_1_DUR * FPS)
    f2 = int(SCENE_2_DUR * FPS)
    f3 = int(SCENE_3_DUR * FPS)
    accent_hex = "0x{:02x}{:02x}{:02x}".format(*accent)

    inputs = [
        "-i", str(bg1),
        "-loop", "1", "-framerate", str(FPS), "-t", str(SCENE_1_DUR), "-i", str(hud1),
        "-i", str(bg2),
        "-loop", "1", "-framerate", str(FPS), "-t", str(SCENE_2_DUR), "-i", str(hud2),
        "-i", str(bg3),
        "-loop", "1", "-framerate", str(FPS), "-t", str(SCENE_3_DUR), "-i", str(hud3),
    ]

    has_bgm = BGM_PATH.exists()
    if has_bgm:
        inputs += ["-stream_loop", "-1", "-i", str(BGM_PATH)]

    offset_1 = SCENE_1_DUR - XFADE_DUR
    offset_2 = offset_1 + SCENE_2_DUR - XFADE_DUR

    filter_parts = [
        # Scene 1: smooth slow push-in zoom + HUD overlay
        f"[0:v]scale=1620:2880,zoompan=z='min(zoom+0.0005,1.12)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={f1}:s={WIDTH}x{HEIGHT}:fps={FPS},setsar=1[bg0]",
        "[bg0][1:v]overlay=0:0:shortest=1,format=yuv420p[s0]",

        # Scene 2: slow subtle drift/zoom on blurred backdrop + glass card HUD
        f"[2:v]scale=1620:2880,zoompan=z='1.04+0.04*(on/{f2})':x='(iw-iw/zoom)*0.5':y='(ih-ih/zoom)*0.5':d={f2}:s={WIDTH}x{HEIGHT}:fps={FPS},setsar=1[bg1]",
        "[bg1][3:v]overlay=0:0:shortest=1,format=yuv420p[s1]",

        # Scene 3: smooth zoom-out outro + emblem HUD
        f"[4:v]scale=1620:2880,zoompan=z='max(1.10-0.0007*on,1.0)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={f3}:s={WIDTH}x{HEIGHT}:fps={FPS},setsar=1[bg2]",
        "[bg2][5:v]overlay=0:0:shortest=1,format=yuv420p[s2]",

        # Smooth cross-slide transitions
        f"[s0][s1]xfade=transition=smoothleft:duration={XFADE_DUR}:offset={offset_1}[x01]",
        f"[x01][s2]xfade=transition=smoothleft:duration={XFADE_DUR}:offset={offset_2}[merged]",

        # Animated progress bar gliding cleanly inside the top track (x: 68..932, y: 126)
        f"color=c={accent_hex}:s=864x6:d={TOTAL_DUR}:r={FPS}[pbar]",
        f"[merged][pbar]overlay=x='68-864+864*(t/{TOTAL_DUR})':y=126:shortest=1[rawv]",
        "[rawv]crop=864:6:68:126[clip_unused];" if False else "[rawv]drawbox=x=0:y=126:w=68:h=6:color=0x080d16@1:t=fill,drawbox=x=932:y=126:w=148:h=6:color=0x080d16@1:t=fill,format=yuv420p[outv]",
    ]

    # Wait: let's mask the progress bar cleanly without overwriting the scene background at x<68 or x>932!
    # Instead of solid drawbox over the photo, use `geq`/crop on pbar OR pad? Even simpler:
    # Make a 864x6 color bar and mask it with a 1080x6 transparent strip? Actually, `crop` on [pbar] with dynamic width isn't needed if we mask with `[pbar]scale=...` or simply place the full-width progress bar along y=126 across 0..1080!
    # A full-width 6px progress bar at y=126 across 0..1080 looks even cleaner (no side masking needed)!

    filter_parts = [
        f"[0:v]scale=1620:2880,zoompan=z='min(zoom+0.0005,1.12)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={f1}:s={WIDTH}x{HEIGHT}:fps={FPS},setsar=1[bg0]",
        "[bg0][1:v]overlay=0:0:shortest=1,format=yuv420p[s0]",
        f"[2:v]scale=1620:2880,zoompan=z='1.04+0.04*(on/{f2})':x='(iw-iw/zoom)*0.5':y='(ih-ih/zoom)*0.5':d={f2}:s={WIDTH}x{HEIGHT}:fps={FPS},setsar=1[bg1]",
        "[bg1][3:v]overlay=0:0:shortest=1,format=yuv420p[s1]",
        f"[4:v]scale=1620:2880,zoompan=z='max(1.10-0.0007*on,1.0)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={f3}:s={WIDTH}x{HEIGHT}:fps={FPS},setsar=1[bg2]",
        "[bg2][5:v]overlay=0:0:shortest=1,format=yuv420p[s2]",
        f"[s0][s1]xfade=transition=smoothleft:duration={XFADE_DUR}:offset={offset_1}[x01]",
        f"[x01][s2]xfade=transition=smoothleft:duration={XFADE_DUR}:offset={offset_2}[merged]",
        f"color=c={accent_hex}:s={WIDTH}x8:d={TOTAL_DUR}:r={FPS}[pbar]",
        f"[merged][pbar]overlay=x='-{WIDTH}+{WIDTH}*(t/{TOTAL_DUR})':y=0:shortest=1,format=yuv420p[outv]",
    ]

    if has_bgm:
        filter_parts.append(
            f"[6:a]volume=0.22,atrim=duration={TOTAL_DUR},"
            f"afade=t=in:st=0:d=0.8,"
            f"afade=t=out:st={TOTAL_DUR - 1.8}:d=1.8[bgm]"
        )
        map_args = ["-map", "[outv]", "-map", "[bgm]", "-c:a", "aac", "-b:a", "192k"]
    else:
        map_args = ["-map", "[outv]"]

    command = [
        "ffmpeg",
        "-hide_banner",
        "-loglevel", "warning",
        "-y",
        "-threads", "2",
        *inputs,
        "-filter_complex", ";".join(filter_parts),
        *map_args,
        "-t", str(TOTAL_DUR),
        "-c:v", "libx264",
        "-threads", "2",
        "-preset", "fast",
        "-crf", "20",
        "-pix_fmt", "yuv420p",
        "-movflags", "+faststart",
        OUTPUT,
    ]

    subprocess.run(command, check=True)


def main():
    print("=================================")
    print("MATCHWIRE BROADCAST SHORT BUILDER")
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

    bg_paths = prepare_backgrounds(enriched["_image_path"], cls["accent"])
    hud_paths = create_hud_overlays(enriched)

    print(f"🎬 Rendering {TOTAL_DUR:.1f}s broadcast Short (1080x1920 @ {FPS}fps)...")
    create_video(bg_paths, hud_paths, cls["accent"])

    print(f"✅ Matchwire Short ready: {OUTPUT} ({TOTAL_DUR:.1f}s)")


if __name__ == "__main__":
    main()
