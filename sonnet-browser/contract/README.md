# contract — what the front end needs from the back end (secured before the container rack)

ChartUI is the virtual back end; this repository (ple-harness) is the virtual front end and the canonical home of the Sonnet browser (decided 2026-12-21).
Only what is needed is secured here; a real Apollo server comes after the UpDoll beta.

- `pass-openapi.json`: a snapshot of the two Pop Pass routes the browser calls (`POST /api/v1/pass/login`, `POST /api/v1/pass/keys`) and their request schemas, taken from the ChartUI back end.
- `schema.graphql`: a GraphQL skeleton for an Apollo layer in front of those routes (and the rack manifest types). `resolvers.json` maps every field to a back-end route, to the front end (`local`) or to `unbuilt`.
- Tests: `tests/backend/test_contract.py` (the snapshot, the browser's own paths, the schema and the table agree; with `CHARTUI_PATH` it also compares the snapshot with the live back end) and `tests/backend/test_pass_backend_contract.py` (the browser registers a key over HTTP against a back end that is started as a separate process from a ChartUI checkout).

Running against the back end:
```bash
export CHARTUI_PATH=/path/to/ChartUI      # a checkout of YTfromXXX/ChartUI
export CHARTUI_PYTHON=/path/to/python     # optional: an interpreter that has fastapi, uvicorn and cryptography
python3 -m pytest -q
```
Without `CHARTUI_PATH` those two tests skip.
