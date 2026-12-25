import json
import os
import pathlib
import shutil
import subprocess
import sys
import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
CHARTUI = os.environ.get("CHARTUI_PATH")
pytestmark = pytest.mark.skipif(not CHARTUI or shutil.which("node") is None, reason="set CHARTUI_PATH to a ChartUI checkout (and have Node) to run the cross-language check")

JS = """
import * as lib from "./workers/mail-pairing/src/lib.js";
const enc = (s) => new TextEncoder().encode(s);
const raw = enc("From: a@b.c\\r\\nAuthentication-Results: mx.cloudflare.net; spf=pass; dkim=pass; dmarc=pass\\r\\n\\r\\nbody");
let sent;
const m = { raw: new Blob([raw]).stream(), rawSize: raw.length, setReject() {} };
const st = await lib.handle(m, { HANDSHAKE_URL: "https://cure-api.com/handshake", HANDSHAKE_HMAC_KEY: "__KEY__" },
  { fetch: async (u, i) => { sent = i; return { status: 202 }; }, now: () => 1798261200, rand: (n) => Uint8Array.from({ length: n }, (_, i) => (i * 11 + 5) % 256) });
console.log(JSON.stringify({ st, body: new TextDecoder().decode(sent.body), sig: sent.headers["x-handshake-signature"] }));
"""
KEY = "w" * 40


def test_a_worker_request_is_accepted_by_the_chartui_validator_once():
    out = subprocess.run(["node", "--input-type=module", "-e", JS.replace("__KEY__", KEY)], cwd=ROOT, capture_output=True, text=True, timeout=60)
    assert out.returncode == 0, out.stderr
    got = json.loads(out.stdout)
    assert got["st"] == "posted"
    code = (
        "import sys, json; sys.path.insert(0, %r)\n"
        "from python_vm_api import cure_bridge as cb, nonce_store as ns\n"
        "d = json.loads(sys.stdin.read()); s = ns.InMemoryNonceStore(400)\n"
        "a = cb.handle_worker_request(d['body'].encode(), d['sig'], %r, s, now=1798261200)\n"
        "b = cb.handle_worker_request(d['body'].encode(), d['sig'], %r, s, now=1798261200)\n"
        "c = cb.handle_worker_request(d['body'].encode(), d['sig'], b'wrong-key-wrong-key-wrong!!', ns.InMemoryNonceStore(400), now=1798261200)\n"
        "print(json.dumps([a, b, c]))\n" % (CHARTUI, KEY.encode(), KEY.encode()))
    r = subprocess.run([sys.executable, "-c", code], input=json.dumps(got), capture_output=True, text=True, cwd=CHARTUI)
    assert r.returncode == 0, r.stderr
    a, b, c = json.loads(r.stdout)
    assert a["accepted"] is True and a["isProvisional"] is True
    assert b["reasons"] == ["nonce_replay"]
    assert c["reasons"] == ["bad_signature"]
