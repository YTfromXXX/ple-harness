#!/usr/bin/env python3
"""DNS and mail-authentication plan for the owner's domains: a zone TEMPLATE generator and an offline LINTER.

  python deploy/dns/dns_plan.py template --domain sig2.online --mode mail|no-mail [--selector s1]
  python deploy/dns/dns_plan.py lint ZONEFILE --domain sig2.online --mode mail|no-mail

It never queries DNS, never talks to a registrar and holds no key. Values that only your mail provider can give you (the SPF include, the DKIM public key, the MX hosts)
stay as <PLACEHOLDERS>; the linter fails while any placeholder is left. Zone file lines: `NAME [TTL] [IN] TYPE VALUE` (NAME `@` = the domain; relative names get the domain appended).
"""
import argparse
import base64
import binascii
import re
import sys

PLACEHOLDER = re.compile(r"<[A-Z0-9_-]+>")
LOOKUP_MECHS = ("include:", "a", "a:", "mx", "mx:", "ptr", "ptr:", "exists:", "redirect=")
DOMAIN = re.compile(r"^(?=.{4,100}$)([a-z0-9-]+\.)+[a-z]{2,}$")
SELECTOR = re.compile(r"^[a-z0-9]([a-z0-9-]{0,30}[a-z0-9])?$")


class PlanError(ValueError):
    pass


def check_domain(d):
    if not isinstance(d, str) or not DOMAIN.match(d):
        raise PlanError("domain must be a plain lowercase domain name")
    return d


def template(domain, mode="mail", selector=None, provider="generic"):
    d = check_domain(domain)
    if mode not in ("mail", "no-mail"):
        raise PlanError("mode must be mail or no-mail")
    if provider not in ("generic", "cloudflare-routing"):
        raise PlanError("provider must be generic or cloudflare-routing")
    selector = selector or ("cf2024-1" if provider == "cloudflare-routing" else "s1")
    if not SELECTOR.match(selector):
        raise PlanError("bad DKIM selector")
    lines = ["; zone TEMPLATE for %s (%s). Fill every <PLACEHOLDER> from your provider; nothing here has been applied." % (d, mode)]
    if mode == "mail" and provider == "cloudflare-routing":
        lines += ["; Cloudflare Email Routing (inbound). The dashboard can add these itself; use this to compare with what it created.",
                  "@ 3600 IN MX <PRIORITY_1_FROM_DASHBOARD> route1.mx.cloudflare.net.", "@ 3600 IN MX <PRIORITY_2_FROM_DASHBOARD> route2.mx.cloudflare.net.",
                  "@ 3600 IN MX <PRIORITY_3_FROM_DASHBOARD> route3.mx.cloudflare.net.",
                  '@ 3600 IN TXT "v=spf1 include:_spf.mx.cloudflare.net ~all"',
                  '%s._domainkey 3600 IN TXT "v=DKIM1; k=rsa; p=<DKIM_PUBLIC_KEY_FROM_CLOUDFLARE>"' % selector,
                  '_dmarc 3600 IN TXT "v=DMARC1; p=none; rua=mailto:<REPORT_MAILBOX>@%s; adkim=s; aspf=s"' % d]
    elif mode == "mail":
        lines += ["@ 3600 IN MX 10 <MX_HOST_1>.", "@ 3600 IN MX 20 <MX_HOST_2>.",
                  '@ 3600 IN TXT "v=spf1 include:<SPF_INCLUDE_FROM_PROVIDER> ~all"',
                  '%s._domainkey 3600 IN TXT "v=DKIM1; k=rsa; p=<DKIM_PUBLIC_KEY_FROM_PROVIDER>"' % selector,
                  '_dmarc 3600 IN TXT "v=DMARC1; p=none; rua=mailto:<REPORT_MAILBOX>@%s; adkim=s; aspf=s"' % d]
    else:   # the domain sends and receives no mail: say so, so nobody can spoof it
        lines += ["@ 3600 IN MX 0 .", '@ 3600 IN TXT "v=spf1 -all"', '*._domainkey 3600 IN TXT "v=DKIM1; p="',
                  '_dmarc 3600 IN TXT "v=DMARC1; p=reject; adkim=s; aspf=s"']
    lines += ['@ 3600 IN CAA 0 issue "<CERTIFICATE_AUTHORITY_DOMAIN>"', "; optional later: _mta-sts TXT, _smtp._tls TXT (TLS-RPT), DNSSEC at the registrar"]
    return "\n".join(lines) + "\n"


def _strip_comment(raw):
    """A `;` starts a comment only outside double quotes (TXT values such as DKIM and DMARC contain `;`)."""
    inq = False
    for i, ch in enumerate(raw):
        if ch == '"':
            inq = not inq
        elif ch == ";" and not inq:
            return raw[:i]
    return raw


def parse_zone(text, domain):
    recs = []
    for n, raw in enumerate(text.splitlines(), 1):
        line = _strip_comment(raw).strip()
        if not line:
            continue
        m = re.match(r"^(\S+)\s+(?:(\d+)\s+)?(?:IN\s+)?([A-Z]+)\s+(.*)$", line)
        if not m:
            raise PlanError("line %d is not a record" % n)
        name, _, typ, val = m.groups()
        full = domain if name == "@" else name.rstrip(".") if name.endswith(".") else "%s.%s" % (name, domain)
        recs.append({"name": full, "type": typ, "value": val.strip()})
    return recs


def _txt(val):
    return "".join(re.findall(r'"([^"]*)"', val)) if '"' in val else val


def lint(records, domain, mode="mail"):
    """Returns (errors, warnings), both lists of fixed phrases."""
    d = check_domain(domain)
    err, warn = [], []
    for r in records:
        if PLACEHOLDER.search(r["value"]) or PLACEHOLDER.search(r["name"]):
            err.append("a <PLACEHOLDER> is still in %s %s" % (r["type"], r["name"]))
        if "*" in r["name"] and "_domainkey" not in r["name"]:
            err.append("wildcard record %s" % r["name"])
        if re.search(r"-----BEGIN|PRIVATE", r["value"], re.I):
            err.append("a private key marker appears in %s" % r["name"])
    by = lambda t, n=None: [r for r in records if r["type"] == t and (n is None or r["name"] == n)]
    spf = [r for r in by("TXT", d) if _txt(r["value"]).startswith("v=spf1")]
    if len(spf) != 1:
        err.append("exactly one SPF record is required at the apex (found %d)" % len(spf))
    else:
        s = _txt(spf[0]["value"]).split()
        if s[-1] not in ("-all", "~all"):
            err.append("SPF must end with -all or ~all")
        if mode == "mail" and s[-1] == "-all" and len(s) == 2:
            err.append("SPF -all with no senders would block all of your own mail")
        if any(t.lstrip("+-~?") == "ptr" or t.startswith(("ptr:", "+ptr")) for t in s):
            err.append("SPF must not use ptr")
        if any(t in ("+all", "?all", "all") for t in s):
            err.append("SPF must not allow everyone")
        n = sum(1 for t in s[1:] if t.lstrip("+-~?").startswith(LOOKUP_MECHS))
        if n > 10:
            err.append("SPF has more than 10 DNS-lookup mechanisms")
        elif n > 5:
            warn.append("SPF already uses %d lookups; includes may add more (limit 10)" % n)
        if any(t.endswith("spf.mx.cloudflare.net") and not t.endswith("_spf.mx.cloudflare.net") for t in s):
            warn.append("SPF names spf.mx.cloudflare.net without the underscore: check the exact include string in the Cloudflare dashboard")
        if mode == "mail" and s[-1] == "~all":
            warn.append("SPF ends in ~all: move to -all once the provider's mail is confirmed to pass")
    mx = by("MX", d)
    if mode == "mail":
        if not mx:
            err.append("no MX record")
        for r in mx:
            m = re.match(r"^(\d+)\s+(\S+)$", r["value"])
            if not m or re.match(r"^\d+\.\d+\.\d+\.\d+\.?$", m.group(2)) or m.group(2) == ".":
                err.append("MX must be a priority and a host name (not an IP, not null MX) for a mail domain")
    else:
        if [r["value"] for r in mx] != ["0 ."]:
            err.append("a no-mail domain must publish exactly the null MX `0 .`")
        if spf and _txt(spf[0]["value"]).split()[1:] != ["-all"]:
            err.append("a no-mail domain's SPF must be exactly v=spf1 -all")
    dm = [r for r in by("TXT", "_dmarc." + d) if _txt(r["value"]).startswith("v=DMARC1")]
    if len(dm) != 1:
        err.append("exactly one DMARC record is required at _dmarc (found %d)" % len(dm))
    else:
        tags = dict(t.strip().split("=", 1) for t in _txt(dm[0]["value"]).split(";") if "=" in t)
        p = tags.get("p")
        if p not in ("none", "quarantine", "reject"):
            err.append("DMARC p= must be none, quarantine or reject")
        if mode == "no-mail" and p != "reject":
            err.append("a no-mail domain should use p=reject")
        if mode == "mail":
            if p == "none":
                warn.append("DMARC p=none only monitors: move to quarantine, then reject, after reading the reports")
            if "rua" not in tags:
                warn.append("DMARC has no rua= reporting address, so you will not see who sends as your domain")
            elif not re.match(r"^mailto:[^@\s]+@%s$" % re.escape(d), tags["rua"].split(",")[0]):
                warn.append("rua= is outside this domain: the receiving domain must publish an authorisation record")
        if tags.get("pct", "100") != "100":
            warn.append("DMARC pct is below 100: part of the mail is not covered")
    dk = [r for r in records if r["type"] == "TXT" and r["name"].endswith("._domainkey." + d) and not r["name"].startswith("*.")]
    if mode == "mail":
        if not dk:
            err.append("no DKIM record (<selector>._domainkey): your provider gives you the selector and public key")
        for r in dk:
            t = dict(x.strip().split("=", 1) for x in _txt(r["value"]).split(";") if "=" in x)
            if t.get("v") != "DKIM1" or t.get("k", "rsa") not in ("rsa", "ed25519"):
                err.append("DKIM record %s is malformed" % r["name"])
                continue
            try:
                raw = base64.b64decode(t.get("p", "") + "=" * (-len(t.get("p", "")) % 4), validate=True)
            except (binascii.Error, ValueError):
                err.append("DKIM p= is not base64")
                continue
            if not raw:
                err.append("DKIM p= is empty (a revoked key)")
            elif t.get("k", "rsa") == "rsa" and len(raw) < 270:
                warn.append("DKIM RSA key looks shorter than 2048 bits")
    if not by("CAA", d):
        warn.append("no CAA record: any certificate authority may issue for this domain")
    return err, warn


def main(argv=None):
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    t = sub.add_parser("template")
    t.add_argument("--domain", required=True); t.add_argument("--mode", default="mail"); t.add_argument("--selector", default=None); t.add_argument("--provider", default="generic")
    l = sub.add_parser("lint")
    l.add_argument("zone"); l.add_argument("--domain", required=True); l.add_argument("--mode", default="mail")
    a = ap.parse_args(argv)
    try:
        if a.cmd == "template":
            sys.stdout.write(template(a.domain, a.mode, a.selector, a.provider))
            return 0
        recs = parse_zone(open(a.zone, encoding="utf-8").read(), check_domain(a.domain))
        err, warn = lint(recs, a.domain, a.mode)
    except (PlanError, OSError) as e:
        print("dns_plan: %s" % e, file=sys.stderr)
        return 2
    for e in err:
        print("ERROR  " + e)
    for w in warn:
        print("WARN   " + w)
    print("[dns_plan] %s mode=%s errors=%d warnings=%d" % (a.domain, a.mode, len(err), len(warn)))
    return 1 if err else 0


if __name__ == "__main__":
    sys.exit(main())
