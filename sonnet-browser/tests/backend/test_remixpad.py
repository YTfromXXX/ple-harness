"""Park guard and remix pad: controls work only when the car is confirmed parked; unknown counts as moving."""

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
const R = require(process.argv[2]); const o = {}; const t = (f) => { try { f(); return null; } catch (e) { return e.message; } };
const P = (s) => R.ParkGuard.parked(s);
o.parked = [P({ speedKmh: 0, gear: "P" }), P({ speedKmh: 0, parkingBrake: true }), P({ speedKmh: 0, gear: "D", parkingBrake: false }), P({ speedKmh: 0, gear: "N" }), P({ speedKmh: 0.01, gear: "P" }),
  P({ speedKmh: -1, gear: "P" }), P({ speedKmh: NaN, gear: "P" }), P({ speedKmh: "0", gear: "P" }), P({ speedKmh: null, gear: "P" }), P({ gear: "P" }), P(null), P("P"), P({ speedKmh: 0, gear: "p" }), P({ speedKmh: 0, parkingBrake: "yes" }), P({ speedKmh: 0, gear: "D", parkingBrake: true })];
const g = new R.ParkGuard(), pad = new R.Pad(); o.start = g.state(0).locked;
o.noSignal = [t(() => g.confirm(0)), t(() => pad.set("tempo", 600, g, 0)), t(() => pad.reset(g, 0))];
g.update({ speedKmh: 0, gear: "P" }, 10); o.hold = [g.state(10).ready, g.state(12.9).ready, g.state(13).ready]; o.tooEarly = t(() => g.confirm(11));
g.update({ speedKmh: 0, gear: "P" }, 13); o.afterHold = g.state(13);
o.notConfirmed = t(() => pad.set("tempo", 600, g, 13)); g.confirm(13); o.unlocked = g.state(13.5).reason;
o.set = pad.set("tempo", 700, g, 14); o.setIdx = pad.set(0, 100, g, 14)[0]; o.setBad = [t(() => pad.set("nope", 1, g, 14)), t(() => pad.set(9, 1, g, 14)), t(() => pad.set("tempo", 1001, g, 14)), t(() => pad.set("tempo", 0.5, g, 14)), t(() => pad.set("tempo", "5", g, 14))];
o.stale = [g.state(18).locked, g.state(19).locked];                     // the last signal was at 13: still fine at 18, stale after 5 s
g.update({ speedKmh: 0, gear: "P" }, 18); o.stale2 = t(() => pad.set("tempo", 1, g, 24)); o.afterStale = g.state(24).reason; o.confirmCleared = g.state(25).locked;
g.update({ speedKmh: 0, gear: "P" }, 30); g.update({ speedKmh: 0, gear: "P" }, 33.5); g.confirm(33.5); o.again = g.state(34).locked;
g.update({ speedKmh: 2, gear: "P" }, 35); o.moved = [g.state(35).locked, t(() => pad.set("tempo", 1, g, 35)), t(() => g.confirm(35))];
g.update({ speedKmh: 0, gear: "P" }, 36); o.relock = [g.state(36).ready, g.state(36).locked];                      // back to 0 starts the hold again and needs a new confirmation
g.update({ speedKmh: 0, gear: "D", parkingBrake: true }, 40); g.update({ speedKmh: 0, gear: "D", parkingBrake: true }, 43.5); o.brake = g.state(43.5).ready;
g.update({ speedKmh: 0, gear: "D", parkingBrake: false }, 44); o.brakeOff = g.state(44).ready;
o.padNew = [new R.Pad().v.every(x => x === 500), t(() => new R.Pad([1, 2, 3])), t(() => new R.Pad([0, 0, 0, 0, 0, 0, 0, 1001])), t(() => new R.Pad([0, 0, 0, 0, 0, 0, 0, 0.5]))];
const g2 = new R.ParkGuard(); g2.update({ speedKmh: 0, gear: "P" }, 0); g2.update({ speedKmh: 0, gear: "P" }, 3); g2.confirm(3);
const p2 = new R.Pad(); p2.set("tempo", 700, g2, 3); p2.set("timbre", 123, g2, 3); o.vec = p2.v.slice();
(async () => { o.fp = await p2.fingerprint(); o.reset = p2.reset(g2, 3).every(x => x === 500); o.fp0 = await new R.Pad().fingerprint(); o.afterReset = await p2.fingerprint() === o.fp0; o.cells = R.CELLS; console.log(JSON.stringify(o)); })();
"""


def _node(tmp_path, js, *args):
    f = tmp_path / "t.js"
    f.write_text(js, encoding="utf-8")
    return subprocess.run([NODE, str(f), *args], capture_output=True, text=True, timeout=120)


def test_park_guard_rules_and_pad(tmp_path):
    r = _node(tmp_path, UNIT, str(D / "remixpad.js"))
    assert r.returncode == 0, r.stderr[-700:]
    o = json.loads(r.stdout)
    assert o["parked"] == [True, True, False, False, False, False, False, False, False, False, False, False, False, False, True]      # only exact 0 with gear P or the brake on
    assert o["start"] is True and all(o["noSignal"])                                                    # no signal: moving, nothing works
    assert o["hold"] == [False, False, True] and o["tooEarly"] and o["afterHold"]["ready"] is True and o["afterHold"]["locked"] is True
    assert o["notConfirmed"] and o["unlocked"] == "unlocked"                                            # parked is not enough: a person must confirm
    assert o["set"][2] == 700 and o["setIdx"] == 100 and all(o["setBad"])
    assert o["stale"] == [False, True] and o["stale2"] and "stale" in o["afterStale"] and o["confirmCleared"] is True
    assert o["again"] is False and o["moved"][0] is True and o["moved"][1] and o["moved"][2]
    assert o["relock"] == [False, True] and o["brake"] is True and o["brakeOff"] is False
    assert o["padNew"][0] is True and all(o["padNew"][1:]) and o["vec"] == [500, 500, 700, 500, 500, 500, 500, 123] and o["reset"] is True and o["afterReset"] is True
    assert o["cells"] == ["density", "register", "tempo", "swing", "ornament", "dynamics", "tension", "timbre"]
    import sys
    sys.path.insert(0, str(REPO))
    from cure_oracle.qpu_lego import layout as L
    spec = L.uniform("remix-pad", 1, 64, 8)                                                              # the Python plan the pad follows
    assert o["fp"] == L.mente_commit(spec, [p / 1000 for p in [500, 500, 700, 500, 500, 500, 500, 123]]) and o["fp0"] == L.mente_commit(spec, [0.5] * 8) and o["fp"] != o["fp0"]


PAGE_JS = r"""
const {chromium} = require('playwright');
(async () => {
  const b = await chromium.launch(); const errs = [], outside = [];
  const p = await b.newPage({viewport: {width: 1280, height: 1000}}); p.on('pageerror', e => errs.push(e.message));
  await p.route(/^https?:\/\//, r => { const u = r.request().url(); if (!/fonts\.(googleapis|gstatic)\.com/.test(u)) outside.push(u); r.abort(); });
  await p.goto('file://' + process.argv[2], {waitUntil: 'domcontentloaded'});
  const r = {}; const sliders = () => p.$$eval('#rxPad input[type=range]', s => s.map(x => x.disabled));
  await p.click('#pageList [data-go="sonnet://remix/"]'); await p.waitForFunction(() => document.getElementById('rxFp').textContent.startsWith('mv1:'));
  r.crumb = await p.textContent('#crumb'); r.state0 = await p.textContent('#rxState'); r.locked0 = (await sliders()).every(x => x); r.confirm0 = await p.$eval('#rxConfirm', x => x.disabled); r.fp0 = await p.textContent('#rxFp');
  await p.fill('#rxSpeed', '0'); await p.selectOption('#rxGear', 'P'); await p.waitForTimeout(1200); r.waiting = await p.textContent('#rxState'); r.confirmWaiting = await p.$eval('#rxConfirm', x => x.disabled);
  await p.waitForFunction(() => !document.getElementById('rxConfirm').disabled, null, {timeout: 8000}); r.ready = await p.textContent('#rxState'); r.stillLocked = (await sliders()).every(x => x);
  await p.click('#rxConfirm'); r.open = await p.textContent('#rxState'); r.unlocked = (await sliders()).every(x => !x);
  await p.$eval('#rxPad [data-cell="2"]', el => { el.value = 800; el.dispatchEvent(new Event('input', {bubbles: true})); }); await p.waitForTimeout(200);
  r.val = await p.textContent('#rxPad [data-val="2"]'); r.fp1 = await p.textContent('#rxFp');
  await p.fill('#rxSpeed', '12'); await p.dispatchEvent('#rxSpeed', 'change'); await p.waitForTimeout(300); r.moving = await p.textContent('#rxState'); r.lockedAgain = (await sliders()).every(x => x);
  r.keptValue = await p.textContent('#rxPad [data-val="2"]');
  await p.click('#pageList [data-go="sonnet://home/"]'); await p.waitForTimeout(1300); r.errsAfterLeave = errs.length;
  r.outside = outside; r.errs = errs; console.log(JSON.stringify(r)); await b.close();
})().catch(e => { console.error(e.message); process.exit(3); });
"""


def test_remix_page_locks_unless_confirmed_parked(tmp_path):
    r = _node(tmp_path, PAGE_JS, str(D / "index.html"))
    if "Cannot find module" in r.stderr:
        pytest.skip("playwright not available")
    assert r.returncode == 0, r.stderr[-700:]
    o = json.loads(r.stdout)
    assert o["errs"] == [] and o["outside"] == [] and o["crumb"] == "リミックス"
    assert "ロック中" in o["state0"] and o["locked0"] is True and o["confirm0"] is True and o["fp0"].startswith("mv1:")
    assert "ロック中" in o["waiting"] and o["confirmWaiting"] is True and "confirm to unlock" in o["ready"] and o["stillLocked"] is True       # parked and held, but still locked until a person confirms
    assert "操作できます" in o["open"] and o["unlocked"] is True and o["val"] == "0.800" and o["fp1"] != o["fp0"]
    assert "ロック中" in o["moving"] and "not parked" in o["moving"] and o["lockedAgain"] is True and o["keptValue"] == "0.800"
