"""σ2: BIP39 + SLIP-0010 + Ed25519 score signatures, Python and the browser mirror."""

import io
import json
import shutil
import subprocess
from pathlib import Path

import pytest

pytest.importorskip("cryptography")

from ppc_sdk import cli
from ppc_sdk import sigma2 as G
from ppc_sdk import sonnetscore as S
from ppc_sdk import sonnettab as T

REPO = Path(__file__).resolve().parents[2]
PAGE = REPO / "desktop" / "sonnet" / "index.html"
ZERO = "abandon " * 11 + "about"
LEGAL = "legal winner thank year wave sausage worth useful legal winner thank yellow"
SCORE = {"format": "sonnetscore/1", "bpm": 90, "time": "4/4", "sigma": None, "notes": [
    {"url": "sonnet://home/", "value": "quarter", "ties": 0, "marks": []},
    {"url": "sonnet://iqpar/scorecard", "value": "half", "ties": 0, "marks": ["segno"]},
    {"url": "https://play.example.test/play", "value": "whole", "ties": 1, "marks": ["coda"]},
    {"value": "eighth", "ties": 0, "marks": [], "tab": [3, 5], "fing": 0x07F, "leg": "L2"},
    {"url": "sonnet://ドライブ/東", "value": "sixteenth", "ties": 0, "marks": ["DC"]}]}


@pytest.fixture(autouse=True)
def _env(monkeypatch):
    monkeypatch.delenv("CURE_API_TOKENS", raising=False)
    monkeypatch.delenv(S.SIGMA_ENV, raising=False)


class TestVectors:
    def test_bip39(self):
        assert G.entropy_to_mnemonic(bytes(16)) == ZERO
        assert G.entropy_to_mnemonic(bytes([0x7F] * 16)) == LEGAL
        assert G.mnemonic_to_seed(ZERO, "TREZOR").hex() == (
            "c55257c360c07c72029aebc1b53c05ed0362ada38ead3e3e9efa3708e53495531"
            "f09a6987599d18264c1e1c92f2cf141630c7a3c4ab7c81b2f001698e7463b04")

    def test_slip10_ed25519(self):
        seed = bytes(range(16))
        k, c = G.slip10(seed, [])
        assert k.hex() == "2b4be7f19ee27bbf30c667b642d5f4aa69fd169872f8fc3059c08ebae2eb19e7"
        assert c.hex() == "90046a93de5380a72b5e45010748567d5ea02bbf6522f979e05c0d8d8ca9fffb"
        assert G.slip10(seed, [G.HARD])[0].hex() == "68e0fe46dfb67e368c75379acec591dad19df3cde26e63b93a8e704f1dade7a3"
        with pytest.raises(G.SigmaError, match="hardened"):
            G.slip10(seed, [0])

    def test_rfc8032(self):
        k = G.key_from_private(bytes.fromhex("9d61b19deffd5a60ba844af492ec2cc44449c5697b326919703bac031cae7f60"))
        assert k.public.hex() == "d75a980182b10ab7d54bfed3c964073a0ee172f3daa62325af021a68f707511a"


class TestMnemonic:
    @pytest.mark.parametrize("n", [12, 15, 18, 21, 24])
    def test_roundtrip(self, n):
        m = G.new_mnemonic(n)
        assert len(m.split()) == n and G.entropy_to_mnemonic(G.mnemonic_to_entropy(m)) == m

    def test_typos_refused(self):
        w = LEGAL.split()
        with pytest.raises(G.SigmaError, match="checksum"):
            G.key_from_mnemonic(" ".join([w[1], w[0]] + w[2:]))
        with pytest.raises(G.SigmaError, match="not in the BIP39"):
            G.key_from_mnemonic(LEGAL.replace("winner", "winnar"))
        with pytest.raises(G.SigmaError, match="12, 15"):
            G.key_from_mnemonic("abandon about")

    def test_case_space_insensitive_and_accounts_differ(self):
        a = G.key_from_mnemonic(LEGAL)
        assert G.key_from_mnemonic("  " + LEGAL.upper().replace(" ", "   ") + "\n").public == a.public
        assert G.key_from_mnemonic(LEGAL, account=1).public != a.public
        assert G.key_from_mnemonic(LEGAL, "pass").public != a.public
        assert a.private not in repr(a).encode() and a.private.hex() not in repr(a)


class TestSign:
    def test_sign_verify_and_tamper(self):
        k = G.key_from_mnemonic(LEGAL)
        s = G.sign_score(SCORE, k)
        assert G.verify_score(s) == k.id and G.verify_score(s, {k.id}) == k.id
        with pytest.raises(G.SigmaError, match="not registered"):
            G.verify_score(s, {"0" * 16})
        bad = json.loads(json.dumps(s))
        bad["notes"][1]["value"] = "whole"
        with pytest.raises(G.SigmaError, match="does not match"):
            G.verify_score(bad)
        other = G.sign_score(SCORE, G.generate())
        swapped = dict(s, sigma=s["sigma"].rsplit(":", 1)[0] + ":" + other["sigma"].rsplit(":", 1)[1])
        with pytest.raises(G.SigmaError):
            G.verify_score(swapped)

    def test_sigma1_and_junk_rejected(self):
        s1 = S.sign(SCORE, b"k" * 32)
        for sig in (s1["sigma"], None, "s2:abc:def", "s2:" + "A" * 43 + ":" + "A" * 85 + "!"):
            with pytest.raises(G.SigmaError):
                G.verify_score(dict(SCORE, sigma=sig))
        with pytest.raises(G.SigmaError, match="cannot sign"):
            G.sign_score(SCORE, G.Key(public=G.generate().public))

    def test_sntab_carries_sigma(self):
        s = G.sign_score(SCORE, G.key_from_mnemonic(LEGAL))
        assert G.verify_score(T.loads(T.dumps(s))) == G.key_from_mnemonic(LEGAL).id

    def test_cli(self, tmp_path, monkeypatch, capsys):
        f = tmp_path / "s.sntab"
        f.write_text(T.dumps(SCORE), encoding="utf-8")
        monkeypatch.setattr("sys.stdin", io.StringIO(LEGAL + "\n"))
        assert cli.main(["sigma2", "sign", str(f)]) == 0
        kid = G.key_from_mnemonic(LEGAL).id
        assert cli.main(["sigma2", "verify", str(f), "--trust", kid]) == 0
        assert f"OK  signed by {kid}" in capsys.readouterr().out
        assert cli.main(["sigma2", "verify", str(f), "--trust", "x"]) == 1
        assert cli.main(["sigma2", "new", "--words", "24"]) == 0
        words = [ln for ln in capsys.readouterr().out.splitlines() if ln.startswith("  ")][0].split()
        assert len(words) == 24 and G.mnemonic_to_entropy(" ".join(words))

    def test_browser_wordlist_is_generated(self):
        text = (REPO / "desktop" / "sonnet" / "bip39_english.data.js").read_text(encoding="utf-8")
        assert json.loads(text.split("window.SONNET_BIP39 = ", 1)[1].rstrip().rstrip(";")) == G.WORDS
        assert G.WORDLIST_SHA256 in text


JS = r"""
const {chromium} = require('playwright');
(async () => {
  const d = JSON.parse(require('fs').readFileSync(process.argv[3], 'utf8'));
  const b = await chromium.launch(); const errs = [];
  const p = await b.newPage(); p.on('pageerror', e => errs.push(e.message));
  await p.route(/fonts\.(googleapis|gstatic)\.com/, r => r.abort());
  await p.goto('file://' + process.argv[2], {waitUntil: 'domcontentloaded'});
  const out = await p.evaluate(async d => {
    const r = {};
    r.zero = await Sigma2.entropyToMnemonic(new Uint8Array(16));
    r.legalEnt = Sigma2.hex(await Sigma2.mnemonicToEntropy(d.legal));
    r.seed = Sigma2.hex(await Sigma2.mnemonicToSeed(d.zero, "TREZOR"));
    const k = await Sigma2.keyFromMnemonic(d.legal);
    r.id = k.id; r.pub = Sigma2.hex(k.public);
    r.sigma = (await Sigma2.signScore(d.score, k)).sigma;
    r.verifyPy = await Sigma2.verifyScore(d.pySigned, [k.id]);
    try { await Sigma2.verifyScore(d.tampered); r.tamper = "accepted"; } catch (e) { r.tamper = e.message; }
    try { await Sigma2.mnemonicToEntropy(d.swapped); r.swap = "accepted"; } catch (e) { r.swap = e.message; }
    r.loads = SonnetTab.loads(d.tab);
    r.fresh = await Sigma2.newMnemonic(24);
    const g = await Sigma2.generate(); r.genSigned = await Sigma2.signScore(d.score, g);
    return r;
  }, d);
  // the key page: restore, sign the live score as .sntab, verify it, save/load in IndexedDB
  await p.click('[data-go="sonnet://keys/"]');
  await p.fill('#kMn', d.legal); await p.click('#kRestore'); await p.waitForFunction(() => document.getElementById('kId').textContent !== 'なし');
  out.pageId = await p.textContent('#kId'); out.mnCleared = await p.inputValue('#kMn');
  await p.click('#kSignT'); await p.waitForFunction(() => /#sigma s2:/.test(document.getElementById('exportOut').textContent));
  out.pageTab = await p.textContent('#exportOut');
  await p.fill('#kIn', out.pageTab); await p.click('#kVerify'); await p.waitForFunction(() => /OK/.test(document.getElementById('kOut').textContent));
  out.pageVerify = await p.textContent('#kOut');
  await p.click('#kSave'); await p.waitForFunction(() => /保存しました/.test(document.getElementById('kOut').textContent));
  await p.click('#kLoad'); await p.waitForFunction(() => /読み込みました/.test(document.getElementById('kOut').textContent));
  out.loadedSigns = await p.evaluate(async s => (await Sigma2.signScore(s, Keys.key)).sigma, d.score);
  out.errs = errs;
  console.log(JSON.stringify(out)); await b.close();
})().catch(e => { console.error(e.message); process.exit(3); });
"""


def test_browser_matches_python(tmp_path):
    node = shutil.which("node")
    if not node:
        pytest.skip("node not installed")
    k = G.key_from_mnemonic(LEGAL)
    signed = G.sign_score(SCORE, k)
    tampered = json.loads(json.dumps(signed))
    tampered["notes"][0]["ties"] = 2
    w = LEGAL.split()
    d = {"zero": ZERO, "legal": LEGAL, "score": SCORE, "pySigned": signed, "tampered": tampered,
         "swapped": " ".join([w[1], w[0]] + w[2:]), "tab": T.dumps(signed)}
    (tmp_path / "d.json").write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
    (tmp_path / "t.js").write_text(JS, encoding="utf-8")
    run = subprocess.run([node, str(tmp_path / "t.js"), str(PAGE), str(tmp_path / "d.json")],
                         capture_output=True, text=True, timeout=120)
    if "Cannot find module" in run.stderr:
        pytest.skip("playwright not available")
    assert run.returncode == 0, run.stderr[-600:]
    r = json.loads(run.stdout)
    assert r["errs"] == []
    assert r["zero"] == ZERO and r["legalEnt"] == "7f" * 16
    assert r["seed"] == G.mnemonic_to_seed(ZERO, "TREZOR").hex()
    assert r["id"] == k.id and r["pub"] == k.public.hex()
    assert r["sigma"] == signed["sigma"]                       # Ed25519 is deterministic: same bytes
    assert r["verifyPy"] == k.id and "does not match" in r["tamper"] and "checksum" in r["swap"]
    assert r["loads"] == T.loads(T.dumps(signed))
    assert G.mnemonic_to_entropy(r["fresh"]) and len(r["fresh"].split()) == 24
    assert G.verify_score(r["genSigned"]) != k.id
    assert r["pageId"] == k.id and r["mnCleared"] == ""
    assert G.verify_score(T.loads(r["pageTab"]), {k.id}) == k.id
    assert k.id in r["pageVerify"]
    assert r["loadedSigns"] == signed["sigma"]
