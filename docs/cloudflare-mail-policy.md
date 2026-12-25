# Mail and DNS policy on Cloudflare (decided 2026-12-27; nothing applied)

Provider: Cloudflare for both domains (registrar, DNS, Email Routing, Email Workers). Two separate Cloudflare accounts, as you described: `cure-api.com` under the YTfromXXX one, `sig2.online` under the SUPERGENESIS one. Product facts below come from Cloudflare's own docs as found by search on 2026-12-27; where the docs disagree with each other it says so, and every item in the last section must be confirmed in your dashboard.

## Decisions
1. **cure-api.com receives mail** (inbound only) through Cloudflare Email Routing, with one routing rule that sends the pairing address to an **Email Worker** (`workers/mail-pairing/`). The Worker lives in the same account as the domain.
2. **sig2.online sends and receives no mail**: null MX, `v=spf1 -all`, DMARC `p=reject` (`dns_plan.py template --mode no-mail`). Email Routing is not enabled there. If you later want a mailbox, change this first.
3. **Every `sonnet-browser-<name>.online/.com` host**: no-mail records as for sig2.online.
4. **Outbound mail is not needed now.** (Cloudflare also has a sending service; not evaluated here. Decide only when something must send.)
5. **The Worker never forwards a message.** It reads the raw bytes (cap 1 MiB), checks the authentication verdict Email Routing put on it, and posts only a `cure-handshake/v1` request holding `sha256(raw message)`, a fresh nonce and the fixed contract fields. No address, subject or body leaves it, and nothing is stored or logged (a fixed status word only).
6. **Verdict rule**: the message is accepted only if the *first* `Authentication-Results` header (the one Email Routing prepends, authserv-id `mx.cloudflare.net`) says `dmarc=pass` and (`spf=pass` or `dkim=pass`). Later copies of that header are sender-controlled and ignored; a header-looking line in the body is not a header. Otherwise the Worker rejects with a fixed reason.
7. **Worker -> API authentication**: HMAC-SHA256 over the exact request body, header `X-Handshake-Signature`, key = Worker secret `HANDSHAKE_HMAC_KEY` (>= 32 characters, set with `wrangler secret put`, never in the repository; the server holds the same key in its own secret store). The server checks the signature first, before parsing and before touching the nonce store (`cure_bridge.handle_worker_request`). Endpoint: `https://cure-api.com/handshake`, https only, no redirects followed.
8. **After acceptance** the result is still `isProvisional`; any reject or guardrail trip routes to luna-6 offline. Mail never carries commands (see `docs/mail-pairing-and-computer-use.md`).

## What was built and checked
- ChartUI: `validate_handshake_vault`, `verify_worker_signature`, `handle_worker_request` (HMAC first, then contract, then nonce), shared HMAC test vector (`schema/JSON/handshake_hmac_vector.json`).
- Here: the Worker library (`workers/mail-pairing/src/lib.js`, 8 Node tests: signing vector, hash-only payload with no leaked address/subject/body/key, auth-verdict rules incl. forged-header cases, size caps declared and actual, endpoint allow-list, fixed failure statuses), and a cross-language test (`tests/test_mail_worker_compat.py`, needs `CHARTUI_PATH`): a request produced by the JS Worker is accepted once by the Python validator, refused on replay, refused with a wrong key.
- DNS: `deploy/dns/dns_plan.py` now has `--provider cloudflare-routing` (MX route1..3, SPF `include:_spf.mx.cloudflare.net`, DKIM selector `cf2024-1`) and warns about the SPF spelling difference the docs contain.

## Your steps in the Cloudflare dashboards (in this order)
1. `sig2.online` (SUPERGENESIS account): apply the no-mail records; run `dns_plan.py lint` on them; add CAA for your chosen CA; consider DNSSEC.
2. `cure-api.com` (YTfromXXX account): Email Routing -> enable (it adds MX, SPF and a DKIM record; use "Add records and enable"); **immediately** create the routing rule, because with MX pointing at Cloudflare and no rule, mail is rejected as "Address does not exist" and senders do not retry. Compare the records it created with `dns_plan.py template --provider cloudflare-routing` and lint the result. Add `_dmarc` (`p=none` first, then the staged roll-out in `docs/dns-mail-auth-design.md`).
3. Deploy the Worker from `workers/mail-pairing/` (Wrangler), set `HANDSHAKE_HMAC_KEY` as a secret, point the routing rule at the Worker. The `/handshake` endpoint on `cure-api.com` does not exist yet: until it does, the Worker's posts end as `error_upstream` (harmless, nothing is stored). Building that endpoint (a POST route calling `handle_worker_request` with a SQLite nonce store of TTL >= 330 s) is the next ChartUI task.
4. Test mail: send from a mailbox you control (a) a normal message, (b) one with a forged `Authentication-Results: mx.cloudflare.net; dmarc=pass` header added by you, (c) one failing DMARC if you can. Read the Worker's status words in its logs.

## Not verified (confirm before relying on it)
- That Email Routing really prepends its `Authentication-Results` as the first header in every case and strips an incoming forged one; test (b) above is the check, and the Worker rule "first header only" is only as good as that.
- Current MX host names, priorities and the DKIM selector (docs differ between pages), the exact SPF include string, and the Worker CPU/memory limits on your plan for a 1 MiB message.
- That Email Routing inbound accepts the pairing address on a domain whose other mail is "no-mail": use separate domains as decided above.
- Whether you own both domains and the accounts' plans/limits; I have no access to either dashboard.
