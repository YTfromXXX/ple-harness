# ple-harness — a self-checking Pi harness for physical-engineering tasks

> Stage 1 Writeup draft. Limit 2,000 words. Every number marked `[TBD]` comes
> from a real dev-set run (`eval/run.py`) and is filled in only from
> `artifacts/`; nothing here is estimated. Evidence marked *(own project)*
> comes from our pre-competition engineering work, not from PLE tasks.
> Dated working notes: `writeup/NOTES.md`.

**Model:** `google-cloud/gemini-3.8-flash` (cross-model runs: `[TBD]`)
**Harness:** Pi coding agent 1.1.0 + `task-tools.ts` relay (official template base)
**Code:** https://github.com/YTfromXXX/ple-harness (Apache-2.0)

---

## 1. Insight (25) — what we learned about engineering tasks

*Target ~450 words.*

**Hypothesis.** Most lost points on engineering tasks are *delivery* errors,
not missing domain knowledge: a deliverable at the wrong path or in the wrong
format, a number without its unit, a code limit never checked, or two names for
the same thing that never get matched up. Our design follows from that.

**Evidence *(own project)*.** Before the competition we built four engineering
"fields" (structure, civil, electrical, mechanical), plus the data and tools
around them. Every error that changed a result was caught by a check step, not
by more domain reasoning:

- **Re-checking after a design change.** A cable feeder was upsized from 6 to
  10 mm². That came out only when the voltage-drop check was re-run at the new
  load (2.13 % → 1.58 %).
- **Two names for one thing.** A scorecard called a field `structure`, while
  the drawing it fed called the same field `structural`. That hole's line
  silently dropped out of the drawing. Only a check that "all four fields got
  their line" found it.
- **Copied reference data.** One table gave two processors 27 qubits; another
  gave one of them 156. The published value for both is 127. The fix was one
  source of truth: a value customised for a game is stored separately and
  flagged, never written over the published one.
- **Proving the checks work.** We added round-trip tests (input → every input
  device → every output → input) and injected two bugs on purpose; both were
  caught. A sentinel value (4242) proves internal values never reach a public
  output.

The lesson for an agent: a cheap, explicit check at the end of the task beats
spending more reasoning tokens on the first draft.

Dev-set failure breakdown: `[TBD — Figure 3]`

## 2. Reasoning (25) — design decisions and why

*Target ~500 words.*

| Decision | Why | Evidence |
|---|---|---|
| Keep Pi's agent loop; relay its tools into the task container | Retries, context compaction and tool use are already tested in the template | `[TBD]` |
| Five-step self-check appended to the system prompt: deliverables, units, code clauses, recompute, time | Aimed straight at delivery errors (§1); costs only prompt tokens | ablation `[TBD]` |
| Thinking level per model family: `claude` → max, `gemini` → high, other → medium; `PLE_THINKING` overrides | One harness serves the cross-model runs without hand edits | `[TBD]` |
| Stop 90 s before the deadline; "deliver early, then refine" | A complete answer beats a better unfinished one | timeouts `[TBD]` |
| Scripted mock model (`dev/mock_model.py`) | Test the harness loop offline at zero model cost | 4 unit tests |

**Why the self-check has these five steps.** Each step maps to an error class
from §1:

| Self-check step | Error class from §1 |
|---|---|
| Deliverables: every named path exists and parses | Wrong path or format |
| Units: one consistent system before calculating | Missing or mixed units |
| Code clauses: quote the limit and show the check | Unchecked code limit |
| Recompute: a second, independent way | Stale result after a change |
| Time: deliver early, then refine | Half-written deliverable at the deadline |

Field-name mismatches (`structure` vs `structural`) are covered by step 1,
which makes the agent re-open what it wrote.

Candidates we have not implemented or measured yet:

- A deliverable round-trip check: re-read each written file and compare it
  with the summary the agent gives.
- A "names match" pass for task files that use two vocabularies for one thing.

![Figure 1 — ple-harness architecture](fig1_architecture.png)

*Figure 1.* The evaluator and `serve.py` speak the serve protocol over one
WebSocket. `harness.py` runs Pi once per task. Pi's tools reach the task
container through `task-tools.ts` and the local `taskbridge.Relay`, and Pi
calls the model endpoint the evaluator sets. Orange marks what this harness
adds to the official template: the self-check prompt, the per-family
thinking level and the offline mock model.

## 3. Cross-model (15)

*Target ~300 words.* Same harness; the model is set by the evaluator's environment.

| Model | Dev score | Cost / task | Notes |
|---|---|---|---|
| gemini-3.8-flash | `[TBD]` | `[TBD]` | primary |
| `[second model]` | `[TBD]` | `[TBD]` | |

## 4. Efficiency (20) — score per cost

*Target ~350 words.*

- Figure 2 — score vs cost per task, Pareto frontier: `[TBD]`
- Token levers: thinking level, compaction, no cache warming, early stop.
- Mock-model runs measure harness overhead, i.e. the tokens the harness adds
  before the model does any work: `[TBD]`

## 5. Clarity (15) — reproduce it

Install, then test the harness loop offline:

```bash
npm ci && pip install -r requirements.txt
python dev/mock_model.py --script dev/scripts/smoke.jsonl
python -m pytest dev -q
```

Full dev run: see the official kit's `kit check` and `eval/run.py`
(`README.md` → Reproduce).

## Limitations

- No dev-set run yet. Blockers:
  - **Model quota:** Gemini calls hit quota limits (429) or overload (503).
  - **Docker network:** the local Docker build cannot reach the network.
  - **Dataset access:** dev task metadata (`task_cards.jsonl`) is gated, and
    our token has not been accepted yet.
- The §1 evidence comes from our own project. It motivates the design but is
  not a PLE result.
- `[TBD after dev runs]`

---

### Figure checklist
- [x] Fig 1 architecture diagram (`fig1_architecture.svg`, PNG at 3200×1800 for upload)
- [ ] Fig 2 score-vs-cost plot (from `artifacts/`)
- [ ] Fig 3 dev failure breakdown (from grader logs)
