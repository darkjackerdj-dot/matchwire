import asyncio
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import edge_tts
from PIL import Image, ImageDraw, ImageFilter

from youtube_news_short import (
    FPS,
    HEIGHT,
    LOGO_PATH,
    WIDTH,
    _draw_masthead,
    _draw_tracked_text,
    _fit_text_block,
    _probe_duration,
    create_video,
    load_font,
)

BASE_DIR = Path(__file__).resolve().parent
PROMO_DIR = BASE_DIR / "promo_multilang"

# 9 Country / Region Languages with native Male neural broadcast voices
LANG_CONFIGS: dict[str, dict] = {
    "en": {
        "label": "English (Global)",
        "voice": "en-US-AndrewNeural",
        "beats": [
            "Why wait hours to hear what happened in football? Matchwire brings you breaking football news just seconds after it happens.",
            "From confirmed transfers and live goal alerts to Premier League, Champions League, Al-Nassr, and national team action worldwide.",
            "Plus half-time stats, player ratings, and full league points tables the moment every matchday finishes on Telegram and YouTube.",
            "Subscribe to Matchwire right now on YouTube and join at MatchwireNews on Telegram so you never miss a single update!",
        ],
    },
    "es": {
        "label": "Spanish (Spain / LatAm)",
        "voice": "es-ES-AlvaroNeural",
        "beats": [
            "¿Por qué esperar horas por las noticias del fútbol? Matchwire te trae las últimas noticias en solo segundos.",
            "Desde fichajes confirmados y goles en vivo hasta Champions League, LaLiga, Al-Nassr y selecciones nacionales.",
            "Con estadísticas al descanso, calificaciones de jugadores y tablas completas de liga al terminar cada jornada.",
            "¡Suscríbete a Matchwire en YouTube ahora y síguenos en Telegram como MatchwireNews para no perderte nada!",
        ],
    },
    "pt": {
        "label": "Portuguese (Brazil / Portugal)",
        "voice": "pt-BR-AntonioNeural",
        "beats": [
            "Por que esperar horas para saber o que rolou no futebol? O Matchwire entrega notícias em segundos.",
            "De transferências confirmadas e alertas de gol ao vivo até Champions, Brasileirão, Al-Nassr e seleções nacionais.",
            "Com estatísticas do intervalo, notas dos jogadores e tabelas completas assim que a rodada termina.",
            "Inscreva-se agora no Matchwire no YouTube e siga arroba MatchwireNews no Telegram!",
        ],
    },
    "fr": {
        "label": "French (France)",
        "voice": "fr-FR-YvesNeural",
        "beats": [
            "Pourquoi attendre des heures pour suivre le foot ? Matchwire vous livre l'actualité en quelques secondes.",
            "Des transferts confirmés et buts en direct jusqu'à la Ligue des Champions, Al-Nassr et les sélections nationales.",
            "Avec statistiques à la mi-temps, notes des joueurs et classements complets dès la fin de chaque journée.",
            "Abonnez-vous à Matchwire sur YouTube et rejoignez MatchwireNews sur Telegram dès maintenant !",
        ],
    },
    "de": {
        "label": "German (Germany)",
        "voice": "de-DE-ChristophNeural",
        "beats": [
            "Warum stundenlang auf Fußball-News warten? Matchwire liefert dir Eilmeldungen in nur wenigen Sekunden.",
            "Von bestätigten Transfers und Live-Toren bis Champions League, Bundesliga, Al-Nassr und Nationalmannschaften.",
            "Inklusive Halbzeit-Statistiken, Spielerbewertungen und kompletter Tabelle direkt nach jedem Spieltag.",
            "Abonniere Matchwire jetzt auf YouTube und folge MatchwireNews auf Telegram!",
        ],
    },
    "it": {
        "label": "Italian (Italy)",
        "voice": "it-IT-DiegoNeural",
        "beats": [
            "Perché aspettare ore per le notizie di calcio? Matchwire ti porta gli aggiornamenti in pochi secondi.",
            "Dai trasferimenti ufficiali ai gol in diretta, fino a Serie A, Champions League, Al-Nassr e nazionali.",
            "Con statistiche all'intervallo, pagelle dei giocatori e classifiche complete a fine giornata.",
            "Iscriviti subito a Matchwire su YouTube e seguici su Telegram su MatchwireNews!",
        ],
    },
    "ar": {
        "label": "Arabic (Saudi / MENA)",
        "voice": "ar-SA-HamedNeural",
        "beats": [
            "لماذا تنتظر ساعات لمعرفة أخبار كرة القدم؟ ماتش واير ينقل لك الأخبار العاجلة خلال ثوانٍ.",
            "من أخبار الانتقالات المؤكدة والأهداف المباشرة إلى دوري أبطال آسيا والنصر والدوريات الكبرى والمنتخبات.",
            "مع إحصائيات الشوط الأول وتقييمات اللاعبين وجدول الترتيب الكامل فور نهاية كل جولة.",
            "اشترك الآن في قناة ماتش واير على يوتيوب وتابعنا على تيليجرام في MatchwireNews!",
        ],
    },
    "hi": {
        "label": "Hindi (India)",
        "voice": "hi-IN-MadhurNeural",
        "beats": [
            "फुटबॉल की ताज़ा खबरों के लिए घंटों इंतज़ार क्यों करें? मैचवायर आपको कुछ ही सेकंड में हर बड़ा अपडेट देता है।",
            "कन्फर्म ट्रांसफर और लाइव गोल अलर्ट से लेकर प्रीमियर लीग, चैंपियंस लीग, अल नासर और नेशनल टीम के मैच तक।",
            "हाफ-टाइम स्टैट्स, प्लेयर रेटिंग्स और हर मैचडे के बाद पूरा पॉइंट्स टेबल सीधे आपके फोन पर।",
            "अभी YouTube पर Matchwire को सब्सक्राइब करें और Telegram पर MatchwireNews से जुड़ें!",
        ],
    },
    "ml": {
        "label": "Malayalam (Kerala / India)",
        "voice": "ml-IN-MidhunNeural",
        "beats": [
            "ഏറ്റവും പുതിയ ഫുട്ബോൾ വാർത്തകൾക്കായി ഇനി മണിക്കൂറുകൾ കാത്തിരിക്കേണ്ട! സെക്കൻഡുകൾക്കുള്ളിൽ മാച്ച്‌വയർ നിങ്ങളിലേക്ക് വാർത്തകൾ എത്തിക്കുന്നു.",
            "ട്രാൻസ്ഫർ അപ്ഡേറ്റുകളും ലൈവ് ഗോൾ അലേർട്ടുകളും മുതൽ പ്രീമിയർ ലീഗ്, ചാമ്പ്യൻസ് ലീഗ്, അൽ നസ്ർ, നാഷണൽ ടീം മത്സരങ്ങൾ വരെ.",
            "ഹാഫ് ടൈം സ്റ്റാറ്റസ്, പ്ലെയർ റേറ്റിംഗ്സ്, കൂടാതെ എല്ലാ ദിവസത്തെയും ഫുൾ പോയിന്റ് ടേബിളും ടെലിഗ്രാമിലും യൂട്യൂബിലും ലഭിക്കും.",
            "ഇപ്പോൾ തന്നെ YouTube-ൽ Matchwire സബ്സ്ക്രൈബ് ചെയ്യൂ, Telegram-ൽ MatchwireNews ഫോളോ ചെയ്യൂ!",
        ],
    },
}


async def _synth_lang_beats(beats: list[dict], voice: str, prefix: str) -> list[Path]:
    paths: list[Path] = []
    for i, b in enumerate(beats):
        out_p = Path(f"matchwire_promo_vo_{prefix}_{i}.mp3")
        comm = edge_tts.Communicate(b["speech"], voice, rate="+2%")
        await comm.save(str(out_p))
        paths.append(out_p)
    return paths


def _generate_promo_voiceover(speech_list: list[str], voice: str, prefix: str) -> dict:
    beats = [{"speech": s} for s in speech_list]
    paths = asyncio.run(_synth_lang_beats(beats, voice, prefix))
    durations = [max(3.6, round(_probe_duration(p) + 0.45, 2)) for p in paths]
    return {"paths": paths, "durations": durations, "voice": voice}


def _build_promo_visuals_and_huds() -> tuple[list[dict], list[dict], tuple[int, int, int]]:
    accent = (16, 185, 129)
    CX = WIDTH // 2
    X0, X1 = 58, 1022
    IX0, IX1 = 96, 984

    visuals = []
    for i in range(4):
        bg = Image.new("RGB", (540, 960), (7, 11, 17))
        glow = Image.new("RGBA", (540, 960), (0, 0, 0, 0))
        gd = ImageDraw.Draw(glow)
        gd.ellipse((-90, 50 + i * 40, 350, 480 + i * 40), fill=(16, 185, 129, 52))
        gd.ellipse((210, 260 - i * 30, 620, 660 - i * 30), fill=(37, 99, 235, 42))
        glow = glow.filter(ImageFilter.GaussianBlur(55))
        bg = Image.alpha_composite(bg.convert("RGBA"), glow).convert("RGB")
        bg_path = Path(f"matchwire_promo_bg_{i}.jpg")
        bg.save(bg_path, "JPEG", quality=92)
        visuals.append({"bg": bg_path})

    huds: list[dict] = []

    # --- BEAT 0: SPEED PROMISE (LATEST NEWS IN SECONDS) ---
    frm0 = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
    _draw_masthead(ImageDraw.Draw(frm0), "OFFICIAL CHANNEL", accent)
    frm0_p = Path("matchwire_promo_hud_0_frame.png")
    frm0.save(frm0_p)

    crd0 = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
    if LOGO_PATH.exists():
        lg = Image.open(LOGO_PATH).convert("RGBA").resize((360, 360), Image.Resampling.LANCZOS)
        halo = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
        ImageDraw.Draw(halo).ellipse((CX - 210, 200, CX + 210, 620), fill=(*accent, 58))
        halo = halo.filter(ImageFilter.GaussianBlur(55))
        crd0 = Image.alpha_composite(crd0, halo)
        crd0.alpha_composite(lg, (CX - 180, 230))

    d0 = ImageDraw.Draw(crd0)
    d0.rounded_rectangle((X0, 626, X1, 1370), radius=22, fill=(10, 15, 24, 242), outline=(*accent, 145), width=2)
    d0.rectangle((X0, 626, X1, 632), fill=(*accent, 255))

    pill_txt = "INSTANT FOOTBALL COVERAGE"
    pf = load_font("condensed", 24)
    pb = d0.textbbox((0, 0), pill_txt, font=pf)
    d0.rounded_rectangle((CX - (pb[2] - pb[0]) // 2 - 24, 676, CX + (pb[2] - pb[0]) // 2 + 24, 722), radius=8, fill=(*accent, 255))
    d0.text((CX - (pb[2] - pb[0]) // 2, 684), pill_txt, font=pf, fill=(7, 11, 17, 255))

    hf, hlines, hstep = _fit_text_block(d0, "LATEST FOOTBALL NEWS IN SECONDS", "black", (64, 56, 48), 860, 3)
    hy = 768
    for line in hlines:
        lb = d0.textbbox((0, 0), line, font=hf)
        d0.text((CX - (lb[2] - lb[0]) // 2, hy), line, font=hf, fill=(248, 250, 252, 255))
        hy += hstep

    # 3 speed pillars
    pillars = [
        ("FAST", "Real-Time Alerts"),
        ("GLOBAL", "All Top Leagues"),
        ("PURE", "Zero Clickbait"),
    ]
    cw = (IX1 - IX0 - 32) // 3
    for i, (ttl, sub) in enumerate(pillars):
        px0 = IX0 + i * (cw + 16)
        d0.rounded_rectangle((px0, 1110, px0 + cw, 1295), radius=14, fill=(16, 24, 38, 235), outline=(255, 255, 255, 32), width=1)
        tb = d0.textbbox((0, 0), ttl, font=load_font("black", 36))
        d0.text((px0 + cw // 2 - (tb[2] - tb[0]) // 2, 1152), ttl, font=load_font("black", 36), fill=(*accent, 255))
        sb = d0.textbbox((0, 0), sub, font=load_font("semibold", 22))
        d0.text((px0 + cw // 2 - (sb[2] - sb[0]) // 2, 1222), sub, font=load_font("semibold", 22), fill=(215, 226, 238, 255))

    d0.rectangle((X0, 1410, X1, 1470), fill=(15, 22, 34, 242))
    d0.rectangle((X0, 1410, X0 + 188, 1470), fill=(*accent, 255))
    d0.text((X0 + 22, 1426), "MATCHWIRE", font=load_font("black", 22), fill=(7, 11, 17, 255))
    d0.text((X0 + 210, 1427), "GLOBAL FOOTBALL NETWORK", font=load_font("condensed", 22), fill=(210, 220, 232, 255))
    crd0_p = Path("matchwire_promo_hud_0_card.png")
    crd0.save(crd0_p)
    huds.append({"kind": "match_panel", "frame": frm0_p, "card": crd0_p})

    # --- BEAT 1: WHAT YOU GET ---
    frm1 = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
    _draw_masthead(ImageDraw.Draw(frm1), "WHAT YOU GET", accent)
    frm1_p = Path("matchwire_promo_hud_1_frame.png")
    frm1.save(frm1_p)

    crd1 = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
    d1 = ImageDraw.Draw(crd1)
    d1.rounded_rectangle((X0, 214, X1, 1370), radius=22, fill=(10, 15, 24, 242), outline=(255, 255, 255, 42), width=1)
    d1.rectangle((X0, 214, X1, 220), fill=(*accent, 255))
    _draw_tracked_text(d1, (IX0, 252), "EVERY COMPETITION COVERED", load_font("condensed", 25), (*accent, 255), tracking=2)

    features = [
        ("BREAKING & TRANSFERS", "Confirmed deals, contract news & Fabrizio-tier updates", (250, 204, 21)),
        ("LIVE GOAL & HT ALERTS", "Instant goal graphics & Half-Time breakdowns as it happens", (16, 185, 129)),
        ("WORLDWIDE LEAGUES", "Premier League, UCL, LaLiga, Al-Nassr & National Teams", (56, 189, 248)),
        ("YOUTUBE + TELEGRAM", "Voiceover Shorts & 3:4 Pro Stats Cards auto-delivered", (37, 99, 235)),
    ]
    fy = 330
    for idx_f, (f_title, f_desc, col) in enumerate(features):
        d1.rounded_rectangle((IX0, fy, IX1, fy + 220), radius=16, fill=(16, 24, 38, 238), outline=(*col, 140), width=2)
        d1.rounded_rectangle((IX0, fy + 22, IX0 + 8, fy + 198), radius=4, fill=(*col, 255))
        d1.text((IX0 + 36, fy + 38), f_title, font=load_font("black", 36), fill=(*col, 255))
        df, dlines, dstep = _fit_text_block(d1, f_desc, "medium", (30, 27), IX1 - IX0 - 72, 2)
        dy = fy + 98
        for dl in dlines:
            d1.text((IX0 + 36, dy), dl, font=df, fill=(232, 240, 248, 255))
            dy += dstep
        fy += 248

    d1.rectangle((X0, 1410, X1, 1470), fill=(15, 22, 34, 242))
    d1.rectangle((X0, 1410, X0 + 188, 1470), fill=(*accent, 255))
    d1.text((X0 + 22, 1426), "MATCHWIRE", font=load_font("black", 22), fill=(7, 11, 17, 255))
    d1.text((X0 + 210, 1427), "ALL MAJOR LEAGUES & CUPS", font=load_font("condensed", 22), fill=(210, 220, 232, 255))
    crd1_p = Path("matchwire_promo_hud_1_card.png")
    crd1.save(crd1_p)
    huds.append({"kind": "match_panel", "frame": frm1_p, "card": crd1_p})

    # --- BEAT 2: RATINGS + END-OF-DAY FULL TABLES ---
    frm2 = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
    _draw_masthead(ImageDraw.Draw(frm2), "PRO STATS & TABLES", accent)
    frm2_p = Path("matchwire_promo_hud_2_frame.png")
    frm2.save(frm2_p)

    crd2 = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
    d2 = ImageDraw.Draw(crd2)
    d2.rounded_rectangle((X0, 214, X1, 740), radius=20, fill=(10, 15, 24, 242), outline=(59, 130, 246, 165), width=2)
    d2.rectangle((X0, 214, X1, 220), fill=(37, 99, 235, 255))
    _draw_tracked_text(d2, (IX0, 256), "MATCH RATINGS & TABLE IMPACT", load_font("condensed", 24), (96, 165, 250, 255), tracking=2)
    d2.text((IX0, 314), "9.4  Man of the Match", font=load_font("black", 46), fill=(248, 250, 252, 255))
    d2.text((IX0, 392), "Underrated Stars • Top 4 Player Ratings", font=load_font("semibold", 29), fill=(182, 198, 216, 255))
    d2.text((IX0, 456), "Live Rank Movement After Every Final Whistle", font=load_font("medium", 27), fill=(16, 185, 129, 255))
    d2.rounded_rectangle((IX0, 540, IX1, 680), radius=14, fill=(17, 24, 36, 235), outline=(255, 255, 255, 28), width=1)
    d2.text((IX0 + 28, 574), "11  Spurs   +1", font=load_font("black", 34), fill=(16, 185, 129, 255))
    d2.text((IX0 + 460, 574), "12  Bournemouth   -1", font=load_font("black", 34), fill=(239, 68, 68, 255))

    d2.rounded_rectangle((X0, 770, X1, 1370), radius=20, fill=(10, 15, 24, 242), outline=(16, 185, 129, 165), width=2)
    d2.rectangle((X0, 770, X1, 776), fill=(*accent, 255))
    _draw_tracked_text(d2, (IX0, 812), "END-OF-DAY LEAGUE TABLES", load_font("condensed", 24), (*accent, 255), tracking=2)
    d2.text((IX0, 870), "Full 20-Team Points Tables", font=load_font("black", 46), fill=(248, 250, 252, 255))
    d2.text((IX0, 950), "Auto-posted when every fixture on a matchday completes.", font=load_font("medium", 29), fill=(195, 210, 226, 255))
    d2.rounded_rectangle((IX0, 1050, IX1, 1295), radius=14, fill=(16, 24, 38, 235), outline=(255, 255, 255, 28), width=1)
    d2.text((IX0 + 30, 1084), "3:4 Telegram Cards  +  9:16 Shorts", font=load_font("black", 34), fill=(250, 204, 21, 255))
    d2.text((IX0 + 30, 1160), "Available across major football regions worldwide", font=load_font("semibold", 27), fill=(215, 226, 238, 255))

    d2.rectangle((X0, 1410, X1, 1470), fill=(15, 22, 34, 242))
    d2.rectangle((X0, 1410, X0 + 188, 1470), fill=(*accent, 255))
    d2.text((X0 + 22, 1426), "MATCHWIRE", font=load_font("black", 22), fill=(7, 11, 17, 255))
    d2.text((X0 + 210, 1427), "PLAYER RATINGS  |  STANDINGS", font=load_font("condensed", 22), fill=(210, 220, 232, 255))
    crd2_p = Path("matchwire_promo_hud_2_card.png")
    crd2.save(crd2_p)
    huds.append({"kind": "match_panel", "frame": frm2_p, "card": crd2_p})

    # --- BEAT 3: SUBSCRIBE + JOIN @matchwirenews ---
    hud3 = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
    d3 = ImageDraw.Draw(hud3)
    d3.rectangle((0, 0, WIDTH, 5), fill=(255, 255, 255, 38))
    if LOGO_PATH.exists():
        lg3 = Image.open(LOGO_PATH).convert("RGBA").resize((480, 480), Image.Resampling.LANCZOS)
        halo3 = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
        ImageDraw.Draw(halo3).ellipse((CX - 250, 200, CX + 250, 700), fill=(*accent, 58))
        halo3 = halo3.filter(ImageFilter.GaussianBlur(60))
        hud3 = Image.alpha_composite(hud3, halo3)
        hud3.alpha_composite(lg3, (CX - 240, 210))
        d3 = ImageDraw.Draw(hud3)
        outro_top = 755
    else:
        outro_top = 735

    d3.rounded_rectangle((76, outro_top, 1004, outro_top + 510), radius=16, fill=(10, 15, 24, 235), outline=(*accent, 140), width=2)
    d3.rectangle((76, outro_top, 1004, outro_top + 5), fill=(*accent, 255))
    pk_txt = "SUBSCRIBE TO MATCHWIRE"
    pk_f = load_font("condensed", 25)
    pkw = sum((d3.textbbox((0, 0), c, font=pk_f)[2] - d3.textbbox((0, 0), c, font=pk_f)[0]) + 3 for c in pk_txt) - 3
    _draw_tracked_text(d3, (CX - pkw // 2, outro_top + 48), pk_txt, pk_f, (*accent, 255), tracking=3)
    qf, qlines, qstep = _fit_text_block(d3, "Never Miss A Football Moment Again!", "black", (44, 38, 32), 780, 2)
    qy = outro_top + 112
    for ql in qlines:
        qb = d3.textbbox((0, 0), ql, font=qf)
        d3.text((CX - (qb[2] - qb[0]) // 2, qy), ql, font=qf, fill=(248, 250, 252, 255))
        qy += qstep
    d3.line((136, outro_top + 246, 944, outro_top + 246), fill=(255, 255, 255, 32), width=1)
    cf = load_font("bold", 34)
    c1 = "YouTube: @matchwirenews-m1z"
    c1b = d3.textbbox((0, 0), c1, font=cf)
    d3.text((CX - (c1b[2] - c1b[0]) // 2, outro_top + 286), c1, font=cf, fill=(246, 248, 251, 255))
    c2 = "Telegram: @matchwirenews"
    c2b = d3.textbbox((0, 0), c2, font=load_font("bold", 32))
    d3.text((CX - (c2b[2] - c2b[0]) // 2, outro_top + 356), c2, font=load_font("bold", 32), fill=(*accent, 255))

    hud3_p = Path("matchwire_promo_hud_3_outro.png")
    hud3.save(hud3_p)
    huds.append({"kind": "outro", "outro": hud3_p})

    return visuals, huds, accent


def build_all_promos(upload_en: bool = False, skip_existing: bool = False, en_only: bool = False) -> dict:
    PROMO_DIR.mkdir(parents=True, exist_ok=True)
    visuals, huds, accent = _build_promo_visuals_and_huds()

    summary: dict[str, str] = {}
    for code, cfg in LANG_CONFIGS.items():
        if en_only and code != "en":
            continue
        out_mp4 = PROMO_DIR / f"matchwire_promo_{code}.mp4"
        out_m4a = PROMO_DIR / f"matchwire_promo_audio_{code}.m4a"
        if skip_existing and code != "en" and out_mp4.exists() and out_m4a.exists():
            summary[code] = f"cached -> {out_mp4.name} + {out_m4a.name}"
            continue
        print(f"🌐 Building Matchwire Promo [{code}] ({cfg['label']})...")
        vo = _generate_promo_voiceover(cfg["beats"], cfg["voice"], code)
        dur = create_video(visuals, huds, accent, vo)
        src_mp4 = BASE_DIR / "matchwire_news_short.mp4"
        shutil.copy2(src_mp4, out_mp4)
        subprocess.run(
            ["ffmpeg", "-y", "-v", "error", "-i", str(out_mp4), "-vn", "-c:a", "aac", "-b:a", "192k", str(out_m4a)],
            check=True,
        )
        summary[code] = f"{dur:.1f}s -> {out_mp4.name} + {out_m4a.name}"
        print(f"   ✅ Ready: {summary[code]}")

    if upload_en:
        en_mp4 = PROMO_DIR / "matchwire_promo_en.mp4"
        shutil.copy2(en_mp4, BASE_DIR / "matchwire_news_short.mp4")
        (BASE_DIR / "matchwire_latest.json").write_text(json.dumps({
            "title": "Matchwire Official Channel | Breaking Football News in Seconds, Live Goals & Full Tables",
            "source": "Matchwire",
            "link": "https://www.youtube.com/@matchwirenews-m1z",
            "summary": (
                "Latest verified football news, Fabrizio-style transfer exclusives, live goal alerts, "
                "half-time & full-time stats, player ratings, and full league tables in seconds."
            ),
            "bullets": [
                "Breaking transfers & official updates in seconds",
                "Live Goals, Half-Time & Full-Time Match Ratings + Table Impact",
                "Join @matchwirenews on Telegram & subscribe on YouTube",
            ],
            "badge": "MATCHWIRE OFFICIAL",
            "hashtags": ["#Matchwire", "#FootballNews", "#Football", "#Soccer", "#Shorts"],
            "tags": ["Matchwire", "football news", "transfer news", "football shorts", "live scores", "player ratings"],
        }, indent=2))

        from matchwire_auto_youtube import (
            _get_telegram_bot_token,
            fetch_bot_subscribers,
            send_telegram_photo,
            upload_to_youtube,
        )

        story = {
            "title": "Matchwire | Latest Football News in Seconds — Goals, Ratings & Tables #Shorts",
            "source": "Matchwire",
            "link": "https://t.me/matchwirenews",
        }
        video_id = upload_to_youtube(story)
        yt_url = f"https://www.youtube.com/shorts/{video_id}"
        summary["youtube_en_url"] = yt_url
        print(f"🚀 Flagship English Promo uploaded: {yt_url}")

        # Share promo link cleanly on Telegram if token configured
        bot_token = _get_telegram_bot_token()
        if bot_token and LOGO_PATH.exists():
            cap = (
                "📣 <b>MATCHWIRE OFFICIAL PROMO</b>\n\n"
                "⚡ Latest football news, confirmed transfers, live goal alerts, half-time & full-time stats, "
                "player ratings & full league tables — <b>delivered in seconds!</b>\n\n"
                f"🎬 <a href=\"{yt_url}\">Watch Promo Short on YouTube</a>\n"
                "📲 @matchwirenews"
            )
            send_telegram_photo(LOGO_PATH, cap, bot_token, "@matchwirenews")
            for sub_id in fetch_bot_subscribers():
                send_telegram_photo(LOGO_PATH, cap, bot_token, str(sub_id))

    return summary


if __name__ == "__main__":
    upload_flag = "--upload" in sys.argv
    skip_flag = "--skip-existing" in sys.argv
    en_only_flag = "--en-only" in sys.argv
    res = build_all_promos(upload_en=upload_flag, skip_existing=skip_flag, en_only=en_only_flag)
    print(json.dumps(res, indent=2))
