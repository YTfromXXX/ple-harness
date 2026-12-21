/* MENTE search device (the layer above map search and page search). It does not find anything itself: it wraps a result with a MENTE vector, one coefficient per cell,
   and a fingerprint, and can retest a search. Layout "search-device" v1 = 64 qubits as 8 cells of 8, the same plan format as cure_oracle/qpu_lego/layout.py, and the fingerprint is the
   same "mv1:" + 16 hex that `mente_commit` makes there (a Python test checks the two agree), so it can be bound into a login code like any other MENTE fingerprint.
   Modes written in the notes as (.ChartUI):(retest or main(API)): "retest" re-runs the search from scratch and compares fingerprints (optionally with one you were given);
   "main" is the API path and is NOT connected. No network request is made. The features are plain arithmetic on the result (see CELLS), not a model's judgement. */
"use strict";
const MenteSearch = (() => {
  const LAYOUT = { name: "search-device", version: 1, cells: [8, 8, 8, 8, 8, 8, 8, 8] };
  const CELLS = ["distance", "bearing", "plane_gap", "altitude", "pm_min", "pm_mean", "pm_max", "mass"];
  const hex = (buf) => Array.from(new Uint8Array(buf), b => b.toString(16).padStart(2, "0")).join("");
  const sha256 = async (s) => {
    if (!globalThis.crypto || !crypto.subtle) throw new Error("needs a secure context (https, localhost or a local file)");
    return hex(await crypto.subtle.digest("SHA-256", new TextEncoder().encode(s)));
  };
  const clamp = (x) => Math.max(0, Math.min(1000, Math.round(x * 1000)));

  async function layoutId(l = LAYOUT) {
    const body = JSON.stringify({ c: l.cells, n: l.name, v: l.version });      // keys in sorted order, no spaces: same bytes as Python's sort_keys + compact separators
    return `${l.name}:${(await sha256(body)).slice(0, 12)}`;
  }
  const coeff = (p) => `${Math.floor(p / 1000)}.${String(p % 1000).padStart(3, "0")}`;
  async function fingerprint(vec, l = LAYOUT) {
    if (!Array.isArray(vec) || vec.length !== l.cells.length || !vec.every(p => Number.isInteger(p) && p >= 0 && p <= 1000)) throw new Error("one integer 0..1000 (permille) per cell");
    return "mv1:" + (await sha256(`${await layoutId(l)}|${vec.map((p, c) => `${String(c).padStart(3, "0")}:${coeff(p)}`).join(",")}`)).slice(0, 16);
  }

  /** Permille vector of a map result: a route fills all 8 cells, a place only the first two (latitude and longitude, shifted to 0..1), everything else 0. */
  function vectorOf(result) {
    if (result && result.kind === "route") {
      const r = result.route;
      return [clamp(Math.min(r.km / 1000, 1)), clamp(r.bearing / 360), clamp(Math.min(r.gapKm / 5, 1)), clamp(r.maxAltM / 20000), clamp(r.concMin / 45), clamp(r.concMean / 45), clamp(r.concMax / 45), clamp(Math.min(r.massKg / 20000, 1))];
    }
    if (result && result.kind === "place" && result.places.length) { const p = result.places[0]; return [clamp((p.lat + 90) / 180), clamp((p.lng + 180) / 360), 0, 0, 0, 0, 0, 0]; }
    throw new Error("only a route or a place has a MENTE vector");
  }

  async function annotate(result) {
    const vector = vectorOf(result);
    return { vector, cells: CELLS, layout: await layoutId(), fingerprint: await fingerprint(vector) };
  }
  /** Re-run the search from scratch with the lower layer `search(q)` and compare. `expected` is a fingerprint you were given earlier, if any. */
  async function retest(q, search, expected = null) {
    const a = await annotate(search(q)), b = await annotate(search(q));
    const out = { mode: "retest", query: q, fingerprint: a.fingerprint, repeatable: a.fingerprint === b.fingerprint };
    if (expected !== null) {
      if (!/^mv1:[0-9a-f]{16}$/.test(expected)) throw new Error("expected must be mv1: + 16 hex");
      out.matches = expected === a.fingerprint;
    }
    return out;
  }
  const main = () => ({ mode: "main", connected: false, note: "the API path is not connected; nothing was sent" });
  return { LAYOUT, CELLS, layoutId, fingerprint, vectorOf, annotate, retest, main };
})();
if (typeof module !== "undefined") module.exports = MenteSearch;
globalThis.MenteSearch = MenteSearch;
