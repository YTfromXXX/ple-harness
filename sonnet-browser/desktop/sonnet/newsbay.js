/* News bay for the Sonnet browser, option A: feeds the PLAYER chooses, fetched from the player's own browser only when a button is pressed (or pasted in by hand).
   An item is a title, a link, a date, a source name and topic tags: no article body, no images. Travel records and music articles are ranked first.
   No default feeds ship with it, nothing is fetched on page load, a feed is asked for at most once per 15 minutes, and URLs that carry credentials or secret-looking query names are refused.
   Browsers block most cross-site feed requests (CORS); then the player can paste the feed text instead. Terms of each feed are the player's to check; the field only records what they say. */
"use strict";
const NewsBay = (() => {
  const MAX_FEEDS = 12, MAX_ITEMS = 100, MAX_BYTES = 1_000_000, MIN_GAP_S = 900, TERMS = ["unchecked", "personal", "licensed"];
  const TOPICS = {
    travel: ["旅", "旅行", "紀行", "観光", "街歩き", "鉄道", "ドライブ", "travel", "trip", "journey", "tour", "road trip", "itinerary", "voyage", "destination"],
    music: ["音楽", "クラシック", "バレエ", "演奏", "楽譜", "オーケストラ", "オペラ", "作曲", "コンサート", "music", "classical", "ballet", "orchestra", "opera", "symphony", "concert", "composer", "score", "dance"],
  };
  const SECRET_QUERY = /^(token|key|apikey|api_key|secret|auth|pass|password|sig|signature|access_token)$/i;

  function checkUrl(u) {
    if (typeof u !== "string" || u.length > 300) throw new Error("URL must be at most 300 characters");
    let p; try { p = new URL(u); } catch { throw new Error("not a URL"); }
    if (p.protocol !== "https:") throw new Error("only https feeds");
    if (p.username || p.password) throw new Error("a URL with a user name or password is refused");
    if (!p.hostname.includes(".")) throw new Error("the host must be a domain name");
    for (const k of p.searchParams.keys()) if (SECRET_QUERY.test(k)) throw new Error(`the query name "${k}" looks like a secret; private feed URLs are not stored here`);
    return p.toString();
  }
  function addFeed(list, f) {
    if (list.length >= MAX_FEEDS) throw new Error(`at most ${MAX_FEEDS} feeds`);
    const url = checkUrl(f && f.url);
    if (list.some(x => x.url === url)) throw new Error("that feed is already in the list");
    const name = String((f && f.name) || new URL(url).hostname).replace(/[\u0000-\u001f\u007f]/g, "").slice(0, 60).trim() || new URL(url).hostname;
    const terms = f && f.terms ? f.terms : "unchecked";
    if (!TERMS.includes(terms)) throw new Error("terms must be unchecked, personal or licensed");
    return list.concat([{ url, name, terms }]);
  }
  const removeFeed = (list, url) => list.filter(x => x.url !== url);

  // ---- parsing: a small tolerant reader for RSS 2.0 and Atom; refuses DOCTYPE and ENTITY ----
  const decode = (s) => s.replace(/<!\[CDATA\[([\s\S]*?)\]\]>/g, (_, c) => c.replace(/&/g, "&amp;").replace(/</g, "&lt;"))
    .replace(/&#x([0-9a-f]+);/gi, (_, h) => String.fromCodePoint(Math.min(parseInt(h, 16), 0x10ffff)))
    .replace(/&#(\d+);/g, (_, d) => String.fromCodePoint(Math.min(Number(d), 0x10ffff)))
    .replace(/&lt;/g, "<").replace(/&gt;/g, ">").replace(/&quot;/g, '"').replace(/&apos;/g, "'").replace(/&amp;/g, "&");
  const clean = (s, n) => decode(s).replace(/<[^>]*>/g, " ").replace(/[\u0000-\u001f\u007f\u2028\u2029]/g, " ").replace(/\s+/g, " ").trim().slice(0, n);
  const tag = (b, name) => { const m = new RegExp(`<${name}\\b(?![^>]*/>)[^>]*>([\\s\\S]*?)</${name}>`, "i").exec(b); return m ? m[1] : ""; };
  function linkOf(b) {
    const plain = clean(tag(b, "link"), 400);
    if (plain) return plain;
    const m = /<link\b[^>]*\bhref\s*=\s*["']([^"']+)["'][^>]*>/i.exec(b);
    return m ? decode(m[1]).trim() : "";
  }
  function safeLink(u) {
    try { const p = new URL(u); if ((p.protocol === "https:" || p.protocol === "http:") && !p.username && !p.password) return p.toString(); } catch { /* fall through */ }
    return null;
  }
  function parseFeed(text, source = "") {
    if (typeof text !== "string" || !text.trim()) throw new Error("the feed text is empty");
    if (text.length > MAX_BYTES) throw new Error("the feed is larger than 1 MB");
    if (/<!DOCTYPE|<!ENTITY/i.test(text)) throw new Error("a DOCTYPE or ENTITY declaration is refused");
    if (!/<(rss|feed|rdf:RDF)\b/i.test(text)) throw new Error("this does not look like an RSS or Atom feed");
    const items = [];
    for (const m of text.matchAll(/<(item|entry)\b[^>]*>([\s\S]*?)<\/\1>/gi)) {
      if (items.length >= MAX_ITEMS) break;
      const b = m[2], title = clean(tag(b, "title"), 160), link = safeLink(linkOf(b));
      if (!title || !link) continue;
      const cats = [...b.matchAll(/<category\b[^>]*?(?:\bterm\s*=\s*["']([^"']+)["'][^>]*)?>([\s\S]*?)<\/category>|<category\b[^>]*\bterm\s*=\s*["']([^"']+)["'][^>]*\/>/gi)].map(c => clean(c[1] || c[2] || c[3] || "", 40)).filter(Boolean).slice(0, 8);
      const when = Date.parse(clean(tag(b, "pubDate") || tag(b, "published") || tag(b, "updated") || tag(b, "dc:date"), 60));
      items.push({ title, link, date: Number.isFinite(when) ? new Date(when).toISOString().slice(0, 10) : null, ts: Number.isFinite(when) ? when : 0, source, cats });
    }
    return items;
  }

  /** Topic tags by keyword in the title and categories; travel and music items come first, newest first. */
  function rank(items, priority = ["travel", "music"]) {
    const out = items.map(it => {
      const hay = (it.title + " " + (it.cats || []).join(" ")).toLowerCase();
      const topics = Object.keys(TOPICS).filter(t => TOPICS[t].some(k => hay.includes(k.toLowerCase())));
      return Object.assign({}, it, { topics, score: topics.filter(t => priority.includes(t)).length });
    });
    return out.sort((a, b) => b.score - a.score || b.ts - a.ts || a.title.localeCompare(b.title));
  }

  class RateGuard {
    constructor(minGapS = MIN_GAP_S) { this.gap = minGapS; this.last = new Map(); }
    wait(url, now) { const t = this.last.get(url); return t === undefined ? 0 : Math.max(0, Math.ceil(this.gap - (now - t))); }
    allow(url, now) { if (this.wait(url, now) > 0) return false; this.last.set(url, now); return true; }
  }
  /** Fetch one feed because the player pressed the button. `fetchFn` and `now` can be replaced in tests. */
  async function fetchFeed(feed, { fetchFn = globalThis.fetch, now = Date.now() / 1000, guard, timeoutMs = 10000 } = {}) {
    checkUrl(feed.url);
    if (guard && !guard.allow(feed.url, now)) throw new Error(`asked too recently; wait ${guard.wait(feed.url, now)} s (a feed is requested at most once per ${MIN_GAP_S / 60} minutes)`);
    const ac = typeof AbortController !== "undefined" ? new AbortController() : null, timer = ac ? setTimeout(() => ac.abort(), timeoutMs) : null;
    try {
      const res = await fetchFn(feed.url, { credentials: "omit", referrerPolicy: "no-referrer", redirect: "follow", signal: ac && ac.signal, headers: { Accept: "application/rss+xml, application/atom+xml, application/xml, text/xml" } });
      if (!res.ok) throw new Error("the feed answered " + res.status);
      const len = Number(res.headers && res.headers.get && res.headers.get("content-length"));
      if (len > MAX_BYTES) throw new Error("the feed is larger than 1 MB");
      return parseFeed(await res.text(), feed.name);
    } catch (e) {
      if (e && e.name === "TypeError") throw new Error("the browser blocked the request (most feeds do not allow other sites to read them); paste the feed text instead");
      if (e && e.name === "AbortError") throw new Error("the feed did not answer in time");
      throw e;
    } finally { if (timer) clearTimeout(timer); }
  }
  return { MAX_FEEDS, MAX_ITEMS, MIN_GAP_S, TERMS, TOPICS, checkUrl, addFeed, removeFeed, parseFeed, rank, RateGuard, fetchFeed };
})();
if (typeof module !== "undefined") module.exports = NewsBay;
globalThis.NewsBay = NewsBay;
