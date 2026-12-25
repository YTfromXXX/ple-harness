"""News bay, option A: player-chosen feeds, headline and link only, nothing fetched until a button is pressed."""

import json
import shutil
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
D = REPO / "desktop" / "sonnet"
NODE = shutil.which("node")
pytestmark = pytest.mark.skipif(not NODE, reason="node not installed")

UNIT = r"""
const N = require(process.argv[2]); const o = {}; const t = (f) => { try { f(); return null; } catch (e) { return e.message; } };
const ta = async (f) => { try { await f(); return null; } catch (e) { return e.message; } };
o.url = ["https://a.example/feed", "http://a.example/feed", "https://user:pw@a.example/feed", "https://a.example/feed?token=abc", "https://a.example/feed?apikey=1", "https://localhost/feed", "nonsense", "https://a.example/" + "x".repeat(300), 5, "https://a.example/feed?page=2"].map(u => t(() => N.checkUrl(u)));
let L = []; L = N.addFeed(L, { url: "https://a.example/feed", name: "旅の記録\u0007", terms: "personal" }); o.name = L[0].name; o.terms = L[0].terms;
o.add = [t(() => N.addFeed(L, { url: "https://a.example/feed" })), t(() => N.addFeed(L, { url: "https://b.example/feed", terms: "free" })), N.addFeed(L, { url: "https://b.example/feed" })[1].terms];
let big = []; for (let i = 0; i < 12; i++) big = N.addFeed(big, { url: `https://h${i}.example/feed` }); o.full = t(() => N.addFeed(big, { url: "https://z.example/feed" }));
o.removed = N.removeFeed(L, "https://a.example/feed").length;
const rss = `<?xml version="1.0"?><rss version="2.0"><channel><title>t</title>
<item><title><![CDATA[京都を歩く旅 <b>x</b>]]></title><link>https://e.test/a?x=1&amp;y=2</link><pubDate>Mon, 14 Dec 2026 10:00:00 GMT</pubDate><category>Travel</category><description>BODY MUST NOT APPEAR</description></item>
<item><title>Ballet season &amp; opera opens &#9835;</title><link>https://e.test/b</link><pubDate>Tue, 15 Dec 2026 09:00:00 GMT</pubDate></item>
<item><title>Stock prices</title><link>https://e.test/c</link><pubDate>Wed, 16 Dec 2026 09:00:00 GMT</pubDate></item>
<item><title>bad link</title><link>javascript:alert(1)</link></item><item><title>cred</title><link>https://u:p@e.test/x</link></item><item><title></title><link>https://e.test/empty</link></item></channel></rss>`;
const it = N.parseFeed(rss, "demo"); o.items = it.map(i => [i.title, i.link, i.date, i.cats]); o.noBody = !JSON.stringify(it).includes("BODY");
o.rank = N.rank(it).map(i => [i.title.slice(0, 12), i.topics, i.score]); o.rankMusicOnly = N.rank(it, ["music"]).map(i => i.score);
const atom = `<feed xmlns="http://www.w3.org/2005/Atom"><entry><title>Road trip</title><link rel="alternate" href="https://e.test/z"/><link rel="self" href="https://e.test/self"/><updated>2026-12-01T10:00:00Z</updated><category term="travel"/></entry></feed>`;
o.atom = N.parseFeed(atom, "a").map(i => [i.title, i.link, i.date, i.cats]);
o.badFeed = [t(() => N.parseFeed("")), t(() => N.parseFeed("<html></html>")), t(() => N.parseFeed('<!DOCTYPE x [<!ENTITY a "b">]><rss></rss>')), t(() => N.parseFeed("<rss>" + "x".repeat(1_000_001) + "</rss>")), t(() => N.parseFeed(5))];
const many = "<rss>" + Array.from({ length: 150 }, (_, i) => `<item><title>n${i}</title><link>https://e.test/${i}</link></item>`).join("") + "</rss>"; o.cap = N.parseFeed(many).length;
const g = new N.RateGuard(); o.guard = [g.allow("u", 1000), g.allow("u", 1100), g.wait("u", 1100), g.allow("u", 1900), g.allow("u", 1901), g.allow("v", 1100)];
const ok = (text, extra = {}) => async () => Object.assign({ ok: true, status: 200, headers: { get: () => null }, text: async () => text }, extra);
(async () => {
  const f = { url: "https://a.example/feed", name: "A" };
  o.f1 = (await N.fetchFeed(f, { fetchFn: ok(rss), now: 1 })).length;
  const seen = []; await N.fetchFeed(f, { fetchFn: async (u, init) => { seen.push(init); return ok(rss)(); }, now: 1 });
  o.init = [seen[0].credentials, seen[0].referrerPolicy, seen[0].redirect];
  const guard = new N.RateGuard(); await N.fetchFeed(f, { fetchFn: ok(rss), now: 100, guard });
  o.again = await ta(() => N.fetchFeed(f, { fetchFn: ok(rss), now: 200, guard })); o.later = (await N.fetchFeed(f, { fetchFn: ok(rss), now: 1100, guard })).length;
  o.e500 = await ta(() => N.fetchFeed(f, { fetchFn: ok("", { ok: false, status: 500 }), now: 1 }));
  o.cors = await ta(() => N.fetchFeed(f, { fetchFn: async () => { throw new TypeError("Failed to fetch"); }, now: 1 }));
  o.timeout = await ta(() => N.fetchFeed(f, { fetchFn: async (u, init) => new Promise((_, rej) => init.signal.addEventListener("abort", () => rej(Object.assign(new Error("a"), { name: "AbortError" })))), now: 1, timeoutMs: 20 }));
  o.size = await ta(() => N.fetchFeed(f, { fetchFn: ok(rss, { headers: { get: () => "2000000" } }), now: 1 }));
  o.badUrl = await ta(() => N.fetchFeed({ url: "http://a.example/feed", name: "x" }, { fetchFn: ok(rss) }));
  console.log(JSON.stringify(o));
})();
"""


def _node(tmp_path, js, *args):
    f = tmp_path / "t.js"
    f.write_text(js, encoding="utf-8")
    return subprocess.run([NODE, str(f), *args], capture_output=True, text=True, timeout=120)


def test_feed_rules_parsing_ranking_and_fetch_limits(tmp_path):
    r = _node(tmp_path, UNIT, str(D / "newsbay.js"))
    assert r.returncode == 0, r.stderr[-700:]
    o = json.loads(r.stdout)
    assert o["url"][0] is None and o["url"][9] is None and all(o["url"][i] for i in range(1, 9))          # https only, no credentials, no secret-looking query, a real domain, short
    assert o["name"] == "旅の記録" or o["name"].startswith("旅の記録") and "\x07" not in o["name"]
    assert o["terms"] == "personal" and o["add"][0] and o["add"][1] and o["add"][2] == "unchecked" and "12" in o["full"] and o["removed"] == 0
    titles = [i[0] for i in o["items"]]
    assert titles == ["京都を歩く旅 x", "Ballet season & opera opens ♫", "Stock prices"]                  # tags stripped, entities decoded; bad, credentialed and empty items dropped
    assert o["items"][0][1] == "https://e.test/a?x=1&y=2" and o["items"][0][2] == "2026-12-14" and o["items"][0][3] == ["Travel"] and o["noBody"] is True
    assert o["rank"] == [["Ballet seaso", ["music"], 1], ["京都を歩く旅 x", ["travel"], 1], ["Stock prices", [], 0]] and o["rankMusicOnly"] == [1, 0, 0]       # equal scores: newest first
    assert o["atom"] == [["Road trip", "https://e.test/z", "2026-12-01", ["travel"]]] and o["cap"] == 100
    assert all(o["badFeed"])
    assert o["guard"] == [True, False, 800, True, False, True]
    assert o["f1"] == 3 and o["init"] == ["omit", "no-referrer", "follow"] and "wait" in o["again"] and o["later"] == 3
    assert "500" in o["e500"] and "paste the feed text" in o["cors"] and "in time" in o["timeout"] and "1 MB" in o["size"] and "https" in o["badUrl"]


PAGE_JS = r"""
const {chromium} = require('playwright');
(async () => {
  const b = await chromium.launch(); const errs = [], outside = [];
  const p = await b.newPage({viewport: {width: 1280, height: 900}}); p.on('pageerror', e => errs.push(e.message)); p.on('dialog', d => { errs.push('dialog'); d.dismiss(); });
  await p.route(/^https?:\/\//, r => { const u = r.request().url(); if (!/fonts\.(googleapis|gstatic)\.com/.test(u)) outside.push(u); r.abort(); });
  await p.goto('file://' + process.argv[2], {waitUntil: 'domcontentloaded'});
  const r = {};
  await p.click('#pageList [data-go="sonnet://news/"]'); r.crumb = await p.textContent('#crumb'); r.empty = await p.textContent('#nwFeeds'); r.outsideOnLoad = outside.length;
  await p.fill('#nwUrl', 'http://insecure.example/feed'); await p.click('#nwAdd button'); r.http = await p.textContent('#nwMsg');
  await p.fill('#nwUrl', 'https://feed.example/rss?token=abc'); await p.click('#nwAdd button'); r.secret = await p.textContent('#nwMsg');
  await p.fill('#nwUrl', 'https://feed.example/rss'); await p.fill('#nwName', '旅と音楽'); await p.selectOption('#nwTerms', 'personal'); await p.click('#nwAdd button');
  r.feeds = await p.textContent('#nwFeeds'); r.outsideAfterAdd = outside.length;
  await p.click('[data-get="0"]'); await p.waitForFunction(() => document.getElementById('nwMsg').textContent.startsWith('NG')); r.blocked = await p.textContent('#nwMsg'); r.outsideAfterGet = outside.slice();
  await p.click('[data-get="0"]'); await p.waitForTimeout(100); r.second = await p.textContent('#nwMsg');
  const rss = `<rss version="2.0"><channel><item><title>&lt;img src=x onerror=alert(1)&gt; Stock</title><link>https://e.test/c</link><pubDate>Wed, 16 Dec 2026 09:00:00 GMT</pubDate></item>
    <item><title>東京から京都へ 旅の記録</title><link>https://e.test/a</link><pubDate>Mon, 14 Dec 2026 10:00:00 GMT</pubDate></item>
    <item><title>Orchestra concert</title><link>https://e.test/b</link><pubDate>Tue, 15 Dec 2026 09:00:00 GMT</pubDate></item></channel></rss>`;
  await p.click('#nwPaste', {force: true}).catch(() => {}); await p.click('details.panel summary'); await p.fill('#nwPaste', rss); await p.fill('#nwPasteName', '貼り付けテスト'); await p.click('#nwPasteGo');
  r.items = await p.$$eval('#nwItems li', l => l.map(x => x.textContent)); r.links = await p.$$eval('#nwItems a', a => a.map(x => [x.getAttribute('href'), x.rel, x.target]));
  r.imgs = await p.$$eval('#nwItems img', x => x.length); r.msg = await p.textContent('#nwMsg');
  await p.uncheck('#nwTravel'); await p.uncheck('#nwMusic'); r.byDate = await p.$$eval('#nwItems a', a => a.map(x => x.textContent.slice(0, 12)));
  await p.click('#pageList [data-go="sonnet://home/"]'); await p.click('#pageList [data-go="sonnet://news/"]'); r.kept = await p.textContent('#nwFeeds'); r.stored = await p.evaluate(() => localStorage.getItem('sonnet.newsfeeds'));
  await p.click('[data-del="0"]'); r.afterDel = await p.textContent('#nwFeeds');
  await p.fill('#addr', 'ニュース'); await p.press('#addr', 'Enter'); r.searchHit = await p.textContent('#nsOut');
  r.outside = outside; r.errs = errs; console.log(JSON.stringify(r)); await b.close();
})().catch(e => { console.error(e.message); process.exit(3); });
"""


def test_news_page_only_fetches_on_click_and_shows_text_only(tmp_path):
    r = _node(tmp_path, PAGE_JS, str(D / "index.html"))
    if "Cannot find module" in r.stderr:
        pytest.skip("playwright not available")
    assert r.returncode == 0, r.stderr[-700:]
    o = json.loads(r.stdout)
    assert o["errs"] == [] and o["crumb"] == "ニュース" and "まだありません" in o["empty"]
    assert o["outsideOnLoad"] == 0 and o["outsideAfterAdd"] == 0                                    # nothing is requested on load or when a feed is added
    assert o["http"].startswith("NG") and o["secret"].startswith("NG") and "旅と音楽" in o["feeds"] and "個人利用" in o["feeds"]
    assert o["outsideAfterGet"] == ["https://feed.example/rss"] and o["blocked"].startswith("NG") and "paste the feed text" in o["blocked"]
    assert "wait" in o["second"]                                                                      # a second press within 15 minutes is refused and sends nothing
    assert len(o["outside"]) == 1 and o["imgs"] == 0 and o["msg"] == "3 件"
    assert o["items"][0].startswith("Orchestra") and o["items"][1].startswith("東京から京都へ") and o["items"][2].startswith("Stock") and "onerror" not in " ".join(o["items"])           # travel and music first; markup in a title is stripped, never run
    assert all(a[1] == "noopener noreferrer" and a[2] == "_blank" for a in o["links"]) and [a[0] for a in o["links"]][:2] == ["https://e.test/b", "https://e.test/a"]
    assert o["byDate"][0].startswith("Stock")                                                         # with both topics off, plain newest-first
    assert "旅と音楽" in o["kept"] and "token" not in o["stored"] and "feed.example/rss" in o["stored"] and "まだありません" in o["afterDel"]
