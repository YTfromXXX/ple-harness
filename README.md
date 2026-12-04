# ple-harness

Entry for **Google - Agent Harness on Physical-Engineering's Last Exam (PLE)**.

Built from the official [submission template](https://github.com/physical-engineerings-last-exam/submission-template)
(Pi coding agent + the competition's `taskbridge.py`), Apache-2.0.

| Setting | Value |
|---|---|
| `model_api` | `google-cloud/gemini-3.8-flash` (change in `submission.yaml`) |
| Pi thinking level | per model family: Claude `max`, Gemini `high`, other `medium` (`thinking_level()`; override with `PLE_THINKING`) |
| Prompt | `NOTE` + five-step self-check (deliverables, units, code clauses, recompute, time) |

## Status

- [x] Repository structure: `submission.yaml`, `serve.py`, `harness.py`, `taskbridge.py`, `task-tools.ts`, `LICENSE`
- [ ] `artifacts/` — generate with **this** harness (the template's own dev-set run is intentionally not included)
- [ ] `kit check` and `kit artifacts` pass
- [ ] Kaggle Writeup (≤ 2,000 words, 3 figures) — draft in `writeup/WRITEUP.md`
- [x] Offline virtual model for harness tests (`dev/`)

## Reproduce

From a checkout of [`google-research/ple`](https://github.com/google-research/ple) next to this repository:

```bash
uv run python -m kit check ../ple-harness
uv run python eval/run.py ../ple-harness      # writes artifacts/
uv run python -m kit artifacts ../ple-harness
```

A `google-cloud/<id>` model needs the local model proxy (`docs/models.md` in the kit).

## Offline virtual model (`dev/`)

`dev/mock_model.py` is a scripted, OpenAI-compatible model server (standard library only).
It replays `dev/scripts/*.jsonl` turns so the harness loop can be tested without a real model or cost.

```bash
python dev/mock_model.py --port 8900 --script dev/scripts/smoke.jsonl
MODEL_BASE_URL=http://127.0.0.1:8900/v1 MODEL_API_KEY=dummy MODEL_NAME=mock-engineer python serve.py
python -m pytest dev -q
```

## Writeup figures (`analysis/`)

Figures 2 and 3 are generated only from real `eval/run.py` results:

```bash
python analysis/figures.py fig2 high=runs/<a>/results.json max=runs/<b>/results.json --x tokens
python analysis/figures.py tags-template runs/<a>/results.json > analysis/failure_tags.csv
python analysis/figures.py fig3 runs/<a>/results.json
```

`--x cost` needs the official Model Garden prices in `analysis/prices.json`.
The tests (`analysis/test_figures.py`) use synthetic results only.

## Keys

This repository is public. Do **not** commit `.env` or any API key here; keep local keys
outside the repository and pass them with `--env-file`.

## Files

| File | Purpose |
|---|---|
| `submission.yaml` | Model, install and start commands |
| `serve.py` | WebSocket endpoint; hands each task to `harness.solve` |
| `harness.py` | Runs Pi on each task (`NOTE` prompt, `THINKING`, `UNKNOWN_MODEL`) |
| `task-tools.ts` | Points Pi's `read`, `write`, `edit`, `bash` tools at the task container |
| `taskbridge.py` | Competition protocol (from the kit) |
| `package.json`, `package-lock.json` | Pi 1.1.0, pinned |
| `AGENTS.md` | Full competition rules for coding agents |
| `dev/` | Scripted mock model + tests |
| `writeup/WRITEUP.md` | Stage 1 Writeup draft (numbers filled only from real runs) |
