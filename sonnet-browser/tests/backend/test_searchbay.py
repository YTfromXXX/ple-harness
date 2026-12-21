"""Search bays for the Sonnet browser map: URL builders, notation pairs, reserved bays, and no outside request from the page."""

import json
import shutil
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
MOD = REPO / "desktop" / "sonnet" / "searchbay.js"
PAGE = REPO / "desktop" / "sonnet" / "index.html"
NODE = shutil.which("node")
pytestmark = pytest.mark.skipif(not NODE, reason="node not installed")

UNIT = r"""
const S = require(process.argv[2]); const out = {}; const t = (f) => { try { f(); return null; } catch (e) { return e.message; } };
const tok = "pk." + "a".repeat(30);
out.pairs = S.NOTATIONS.map(n => [n.id, n.pair.kind, n.pair.left, n.pair.right]);
out.geo = S.PROVIDERS.mapbox.geocode("東京駅", tok).url; out.geoRed = S.redact(out.geo);
out.route = S.PROVIDERS.mapbox.route([139.7671, 35.6812], [139.6496, 35.7056], tok).url;
out.air = S.PROVIDERS.purpleair.sensors([139.5, 35.8], [139.9, 35.5]);
out.bad = {
  sk: t(() => S.PROVIDERS.mapbox.geocode("x", "sk." + "a".repeat(30))), shortTok: t(() => S.PROVIDERS.mapbox.geocode("x", "pk.short")), empty: t(() => S.PROVIDERS.mapbox.geocode("  ", tok)),
  ctl: t(() => S.PROVIDERS.mapbox.geocode("a\nb", tok)), long: t(() => S.PROVIDERS.mapbox.geocode("x".repeat(257), tok)), lat: t(() => S.PROVIDERS.mapbox.route([0, 91], [0, 0], tok)),
  nan: t(() => S.PROVIDERS.mapbox.route([NaN, 0], [0, 0], tok)), box: t(() => S.PROVIDERS.purpleair.sensors([139.9, 35.5], [139.5, 35.8])),
  field: t(() => S.PROVIDERS.purpleair.sensors([139.5, 35.8], [139.9, 35.5], ["a,b"])), nofields: t(() => S.PROVIDERS.purpleair.sensors([139.5, 35.8], [139.9, 35.5], [])),
  pair: t(() => S.pair("no pair here")), pairNum: t(() => S.pair(5)), cross: t(() => S.crossWire(S.pair("(API-A to URL B):(API-A to URL A)"))), cross2: t(() => S.crossWire(S.pair("(x):(y)"))),
};
out.cross = S.crossWire(S.NOTATIONS[2].pair);
out.slots0 = S.slots();
out.regBad = [t(() => S.register("nope", {})), t(() => S.register("shopping", {})), t(() => S.register("shopping", { name: "x", host: "localhost", keyIn: "none", build() {} })),
  t(() => S.register("shopping", { name: "x", host: "shop.example.com", keyIn: "cookie", build() {} }))];
out.regOk = S.register("shopping", { name: "demo-shop", host: "shop.example.com", keyIn: "header", build() { return {}; } });
out.regTwice = t(() => S.register("shopping", { name: "y", host: "shop2.example.com", keyIn: "none", build() {} }));
out.slots1 = S.slots();
out.host = [S.hostOk(out.geo, "api.mapbox.com"), S.hostOk("http://api.mapbox.com/x", "api.mapbox.com"), S.hostOk("https://api.mapbox.com.evil.test/x", "api.mapbox.com"), S.hostOk("nonsense", "x")];
console.log(JSON.stringify(out));
"""


def _run(tmp_path, js, *args):
    f = tmp_path / "t.js"
    f.write_text(js, encoding="utf-8")
    r = subprocess.run([NODE, str(f), *args], capture_output=True, text=True, timeout=120)
    return r


def test_builders_pairs_and_reserved_bays(tmp_path):
    r = _run(tmp_path, UNIT, str(MOD))
    assert r.returncode == 0, r.stderr[-500:]
    o = json.loads(r.stdout)
    assert o["pairs"] == [
        ["chartui-search", None, "IF:MENTE(MetaのSAM 3（Segment Anything Model 3）)", '"placeholder"'],
        ["mente-device", None, ".ChartUI", "retest or main(API)"],
        ["sonnet-browser", None, "API-A to URL B", "API-B to URL A"],
        ["greeting-io", "string", '"ありがとうございます"', '"おはようございます"'],
    ]
    assert o["geo"].startswith("https://api.mapbox.com/search/geocode/v6/forward?q=%E6%9D%B1%E4%BA%AC%E9%A7%85&limit=5&language=ja&access_token=pk.")
    assert "pk.aaaa" not in o["geoRed"] and o["geoRed"].endswith("access_token=pk.••••")
    assert o["route"].startswith("https://api.mapbox.com/directions/v5/mapbox/driving/139.7671,35.6812;139.6496,35.7056?geometries=geojson")
    assert o["air"]["url"].startswith("https://api.purpleair.com/v1/sensors?fields=pm2.5_60minute") and "nwlng=139.5&nwlat=35.8&selng=139.9&selat=35.5" in o["air"]["url"]
    assert list(o["air"]["headers"]) == ["X-API-KEY"] and "key" in o["air"]["headers"]["X-API-KEY"] and "access_token" not in o["air"]["url"]    # the key goes in a header, never in the URL
    assert all(v for v in o["bad"].values())                                           # every bad input was refused with a message
    assert o["cross"] == [{"from": "API-A", "to": "URL B"}, {"from": "API-B", "to": "URL A"}]
    assert o["slots0"] == [{"slot": "shopping", "status": "reserved", "provider": None}, {"slot": "sports_travel", "status": "reserved", "provider": None}, {"slot": "news_music", "status": "reserved", "provider": None}]
    assert all(o["regBad"]) and o["regOk"] == "shopping" and "taken" in o["regTwice"]
    assert o["slots1"][0] == {"slot": "shopping", "status": "taken", "provider": "demo-shop"} and o["slots1"][1]["status"] == "reserved" and o["slots1"][2]["slot"] == "news_music"
    assert o["host"] == [True, False, False, False]


PAGE_JS = r"""
const {chromium} = require('playwright');
(async () => {
  const b = await chromium.launch(); const errs = [], outside = [];
  const p = await b.newPage({viewport: {width: 1280, height: 900}}); p.on('pageerror', e => errs.push(e.message));
  await p.route(/^https?:\/\//, r => { const u = r.request().url(); if (!/fonts\.(googleapis|gstatic)\.com/.test(u)) outside.push(u); r.abort(); });
  await p.goto('file://' + process.argv[2], {waitUntil: 'domcontentloaded'});
  await p.click('#pageList [data-go="sonnet://carnav/map"]');
  const r = {};
  r.items = await p.$$eval('#bayList li', l => l.length);
  r.listText = await p.textContent('#bayList');
  await p.click('#bayPanel summary');
  await p.fill('#sbQuery', '<b>東京駅</b>'); await p.fill('#sbToken', 'pk.' + 'a'.repeat(30)); await p.click('#sbGeo');
  r.geo = await p.textContent('#sbOut'); r.geoHtml = await p.$$eval('#sbOut b', x => x.length);
  await p.fill('#sbToken', 'sk.nope'); await p.click('#sbGeo'); r.sk = await p.textContent('#sbOut');
  await p.click('#sbAir'); r.air = await p.textContent('#sbOut');
  await p.fill('#sbNW', '139.9,35.5'); await p.click('#sbAir'); r.badBox = await p.textContent('#sbOut');
  r.slots = await p.$$eval('#bayPanel p.note', n => n[n.length - 1].textContent);
  r.tokenStored = await p.evaluate(() => JSON.stringify([localStorage, sessionStorage]).includes('pk.'));
  r.outside = outside; r.errs = errs; console.log(JSON.stringify(r)); await b.close();
})().catch(e => { console.error(e.message); process.exit(3); });
"""


def test_map_page_bay_panel_makes_no_request_and_stores_no_key(tmp_path):
    r = _run(tmp_path, PAGE_JS, str(PAGE))
    if "Cannot find module" in r.stderr:
        pytest.skip("playwright not available")
    assert r.returncode == 0, r.stderr[-600:]
    o = json.loads(r.stdout)
    assert o["errs"] == [] and o["outside"] == [] and o["items"] == 4 and "(API-A to URL B):(API-B to URL A)" in o["listText"]
    assert o["geo"].startswith("GET https://api.mapbox.com/search/geocode/v6/forward?q=") and "pk.••••" in o["geo"] and "aaaa" not in o["geo"] and o["geoHtml"] == 0
    assert o["sk"].startswith("NG") and "pk." in o["sk"]
    assert o["air"].startswith("GET https://api.purpleair.com/v1/sensors?") and "X-API-KEY" in o["air"] and o["badBox"].startswith("NG")
    assert "shopping" in o["slots"] and "sports_travel" in o["slots"] and "予約済み" in o["slots"] and o["tokenStored"] is False
