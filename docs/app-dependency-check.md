# sonnet-browse-App: dependency check (2026-12-27). UPDATE: the recommended change below has now been APPLIED to this repository (yarn, Next 16.5.3, React 19.3.1, eslint 9, route groups `(site)` / `(monitor)`, the layer through the `@chartui/*` alias); `yarn audit` reports 0 vulnerabilities, `yarn build` and `yarn lint` pass; see `docs/monitor-options.md` for the CSS isolation. `bootstrap` warns about an optional peer (@popperjs/core): only its CSS is used, not its JavaScript.

Question: can the ChartUI TypeScript layer (`intake/chartui/frontend_next_spec`) live inside this Next.js app?

## Findings
| Item | This app now | The layer needs | Result |
|---|---|---|---|
| Next.js | 14.0.4 | any, with React 19 support | **14.0.4 has 2 npm-audit findings, one critical, covering dozens of advisories (authorization bypass, SSRF, cache poisoning, DoS, RCE on some setups).** `npm audit` offers 14.2.35 as the non-breaking fix, but several advisories in the list are fixed only in 15.5.x, so a 14.x line is not a real answer |
| React / react-dom | 18 | 19.1 | **conflict**: Next 14.0.4 accepts React 18 only. Next 16 takes React 19 |
| @types/react, react-dom | 18 | 19 | follow React |
| eslint | 8 (`.eslintrc.json`) | - | `eslint-config-next` 16 needs eslint >= 9 and a flat config; `next lint` no longer exists in Next 16 (use `eslint .`) |
| Apollo Client, graphql, graphql-ws, bootstrap | not present | ^3.13 / ^16 / ^5 / ^5.3 | install cleanly (3.14.1, 16.15, 5.16, 5.3.9) |
| TypeScript | 5 | 5.7 | 5.9.3 resolved, fine |

## What was tried (scratch copy)
Next 16.5.3 + React 19.3.1 + the layer copied to `src/chartui/` + a page `/monitor` mounting `BookRackPage`:
- `npm install`: no peer conflict after raising eslint to 9; `npm audit --omit=dev`: **0 vulnerabilities**.
- `tsc --noEmit` with this app's own tsconfig: clean. `next build`: succeeded (`/`, `/monitor` prerendered). `eslint src` with a flat config: clean.
- Browser smoke test (Playwright, production server on :3000 next to the local luna-6 endpoint on :8000): `/monitor` returned 200; after ticking "luna-6 offline mode" the channel dock rendered live door states (AVAILABLE / ZZZ / NO_ENTRY) with DEMO/PROVISIONAL text. The 5 console errors were the first (default, non-offline) mode calling a gateway on :4000 that does not exist.

## Not checked
Styling (the layer's Bootstrap CSS is not imported anywhere yet, and it will fight Tailwind's reset: pick one, or scope Bootstrap to the monitor routes); the `chair` mode against a real gateway; the strict CSP (`sonnet-browser/deploy`); mobile layout; the other sonnet-browser pages (static HTML, separate from Next).

## Recommended change (not applied; your call)
```
next ^16.5.3, react ^19.1, react-dom ^19.1, @types/react ^19, @types/react-dom ^19,
eslint ^9.17, eslint-config-next ^16.5.3, + @apollo/client ^3.13.8, graphql ^16.10, graphql-ws ^5.16, bootstrap ^5.3
delete .eslintrc.json; add eslint.config.mjs:  import nextVitals from "eslint-config-next/core-web-vitals"; export default [...nextVitals];
package.json scripts.lint: "eslint ."      Node >= 20.9
copy intake/chartui/frontend_next_spec/src -> src/chartui   (re-copy with intake/sync_from_chartui.py; do not edit by hand)
tailwind.config content: add ./src/chartui/**/*.{ts,tsx} only if Tailwind classes are ever used there
```
