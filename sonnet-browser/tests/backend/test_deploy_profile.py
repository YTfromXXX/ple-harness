import importlib.util
import json
import pathlib
import subprocess
import sys
import pytest

ROOT = pathlib.Path(__file__).resolve().parents[3]
spec = importlib.util.spec_from_file_location("mp", ROOT / "sonnet-browser/deploy/make_profile.py")
mp = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mp)


def site(tld, name="demo", **kw):
    return json.loads(mp.build(tld, name, **kw)["site.json"])


def test_online_and_com_profiles_differ_in_role_and_downloads():
    on, com = site("online"), site("com")
    assert on["host"] == "sonnet-browser-demo.online" and on["role"] == "monitor" and on["downloads"] is None
    assert com["host"] == "sonnet-browser-demo.com" and com["role"] == "app" and com["downloads"]["apk"] is None and "not built" in com["downloads"]["apkNote"]
    for s in (on, com):
        assert s["holdsKeysOrTokens"] is False and s["isProvisional"] is True and s["configured"] == {"dns": False, "tls": False, "hosting": False, "note": s["configured"]["note"]}


@pytest.mark.parametrize("tld,name", [("org", "demo"), ("online", ""), ("online", "Demo"), ("online", "a_b"), ("online", "a--b"), ("online", "-a"), ("online", "a-"), ("online", "x" * 41),
                                      ("online", "a.b"), ("online", "a/b"), ("online", "evil.com#"), ("com", None), ("com", 5)])
def test_bad_names_and_tlds_are_refused(tld, name):
    with pytest.raises(mp.ProfileError):
        mp.build(tld, name)


@pytest.mark.parametrize("origin", ["http://sig2.online", "https://evil.com", "https://sig2.online.evil.com", "https://user@sig2.online", "https://sig2.online/path", "https://*.sig2.online",
                                    "//sig2.online", "sig2.online", "https://sig2.online:8443", "javascript:1", 5])
def test_api_origin_must_be_https_and_on_the_allow_list(origin):
    with pytest.raises(mp.ProfileError):
        mp.build("online", "demo", api_origin=origin)


def test_allowed_origins_end_up_in_connect_src_only():
    for o in ("https://cure-api.com", "https://sig2.online", "https://sonnet-browser-demo.com"):
        h = mp.build("com", "demo", api_origin=o)["_headers"]
        assert "connect-src 'self' " + o + ";" in h
    assert "connect-src 'self';" in mp.build("com", "demo")["_headers"]


def test_headers_are_hardened_and_strict_has_no_unsafe_or_third_party_sources():
    strict = mp.build("online", "demo", mode="strict")["_headers"]
    assert "unsafe-inline" not in strict and "unsafe-eval" not in strict and "https://" not in strict.split("Strict-Transport")[0] and "*" not in strict.split("/*.wasm")[0].replace("/*\n", "")
    assert "default-src 'none'" in strict and "frame-ancestors 'none'" in strict and "base-uri 'none'" in strict
    for needed in ("Strict-Transport-Security", "X-Content-Type-Options: nosniff", "Referrer-Policy: no-referrer", "Permissions-Policy", "application/wasm", "attachment"):
        assert needed in strict
    compat = mp.build("online", "demo", mode="compat")["_headers"]
    assert "'unsafe-inline'" in compat and "unsafe-eval" not in compat
    with pytest.raises(mp.ProfileError):
        mp.build("online", "demo", mode="off")


def test_the_scan_names_what_blocks_strict_csp_in_todays_page():
    gaps = mp.scan_page_gaps((ROOT / "sonnet-browser/desktop/sonnet/index.html").read_text(encoding="utf-8"))
    assert "inline <style>" in gaps and any(g.startswith("inline event handler") for g in gaps) and any("fonts.googleapis.com" in g for g in gaps)
    assert site("online", mode="strict")["strictCspBlockedBy"] == gaps
    assert mp.scan_page_gaps('<link rel="stylesheet" href="a.css"><script src="a.js"></script>') == []


def test_output_is_deterministic_and_secret_free(tmp_path):
    a, b = mp.build("com", "demo", "https://cure-api.com"), mp.build("com", "demo", "https://cure-api.com")
    assert a == b
    text = "".join(a.values())
    for bad in ("sk-", "AIza", "hf_", "ghp_", "@", "BEGIN", "token", "secret"):
        assert bad not in text, bad
    r = subprocess.run([sys.executable, str(ROOT / "sonnet-browser/deploy/make_profile.py"), "--tld", "online", "--name", "demo", "--out", str(tmp_path)], capture_output=True, text=True)
    assert r.returncode == 0 and r.stdout.startswith("[profile] host=sonnet-browser-demo.online role=monitor") and (tmp_path / "_headers").is_file()
    r = subprocess.run([sys.executable, str(ROOT / "sonnet-browser/deploy/make_profile.py"), "--tld", "online", "--name", "Bad Name"], capture_output=True, text=True)
    assert r.returncode == 2
