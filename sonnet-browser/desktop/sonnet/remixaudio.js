/* Sound for the remix pad. An original track is generated from (seed, bar number, the pad's 8 coefficients); nothing is sampled and no third-party music is used.
   compose() is a pure function on integers (a small integer PRNG, no trig), so the same inputs give the same notes on every machine; the sound itself is made with WebAudio oscillators.
   Cells: density (how many 16th steps sound), register (base note), tempo (70-150 BPM), swing (off-beat delay), ornament (grace notes), dynamics (velocity), tension (scale: from pentatonic to diminished), timbre (wave and filter).
   Playing is started by a button press (browsers require one). The remix controls stay behind the park guard (remixpad.js); the music itself is not locked. Volume is capped. */
"use strict";
const RemixAudio = (() => {
  const TPQ = 480, STEP = 120, STEPS = 16, BAR = STEP * STEPS, MAX_GAIN = 0.3;
  const SCALES = [[0, 2, 4, 7, 9], [0, 2, 4, 5, 7, 9, 11], [0, 2, 3, 5, 7, 8, 10], [0, 1, 3, 5, 7, 8, 10], [0, 1, 3, 4, 6, 7, 9, 10]];
  const WAVES = ["sine", "triangle", "sawtooth", "square"];
  const CELLS = ["density", "register", "tempo", "swing", "ornament", "dynamics", "tension", "timbre"];
  const clamp = (x) => Math.max(0, Math.min(1000, x | 0));
  function check(c) { if (!Array.isArray(c) || c.length !== 8 || !c.every(p => Number.isInteger(p) && p >= 0 && p <= 1000)) throw new Error("8 integer coefficients 0..1000"); return c; }
  function rng(seed) {   // mulberry32 on 32-bit integers
    let a = seed >>> 0;
    return () => { a = (a + 0x6d2b79f5) >>> 0; let t = a; t = Math.imul(t ^ (t >>> 15), t | 1); t ^= t + Math.imul(t ^ (t >>> 7), t | 61); return ((t ^ (t >>> 14)) >>> 0) / 4294967296; };
  }
  const bpmOf = (c) => 70 + Math.floor(check(c)[2] * 80 / 1000);
  const waveOf = (c) => WAVES[Math.min(3, Math.floor(check(c)[7] / 250))];
  const cutoffOf = (c) => 800 + check(c)[7] * 4;

  /** One bar of events: {t (ticks from the bar start), midi, dur (ticks), vel (1..127), kind}. */
  function compose(seed, bar, coeffs) {
    check(coeffs); if (!Number.isInteger(seed) || seed < 0 || seed > 0xffffffff || !Number.isInteger(bar) || bar < 0) throw new Error("seed 0..2^32-1 and a bar number 0 or more");
    const [density, register, , swing, ornament, dynamics, tension] = coeffs;
    const scale = SCALES[Math.min(4, Math.floor(tension / 200))], base = 48 + Math.floor(register * 24 / 1000);
    const r = rng((seed ^ Math.imul(bar + 1, 0x9e3779b1)) >>> 0), ev = [];
    let deg = (seed + bar * 3) % scale.length;
    const note = (d) => base + scale[((d % scale.length) + scale.length) % scale.length] + 12 * Math.floor(d / scale.length);
    for (let i = 0; i < STEPS; i++) {
      const on = r(), move = r(), orn = r(), strong = i % 4 === 0;
      deg += [-1, 0, 1, 2][Math.floor(move * 4)];
      const pOn = strong ? 0.55 + 0.45 * density / 1000 : 0.1 + 0.9 * density / 1000;                     // strong beats sound more often; a larger density only adds notes
      if (on >= pOn) continue;
      const t = i * STEP + (i % 2 === 1 ? Math.floor(swing * 40 / 1000) : 0), vel = Math.min(127, 40 + Math.floor(dynamics * 70 / 1000) + (strong ? 12 : 0));
      if (orn < ornament / 2000) ev.push({ t: Math.max(0, t - 40), midi: note(deg + 1), dur: 40, vel: Math.max(1, vel - 20), kind: "grace" });
      ev.push({ t, midi: note(deg), dur: 110, vel, kind: "lead" });
    }
    for (const t of [0, 8 * STEP]) ev.push({ t, midi: note(0) - 24, dur: 8 * STEP - 20, vel: Math.min(127, 50 + Math.floor(dynamics * 40 / 1000)), kind: "bass" });
    return ev.sort((a, b) => a.t - b.t || a.midi - b.midi);
  }
  const digest = async (events) => Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256", new TextEncoder().encode(JSON.stringify(events)))), b => b.toString(16).padStart(2, "0")).join("");
  const hz = (m) => 440 * Math.pow(2, (m - 69) / 12);

  /** Schedule one event on a WebAudio context at time `at` seconds. */
  function voice(ctx, out, e, at, secPerTick, wave, cutoff) {
    const o = ctx.createOscillator(), g = ctx.createGain(), f = ctx.createBiquadFilter(), dur = e.dur * secPerTick, peak = (e.vel / 127) * (e.kind === "bass" ? 0.5 : 0.35);
    o.type = e.kind === "bass" ? "triangle" : wave; o.frequency.value = hz(e.midi); f.type = "lowpass"; f.frequency.value = e.kind === "bass" ? 600 : cutoff;
    g.gain.setValueAtTime(0.0001, at); g.gain.linearRampToValueAtTime(peak, at + 0.01); g.gain.exponentialRampToValueAtTime(0.0001, at + Math.max(0.05, dur));
    o.connect(f); f.connect(g); g.connect(out); o.start(at); o.stop(at + Math.max(0.06, dur) + 0.02);
  }
  /** Render `bars` bars to samples (for tests and previews). The coefficients may be a function of the bar number. */
  async function renderOffline({ seed = 2026, coeffs, bars = 2, sampleRate = 22050 } = {}) {
    const get = typeof coeffs === "function" ? coeffs : () => coeffs, c0 = check(get(0)), spt = 60 / bpmOf(c0) / TPQ, total = bars * BAR * spt + 0.3;
    const ctx = new OfflineAudioContext(1, Math.ceil(total * sampleRate), sampleRate), master = ctx.createGain(); master.gain.value = 0.2; master.connect(ctx.destination);
    for (let b = 0; b < bars; b++) { const c = check(get(b)); for (const e of compose(seed, b, c)) voice(ctx, master, e, (b * BAR + e.t) * spt, spt, waveOf(c), cutoffOf(c)); }
    return (await ctx.startRendering()).getChannelData(0);
  }

  /** Live player: schedules bar by bar, reading the pad's current coefficients each time, so a remix takes effect at the next bar. */
  class Player {
    constructor(getCoeffs, { seed = 2026, gain = 0.15 } = {}) { this.get = getCoeffs; this.seed = seed; this.gain = Math.min(MAX_GAIN, Math.max(0, gain)); this.ctx = null; this.bar = 0; this.timer = null; this.next = 0; }
    setGain(v) { this.gain = Math.min(MAX_GAIN, Math.max(0, v)); if (this.master && this.ctx) this.master.gain.setTargetAtTime(this.gain, this.ctx.currentTime, 0.05); }
    get playing() { return !!this.ctx; }
    start() {
      if (this.ctx) return;
      const AC = globalThis.AudioContext || globalThis.webkitAudioContext; if (!AC) throw new Error("this browser has no WebAudio");
      this.ctx = new AC(); this.master = this.ctx.createGain(); this.master.gain.value = 0.0001; this.master.gain.linearRampToValueAtTime(this.gain, this.ctx.currentTime + 0.3);
      const comp = this.ctx.createDynamicsCompressor(); this.master.connect(comp); comp.connect(this.ctx.destination);
      this.bar = 0; this.next = this.ctx.currentTime + 0.1;
      const pump = () => {
        while (this.next < this.ctx.currentTime + 0.6) {
          const c = check(this.get()), spt = 60 / bpmOf(c) / TPQ;
          for (const e of compose(this.seed, this.bar, c)) voice(this.ctx, this.master, e, this.next + e.t * spt, spt, waveOf(c), cutoffOf(c));
          this.next += BAR * spt; this.bar++;
        }
      };
      pump(); this.timer = setInterval(pump, 100);
    }
    stop() {
      if (!this.ctx) return;
      clearInterval(this.timer); this.timer = null; const ctx = this.ctx; this.ctx = null;
      try { this.master.gain.cancelScheduledValues(ctx.currentTime); this.master.gain.setTargetAtTime(0.0001, ctx.currentTime, 0.05); } catch { /* already closed */ }
      this.master = null;
      setTimeout(() => ctx.close().catch(() => {}), 300);
    }
  }
  return { TPQ, STEP, STEPS, BAR, MAX_GAIN, CELLS, SCALES, WAVES, compose, digest, bpmOf, waveOf, cutoffOf, renderOffline, Player, check, rng };
})();
if (typeof module !== "undefined") module.exports = RemixAudio;
globalThis.RemixAudio = RemixAudio;
