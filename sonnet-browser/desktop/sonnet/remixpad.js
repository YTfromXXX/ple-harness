/* Remix pad and the park guard (decided 2026-12-21: remix controls work ONLY when the car is confirmed parked; unknown counts as moving).
   ParkGuard unlocks only when all of these hold at once: the speed signal is fresh and exactly 0; the car says it is parked (gear P or parking brake on); both have held for HOLD_S seconds;
   and a person has confirmed. Speed 0 alone is NOT enough, because a stop at a red light is not parking. Any violation (speed above 0, a stale or missing or odd signal, gear leaving P with the
   brake off) locks it at once and clears the confirmation. RemixPad: 8 cells, one coefficient per cell (the MENTE rule), neutral 0.5; every change goes through the guard.
   The remix itself (audio) is not built; the pad is the control model plus a reproducible fingerprint ("mv1:", layout "remix-pad" = 64 qubits as 8 cells, the same plan format as cure_oracle/qpu_lego/layout.py). */
"use strict";
const RemixPad = (() => {
  const STALE_S = 5, HOLD_S = 3, GEARS = ["P", "R", "N", "D"];
  const CELLS = ["density", "register", "tempo", "swing", "ornament", "dynamics", "tension", "timbre"];
  const LAYOUT = { name: "remix-pad", version: 1, cells: [8, 8, 8, 8, 8, 8, 8, 8] };

  class ParkGuard {
    constructor({ staleS = STALE_S, holdS = HOLD_S } = {}) { this.staleS = staleS; this.holdS = holdS; this.sig = null; this.at = -Infinity; this.since = null; this.confirmedAt = null; }
    static parked(sig) {
      if (!sig || typeof sig !== "object") return false;
      const { speedKmh: v, gear, parkingBrake: b } = sig;
      if (typeof v !== "number" || !Number.isFinite(v) || v < 0 || v !== 0) return false;                       // only an exact, finite 0 counts
      return (GEARS.includes(gear) && gear === "P") || b === true;                                               // unknown gear and unknown brake do not count
    }
    /** Feed the latest vehicle signal. Returns the state after it. */
    update(sig, now) {
      this.sig = sig; this.at = now;
      if (ParkGuard.parked(sig)) { if (this.since === null) this.since = now; }
      else { this.since = null; this.confirmedAt = null; }                                                       // any violation locks at once
      return this.state(now);
    }
    /** A person confirms. Only counts if the car has been parked for HOLD_S seconds with a fresh signal. */
    confirm(now) {
      const s = this.state(now);
      if (!s.ready) throw new Error(s.reason);
      this.confirmedAt = now; return this.state(now);
    }
    state(now) {
      if (!this.sig) return { locked: true, ready: false, reason: "no vehicle signal: treated as moving" };
      if (now - this.at > this.staleS) { this.since = null; this.confirmedAt = null; return { locked: true, ready: false, reason: "the vehicle signal is stale: treated as moving" }; }
      if (!ParkGuard.parked(this.sig)) return { locked: true, ready: false, reason: "not parked (speed must be exactly 0 with gear P or the parking brake on)" };
      if (this.since === null || now - this.since < this.holdS) return { locked: true, ready: false, reason: `parked, waiting ${Math.max(0, Math.ceil(this.holdS - (now - (this.since ?? now))))} s before it can be confirmed` };
      if (this.confirmedAt === null) return { locked: true, ready: true, reason: "parked: confirm to unlock" };
      return { locked: false, ready: true, reason: "unlocked" };
    }
    unlocked(now) { return !this.state(now).locked; }
    assert(now) { const s = this.state(now); if (s.locked) throw new Error("locked: " + s.reason); }
  }

  const hex = (b) => Array.from(new Uint8Array(b), x => x.toString(16).padStart(2, "0")).join("");
  const sha256 = async (s) => hex(await crypto.subtle.digest("SHA-256", new TextEncoder().encode(s)));
  class Pad {
    constructor(values = null) { this.v = values ? Pad.check(values) : CELLS.map(() => 500); }
    static check(v) { if (!Array.isArray(v) || v.length !== CELLS.length || !v.every(p => Number.isInteger(p) && p >= 0 && p <= 1000)) throw new Error("one integer 0..1000 (permille) per cell"); return v.slice(); }
    set(cell, permille, guard, now) {
      guard.assert(now);
      const i = typeof cell === "number" ? cell : CELLS.indexOf(cell);
      if (!Number.isInteger(i) || i < 0 || i >= CELLS.length) throw new Error("unknown cell");
      if (!Number.isInteger(permille) || permille < 0 || permille > 1000) throw new Error("a coefficient is an integer 0..1000");
      this.v[i] = permille; return this.v.slice();
    }
    /** Replace all 8 cells at once (for example a genre preset). Needs the park guard, like any other change. */
    load(values, guard, now) { guard.assert(now); this.v = Pad.check(values); return this.v.slice(); }
    reset(guard, now) { guard.assert(now); this.v = CELLS.map(() => 500); return this.v.slice(); }
    /** The same "mv1:" fingerprint format as cure_oracle/qpu_lego/layout.py mente_commit for this layout. */
    async fingerprint() {
      const id = `${LAYOUT.name}:${(await sha256(JSON.stringify({ c: LAYOUT.cells, n: LAYOUT.name, v: LAYOUT.version }))).slice(0, 12)}`;
      const co = (p) => `${Math.floor(p / 1000)}.${String(p % 1000).padStart(3, "0")}`;
      return "mv1:" + (await sha256(`${id}|${this.v.map((p, c) => `${String(c).padStart(3, "0")}:${co(p)}`).join(",")}`)).slice(0, 16);
    }
  }
  return { STALE_S, HOLD_S, CELLS, LAYOUT, ParkGuard, Pad };
})();
if (typeof module !== "undefined") module.exports = RemixPad;
globalThis.RemixPad = RemixPad;
