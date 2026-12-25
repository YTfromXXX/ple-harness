# DNS and mail authentication design for cure-api.com, sig2.online and the sonnet-browser hosts (draft, 2026-12-27)

Nothing here was applied: I cannot reach a registrar, a DNS host or a mail provider, and I have not verified that you own the domains. `deploy/dns/dns_plan.py` writes a zone **template** and lints a zone **file** offline; it never queries DNS and holds no key.

## 1. Decide which domain carries mail
Proposal (change freely): `cure-api.com` = the API host **and** the mailbox the pairing driver is notified through (mode `mail`); `sig2.online` = the web front end (mode `no-mail`, unless you want mailboxes there); every `sonnet-browser-<name>.online/.com` = `no-mail`. A domain that never sends or receives mail should say so, otherwise anyone can send mail that looks like it came from it.

## 2. The records
| Record | Where | Purpose | Notes |
|---|---|---|---|
| MX | apex | where mail for the domain goes | from the mail provider; `0 .` (null MX, RFC 7505) on no-mail domains |
| SPF (TXT `v=spf1 ...`) | apex | which servers may send as the domain | exactly one record; at most 10 DNS-lookup mechanisms; no `ptr`; end in `~all` while testing, then `-all`; no-mail domains: `v=spf1 -all` |
| DKIM (TXT `<selector>._domainkey`) | per selector | signs outgoing mail | the provider gives the selector and the PUBLIC key; RSA 2048 or Ed25519; rotate by adding a new selector, switching, then removing the old; the private key never leaves the provider |
| DMARC (TXT `_dmarc`) | `_dmarc` | what receivers do with mail that fails SPF/DKIM alignment, and where reports go | roll out in stages (below); strict alignment `adkim=s; aspf=s` once all senders are known; reports to a role mailbox on the same domain |
| CAA | apex | which certificate authorities may issue | name your CA; stops other CAs issuing for the domain |
| MTA-STS and TLS-RPT (optional) | `_mta-sts`, `_smtp._tls` | force TLS for inbound mail and report failures | add after basic mail works |
| DNSSEC (optional) | registrar | signs the zone | turn on at the registrar and publish the DS record; test before enabling, a wrong DS takes the domain offline |

## 3. DMARC roll-out
1. `p=none` with `rua=` (reports only) for 2-4 weeks. Read the reports: every legitimate sender must pass.
2. `p=quarantine`, `pct=25` then 50 then 100 (the linter warns while `pct` < 100).
3. `p=reject`. No-mail domains start here.
Reports arrive as XML attachments at the `rua` mailbox: that mailbox needs a person or a parser, otherwise it only fills up.

## 4. Hosting records (not templated)
A/AAAA/CNAME for the web front end and for the API depend on the host you choose (Cloudflare Pages, Cloud Run, ...). Points to keep: the API host answers over TLS only; `www` and bare-domain redirect to one canonical name; no wildcard record (the linter refuses one); `_headers` from `sonnet-browser/deploy/make_profile.py` are served by the front-end host.

## 5. Use
```bash
python deploy/dns/dns_plan.py template --domain cure-api.com --mode mail > cure-api.zone     # fill the <PLACEHOLDERS> from the provider
python deploy/dns/dns_plan.py lint cure-api.zone --domain cure-api.com --mode mail
python deploy/dns/dns_plan.py template --domain sig2.online --mode no-mail > sig2.zone
python deploy/dns/dns_plan.py lint sig2.zone --domain sig2.online --mode no-mail
```
After you apply them at the registrar or DNS host, check from your own machine (these query public DNS and were not run here):
```bash
dig +short MX cure-api.com && dig +short TXT cure-api.com && dig +short TXT _dmarc.cure-api.com && dig +short TXT s1._domainkey.cure-api.com && dig +short CAA cure-api.com
```
Then send a test message to a mailbox you control and read its `Authentication-Results` header: SPF, DKIM and DMARC should read `pass`.

## 6. What the linter checks (and does not)
Checks: one SPF record, a closing `-all`/`~all`, no `+all`/`?all`/`ptr`, the 10-lookup limit on the record itself (nested includes are not followed), MX shape, DKIM tag and base64 format and key length, one DMARC record with a valid `p=`, `rua` domain, `pct`, no-mail rules, CAA presence, no wildcard, no private key text, no leftover `<PLACEHOLDER>`. Does not: query real DNS, confirm that a DKIM key matches your provider's, follow SPF includes, or prove that mail actually passes: only the `Authentication-Results` test above does.

## 7. Link to the handshake
The pairing driver is told about mail only by hash (`docs/mail-pairing-and-computer-use.md`). The inbound provider's webhook signature must be verified by the server before anything is hashed; which provider and which signature scheme is still your choice.
