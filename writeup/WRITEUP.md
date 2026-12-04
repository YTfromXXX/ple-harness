# ple-harness — a self-checking Pi harness for physical-engineering tasks

> Stage 1 Writeup draft. Limit 2,000 words. Every number marked `[TBD]` comes
> from a real dev-set run (`eval/run.py`) and is filled in only from
> `artifacts/`; nothing here is estimated.

**Model:** `google-cloud/gemini-3.8-flash` (cross-model runs: `[TBD]`)
**Harness:** Pi coding agent 1.1.0 + `task-tools.ts` relay (official template base)
**Code:** https://github.com/YTfromXXX/ple-harness (Apache-2.0)

---

## 1. Insight (25) — what we learned about engineering tasks

*Target ~450 words.*

- Hypothesis: most lost points on engineering tasks are **delivery errors**
  (wrong path, wrong format, missing unit, unchecked code limit), not missing
  domain knowledge. Our design follows from that.
- Evidence from our own pre-competition fields (structure / civil / electrical /
  mechanical): every revision that changed a result came from a check step —
  e.g. a cable feeder upsized 6 → 10 mm² only after re-running the voltage-drop
  check at the new load. → motivates the five-step self-check.
- Dev-set failure breakdown: `[TBD — Figure 3]`

## 2. Reasoning (25) — design decisions and why

*Target ~500 words.*

| Decision | Why | Evidence |
|---|---|---|
| Keep Pi's agent loop, relay tools into the task container | Retries, compaction and tool use are already tested in the template | `[TBD]` |
| Five-step self-check appended to the system prompt (deliverables, units, code clauses, recompute, time) | Targets delivery errors directly; costs only prompt tokens | ablation `[TBD]` |
| Thinking level per model family (`claude`→max, `gemini`→high, other→medium; `PLE_THINKING` overrides) | One harness for the cross-model runs without hand edits | `[TBD]` |
| Stop 90 s before the deadline, "deliver early, then refine" | A complete answer beats a better unfinished one | timeouts `[TBD]` |
| Scripted mock model (`dev/mock_model.py`) | Test the harness loop offline, with zero model cost | 4 unit tests |

Figure 1 — architecture: `writeup/fig1_architecture.svg` `[TBD]`
(evaluator → serve.py → harness.py → Pi → task-tools.ts → taskbridge relay →
task container / MCP servers).

## 3. Cross-model (15)

*Target ~300 words.* Same harness, model set by the evaluator's environment.

| Model | Dev score | Cost / task | Notes |
|---|---|---|---|
| gemini-3.8-flash | `[TBD]` | `[TBD]` | primary |
| `[second model]` | `[TBD]` | `[TBD]` | |

## 4. Efficiency (20) — score per cost

*Target ~350 words.*

- Figure 2 — score vs cost per task, Pareto frontier: `[TBD]`
- Token levers: thinking level, compaction, no cache warming, early stop.
- Mock-model runs measure harness overhead (tokens the harness adds before
  the model does any work): `[TBD]`

## 5. Clarity (15) — reproduce it

```bash
npm ci && pip install -r requirements.txt
python dev/mock_model.py --script dev/scripts/smoke.jsonl   # offline loop test
python -m pytest dev -q
```

Full dev run: see the official kit's `kit check` and `eval/run.py`
(`README.md` → Reproduce).

## Limitations

- `[TBD after dev runs]`

---

### Figure checklist
- [ ] Fig 1 architecture diagram
- [ ] Fig 2 score-vs-cost plot (from `artifacts/`)
- [ ] Fig 3 dev failure breakdown (from grader logs)
