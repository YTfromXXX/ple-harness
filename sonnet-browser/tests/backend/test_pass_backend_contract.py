"""The Sonnet browser registers a key over HTTP against the real Pop Pass server, which runs as a SEPARATE process from a ChartUI checkout
(moved from ChartUI's test_pass_browser; the server's own tests, such as the CORS parsing, stay in ChartUI)."""

import json
import os
import shutil
import socket
import subprocess
import sys
import threading
import time
import urllib.request
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

pytest.importorskip("cryptography")
from ppc_sdk import passlogin as P
from ppc_sdk import sigma2 as G
from ppc_sdk.inputs import load

REPO = Path(__file__).resolve().parents[2]
CHARTUI = os.environ.get("CHARTUI_PATH")
SECRET = "c" * 40
LEGAL = "legal winner thank year wave sausage worth useful legal winner thank yellow"
pytestmark = pytest.mark.skipif(not CHARTUI or not (Path(CHARTUI or ".") / "pinkpop" / "service.py").exists(), reason="set CHARTUI_PATH to a ChartUI checkout")


def _port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


JS = r"""
const {chromium} = require('playwright');
(async () => {
  const [pageUrl, d] = [process.argv[2], JSON.parse(process.argv[3])];
  const b = await chromium.launch(); const errs = [];
  const p = await b.newPage(); p.on('pageerror', e => errs.push(e.message));
  await p.route(/fonts\.(googleapis|gstatic)\.com/, r => r.abort());
  await p.goto(pageUrl, {waitUntil: 'domcontentloaded'});
  await p.fill('#addr', 'sonnet://keys/'); await p.press('#addr', 'Enter');
  await p.fill('#kMn', d.legal); await p.click('#kRestore');
  await p.waitForFunction(() => document.getElementById('kId').textContent !== 'なし');
  const out = {};
  for (const [name, url] of [['first', d.t1], ['again', d.t2], ['spent', d.t1]]) {
    await p.fill('#addr', url); await p.press('#addr', 'Enter');
    await p.click('#rSend');
    await p.waitForFunction(() => /→|NG/.test((document.querySelector('#rResult .verdict') || {}).textContent || ''));
    out[name] = { verdict: await p.textContent('#rResult .verdict'),
                  art: await p.$eval('#rResult', e => (e.querySelector('svg') || {getAttribute: () => null}).getAttribute('aria-label')) };
  }
  await p.fill('#addr', d.t3); await p.press('#addr', 'Enter');
  await p.fill('#rBase', 'https://evil.test'); await p.click('#rSend');
  await p.waitForFunction(() => /NG/.test((document.querySelector('#rResult .verdict') || {}).textContent || ''));
  out.foreign = await p.textContent('#rResult');
  out.errs = errs;
  console.log(JSON.stringify(out)); await b.close();
})().catch(e => { console.error(e.message); process.exit(3); });
"""


def test_browser_registers_a_key_against_the_separate_back_end(tmp_path):
    node = shutil.which("node")
    if not node:
        pytest.skip("node not installed")
    py = os.environ.get("CHARTUI_PYTHON", sys.executable)
    if subprocess.run([py, "-c", "import fastapi, uvicorn, cryptography"], capture_output=True).returncode != 0:
        pytest.skip("the back end needs fastapi, uvicorn and cryptography in " + py)
    web, api = _port(), _port()
    env = {k: v for k, v in os.environ.items() if k != "PYTHONPATH"}
    env.update(PINKPOP_PORT=str(api), PINKPOP_HOST="127.0.0.1", PINKPOP_DATA_ROOT=str(tmp_path), CURE_API_TOKENS=json.dumps({"a" * 40: "qpu_admin"}),
               PPC_PASS_SECRET=SECRET, PASS_CORS_ORIGINS=f"http://127.0.0.1:{web}")
    server = subprocess.Popen([py, "-W", "ignore", "-m", "pinkpop.service"], cwd=CHARTUI, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    static = ThreadingHTTPServer(("127.0.0.1", web), partial(SimpleHTTPRequestHandler, directory=str(REPO / "desktop" / "sonnet")))
    static.RequestHandlerClass.log_message = lambda *a: None
    threading.Thread(target=static.serve_forever, daemon=True).start()
    try:
        for _ in range(200):
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{api}/api/v1/pinkpop/health", timeout=1) as r:
                    if r.status == 200:
                        break
            except Exception:
                if server.poll() is not None:
                    pytest.skip("the back end did not start: " + (server.stdout.read() or "")[-300:])
                time.sleep(0.1)
        else:
            pytest.skip("the back end did not answer in time")
        doc = load(str(REPO / "ppc_sdk" / "data" / "inputs" / "sample_input.json"))
        now = int(time.time())
        mk = lambda: P.entry_url(P.issue(doc, "poppass", SECRET.encode(), now)[0]["ticket"], "poppass").replace("https://play.example.test", f"http://127.0.0.1:{api}")
        d = {"legal": LEGAL, "t1": mk(), "t2": mk(), "t3": mk()}
        (tmp_path / "t.js").write_text(JS, encoding="utf-8")
        run = subprocess.run([node, str(tmp_path / "t.js"), f"http://127.0.0.1:{web}/index.html", json.dumps(d)], capture_output=True, text=True, timeout=120)
        if "Cannot find module" in run.stderr:
            pytest.skip("playwright not available")
        assert run.returncode == 0, run.stderr[-800:]
        r = json.loads(run.stdout)
    finally:
        server.terminate()
        try:
            server.wait(timeout=10)
        except subprocess.TimeoutExpired:
            server.kill()
        static.shutdown()
    assert r["errs"] == []
    assert "POST /keys → 201" in r["first"]["verdict"] and r["first"]["art"].startswith("201 ")
    assert "POST /keys → 200" in r["again"]["verdict"] and r["again"]["art"].startswith("200 ")
    assert "入場 → 403" in r["spent"]["verdict"] and r["spent"]["art"] is None
    assert "ゲームのホストではありません" in r["foreign"]
    kid = G.key_from_mnemonic(LEGAL).id
    reg = json.loads((tmp_path / "pass" / "keys.json").read_text())
    assert [e["key_id"] for e in reg["seats"].values()] == [kid]
