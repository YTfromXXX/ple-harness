"""keyreg/1: σ2 public-key registration at Pop Pass login (Python, launcher and browser)."""

import json
import shutil
import subprocess
from pathlib import Path

import pytest

pytest.importorskip("cryptography")

from ppc_sdk import keyreg as R
from ppc_sdk import launcher_adapter as LA
from ppc_sdk import notebook_item as N
from ppc_sdk import passlogin as P
from ppc_sdk import sigma2 as G
from ppc_sdk.inputs import load
from ppc_sdk.ocarina import phrase

REPO = Path(__file__).resolve().parents[2]
PAGE = REPO / "desktop" / "sonnet" / "index.html"
NOW = 1_800_000_000
SECRET = b"s" * 32
LEGAL = "legal winner thank year wave sausage worth useful legal winner thank yellow"


@pytest.fixture(autouse=True)
def _env(monkeypatch):
    monkeypatch.delenv("CURE_API_TOKENS", raising=False)
    monkeypatch.delenv(P.SECRET_ENV, raising=False)
    monkeypatch.delenv(P.HOSTS_ENV, raising=False)


def _doc():
    return load(str(REPO / "ppc_sdk" / "data" / "inputs" / "sample_input.json"))


def _admit(i=0, secret=SECRET):
    t = P.issue(_doc(), "poppass", secret, NOW)[i]
    return P.admit(P.entry_url(t["ticket"], "poppass"), secret, NOW, set())


def _ch(i=0, now=NOW):
    return R.challenge(_admit(i), SECRET, now)


class TestRegistry:
    def test_register_then_trusted_and_persisted(self, tmp_path):
        reg, k = R.Registry(tmp_path / "keys.json"), G.key_from_mnemonic(LEGAL)
        a = _admit()
        r = reg.register(R.request(R.challenge(a, SECRET, NOW), k), SECRET, NOW + 10)
        assert r == {"action": "registered", "round": a.round, "seat": a.seat, "key_id": k.id}
        again = R.Registry(tmp_path / "keys.json")
        assert again.trusted(a.round, a.seat) == {k.id} and again.trusted(a.round, "Z") == set()
        stored = (tmp_path / "keys.json").read_text()
        assert k.private.hex() not in stored and G._b64(k.private) not in stored
        assert reg.register(R.request(_ch(), k), SECRET, NOW + 20)["action"] == "unchanged"

    def test_challenge_single_use_and_expiry(self):
        reg, k = R.Registry(), G.generate()
        ch = _ch()
        reg.register(R.request(ch, k), SECRET, NOW)
        with pytest.raises(R.RegError, match="already used"):
            reg.register(R.request(ch, k), SECRET, NOW + 1)
        with pytest.raises(R.RegError, match="expired"):
            R.Registry().register(R.request(_ch(), k), SECRET, NOW + R.TTL)

    def test_forged_or_foreign_tokens(self):
        k = G.generate()
        with pytest.raises(R.RegError, match="bad signature"):
            R.Registry().register(R.request(_ch(), k), b"x" * 32, NOW)
        ticket = P.issue(_doc(), "poppass", SECRET, NOW)[0]["ticket"]     # a login ticket is not a challenge
        with pytest.raises(R.RegError):
            R.Registry().register(R.request(ticket, k), SECRET, NOW)
        body, sig = _ch().split(".")
        edited = P._b64(json.dumps(dict(json.loads(P._unb64(body)), seat="B"), separators=(",", ":"), sort_keys=True).encode())
        with pytest.raises(R.RegError, match="bad signature"):
            R.Registry().register(R.request(f"{edited}.{sig}", k), SECRET, NOW)

    def test_proof_must_match_pub(self):
        a, b, ch = G.generate(), G.generate(), _ch()
        req = dict(R.request(ch, a), pub=R.request(ch, b)["pub"])
        with pytest.raises(R.RegError, match="does not prove"):
            R.Registry().register(req, SECRET, NOW)
        with pytest.raises(R.RegError, match="base64url"):
            R.Registry().register({"challenge": ch}, SECRET, NOW)

    def test_seat_mismatch_and_memorial(self):
        with pytest.raises(R.RegError, match="another seat"):
            R.Registry().register(R.request(_ch(0), G.generate()), SECRET, NOW, seat=_admit(1).seat)
        retired = {"qpu_pass": {"round": 1, "seats": [{"seat": "D", "backend": "ibm_old", "status": "retired"}]}}
        t = P.issue(retired, "poppass", SECRET, NOW)[0]["ticket"]
        mem = P.admit(P.entry_url(t, "poppass"), SECRET, NOW, set())
        assert mem.ok and mem.mode == "view"
        with pytest.raises(R.RegError, match="memorial"):
            R.challenge(mem, SECRET, NOW)
        with pytest.raises(R.RegError, match="not admitted"):
            R.challenge(P.Admission(False, "x"), SECRET, NOW)

    def test_rotation_needs_old_key(self):
        reg, old, new, other = R.Registry(), G.generate(), G.generate(), G.generate()
        a = _admit()
        reg.register(R.request(_ch(), old), SECRET, NOW)
        with pytest.raises(R.RegError, match="already has key"):
            reg.register(R.request(_ch(), new), SECRET, NOW)
        with pytest.raises(R.RegError, match="already has key"):
            reg.register(R.request(_ch(), new, old=other), SECRET, NOW)
        ch = _ch()
        stolen = R.request(ch, new, old=old)
        with pytest.raises(R.RegError):          # endorsement is bound to the new key
            reg.register(dict(R.request(ch, other), endorse=stolen["endorse"]), SECRET, NOW)
        assert reg.register(R.request(_ch(), new, old=old), SECRET, NOW)["action"] == "rotated"
        assert reg.trusted(a.round, a.seat) == {new.id}
        assert reg.doc["log"][-1]["replaced"] == old.id

    def test_admin_revoke(self):
        reg, lost, fresh = R.Registry(), G.generate(), G.generate()
        a = _admit()
        reg.register(R.request(_ch(), lost), SECRET, NOW)
        assert reg.revoke(a.round, a.seat, NOW, "lost phone")["key_id"] == lost.id
        assert reg.trusted(a.round, a.seat) == set()
        assert reg.register(R.request(_ch(), fresh), SECRET, NOW)["action"] == "registered"
        with pytest.raises(R.RegError, match="no key"):
            reg.revoke(a.round, "Z", NOW, "x")


class TestLauncher:
    def _lau(self, tmp_path, **kw):
        return LA.LocalLauncher(tmp_path, SECRET, clock=lambda: NOW, registry=R.Registry(tmp_path / "k.json"), **kw)

    def _url(self, i=0):
        return P.entry_url(P.issue(_doc(), "launcher", SECRET, NOW)[i]["ticket"], "launcher")

    def test_signed_by_registered_key(self, tmp_path):
        lau, k = self._lau(tmp_path, require_sigma=True), G.generate()
        s = lau.launch(self._url())
        assert s.challenge and lau.register_key(s, R.request(s.challenge, k))["key_id"] == k.id
        with pytest.raises(LA.LaunchError, match="unsigned"):
            lau.handoff(s, N.sample().to_doc(), phrase(40, 3.0))
        with pytest.raises(G.SigmaError, match="not registered"):
            lau.handoff(s, N.sample().to_doc(), G.sign_score(phrase(40, 3.0), G.generate()))
        got = lau.handoff(s, N.sample().to_doc(), G.sign_score(phrase(40, 3.0), k))
        assert got["signer"] == k.id and lau.close(s)["signer"] == k.id

    def test_unregistered_seat_and_cross_session(self, tmp_path):
        lau = self._lau(tmp_path)
        s1, s2 = lau.launch(self._url(0)), lau.launch(self._url(1))
        with pytest.raises(LA.LaunchError, match="no registered key"):
            lau.handoff(s1, N.sample().to_doc(), G.sign_score(phrase(40, 3.0), G.generate()))
        assert lau.handoff(s1, N.sample().to_doc(), phrase(40, 3.0))["signer"] is None   # unsigned allowed here
        with pytest.raises(LA.LaunchError, match="another session"):
            lau.register_key(s2, R.request(s1.challenge, G.generate()))
        plain = LA.LocalLauncher(tmp_path / "p", SECRET, clock=lambda: NOW)
        s = plain.launch(self._url(2))
        assert s.challenge is None
        with pytest.raises(LA.LaunchError, match="no key registry"):
            plain.register_key(s, {})

    def test_demo(self, tmp_path):
        r = LA.demo(tmp_path, now=NOW)
        assert r["registered"]["action"] == "registered" and r["manifest"]["signer"] == r["registered"]["key_id"]


JS = r"""
const {chromium} = require('playwright');
(async () => {
  const d = JSON.parse(require('fs').readFileSync(process.argv[3], 'utf8'));
  const b = await chromium.launch(); const errs = [];
  const p = await b.newPage(); p.on('pageerror', e => errs.push(e.message));
  await p.route(/fonts\.(googleapis|gstatic)\.com/, r => r.abort());
  await p.goto('file://' + process.argv[2], {waitUntil: 'domcontentloaded'});
  const out = await p.evaluate(async d => {
    const k = await Sigma2.keyFromMnemonic(d.legal), old = await Sigma2.keyFromMnemonic(d.legal, "", 1);
    const r = { plain: await Sigma2.keyregRequest(d.ch1, k), rotate: await Sigma2.keyregRequest(d.ch2, k, old) };
    try { await Sigma2.keyregRequest("not a token", k); r.bad = "accepted"; } catch (e) { r.bad = e.message; }
    return r;
  }, d);
  // UI: no key yet → button disabled; restore a key, open the ticket URL, sign the challenge
  await p.fill('#addr', d.url); await p.press('#addr', 'Enter');
  out.disabledWithoutKey = await p.isDisabled('#rSign');
  await p.fill('#addr', 'sonnet://keys/'); await p.press('#addr', 'Enter');
  await p.fill('#kMn', d.legal); await p.click('#kRestore'); await p.waitForFunction(() => document.getElementById('kId').textContent !== 'なし');
  await p.fill('#addr', d.url); await p.press('#addr', 'Enter');
  out.keyShown = await p.textContent('#rKey');
  await p.click('#rResult + details > summary'); await p.fill('#rCh', d.ch3); await p.click('#rSign');
  await p.waitForFunction(() => /"challenge"/.test(document.getElementById('exportOut').textContent));
  out.uiReq = JSON.parse(await p.textContent('#exportOut'));
  out.errs = errs;
  console.log(JSON.stringify(out)); await b.close();
})().catch(e => { console.error(e.message); process.exit(3); });
"""


def test_browser_requests_accepted_by_python(tmp_path):
    node = shutil.which("node")
    if not node:
        pytest.skip("node not installed")
    import time
    now = int(time.time())                 # the page pre-checks the ticket against the real clock
    t = P.issue(_doc(), "poppass", SECRET, now)[0]
    url = P.entry_url(t["ticket"], "poppass")
    a = P.admit(url, SECRET, now, set())
    ch = [R.challenge(a, SECRET, now) for _ in range(3)]
    d = {"legal": LEGAL, "ch1": ch[0], "ch2": ch[1], "ch3": ch[2], "url": url}
    (tmp_path / "d.json").write_text(json.dumps(d), encoding="utf-8")
    (tmp_path / "t.js").write_text(JS, encoding="utf-8")
    run = subprocess.run([node, str(tmp_path / "t.js"), str(PAGE), str(tmp_path / "d.json")],
                         capture_output=True, text=True, timeout=120)
    if "Cannot find module" in run.stderr:
        pytest.skip("playwright not available")
    assert run.returncode == 0, run.stderr[-600:]
    r = json.loads(run.stdout)
    assert r["errs"] == [] and "keyreg/1 token" in r["bad"]
    k, old = G.key_from_mnemonic(LEGAL), G.key_from_mnemonic(LEGAL, account=1)
    assert r["plain"] == R.request(ch[0], k)                      # Ed25519 is deterministic
    assert r["rotate"] == R.request(ch[1], k, old=old)
    reg = R.Registry()
    reg.register(R.request(R.challenge(a, SECRET, now), old), SECRET, now)
    assert reg.register(r["rotate"], SECRET, now)["action"] == "rotated"
    assert r["disabledWithoutKey"] and k.id in r["keyShown"]
    assert R.Registry().register(r["uiReq"], SECRET, now) == {"action": "registered", "round": a.round, "seat": a.seat, "key_id": k.id}
