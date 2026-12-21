# Runbook (owner steps, in order)

Behaviour of this branch's first commit is the unchanged Pi template (baseline). Changes to the harness come in later commits, each needing a fresh dev run.

1. Hugging Face: accept the dataset terms on the dataset page, create a read token -> `HF_TOKEN`.
2. Machine: Docker running, `uv`, `harbor==0.20.0` (see google-research/ple `eval/README.md`). Prefer a VM with 24+ CPUs / 128 GB RAM.
3. Google Cloud: project with billing and the model enabled; `gcloud auth application-default login`; `VERTEXAI_PROJECT=<your project>`; set a budget alert. Start `kit/model_proxy/start.sh`.
4. `local.env` (outside git): `MODEL_PROXY_URL`, `MODEL_PROXY_KEY`, `HF_TOKEN`, judge variables.
5. `uv run python -m kit check <this checkout>`
6. Baseline: `uv run python eval/run.py <this checkout> --env-file local.env --tasks <3 tasks>`; note time and cost per task.
7. After the harness is frozen: full run (29 tasks), export artifacts, `git add -A && git commit`, push the branch.
8. Portal: sign in with GitHub, pick this repo and branch, submit. Public repo: no GitHub App needed.

No API keys in this repo. Do not edit anything under `artifacts/` by hand.
