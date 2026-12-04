# ple-harness

Entry for **Google - Agent Harness on Physical-Engineering's Last Exam (PLE)**.

Built from the official [submission template](https://github.com/physical-engineerings-last-exam/submission-template)
(Pi coding agent + the competition's `taskbridge.py`), Apache-2.0.

| Setting | Value |
|---|---|
| `model_api` | `google-cloud/gemini-3.8-flash` (change in `submission.yaml`) |
| Pi thinking level | `high` (`THINKING` in `harness.py`) |

## Status

- [x] Repository structure: `submission.yaml`, `serve.py`, `harness.py`, `taskbridge.py`, `task-tools.ts`, `LICENSE`
- [ ] `artifacts/` — generate with **this** harness (the template's own dev-set run is intentionally not included)
- [ ] `kit check` and `kit artifacts` pass
- [ ] Kaggle Writeup (≤ 2,000 words, 3 figures)

## Reproduce

From a checkout of [`google-research/ple`](https://github.com/google-research/ple) next to this repository:

```bash
uv run python -m kit check ../ple-harness
uv run python eval/run.py ../ple-harness      # writes artifacts/
uv run python -m kit artifacts ../ple-harness
```

A `google-cloud/<id>` model needs the local model proxy (`docs/models.md` in the kit).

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
