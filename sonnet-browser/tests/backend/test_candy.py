"""Gemini keys: the Placeholder rule, synthetic Candy Flash records, BIP-only entry (Python + browser)."""

import json
import shutil
import subprocess
from pathlib import Path

import pytest

from ppc_sdk import candy as C

REPO = Path(__file__).resolve().parents[2]
PAGE = REPO / "desktop" / "sonnet" / "index.html"
FAKE = "AIza" + "Q" * 31 + "wxyz"            # right shape, not a real key


@pytest.fixture(autouse=True)
def _env(monkeypatch):
    monkeypatch.delenv("CURE_API_TOKENS", raising=False)
    monkeypatch.delenv(C.USER_ENV, raising=False)
    monkeypatch.delenv(C.CANDY_ENV, raising=False)


def test_classify_and_hint():
    assert [C.classify(v) for v in (None, " ", "Placeholder", FAKE, "AIza-short", "placeholder")] == \
        ["missing", "missing", "placeholder", "gemini", "invalid", "invalid"]
    assert C.hint(FAKE) == "AIza…wxyz" and FAKE not in C.hint(FAKE)
    assert C.hint("Placeholder") == "Placeholder" and C.hint(None) == "未設定"


def test_lane_reads_modes_not_values(monkeypatch):
    assert C.lane({}) == {"user_key": "missing", "candy_key": "missing", "candy_mode": "synthetic", "version": "2.0"}
    monkeypatch.setenv(C.CANDY_ENV, "Placeholder")
    monkeypatch.setenv(C.USER_ENV, FAKE)
    info = C.lane()
    assert info["candy_mode"] == "synthetic" and info["user_key"] == "gemini"
    assert FAKE not in json.dumps(info)
    assert C.lane({C.CANDY_ENV: FAKE})["candy_mode"] == "live"


def test_synthetic_records_shape_and_determinism():
    from cure_oracle.sonnet_score_public_engine import GeminiFlashKey
    a, b = C.synthetic("3f2a9c0d11b2e4f7"), C.synthetic("3f2a9c0d11b2e4f7")
    assert a == b and len(a) == 3 and C.synthetic("3f2a9c0d11b2e4f8") != a
    fields = set(GeminiFlashKey.__dataclass_fields__)
    for i, r in enumerate(a):
        assert fields <= set(r) and r["synthetic"] is True and r["source"] == "Placeholder"
        assert r["tick"] == i and r["api_version"] == "2.0" and 0.7 <= r["benchmark_score"] <= 0.99
        assert r["event_triggered"] == (r["event_type"] is not None) and r["player_id"] == "bip:3f2a9c0d11b2e4f7"
    with pytest.raises(ValueError):
        C.synthetic("not-a-key-id")


def test_practice_entry():
    e = C.practice_entry("0123456789abcdef", {C.CANDY_ENV: "Placeholder"})
    assert e["mode"] == "practice" and e["seat"] is None and len(e["records"]) == 3
    assert any("POST /keys" in x for x in e["cannot"])
    assert C.practice_entry("0123456789abcdef", {C.CANDY_ENV: FAKE})["records"] == []


def test_cli(capsys):
    from ppc_sdk.cli import main
    assert main(["candy", "synth", "0123456789abcdef", "-n", "2"]) == 0
    assert len(json.loads(capsys.readouterr().out)) == 2


JS = r"""
const {chromium} = require('playwright');
(async () => {
  const [page, mn, fake] = process.argv.slice(2);
  const b = await chromium.launch(); const errs = [], sent = [];
  const p = await b.newPage({viewport: {width: 1280, height: 900}}); p.on('pageerror', e => errs.push(e.message));
  await p.route(/^https?:\/\//, r => { const u = r.request().url();
    if (/fonts\.(googleapis|gstatic)\.com/.test(u)) return r.abort();
    sent.push({u, h: r.request().headers()['x-goog-api-key'] || null});
    r.fulfill({status: 200, contentType: 'application/json', body: '{"models":[]}'}); });
  await p.goto('file://' + page, {waitUntil: 'domcontentloaded'});
  const r = {};
  r.headerBg = await p.$eval('header', h => getComputedStyle(h).backgroundColor);
  // the player's own key: memory only
  await p.click('#gKeyBtn'); await p.fill('#gKey', 'Placeholder'); await p.click('#gUse');
  await p.click('#gCheck'); await p.waitForFunction(() => !/確認中/.test(document.getElementById('gOut').textContent));
  r.placeholderOut = await p.textContent('#gOut'); r.sentAfterPlaceholder = sent.length;
  await p.fill('#gKey', fake); await p.click('#gUse');
  r.hint = await p.textContent('#gKeyHint'); r.inputAfter = await p.inputValue('#gKey');
  await p.click('#gCheck'); await p.waitForFunction(() => !/確認中/.test(document.getElementById('gOut').textContent));
  r.checkOut = await p.textContent('#gOut'); r.sent = sent.slice();
  r.leak = await p.evaluate(k => [document.documentElement.outerHTML.includes(k),
     JSON.stringify(window.__lastScore).includes(k), Object.keys(localStorage).some(x => (localStorage.getItem(x) || '').includes(k)),
     Object.keys(sessionStorage).some(x => (sessionStorage.getItem(x) || '').includes(k))], fake);
  // BIP-only entry
  await p.click('#pageList [data-go="sonnet://pass/bip"]');
  r.crumb = await p.textContent('#crumb');
  await p.fill('#bMn', mn); await p.click('#bRestore');
  await p.waitForFunction(() => document.getElementById('bId').textContent !== 'なし');
  r.keyId = await p.textContent('#bId'); r.mnCleared = await p.inputValue('#bMn');
  r.holes = await p.$$eval('#bOca circle', c => c.length);
  r.playDisabled = await p.isDisabled('#bPlay');
  await p.click('#bSkip'); await p.click('#bPlay');
  await p.waitForFunction(() => window.Candy.bip.played);
  r.playOut = await p.textContent('#bPlayOut');
  r.rows = await p.evaluate(() => window.Candy.bip.played.rows);
  r.done = await p.$$eval('#bSteps li.done', l => l.length);
  r.synth = await p.evaluate(id => window.Candy.synthetic(id, 5, 2), r.keyId);
  r.keysPageKey = await p.evaluate(() => window.Keys.key.id);
  r.errs = errs; console.log(JSON.stringify(r)); await b.close();
})().catch(e => { console.error(e.message); process.exit(3); });
"""

MN = "abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about"


def test_browser_bip_entry_and_user_key(tmp_path):
    node = shutil.which("node")
    if not node:
        pytest.skip("node not installed")
    pytest.importorskip("cryptography")
    from ppc_sdk import sigma2
    (tmp_path / "t.js").write_text(JS, encoding="utf-8")
    run = subprocess.run([node, str(tmp_path / "t.js"), str(PAGE), MN, FAKE], capture_output=True, text=True, timeout=120)
    if "Cannot find module" in run.stderr:
        pytest.skip("playwright not available")
    assert run.returncode == 0, run.stderr[-600:]
    r = json.loads(run.stdout)
    assert r["errs"] == [] and r["headerBg"] == "rgb(255, 255, 255)"
    assert r["sentAfterPlaceholder"] == 0 and "Placeholder" in r["placeholderOut"]
    assert r["hint"] == "AIza…wxyz" and r["inputAfter"] == "" and r["leak"] == [False, False, False, False]
    assert r["sent"] == [{"u": "https://generativelanguage.googleapis.com/v1beta/models?pageSize=1", "h": FAKE}]
    assert "200" in r["checkOut"]
    key = sigma2.key_from_mnemonic(MN)
    assert r["crumb"] == "BIP 入場" and r["keyId"] == key.id and r["mnCleared"] == "" and r["holes"] == 10
    assert r["playDisabled"] is True and "検証 OK" in r["playOut"] and r["done"] == 5
    assert r["rows"] == C.synthetic(key.id)
    assert r["synth"] == C.synthetic(key.id, 5, 2)
    assert r["keysPageKey"] == key.id
