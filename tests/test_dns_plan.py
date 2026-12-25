import base64
import importlib.util
import os
import pathlib
import subprocess
import sys
import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("dp", ROOT / "deploy/dns/dns_plan.py")
dp = importlib.util.module_from_spec(spec)
spec.loader.exec_module(dp)
D = "sig2.online"
KEY = base64.b64encode(os.urandom(294)).decode()          # a random blob with an RSA-2048-sized public key length: only the FORMAT is linted


def good(extra=""):
    return f"""
@ 3600 IN MX 10 mx1.mail.example.
@ 3600 IN MX 20 mx2.mail.example.
@ 3600 IN TXT "v=spf1 include:_spf.mail.example -all"
s1._domainkey 3600 IN TXT "v=DKIM1; k=rsa; p={KEY}"
_dmarc 3600 IN TXT "v=DMARC1; p=quarantine; rua=mailto:dmarc-reports@{D}; adkim=s; aspf=s"
@ 3600 IN CAA 0 issue "ca.example"
{extra}"""


def lint(text, mode="mail", domain=D):
    return dp.lint(dp.parse_zone(text, domain), domain, mode)


def test_a_complete_mail_zone_passes_clean():
    assert lint(good()) == ([], [])


def test_the_templates_fail_until_every_placeholder_is_filled():
    for mode in ("mail", "no-mail"):
        err, _ = lint(dp.template(D, mode), mode)
        assert any("PLACEHOLDER" in e for e in err) or mode == "no-mail"
    assert any("PLACEHOLDER" in e for e in lint(dp.template(D, "mail"))[0])
    t = dp.template(D, "mail")
    assert "<MX_HOST_1>" in t and "<DKIM_PUBLIC_KEY_FROM_PROVIDER>" in t and "<SPF_INCLUDE_FROM_PROVIDER>" in t and "@" not in t.replace("<REPORT_MAILBOX>@" + D, "").replace("@ ", "")
    filled = (t.replace("<MX_HOST_1>", "mx1.mail.example").replace("<MX_HOST_2>", "mx2.mail.example").replace("<SPF_INCLUDE_FROM_PROVIDER>", "_spf.mail.example")
              .replace("<DKIM_PUBLIC_KEY_FROM_PROVIDER>", KEY).replace("<REPORT_MAILBOX>", "dmarc-reports").replace("<CERTIFICATE_AUTHORITY_DOMAIN>", "ca.example"))
    err, warn = lint(filled)
    assert err == [] and any("~all" in w for w in warn) and any("p=none" in w for w in warn)


def test_no_mail_template_is_valid_as_is():
    err, warn = lint(dp.template(D, "no-mail").replace("<CERTIFICATE_AUTHORITY_DOMAIN>", "ca.example"), "no-mail")
    assert err == [], err


@pytest.mark.parametrize("zone,needle", [
    (good().replace("-all", "+all"), "SPF must"),
    (good().replace("-all", "?all"), "SPF must"),
    (good().replace(' -all"', '"'), "must end"),
    (good().replace("include:_spf.mail.example -all", "ptr -all"), "ptr"),
    (good('@ 3600 IN TXT "v=spf1 -all"'), "exactly one SPF"),
    (good().replace('"v=spf1 include:_spf.mail.example -all"', '"v=spf1 -all"'), "block all of your own mail"),
    (good().replace("include:_spf.mail.example", " ".join("include:i%d.example" % i for i in range(11))), "more than 10"),
    (good().replace("@ 3600 IN MX 10 mx1.mail.example.", "@ 3600 IN MX 10 192.0.2.1"), "MX must"),
    (good().replace("@ 3600 IN MX 10 mx1.mail.example.\n", "").replace("@ 3600 IN MX 20 mx2.mail.example.\n", ""), "no MX"),
    (good().replace("p=quarantine", "p=maybe"), "DMARC p="),
    (good().replace('_dmarc 3600 IN TXT "v=DMARC1; p=quarantine; rua=mailto:dmarc-reports@sig2.online; adkim=s; aspf=s"', ""), "exactly one DMARC"),
    (good().replace("v=DKIM1", "v=DKIM2"), "malformed"),
    (good().replace(KEY, "not base64 !!"), "base64"),
    (good().replace(KEY, ""), "empty"),
    (good().replace(KEY, "-----BEGIN PRIVATE KEY-----"), "private key"),
    (good('* 3600 IN TXT "x"'), "wildcard"),
])
def test_bad_zones_are_caught(zone, needle):
    err, _ = lint(zone)
    assert any(needle in e for e in err), (needle, err)


def test_warnings_for_weak_but_valid_setups():
    _, w = lint(good().replace("p=quarantine", "p=none"))
    assert any("p=none" in x for x in w)
    _, w = lint(good().replace("; adkim=s; aspf=s", "; pct=50"))
    assert any("pct" in x for x in w)
    _, w = lint(good().replace("mailto:dmarc-reports@sig2.online", "mailto:r@other.example"))
    assert any("outside this domain" in x for x in w)
    _, w = lint(good().replace('@ 3600 IN CAA 0 issue "ca.example"', ""))
    assert any("CAA" in x for x in w)
    _, w = lint(good().replace(KEY, base64.b64encode(os.urandom(100)).decode()))
    assert any("2048" in x for x in w)
    _, w = lint(good().replace("include:_spf.mail.example", " ".join("include:i%d.example" % i for i in range(7))))
    assert any("lookups" in x for x in w)


def test_no_mail_domain_rules():
    nm = lambda s: lint(s, "no-mail")[0]
    base = '@ 3600 IN MX 0 .\n@ 3600 IN TXT "v=spf1 -all"\n_dmarc 3600 IN TXT "v=DMARC1; p=reject"\n@ 3600 IN CAA 0 issue "ca.example"\n'
    assert nm(base) == []
    assert any("null MX" in e for e in nm(base.replace("@ 3600 IN MX 0 .", "@ 3600 IN MX 10 mx.example.")))
    assert any("exactly v=spf1 -all" in e for e in nm(base.replace('"v=spf1 -all"', '"v=spf1 include:x.example -all"')))
    assert any("p=reject" in e for e in nm(base.replace("p=reject", "p=none")))


@pytest.mark.parametrize("bad", ["", "evil", "a b.com", "UPPER.com", "http://x.com", "x.com/path", "a..com", "x@y.com", None, 5])
def test_domains_are_validated(bad):
    with pytest.raises(dp.PlanError):
        dp.template(bad)


def test_template_options_and_cli(tmp_path):
    with pytest.raises(dp.PlanError):
        dp.template(D, "weird")
    with pytest.raises(dp.PlanError):
        dp.template(D, "mail", "Bad Selector")
    z = tmp_path / "z.txt"
    z.write_text(good())
    r = subprocess.run([sys.executable, str(ROOT / "deploy/dns/dns_plan.py"), "lint", str(z), "--domain", D], capture_output=True, text=True)
    assert r.returncode == 0 and "errors=0 warnings=0" in r.stdout
    z.write_text(dp.template(D))
    r = subprocess.run([sys.executable, str(ROOT / "deploy/dns/dns_plan.py"), "lint", str(z), "--domain", D], capture_output=True, text=True)
    assert r.returncode == 1 and "ERROR" in r.stdout
    assert subprocess.run([sys.executable, str(ROOT / "deploy/dns/dns_plan.py"), "lint", str(z), "--domain", "bad domain"], capture_output=True).returncode == 2


def test_the_tool_never_touches_the_network_or_holds_keys():
    src = (ROOT / "deploy/dns/dns_plan.py").read_text()
    for bad in ("import socket", "import urllib", "import requests", "subprocess", "dns.resolver", "getenv", "environ"):
        assert bad not in src, bad


def test_cloudflare_routing_template_and_a_filled_copy_lints_clean():
    t = dp.template("cure-api.com", "mail", provider="cloudflare-routing")
    for needed in ("route1.mx.cloudflare.net.", "route2.mx.cloudflare.net.", "route3.mx.cloudflare.net.", "include:_spf.mx.cloudflare.net", "cf2024-1._domainkey", "<DKIM_PUBLIC_KEY_FROM_CLOUDFLARE>"):
        assert needed in t
    err, _ = dp.lint(dp.parse_zone(t, "cure-api.com"), "cure-api.com")
    assert any("PLACEHOLDER" in e for e in err)
    filled = (t.replace("<PRIORITY_1_FROM_DASHBOARD>", "10").replace("<PRIORITY_2_FROM_DASHBOARD>", "20").replace("<PRIORITY_3_FROM_DASHBOARD>", "30")
              .replace("<DKIM_PUBLIC_KEY_FROM_CLOUDFLARE>", KEY).replace("<REPORT_MAILBOX>", "dmarc-reports").replace("<CERTIFICATE_AUTHORITY_DOMAIN>", "ca.example"))
    err, warn = dp.lint(dp.parse_zone(filled, "cure-api.com"), "cure-api.com")
    assert err == [] and any("p=none" in w for w in warn)
    bad = filled.replace("_spf.mx.cloudflare.net", "spf.mx.cloudflare.net")
    assert any("underscore" in w for w in dp.lint(dp.parse_zone(bad, "cure-api.com"), "cure-api.com")[1])
    with pytest.raises(dp.PlanError):
        dp.template("cure-api.com", "mail", provider="nobody")
