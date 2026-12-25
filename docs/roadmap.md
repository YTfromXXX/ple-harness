# Roadmap: Kaggle, Hugging Face, Sonnet browser (draft, 2026-12-27)

State of each item is one of **done** (built and tested here), **designed** (written, not built), **needs you** (data or an account action only the owner can do), **not started**.

## Done in this repository
| Item | Where |
|---|---|
| Pinned, checksummed copy of the ChartUI back-end pieces (schemas incl. letter rack and the handshake contract, TS layer, conformance vectors) | `intake/` (27 files, ChartUI a8f86ac) |
| Deployment profiles for `sonnet-browser-<name>.online` (monitor) and `.com` (app + APK page): security headers, CSP compat/strict, site.json | `sonnet-browser/deploy/make_profile.py` (files only; no DNS, TLS or hosting is touched) |
| Mail on Cloudflare: policy, Email Worker (hash-only, HMAC-signed, auth-verdict gated) with Node tests, cross-language check against the ChartUI validator | `docs/cloudflare-mail-policy.md`, `workers/mail-pairing/` (not deployed) |
| Web monitor app: Next 16 / React 19 applied, Tailwind and Bootstrap kept apart by two root layouts, animated SVG door dock | `docs/monitor-options.md`, `src/app/` |
| Dependency check for the Web monitor app (Next 16 + React 19 + the layer: audit clean, build and browser smoke test pass in a scratch copy; **the app's Next 14.0.4 has critical advisories**) | `docs/app-dependency-check.md` (nothing changed in `package.json` yet) |
| DNS / SPF / DKIM / DMARC design, zone template generator and offline linter | `docs/dns-mail-auth-design.md`, `deploy/dns/dns_plan.py` (nothing applied to any DNS) |
| Read-only "plan approver" VS Code extension for the computer-use part | `vscode/plan-approver/` (pure functions tested with Node; not loaded into a real VS Code here) |

## Needs you (data and actions that live on your side)
1. `mail_pairing_policy.json` and `cure_oracle/qpu_lego` from COMMUNICATE (not readable from the sessions used so far); the MeshMeta project contents; the driving-route analysis and FIKU deliverables for the Sonnet browser; the `sg2` replay JSON Schema. Paste or commit them (without keys or addresses) and they get wired in.
2. PLE (deadline 2027-01-05): a new Hugging Face read token (revoke the one pasted earlier), access request for the dataset, Docker-capable machine (see `docs/vm-tuning.md`), `kit check`, three-task baseline. Kaggle "Name That LLM": entry 2027-01-06, final 2027-01-14.
3. DNS, TLS and hosting for `cure-api.com` and `sig2.online` (and any `sonnet-browser-<name>` host): registrar and host settings, plus SPF, DKIM and DMARC for any mail on those domains. This work cannot be done from a coding session. I have not verified that you own these domains.
4. Kaggle rules: use one Kaggle account per person and follow each competition's rules on teams and on automation; do not automate sign-in, do not try to get past the site's CAPTCHA; submit through the official Kaggle CLI with your own API token kept in your environment, never in a repository or a chat.

## Next ChartUI tasks
- The `/handshake` POST endpoint on the API host (calls `handle_worker_request`, SQLite nonce store, rate limit).
- The Go/Swift ports of the HMAC check are not needed (server side only).

## Designed, not built
- `docs/mail-pairing-and-computer-use.md`: how mail reaches the pairing driver without mail bodies or addresses ever entering the handshake, and the human-approved computer-use loop.
- `docs/handshake-mutation.md`: the GraphQL mutation for the handshake (idempotency, nonce, errors).

## Not started (future implementation tasks)
- **sonnet-browse-App**: the Web monitor app (Next.js in this repository) on top of `intake/chartui/frontend_next_spec`; first merge the layer into `src/` (Next 14 / React 18 version check), then make `index.html`-style pages pass the strict CSP (`make_profile.py` lists what blocks it today: inline style, inline handlers, Google Fonts).
- **Game APK**: Android app for FairyLifeGame / FairySpiral using the Go core (`ChartUI/mobile/go`) through gomobile; needs the Android toolchain and signing key on your machine; nothing is built. The `.com` profile has a download slot that reads `apk: null` until then.
- Swift / iOS app and the car-navigation shells (Android Automotive parked app; CarPlay on hold until Apple confirms a category).
- Unity scene and Luna / Lenia models (only data JSON exists).
