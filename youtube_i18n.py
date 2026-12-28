"""Matchwire multi-language localization, bilingual formatting, SRT captions, and voice-dubbing helper.

Supports 9 Matchwire languages:
  en (English), ml (Malayalam), hi (Hindi), ar (Arabic),
  es (Spanish), pt (Portuguese), fr (French), de (German), it (Italian)
"""

from __future__ import annotations

import asyncio
import json
import subprocess
import tempfile
import urllib.parse
import urllib.request
from pathlib import Path

from googleapiclient.errors import HttpError
from googleapiclient.http import MediaFileUpload

LANG_META = {
    "en": {"name": "English", "native": "English", "voice": "en-US-AndrewNeural"},
    "ml": {"name": "Malayalam", "native": "മലയാളം", "voice": "ml-IN-MidhunNeural"},
    "ta": {"name": "Tamil", "native": "தமிழ்", "voice": "ta-IN-ValluvarNeural"},
    "hi": {"name": "Hindi", "native": "हिन्दी", "voice": "hi-IN-MadhurNeural"},
    "te": {"name": "Telugu", "native": "తెలుగు", "voice": "te-IN-MohanNeural"},
    "kn": {"name": "Kannada", "native": "ಕನ್ನಡ", "voice": "kn-IN-GaganNeural"},
    "bn": {"name": "Bengali", "native": "বাংলা", "voice": "bn-IN-BashkarNeural"},
    "ar": {"name": "Arabic", "native": "العربية", "voice": "ar-SA-HamedNeural"},
    "es": {"name": "Spanish", "native": "Español", "voice": "es-ES-AlvaroNeural"},
    "pt": {"name": "Portuguese", "native": "Português", "voice": "pt-BR-AntonioNeural"},
    "fr": {"name": "French", "native": "Français", "voice": "fr-FR-YvesNeural"},
    "de": {"name": "German", "native": "Deutsch", "voice": "de-DE-ChristophNeural"},
    "it": {"name": "Italian", "native": "Italiano", "voice": "it-IT-DiegoNeural"},
    "nl": {"name": "Dutch", "native": "Nederlands", "voice": "nl-NL-MaartenNeural"},
    "ja": {"name": "Japanese", "native": "日本語", "voice": "ja-JP-KeitaNeural"},
    "ko": {"name": "Korean", "native": "한국어", "voice": "ko-KR-InJoonNeural"},
    "id": {"name": "Indonesian", "native": "Bahasa Indonesia", "voice": "id-ID-ArdiNeural"},
    "ru": {"name": "Russian", "native": "Русский", "voice": "ru-RU-DmitryNeural"},
    "tr": {"name": "Turkish", "native": "Türkçe", "voice": "tr-TR-AhmetNeural"},
}

TARGET_LANGS = (
    "ml", "ta", "hi", "te", "kn", "bn",
    "ar", "es", "pt", "fr", "de", "it",
    "nl", "ja", "ko", "id", "ru", "tr",
)
CAPTION_LANGS = ("en", "ml", "ta", "hi")
ALL_LANGS = ("en",) + TARGET_LANGS

_TRANSLATE_CACHE: dict[tuple[str, str], str] = {}


def translate_text(text: str, target_lang: str) -> str:
    """Translate short English sports text into target_lang via public Google Translate endpoint."""
    src = (text or "").strip()
    if not src or target_lang == "en":
        return src
    cache_key = (target_lang, src)
    if cache_key in _TRANSLATE_CACHE:
        return _TRANSLATE_CACHE[cache_key]

    try:
        url = "https://translate.googleapis.com/translate_a/single?" + urllib.parse.urlencode(
            {"client": "gtx", "sl": "en", "tl": target_lang, "dt": "t", "q": src}
        )
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=8) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        translated = "".join(seg[0] for seg in data[0] if seg and seg[0]).strip()
        if translated:
            _TRANSLATE_CACHE[cache_key] = translated
            return translated
    except Exception:
        pass
    return src


def translate_batch(lines: list[str], target_lang: str) -> list[str]:
    """Translate multiple lines in one request with per-line fallback."""
    if not lines or target_lang == "en":
        return list(lines)

    clean = [(s or "").strip() for s in lines]
    sentinel = "\n@@@\n"
    joined = sentinel.join(clean)
    if len(joined) <= 2200:
        translated = translate_text(joined, target_lang)
        parts = [p.strip() for p in translated.split("@@@")]
        if len(parts) == len(clean) and all(parts):
            return parts

    return [translate_text(s, target_lang) for s in clean]


def clip_yt_title(title: str, suffix: str = " #Shorts") -> str:
    """Clamp YouTube video title cleanly to <= 100 chars on a word boundary."""
    t = " ".join((title or "").split())
    if not t:
        return "Matchwire Football News #Shorts"
    if len(t) + len(suffix) <= 100 and "#shorts" not in t.lower():
        return f"{t}{suffix}"
    if len(t) <= 100:
        return t
    limit = 100 - len(suffix) if "#shorts" not in t.lower() else 97
    cut = t[:limit].rsplit(" ", 1)[0].rstrip(" ,;:-|•-")
    if not cut:
        cut = t[:limit].strip()
    return f"{cut}{suffix}" if "#shorts" not in cut.lower() and len(cut) + len(suffix) <= 100 else f"{cut}..."


def build_multilang_localizations(
    eng_title: str,
    eng_description: str,
    summary_text: str,
    bullets: list[str],
    link: str,
    hashtags: list[str],
) -> tuple[str, dict[str, dict[str, str]]]:
    """Build Malayalam bilingual summary + YouTube localizations dict across all 8 non-English languages."""
    core_title = eng_title.replace(" | Football News #Shorts", "").replace(" #Shorts", "").strip()
    source_lines = [core_title]
    if summary_text and summary_text.strip().lower() != core_title.lower():
        source_lines.append(summary_text.strip())
    for b in bullets[:2]:
        source_lines.append(b.strip())

    ml_lines = translate_batch(source_lines, "ml")
    ml_title_raw = ml_lines[0] if ml_lines else core_title
    ml_summary_lines = ml_lines[1:] if len(ml_lines) > 1 else []

    ml_section = f"🇮🇳 മലയാളം:\n📰 {ml_title_raw}\n"
    if ml_summary_lines:
        ml_section += "\n".join(f"▸ {line}" for line in ml_summary_lines) + "\n"
    ml_section += "\n"

    # Place Malayalam summary cleanly near top of primary English description
    if "🔗 Full story:" in eng_description:
        head, tail = eng_description.split("🔗 Full story:", 1)
        bilingual_desc = f"{head}{ml_section}🔗 Full story:{tail}"
    else:
        bilingual_desc = f"{eng_description}\n\n{ml_section}"

    localizations: dict[str, dict[str, str]] = {}
    tag_line = " ".join(hashtags[:6])

    for lang in TARGET_LANGS:
        lines = ml_lines if lang == "ml" else translate_batch(source_lines, lang)
        loc_title = clip_yt_title(lines[0] if lines else core_title)
        body_bullets = lines[1:] if len(lines) > 1 else []
        desc_parts = [f"⚽ MATCHWIRE ({LANG_META[lang]['native']})", "", f"📰 {lines[0] if lines else core_title}"]
        if body_bullets:
            desc_parts.extend(["", *[f"▸ {b}" for b in body_bullets]])
        if link:
            desc_parts.extend(["", f"🔗 {link}"])
        desc_parts.extend(["", "📲 @matchwirenews", tag_line])
        localizations[lang] = {
            "title": loc_title,
            "description": "\n".join(desc_parts)[:4900],
        }

    return bilingual_desc[:4900], localizations


def _fmt_srt_time(seconds: float) -> str:
    ms_total = max(0, int(round(seconds * 1000)))
    hrs, rem = divmod(ms_total, 3600000)
    mins, rem = divmod(rem, 60000)
    secs, ms = divmod(rem, 1000)
    return f"{hrs:02d}:{mins:02d}:{secs:02d},{ms:03d}"


def build_srt_content(beats_timings: list[dict], lang: str) -> str:
    """Create valid SRT subtitle text synced to beat audio start/end timings."""
    speeches = [str(b.get("speech") or "").strip() for b in beats_timings if (b.get("speech") or "").strip()]
    if not speeches:
        return ""
    translated = speeches if lang == "en" else translate_batch(speeches, lang)

    entries: list[str] = []
    idx = 0
    for b in beats_timings:
        raw = str(b.get("speech") or "").strip()
        if not raw:
            continue
        txt = translated[idx] if idx < len(translated) else raw
        idx += 1
        start = float(b.get("start", 0.0))
        end = max(start + 1.2, float(b.get("end", start + 3.0)))
        entries.append(f"{idx}\n{_fmt_srt_time(start)} --> {_fmt_srt_time(end)}\n{txt}\n")
    return "\n".join(entries)


def upload_multilang_captions(youtube, video_id: str, beats_file: Path, log_fn=print) -> int:
    """Upload synced CC subtitle tracks (EN base for auto-dubbing/auto-translate + ML/TA/HI) when youtube.force-ssl is granted."""
    if not beats_file.exists():
        return 0
    try:
        beats_timings = json.loads(beats_file.read_text())
    except Exception:
        return 0
    if not isinstance(beats_timings, list) or not beats_timings:
        return 0

    uploaded = 0
    with tempfile.TemporaryDirectory() as tmpdir:
        for lang in CAPTION_LANGS:
            srt_text = build_srt_content(beats_timings, lang)
            if not srt_text:
                continue
            srt_path = Path(tmpdir) / f"captions_{lang}.srt"
            srt_path.write_text(srt_text, encoding="utf-8")
            try:
                youtube.captions().insert(
                    part="snippet",
                    body={
                        "snippet": {
                            "videoId": video_id,
                            "language": lang,
                            "name": f"Matchwire ({LANG_META[lang]['native']})",
                            "isDraft": False,
                        }
                    },
                    media_body=MediaFileUpload(str(srt_path), mimetype="application/x-subrip"),
                ).execute()
                uploaded += 1
            except HttpError as exc:
                err = str(exc)
                if exc.resp.status == 403 or "insufficientPermissions" in err:
                    log_fn("ℹ️ Skipped multi-language CC captions (run youtube_oauth.py once to grant youtube.force-ssl scope).")
                    return uploaded
                log_fn(f"⚠️ Caption upload [{lang}] skipped: {exc}")
            except Exception as exc:
                log_fn(f"⚠️ Caption upload [{lang}] error: {exc}")

    if uploaded:
        log_fn(f"🌐 Uploaded synced CC subtitles for {uploaded}/9 languages.")
    return uploaded


def generate_dub_audio_tracks(beats_timings: list[dict], out_dir: Path, total_dur: float) -> list[Path]:
    """Optional offline helper: render time-synced .m4a voice dub tracks for all 9 languages."""
    import edge_tts

    out_dir.mkdir(parents=True, exist_ok=True)
    speeches = [str(b.get("speech") or "").strip() for b in beats_timings]
    starts = [float(b.get("start", 0.0)) for b in beats_timings]
    created: list[Path] = []

    with tempfile.TemporaryDirectory() as tmpdir:
        for lang in ALL_LANGS:
            texts = speeches if lang == "en" else translate_batch(speeches, lang)
            voice = LANG_META[lang]["voice"]
            mp3_parts: list[Path] = []

            async def _synth_lang():
                for i, t in enumerate(texts):
                    p = Path(tmpdir) / f"{lang}_{i}.mp3"
                    if t:
                        await edge_tts.Communicate(t, voice, rate="+2%").save(str(p))
                        mp3_parts.append(p)
                    else:
                        mp3_parts.append(Path())

            asyncio.run(_synth_lang())

            inputs: list[str] = []
            filters: list[str] = []
            labels: list[str] = []
            idx = 0
            for start, mp3p in zip(starts, mp3_parts):
                if not mp3p or not mp3p.exists():
                    continue
                inputs += ["-i", str(mp3p)]
                delay_ms = max(0, int(round(start * 1000)))
                filters.append(f"[{idx}:a]aresample=44100,aformat=sample_rates=44100:channel_layouts=stereo,adelay={delay_ms}:all=1[d{idx}]")
                labels.append(f"[d{idx}]")
                idx += 1
            if not labels:
                continue
            filters.append(f"{''.join(labels)}amix=inputs={len(labels)}:normalize=0,apad=whole_dur={total_dur:.2f},alimiter=limit=0.95[outa]")
            out_m4a = out_dir / f"dub_{lang}.m4a"
            subprocess.run(
                [
                    "ffmpeg", "-y", "-v", "error", *inputs,
                    "-filter_complex", ";".join(filters),
                    "-map", "[outa]", "-c:a", "aac", "-b:a", "192k", str(out_m4a),
                ],
                check=True,
            )
            created.append(out_m4a)
    return created
