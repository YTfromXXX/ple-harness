# Plan Approver (VS Code extension, read-only)

For the "computer use" part of the Kaggle work: the AI side produces a *plan* (data, `executed: false`); you read it here, tick the steps you approve, and the approved commands are printed for **you** to run yourself. The extension runs nothing, opens no terminal, makes no network call and writes no file.

- Command: **Plan Approver: Review a plan file**. Plans it understands: the FairySpiral script (`plan`), a letter-rack result (`simulationPlan`) or a bare list.
- Only commands on the allow-list (`zap`, `compile`, `deploy`, `morph`, `sync`, `emerge` plus up to three plain-word arguments) are shown; the rest are counted and refused.
- Tests: `cd vscode/plan-approver && node --test test/lib.test.js` (pure functions only). It has **not** been loaded into a real VS Code here.
- Not published, no marketplace account is involved; install from a folder for yourself (`Developer: Install Extension from Location...`).
