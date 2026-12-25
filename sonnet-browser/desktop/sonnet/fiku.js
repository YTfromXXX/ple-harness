/* FIKU-A (Luna) and FIKU-B (Lenia Fairy): their virtual sigma coordinate and the parameters of the remix album each one is playing (decided 2026-12-21).
   A sigma coordinate is a cell of the game grid, written like the gridnode/1 cell ids: "L_x_y" for Luna (game FAIRY_LIFE_GAME) and "G_x_y" for Lenia Fairy (game SPIRAL_FAIRY),
   x = 0..7 and y = 0..5. It is DERIVED from the album's pad, not picked by hand: x = round(density x 7 / 1000), y = round(dynamics x 5 / 1000). Change the album and the cell moves.
   Albums come from albums.js; the pad cells are the 8 coefficients of the remix pad; the fingerprint is the pad's "mv1:" (layout "remix-pad"). Nothing here uses a key or the network. */
"use strict";
const Fiku = (() => {
  const SIDES = {
    A: { name: "Luna", game: "FAIRY_LIFE_GAME", prefix: "L", album: "post-classical", seed: 2026, gem: "gemPurple" },
    B: { name: "Lenia Fairy", game: "SPIRAL_FAIRY", prefix: "G", album: "psytrance", seed: 2027, gem: "gemGreen" },
  };
  const rnd = (x) => Math.floor(x + 0.5);
  function sigma(pad) {
    if (!Array.isArray(pad) || pad.length !== 8 || !pad.every(p => Number.isInteger(p) && p >= 0 && p <= 1000)) throw new Error("a pad is 8 integers 0..1000");
    return { x: rnd(pad[0] * 7 / 1000), y: rnd(pad[5] * 5 / 1000) };       // density -> x, dynamics -> y
  }
  const cellId = (side, pad) => { const s = SIDES[side], c = sigma(pad); return `${s.prefix}_${c.x}_${c.y}`; };
  /** The state of one side for an album id (default: the side's own album). */
  function state(side, albumId = null, albums = globalThis.Albums, audio = globalThis.RemixAudio) {
    if (!SIDES[side]) throw new Error("side is A or B");
    const s = SIDES[side], g = albums.BY_ID[albumId || s.album];
    if (!g) throw new Error("unknown album");
    return { side, name: s.name, game: s.game, albumId: g.id, album: g.album, genre: g.ja, bpm: audio ? audio.bpmOf(g.preset) : g.bpm, pad: g.preset.slice(), seed: s.seed, cell: cellId(side, g.preset), gem: s.gem };
  }
  /** "Sound momentum" for the face-off gauge: the mean of density, dynamics and tempo cells (0..1000). Neutral: a bigger number does not mean a better album. */
  const momentum = (pad) => Math.round((pad[0] + pad[5] + pad[2]) / 3);
  function share(a, b) { const ma = momentum(a.pad), mb = momentum(b.pad); return ma + mb === 0 ? 500 : Math.round(ma * 1000 / (ma + mb)); }
  return { SIDES, sigma, cellId, state, momentum, share };
})();
if (typeof module !== "undefined") module.exports = Fiku;
globalThis.Fiku = Fiku;
