# FIKU-A and FIKU-B: candidates and a pairing proposal (2026-12-21)

Roles as you described them: **FIKU-A** is the one that carries the logo on the album thumbnail (the "Sonnet Browser" lettering, now in place of the old lettering). **FIKU-B** is the one about to attend the evening gathering, and is shown wearing an AI wig; there is no wig provider yet, so B's look is a placeholder slot.
Names of real brands or people are not used for either character.

## Candidates already in the notes or the code
| Candidate | Where it comes from | Hooks that already exist |
|---|---|---|
| **Silhouette figure** | the thumbnail picture you supplied (kept local, not in the repository) | the 22-point silhouette code (`silhouette.py`, `chartui.js`) can read a silhouette; the logo overlay sits on the picture |
| **Fairy** | the FAIRY_OS assistant persona in your desktop picture | the "AI ASSISTANT" panel idea; no code yet |
| **Lenia Fairy** (game: Spiral Fairy) | the Gemini notes (the GraphQL and JSON proposal) | a spiral grid of 6 x 8 cells (the same grid as the seed cells); the notes' Lenia matrix |
| **Luna** (game: Fairy Life Game) | the same notes; also the "Luna event" in `round_circuit.py` | `sonnet_score.py` reads the Luna event as a key change, so Luna can change the key of the playing track |
| **Suharu and Linaris** | `round_circuit.py`: 5 guide qubits each | a ready-made pair; they already stand for two sides of one circuit |
| **The two penguins** | the paper-frame demo (`paperframe.js`) | FIKU A and B are already two tracks with distinct signing keys |
| **Chair ring-D** | your notes ("Sonnet and Chair ring-D") | not defined in any file I have |

## What each role needs from the design
- A: a look that works on a thumbnail (a clear silhouette), a place in the 6 x 8 sigma grid, and a link to the album now playing.
- B: a look that can change (hair slot = placeholder), a place in the same grid, and a link to the next album (the "next album" button).
- Both: their own signing key (the paper frame already needs two distinct keys), lines (セリフ) from templates, and a position that fikumail can carry.

## Proposed pairings
1. **Silhouette figure (A) and Fairy (B)**. A is already drawn and already carries the logo; B is the soft, changeable figure whose wig slot is the placeholder. Fewest new things to design. My recommendation.
2. **Luna (A) and Lenia Fairy (B)**. Both are game characters with code or data behind them: Luna changes the key of the score, Lenia walks the spiral grid. Strong game logic, but neither is drawn yet and the logo has no natural owner.
3. **Suharu (A) and Linaris (B)**. Already a pair in the circuit; the least new design, but they are guide qubits, not characters, so the wig and the evening story have to be invented.

## Next design step (after you choose)
FIKU's virtual sigma coordinate (a cell of the 6 x 8 grid, with x from SATIVA side to INDICA side and y from weaker to stronger, as in the notes) and the parameters of the album each one is playing: the 8 pad cells, the tempo, the seed and the fingerprint. I have not started this; the fields above are the plan.

## Decision needed
Which pairing, and whether A may keep the silhouette picture only locally (the repository must not hold the picture).

## Decision (2026-12-21)
Pairing 2: **Luna is FIKU-A and Lenia Fairy is FIKU-B.** The evening story, the cast and the hair-change picture plan are in `UpDoll/README.md`. The container rack requirement is filed in `docs/plans/2026-12_fiku_container_rack.md` (requirements only). The sigma coordinates and album parameters of the two are still to be decided.
