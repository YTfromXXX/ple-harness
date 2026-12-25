/* White-paper frame: the game transition that joins the ChartUI search device and the MENTE search device, with two scientists (FIKU A and B) who sign.
   look  -> symbols -> frame -> signed
   look:    scientist A asks the way: a two-word ChartUI search ("ペンギン 骨格") runs the silhouette pipeline and the trajectory is retested (it must repeat).
   symbols: MENTE dual search: the ChartUI orbit fingerprint beside a symbol search (FIKU shapes, rare metals), each with its own fingerprint-style pair digest.
   frame:   the paper's frame is built from those results; scientist B may add knowledge lines (text B supplies, at most 8 lines of 120 printable characters).
   signed:  both scientists sign the same frame with their own sigma2 keys; two distinct valid signatures are required. Nothing leaves the page. Keys here are generated in memory for the demo. */
"use strict";
const PaperFrame = (() => {
  const FORMAT = "paperframe/1", DOMAIN = "paperframe/1 sigma2\0", STATES = ["look", "symbols", "frame", "signed"];
  const FIKU = { LINE: ["一列縦隊", "line", "column"], CIRCLE: ["包囲陣形", "circle", "ring"], CROSS: ["十字封鎖", "cross"], TRIANGLE: ["三角連携", "triangle"], SPIRAL: ["追跡螺旋", "spiral"], KNOT: ["陣営交差点", "knot", "交差", "接触", "crossing", "touch"], MOUNTAIN: ["富士山型陣形", "mountain", "fuji"] };
  const METALS = [["Li", "lithium", "battery"], ["Co", "cobalt", "battery"], ["Ga", "gallium", "semiconductor"], ["Ge", "germanium", "semiconductor"], ["In", "indium", "semiconductor"], ["Nb", "niobium", "refractory"], ["Ta", "tantalum", "refractory"],
    ["W", "tungsten", "refractory"], ["Re", "rhenium", "refractory"], ["Pd", "palladium", "platinum-group"], ["Ir", "iridium", "platinum-group"], ["Pt", "platinum", "platinum-group"], ["Nd", "neodymium", "rare-earth"], ["Dy", "dysprosium", "rare-earth"]];
  const SLOTS = new Set(["object", "part", "n", "fiku", "fp"]);
  const enc = new TextEncoder(), hex = (b) => Array.from(new Uint8Array(b), x => x.toString(16).padStart(2, "0")).join("");
  const sha256 = async (s) => hex(await crypto.subtle.digest("SHA-256", typeof s === "string" ? enc.encode(s) : s));
  const canon = (v) => Array.isArray(v) ? "[" + v.map(canon).join(",") + "]" : v && typeof v === "object" ? "{" + Object.keys(v).sort().map(k => JSON.stringify(k) + ":" + canon(v[k])).join(",") + "}" : JSON.stringify(v);
  const norm = (s) => String(s).normalize("NFKC").toLowerCase();

  function symbolSearch(q) {
    const w = norm(q).split(/\s+/).filter(Boolean);
    if (!w.length || String(q).length > 80) throw new Error("symbol query: 1..80 characters");
    const hits = [];
    for (const [id, tags] of Object.entries(FIKU)) if (w.every(x => [id, ...tags].some(t => norm(t).includes(x)))) hits.push({ kind: "fiku", id, label: tags[0] });
    for (const [s, n, g] of METALS) if (w.every(x => [s, n, g].some(t => norm(t).includes(x)))) hits.push({ kind: "metal", id: s, label: n });
    return hits;
  }
  /** Fixed template slots only; the result is checked like a fikumail line (printable, at most 120). */
  function render(t, ctx) {
    const found = [...t.matchAll(/\{([^{}]*)\}/g)].map(m => m[1]), rest = t.replace(/\{[^{}]*\}/g, "");
    if (found.some(s => !SLOTS.has(s)) || /[{}]/.test(rest)) throw new Error("template may only use {object} {part} {n} {fiku} {fp}");
    const out = t.replace(/\{([^{}]*)\}/g, (_, k) => String(ctx[k]));
    if (!out.length || out.length > 120 || /[\u0000-\u001f\u007f]/.test(out)) throw new Error("line must be 1..120 printable characters");
    return out;
  }
  const LINES = {
    look: [["A", "『{object}』の{part}を見たいのですが、道を教えてください。"], ["B", "{n} 点を取りました。FIKU は {fiku} です。"]],
    symbols: [["A", "軌道の指紋は {fp} です。次に探す記号は？"], ["B", "記号は {fiku} が近いでしょう。"]],
    frame: [["B", "知っていることを書き足します。署名の前なら何度でも。"], ["A", "枠が決まったら二人で署名します。"]],
    signed: [["A", "署名しました。"], ["B", "二人の署名がそろいました。"]],
  };

  class Paper {
    constructor(deps = {}) {
      this.chartui = deps.chartui || globalThis.ChartUI; this.mente = deps.mente || globalThis.MenteSearch; this.clock = deps.clock || (() => Math.floor(Date.now() / 1000));
      this.state = "look"; this.history = []; this.lines = []; this.knowledge = []; this.sigs = {}; this.frame = null; this.ctx = {};
    }
    say(state) { for (const [who, t] of LINES[state]) this.lines.push({ who, state, text: render(t, this.ctx) }); }
    go(to, why) { this.history.push({ from: this.state, to, why }); this.state = to; }
    need(state) { if (this.state !== state) throw new Error(`this step needs the state "${state}", but it is "${this.state}"`); }

    async look(q) {
      this.need("look");
      const s = this.chartui.search(q), rt = await this.chartui.retest(s.query.object, null);
      if (!rt.repeatable) throw new Error("the trajectory did not repeat; the retest failed");
      this.search = s; this.retest = rt;
      this.ctx = { object: s.query.object === "penguin" ? "ペンギン" : "オカリナ", part: s.query.part === "skeleton" ? "骨格" : s.query.part === "epidermis" ? "表皮" : "骨格と表皮", n: s.query.part === "skeleton" ? 19 : s.query.part === "epidermis" ? 3 : 22, fiku: s.hint, fp: rt.fingerprint };
      this.say("look"); this.go("symbols", "ChartUI answered and the retest repeated");
      return { search: s, retest: rt };
    }
    async symbols(q2 = null) {
      this.need("symbols");
      const merged = this.search.run.frames.some(f => f.components < Object.keys(f.tracks).length);
      const query = q2 || (merged ? "knot" : "line"), hits = symbolSearch(query);
      if (!hits.length) throw new Error("no symbol matches that query");
      const pair = await sha256(`${this.retest.fingerprint}|${hits.map(h => h.id).join(",")}`);
      this.dual = { query, hits, left: this.retest.fingerprint, pair: "md1:" + pair.slice(0, 16), suggested: !q2 };
      this.ctx.fiku = hits[0].id; this.say("symbols"); this.go("frame", "symbols found"); this.say("frame");
      return this.dual;
    }
    addKnowledge(text) {
      this.need("frame");
      if (typeof text !== "string" || !text.trim() || text.length > 120 || /[\u0000-\u001f\u007f]/.test(text)) throw new Error("a knowledge line is 1..120 printable characters");
      if (this.knowledge.length >= 8) throw new Error("at most 8 knowledge lines");
      this.knowledge.push(text.trim()); this.sigs = {}; return this.knowledge.length;       // any edit voids earlier signatures
    }
    async buildFrame() {
      this.need("frame");
      const r = this.search;
      this.frame = { format: FORMAT, topic: r.query, segmenter: r.segmenter, hint: r.hint, points_digest: await sha256(canon(r.points)), orbit: { layout: this.chartui.LAYOUT.name, fingerprint: this.retest.fingerprint, repeatable: this.retest.repeatable },
                     symbols: this.dual.hits.map(h => h.id), dual: this.dual.pair, knowledge: this.knowledge.slice(), asker: "A", guide: "B", iat: this.clock() };
      return this.frame;
    }
    message() { return enc.encode(DOMAIN + canon(this.frame)); }
    async sign(who, key) {
      this.need("frame");
      if (!this.frame) await this.buildFrame();
      if (who !== "A" && who !== "B") throw new Error("signer must be A or B");
      const sig = new Uint8Array(await crypto.subtle.sign("Ed25519", key.privateKey, this.message()));
      this.sigs[who] = `${globalThis.Sigma2.PREFIX}:${globalThis.Sigma2.b64(key.public)}:${globalThis.Sigma2.b64(sig)}`;
      if (this.sigs.A && this.sigs.B) {
        const ok = await PaperFrame.verify(this.frame, [this.sigs.A, this.sigs.B]);
        if (ok.valid < 2) { delete this.sigs[who]; throw new Error("two distinct valid signatures are required"); }
        this.say("signed"); this.go("signed", "two distinct valid signatures");
      }
      return this.sigs[who];
    }
  }

  /** Counts distinct valid signatures over the frame; trusted (key ids) optional. */
  async function verify(frame, sigs, trusted = null) {
    const S = globalThis.Sigma2, msg = enc.encode(DOMAIN + canon(frame)), ids = new Set();
    for (const s of sigs) {
      try {
        const { pub, sig } = S.parse(s), k = await crypto.subtle.importKey("raw", pub, { name: "Ed25519" }, false, ["verify"]);
        if (await crypto.subtle.verify("Ed25519", k, sig, msg)) { const id = await S.keyId(pub); if (!trusted || trusted.includes(id)) ids.add(id); }
      } catch { /* a bad signature simply does not count */ }
    }
    return { valid: ids.size, ids: [...ids] };
  }
  return { FORMAT, STATES, FIKU, METALS, Paper, symbolSearch, render, verify, canon, sha256, LINES };
})();
if (typeof module !== "undefined") module.exports = PaperFrame;
globalThis.PaperFrame = PaperFrame;
