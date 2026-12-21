/* Sonnet — car-nav appendix quiz (mirror of ppc_sdk/quiz.py) and the key simulation table.
 *
 * Pick one of the five sites; the questions come from a precomputed bank
 * (quiz.data.js), chosen by the driver's σ2 key id exactly as quiz.ride() does.
 * Every correct answer raises the game's octane (the 140+ boost and the optimisation
 * rate are game numbers, not a measurement of any route, Mapbox or a QPU) and the
 * sandbox car on the map drives faster.
 *
 * The bank carries its answers: this page is practice. A ranked contest grades on a server.
 */
(() => {
  const D = window.SONNET_QUIZ;
  const $ = id => document.getElementById(id);
  const esc = s => String(s).replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const FORMAT = "carquiz/1", ZERO = "0000000000000000";

  /* ---- sha256 stream (same bytes as quiz.Stream) ---- */
  class Stream {
    constructor(...parts) { this.seed = parts.map(p => (p === null || p === undefined ? "None" : String(p))).join("\0"); this.i = 0; this.buf = []; }   // Python writes "no round" as None
    async byte() {
      if (!this.buf.length) {
        const h = new Uint8Array(await crypto.subtle.digest("SHA-256", new TextEncoder().encode(this.seed + "\0" + this.i)));
        this.i++; this.buf = [...h];
      }
      return this.buf.shift();
    }
    async below(n) {
      const x = (((await this.byte()) << 24) | ((await this.byte()) << 16) | ((await this.byte()) << 8) | (await this.byte())) >>> 0;
      return x % n;
    }
    async shuffle(items) {
      const o = [...items];
      for (let i = o.length - 1; i > 0; i--) { const j = await this.below(i + 1); [o[i], o[j]] = [o[j], o[i]]; }
      return o;
    }
  }
  async function ride(node, keyId, round = null, n = 5) {
    const per = D.per_node, order = await new Stream(FORMAT, "ride", node, keyId, round).shuffle([...Array(per).keys()]);
    const qs = [], seen = new Set();
    for (const i of order) {
      const q = D.bank[node][i];
      if (!seen.has(q.prompt)) { seen.add(q.prompt); qs.push(q); }
      if (qs.length === n) break;
    }
    if (qs.length < n) throw new Error("bank too small for this many distinct questions");
    return { format: FORMAT, node, questions: qs };
  }

  /* ---- state: integer hundredths of an octane point ---- */
  const C = D.constants;
  const check = (q, given) => q.kind === "mcq"
    ? Number.isInteger(given) && given === q.answer
    : Number.isFinite(Number(given)) && String(given).trim() !== "" && Math.abs(Number(given) - q.answer) <= q.tol + 1e-9;
  class Run {
    constructor() { this.x = C.base_x100; this.streak = 0; this.best = 0; this.correct = 0; this.wrong = 0; this.answered = new Map(); }
    get octane() { return this.x / 100; }
    get boosted() { return this.x >= C.boost_x100; }
    get rate() { return Math.round(C.r_max * (1 - Math.exp(-((this.x - C.base_x100) / 100) / C.tau)) * 1e4) / 1e4; }
    answer(q, given) {
      if (this.answered.has(q.prompt)) return { counted: false, correct: this.answered.get(q.prompt), gain: 0 };
      const ok = check(q, given); this.answered.set(q.prompt, ok); let gain = 0;
      if (ok) {
        this.streak++; this.best = Math.max(this.best, this.streak); this.correct++;
        gain = C.gain_x10[q.difficulty] * (10 + Math.min(this.streak - 1, C.streak_steps));
        this.x = Math.min(C.cap_x100, this.x + gain);
      } else { this.streak = 0; this.wrong++; }
      return { counted: true, correct: ok, gain: gain / 100, octane: this.octane, streak: this.streak, rate: this.rate, boosted: this.boosted };
    }
  }

  /* ---- page ---- */
  let run = new Run(), cur = null, idx = 0, last = null;     // cur = current ride
  const keyId = () => (window.Keys && Keys.key ? Keys.key.id : ZERO);
  const node = id => D.nodes.find(n => n.id === id);
  const BASE_S = 28;                                          // the sandbox drive, in seconds

  function gauge() {
    const lo = C.base_x100 / 100, hi = C.cap_x100 / 100, pct = v => ((v - lo) / (hi - lo) * 100).toFixed(1);
    return `<div class="gauge" role="img" aria-label="オクタン価 ${run.octane.toFixed(2)}">
      <div class="gfill" style="width:${pct(run.octane)}%"></div><div class="gmark" style="left:${pct(C.boost_x100 / 100)}%"><span class="mono">140</span></div></div>
      <p class="mono"><b>${run.octane.toFixed(2)}</b> RON${run.boosted ? " · ブースト！" : ""} · 連続 ${run.streak} · 正解 ${run.correct} / 不正解 ${run.wrong}</p>
      <p>ルート最適化率 <b class="mono">${(run.rate * 100).toFixed(1)}%</b> · 地図の車の所要 <b class="mono">${BASE_S.toFixed(1)}s → ${(BASE_S * (1 - run.rate)).toFixed(1)}s</b></p>`;
  }
  function pick() {
    return `<div class="nodes">${D.nodes.map(n => `<button class="tile node" type="button" data-node="${n.id}">
      <div class="k">${n.id} · ${n.kind === "ocean" ? "海" : "陸"}</div><div class="t">${esc(n.name)}</div>
      <div class="d">教える内容：${esc(n.real_basis)}<br><span class="note">${esc(n.setting)}</span></div></button>`).join("")}</div>`;
  }
  function question() {
    const q = cur.questions[idx], n = node(cur.node);
    const body = q.kind === "mcq"
      ? `<div class="choices">${q.choices.map((c, i) => `<button class="btn" type="button" data-pick="${i}">${esc(c)}</button>`).join("")}</div>`
      : `<div class="row"><input id="qAns" class="field mono" inputmode="decimal" autocomplete="off" aria-label="答え"> <span class="mono">${esc(q.unit || "（単位なし）")}</span>
         <button class="btn solid" type="button" id="qSend">答える</button></div><p class="note">許容誤差 ±${q.tol}</p>`;
    return `<p class="note mono">${esc(n.id)} ${esc(n.name)} · 問 ${idx + 1} / ${cur.questions.length} · ${esc(q.topic)} · 難度 ${q.difficulty}</p>
      <div class="panel"><p class="qtext">${esc(q.prompt)}</p>${body}<div id="qRes" aria-live="polite"></div></div>`;
  }
  function result(q, r, given) {
    const ans = q.kind === "mcq" ? q.choices[q.answer] : `${q.answer} ${q.unit || ""}`;
    const said = !r.counted ? "この問題は回答済みです（加算なし）。"
      : r.correct ? `正解：オクタン価 +${r.gain.toFixed(2)}` : `不正解：正解は ${esc(ans)}`;
    return `<p class="verdict">${said}</p><p class="note">${esc(q.explain)}</p>
      <div class="row"><button class="btn solid" type="button" id="qNext">${idx + 1 < cur.questions.length ? "次の問題" : "結果へ"}</button></div>`;
  }
  function summary() {
    return `<div class="panel"><p class="verdict">${esc(node(cur.node).name)} 到着</p>${gauge()}
      <div class="row"><button class="btn solid" type="button" id="qAgain">別の拠点へ</button><button class="btn" type="button" data-go="sonnet://carnav/map">地図で車を見る</button></div></div>`;
  }
  function publish() { window.CARNAV_RATE = run.rate; }
  async function draw() {
    const box = $("quizBox"); if (!box) return;
    let html = `<div class="panel">${gauge()}</div>`;
    html += !cur ? `<h2>行き先を選ぶ</h2>${pick()}` : idx >= cur.questions.length ? summary() : question();
    box.innerHTML = html; publish();
    box.querySelectorAll("[data-node]").forEach(b => b.onclick = async () => {
      cur = await ride(b.dataset.node, keyId()); idx = 0; draw();
    });
    const q = cur && cur.questions[idx];
    const grade = given => {
      const r = run.answer(q, given); $("qRes").innerHTML = result(q, r, given);
      box.querySelectorAll("[data-pick],#qSend").forEach(x => x.disabled = true); publish();
      $("qNext").onclick = () => { idx++; draw(); };
      const g = box.querySelector(".gauge"); if (g) g.parentElement.innerHTML = gauge();
    };
    box.querySelectorAll("[data-pick]").forEach(b => b.onclick = () => grade(Number(b.dataset.pick)));
    if ($("qSend")) { $("qSend").onclick = () => grade($("qAns").value); $("qAns").onkeydown = e => { if (e.key === "Enter") $("qSend").click(); }; }
    if ($("qAgain")) $("qAgain").onclick = () => { cur = null; draw(); };
  }

  /* ---- what the keys are: the simulation table ---- */
  const YES = "○", NO = "×";
  function keysTable() {
    const K = D.keysim, a = K.assumptions;
    const rows = Object.entries(K.results).map(([k, v]) => `<tr><td class="mono">${k}</td><td>${esc(v.name)}</td>
      <td class="mono">${(v.availability_mean * 100).toFixed(1)}%</td><td class="mono">${(v.availability_p05 * 100).toFixed(1)}%</td>
      <td class="mono">${v.abuse_calls_mean.toLocaleString("ja-JP")}</td><td>${v.attributable ? YES : NO}</td><td>${v.revocable_per_player ? YES : NO}</td>
      <td>${v.offline_check ? YES : NO}</td><td>${v.real_key_reaches_players ? "届く" : "届かない"}</td></tr>`).join("");
    return `<div class="scroll"><table><tr><th></th><th>配り方</th><th>平均の可用率</th><th>悪い 5% の回</th><th>悪用された呼び出し</th><th>誰の鍵か分かる</th><th>1 人ずつ止められる</th><th>圏外で検証</th><th>本物の鍵</th></tr>${rows}</table></div>
      <p class="note">プレイヤー ${a.players} 人・${a.days} 日・${a.trials} 回の試行。1 人が 1 日に鍵を漏らす確率 ${a.leak_per_player_day}、正直な利用は 1 人 1 日 ${a.calls_per_player_day} 回、本物の鍵 1 本が 1 日にさばける量 ${a.pool_per_day.toLocaleString("ja-JP")} 回、漏れた後の攻撃は 1 日 ${a.abuse_per_day.toLocaleString("ja-JP")} 回（すべて仮の数字）。
      <b>${esc(K.note)}</b> 右 4 列は計算ではなく設計から決まる性質です。</p>`;
  }
  function scrunchies() {
    // two knotted scrunchies: a black one and a white one (the Google account and the σ2 key); drawn from shapes, not from a photo
    const blob = (cx, cy, r, fill, stroke) => { let d = ""; for (let i = 0; i < 10; i++) { const a = i / 10 * Math.PI * 2, rr = r * (i % 2 ? 0.78 : 1.0); d += `${i ? "L" : "M"}${(cx + Math.cos(a) * rr).toFixed(1)} ${(cy + Math.sin(a) * rr).toFixed(1)} `; }
      return `<path d="${d}Z" fill="${fill}" stroke="${stroke}" stroke-width="2" stroke-linejoin="round"/><circle cx="${cx}" cy="${cy}" r="${r * 0.22}" fill="var(--paper)" stroke="${stroke}" stroke-width="2"/>`; };
    return `<svg viewBox="0 0 300 128" role="img" aria-label="黒と白のシュシュが結ばれている。Google アカウントと σ2 の鍵" style="width:100%;max-width:340px;color:var(--ink)">
      ${blob(80, 56, 44, "var(--ink)", "var(--ink)")}${blob(220, 56, 44, "var(--paper)", "var(--ink)")}
      <path d="M118 52 C140 30 160 30 182 52 M118 62 C140 84 160 84 182 62" fill="none" stroke="var(--ink)" stroke-width="2.4"/>
      <text x="80" y="122" text-anchor="middle" class="mono" font-size="11" fill="var(--ink)">Google（人）</text>
      <text x="220" y="122" text-anchor="middle" class="mono" font-size="11" fill="var(--ink)">σ2 鍵（身元）</text></svg>`;
  }
  function page() {
    if (!D) return `<h1>クイズ · 拠点</h1><p class="verdict">quiz.data.js を読み込めませんでした。</p>`;
    if (!(globalThis.crypto && crypto.subtle)) return `<h1>クイズ · 拠点</h1><p class="verdict">安全な接続（https か localhost）が必要です。</p>`;
    return `<h1>クイズ · 拠点</h1>
      <p class="lede">行き先（陸 4・海 1）を選ぶと、地殻の硬さ・自噴圧・岩塩のキャップ・流体の流れについてのクイズが出ます。正解するたびにオクタン価が上がり、地図の車が速くなります。</p>
      <p class="note">問題は実在の教科書的な力学（静水圧・孔隙圧・ダルシー則・岩塩クリープ・玄武岩の掘削・沈み込み帯）で、答えはコードで計算しています。拠点の「設定」（自動形成ハイオク油田、マントル・コンジット）は資料のゲーム設定で、確立した科学ではありません。オクタン価 140 超と最適化率はゲームの数字で、実際の経路・Mapbox・QPU の計測ではありません。問題と答えをこのページが持っているので、練習用です。</p>
      <p class="note">ドライバー鍵：<b class="mono" id="qKey">${esc(keyId() === ZERO ? "未入場（練習用の固定値）" : keyId())}</b>。鍵 ID で問題の組が決まります。</p>
      <div id="quizBox"></div>
      <h2 style="margin-top:28px">2 つの Gemini 鍵の正体（シミュレーション）</h2>
      <div class="bipgrid"><div class="panel">${scrunchies()}<p class="note">黒と白のシュシュを結ぶように、Google アカウント（人）と σ2 の鍵（身元）を 1 組だけ結びます。Gemini の鍵はこの輪の外にあります。</p></div>
      <div class="panel"><ol class="note" style="margin:0;padding-left:20px"><li><b>Gemini の鍵は身元を表さない。</b>鍵は Google Cloud のプロジェクトのもので、人のものではありません。Google でログインしても、その人がどの鍵を持つかは分かりません。身元は σ2、Google は「1 人 1 鍵（ラウンドごと）」の確認だけに使います（Google の ID は塩付きハッシュで保存）。</li>
      <li><b>本物の鍵を全員に配ると破綻する。</b>ブラウザやノートブックに届いた値は取り出せます。下の表の A です。</li>
      <li><b>GEMINI_CANDY_FLASH__API_KEY は Google の鍵ではない。</b>Sonnet-Score が発行する、1 人ずつ・用途限定・期限付きの署名つきトークン（<span class="mono">candy1.…</span>）です。誰に出したか（σ2 鍵 ID）・回数の上限・期限を含み、圏外でも公開鍵で検証できます。本物の Gemini 鍵はサーバー側に置きます。</li></ol></div></div>
      ${keysTable()}
      <p class="note">Kaggle のコンペの採点実行でインターネットに出られるかは、そのコンペの規約によります。計画の前に規約を確かめてください。</p>`;
  }
  function mount() { if (D) draw(); }

  window.Quiz = { Stream, ride, Run, check, page, mount, get run() { return run; }, reset() { run = new Run(); cur = null; idx = 0; publish(); } };
})();
