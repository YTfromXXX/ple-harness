#!/usr/bin/env python3
"""Deployment profiles for the Sonnet browser: one for sonnet-browser-<name>.online, one for sonnet-browser-<name>.com.

  python sonnet-browser/deploy/make_profile.py --tld online --name demo [--api-origin https://sig2.online] [--csp compat|strict] [--out DIR]

Writes `_headers` (security headers in the format Cloudflare Pages / Netlify read) and `site.json` (what the profile is). It only writes files:
it registers nothing, touches no DNS, no certificate and no hosting, and no key or token is ever put in the output.

Roles (a proposal, change freely):
  .online -> "monitor": the public, read-only Web monitor and sign-in front end (static pages; the page signs in the visitor's own browser).
  .com    -> "app": the Web monitor app plus the download page for the game's .apk (the .apk does not exist yet).
CSP: "strict" is the target (no inline script or style, nothing third-party). "compat" is what today's index.html needs (inline style, inline handlers,
Google Fonts); scan_page_gaps() lists exactly what blocks strict so it can be fixed page by page.
"""
import argparse
import json
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
PAGE = ROOT / "sonnet-browser/desktop/sonnet/index.html"
TLDS = {"online": "monitor", "com": "app"}
OWNER_DOMAINS = ("cure-api.com", "sig2.online")           # declared by the owner; this tool cannot verify ownership
NAME = re.compile(r"^[a-z0-9](?:[a-z0-9-]{0,38}[a-z0-9])?$")
ORIGIN = re.compile(r"^https://([a-z0-9.-]+)$")


class ProfileError(ValueError):
    pass


def host_for(tld, name):
    if tld not in TLDS:
        raise ProfileError("tld must be online or com")
    if not isinstance(name, str) or not NAME.match(name) or "--" in name:
        raise ProfileError("name must be 1-40 lowercase letters, digits or single hyphens")
    return "sonnet-browser-%s.%s" % (name, tld)


def check_origin(origin, host):
    if origin is None:
        return None
    m = ORIGIN.match(origin) if isinstance(origin, str) else None
    if not m or m.group(1) not in OWNER_DOMAINS + (host,):
        raise ProfileError("api origin must be https:// plus this site's host or one of %s" % ", ".join(OWNER_DOMAINS))
    return origin


def csp(mode, api_origin):
    connect = "'self'" + (" " + api_origin if api_origin else "")
    if mode == "strict":
        parts = ["default-src 'none'", "script-src 'self'", "style-src 'self'", "img-src 'self' data:", "font-src 'self'", "media-src 'self' blob:",
                 "connect-src " + connect, "base-uri 'none'", "form-action 'self'", "frame-ancestors 'none'"]
    elif mode == "compat":
        parts = ["default-src 'none'", "script-src 'self' 'unsafe-inline'", "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com", "img-src 'self' data:",
                 "font-src https://fonts.gstatic.com", "media-src 'self' blob:", "connect-src " + connect, "base-uri 'none'", "form-action 'self'", "frame-ancestors 'none'"]
    else:
        raise ProfileError("csp must be compat or strict")
    return "; ".join(parts)


def scan_page_gaps(html):
    """What in a page blocks the strict CSP."""
    gaps = []
    if re.search(r"<style[\s>]", html):
        gaps.append("inline <style>")
    if re.search(r"<script(?![^>]*\bsrc=)[^>]*>", html):
        gaps.append("inline <script>")
    if re.search(r"\son[a-z]+\s*=", html):
        gaps.append("inline event handler attributes (onerror=, ...)")
    hosts = sorted(set(re.findall(r"""(?:src|href)=["']https://([a-z0-9.-]+)""", html)))
    if hosts:
        gaps.append("third-party hosts: " + ", ".join(hosts))
    return gaps


def build(tld, name, api_origin=None, mode="compat"):
    host = host_for(tld, name)
    api_origin = check_origin(api_origin, host)
    policy = csp(mode, api_origin)
    headers = ["/*", "  Content-Security-Policy: " + policy, "  Strict-Transport-Security: max-age=31536000; includeSubDomains", "  X-Content-Type-Options: nosniff",
               "  Referrer-Policy: no-referrer", "  Permissions-Policy: camera=(), microphone=(), geolocation=(), payment=()", "  Cross-Origin-Opener-Policy: same-origin",
               "  Cross-Origin-Resource-Policy: same-origin", "/*.wasm", "  Content-Type: application/wasm", "/*.apk", "  Content-Type: application/vnd.android.package-archive",
               "  Content-Disposition: attachment"]
    gaps = scan_page_gaps(PAGE.read_text(encoding="utf-8")) if PAGE.exists() else []
    site = {"format": "sonnet-browser-profile/1", "host": host, "role": TLDS[tld], "apiOrigin": api_origin, "cspMode": mode,
            "strictCspBlockedBy": gaps, "downloads": {"apk": None, "apkNote": "not built yet"} if tld == "com" else None,
            "holdsKeysOrTokens": False, "isProvisional": True,
            "configured": {"dns": False, "tls": False, "hosting": False, "note": "this tool only writes files; register, point DNS and host separately"}}
    return {"_headers": "\n".join(headers) + "\n", "site.json": json.dumps(site, indent=1, sort_keys=True, ensure_ascii=False) + "\n"}


def write(files, out):
    out = pathlib.Path(out)
    out.mkdir(parents=True, exist_ok=True)
    for n, t in files.items():
        (out / n).write_text(t, encoding="utf-8")


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--tld", required=True)
    ap.add_argument("--name", required=True)
    ap.add_argument("--api-origin")
    ap.add_argument("--csp", default="compat")
    ap.add_argument("--out")
    a = ap.parse_args(argv)
    try:
        files = build(a.tld, a.name, a.api_origin, a.csp)
    except ProfileError as e:
        print("make_profile: %s" % e, file=sys.stderr)
        return 2
    host = host_for(a.tld, a.name)
    out = a.out or str(ROOT / "dist" / host)
    write(files, out)
    print("[profile] host=%s role=%s csp=%s out=%s" % (host, TLDS[a.tld], a.csp, out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
