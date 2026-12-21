"""Remix audio: the generated track is deterministic, the pad's cells do what they say, and the page makes sound only when asked."""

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
const A = require(process.argv[2]); const o = {}; const t = (f) => { try { f(); return null; } catch (e) { return e.message; } };
const N = [500, 500, 500, 0, 0, 500, 0, 250], set = (i, v) => N.map((x, k) => k === i ? v : x), J = JSON.stringify;
o.same = J(A.compose(2026, 3, N)) === J(A.compose(2026, 3, N)); o.seedDiffers = J(A.compose(2026, 3, N)) !== J(A.compose(2027, 3, N)); o.barDiffers = J(A.compose(2026, 3, N)) !== J(A.compose(2026, 4, N));
const lead = (c, s = 7, b = 1) => A.compose(s, b, c).filter(e => e.kind === "lead"), ts = (c) => lead(c).map(e => e.t);
o.density = [ts(set(0, 200)).length, ts(set(0, 800)).length, ts(set(0, 200)).every(x => ts(set(0, 800)).includes(x))];
o.registerLow = Math.min(...lead(set(1, 0)).map(e => e.midi)); o.registerHigh = Math.min(...lead(set(1, 1000)).map(e => e.midi));
o.bpm = [A.bpmOf(set(2, 0)), A.bpmOf(set(2, 1000))];
o.swing = [ts(set(3, 0)).filter(x => x % 240 !== 0).every(x => x % 120 === 0), ts(set(3, 1000)).filter(x => (x / 120 | 0) % 2 === 1).every(x => x % 120 === 40)];
o.ornament = [A.compose(7, 1, set(4, 0)).filter(e => e.kind === "grace").length, A.compose(7, 1, set(4, 1000)).filter(e => e.kind === "grace").length];
const vel = (v) => Math.max(...lead(set(5, v)).map(e => e.vel)); o.vel = [vel(0), vel(1000)];
const scaleSet = (v) => new Set(lead(set(6, v), 7, 2).map(e => ((e.midi - 48 - Math.floor(500 * 24 / 1000)) % 12 + 12) % 12)); o.tension = [[...scaleSet(0)].every(x => [0, 2, 4, 7, 9].includes(x)), [...scaleSet(1000)].every(x => [0, 1, 3, 4, 6, 7, 9, 10].includes(x))];
o.waves = [0, 249, 250, 500, 750, 1000].map(v => A.waveOf(set(7, v))); o.cut = [A.cutoffOf(set(7, 0)), A.cutoffOf(set(7, 1000))];
const all = []; for (let b = 0; b < 16; b++) all.push(...A.compose(99, b, [1000, 1000, 1000, 1000, 1000, 1000, 1000, 1000]));
o.ranges = [all.every(e => e.midi >= 12 && e.midi <= 120), all.every(e => e.vel >= 1 && e.vel <= 127), all.every(e => Number.isInteger(e.t) && e.t >= 0 && e.t < A.BAR && e.dur > 0), all.length > 0];
const sparse = A.compose(1, 0, [0, 0, 0, 0, 0, 0, 0, 0]); o.sparse = sparse.length > 0 && sparse.some(e => e.kind === "bass");
o.bad = [t(() => A.compose(-1, 0, N)), t(() => A.compose(2 ** 32, 0, N)), t(() => A.compose(1.5, 0, N)), t(() => A.compose(1, -1, N)), t(() => A.compose(1, 0, [1, 2, 3])), t(() => A.compose(1, 0, set(0, 1001))), t(() => A.compose(1, 0, set(0, 0.5))), t(() => A.compose(1, 0, null))];
o.cap = A.MAX_GAIN; o.player = (() => { const p = new A.Player(() => N, { gain: 5 }); const q = new A.Player(() => N, { gain: -1 }); return [p.gain, q.gain, p.playing]; })();
(async () => { o.digest = await A.digest(A.compose(2026, 0, N)); console.log(JSON.stringify(o)); })();
"""


def _node(tmp_path, js, *args):
    f = tmp_path / "t.js"
    f.write_text(js, encoding="utf-8")
    return subprocess.run([NODE, str(f), *args], capture_output=True, text=True, timeout=120)


def test_compose_is_deterministic_and_each_cell_does_what_it_says(tmp_path):
    r = _node(tmp_path, UNIT, str(D / "remixaudio.js"))
    assert r.returncode == 0, r.stderr[-700:]
    o = json.loads(r.stdout)
    assert o["same"] and o["seedDiffers"] and o["barDiffers"]
    assert o["density"][0] < o["density"][1] and o["density"][2] is True                       # a larger density only adds notes
    assert o["registerHigh"] - o["registerLow"] >= 12 and o["bpm"] == [70, 150]
    assert o["swing"] == [True, True] and o["ornament"][0] == 0 and o["ornament"][1] > 0
    assert o["vel"][1] > o["vel"][0] and o["tension"] == [True, True]
    assert o["waves"] == ["sine", "sine", "triangle", "sawtooth", "square", "square"] and o["cut"] == [800, 4800]
    assert all(o["ranges"]) and o["sparse"] and all(o["bad"])
    assert o["cap"] == 0.3 and o["player"] == [0.3, 0, False]                                  # the volume is capped, never negative
    assert len(o["digest"]) == 64


PAGE_JS = r"""
const {chromium} = require('playwright');
(async () => {
  const b = await chromium.launch({args: ['--autoplay-policy=no-user-gesture-required']}); const errs = [], outside = [];
  const p = await b.newPage({viewport: {width: 1280, height: 1000}}); p.on('pageerror', e => errs.push(e.message));
  await p.route(/^https?:\/\//, r => { const u = r.request().url(); if (!/fonts\.(googleapis|gstatic)\.com/.test(u)) outside.push(u); r.abort(); });
  await p.goto('file://' + process.argv[2], {waitUntil: 'domcontentloaded'});
  const r = {};
  r.render = await p.evaluate(async () => {
    const A = window.RemixAudio, N = [500, 500, 500, 0, 0, 500, 0, 250], stat = (x) => { let s = 0, pk = 0, nan = 0; for (const v of x) { if (Number.isNaN(v)) nan++; s += v * v; pk = Math.max(pk, Math.abs(v)); } return { rms: Math.sqrt(s / x.length), peak: pk, nan, n: x.length }; };
    const a = await A.renderOffline({ seed: 2026, coeffs: N, bars: 2 }), b = await A.renderOffline({ seed: 2026, coeffs: N, bars: 2 }), c = await A.renderOffline({ seed: 2026, coeffs: [900, 700, 800, 300, 600, 900, 600, 900], bars: 2 });
    const same = a.length === b.length && a.every((v, i) => Math.abs(v - b[i]) < 1e-6), diff = a.length !== c.length || a.some((v, i) => v !== c[i]);
    const mid = await A.renderOffline({ seed: 2026, coeffs: (bar) => bar === 0 ? N : [900, 700, 500, 0, 0, 900, 0, 900], bars: 2 });
    return { a: stat(a), c: stat(c), same, diff, midLen: mid.length };
  });
  await p.click('#pageList [data-go="sonnet://remix/"]'); await p.waitForSelector('#rxPlay');
  r.idle = await p.evaluate(() => !window.__remixPlayer.playing); r.stopOff = await p.$eval('#rxStop', x => x.disabled);
  await p.fill('#rxSeed', '-5'); await p.click('#rxPlay'); r.badSeed = await p.textContent('#rxState'); r.stillIdle = await p.evaluate(() => !window.__remixPlayer.playing);
  await p.fill('#rxSeed', '2026'); await p.click('#rxPlay'); await p.waitForTimeout(1500);
  r.playing = await p.evaluate(() => ({ on: window.__remixPlayer.playing, bar: window.__remixPlayer.bar, gain: window.__remixPlayer.gain, state: window.__remixPlayer.ctx && window.__remixPlayer.ctx.state }));
  r.bar = await p.textContent('#rxBar'); r.playOff = await p.$eval('#rxPlay', x => x.disabled); r.sliderLockedWhilePlaying = await p.$$eval('#rxPad input[type=range]', s => s.every(x => x.disabled));
  await p.$eval('#rxVol', el => { el.value = 30; el.dispatchEvent(new Event('input', {bubbles: true})); }); r.gainMax = await p.evaluate(() => window.__remixPlayer.gain);
  await p.click('#rxStop'); await p.waitForTimeout(100); r.stopped = await p.evaluate(() => !window.__remixPlayer.playing);
  await p.click('#rxPlay'); await p.waitForTimeout(300); r.again = await p.evaluate(() => window.__remixPlayer.playing);
  await p.click('#pageList [data-go="sonnet://home/"]'); await p.waitForTimeout(1400); r.stoppedOnLeave = await p.evaluate(() => !window.__remixPlayer.playing);
  r.outside = outside; r.errs = errs; console.log(JSON.stringify(r)); await b.close();
})().catch(e => { console.error(e.message); process.exit(3); });
"""


def test_page_makes_sound_only_when_asked(tmp_path):
    r = _node(tmp_path, PAGE_JS, str(D / "index.html"))
    if "Cannot find module" in r.stderr:
        pytest.skip("playwright not available")
    assert r.returncode == 0, r.stderr[-800:]
    o = json.loads(r.stdout)
    assert o["errs"] == [] and o["outside"] == []
    a, c = o["render"]["a"], o["render"]["c"]
    assert a["nan"] == 0 and 0.002 < a["rms"] < 0.5 and 0 < a["peak"] < 1 and c["nan"] == 0 and 0.002 < c["rms"] < 0.5 and c["peak"] < 1       # real sound, not silence, not clipping
    assert o["render"]["same"] is True and o["render"]["diff"] is True and o["render"]["midLen"] > 0                                           # same input gives the same samples (to 1e-6; the browser's float rounding differs in the ninth decimal); a different pad gives a different sound
    assert o["idle"] is True and o["stopOff"] is True and "NG" in o["badSeed"] and o["stillIdle"] is True
    assert o["playing"]["on"] is True and o["playing"]["bar"] >= 1 and o["playing"]["gain"] == pytest.approx(0.15) and o["playing"]["state"] in ("running", "suspended")
    assert "小節" in o["bar"] and o["playOff"] is True and o["sliderLockedWhilePlaying"] is True                                                  # music plays while the remix sliders stay locked (not parked)
    assert o["gainMax"] == pytest.approx(0.3, abs=1e-6) and o["stopped"] is True and o["again"] is True and o["stoppedOnLeave"] is True
