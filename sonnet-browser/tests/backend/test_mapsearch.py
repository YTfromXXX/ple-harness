"""Map search, spin orbit and net search layers of the Sonnet browser (all local, no network)."""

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
const M = require(process.argv[2]), N = require(process.argv[3]); const o = {}; const t = (f) => { try { f(); return null; } catch (e) { return e.message; } };
const T = M.find("東京駅")[0], A = M.find("名古屋駅")[0];
o.d = M.dist(T, A); o.dSym = M.dist(A, T) - o.d; o.dZero = M.dist(T, T); o.brg = M.bearing(T, A);
o.ends = [M.greatCircle(T, A, 8)[0], M.greatCircle(T, A, 8)[8]];
o.equator = M.dist({ lat: 0, lng: 0 }, { lat: 0, lng: 90 }); o.pole = M.dist({ lat: 90, lng: 0 }, { lat: -90, lng: 0 });
const gc = M.greatCircle(T, A, 64); o.gcEven = gc.map((p, i) => i ? M.dist(gc[i - 1], p) : 0).slice(1); o.mercRound = M.unmerc(M.merc(T));
o.parse = ["東京駅から愛知県上空の様な検索", "tokyo to nagoya", "名古屋", "大阪駅→京都駅"].map(q => M.parse(q));
o.parseBad = ["", "a\nb", "x".repeat(201), 5].map(q => t(() => M.parse(q)));
o.find = [M.find("愛知")[0].id, M.find("ＮＡＧＯＹＡ")[0].id, M.find("zzz").length, M.find("").length, M.find("名古")[0].id];
const s = M.search("東京駅から愛知県上空"); o.kind = s.kind; const r = s.route;
o.km = r.km; o.gap = r.gapKm; o.over = r.overhead; o.alt = [r.alt[0], r.alt[32], r.alt[64], r.maxAltM]; o.n = r.gc.length;
o.concRange = [r.concMin, r.concMax]; o.mass = r.massKg; o.massCheck = M.massKg(r.conc.map(() => 10), 100);
o.same = M.search("東京駅から東京駅").kind; o.missing = M.search("東京駅からどこか").missing; o.flat = M.search("tokyo to nagoya").route.maxAltM;
o.repeat = JSON.stringify(M.search("東京駅から愛知県上空").route.conc) === JSON.stringify(r.conc); o.other = JSON.stringify(M.search("東京駅から愛知県").route.conc) === JSON.stringify(r.conc);
o.badRoute = [t(() => M.route({ lat: 100, lng: 0 }, T)), t(() => M.route(T, A, { n: 4 })), t(() => M.route(T, A, { altM: 30000 }))];
o.svg = [M.planSvg(r).includes("polyline"), M.spinSvg(r).includes("spinDots"), M.orbitPoints(r, 0).length === 65];
o.pts0 = M.orbitPoints(r, 0)[1].y; o.pts1 = M.orbitPoints(r, 1.0)[1].y;
const pages = [["sonnet://carnav/map", "カーナビ地図", "carnav-map"], ["sonnet://keys/", "署名の鍵", "sigma2-keys"]];
o.rt = [N.route("東京駅から愛知県上空", pages).layer, N.route("地図", pages).layer, N.route("鍵", pages).result.map(h => h.id), N.route("zzzz", pages).layer, N.route("", pages).error, N.route("x".repeat(300), pages).error];
o.ls = ["https://example.com", "example.com/a", "sonnet://home/", "東京駅から愛知県", "two words", "localhost", "", "mailto:a@b.c"].map(x => N.looksLikeSearch(x));
o.layers = N.layerStatus().map(l => l.id + ":" + l.status);
console.log(JSON.stringify(o));
"""


def _node(tmp_path, js, *args):
    f = tmp_path / "t.js"
    f.write_text(js, encoding="utf-8")
    return subprocess.run([NODE, str(f), *args], capture_output=True, text=True, timeout=120)


def test_geometry_search_orbit_and_layers(tmp_path):
    r = _node(tmp_path, UNIT, str(D / "mapsearch.js"), str(D / "netsearch.js"))
    assert r.returncode == 0, r.stderr[-600:]
    o = json.loads(r.stdout)
    assert 260 < o["d"] < 275 and abs(o["dSym"]) < 1e-9 and o["dZero"] == 0 and 255 < o["brg"] < 262           # Tokyo Station to Nagoya Station, about 267 km, heading west-south-west
    assert o["ends"][0]["lat"] == pytest.approx(35.6812, abs=1e-6) and o["ends"][1]["lng"] == pytest.approx(136.8815, abs=1e-6)
    assert o["equator"] == pytest.approx(10007.54, abs=0.5) and o["pole"] == pytest.approx(20015.09, abs=1)         # a quarter and a half of the meridian
    assert max(o["gcEven"]) - min(o["gcEven"]) < 1e-6 and o["mercRound"]["lat"] == pytest.approx(35.6812, abs=1e-9)   # great-circle points are evenly spaced
    assert o["parse"][0] == {"from": "東京駅", "to": "愛知県", "overhead": True} and o["parse"][1] == {"from": "tokyo", "to": "nagoya", "overhead": False}
    assert o["parse"][2] == {"place": "名古屋", "overhead": False} and o["parse"][3]["from"] == "大阪駅" and all(o["parseBad"])
    assert o["find"] == ["aichi", "nagoya", 0, 0, "nagoya"]
    assert o["kind"] == "route" and 255 < o["km"] < 275 and 0.2 < o["gap"] < 3 and o["over"] is True and o["n"] == 65       # a flat straight line and the sphere differ by about a kilometre
    assert o["alt"] == [0, 10000, pytest.approx(0, abs=1e-6), 10000] and o["flat"] == 0
    assert 3 <= o["concRange"][0] < o["concRange"][1] <= 45 and o["massCheck"] == pytest.approx(1000) and 1000 < o["mass"] < 12000      # 10 ug/m3 over 100 km of a 1 km2 tube = 1000 kg
    assert o["same"] == "unresolved" and o["missing"] == ["どこか"] and o["repeat"] is True and o["other"] is False       # same query, same synthetic curve
    assert all(o["badRoute"]) and all(o["svg"]) and o["pts0"] != o["pts1"]
    assert o["rt"] == ["map", "pages", ["sigma2-keys"], None, "query must be 1..200 characters", "query must be 1..200 characters"]
    assert o["ls"] == [False, False, False, True, True, True, False, False]
    assert o["layers"] == ["map:on", "pages:on", "shopping:reserved", "sports_travel:reserved", "news_feeds:on", "mente:on", "chartui:on"]


MENTE_JS = r"""
const M = require(process.argv[2]); globalThis.MapSearch = M; const S = require(process.argv[3]), N = require(process.argv[4]); const o = {}; const bad = async (f) => { try { await f(); return null; } catch (e) { return e.message; } };
(async () => {
  o.layout = await S.layoutId(); o.fp = await S.fingerprint([0, 123, 1000, 0, 5, 50, 500, 999]);
  const route = M.search("東京駅から愛知県上空"), place = M.search("名古屋駅");
  const a = await S.annotate(route); o.vec = a.vector; o.fpRoute = a.fingerprint; o.cells = a.cells.length;
  o.place = (await S.annotate(place)).vector; o.noFlat = (await S.annotate(M.search("東京駅から愛知県"))).fingerprint !== a.fingerprint;
  o.rt = [await S.retest("東京駅から愛知県上空", M.search), await S.retest("東京駅から愛知県上空", M.search, a.fingerprint), await S.retest("東京駅から愛知県上空", M.search, "mv1:" + "0".repeat(16))];
  o.main = S.main();
  o.bad = [await bad(() => S.fingerprint([1, 2, 3])), await bad(() => S.fingerprint([0, 0, 0, 0, 0, 0, 0, 1001])), await bad(() => S.fingerprint([0, 0, 0, 0, 0, 0, 0, 0.5])), await bad(() => S.vectorOf(M.search("東京駅からどこか"))),
    await bad(() => S.retest("東京駅から愛知県", M.search, "nope")), await bad(() => S.fingerprint(null))];
  const nr = N.route("東京駅から愛知県上空", []); const w = await N.withMente(nr, S);
  o.wrap = [w.layer, w.mente.fingerprint === a.fingerprint, (await N.withMente(N.route("zzz", []), S)).mente === undefined, (await N.withMente({ layer: "pages", result: [] }, S)).mente === undefined];
  console.log(JSON.stringify(o));
})();
"""


def test_mente_search_vector_fingerprint_retest_and_python_agreement(tmp_path):
    r = _node(tmp_path, MENTE_JS, str(D / "mapsearch.js"), str(D / "mentesearch.js"), str(D / "netsearch.js"))
    assert r.returncode == 0, r.stderr[-600:]
    o = json.loads(r.stdout)
    import sys
    sys.path.insert(0, str(REPO))
    from cure_oracle.qpu_lego import layout as L
    spec = L.uniform("search-device", 1, 64, 8)                                       # the Python plan the browser twin follows
    assert o["layout"] == L.layout_id(spec) and o["fp"] == L.mente_commit(spec, [p / 1000 for p in [0, 123, 1000, 0, 5, 50, 500, 999]])
    assert o["fpRoute"] == L.mente_commit(spec, [p / 1000 for p in o["vec"]])
    assert len(o["vec"]) == 8 == o["cells"] and all(0 <= v <= 1000 for v in o["vec"]) and o["vec"][3] == 500 and o["place"][2:] == [0] * 6 and o["noFlat"] is True
    assert o["rt"][0]["repeatable"] is True and "matches" not in o["rt"][0] and o["rt"][1]["matches"] is True and o["rt"][2]["matches"] is False
    assert o["main"] == {"mode": "main", "connected": False, "note": "the API path is not connected; nothing was sent"}
    assert all(o["bad"]) and o["wrap"] == ["map", True, True, True]
    # the fingerprint is accepted by the login code like any other MENTE fingerprint
    import importlib.util
    sp = importlib.util.spec_from_file_location("slots", REPO / "kaggle/lego_circuit/slots.py")
    sl = importlib.util.module_from_spec(sp)
    sp.loader.exec_module(sl)
    assert sl.rolling_code("secret", 5, o["fpRoute"]) != sl.rolling_code("secret", 5, o["fp"]) and sl.check_code("secret", sl.rolling_code("secret", 5, o["fpRoute"]), 5 * sl.TICK, mente=o["fpRoute"])


PAGE_JS = r"""
const {chromium} = require('playwright');
(async () => {
  const b = await chromium.launch(); const errs = [], outside = [];
  const p = await b.newPage({viewport: {width: 1280, height: 900}}); p.on('pageerror', e => errs.push(e.message));
  await p.route(/^https?:\/\//, r => { const u = r.request().url(); if (!/fonts\.(googleapis|gstatic)\.com/.test(u)) outside.push(u); r.abort(); });
  await p.goto('file://' + process.argv[2], {waitUntil: 'domcontentloaded'});
  const r = {};
  await p.click('#pageList [data-go="sonnet://carnav/map"]');
  await p.fill('#msQ', '東京駅から愛知県上空'); await p.click('#msForm button');
  r.summary = await p.textContent('#msOut'); r.plan = await p.$$eval('#planSvg polyline', x => x.length); r.spin = await p.$$eval('#spinSvg circle', x => x.length);
  const a = await p.getAttribute('#spinLine', 'points'); await p.waitForTimeout(400); r.spinMoves = a !== await p.getAttribute('#spinLine', 'points');
  await p.fill('#msQ', 'ありえない場所から愛知県'); await p.click('#msForm button'); r.unresolved = await p.textContent('#msOut');
  await p.fill('#addr', '東京駅から愛知県上空'); await p.press('#addr', 'Enter');
  r.crumb = await p.textContent('#crumb'); r.nsOut = await p.textContent('#nsOut'); r.layers = await p.textContent('#nsLayers');
  r.fp = await p.textContent('#nsFp'); r.mentePanel = await p.textContent('#nsOut');
  await p.click('#nsRetest'); r.retest = await p.textContent('#nsMenteOut');
  await p.fill('#nsExpect', r.fp); await p.click('#nsRetest'); r.retestOk = await p.textContent('#nsMenteOut');
  await p.fill('#nsExpect', 'mv1:0000000000000000'); await p.click('#nsRetest'); r.retestBad = await p.textContent('#nsMenteOut');
  await p.fill('#nsExpect', 'bad'); await p.click('#nsRetest'); r.retestErr = await p.textContent('#nsMenteOut');
  await p.click('#nsMain'); r.main = await p.textContent('#nsMenteOut');
  await p.click('#nsOpenMap'); await p.waitForTimeout(100); r.crumb2 = await p.textContent('#crumb'); r.mapAuto = (await p.textContent('#msOut')).includes('大圏距離');
  await p.click('#pageList [data-go="sonnet://search/"]'); await p.fill('#nsQ', '鍵'); await p.click('#nsForm button'); r.pages = await p.textContent('#nsOut');
  await p.fill('#nsQ', 'zzzz'); await p.click('#nsForm button'); r.none = await p.textContent('#nsOut');
  await p.fill('#addr', 'sonnet://home/'); await p.press('#addr', 'Enter'); r.crumbHome = await p.textContent('#crumb');
  r.outside = outside; r.errs = errs; console.log(JSON.stringify(r)); await b.close();
})().catch(e => { console.error(e.message); process.exit(3); });
"""


def test_browser_pages_route_and_draw_without_outside_requests(tmp_path):
    r = _node(tmp_path, PAGE_JS, str(D / "index.html"))
    if "Cannot find module" in r.stderr:
        pytest.skip("playwright not available")
    assert r.returncode == 0, r.stderr[-600:]
    o = json.loads(r.stdout)
    assert o["errs"] == [] and o["outside"] == []
    assert "東京駅" in o["summary"] and "愛知県" in o["summary"] and "大圏距離" in o["summary"] and "合成" in o["summary"] and o["plan"] == 4 and o["spin"] == 65 and o["spinMoves"] is True
    assert "見つかりません" in o["unresolved"]
    assert o["crumb"] == "検索" and "地図の検索装置" in o["nsOut"] and "ChartUI 検索装置" in o["layers"] and "予約済み" in o["layers"]
    assert o["crumb2"] == "カーナビ地図" and o["mapAuto"] is True
    assert o["fp"].startswith("mv1:") and len(o["fp"]) == 20 and "distance" in o["mentePanel"] and "search-device:" in o["mentePanel"]
    assert "同じ指紋が再現" in o["retest"] and "一致" in o["retestOk"] and "不一致" in o["retestBad"] and o["retestErr"].startswith("NG") and "not connected" in o["main"]
    assert "稼働" in o["layers"] and "停止" not in o["layers"]
    assert "署名の鍵" in o["pages"] and "見つかりません" in o["none"] and o["crumbHome"] == "ホーム"


CHARTUI_JS = r"""
const D = process.argv[2]; globalThis.MapSearch = require(D + "mapsearch.js"); globalThis.MenteSearch = require(D + "mentesearch.js"); const C = require(D + "chartui.js"); const o = {};
const t = (f) => { try { f(); return null; } catch (e) { return e.message; } };
const r = C.run("penguin"); o.frames = r.frames.map(f => ({ comps: f.components, tracks: Object.fromEntries(Object.entries(f.tracks).map(([k, v]) => [k, { n: v.pixels, hint: v.hint, sk: v.points.skeleton, ep: v.points.epidermis }])) }));
o.oc = C.run("ocarina").frames[0].tracks[0].points.epidermis; o.ocHint = C.run("ocarina").frames[0].tracks[0].hint;
o.parse = ["ペンギン 骨格", "penguin skeleton", "(ペンギン) 表皮(3)", "「ペンギン」 骨格(19) 表皮(3)", "オカリナ 骨格"].map(q => C.parse(q));
o.parseBad = ["", "ペンギン", "ペンギン 色", "犬 骨格", "a\nb", "x".repeat(81), 5].map(q => t(() => C.parse(q)));
o.sam3 = t(() => C.run("penguin", "sam3")); o.unknown = t(() => C.run("penguin", "x"));
o.rc = [t(() => C.points([1000, 1001])), C.pyRound(2.5), C.pyRound(3.5), C.pyRound(0.4), C.pyRound(-0.5)];
o.hints = { line: C.fikuHint({ skeleton: [[0, 0], [255, 10]], epidermis: [[0, 5]] }), circle: C.fikuHint({ skeleton: [[0, 50], [100, 50], [50, 0]], epidermis: [[50, 100]] }) };
(async () => {
  const a = await C.retest("penguin"), b = await C.retest("penguin", a.fingerprint), c = await C.retest("penguin", "mv1:" + "0".repeat(16));
  o.rt = [a.fingerprint, a.repeatable, b.matches, c.matches, a.vector.length, a.cells.length]; o.rtBad = await C.retest("penguin", "bad").catch(e => e.message);
  o.layer = a.fingerprint === (await MenteSearch.fingerprint(a.vector, C.LAYOUT));
  console.log(JSON.stringify(o));
})();
"""


def test_chartui_port_matches_python_and_parses_two_words(tmp_path):
    r = _node(tmp_path, CHARTUI_JS, str(D) + "/")
    assert r.returncode == 0, r.stderr[-600:]
    o = json.loads(r.stdout)
    import sys
    sys.path.insert(0, str(REPO))
    from cure_oracle.qpu_lego import layout as L
    from cure_oracle.qpu_lego import silhouette as S
    tr = S.Tracker()
    for t, f in enumerate(o["frames"]):                                           # every frame, every track: identical points, pixel counts and hints
        py = tr.step(S.scene(t), "penguin")
        assert f["comps"] == len(S.components(S.scene(t)["labels"])) and sorted(f["tracks"], key=int) == [str(k) for k in sorted(py)]
        for tid, m in py.items():
            p = S.points(m)
            assert f["tracks"][str(tid)]["sk"] == p["skeleton"] and f["tracks"][str(tid)]["ep"] == p["epidermis"] and f["tracks"][str(tid)]["n"] == len(m)
            assert f["tracks"][str(tid)]["hint"] == S.fiku_hint(p)
    oc = S.points(S.Mask(S.ocarina(24, 20)))
    assert o["oc"] == oc["epidermis"] and o["ocHint"] == S.fiku_hint(oc)
    assert [x["part"] for x in o["parse"]] == ["skeleton", "skeleton", "epidermis", "both", "skeleton"] and [x["object"] for x in o["parse"]][-1] == "ocarina"
    assert all(o["parseBad"]) and "sam3 is not connected" in o["sam3"] and o["unknown"] == "unknown segmenter" and "too small" in o["rc"][0]
    assert o["rc"][1:] == [2, 4, 0, 0] and o["hints"] == {"line": S.fiku_hint({"skeleton": [[0, 0], [255, 10]], "epidermis": [[0, 5]]}), "circle": S.fiku_hint({"skeleton": [[0, 50], [100, 50], [50, 0]], "epidermis": [[50, 100]]})} == {"line": "LINE", "circle": "CIRCLE"}                      # halves round to even, as Python does
    fp, rep, ok, bad, nv, nc = o["rt"]
    spec = L.uniform("penguin-orbit", 1, 64, 8)
    assert rep is True and ok is True and bad is False and nv == nc == 8 and o["layer"] is True and "mv1:" in o["rtBad"] or "expected" in o["rtBad"]
    assert fp.startswith("mv1:") and len(fp) == 20 and fp == L.mente_commit(spec, [p / 1000 for p in _vec(tmp_path)])


def _vec(tmp_path):
    r = _node(tmp_path, """const D = process.argv[2]; globalThis.MapSearch = require(D + "mapsearch.js"); globalThis.MenteSearch = require(D + "mentesearch.js"); const C = require(D + "chartui.js");
      (async () => console.log(JSON.stringify((await C.retest("penguin")).vector)))();""", str(D) + "/")
    return json.loads(r.stdout)


PAPER_JS = r"""
const D = process.argv[2]; globalThis.MapSearch = require(D + "mapsearch.js"); globalThis.MenteSearch = require(D + "mentesearch.js"); globalThis.ChartUI = require(D + "chartui.js");
require(D + "sigma2.js"); const P = require(D + "paperframe.js"); const o = {}; const bad = async (f) => { try { await f(); return null; } catch (e) { return e.message; } };
(async () => {
  const mk = () => new P.Paper({ clock: () => 1800000000 }); const ka = await Sigma2.generate(), kb = await Sigma2.generate(), kc = await Sigma2.generate();
  const p = mk();
  o.early = [await bad(() => p.symbols()), await bad(() => p.buildFrame()), await bad(() => p.sign("A", ka)), await bad(() => p.addKnowledge("x"))];
  o.lookBad = [await bad(() => p.look("犬 骨格")), await bad(() => p.look("ペンギン")), p.state];
  await p.look("ペンギン 骨格(19) 表皮(3)"); o.afterLook = p.state; o.lookAgain = await bad(() => p.look("ペンギン 骨格"));
  o.symBad = await bad(() => p.symbols("zzzz"));
  const d = await p.symbols(); o.dual = d; o.afterSym = p.state;
  o.kn = [await bad(() => p.addKnowledge("")), await bad(() => p.addKnowledge("x".repeat(121))), await bad(() => p.addKnowledge("a\nb"))];
  for (let i = 0; i < 8; i++) p.addKnowledge("知識 " + i); o.knFull = await bad(() => p.addKnowledge("九つ目"));
  const f = await p.buildFrame(); o.frame = f;
  await p.sign("A", ka); o.afterA = p.state; o.sameTwice = await bad(async () => { await p.sign("B", ka); }); o.stillFrame = p.state;
  const sigA = p.sigs.A; await p.sign("B", kb); o.afterB = p.state; o.sigs = [p.sigs.A, p.sigs.B]; o.lines = p.lines.map(l => l.who + ":" + l.text); o.history = p.history.map(h => h.from + ">" + h.to);
  o.lateEdit = await bad(() => p.addKnowledge("遅い"));
  o.ver = [(await P.verify(f, o.sigs)).valid, (await P.verify(f, [o.sigs[0], o.sigs[0]])).valid, (await P.verify(Object.assign({}, f, { hint: "LINE" }), o.sigs)).valid, (await P.verify(f, o.sigs, [await Sigma2.keyId(ka.public)])).valid, (await P.verify(f, ["s2:bad:bad", o.sigs[1]])).valid];
  o.canon = P.canon(f); o.msgPrefix = "paperframe/1 sigma2\0";
  o.render = [P.render("{object}の{part}", { object: "ペンギン", part: "骨格" }), await bad(() => P.render("{secret}", {})), await bad(() => P.render("{n", { n: 1 })), await bad(() => P.render("x".repeat(121), {}))];
  o.sym = [P.symbolSearch("knot").map(h => h.id), P.symbolSearch("接触").map(h => h.id), P.symbolSearch("rare").length, P.symbolSearch("pt").map(h => h.id), await bad(() => P.symbolSearch(""))];
  console.log(JSON.stringify(o));
})();
"""


def test_paper_frame_transitions_signatures_and_python_verification(tmp_path):
    r = _node(tmp_path, PAPER_JS, str(D) + "/")
    assert r.returncode == 0, r.stderr[-800:]
    o = json.loads(r.stdout)
    assert all(o["early"]) and all(o["lookBad"][:2]) and o["lookBad"][2] == "look"            # steps out of order or bad queries change nothing
    assert o["afterLook"] == "symbols" and o["lookAgain"] and o["symBad"] and o["afterSym"] == "frame"
    assert o["dual"]["query"] == "knot" and o["dual"]["suggested"] is True and [h["id"] for h in o["dual"]["hits"]] == ["KNOT"] and o["dual"]["pair"].startswith("md1:")
    assert all(o["kn"]) and "8" in o["knFull"]
    assert o["afterA"] == "frame" and o["sameTwice"] and o["stillFrame"] == "frame" and o["afterB"] == "signed"       # the same key cannot be both scientists
    assert o["history"] == ["look>symbols", "symbols>frame", "frame>signed"] and o["lateEdit"] and len(o["lines"]) == 8
    assert o["ver"] == [2, 1, 0, 1, 1]
    f = o["frame"]
    assert f["format"] == "paperframe/1" and f["knowledge"] == [f"知識 {i}" for i in range(8)] and f["topic"] == {"object": "penguin", "part": "both"} and f["orbit"]["repeatable"] is True
    assert o["render"][0] == "ペンギンの骨格" and all(o["render"][1:]) and o["sym"][0] == ["KNOT"] and o["sym"][1] == ["KNOT"] and o["sym"][3] == ["Pt"] and o["sym"][4]
    # the scientists' signatures verify in Python, over the same bytes
    import sys
    sys.path.insert(0, str(REPO))
    from ppc_sdk import sigma2
    msg = (o["msgPrefix"] + o["canon"]).encode("utf-8")
    assert json.dumps(f, sort_keys=True, separators=(",", ":"), ensure_ascii=False) == o["canon"]
    ids = set()
    for s in o["sigs"]:
        pub, sig = sigma2.parse(s)
        assert sigma2.verify_bytes(pub, sig, msg)
        assert not sigma2.verify_bytes(pub, sig, msg + b"x")
        ids.add(sigma2.key_id(pub))
    assert len(ids) == 2


PAPER_PAGE_JS = r"""
const {chromium} = require('playwright');
(async () => {
  const b = await chromium.launch(); const errs = [], outside = [];
  const p = await b.newPage({viewport: {width: 1280, height: 900}}); p.on('pageerror', e => errs.push(e.message));
  await p.route(/^https?:\/\//, r => { const u = r.request().url(); if (!/fonts\.(googleapis|gstatic)\.com/.test(u)) outside.push(u); r.abort(); });
  await p.goto('file://' + process.argv[2], {waitUntil: 'domcontentloaded'});
  const r = {};
  await p.click('#pageList [data-go="sonnet://carnav/map"]');
  await p.fill('#msQ', '東京駅から愛知県上空'); await p.click('#msForm button'); await p.waitForSelector('#msMente:not(:empty)'); r.mapFp = await p.textContent('#msMente');
  await p.fill('#msQ', '名古屋駅'); await p.click('#msForm button'); await p.waitForSelector('#msMente:not(:empty)'); r.placeFp = await p.textContent('#msMente');
  await p.fill('#addr', 'ペンギン 骨格'); await p.press('#addr', 'Enter'); r.search = await p.textContent('#nsOut');
  await p.click('#nsOpenPaper'); await p.waitForSelector('#ppSvg'); r.crumb = await p.textContent('#crumb'); r.dots = await p.$$eval('#ppSvg circle', c => c.length);
  r.q = await p.inputValue('#ppQ'); r.sym0 = await p.$eval('#ppSym button', x => x.disabled); r.sign0 = await p.$eval('#ppSignA', x => x.disabled);
  await p.click('#ppSym button'); await p.waitForSelector('#ppSymOut .panel'); r.dual = await p.textContent('#ppSymOut');
  r.frame0 = await p.textContent('#ppFrame'); await p.fill('#ppK', '<b>接触のとき骨格点は重ならない</b>'); await p.click('#ppKn button');
  r.knowledge = await p.textContent('#ppFrame'); r.boldInjected = await p.$$eval('#ppFrame b, #ppLines b b', x => x.length);
  await p.click('#ppSignA'); r.msgA = await p.textContent('#ppMsg'); r.stepA = await p.$eval('#ppSteps [data-st="frame"]', x => x.style.fontWeight);
  await p.click('#ppSignB'); r.msgB = await p.textContent('#ppMsg'); r.final = await p.textContent('#ppFrame'); r.lines = await p.$$eval('#ppLines li', l => l.length);
  r.stepEnd = await p.$eval('#ppSteps [data-st="signed"]', x => x.style.fontWeight); r.btnLocked = await p.$eval('#ppSignA', x => x.disabled);
  await p.click('#ppReset'); r.afterReset = await p.$$eval('#ppLines li', l => l.length);
  await p.fill('#ppQ', '犬 骨格'); await p.click('#ppLook button'); r.bad = await p.textContent('#ppMsg');
  await p.click('#pageList [data-go="sonnet://search/"]'); r.layers = await p.textContent('#nsLayers');
  r.outside = outside; r.errs = errs; console.log(JSON.stringify(r)); await b.close();
})().catch(e => { console.error(e.message); process.exit(3); });
"""


def test_paper_page_flow_and_map_fingerprint(tmp_path):
    r = _node(tmp_path, PAPER_PAGE_JS, str(D / "index.html"))
    if "Cannot find module" in r.stderr:
        pytest.skip("playwright not available")
    assert r.returncode == 0, r.stderr[-700:]
    o = json.loads(r.stdout)
    assert o["errs"] == [] and o["outside"] == []
    assert "search-device:" in o["mapFp"] and "mv1:be8aec9c20215228" in o["mapFp"] and "mv1:" in o["placeFp"]
    assert "ChartUI 検索装置が答えます" in o["search"] and "sam3" in o["search"] and o["crumb"] == "論文フレーム" and o["dots"] == 19 and o["q"] == "ペンギン 骨格"
    assert o["sym0"] is False and o["sign0"] is True and "KNOT" in o["dual"] and "md1:" in o["dual"] and "paperframe/1" in o["frame0"]
    assert "接触のとき骨格点は重ならない" in o["knowledge"] and o["boldInjected"] == 0                      # the scientist's text is shown as text, never as markup
    assert "1/2" in o["msgA"] and o["stepA"] == "700" and "2/2" in o["msgB"] and "2/2" in o["final"] and o["lines"] == 8 and o["stepEnd"] == "700" and o["btnLocked"] is True
    assert o["afterReset"] == 0 and o["bad"].startswith("NG") and "稼働" in o["layers"] and "news_feeds" in o["layers"]
