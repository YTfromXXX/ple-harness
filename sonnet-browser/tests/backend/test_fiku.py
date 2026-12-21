"""FIKU-A (Luna) and FIKU-B (Lenia Fairy): sigma coordinates, album parameters, gem colours and the face-off page."""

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
const D = process.argv[2]; globalThis.Albums = require(D + "albums.js"); globalThis.RemixAudio = require(D + "remixaudio.js"); globalThis.RemixPad = require(D + "remixpad.js");
const F = require(D + "fiku.js"), G = require(D + "gems.js"); const o = {}; const t = (f) => { try { f(); return null; } catch (e) { return e.message; } };
o.A = F.state("A"); o.B = F.state("B"); o.share = F.share(o.A, o.B); o.mom = [F.momentum(o.A.pad), F.momentum(o.B.pad)];
o.sigma = [F.sigma([0, 0, 0, 0, 0, 0, 0, 0]), F.sigma([1000, 0, 0, 0, 0, 1000, 0, 0]), F.sigma([500, 0, 0, 0, 0, 500, 0, 0]), F.sigma([71, 0, 0, 0, 0, 99, 0, 0])];
o.every = Albums.GENRES.map(g => ["A", "B"].map(s => F.state(s, g.id).cell)).flat();
o.bad = [t(() => F.sigma([1])), t(() => F.sigma([0, 0, 0, 0, 0, 1001, 0, 0])), t(() => F.state("C")), t(() => F.state("A", "nope")), t(() => F.sigma(null))];
o.zero = F.share({ pad: [0, 0, 0, 0, 0, 0, 0, 0] }, { pad: [0, 0, 0, 0, 0, 0, 0, 0] });
o.gems6 = [G.gemRed(), G.gemBlue(), G.gemGreen(), G.gemYellow(), G.gemPurple(), G.gemPink()].map(g => [g.name, g.base]);
o.cycle = [G.gem(0).name, G.gem(5).name, G.gem(6).name, G.gem(11).name, G.gem(12).name, G.gem(23).name]; o.lighter = G.gem(6).base !== G.gem(0).base && G.gem(12).base !== G.gem(6).base;
o.names = new Set(Array.from({ length: 24 }, (_, i) => G.gem(i).name)).size; o.hex = Array.from({ length: 24 }, (_, i) => /^#[0-9a-f]{6}$/i.test(G.gem(i).base) && /^#[0-9a-f]{6}$/i.test(G.gem(i).light) && /^#[0-9a-f]{6}$/i.test(G.gem(i).dark)).every(Boolean);
o.gbad = [t(() => G.gem(-1)), t(() => G.gem(1000)), t(() => G.gem(1.5)), t(() => G.gem("2"))]; o.grad = G.gradient(G.gemRed()).startsWith("radial-gradient(");
(async () => { o.fpA = await new RemixPad.Pad(o.A.pad).fingerprint(); o.fpB = await new RemixPad.Pad(o.B.pad).fingerprint(); console.log(JSON.stringify(o)); })();
"""


def _node(tmp_path, js, *args):
    f = tmp_path / "t.js"
    f.write_text(js, encoding="utf-8")
    return subprocess.run([NODE, str(f), *args], capture_output=True, text=True, timeout=120)


def test_fiku_values_gems_and_python_agreement(tmp_path):
    r = _node(tmp_path, UNIT, str(D) + "/")
    assert r.returncode == 0, r.stderr[-700:]
    o = json.loads(r.stdout)
    a, b = o["A"], o["B"]
    assert (a["name"], a["game"], a["albumId"], a["cell"], a["bpm"], a["seed"]) == ("Luna", "FAIRY_LIFE_GAME", "post-classical", "L_3_2", 72, 2026)
    assert (b["name"], b["game"], b["albumId"], b["cell"], b["bpm"], b["seed"]) == ("Lenia Fairy", "SPIRAL_FAIRY", "psytrance", "G_6_4", 145, 2027)
    assert a["album"] == "Sonnet-browser_Post-Classical_remix" and b["album"] == "Sonnet-browser_Psychedelic-Trance_remix" and a["pad"] == [400, 450, 25, 0, 300, 350, 350, 150]
    assert o["sigma"] == [{"x": 0, "y": 0}, {"x": 7, "y": 5}, {"x": 4, "y": 3}, {"x": 0, "y": 0}] and all(o["bad"]) and o["zero"] == 500        # density 0..1000 -> x 0..7, dynamics 0..1000 -> y 0..5
    assert o["mom"] == [258, 879] and o["share"] == 227 and len(o["every"]) == 2 * 26
    import sys
    sys.path.insert(0, str(REPO))
    from cure_oracle.qpu_lego import grid_claim as GC
    from cure_oracle.qpu_lego import layout as L
    for cell, game in [(a["cell"], "FAIRY_LIFE_GAME"), (b["cell"], "SPIRAL_FAIRY")]:                              # the cell ids are valid gridnode/1 cells
        c = GC.make(game, cell, "S", GC.commit("x")[0], "ab" * 32, 1_800_000_000)
        assert c["cell"] == cell
    for cell in o["every"]:
        assert GC._CELL.match(cell), cell                                                                         # every album on either side lands on the 8 x 6 grid
    spec = L.uniform("remix-pad", 1, 64, 8)
    assert o["fpA"] == L.mente_commit(spec, [p / 1000 for p in a["pad"]]) and o["fpB"] == L.mente_commit(spec, [p / 1000 for p in b["pad"]]) and o["fpA"] != o["fpB"]
    assert [g[0] for g in o["gems6"]] == ["gemRed", "gemBlue", "gemGreen", "gemYellow", "gemPurple", "gemPink"]
    assert o["cycle"] == ["gemRed", "gemPink", "gemRed+1", "gemPink+1", "gemRed+2", "gemPink+3"] and o["lighter"] is True and o["names"] == 24 and o["hex"] is True and all(o["gbad"]) and o["grad"] is True


PAGE_JS = r"""
const {chromium} = require('playwright');
(async () => {
  const b = await chromium.launch(); const errs = [], outside = [];
  const p = await b.newPage({viewport: {width: 1280, height: 1100}}); p.on('pageerror', e => errs.push(e.message));
  await p.route(/^https?:\/\//, r => { const u = r.request().url(); if (!/fonts\.(googleapis|gstatic)\.com/.test(u)) outside.push(u); r.abort(); });
  await p.goto('file://' + process.argv[2], {waitUntil: 'domcontentloaded'});
  const r = {};
  await p.click('#pageList [data-go="sonnet://duel/"]'); await p.waitForFunction(() => document.getElementById('duAFp').textContent.startsWith('mv1:') && document.getElementById('duBFp').textContent.startsWith('mv1:'));
  r.crumb = await p.textContent('#crumb'); r.names = [await p.textContent('#duAName'), await p.textContent('#duBName')]; r.cells = [await p.textContent('#duACell'), await p.textContent('#duBCell')];
  r.bpm = [await p.textContent('#duABpm'), await p.textContent('#duBBpm')]; r.albums = [await p.textContent('#duAAlbum'), await p.textContent('#duBAlbum')]; r.bars = await p.$$eval('#duABars li', l => l.length);
  r.share0 = await p.textContent('#duShare'); r.gaWidth = await p.$eval('#duGA', x => x.style.width); r.fpA = await p.textContent('#duAFp'); r.fpB = await p.textContent('#duBFp');
  r.ring0 = await p.$$eval('#duRing [data-gem]', b => b.map(x => x.title)); r.count0 = await p.textContent('#duCount');
  await p.click('#duAdd'); await p.click('#duAdd'); r.ring2 = await p.$$eval('#duRing [data-gem]', b => b.map(x => x.title)); r.count2 = await p.textContent('#duCount');
  for (let i = 0; i < 40; i++) await p.click('#duAdd'); r.max = await p.$$eval('#duRing [data-gem]', b => b.length);
  await p.click('#duReset'); r.reset = await p.$$eval('#duRing [data-gem]', b => b.length);
  await p.click('#duRing [data-gem="2"]'); r.pick = await p.textContent('#duPick'); r.glow = await p.$eval('#duGauge', x => x.style.boxShadow);
  await p.selectOption('#duASel', 'edm'); await p.waitForTimeout(150); r.cellA = await p.textContent('#duACell'); r.albumA = await p.textContent('#duAAlbum'); r.bpmA = await p.textContent('#duABpm'); r.fpA2 = await p.textContent('#duAFp'); r.share1 = await p.textContent('#duShare');
  await p.selectOption('#duBSel', 'edm'); await p.waitForTimeout(150); r.same = [await p.textContent('#duACell'), await p.textContent('#duBCell')]; r.share2 = await p.textContent('#duShare');
  r.svgs = await p.$$eval('#duRing svg', s => s.length); r.imgs = await p.$$eval('#page img', s => s.length);
  r.outside = outside; r.errs = errs; console.log(JSON.stringify(r)); await b.close();
})().catch(e => { console.error(e.message); process.exit(3); });
"""


def test_duel_page(tmp_path):
    r = _node(tmp_path, PAGE_JS, str(D / "index.html"))
    if "Cannot find module" in r.stderr:
        pytest.skip("playwright not available")
    assert r.returncode == 0, r.stderr[-700:]
    o = json.loads(r.stdout)
    assert o["errs"] == [] and o["outside"] == [] and o["crumb"] == "対決"
    assert o["names"] == ["FIKU-A　Luna", "FIKU-B　Lenia Fairy"] and o["cells"] == ["L_3_2", "G_6_4"] and o["bpm"] == ["72 BPM", "145 BPM"] and o["bars"] == 8
    assert o["albums"] == ["Sonnet-browser_Post-Classical_remix", "Sonnet-browser_Psychedelic-Trance_remix"] and o["fpA"] != o["fpB"] and o["gaWidth"] == "22.7%"
    assert "Luna 0.258 : Lenia Fairy 0.879" in o["share0"] and "22.7% : 77.3%" in o["share0"]
    assert o["ring0"] == ["gemRed", "gemBlue", "gemGreen", "gemYellow", "gemPurple", "gemPink"] and "6 人" in o["count0"]
    assert o["ring2"][6:] == ["gemRed+1", "gemBlue+1"] and "8 人" in o["count2"] and o["max"] == 24 and o["reset"] == 6                          # more than six fairies: the six colours go on, a little lighter
    assert "gemGreen" in o["pick"] and "#1FA76B" in o["pick"] and "rgba" in o["glow"]
    assert o["cellA"] == "L_6_4" and o["albumA"] == "Sonnet-browser_EDM_remix" and o["bpmA"] == "128 BPM" and o["fpA2"] != o["fpA"]                   # the cell moves with the album
    assert o["same"] == ["L_6_4", "G_6_4"] and "Luna 0.792 : Lenia Fairy 0.792" in o["share2"] and o["svgs"] == 6                                      # the same album gives the same x and y on the two games
    assert o["imgs"] == 0
