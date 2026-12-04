# Working notes (not part of the Writeup)

Dated log of the work behind the Writeup. Numbers here are from our own
project unless a line says PLE.

## 2026-12-04

### Harness (this repo)
- Rebuilt the repository from the official submission template.
- Prompt: a five-step self-check (deliverables, units, code clauses,
  recompute, time).
- `thinking_level()`: thinking level chosen per model family; `PLE_THINKING`
  overrides it.
- `dev/mock_model.py`: a scripted, OpenAI-compatible model with a smoke script
  and 4 tests, for testing the loop offline.
- PLE dev run: not done.
  - `kit check` stopped at the model step, then at the Docker build: Docker
    cannot reach the network in the cloud environment.
  - Gemini: 429 (quota) on the gemini-4 series and 3.1-pro; 503 (overloaded)
    on 3.8-flash and gemma.
  - Hugging Face dataset (`task_cards.jsonl`): 401, even after accepting the
    dataset terms. The token itself is not accepted (whoami also returns 401).
- Figures 2 and 3: `analysis/figures.py` (standard library, SVG) and 8 tests
  on synthetic results. No figure has been made from real data yet.
- The local LiteLLM proxy (port 4000) was stopped by its time limit. Restart
  it when dev runs resume.

### Own project: evidence used in Writeup §1 (ChartUI, branch `claude/ok-ky6ikk`)
- **Field C (electrical):** the ct_fan feeders were upsized 6 → 10 mm² for the
  hybrid cooling tower; voltage drop 2.13 / 2.25 % → 1.58 / 1.66 %.
- **Field D (mechanical):** the feeder upgrade (¥609,900) was added to the
  hybrid option's initial cost; hybrid NPV ¥401.99M, +¥0.93M over open circuit.
- **IQ Par:** crew pay rules and ad budget simulation, also run as a private
  Kaggle kernel; the output matched the local run.
- **Qubit counts:** `cure_initial.py` gave ibm_kyoto and ibm_sherbrooke 27
  qubits, and the League page gave ibm_kyoto 156; the published value is 127.
  - Fix: one registry of published values (`ppc_sdk/data/qpu`).
  - A game-loop value is kept as `game_qubits` and flagged `qubits_override`.
- **`ppcinput/1`:** one input schema for IQ Par and QPU Pop Pass; every error
  is reported at once, each with its JSON path.
- **Input devices:**
  - the four-table roulette, with a "caddie" that checks each entry;
  - CLI: `iqpar --card` and `qpu-pass`;
  - a double-feature advance-ticket form.
- **Outputs:**
  - public and internal QPU lists (JSON / CSV);
  - the Pop Pass ad board;
  - field notes, one IQ Par line per four-form drawing.
  - The structure/structural name mismatch was found here: the HOLE 1 line
    was missing from the drawing.
- **Live check:** `cure ibm-setup --verify --snapshot` saves a snapshot without
  the token or instance; `qpu-check` reconciles the seats against it. Not yet
  run on real IBM data.
- **Round-trip tests:** 40 seeded documents through every path.
  - Two injected bugs (a game value in the ad output, the form overwriting
    strokes) were both caught.
  - The sentinel value 4242 never appeared in any public output.
  - 356 tests passed.

### Still open
- PLE dev run: needs Gemini billing or Vertex, plus a Docker network (or a
  local machine).
- A Hugging Face read token that the API accepts.
- An IBM snapshot from the machine where the token is stored.
- Rotate the Kaggle and Gemini keys: both were pasted in plain-text files
  earlier.
