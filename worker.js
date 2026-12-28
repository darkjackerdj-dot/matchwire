const SOURCES = [
  {
    name: "BBC Sport",
    url: "https://feeds.bbci.co.uk/sport/football/rss.xml",
  },
  {
    name: "ESPN",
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
    name: "90min",
    url: "https://www.90min.com/posts.rss",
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

  return found
    ? found
        .replace(/&amp;/g, "&")
        .replace(/\/ace\/standard\/\d+\//i, "/ace/standard/1024/")
        .trim()
    : null;
}

async function fetchFeed(source) {
  try {
    const response = await fetch(source.url, {
      headers: {
        "User-Agent": "Matchwire/1.0 Football News Bot",
      },
    });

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
  const results = [];

  for (const source of SOURCES) {
    const articles = await fetchFeed(source);

    console.log(
      `${source.name}: ${articles.length} usable articles`
    );

    results.push(...articles);
  }

  return results;
}

const SOURCE_PRIORITY = {
  "BBC Sport": 10,
  "Sky Sports Football": 9,
  "ESPN": 9,
  "The Guardian": 8,
  "Football Italia": 8,
  "Football Espana": 8,
  "90min": 7,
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
];

function isCleanStorySentence(text, title) {
  const s = String(text || "").replace(/\s+/g, " ").trim();
  if (s.length < 40 || s.length > 420) return false;
  const low = s.toLowerCase();
  if (STORY_BOILERPLATE.some((p) => low.includes(p))) return false;
  if (low.includes("http://") || low.includes("https://")) return false;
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
    const pMatches = htmlText.match(/<p\b[^>]*>[\s\S]*?<\/p>/gi) || [];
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
        result.ogImage = ogImg[1].replace(/&amp;/g, "&").trim();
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

  const photoUrl = article.image || details.ogImage;

  // Use the article thumbnail when available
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

async function getSubscribers(env) {
  const data = await env.MATCHWIRE_KV.get("subscribers");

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
  await env.MATCHWIRE_KV.put(
    "subscribers",
    JSON.stringify(subscribers)
  );
}

async function getSeenNews(env) {
  const data = await env.MATCHWIRE_KV.get("seen_news");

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

  await env.MATCHWIRE_KV.put(
    "seen_news",
    JSON.stringify(trimmed)
  );
}


async function getYouTubeQueue(env) {
  const data = await env.MATCHWIRE_KV.get("youtube_queue");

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

  await env.MATCHWIRE_KV.put(
    "youtube_queue",
    JSON.stringify(trimmed)
  );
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
  const data = await env.MATCHWIRE_KV.get("youtube_acked_keys");
  if (!data) return [];
  try {
    return JSON.parse(data);
  } catch {
    return [];
  }
}

async function saveYouTubeAckedKeys(env, keys) {
  await env.MATCHWIRE_KV.put(
    "youtube_acked_keys",
    JSON.stringify(keys.slice(-500))
  );
}

async function triggerGitHubYouTubeWorkflow(env, queueLen, addedCount) {
  if (!env.GITHUB_WORKFLOW_TOKEN || queueLen <= 0) {
    return false;
  }

  const now = Date.now();
  const lastRaw = await env.MATCHWIRE_KV.get("last_gh_dispatch_at");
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
      await env.MATCHWIRE_KV.put("last_gh_dispatch_at", String(now));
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
  const data = await env.MATCHWIRE_KV.get("seen_event_sigs");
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
  await env.MATCHWIRE_KV.put("seen_event_sigs", JSON.stringify(sigs.slice(-250)));
}

async function addToYouTubeQueue(env, articles) {
  const resetAfter = await env.MATCHWIRE_KV.get("youtube_queue_reset_after");

  if (!resetAfter) {
    console.log("YouTube queue reset timestamp missing; skipping queue additions.");
    return { queuedKeys: new Set(), dispatched: false };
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

  await saveYouTubeQueue(env, queue);

  console.log(
    `YouTube queue: ${queue.length} stories stored; ${freshArticles.length} passed freshness filter; ${addedCount} added`
  );

  const dispatched = await triggerGitHubYouTubeWorkflow(env, queue.length, addedCount);
  return { queuedKeys, dispatched };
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
  let queueResult = { queuedKeys: new Set(), dispatched: false };
  try {
    const resetAfter = await env.MATCHWIRE_KV.get(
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

  const toSend = newArticles.slice(0, MAX_SEND_PER_RUN);

  for (const article of toSend) {
    let channelSent = false;
    const handledByActions =
      queueResult.dispatched && queueResult.queuedKeys.has(article.key);

    if (handledByActions) {
      // GitHub Actions posts the Status-Ready Matchwire Card + YouTube Short to CHANNEL_USERNAME
      channelSent = true;
      console.log(`Queued for Status Card + YouTube: ${article.title}`);
    } else {
      // Fallback: post rich story text + photo directly to Matchwire News channel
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
    }

    // Send to active bot subscribers only as fallback when Actions isn't handling it
    if (!handledByActions) {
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
      if (article._eventSig) {
        seenEventSigs.push(article._eventSig);
      }
    }
  }

  await saveSeenNews(env, Array.from(seenSet));
  await saveSeenEventSigs(env, seenEventSigs);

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

            await env.MATCHWIRE_KV.put("youtube_queue", "[]");
            await env.MATCHWIRE_KV.put(
              "youtube_queue_reset_after",
              resetAfter
            );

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
      return new Response(
        "⚽ MATCHWIRE is online.",
        { status: 200 }
      );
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
      await checkLiveMatchTrigger(env);

      const now = Date.now();
      const lastNewsRaw = await env.MATCHWIRE_KV.get("last_news_check_at");
      const lastNewsTs = lastNewsRaw ? Number(lastNewsRaw) : 0;
      if (!Number.isFinite(lastNewsTs) || now - lastNewsTs >= 8 * 60 * 1000) {
        await env.MATCHWIRE_KV.put("last_news_check_at", String(now));
        await processNews(env);
      }
    })());
  },
};

async function checkLiveMatchTrigger(env) {
  if (!env.GITHUB_WORKFLOW_TOKEN) return;
  const leagues = [
    "eng.1",
    "eng.2",
    "eng.fa",
    "eng.league_cup",
    "esp.1",
    "esp.copa_del_rey",
    "ita.1",
    "ita.coppa_italia",
    "ger.1",
    "ger.dfb_pokal",
    "fra.1",
    "fra.coupe_de_france",
    "uefa.champions",
    "uefa.europa",
    "uefa.europa.conf",
    "uefa.super_cup",
    "afc.champions",
    "ksa.1",
    "ksa.kings.cup",
    "conmebol.libertadores",
    "conmebol.sudamericana",
    "concacaf.champions",
    "caf.champions",
    "caf.nations",
    "ned.1",
    "por.1",
    "tur.1",
    "sco.1",
    "bel.1",
    "usa.1",
    "mex.1",
    "bra.1",
    "arg.1",
    "jpn.1",
    "aus.1",
    "fifa.world",
    "fifa.friendly",
    "fifa.worldq.uefa",
    "fifa.worldq.conmebol",
    "fifa.worldq.afc",
    "fifa.worldq.caf",
    "fifa.worldq.concacaf",
    "fifa.cwc",
    "uefa.nations",
    "concacaf.nations.league",
    "concacaf.gold",
    "afc.cup",
    "all",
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
  const prevSig = await env.MATCHWIRE_KV.get("last_match_sig");
  if (nextSig !== prevSig) {
    await env.MATCHWIRE_KV.put("last_match_sig", nextSig);
    await triggerGitHubYouTubeWorkflow(env, 1, 1);
    console.log(`Live/finished match state change triggered Actions: ${nextSig}`);
  }
}
