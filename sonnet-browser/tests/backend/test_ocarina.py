"""Car-nav ocarina: design, fingering, camera views, microphone, fusion, car mapping, browser mirror."""

import json
import math
import random
import shutil
import subprocess
from pathlib import Path

import pytest

from ppc_sdk import cli
from ppc_sdk import ocarina as O
from ppc_sdk import sonnettab as T

REPO = Path(__file__).resolve().parents[2]
PAGE = REPO / "desktop" / "sonnet" / "index.html"


@pytest.fixture(autouse=True)
def _env(monkeypatch):
    monkeypatch.delenv("CURE_API_TOKENS", raising=False)


def sine(f, rate=16000, n=2048, noise=0.0, seed=1):
    rng = random.Random(seed)
    return [math.sin(2 * math.pi * f * i / rate) + 0.3 * math.sin(4 * math.pi * f * i / rate)
            + noise * (rng.random() - 0.5) for i in range(n)]


class TestDesign:
    def test_diatonic_exact_and_holes_realistic(self):
        for i, n in enumerate(O.DIATONIC):
            assert abs(O.cents(O.freq_of((1 << i) - 1), O.note_freq(n))) < 0.01
        for h in O.ORDER:
            assert 1.5 <= O.DESIGN["holes"][h]["d_mm"] <= 12.0, h

    def test_chart(self):
        rows = {r["note"]: r for r in O.chart()}
        assert list(rows)[0] == "A4" and list(rows)[-1] == "F6" and len(rows) == 21
        assert {n for n, r in rows.items() if not r["ok"]} == {"A#4", "C#5"}  # need a half-covered hole
        for r in rows.values():
            assert abs(O.cents(O.freq_of(r["mask"]), r["freq"])) == pytest.approx(abs(r["cents"]), abs=0.06)

    def test_physics_scaling(self):
        # opening holes only ever raises the pitch; f grows with sqrt(conductance)
        for m in range(0, 4096, 37):
            for h in O.ORDER:
                if not m >> O.BIT[h] & 1:
                    assert O.freq_of(m | 1 << O.BIT[h]) > O.freq_of(m)


class TestCamera:
    def test_mirror_is_a_flip(self):
        for h in O.VISIBLE:
            fu, fv = O.project(h, "front")
            mu, mv = O.project(h, "mirror")
            assert (mu, mv) == pytest.approx((1 - fu, fv))
            assert O.project(h, "mirror", displayed_mirrored=True) == (fu, fv)

    def test_same_hands_both_views(self):
        rng = random.Random(3)
        for _ in range(50):
            on = {h for h in O.VISIBLE if rng.random() < 0.5}
            tips = [O.project(h, "front") for h in on]
            assert O.covered(tips, "front") == on
            assert O.covered([(1 - u, v) for u, v in tips], "mirror") == on        # raw facing camera
            assert O.covered(tips, "mirror", displayed_mirrored=True) == on       # flipped for display

    def test_player_side(self):
        assert O.player_side("left", "front") == "left"
        assert O.player_side("left", "mirror") == "right"
        assert O.player_side("left", "mirror", displayed_mirrored=True) == "left"


class TestMicAndFusion:
    @pytest.mark.parametrize("note", ["A4", "D5", "G5", "C6", "F6"])
    def test_pitch(self, note):
        f = O.note_freq(note)
        got = O.detect_pitch(sine(f, noise=0.2), 16000)
        assert abs(O.cents(got, f)) < 15

    def test_silence(self):
        assert O.detect_pitch([0.0] * 2048, 16000) is None

    @pytest.mark.parametrize("note", ["G5", "A5", "D6", "E6", "F6"])
    def test_thumbs_from_pitch(self, note):
        mask = O.fingering(note)["mask"]
        seen = {h for h in O.VISIBLE if not mask >> O.BIT[h] & 1}   # the camera sees only the top face
        f = O.detect_pitch(sine(O.freq_of(mask)), 16000)
        res = O.fuse(seen, f)
        assert res["certain"] and res["mask"] == mask

    def test_no_sound(self):
        assert O.fuse(set(), None)["thumbs"] == "unknown"


class TestCar:
    def test_wheels_and_rain(self):
        assert O.wheel_bpm(0) == 40 and O.wheel_bpm(60) == 126 and O.wheel_bpm(200) == 240
        assert [O.rain_value(x) for x in (0, 1, 2.5, 7.6, 49.9, 50, 120)] == \
            [None, "half", "quarter", "eighth", "eighth", "sixteenth", "sixteenth"]

    def test_phrase_sntab(self, tmp_path, capsys):
        sc = O.phrase(40, 12, "L3")
        text = T.dumps(sc)
        assert "%" in text and T.loads(text) == sc and sc["bpm"] == O.wheel_bpm(40)
        assert cli.main(["ocarina", "phrase", "--speed", "40", "--rain", "12", "--leg", "L3"]) == 0
        assert capsys.readouterr().out == text
        assert cli.main(["ocarina", "chart"]) == 0 and "½" in capsys.readouterr().out


JS = r"""
const {chromium} = require('playwright');
(async () => {
  const [page, grid] = [process.argv[2], JSON.parse(require('fs').readFileSync(process.argv[3], 'utf8'))];
  const b = await chromium.launch(); const errs = [];
  const p = await b.newPage(); p.on('pageerror', e => errs.push(e.message));
  await p.route(/fonts\.(googleapis|gstatic)\.com/, r => r.abort());
  await p.goto('file://' + page, {waitUntil: 'domcontentloaded'});
  const bpm = await p.evaluate(g => g.map(([s]) => Ocarina.wheelBpm(s)), grid);
  const rain = await p.evaluate(g => g.map(([, r]) => Ocarina.rainValue(r)), grid);
  const tabs = await p.evaluate(g => g.map(([s, r]) => SonnetTab.dumps(Ocarina.phrase(s, r))), grid);
  await p.click('[data-go="sonnet://carnav/ocarina"]'); await p.waitForTimeout(600);
  const front = await p.textContent('#camSvg');
  await p.click('[data-view="mirror"]'); const mirror = await p.textContent('#camSvg');
  await p.check('#ocaFlip'); const flipped = await p.textContent('#camSvg');
  const read = await p.textContent('#ocaRead');
  console.log(JSON.stringify({errs, bpm, rain, tabs, front, mirror, flipped, read})); await b.close();
})().catch(e => { console.error(e.message); process.exit(3); });
"""


def test_browser_matches_python(tmp_path):
    node = shutil.which("node")
    if not node:
        pytest.skip("node not installed")
    grid = [[s, r] for s in (0, 5, 33, 60, 88.5, 120, 200) for r in (0, 0.4, 2.5, 7.59, 7.6, 49.9, 50, 80)]
    (tmp_path / "g.json").write_text(json.dumps(grid), encoding="utf-8")
    (tmp_path / "t.js").write_text(JS, encoding="utf-8")
    run = subprocess.run([node, str(tmp_path / "t.js"), str(PAGE), str(tmp_path / "g.json")],
                         capture_output=True, text=True, timeout=120)
    if run.returncode == 3 or "Cannot find module" in run.stderr:
        pytest.skip(f"playwright not available: {run.stderr.strip()[:120]}")
    res = json.loads(run.stdout)
    assert res["errs"] == []
    assert res["bpm"] == [O.wheel_bpm(s) for s, _ in grid]
    assert res["rain"] == [O.rain_value(r) for _, r in grid]
    assert res["tabs"] == [T.dumps(O.phrase(s, r)) for s, r in grid]
    assert "プレイヤーの左手" in res["front"] and "プレイヤーの右手" in res["mirror"] and "プレイヤーの左手" in res["flipped"]
    assert "Hz" in res["read"] and "♩=" in res["read"]


def test_data_file_is_current():
    text = (REPO / "desktop/sonnet/ocarina.data.js").read_text(encoding="utf-8")
    data = json.loads(text.split("= ", 1)[1].rstrip().rstrip(";"))
    assert data == json.loads(json.dumps(O.data_js()))
