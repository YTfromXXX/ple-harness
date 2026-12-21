/* ChartUI search device: a natural-language two-word search "<object> <part>" (for example "ペンギン 骨格") that runs the silhouette pipeline and answers with the 19 skeleton and 3 epidermis points.
   The pipeline is a line-for-line port of cure_oracle/qpu_lego/silhouette.py (detector, tracker with a memory bank of 3, 22 points, coarse FIKU hint); a Python test checks that both give the same points.
   The segmenter is a plug-in. "toy-local" reads a labelled synthetic grid (two penguins, or one ocarina stand-in); it is NOT a vision model. "sam3" is the slot for a real segmentation API
   (the notes' Meta SAM 3) and is NOT connected: it needs the player's own access, and nothing in this file makes a network request. Also gives a trajectory retest with a MENTE fingerprint
   (layout "penguin-orbit": 8 cells, one coefficient each). */
"use strict";
const ChartUI = (() => {
  const W = 64, H = 40, SKEL = 19, EPI = 3, FRAMES = 9;
  const K = (x, y) => x * 1000 + y, X = (k) => Math.floor(k / 1000), Y = (k) => k % 1000;       // pixel as one integer; numeric order = (x, y) order
  const pyRound = (v) => { const f = Math.floor(v), d = v - f; return d < 0.5 ? f : d > 0.5 ? f + 1 : (f % 2 === 0 ? f : f + 1); };   // Python rounds halves to even
  const fill = (test) => { const o = []; for (let x = 0; x < W; x++) for (let y = 0; y < H; y++) if (test(x, y)) o.push(K(x, y)); return o; };
  const ell = (cx, cy, rx, ry) => fill((x, y) => ((x - cx) * ry) ** 2 + ((y - cy) * rx) ** 2 <= (rx * ry) ** 2);
  const disc = (cx, cy, r) => fill((x, y) => (x - cx) ** 2 + (y - cy) ** 2 <= r * r);
  const uniq = (a) => Array.from(new Set(a)).sort((p, q) => p - q);
  const penguin = (cx, cy) => uniq([...ell(cx, cy, 5, 9), ...disc(cx, cy - 11, 3)]);
  const ocarina = (cx, cy) => uniq([...ell(cx, cy, 15, 8), ...fill((x, y) => x >= cx + 12 && x < cx + 22 && y >= cy - 3 && y < cy + 3)]);
  function scene(t, object = "penguin") {
    if (object === "ocarina") return { t, labels: ocarina(24, 20) };
    return { t, labels: uniq([...penguin(11 + 4 * Math.min(t, 4), 24), ...penguin(53 - 4 * Math.min(t, 4) + (t > 5 ? 4 * (t - 5) : 0), 24)]) };
  }
  function components(pix) {
    const left = new Set(pix), out = [];
    while (left.size) {
      const seed = Math.min(...left), comp = [seed], q = [seed]; left.delete(seed);
      while (q.length) {
        const k = q.shift(), x = X(k), y = Y(k);
        for (const n of [K(x + 1, y), K(x - 1, y), K(x, y + 1), K(x, y - 1)]) if (left.has(n)) { left.delete(n); comp.push(n); q.push(n); }
      }
      out.push(comp.sort((a, b) => a - b));
    }
    return out.sort((a, b) => a[0] - b[0]);
  }
  const centroid = (m) => [m.reduce((s, k) => s + X(k), 0) / m.length, m.reduce((s, k) => s + Y(k), 0) / m.length];

  class ToySegmenter { segment(frame) { return components(frame.labels); } }
  class Tracker {
    constructor(seg, bank = 3) { this.seg = seg || new ToySegmenter(); this.bank = bank; this.mem = new Map(); this.nextId = 0; }
    propagate(tid) {
      const h = this.mem.get(tid), [cx, cy] = centroid(h[h.length - 1]);
      let vx = 0, vy = 0; if (h.length > 1) { const [px, py] = centroid(h[h.length - 2]); vx = cx - px; vy = cy - py; }
      return [pyRound(cx + vx), pyRound(cy + vy)];
    }
    step(frame) {
      const dets = this.seg.segment(frame), pred = new Map([...this.mem.keys()].map(t => [t, this.propagate(t)])), out = new Map();
      for (const d of dets) {
        const set = new Set(d);
        let inside = [...pred].filter(([, p]) => set.has(K(p[0], p[1]))).map(([t]) => t);
        if (!inside.length) { inside = [this.nextId]; this.nextId++; }
        for (const k of d) {
          let best = inside[0], bd = Infinity;
          for (const t of inside) { const p = pred.get(t); const dd = p ? (p[0] - X(k)) ** 2 + (p[1] - Y(k)) ** 2 : 0; if (dd < bd) { bd = dd; best = t; } }
          if (!out.has(best)) out.set(best, []);
          out.get(best).push(k);
        }
      }
      const res = new Map();
      for (const [t, m] of out) { m.sort((a, b) => a - b); res.set(t, m); this.mem.set(t, [...(this.mem.get(t) || []), m].slice(-this.bank)); }
      return { tracks: res, components: dets.length };
    }
  }

  function depth(m) {
    const set = new Set(m), nb = (k) => [K(X(k) + 1, Y(k)), K(X(k) - 1, Y(k)), K(X(k), Y(k) + 1), K(X(k), Y(k) - 1)];
    const edge = m.filter(k => nb(k).some(n => !set.has(n))), d = new Map(edge.map(k => [k, 0])), q = [...edge];
    for (let i = 0; i < q.length; i++) for (const n of nb(q[i])) if (set.has(n) && !d.has(n)) { d.set(n, d.get(q[i]) + 1); q.push(n); }
    return { edge, d };
  }
  function fps(cands, first, k) {
    const pts = [first], dist = new Map(cands.map(c => [c, (X(c) - X(first)) ** 2 + (Y(c) - Y(first)) ** 2]));
    while (pts.length < k) {
      let nxt = cands[0]; for (const c of cands) if (dist.get(c) > dist.get(nxt)) nxt = c;                 // first maximum in sorted order, as Python's max()
      pts.push(nxt);
      for (const c of cands) dist.set(c, Math.min(dist.get(c), (X(c) - X(nxt)) ** 2 + (Y(c) - Y(nxt)) ** 2));
    }
    return pts;
  }
  function points(m) {
    if (m.length < SKEL + EPI + 20) throw new Error("mask is too small for 22 points");
    const { edge, d } = depth(m), edgeS = edge.slice().sort((a, b) => a - b);
    const epi = fps(edgeS, edgeS[0], EPI), all = m.slice().sort((a, b) => a - b);
    let centre = all[0]; for (const k of all) if (d.get(k) > d.get(centre)) centre = k;
    const skel = fps(all.filter(k => !epi.includes(k)), centre, SKEL);
    const xs = m.map(X), ys = m.map(Y), x0 = Math.min(...xs), y0 = Math.min(...ys), span = Math.max(Math.max(...xs) - x0, Math.max(...ys) - y0, 1);
    const norm = (k) => [Math.floor((X(k) - x0) * 255 / span), Math.floor((Y(k) - y0) * 255 / span)];
    return { skeleton: skel.map(norm), epidermis: epi.map(norm) };
  }
  function fikuHint(p) {
    const all = p.skeleton.concat(p.epidermis), xs = all.map(q => q[0]), ys = all.map(q => q[1]);
    const w = Math.max(...xs) - Math.min(...xs) + 1, h = Math.max(...ys) - Math.min(...ys) + 1;
    if (Math.max(w, h) >= 3 * Math.min(w, h)) return "LINE";
    const ymin = Math.min(...ys), top = all.filter(q => q[1] < ymin + Math.floor(h / 3)), bot = all.filter(q => q[1] >= ymin + Math.floor(2 * h / 3));
    const spread = (ps) => ps.length ? Math.max(...ps.map(q => q[0])) - Math.min(...ps.map(q => q[0])) : 0;
    if (top.length && bot.length && 3 * spread(top) < w && 3 * spread(bot) >= 2 * w) return "MOUNTAIN";
    if (4 * Math.max(w, h) <= 5 * Math.min(w, h)) return "CIRCLE";
    return "OTHER";
  }

  // ---- two-word natural-language query ----
  const OBJECTS = { "ペンギン": "penguin", "penguin": "penguin", "オカリナ": "ocarina", "ocarina": "ocarina" };
  function parse(raw) {
    if (typeof raw !== "string" || !raw.trim() || raw.length > 80 || /[\u0000-\u001f\u007f]/.test(raw)) throw new Error("a two-word query of at most 80 printable characters");
    const t = raw.normalize("NFKC").trim().split(/\s+/);
    const first = t[0].replace(/^[("「]+|[)"」]+$/g, "").toLowerCase(), rest = t.slice(1).join(" ").toLowerCase();
    const object = OBJECTS[first] || OBJECTS[t[0]];
    if (!object || !rest) throw new Error("expected <object> <part>, for example 「ペンギン 骨格」");
    const sk = /骨格|skeleton/.test(rest), ep = /表皮|epidermis/.test(rest);
    if (!sk && !ep) throw new Error("the second word must name a part: 骨格 (skeleton, 19) or 表皮 (epidermis, 3)");
    return { object, part: sk && ep ? "both" : sk ? "skeleton" : "epidermis" };
  }

  const SEGMENTERS = { "toy-local": () => new ToySegmenter(), sam3: () => { throw new Error("sam3 is not connected: it needs your own access to a real segmentation API; nothing was called"); } };
  /** Runs the pipeline over FRAMES frames. Returns per-frame tracks with their 22 points and hint. */
  function run(object = "penguin", segmenter = "toy-local") {
    if (!SEGMENTERS[segmenter]) throw new Error("unknown segmenter");
    const tr = new Tracker(SEGMENTERS[segmenter]()), frames = [];
    for (let t = 0; t < (object === "ocarina" ? 1 : FRAMES); t++) {
      const s = tr.step(scene(t, object)), tracks = {};
      for (const [id, m] of s.tracks) { const p = points(m); tracks[id] = { points: p, hint: fikuHint(p), pixels: m.length, centroid: centroid(m) }; }
      frames.push({ t, components: s.components, tracks });
    }
    return { object, segmenter, frames };
  }
  function search(q, segmenter = "toy-local") {
    const p = parse(q), r = run(p.object, segmenter), f0 = r.frames[0], ids = Object.keys(f0.tracks);
    return { kind: "chartui", query: p, segmenter, run: r, track: ids[0], points: f0.tracks[ids[0]].points, hint: f0.tracks[ids[0]].hint, shown: p.part };
  }

  // ---- trajectory retest ----
  const clamp = (x) => Math.max(0, Math.min(1000, Math.round(x * 1000)));
  const CELLS = ["tracks", "frames", "mean_speed", "max_speed", "merged_frames", "skeleton_box", "epidermis_spread", "area"];
  const LAYOUT = { name: "penguin-orbit", version: 1, cells: [8, 8, 8, 8, 8, 8, 8, 8] };
  function vectorOf(r) {
    const ids = new Set(); r.frames.forEach(f => Object.keys(f.tracks).forEach(i => ids.add(i)));
    const speeds = [];
    for (const id of ids) for (let i = 1; i < r.frames.length; i++) { const a = r.frames[i - 1].tracks[id], b = r.frames[i].tracks[id]; if (a && b) speeds.push(Math.hypot(b.centroid[0] - a.centroid[0], b.centroid[1] - a.centroid[1])); }
    const mean = (a) => a.length ? a.reduce((s, v) => s + v, 0) / a.length : 0;
    const merged = r.frames.filter(f => f.components < Object.keys(f.tracks).length).length;
    const boxes = [], spreads = [], areas = [];
    for (const f of r.frames) for (const t of Object.values(f.tracks)) {
      const sk = t.points.skeleton, w = Math.max(...sk.map(q => q[0])) - Math.min(...sk.map(q => q[0])) + 1, h = Math.max(...sk.map(q => q[1])) - Math.min(...sk.map(q => q[1])) + 1;
      boxes.push(w * h / 65025); const e = t.points.epidermis; let s = 0;
      for (let i = 0; i < 3; i++) for (let j = i + 1; j < 3; j++) s += Math.hypot(e[i][0] - e[j][0], e[i][1] - e[j][1]);
      spreads.push(s / 3 / 360); areas.push(t.pixels / 500);
    }
    return [clamp(ids.size / 4), clamp(r.frames.length / 16), clamp(mean(speeds) / 10), clamp(Math.max(0, ...speeds) / 10), clamp(merged / r.frames.length), clamp(mean(boxes)), clamp(mean(spreads)), clamp(mean(areas))];
  }
  async function retest(object = "penguin", expected = null, segmenter = "toy-local") {
    const M = globalThis.MenteSearch; if (!M) throw new Error("mentesearch.js is not loaded");
    const a = vectorOf(run(object, segmenter)), b = vectorOf(run(object, segmenter));
    const fa = await M.fingerprint(a, LAYOUT), fb = await M.fingerprint(b, LAYOUT);
    const out = { mode: "retest", object, vector: a, cells: CELLS, fingerprint: fa, repeatable: fa === fb };
    if (expected !== null) { if (!/^mv1:[0-9a-f]{16}$/.test(expected)) throw new Error("expected must be mv1: + 16 hex"); out.matches = expected === fa; }
    return out;
  }
  return { W, H, SKEL, EPI, FRAMES, penguin, ocarina, scene, components, Tracker, ToySegmenter, points, fikuHint, parse, run, search, vectorOf, retest, LAYOUT, CELLS, SEGMENTERS, pyRound };
})();
if (typeof module !== "undefined") module.exports = ChartUI;
globalThis.ChartUI = ChartUI;
