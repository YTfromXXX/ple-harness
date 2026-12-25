"""Car-nav map page: schematic map, layers, zoom, and no outside request before a token."""

import json
import shutil
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
PAGE = REPO / "desktop" / "sonnet" / "index.html"


@pytest.fixture(autouse=True)
def _env(monkeypatch):
    monkeypatch.delenv("CURE_API_TOKENS", raising=False)


JS = r"""
const {chromium} = require('playwright');
(async () => {
  const b = await chromium.launch(); const errs = [], outside = [];
  const p = await b.newPage({viewport: {width: 1280, height: 900}}); p.on('pageerror', e => errs.push(e.message));
  await p.route(/^https?:\/\//, r => { const u = r.request().url();
    if (!/fonts\.(googleapis|gstatic)\.com/.test(u)) outside.push(u); r.abort(); });
  await p.goto('file://' + process.argv[2], {waitUntil: 'domcontentloaded'});
  await p.click('#pageList [data-go="sonnet://carnav/map"]');
  const r = {};
  r.current = await p.getAttribute('#pageList [data-go="sonnet://carnav/map"]', 'aria-current');
  r.crumb = await p.textContent('#crumb');
  r.places = await p.$$eval('#mapSvg circle', c => c.length);
  r.motion = await p.$$eval('#mapSvg animateMotion', a => a.length);
  r.vb0 = await p.getAttribute('#mapSvg', 'viewBox');
  await p.click('[data-z="in"]'); r.vb1 = await p.getAttribute('#mapSvg', 'viewBox'); r.zoom = await p.textContent('#mapZoom');
  await p.uncheck('[data-layer="maint"]'); r.dashedOff = await p.$$eval('#mapSvg path[stroke-dasharray="2 9"]', a => a.length);
  await p.check('[data-layer="maint"]'); r.dashedOn = await p.$$eval('#mapSvg path[stroke-dasharray="2 9"]', a => a.length);
  await p.click('details.panel summary'); await p.fill('#mbToken', 'sk.secret'); await p.fill('#mbStyle', 'mapbox://styles/u/abc'); await p.click('#mbGo');
  r.sk = await p.textContent('#mbOut');
  r.outsideBeforeToken = outside.slice();
  r.errs = errs; console.log(JSON.stringify(r)); await b.close();
})().catch(e => { console.error(e.message); process.exit(3); });
"""


def test_map_page(tmp_path):
    node = shutil.which("node")
    if not node:
        pytest.skip("node not installed")
    (tmp_path / "t.js").write_text(JS, encoding="utf-8")
    run = subprocess.run([node, str(tmp_path / "t.js"), str(PAGE)], capture_output=True, text=True, timeout=120)
    if "Cannot find module" in run.stderr:
        pytest.skip("playwright not available")
    assert run.returncode == 0, run.stderr[-600:]
    r = json.loads(run.stdout)
    assert r["errs"] == [] and r["current"] == "page" and r["crumb"] == "カーナビ地図"
    assert r["places"] >= 14 and r["motion"] == 1
    assert r["vb0"] == "0 0 1000 640" and r["vb1"] != r["vb0"] and r["zoom"] == "1.40×"
    assert r["dashedOff"] == 0 and r["dashedOn"] == 1
    assert "pk." in r["sk"] and r["outsideBeforeToken"] == []
