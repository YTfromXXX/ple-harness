# intake/: what this front end receives from the ChartUI back end

`intake/chartui/` holds a pinned copy of the ChartUI pieces this repository builds on (GraphQL schema, sample operations, the generated TypeScript layer with Apollo hooks and components, and the conformance vectors for the Go/Swift ports). `MANIFEST.json` records the source commit and the sha256 of every file.

```bash
python intake/sync_from_chartui.py sync ../ChartUI     # refuse if ChartUI has uncommitted changes; rewrites the copy and the manifest
python intake/sync_from_chartui.py verify              # no network; fails if a file differs from the manifest or is not listed
python -m pytest -q tests/test_intake.py
```
- Direction: ChartUI is the source of truth; edit there, then sync. Do not edit files under `intake/chartui/` by hand (verify will fail).
- Never received: keys, `.env`, `local/`, `local_memory/`, `node_modules`.
- The receiving side of the Apollo layer is `intake/chartui/frontend_next_spec` (own `package.json`; run `npm ci && npx tsc --noEmit -p .` there). Merging it into `src/` of this Next.js app is a later step: the app is on Next 14 / React 18, and the layer's own dependency versions have to be checked against that first.
- The older `sonnet-browser/contract/` skeleton predates this schema; reconcile before merging.
