# VM tuning notes for the PLE / Kaggle runs (draft; numbers marked "measured" are the only ones to trust)

Requirements stated by the benchmark's own README (`ple/eval/README.md`): Docker, about 10 GB for base images, world images of about 17 GB each (12 tasks), largest task 6 CPUs and 16.25 GB memory, an 8-CPU machine runs one task at a time.

Measure first and record here (one table row per run):
| date | machine (vCPU/GB/disk) | task | wall time | `docker system df` | notes |
|---|---|---|---|---|---|
| (none yet) | | | | | |

Rules: stop or delete the machine right after a run; keep `local.env` (model proxy, judge, Hugging Face read token) outside the repository; never commit keys. Sizing options and Google Cloud guards: ChartUI `docs/plans/2026-12-27_sizing_gcp_and_lightweight_targets.md`.
