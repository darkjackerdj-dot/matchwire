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
    name: "The Guardian",
    url: "https://www.theguardian.com/football/rss",
  },
  {
    name: "SoccerNews",
    url: "https://www.soccernews.com/feed",
  },
  {
    name: "NYT Soccer",
    url: "https://rss.nytimes.com/services/xml/rss/nyt/Soccer.xml",
  },
  {
    name: "The Hindu Football",
    url: "https://www.thehindu.com/sport/football/feeder/default.rss",
  },
  {
    name: "Sky Sports Football",
    url: "https://www.skysports.com/rss/12040",
  },
];

const MAX_ARTICLES_PER_SOURCE = 20;
const MAX_SEND_PER_RUN = 10;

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
  "analysis",
  "editorial",
  "quiz",
  "team of the week",
  "player of the week",
  "power rankings",
  "ratings",
  "ranking",
  "rankings",
  "highlights",
  "all the goals",
  "five things",
  "things to know",
  "key questions",
  "questions answered",
  "everything you need to know",
  "all you need to know",
  "what are the premier league rules",
  "how does it work",
  "how do",
  "how does",
];

const FOOTBALL_WORDS = [
  "football",
  "soccer",
  "premier league",
  "champions league",
  "europa league",
  "conference league",
  "world cup",
  "fa cup",
  "league cup",
  "la liga",
  "bundesliga",
  "serie a",
  "ligue 1",
  "arsenal",
  "chelsea",
  "liverpool",
  "manchester united",
  "manchester city",
  "tottenham",
  "newcastle",
  "aston villa",
  "everton",
  "west ham",
  "brighton",
  "fulham",
  "crystal palace",
  "nottingham forest",
  "wolves",
  "bournemouth",
  "brentford",
  "leeds",
  "sunderland",
  "real madrid",
  "barcelona",
  "atletico madrid",
  "bayern",
  "borussia dortmund",
  "psg",
  "paris saint-germain",
  "juventus",
  "inter milan",
  "ac milan",
  "napoli",
  "roma",
  "santos",
  "neymar",
  "manager",
  "coach",
  "player",
  "players",
  "striker",
  "midfielder",
  "defender",
  "goalkeeper",
  "referee",
  "var",
  "transfer",
  "transfers",
  "injury",
  "injured",
  "squad",
  "match",
  "goal",
  "goals",
];

function normalize(text) {
  return text
    .toLowerCase()
    .replace(/&amp;/g, "&")
    .replace(/\s+/g, " ")
    .trim();
}

function decodeHtml(text) {
  return text
    .replace(/<!\[CDATA\[([\s\S]*?)\]\]>/gi, "$1")
    .replace(/<[^>]+>/g, "")
    .replace(/&amp;/gi, "&")
    .replace(/&quot;/gi, '"')
    .replace(/&#39;/gi, "'")
    .replace(/&apos;/gi, "'")
    .replace(/&lt;/gi, "<")
    .replace(/&gt;/gi, ">")
    .replace(/&#(\d+);/g, (_, n) => String.fromCharCode(Number(n)));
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
  return RUMOUR_WORDS.some((word) => text.includes(word));
}

function isGoodNews(title) {
  const text = normalize(title);

  if (!FOOTBALL_WORDS.some((word) => text.includes(word))) {
    return false;
  }

  if (LOW_VALUE_WORDS.some((word) => text.includes(word))) {
    return false;
  }

  return true;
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

  return found ? found.replace(/&amp;/g, "&").trim() : null;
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
        extractTag(item, "description") || extractTag(item, "summary") || "";
      const summary = rawSummary.replace(/\s+/g, " ").trim().slice(0, 240);
      const published =
        extractTag(item, "pubDate") ||
        extractTag(item, "published") ||
        extractTag(item, "updated");

      if (!title || !link) {
        continue;
      }

      if (!isGoodNews(title)) {
        continue;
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

function deduplicateArticles(articles) {
  const seen = new Set();
  const unique = [];

  for (const article of articles) {
    const key = normalize(article.title)
      .replace(/[^a-z0-9 ]/g, "")
      .trim();

    if (!key || seen.has(key)) {
      continue;
    }

    seen.add(key);
    unique.push(article);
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
    return "🚨 MATCHWIRE  •  TRANSFER DESK";
  }
  if (/\b(injury|injured|ruled out|surgery|fitness|return|miss)\b/.test(txt)) {
    return "🏥 MATCHWIRE  •  SQUAD & INJURY";
  }
  if (/\b(sack|sacked|manager|boss|coach|appointed|resign)\b/.test(txt)) {
    return "📋 MATCHWIRE  •  MANAGER DESK";
  }
  if (/\b(vs|beat|wins|win|draw|defeat|goals?|hat-trick|champions league|premier league|la liga)\b/.test(txt)) {
    return "⚽ MATCHWIRE  •  BIG MATCH DESK";
  }
  return "🔥 MATCHWIRE  •  FOOTBALL DESK";
}

function buildTelegramSummary(article) {
  const raw = String(article.summary || "").trim();
  if (!raw || raw.length < 28) return "";
  const titleLow = String(article.title || "").trim().toLowerCase();
  if (raw.toLowerCase() === titleLow) return "";
  let clean = raw;
  if (clean.length > 195) {
    clean = clean.slice(0, 192).replace(/\s+\S*$/, "") + "...";
  }
  return clean;
}

async function sendArticle(env, chatId, article) {
  const header = classifyArticleHeader(article);
  const summaryLine = buildTelegramSummary(article);
  const safeUrl = escapeHtml(article.link);

  const lines = [
    `<b>${escapeHtml(header)}</b>`,
    "",
    `📰 <b>${escapeHtml(article.title)}</b>`,
  ];
  if (summaryLine) {
    lines.push("", `💬 <i>${escapeHtml(summaryLine)}</i>`);
  }
  lines.push(
    "",
    `📡 Source: <b>${escapeHtml(article.source)}</b>  |  📺 <a href="https://www.youtube.com/@matchwirenews-m1z">YouTube Shorts</a>`,
    `🔗 <a href="${safeUrl}">Read Full Story →</a>`
  );
  const caption = lines.join("\n");

  // Use the article thumbnail when the RSS feed provides one
  if (article.image) {
    try {
      const photoResult = await telegram(env, "sendPhoto", {
        chat_id: chatId,
        photo: article.image,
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
    return;
  }

  const now = Date.now();
  const lastRaw = await env.MATCHWIRE_KV.get("last_gh_dispatch_at");
  const lastTs = lastRaw ? Number(lastRaw) : 0;
  const minCooldownMs = addedCount > 0 ? 60 * 1000 : 5 * 60 * 1000;

  if (Number.isFinite(lastTs) && now - lastTs < minCooldownMs) {
    return;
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
    } else {
      const errText = await resp.text();
      console.log(`GitHub dispatch failed: HTTP ${resp.status} ${errText}`);
    }
  } catch (error) {
    console.log(`GitHub dispatch error: ${error}`);
  }
}

async function addToYouTubeQueue(env, articles) {
  const resetAfter = await env.MATCHWIRE_KV.get("youtube_queue_reset_after");

  if (!resetAfter) {
    console.log("YouTube queue reset timestamp missing; skipping queue additions.");
    return;
  }

  const freshArticles = articles.filter((article) =>
    isFreshYouTubeArticle(article, resetAfter)
  );

  const queue = await getYouTubeQueue(env);
  const ackedKeys = new Set(await getYouTubeAckedKeys(env));
  const existing = new Set(queue.map((article) => article.key));
  let addedCount = 0;

  for (const article of freshArticles) {
    if (existing.has(article.key) || ackedKeys.has(article.key)) continue;

    queue.push({
      key: article.key,
      title: article.title,
      source: article.source,
      link: article.link,
      published: article.published,
      image: article.image || null,
      queued_at: new Date().toISOString(),
    });

    existing.add(article.key);
    addedCount++;
  }

  await saveYouTubeQueue(env, queue);

  console.log(
    `YouTube queue: ${queue.length} stories stored; ${freshArticles.length} passed freshness filter; ${addedCount} added`
  );

  await triggerGitHubYouTubeWorkflow(env, queue.length, addedCount);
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

    newArticles.push({
      ...article,
      key,
    });
  }

  console.log(`New articles: ${newArticles.length}`);

  // Queue eligible articles independently of the general
  // seen_news tracker, but only after the reset timestamp.
  try {
    const resetAfter = await env.MATCHWIRE_KV.get(
      "youtube_queue_reset_after"
    );

    const youtubeArticles = resetAfter
      ? articles
          .filter((article) =>
            [
              "BBC Sport",
              "ESPN",
              "The Guardian",
              "SoccerNews",
            ].includes(article.source)
          )
          .filter((article) =>
            isFreshYouTubeArticle(article, resetAfter)
          )
          .map((article) => ({
            ...article,
            key: hashString(
              normalize(article.title) + "|" + article.link
            ),
          }))
      : [];

    await addToYouTubeQueue(env, youtubeArticles);

    console.log(
      `YouTube queue candidates: ${youtubeArticles.length}`
    );
  } catch (error) {
    console.log(`YouTube queue error: ${error}`);
  }

  const toSend = newArticles.slice(0, MAX_SEND_PER_RUN);

  for (const article of toSend) {
    let channelSent = false;

    // Post to the official Matchwire News channel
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

    // Send to active bot subscribers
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
    }
  }

  await saveSeenNews(env, Array.from(seenSet));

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
    ctx.waitUntil(processNews(env));
  },
};
