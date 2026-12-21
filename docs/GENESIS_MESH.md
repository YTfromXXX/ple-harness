# GENESIS MESH ℵ₀℘φ: internal structure of this entry (design note)

Status: design only. The submitted harness is still the unchanged Pi template baseline. Nothing here is wired in until a baseline run exists.

## Meaning of the names
- **Golf-ball mesh**: a fixed set of dimple cells laid over one task. Every cell has a role and at most six neighbours; cells pass a small shared state (plan, files seen, deliverables, time left).
- **Fields**: groups of cells running at the same time. At least three: **plan** (reads the instruction, lists deliverables), **build** (produces the files), **verify** (re-reads the instruction and checks each deliverable and format).
- **Cell [1/18] = intake**: reads the whole instruction, inventories the files it points to, writes the deliverable list and an early first version of each deliverable, and records the time budget.
- The other 17 cells are reserved. Add one only when a dev-set result shows it helps.

## What is real at evaluation
- Only model calls through the evaluator's endpoint. 2 CPUs, 4 GB RAM, no GPU, no internet, no ChartUI back end, no SAM 3.
- The mesh is therefore **prompt and control structure** (several model sessions or phases with a shared state file), not extra compute.
- A generic annealing module (`tools/anneal.py`) may be exposed as a tool to the model for design-parameter searches. It contains no task data.

## Rules kept
No task detection or branching on a task name; no reading graders, reference files or `artifacts/`; no hand-edited artifacts; no keys; no hosts other than the model endpoint.

## Order of work
1. Baseline: unchanged template on 3 tasks (time, cost, score).
2. Add cell [1/18] intake only. Rerun the same 3 tasks, compare.
3. Add the verify field. Rerun. Keep a change only if the score does not drop.
4. Full 29-task run on the frozen harness, then export artifacts.
