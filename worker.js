const SOURCES = [
  {
    name: "BBC Sport",
    url: "https://feeds.bbci.co.uk/sport/football/rss.xml",
  },
  {
    name: "ESPN",
    url: "https://www.espn.in/espn/rss/soccer/news",
  },
  {
    name: "ESPN Global",
    url: "https://www.espn.com/espn/rss/soccer/news",
  },
  {
    name: "Sky Sports Football",
    url: "https://www.skysports.com/rss/12040",
  },
  {
    name: "The Guardian",
    url: "https://www.theguardian.com/football/rss",
  },
  {
    name: "TEAMtalk",
    url: "https://www.teamtalk.com/feed",
  },
  {
    name: "GiveMeSport Football",
    url: "https://www.givemesport.com/feed/football/",
  },
  {
    name: "Evening Standard Football",
    url: "https://www.standard.co.uk/sport/football/rss",
  },
  {
    name: "CaughtOffside",
    url: "https://www.caughtoffside.com/feed/",
  },
  {
    name: "Metro Football",
    url: "https://metro.co.uk/sport/football/feed/",
  },
  {
    name: "Football Italia",
    url: "https://football-italia.net/feed/",
  },
  {
    name: "Football Espana",
    url: "https://www.football-espana.net/feed",
  },
  {
    name: "Bulinews",
    url: "https://bulinews.com/rss.xml",
  },
  {
    name: "TalkSport Football",
    url: "https://talksport.com/football/feed/",
  },
  {
    name: "Football365",
    url: "https://www.football365.com/feed",
  },
  {
    name: "SoccerNews",
    url: "https://www.soccernews.com/feed",
  },
];

const MAX_ARTICLES_PER_SOURCE = 20;
const MAX_SEND_PER_RUN = 12;

const CHANNEL_USERNAME = "@matchwirenews";
const CHANNEL_URL = "https://t.me/matchwirenews";

const RUMOUR_WORDS = [
  "rumour",
  "rumor",
  "reportedly",
  "reports suggest",
  "reports claim",
  "could join",
  "could leave",
  "could move",
  "may join",
  "may leave",
  "might join",
  "might leave",
  "interested in",
  "interest in",
  "linked with",
  "linked to",
  "eyeing",
  "considering",
  "targeting",
];

const LOW_VALUE_WORDS = [
  "prediction",
  "predictions",
  "opinion",
  "editorial",
  "quiz",
  "puzzle",
  "team of the week",
  "player of the week",
  "power ranking",
  "power rankings",
  "rankings",
  "all the goals",
  "five things",
  "things to know",
  "key questions",
  "questions answered",
  "everything you need to know",
  "all you need to know",
  "how to follow",
  "how to watch",
  "where to watch",
  "tv channel",
  "kick-off time",
  "kickoff time",
  "transfer needs for all",
  "all 20 premier league",
  "premier league rules",
  "how does it work",
  "women's super league",
  "women's world cup",
  "wsl",
  "nwsl",
  "lionesses",
  "fantasy premier league",
  "fpl",
  "betting",
  "odds boost",
  "sponsors",
  "gambling",
  "podcast",
  "paper talk",
  "market bubble",
  "still the best around",
  "running stats",
];

// Core Raf-Talks-tier clubs, superstars, legends, managers & pinnacle tournaments
const RAF_TALKS_ENTITIES = [
  "champions league",
  "europa league",
  "world cup",
  "ballon d'or",
  "ballon dor",
  "copa america",
  "world cup qualifiers",
  "international friendly",
  "asian cup",
  "gold cup",
  "afcon",
  "nations league",
  "uefa euro",
  "euro 202",
  "real madrid",
  "barcelona",
  "barca",
  "manchester united",
  "man utd",
  "man united",
  "manchester city",
  "man city",
  "liverpool",
  "arsenal",
  "chelsea",
  "tottenham",
  "spurs",
  "bayern",
  "bayern munich",
  "psg",
  "paris saint-germain",
  "atletico madrid",
  "juventus",
  "inter milan",
  "ac milan",
  "napoli",
  "borussia dortmund",
  "dortmund",
  "bayer leverkusen",
  "leverkusen",
  "rb leipzig",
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
  "al nassr",
  "al-nassr",
  "al hilal",
  "al-hilal",
  "al ittihad",
  "al-ittihad",
  "al ahli",
  "al-ahli",
  "saudi pro league",
  "afc champions",
  "inter miami",
  "copa libertadores",
  "premier league",
  "la liga",
  "serie a",
  "bundesliga",
  "ligue 1",
  "mls",
  "fabrizio romano",
  "here we go",
  "argentina",
  "brazil",
  "portugal",
  "england",
  "france",
  "spain",
  "germany",
  "italy",
  "messi",
  "ronaldo",
  "cristiano",
  "neymar",
  "mbappe",
  "haaland",
  "vinicius",
  "vini jr",
  "bellingham",
  "yamal",
  "lamine yamal",
  "raphinha",
  "lewandowski",
  "pedri",
  "gavi",
  "rodri",
  "palmer",
  "salah",
  "saka",
  "foden",
  "kane",
  "musiala",
  "wirtz",
  "alexander-arnold",
  "trent",
  "odegaard",
  "rice",
  "isak",
  "gyokeres",
  "rashford",
  "fernandes",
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
  "van dijk",
  "alisson",
  "donnarumma",
  "courtois",
  "ter stegen",
  "modric",
  "kroos",
  "dembele",
  "guardiola",
  "arteta",
  "slot",
  "flick",
  "ancelotti",
  "xabi alonso",
  "amorim",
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
  "konate",
  "alvarez",
  "havertz",
  "garnacho",
  "joao pedro",
  "frank",
  "thomas frank",
  "kone",
  "guehi",
  "mainoo",
  "hojlund",
  "zirkzee",
  "enzo",
  "caicedo",
  "jackson",
  "gordon",
  "eze",
  "olise",
  "gakpo",
  "mac allister",
  "szoboszlai",
  "jota",
  "nunez",
  "diaz",
  "sesko",
  "xavi simons",
  "leao",
  "guler",
  "howe",
  "iraola",
  "glasner",
  "postecoglou",
  "rooney",
];

const NON_FOOTBALL_SPORTS = [
  "cricket",
  "wicket",
  "wickets",
  "innings",
  "test match",
  "test series",
  "odi",
  "t20",
  "ashes",
  "batting",
  "bowling",
  "bowler",
  "batter",
  "rugby",
  "six nations",
  "tennis",
  "wimbledon",
  "grand slam",
  "atp",
  "wta",
  "formula 1",
  "f1",
  "grand prix",
  "verstappen",
  "nba",
  "nfl",
  "super bowl",
  "nhl",
  "golf",
  "snooker",
  "darts",
  "ufc",
  "mma",
  "boxing match",
  "boxing bout",
  "heavyweight",
];

const TRANSFER_OR_BREAKING_SIGNALS = [
  "here we go",
  "fabrizio romano",
  "deal agreed",
  "done deal",
  "personal terms",
  "medical",
  "release clause",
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
  "transfer",
  "contract",
  "extension",
  "sacked",
  "appointed",
  "injured",
  "injury",
  "ruled out",
  "suspended",
  "ban",
  "beats",
  "defeats",
  "wins",
  "hat-trick",
  "title",
  "trophy",
  "qualified",
];

function escapeRegExp(str) {
  return str.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
}

function hasPhrase(text, phrase) {
  const re = new RegExp(`(?<![a-z0-9])${escapeRegExp(phrase)}(?![a-z0-9])`, "i");
  return re.test(text);
}

function normalize(text) {
  return text
    .toLowerCase()
    .replace(/&amp;/g, "&")
    .replace(/\s+/g, " ")
    .trim();
}

function decodeHtml(text) {
  let s = String(text || "").replace(/<!\[CDATA\[([\s\S]*?)\]\]>/gi, "$1");
  // Unescape double/single encoded HTML entities first so embedded <p>, <a>, <br> get stripped cleanly
  for (let pass = 0; pass < 2; pass++) {
    s = s
      .replace(/&amp;/gi, "&")
      .replace(/&quot;/gi, '"')
      .replace(/&#39;|&apos;/gi, "'")
      .replace(/&lt;/gi, "<")
      .replace(/&gt;/gi, ">")
      .replace(/&nbsp;/gi, " ")
      .replace(/&#(\d+);/g, (_, n) => String.fromCharCode(Number(n)))
      .replace(/&#x([0-9a-f]+);/gi, (_, h) => String.fromCharCode(parseInt(h, 16)));
  }
  return s
    .replace(/<(?:br|\/p|\/div|\/li)\b[^>]*>/gi, " ")
    .replace(/<[^>]+>/g, " ")
    .replace(/\s+/g, " ")
    .trim();
}

function extractTag(block, tag) {
  const regex = new RegExp(
    `<${tag}(?:\\s[^>]*)?>([\\s\\S]*?)<\\/${tag}>`,
    "i"
  );

  const match = block.match(regex);
  return match ? decodeHtml(match[1]).trim() : "";
}

function isRumour(title) {
  const text = normalize(title);
  if (/(?:here we go|deal agreed|done deal|confirmed|official|signed|medical)/i.test(text)) {
    return false;
  }
  return RUMOUR_WORDS.some((word) => text.includes(word));
}

function isGoodNews(title, link = "", summary = "") {
  const text = normalize(title);
  const fullText = normalize(`${title} ${summary}`);
  const urlLow = String(link || "").toLowerCase();

  if (!text) return false;

  // Reject live-blog / minute-by-minute ticker spam & non-football sport paths
  if (
    /^live\b|\blive\s*:|\bteam news live\b|\bas it happened\b|\blive updates?\b/.test(text) ||
    /(?:–|-|\|)\s*live!?$/.test(text) ||
    /\blive!$/.test(text) ||
    /\/football\/live\/|\/live-blog\b|\/liveblog\b|\/womens\b|\/women-|\/cricket\/|\/rugby|\/tennis\/|\/golf\/|\/boxing\/|\/f1\/|\/formula1\/|\/nba\/|\/nfl\/|\/snooker\/|\/darts\//.test(urlLow)
  ) {
    return false;
  }

  // Reject cricket / rugby / tennis / racing / non-football articles
  if (NON_FOOTBALL_SPORTS.some((w) => hasPhrase(fullText, w))) {
    return false;
  }
  if (/\bboxing\b(?!\s+day\b)/i.test(fullText)) {
    return false;
  }
  if (/\bsa\b/i.test(title) && /\b(?:england|australia|india|grandstand|edge over|series|overs|test)\b/.test(fullText)) {
    return false;
  }

  // Reject lower-tier / youth / women's / TV-guide / betting / quiz fluff
  if (LOW_VALUE_WORDS.some((word) => hasPhrase(fullText, word))) {
    return false;
  }
  if (/\b(?:u17|u18|u19|u20|u21|u23|women's|indian football|indian super league|aiff|isl)\b/.test(fullText)) {
    return false;
  }
  if (/history\?$/.test(text)) {
    return false;
  }

  // Allow any genuine major club, star, league, or Fabrizio-Romano-style transfer/breaking football story
  if (RAF_TALKS_ENTITIES.some((entity) => hasPhrase(fullText, entity))) {
    return true;
  }
  return TRANSFER_OR_BREAKING_SIGNALS.some((sig) => hasPhrase(text, sig));
}

function hashString(text) {
  let hash = 2166136261;

  for (let i = 0; i < text.length; i++) {
    hash ^= text.charCodeAt(i);
    hash = Math.imul(hash, 16777619);
  }

  return ("00000000" + (hash >>> 0).toString(16)).slice(-8);
}

function isGoodArticleImageUrl(url) {
  if (!url || typeof url !== "string") return false;
  const low = url.toLowerCase().trim();
  if (!/^https?:\/\//.test(low)) return false;
  if (
    /(logo|icon|avatar|sprite|favicon|placeholder|default-image|default-hero|featuredhero-image-template|featured_hero-image-template|image-template|hero-template|cos-featured|podcast|newsletter|overlay|\.svg|\.gif|width=140|width=240|width=300|width=320|\/75x75\/|\/190x|\/245x|\/240\/|\/320\/)/.test(
      low
    )
  ) {
    return false;
  }
  const wpDim = low.match(/-(\d{2,4})x(\d{2,4})(?:-[a-z0-9]+)?\.(?:jpg|jpeg|png|webp)(?:\?|$)/i);
  if (wpDim) {
    const w = Number(wpDim[1]);
    const h = Number(wpDim[2]);
    if (Math.max(w, h) < 580 || Math.min(w, h) < 320) return false;
  }
  return true;
}

function extractImage(item) {
  let found = null;
  // RSS media:content
  const mediaContent =
    item.match(/<media:content[^>]+url=["']([^"']+)["']/i);

  if (mediaContent) {
    found = mediaContent[1];
  }

  // RSS media:thumbnail
  if (!found) {
    const mediaThumbnail =
      item.match(/<media:thumbnail[^>]+url=["']([^"']+)["']/i);
    if (mediaThumbnail) {
      found = mediaThumbnail[1];
    }
  }

  // RSS enclosure image
  if (!found) {
    const enclosure =
      item.match(
        /<enclosure[^>]+url=["']([^"']+)["'][^>]+type=["']image\/[^"']+["']/i
      );
    if (enclosure) {
      found = enclosure[1];
    }
  }

  // Some feeds put the image URL inside the description/content
  if (!found) {
    const imageInContent =
      item.match(
        /<img[^>]+src=["']([^"']+)["']/i
      );
    if (imageInContent) {
      found = imageInContent[1];
    }
  }

  if (!found) return null;
  const cleaned = found
    .replace(/&amp;/g, "&")
    .replace(/\/ace\/standard\/\d+\//i, "/ace/standard/1024/")
    .trim();
  return isGoodArticleImageUrl(cleaned) ? cleaned : null;
}

async function fetchFeed(source) {
  try {
    const ctrl = new AbortController();
    const timer = setTimeout(() => ctrl.abort(), 6500);
    const response = await fetch(source.url, {
      signal: ctrl.signal,
      cf: { cacheTtl: 0, cacheEverything: false },
      headers: {
        "User-Agent": "Mozilla/5.0 (compatible; Matchwire/1.0; +https://matchwire.darkjackerdj.workers.dev)",
        "Cache-Control": "no-cache",
      },
    });
    clearTimeout(timer);

    if (!response.ok) {
      console.log(`${source.name}: HTTP ${response.status}`);
      return [];
    }

    const xml = await response.text();

    const items = xml.match(/<item[\s\S]*?<\/item>/gi) || [];

    const articles = [];

    for (const item of items.slice(0, MAX_ARTICLES_PER_SOURCE)) {
      const title = extractTag(item, "title");
      const link = extractTag(item, "link");
      const rawSummary =
        extractTag(item, "content:encoded") ||
        extractTag(item, "description") ||
        extractTag(item, "summary") ||
        "";
      const summary = rawSummary.replace(/\s+/g, " ").trim().slice(0, 600);
      const published =
        extractTag(item, "pubDate") ||
        extractTag(item, "published") ||
        extractTag(item, "updated");

      if (!title || !link) {
        continue;
      }

      if (!isGoodNews(title, link, summary)) {
        continue;
      }

      if (published) {
        const pubTs = Date.parse(published);
        if (Number.isFinite(pubTs) && Date.now() - pubTs > 14 * 60 * 60 * 1000) {
          continue;
        }
      }

      articles.push({
        title,
        link,
        summary,
        published,
        source: source.name,
        rumour: isRumour(title),
        image: extractImage(item),
      });
    }

    return articles;
  } catch (error) {
    console.log(`${source.name}: ${error}`);
    return [];
  }
}

async function collectNews() {
  const batches = await Promise.all(
    SOURCES.map(async (source) => {
      const articles = await fetchFeed(source);
      console.log(`${source.name}: ${articles.length} usable articles`);
      return articles;
    })
  );
  return batches.flat();
}

const SOURCE_PRIORITY = {
  "BBC Sport": 10,
  "Sky Sports Football": 9,
  "ESPN": 9,
  "ESPN Global": 9,
  "The Guardian": 8,
  "Evening Standard Football": 8,
  "Football Italia": 8,
  "Football Espana": 8,
  "TEAMtalk": 7,
  "GiveMeSport Football": 7,
  "CaughtOffside": 7,
  "Metro Football": 7,
  "Bulinews": 7,
  "TalkSport Football": 6,
  "Football365": 6,
  "SoccerNews": 5,
};

const JS_ENTITY_ALIASES = {
  "man utd": "manchester united",
  "man united": "manchester united",
  "red devils": "manchester united",
  "man city": "manchester city",
  spurs: "tottenham",
  barca: "barcelona",
  "bayern munich": "bayern",
  "paris saint-germain": "psg",
  gunners: "arsenal",
  "vini jr": "vinicius",
  "cristiano ronaldo": "ronaldo",
  cristiano: "ronaldo",
  "lamine yamal": "yamal",
  "xabi alonso": "alonso",
  "thomas frank": "frank",
  "al-nassr": "al nassr",
  "al-hilal": "al hilal",
};

const JS_DUP_STOP = new Set([
  "the", "and", "for", "with", "from", "that", "this", "after", "over", "into",
  "amid", "says", "said", "will", "have", "has", "had", "are", "was", "were",
  "star", "stars", "move", "deal", "latest", "report", "reports", "exclusive",
  "reveals", "revealed", "wants", "want", "open", "preparing", "target", "targets",
  "interest", "future", "giant", "giants", "club", "clubs", "boss", "coach",
  "manager", "player", "striker", "winger", "defender", "transfer", "official",
  "january", "summer", "known", "makes", "make", "ready", "football", "soccer", "news",
]);

function extractJsEventSig(article) {
  const title = String(article.title || "");
  const combined = normalize(`${title} ${String(article.summary || "").slice(0, 160)}`);
  const entities = new Set();
  for (const rawEnt of RAF_TALKS_ENTITIES) {
    if (rawEnt === "fabrizio romano" || rawEnt === "here we go") continue;
    if (hasPhrase(combined, rawEnt)) {
      entities.add(JS_ENTITY_ALIASES[rawEnt] || rawEnt);
    }
  }
  for (const [alias, canon] of Object.entries(JS_ENTITY_ALIASES)) {
    if (hasPhrase(combined, alias)) {
      entities.add(canon);
    }
  }
  const tokens = Array.from(
    new Set(
      normalize(title)
        .replace(/[^a-z0-9 ]/g, " ")
        .split(/\s+/)
        .filter((w) => w.length > 2 && !JS_DUP_STOP.has(w))
        .map((w) => JS_ENTITY_ALIASES[w] || w)
    )
  );
  const topics = [];
  if (/\b(?:transfer|move|sign|signing|signed|bid|offer|target|interest|loan|release clause|exit|leave)\b/.test(combined)) topics.push("transfer");
  if (/\b(?:var|handball|penalty|referee|offside|red card|disallowed|cameras)\b/.test(combined)) topics.push("var");
  if (/\b(?:injury|injured|ruled out|surgery|hamstring|acl|fitness)\b/.test(combined)) topics.push("injury");
  if (/\b(?:sack|sacked|dismissed|resign|step down|steps down|appointed)\b/.test(combined)) topics.push("manager");
  return {
    title,
    norm: normalize(title).replace(/[^a-z0-9 ]/g, " ").replace(/\s+/g, " ").trim(),
    entities: Array.from(entities),
    tokens,
    topics,
    ts: Date.now(),
  };
}

function isJsSameEvent(sigA, sigB) {
  if (!sigA.norm || !sigB.norm) return false;
  if (sigA.norm === sigB.norm) return true;

  const entA = new Set(sigA.entities || []);
  const entB = new Set(sigB.entities || []);
  let sharedEnt = 0;
  for (const e of entA) if (entB.has(e)) sharedEnt++;
  if (sharedEnt >= 2) return true;

  const topA = new Set(sigA.topics || []);
  const topB = new Set(sigB.topics || []);
  let sharedTop = false;
  for (const t of topA) if (topB.has(t)) { sharedTop = true; break; }

  const tokA = new Set(sigA.tokens || []);
  const tokB = new Set(sigB.tokens || []);
  let overlap = 0;
  for (const t of tokA) if (tokB.has(t)) overlap++;

  if (sharedEnt >= 1 && ((sharedTop && overlap >= 2) || overlap >= 3 || (topA.has("var") && topB.has("var")) || (topA.has("injury") && topB.has("injury")))) {
    return true;
  }

  const union = tokA.size + tokB.size - overlap;
  const jaccard = union > 0 ? overlap / union : 0;
  return jaccard >= 0.40 || (overlap >= 3 && jaccard >= 0.25);
}

function deduplicateArticles(articles) {
  const ordered = [...articles].sort((a, b) => {
    const pDiff = (SOURCE_PRIORITY[b.source] || 0) - (SOURCE_PRIORITY[a.source] || 0);
    if (pDiff !== 0) return pDiff;
    const tA = a.published ? Date.parse(a.published) || 0 : 0;
    const tB = b.published ? Date.parse(b.published) || 0 : 0;
    return tB - tA;
  });

  const unique = [];
  const sigs = [];

  for (const article of ordered) {
    const sig = extractJsEventSig(article);
    if (!sig.norm) continue;
    if (sigs.some((prev) => isJsSameEvent(sig, prev))) {
      continue;
    }
    sigs.push(sig);
    unique.push({ ...article, _eventSig: sig });
  }

  return unique;
}

async function telegram(env, method, body) {
  const response = await fetch(
    `https://api.telegram.org/bot${env.BOT_TOKEN}/${method}`,
    {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
      },
      body: JSON.stringify(body),
    }
  );

  return response.json();
}

function escapeHtml(text) {
  return String(text || "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function classifyArticleHeader(article) {
  const txt = `${article.title || ""} ${article.summary || ""}`.toLowerCase();
  if (article.rumour) return "🗣️ MATCHWIRE  •  TRANSFER RUMOUR";
  if (/\b(transfer|sign|signing|deal|bid|fee|contract|loan|release clause|agreed)\b/.test(txt)) {
    return "🚨 MATCHWIRE  •  TRANSFER NEWS";
  }
  if (/\b(injury|injured|ruled out|surgery|fitness|return|miss)\b/.test(txt)) {
    return "🏥 MATCHWIRE  •  INJURY & SQUAD";
  }
  if (/\b(sack|sacked|manager|boss|coach|appointed|resign)\b/.test(txt)) {
    return "📋 MATCHWIRE  •  MANAGER NEWS";
  }
  if (/\b(vs|beat|wins|win|draw|defeat|goals?|hat-trick|champions league|premier league|la liga)\b/.test(txt)) {
    return "⚽ MATCHWIRE  •  MATCH REPORT";
  }
  return "🔥 MATCHWIRE  •  FOOTBALL NEWS";
}

const STORY_BOILERPLATE = [
  "cookie",
  "privacy policy",
  "sign up",
  "newsletter",
  "subscribe",
  "follow us",
  "advertisement",
  "all rights reserved",
  "getty images",
  "photograph:",
  "related:",
  "watch:",
  "listen to",
  "live scores",
  "live updates",
  "read more",
  "javascript",
  "bbc sport app",
  "sky sports app",
  "download the",
  "terms of use",
  "document.getelementby",
  "setattribute",
  "comment *",
  "your email address will not",
  "save my name",
  "required fields are marked",
  "leave a reply",
];

function isCleanStorySentence(text, title) {
  const s = String(text || "").replace(/\s+/g, " ").trim();
  if (s.length < 40 || s.length > 420) return false;
  const low = s.toLowerCase();
  if (STORY_BOILERPLATE.some((p) => low.includes(p))) return false;
  if (low.includes("http://") || low.includes("https://")) return false;
  if (/[{};]|\bdocument\.|=>/.test(s)) return false;
  if (title && low === String(title).trim().toLowerCase()) return false;
  if (!/[a-zA-Z]{4,}/.test(s)) return false;
  return true;
}

function splitCleanSentences(text, title) {
  const cleaned = String(text || "")
    .replace(/https?:\/\/\S+/gi, "")
    .replace(/\s+/g, " ")
    .trim();
  if (!cleaned) return [];
  const parts = cleaned.split(/(?<=[.!?])\s+/);
  const out = [];
  for (const part of parts) {
    const p = part.trim();
    if (isCleanStorySentence(p, title)) {
      out.push(p);
    }
  }
  return out;
}

function clipText(text, maxLen) {
  const s = String(text || "").trim();
  if (s.length <= maxLen) return s;
  return s.slice(0, maxLen - 3).replace(/\s+\S*$/, "") + "...";
}

async function fetchArticleStoryDetails(article) {
  if (article._storyDetails) return article._storyDetails;

  const fallbackSentences = splitCleanSentences(article.summary, article.title);
  const result = {
    lead: fallbackSentences[0] || "",
    bullets: fallbackSentences.slice(1, 3),
    ogImage: null,
  };

  if (!article.link) {
    article._storyDetails = result;
    return result;
  }

  try {
    const ctrl = new AbortController();
    const timer = setTimeout(() => ctrl.abort(), 7500);
    const resp = await fetch(article.link, {
      signal: ctrl.signal,
      headers: {
        "User-Agent":
          "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
        Accept: "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
      },
    });
    clearTimeout(timer);

    if (!resp.ok) {
      article._storyDetails = result;
      return result;
    }

    const htmlText = await resp.text();
    const safeHtml = htmlText
      .replace(/<script\b[^>]*>[\s\S]*?<\/script>/gi, " ")
      .replace(/<style\b[^>]*>[\s\S]*?<\/style>/gi, " ")
      .replace(/<form\b[^>]*>[\s\S]*?<\/form>/gi, " ");
    const collected = [];
    const seenLow = new Set();

    const pushCandidate = (raw) => {
      const txt = decodeHtml(raw);
      for (const sent of splitCleanSentences(txt, article.title)) {
        const key = sent.toLowerCase().slice(0, 64);
        if (!seenLow.has(key)) {
          seenLow.add(key);
          collected.push(sent);
        }
      }
    };

    // 1. Extract <p> body paragraphs from the article
    const pMatches = safeHtml.match(/<p\b[^>]*>[\s\S]*?<\/p>/gi) || [];
    for (const pTag of pMatches.slice(0, 28)) {
      pushCandidate(pTag);
      if (collected.length >= 6) break;
    }

    // 2. Fallback to meta description / og:description
    if (collected.length < 2) {
      const metaDesc =
        htmlText.match(/<meta[^>]+(?:property=["']og:description["']|name=["']description["'])[^>]+content=["']([^"']+)["']/i) ||
        htmlText.match(/<meta[^>]+content=["']([^"']+)["'][^>]+(?:property=["']og:description["']|name=["']description["'])/i);
      if (metaDesc && metaDesc[1]) {
        pushCandidate(metaDesc[1]);
      }
    }

    // 3. Fallback og:image if RSS lacked a clean image
    if (!article.image) {
      const ogImg =
        htmlText.match(/<meta[^>]+property=["']og:image["'][^>]+content=["']([^"']+)["']/i) ||
        htmlText.match(/<meta[^>]+content=["']([^"']+)["'][^>]+property=["']og:image["']/i);
      if (ogImg && ogImg[1]) {
        const ogUrl = ogImg[1].replace(/&amp;/g, "&").trim();
        if (isGoodArticleImageUrl(ogUrl)) {
          result.ogImage = ogUrl;
        }
      }
    }

    if (collected.length > 0) {
      result.lead = collected[0];
      result.bullets = collected.slice(1, 4);
    }
  } catch (error) {
    console.log(`Article detail fetch skipped (${article.source}): ${error}`);
  }

  article._storyDetails = result;
  return result;
}

async function resolveOnlineNewsPhoto(article) {
  const titleText = String(article.title || "").trim();
  if (!titleText) return null;

  try {
    // Try Bing News RSS matching the headline/player keywords
    const words = titleText
      .replace(/[^a-zA-ZÀ-ÿ0-9\s-]/g, " ")
      .split(/\s+/)
      .filter((w) => w.length >= 3)
      .slice(0, 6);
    if (words.length >= 2) {
      const q = encodeURIComponent(words.join(" "));
      const resp = await fetch(`https://www.bing.com/news/search?q=${q}&format=rss`, {
        headers: {
          "User-Agent":
            "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
        },
      });
      if (resp.ok) {
        const xml = await resp.text();
        const items = xml.match(/<item>[\s\S]*?<\/item>/gi) || [];
        const targetWords = new Set(words.map((w) => w.toLowerCase()));
        for (const block of items.slice(0, 5)) {
          const tm = block.match(/<title>([\s\S]*?)<\/title>/i);
          const im = block.match(/<News:Image>([\s\S]*?)<\/News:Image>/i);
          if (!im || !im[1]) continue;
          const itemTitle = (tm ? tm[1] : "").toLowerCase();
          let overlap = 0;
          for (const tw of targetWords) {
            if (itemTitle.includes(tw)) overlap++;
          }
          if (overlap >= 2) {
            const rawImg = im[1].replace(/&amp;/g, "&").replace(/^http:\/\//i, "https://").trim();
            if (rawImg.startsWith("https://www.bing.com/th")) {
              return `${rawImg}&w=1200`;
            }
          }
        }
      }
    }
  } catch (err) {
    console.log(`Online news photo fallback skipped: ${err}`);
  }
  return null;
}

async function sendArticle(env, chatId, article) {
  const header = classifyArticleHeader(article);
  const details = await fetchArticleStoryDetails(article);
  const safeUrl = escapeHtml(article.link);
  const footer =
    `📺 <a href="https://www.youtube.com/@matchwirenews-m1z">Watch Shorts</a>  •  🔗 <a href="${safeUrl}">Read Full Story →</a>`;

  const leadText = details.lead ? clipText(details.lead, 240) : "";
  const bulletTexts = (details.bullets || [])
    .slice(0, 3)
    .map((b) => clipText(b, 175));

  const buildCaption = (bulletsList) => {
    const parts = [
      `<b>${escapeHtml(header)}</b>`,
      "",
      `📰 <b>${escapeHtml(article.title)}</b>`,
    ];
    if (leadText) {
      parts.push("", escapeHtml(leadText));
    }
    if (bulletsList.length > 0) {
      parts.push("", "<b>📌 Key Details:</b>");
      for (const b of bulletsList) {
        parts.push(`▸ ${escapeHtml(b)}`);
      }
    }
    parts.push("", footer);
    return parts.join("\n");
  };

  // Fit inside Telegram 1024-char sendPhoto caption limit cleanly
  let caption = buildCaption(bulletTexts);
  while (caption.length > 990 && bulletTexts.length > 0) {
    bulletTexts.pop();
    caption = buildCaption(bulletTexts);
  }
  if (caption.length > 1000) {
    caption = buildCaption([]).slice(0, 995) + "...";
  }

  let photoUrl =
    (isGoodArticleImageUrl(article.image) ? article.image : null) ||
    (isGoodArticleImageUrl(details.ogImage) ? details.ogImage : null);

  if (!photoUrl) {
    photoUrl = await resolveOnlineNewsPhoto(article);
  }

  // Use the verified photo when available
  if (photoUrl) {
    try {
      const photoResult = await telegram(env, "sendPhoto", {
        chat_id: chatId,
        photo: photoUrl,
        caption,
        parse_mode: "HTML",
      });

      if (photoResult.ok) {
        return photoResult;
      }

      console.log(
        `Thumbnail failed for ${article.source}: ${photoResult.description}`
      );
    } catch (error) {
      console.log(
        `Thumbnail error for ${article.source}: ${error}`
      );
    }
  }

  // Fallback: send the normal formatted message
  return telegram(env, "sendMessage", {
    chat_id: chatId,
    text: caption,
    parse_mode: "HTML",
    disable_web_page_preview: false,
  });
}



async function sendDiscordArticle(env, article) {
  if (!env.DISCORD_WEBHOOK_URL) {
    console.log("Discord webhook secret is not configured.");
    return false;
  }

  const embed = {
    title: article.title,
    url: article.link,
    description:
      `⚽ **${article.source}**\n\n` +
      "Fresh football news from Matchwire.",
    footer: {
      text: "MATCHWIRE • Football News",
    },
  };

  if (article.image) {
    embed.thumbnail = {
      url: article.image,
    };
  }

  try {
    const response = await fetch(env.DISCORD_WEBHOOK_URL, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
      },
      body: JSON.stringify({
        username: "MATCHWIRE NEWS",
        embeds: [embed],
      }),
    });

    if (!response.ok) {
      const text = await response.text();

      console.log(
        `Discord send failed: HTTP ${response.status} ${text}`
      );

      return false;
    }

    console.log(
      `Discord post sent: ${article.title}`
    );

    return true;
  } catch (error) {
    console.log(
      `Discord error: ${error}`
    );

    return false;
  }
}

let _d1SchemaReady = false;

async function ensureStoreSchema(env) {
  if (_d1SchemaReady || !env.MATCHWIRE_DB) return;
  await env.MATCHWIRE_DB.prepare(
    "CREATE TABLE IF NOT EXISTS kv_store (k TEXT PRIMARY KEY, v TEXT NOT NULL)"
  ).run();
  _d1SchemaReady = true;
}

async function storeGet(env, key) {
  if (env.MATCHWIRE_DB) {
    await ensureStoreSchema(env);
    const row = await env.MATCHWIRE_DB.prepare("SELECT v FROM kv_store WHERE k = ?").bind(key).first();
    return row ? row.v : null;
  }
  if (env.MATCHWIRE_KV) {
    return env.MATCHWIRE_KV.get(key);
  }
  return null;
}

async function storePut(env, key, value) {
  const str = String(value);
  if (env.MATCHWIRE_DB) {
    await ensureStoreSchema(env);
    await env.MATCHWIRE_DB.prepare(
      "INSERT INTO kv_store (k, v) VALUES (?, ?) ON CONFLICT(k) DO UPDATE SET v = excluded.v"
    )
      .bind(key, str)
      .run();
    return;
  }
  if (env.MATCHWIRE_KV) {
    await env.MATCHWIRE_KV.put(key, str);
  }
}

async function getSubscribers(env) {
  const data = await storeGet(env, "subscribers");

  if (!data) {
    return [];
  }

  try {
    return JSON.parse(data);
  } catch {
    return [];
  }
}

async function saveSubscribers(env, subscribers) {
  await storePut(env, "subscribers", JSON.stringify(subscribers));
}

async function getSeenNews(env) {
  const data = await storeGet(env, "seen_news");

  if (!data) {
    return [];
  }

  try {
    return JSON.parse(data);
  } catch {
    return [];
  }
}

async function saveSeenNews(env, seen) {
  const trimmed = seen.slice(-500);
  await storePut(env, "seen_news", JSON.stringify(trimmed));
}


async function getYouTubeQueue(env) {
  const data = await storeGet(env, "youtube_queue");

  if (!data) {
    return [];
  }

  try {
    return JSON.parse(data);
  } catch {
    return [];
  }
}

async function saveYouTubeQueue(env, queue) {
  const trimmed = queue.slice(-500);
  await storePut(env, "youtube_queue", JSON.stringify(trimmed));
}

function isFreshYouTubeArticle(article, resetAfter) {
  if (!article.published) return false;

  const publishedAt = Date.parse(article.published);
  const resetAt = Date.parse(resetAfter);

  if (!Number.isFinite(publishedAt) || !Number.isFinite(resetAt)) {
    return false;
  }

  return publishedAt >= resetAt;
}

async function getYouTubeAckedKeys(env) {
  const data = await storeGet(env, "youtube_acked_keys");
  if (!data) return [];
  try {
    return JSON.parse(data);
  } catch {
    return [];
  }
}

async function saveYouTubeAckedKeys(env, keys) {
  await storePut(env, "youtube_acked_keys", JSON.stringify(keys.slice(-500)));
}

async function triggerGitHubYouTubeWorkflow(env, queueLen, addedCount) {
  if (!env.GITHUB_WORKFLOW_TOKEN || queueLen <= 0) {
    return false;
  }

  const now = Date.now();
  const lastRaw = await storeGet(env, "last_gh_dispatch_at");
  const lastTs = lastRaw ? Number(lastRaw) : 0;
  const minCooldownMs = addedCount > 0 ? 30 * 1000 : 5 * 60 * 1000;

  if (Number.isFinite(lastTs) && now - lastTs < minCooldownMs) {
    return true;
  }

  try {
    const resp = await fetch(
      "https://api.github.com/repos/darkjackerdj-dot/matchwire/actions/workflows/matchwire-youtube.yml/dispatches",
      {
        method: "POST",
        headers: {
          Authorization: `Bearer ${env.GITHUB_WORKFLOW_TOKEN}`,
          Accept: "application/vnd.github+json",
          "User-Agent": "Matchwire-Worker/1.0",
          "Content-Type": "application/json",
        },
        body: JSON.stringify({ ref: "main" }),
      }
    );

    if (resp.ok) {
      await storePut(env, "last_gh_dispatch_at", String(now));
      console.log(`Triggered GitHub Actions workflow (${queueLen} queued, ${addedCount} new).`);
      return true;
    } else {
      const errText = await resp.text();
      console.log(`GitHub dispatch failed: HTTP ${resp.status} ${errText}`);
      return false;
    }
  } catch (error) {
    console.log(`GitHub dispatch error: ${error}`);
    return false;
  }
}

async function getSeenEventSigs(env) {
  const data = await storeGet(env, "seen_event_sigs");
  if (!data) return [];
  try {
    const parsed = JSON.parse(data);
    const cutoff = Date.now() - 48 * 3600 * 1000;
    return Array.isArray(parsed) ? parsed.filter((e) => !e.ts || e.ts >= cutoff) : [];
  } catch {
    return [];
  }
}

async function saveSeenEventSigs(env, sigs) {
  await storePut(env, "seen_event_sigs", JSON.stringify(sigs.slice(-250)));
}

async function addToYouTubeQueue(env, articles) {
  const resetAfter = await storeGet(env, "youtube_queue_reset_after");

  if (!resetAfter) {
    console.log("YouTube queue reset timestamp missing; skipping queue additions.");
    return { queuedKeys: new Set(), skippedKeys: new Set(), dispatched: false };
  }

  const freshArticles = articles.filter((article) =>
    isFreshYouTubeArticle(article, resetAfter)
  );

  const queue = await getYouTubeQueue(env);
  const ackedKeys = new Set(await getYouTubeAckedKeys(env));
  const seenEventSigs = await getSeenEventSigs(env);
  const existing = new Set(queue.map((article) => article.key));
  const queueSigs = queue.map((q) => extractJsEventSig(q));
  const queuedKeys = new Set();
  const skippedKeys = new Set();
  let addedCount = 0;

  for (const article of freshArticles) {
    const sig = article._eventSig || extractJsEventSig(article);
    const isDupEvent =
      queueSigs.some((prev) => isJsSameEvent(sig, prev)) ||
      seenEventSigs.some((prev) => isJsSameEvent(sig, prev));
    if (existing.has(article.key)) {
      queuedKeys.add(article.key);
      continue;
    }
    if (ackedKeys.has(article.key) || isDupEvent) {
      skippedKeys.add(article.key);
      continue;
    }
    queuedKeys.add(article.key);

    queue.push({
      key: article.key,
      title: article.title,
      source: article.source,
      link: article.link,
      summary: article.summary || "",
      published: article.published,
      image: article.image || null,
      queued_at: new Date().toISOString(),
    });

    existing.add(article.key);
    queueSigs.push(sig);
    addedCount++;
  }

  if (addedCount > 0) {
    await saveYouTubeQueue(env, queue);
  }

  console.log(
    `YouTube queue: ${queue.length} stories stored; ${freshArticles.length} passed freshness filter; ${addedCount} added`
  );

  const dispatched = await triggerGitHubYouTubeWorkflow(env, queue.length, addedCount);
  return { queuedKeys, skippedKeys, dispatched };
}

async function processNews(env) {
  console.log("=================================");
  console.log("MATCHWIRE NEWS CHECK");
  console.log("=================================");

  const subscribers = await getSubscribers(env);

  if (subscribers.length === 0) {
    console.log("No active subscribers.");
  }

  const seenNews = await getSeenNews(env);
  const seenSet = new Set(seenNews);
  const seenEventSigs = await getSeenEventSigs(env);
  let seenChanged = false;
  let sigsChanged = false;

  let articles = await collectNews();

  articles = deduplicateArticles(articles);

  console.log(`Unique articles: ${articles.length}`);

  const newArticles = [];

  for (const article of articles) {
    const key = hashString(
      normalize(article.title) + "|" + article.link
    );

    if (seenSet.has(key)) {
      continue;
    }

    const sig = article._eventSig || extractJsEventSig(article);
    if (seenEventSigs.some((prev) => isJsSameEvent(sig, prev))) {
      seenSet.add(key);
      seenChanged = true;
      continue;
    }

    newArticles.push({
      ...article,
      key,
      _eventSig: sig,
    });
  }

  console.log(`New articles: ${newArticles.length}`);

  // Queue ALL Telegram-eligible articles across all sources for YouTube + Status Card delivery
  let queueResult = { queuedKeys: new Set(), skippedKeys: new Set(), dispatched: false };
  try {
    const resetAfter = await storeGet(
      env,
      "youtube_queue_reset_after"
    );

    const youtubeArticles = resetAfter
      ? newArticles
          .filter((article) =>
            isFreshYouTubeArticle(article, resetAfter)
          )
      : [];

    queueResult = await addToYouTubeQueue(env, youtubeArticles);

    console.log(
      `YouTube queue candidates: ${youtubeArticles.length}`
    );
  } catch (error) {
    console.log(`YouTube queue error: ${error}`);
  }

  let fallbackCount = 0;
  for (const article of newArticles) {
    // Already uploaded or cross-source duplicate: mark seen & never post plain text
    if (queueResult.skippedKeys?.has(article.key)) {
      seenSet.add(article.key);
      seenChanged = true;
      continue;
    }

    let channelSent = false;
    const isQueued = queueResult.queuedKeys?.has(article.key);
    const handledByActions = queueResult.dispatched && isQueued;

    if (handledByActions) {
      // GitHub Actions posts the CR7-style 3:4 Matchwire Card + YouTube Short
      channelSent = true;
      console.log(`Queued for Status Card + YouTube: ${article.title}`);
    } else if (!queueResult.dispatched && isQueued && fallbackCount < MAX_SEND_PER_RUN) {
      fallbackCount++;
      // Fallback ONLY when GitHub dispatch itself failed
      try {
        const channelResult = await sendArticle(
          env,
          CHANNEL_USERNAME,
          article
        );

        if (channelResult.ok) {
          channelSent = true;
          console.log(
            `Channel post sent: ${article.title}`
          );
        } else {
          console.log(
            `Channel send failed: ${channelResult.description}`
          );
        }
      } catch (error) {
        console.log(
          `Channel Telegram error: ${error}`
        );
      }

      for (const chatId of subscribers) {
        try {
          const result = await sendArticle(
            env,
            chatId,
            article
          );

          if (!result.ok) {
            console.log(
              `Telegram send failed for ${chatId}: ${result.description}`
            );
          }
        } catch (error) {
          console.log(
            `Telegram error for ${chatId}: ${error}`
          );
        }
      }
    } else {
      // Non-fresh or excess fallback item: mark seen without ugly text spam
      seenSet.add(article.key);
      seenChanged = true;
      continue;
    }

    // Post the same news article to Discord
    try {
      await sendDiscordArticle(
        env,
        article
      );
    } catch (error) {
      console.log(
        `Discord posting error: ${error}`
      );
    }

    // Mark as seen only after successful channel posting
    if (channelSent) {
      seenSet.add(article.key);
      seenChanged = true;
      if (article._eventSig) {
        seenEventSigs.push(article._eventSig);
        sigsChanged = true;
      }
    }
  }

  if (seenChanged) {
    await saveSeenNews(env, Array.from(seenSet));
  }
  if (sigsChanged) {
    await saveSeenEventSigs(env, seenEventSigs);
  }

  console.log("MATCHWIRE CHECK COMPLETE");
}


async function checkChannelMembership(env, userId) {
  const result = await telegram(env, "getChatMember", {
    chat_id: CHANNEL_USERNAME,
    user_id: userId,
  });

  if (!result.ok || !result.result) {
    console.log(
      `Membership check failed for ${userId}: ${
        result.description || "unknown error"
      }`
    );
    return false;
  }

  const member = result.result;

  return (
    member.status === "creator" ||
    member.status === "administrator" ||
    member.status === "member" ||
    (member.status === "restricted" && member.is_member === true)
  );
}

async function activateSubscriber(env, chatId) {
  const subscribers = await getSubscribers(env);

  if (!subscribers.includes(chatId)) {
    subscribers.push(chatId);
    await saveSubscribers(env, subscribers);
  }
}

async function sendJoinMessage(env, chatId) {
  return telegram(env, "sendMessage", {
    chat_id: chatId,
    text: `⚽ *MATCHWIRE*

To use Matchwire football news alerts, please join our official news channel first.

After joining, tap *I've Joined* and we'll verify your membership.`,
    parse_mode: "Markdown",
    reply_markup: {
      inline_keyboard: [
        [
          {
            text: "📢 JOIN MATCHWIRE NEWS",
            url: CHANNEL_URL,
          },
        ],
        [
          {
            text: "✅ I'VE JOINED",
            callback_data: "verify_join",
          },
        ],
      ],
    },
  });
}

async function handleStart(env, chatId) {
  const isMember = await checkChannelMembership(env, chatId);

  if (!isMember) {
    return sendJoinMessage(env, chatId);
  }

  await activateSubscriber(env, chatId);

  return telegram(env, "sendMessage", {
    chat_id: chatId,
    text: `🟢 *MATCHWIRE UPDATES STARTED!*

You are subscribed to automatic football news alerts.

Use /stop to stop updates.`,
    parse_mode: "Markdown",
  });
}

async function handleStop(env, chatId) {
  const subscribers = await getSubscribers(env);

  const updated = subscribers.filter(
    (id) => id !== chatId
  );

  await saveSubscribers(env, updated);

  return telegram(env, "sendMessage", {
    chat_id: chatId,
    text:
      "🔴 *MATCHWIRE UPDATES STOPPED.*\n\n" +
      "Use /start to activate updates again.",
    parse_mode: "Markdown",
  });
}



export default {
  async fetch(request, env) {
    const url = new URL(request.url);

    // Secure subscribers list for GitHub Actions card delivery
    if (url.pathname === "/subscribers" && request.method === "GET") {
      const token = request.headers.get("X-Matchwire-Queue-Token");
      if (!token || token !== env.YOUTUBE_QUEUE_TOKEN) {
        return new Response(JSON.stringify({ error: "Unauthorized" }), {
          status: 401,
          headers: { "Content-Type": "application/json" },
        });
      }
      const subscribers = await getSubscribers(env);
      return new Response(JSON.stringify({ ok: true, subscribers }), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      });
    }

    // Secure local YouTube queue API
    if (url.pathname === "/youtube-queue") {
      const token = request.headers.get("X-Matchwire-Queue-Token");

      if (!token || token !== env.YOUTUBE_QUEUE_TOKEN) {
        return new Response(
          JSON.stringify({ error: "Unauthorized" }),
          {
            status: 401,
            headers: {
              "Content-Type": "application/json",
            },
          }
        );
      }

      if (request.method === "GET") {
        const queue = await getYouTubeQueue(env);

        return new Response(
          JSON.stringify({
            ok: true,
            queue,
          }),
          {
            status: 200,
            headers: {
              "Content-Type": "application/json",
            },
          }
        );
      }

      if (request.method === "POST") {
        try {
          const body = await request.json();

          if (body.action === "clear") {
            const resetAfter = new Date().toISOString();

            await storePut(env, "youtube_queue", "[]");
            await storePut(env, "youtube_queue_reset_after", resetAfter);

            return new Response(
              JSON.stringify({
                ok: true,
                cleared: true,
                reset_after: resetAfter
              }),
              {
                status: 200,
                headers: {
                  "Content-Type": "application/json",
                },
              }
            );
          }

          if (
            body.action === "ack" &&
            typeof body.key === "string"
          ) {
            const queue = await getYouTubeQueue(env);
            const updated = queue.filter(
              (article) => article.key !== body.key
            );

            await saveYouTubeQueue(env, updated);

            const acked = await getYouTubeAckedKeys(env);
            if (!acked.includes(body.key)) {
              acked.push(body.key);
              await saveYouTubeAckedKeys(env, acked);
            }

            return new Response(
              JSON.stringify({
                ok: true,
                remaining: updated.length,
              }),
              {
                status: 200,
                headers: {
                  "Content-Type": "application/json",
                },
              }
            );
          }

          return new Response(
            JSON.stringify({ error: "Invalid request" }),
            {
              status: 400,
              headers: {
                "Content-Type": "application/json",
              },
            }
          );
        } catch {
          return new Response(
            JSON.stringify({ error: "Invalid JSON" }),
            {
              status: 400,
              headers: {
                "Content-Type": "application/json",
              },
            }
          );
        }
      }

      return new Response(
        JSON.stringify({ error: "Method not allowed" }),
        {
          status: 405,
          headers: {
            "Content-Type": "application/json",
          },
        }
      );
    }

    if (request.method !== "POST") {
      if (url.pathname === "/privacy") {
        return new Response(renderLegalPage("privacy"), {
          status: 200,
          headers: { "Content-Type": "text/html; charset=utf-8" },
        });
      }
      if (url.pathname === "/terms") {
        return new Response(renderLegalPage("terms"), {
          status: 200,
          headers: { "Content-Type": "text/html; charset=utf-8" },
        });
      }
      return new Response(renderLegalPage("home"), {
        status: 200,
        headers: { "Content-Type": "text/html; charset=utf-8" },
      });
    }

    try {
      const update = await request.json();

      if (update.callback_query) {
        const callback = update.callback_query;
        const userId = callback.from.id;
        const chatId = callback.message?.chat?.id;

        if (callback.data === "verify_join" && chatId) {
          const isMember = await checkChannelMembership(env, userId);

          if (isMember) {
            await activateSubscriber(env, chatId);

            await telegram(env, "answerCallbackQuery", {
              callback_query_id: callback.id,
              text: "✅ Membership verified!",
            });

            await telegram(env, "sendMessage", {
              chat_id: chatId,
              text: `🟢 *MATCHWIRE UPDATES STARTED!*

Membership verified successfully.
You will now receive automatic football news alerts.

Use /stop to stop updates.`,
              parse_mode: "Markdown",
            });
          } else {
            await telegram(env, "answerCallbackQuery", {
              callback_query_id: callback.id,
              text: "❌ Please join the channel first.",
              show_alert: true,
            });
          }
        }
      }

      if (update.message) {
        const chatId = update.message.chat.id;
        const text = (update.message.text || "").trim();

        if (text === "/start") {
          await handleStart(env, chatId);
        }

        if (text === "/stop") {
          await handleStop(env, chatId);
        }

        if (text === "/help") {
          await telegram(env, "sendMessage", {
            chat_id: chatId,
            text:
              "⚽ *MATCHWIRE — FOOTBALL NEWS ALERTS*\n\n" +
              "📰 Reliable football news from trusted sources.\n" +
              "🌍 Premier League & global football coverage.\n" +
              "🔗 Direct links to full stories.\n" +
              "⚠️ Rumours are clearly labelled.\n\n" +
              "*Commands:*\n" +
              "/start — Activate football news alerts\n" +
              "/stop — Stop automatic alerts\n" +
              "/help — Show this help message\n\n" +
              "📢 Official Channel: @matchwirenews",
            parse_mode: "Markdown",
          });
        }

      }

      return new Response("OK");
    } catch (error) {
      console.log(`Webhook error: ${error}`);

      return new Response("OK");
    }
  },

  async scheduled(event, env, ctx) {
    ctx.waitUntil((async () => {
      const now = Date.now();
      const lastNewsRaw = await storeGet(env, "last_news_check_at");
      const lastNewsTs = lastNewsRaw ? Number(lastNewsRaw) : 0;
      if (!Number.isFinite(lastNewsTs) || now - lastNewsTs >= 3 * 60 * 1000) {
        await storePut(env, "last_news_check_at", String(now));
        await processNews(env);
      } else {
        await checkLiveMatchTrigger(env);
      }
    })());
  },
};

async function checkLiveMatchTrigger(env) {
  if (!env.GITHUB_WORKFLOW_TOKEN) return;
  const leagues = [
    "all",
    "eng.1",
    "esp.1",
    "ita.1",
    "ger.1",
    "fra.1",
    "uefa.champions",
    "uefa.europa",
    "afc.champions",
    "ksa.1",
    "fifa.world",
    "fifa.friendly",
  ];

  const sigParts = [];
  await Promise.all(
    leagues.map(async (slug) => {
      try {
        const res = await fetch(
          `https://site.api.espn.com/apis/site/v2/sports/soccer/${slug}/scoreboard`,
          { headers: { "User-Agent": "Matchwire/1.0" } }
        );
        if (!res.ok) return;
        const data = await res.json();
        for (const ev of data.events || []) {
          const st = (ev.status && ev.status.type) || {};
          if (st.state !== "in" && st.state !== "post") continue;
          const stDesc = String(st.description || st.shortDetail || "").toLowerCase();
          if (stDesc.includes("cancel") || stDesc.includes("postpon")) continue;
          const comp = (ev.competitions && ev.competitions[0]) || {};
          const comps = comp.competitors || [];
          const h = comps.find((c) => c.homeAway === "home") || comps[0] || {};
          const a = comps.find((c) => c.homeAway === "away") || comps[1] || {};
          const phase =
            st.state === "post"
              ? "FT"
              : (st.shortDetail || "").toUpperCase() === "HT" ||
                String(st.description || "").toLowerCase().includes("halftime")
              ? "HT"
              : "IN";
          if (phase === "IN" || phase === "HT" || phase === "FT") {
            sigParts.push(`${ev.id}:${phase}:${h.score || 0}-${a.score || 0}`);
          }
        }
      } catch {}
    })
  );

  if (sigParts.length === 0) return;
  sigParts.sort();
  const nextSig = sigParts.join("|");
  const prevSig = await storeGet(env, "last_match_sig");
  if (nextSig !== prevSig) {
    await storePut(env, "last_match_sig", nextSig);
    await triggerGitHubYouTubeWorkflow(env, 1, 1);
    console.log(`Live/finished match state change triggered Actions: ${nextSig}`);
  }
}

function renderLegalPage(kind) {
  const nav = `
    <header style="display:flex;justify-content:space-between;align-items:center;padding:20px 32px;border-bottom:1px solid #1e293b;background:#0b111c;">
      <a href="/" style="color:#f8fafc;text-decoration:none;font-weight:800;font-size:20px;letter-spacing:1px;">
        <span style="color:#10b981;">●</span> MATCHWIRE
      </a>
      <nav style="display:flex;gap:22px;font-size:14px;">
        <a href="/" style="color:#cbd5e1;text-decoration:none;">Home</a>
        <a href="/privacy" style="color:#10b981;text-decoration:none;font-weight:600;">Privacy Policy</a>
        <a href="/terms" style="color:#cbd5e1;text-decoration:none;">Terms of Service</a>
        <a href="https://www.youtube.com/@matchwirenews-m1z" style="color:#ef4444;text-decoration:none;font-weight:600;">YouTube Channel</a>
      </nav>
    </header>`;

  let bodyHtml = "";
  let pageTitle = "Matchwire — Global Football News & Shorts Studio";

  if (kind === "privacy") {
    pageTitle = "Privacy Policy — Matchwire";
    bodyHtml = `
      <h1 style="margin-top:0;font-size:30px;">Privacy Policy</h1>
      <p style="color:#94a3b8;">Effective Date: December 28, 2026 • Service: <b>Matchwire</b> (<code>https://matchwire.darkjackerdj.workers.dev</code>)</p>
      <h2>1. YouTube API Services Notice</h2>
      <p>Matchwire uses <b>YouTube API Services</b> strictly as an internal automated publishing tool operated by the owner of the YouTube channel <a href="https://www.youtube.com/@matchwirenews-m1z" style="color:#10b981;">@matchwirenews-m1z</a> to upload original football news Shorts, match recaps, full standings updates, and localized captions/metadata.</p>
      <p>By interacting with Matchwire's YouTube content or features, users acknowledge and agree to be bound by the <a href="https://www.youtube.com/t/terms" style="color:#10b981;">YouTube Terms of Service</a> and the <a href="https://policies.google.com/privacy" style="color:#10b981;">Google Privacy Policy</a>.</p>
      <h2>2. Data Collection &amp; Access</h2>
      <ul>
        <li><b>No Public User OAuth Collection:</b> Matchwire is an internal publishing pipeline. Third-party end users do not sign in with Google or grant OAuth tokens to Matchwire.</li>
        <li><b>Authorized Owner Credentials:</b> Only the channel owner authorizes OAuth 2.0 scopes (<code>youtube.upload</code>, <code>youtube.force-ssl</code>, <code>youtube.readonly</code>) solely to publish videos, localized titles/descriptions, and captions to the owner's channel.</li>
        <li><b>No Selling or Sharing of API Data:</b> Matchwire does not sell, rent, transfer, or share any API Data with third parties, advertisers, or data brokers.</li>
        <li><b>Telegram Alerts:</b> Subscribers who opt in via <code>/start</code> on Telegram only have their numeric Telegram chat ID stored inside Cloudflare KV until they send <code>/stop</code>.</li>
      </ul>
      <h2>3. Data Retention &amp; Revocation / Deletion</h2>
      <p>Authorized OAuth tokens are stored solely in encrypted runtime secrets for automated publishing and are never exposed publicly. You may revoke Matchwire's access to YouTube data at any time via the <a href="https://security.google.com/settings/security/permissions" style="color:#10b981;">Google Security Settings page</a>. For immediate deletion requests, contact <a href="mailto:darkjackerdj@gmail.com" style="color:#10b981;">darkjackerdj@gmail.com</a>.</p>`;
  } else if (kind === "terms") {
    pageTitle = "Terms of Service — Matchwire";
    bodyHtml = `
      <h1 style="margin-top:0;font-size:30px;">Terms of Service</h1>
      <p style="color:#94a3b8;">Effective Date: December 28, 2026 • Service: <b>Matchwire</b></p>
      <h2>1. Acceptance of Terms</h2>
      <p>Matchwire publishes automated football journalism summaries, live match statistics, league standings graphics, and video Shorts to Telegram and the official <a href="https://www.youtube.com/@matchwirenews-m1z" style="color:#10b981;">Matchwire YouTube Channel</a>.</p>
      <h2>2. YouTube Terms of Service</h2>
      <p>Use of YouTube content and publishing workflows through Matchwire is governed by the <a href="https://www.youtube.com/t/terms" style="color:#10b981;">YouTube Terms of Service</a> and <a href="https://policies.google.com/privacy" style="color:#10b981;">Google Privacy Policy</a>.</p>
      <h2>3. Permitted Use &amp; Attribution</h2>
      <p>All editorial news headlines reference their original publishers with direct source attribution links. Statistics, fixtures, and league standings are informational sports reporting for football fans worldwide.</p>
      <h2>4. Contact</h2>
      <p>Questions or removal requests: <a href="mailto:darkjackerdj@gmail.com" style="color:#10b981;">darkjackerdj@gmail.com</a>.</p>`;
  } else {
    bodyHtml = `
      <div style="display:inline-block;padding:6px 12px;border-radius:999px;background:#064e3b;color:#34d399;font-size:12px;font-weight:700;letter-spacing:1px;">ONLINE • FOOTBALL MEDIA &amp; SHORTS ENGINE</div>
      <h1 style="font-size:38px;margin:16px 0 10px;">MATCHWIRE</h1>
      <p style="font-size:18px;color:#cbd5e1;line-height:1.6;">Automated global football breaking news, confirmed transfer coverage, live match updates, full league points tables, and YouTube Shorts published in seconds.</p>
      <div style="display:flex;gap:14px;flex-wrap:wrap;margin:26px 0;">
        <a href="https://www.youtube.com/@matchwirenews-m1z" style="padding:12px 20px;border-radius:10px;background:#dc2626;color:#fff;text-decoration:none;font-weight:700;">▶ Powered by YouTube — @matchwirenews-m1z</a>
        <a href="https://t.me/matchwirenews" style="padding:12px 20px;border-radius:10px;background:#0284c7;color:#fff;text-decoration:none;font-weight:700;">📲 Telegram @matchwirenews</a>
      </div>
      <div style="padding:20px;border-radius:14px;background:#0f172a;border:1px solid #1e293b;margin-top:24px;">
        <h3 style="margin-top:0;color:#10b981;">Platform Compliance &amp; API Usage</h3>
        <p style="margin-bottom:8px;">Matchwire operates an automated publishing workflow using <b>YouTube Data API v3</b> (<code>videos.insert</code>, <code>captions.insert</code>) exclusively for the channel owner's official YouTube channel.</p>
        <p style="margin:0;">Read our <a href="/privacy" style="color:#10b981;font-weight:700;">Privacy Policy</a> (including Google Privacy Policy compliance and token revocation details) and <a href="/terms" style="color:#10b981;font-weight:700;">Terms of Service</a>.</p>
      </div>`;
  }

  return `<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>${pageTitle}</title>
</head>
<body style="margin:0;background:#070b11;color:#f1f5f9;font-family:system-ui,-apple-system,Segoe UI,Roboto,sans-serif;">
  ${nav}
  <main style="max-width:860px;margin:40px auto;padding:0 24px 60px;line-height:1.7;">
    ${bodyHtml}
  </main>
  <footer style="border-top:1px solid #1e293b;padding:20px 32px;text-align:center;color:#64748b;font-size:13px;">
    © 2026 Matchwire • <a href="/privacy" style="color:#94a3b8;">Privacy Policy</a> • <a href="/terms" style="color:#94a3b8;">Terms of Service</a> • <a href="https://policies.google.com/privacy" style="color:#94a3b8;">Google Privacy Policy</a>
  </footer>
</body>
</html>`;
}
