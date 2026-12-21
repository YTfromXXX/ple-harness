/* Sonnet — the two Gemini keys and the BIP-only entry (mirror of ppc_sdk/candy.py).
 *
 * GEMINI_API_KEY (the player's own): held in this page's memory only. Never written to
 * localStorage / IndexedDB, never put in a score or the address bar, cleared on reload.
 * It is sent only to Google's Gemini endpoint, and only when "接続確認" is clicked.
 *
 * GEMINI_CANDY_FLASH__API_KEY (maintained by Sonnet-Score): its value never comes to the
 * browser. While it is "Placeholder", the Candy Flash lane shows synthetic records derived
 * from the σ2 key id — the same bytes as candy.synthetic() in Python, marked synthetic.
 */
(() => {
  const PLACEHOLDER = "Placeholder", VERSION = "2.0";
  const EVENTS = [null, "BENCHMARK_COMPLETE", "BANNER_CREATION_TRIGGERED"];
  const GEMINI_KEY = /^AIza[0-9A-Za-z_-]{35}$/;
  const TOKEN_SHAPE = /^candy1\.[A-Za-z0-9_-]{20,1024}\.[A-Za-z0-9_-]{86}$/;   // a Sonnet-Score credential, not a Google key
  const GEMINI = "https://generativelanguage.googleapis.com/v1beta/models?pageSize=1";
  const CANDY_MODE = "synthetic";      // the server's lane; Placeholder for now

  function classify(v) {
    if (v == null || !String(v).trim()) return "missing";
    v = String(v).trim();
    if (v === PLACEHOLDER) return "placeholder";
    if (TOKEN_SHAPE.test(v)) return "token";
    return GEMINI_KEY.test(v) ? "gemini" : "invalid";
  }
  function hint(v) {
    const k = classify(v);
    if (k === "gemini") { v = String(v).trim(); return `${v.slice(0, 4)}…${v.slice(-4)}`; }
    if (k === "token") return `candy1.…${String(v).trim().slice(-4)}`;
    return { missing: "未設定", placeholder: PLACEHOLDER, invalid: "形式が違います" }[k];
  }
  async function synthetic(keyId, n = 3, tick0 = 0) {
    if (!/^[0-9a-f]{16}$/.test(keyId)) throw new Error("key_id must be a σ2 key id (16 lowercase hex)");
    const out = [];
    for (let i = 0; i < n; i++) {
      const h = new Uint8Array(await crypto.subtle.digest("SHA-256",
        new TextEncoder().encode(`gemini-candy-flash/${VERSION}\0${keyId}\0${i}`)));
      const v = h[0] * 256 + h[1], ev = EVENTS[h[2] % EVENTS.length];
      out.push({ key_id: "synthetic-" + [...h.slice(0, 6)].map(b => b.toString(16).padStart(2, "0")).join(""),
        player_id: "bip:" + keyId, api_version: VERSION,
        benchmark_score: (700 + Math.floor((v * 290 + 32767) / 65535)) / 1000,
        event_triggered: ev !== null, event_type: ev, tick: tick0 + i, synthetic: true, source: PLACEHOLDER });
    }
    return out;
  }

  /* ---- the player's own key: memory only ---- */
  let userKey = null;
  const UserKey = {
    set(v) {
      const k = classify(v);
      if (k === "token") throw new Error("candy1 は Sonnet-Score の鍵です。ここには自分の Gemini 鍵（AIza…）を入れてください");
      if (k === "invalid" || k === "missing") throw new Error(k === "missing" ? "鍵が空です" : "Gemini の鍵の形式（AIza… 39 文字）ではありません");
      userKey = String(v).trim(); return k;
    },
    clear() { userKey = null; },
    get kind() { return classify(userKey); },
    get hint() { return hint(userKey); },
    async check() {
      const k = classify(userKey);
      if (k !== "gemini") return { ok: false, why: k === "placeholder" ? "Placeholder なので呼び出しません（合成データのまま）" : "鍵がありません" };
      const r = await fetch(GEMINI, { headers: { "x-goog-api-key": userKey }, credentials: "omit", cache: "no-store", referrerPolicy: "no-referrer" });
      return { ok: r.ok, status: r.status, why: r.ok ? "Gemini に届きました" : r.status === 400 || r.status === 403 ? "鍵が受け付けられませんでした" : "応答 " + r.status };
    },
  };

  /* ---- header chips + key panel ---- */
  const $ = id => document.getElementById(id);
  const esc = s => String(s).replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  function drawChips() {
    const k = UserKey.kind;
    $("gKeyHint").textContent = UserKey.hint;
    $("gKeyBtn").dataset.state = k;
    $("candyChip").textContent = `Candy Flash · ${CANDY_MODE === "synthetic" ? PLACEHOLDER : "live"}`;
  }
  function mountHeader() {
    if (!$("gKeyBtn")) return;
    drawChips();
    $("gKeyBtn").onclick = () => { const p = $("keyPanel"); p.hidden = !p.hidden; $("gKeyBtn").setAttribute("aria-expanded", String(!p.hidden)); if (!p.hidden) $("gKey").focus(); };
    const out = (t, bad) => { $("gOut").textContent = t; $("gOut").classList.toggle("bad", !!bad); };
    $("gUse").onclick = () => {
      try { const k = UserKey.set($("gKey").value); out(k === "placeholder" ? "Placeholder を使います：Gemini は呼ばず、合成データで進みます。" : `鍵 ${UserKey.hint} をこのページのメモリに置きました（保存はしません）。`); }
      catch (e) { out(e.message, true); }
      $("gKey").value = ""; drawChips();
    };
    $("gClear").onclick = () => { UserKey.clear(); $("gKey").value = ""; out("鍵を消しました。"); drawChips(); };
    $("gCheck").onclick = async () => {
      out("確認中…");
      try { const r = await UserKey.check(); out((r.status ? r.status + " " : "") + r.why, !r.ok); }
      catch { out("届きませんでした（ネットワーク、またはこのページの通信制限）", true); }
    };
  }

  /* ---- BIP-only entry: practice mode, no seat ---- */
  const STEPS = [["clay", "粘土", "単語を入れる"], ["shape", "成形", "鍵を作る"], ["holes", "穴あけ", "鍵の指紋"],
                 ["mold", "型に並べる", "端末に保存（任意）"], ["play", "試奏", "練習ラウンド"], ["stage", "本番へ", "チケットで席に登録"]];
  let reached = 0, played = null;

  function fingerprint(id) {
    // metaphor: the key id decides which of ten holes are carved; it has no musical meaning
    const bits = id ? parseInt(id.slice(0, 4), 16) : 0;
    const P = [[86, 58], [112, 52], [138, 50], [164, 52], [190, 57], [100, 86], [128, 90], [156, 90], [184, 84], [60, 72]];
    const holes = P.map(([x, y], i) => id && (bits >> i) & 1
      ? `<circle cx="${x}" cy="${y}" r="6.5" fill="var(--ink)"/>`
      : `<circle cx="${x}" cy="${y}" r="6.5" fill="none" stroke="var(--ink)" stroke-width="1.4" stroke-dasharray="${id ? "" : "2 3"}"/>`).join("");
    const group = id ? id.match(/.{4}/g).join(" ") : "---- ---- ---- ----";
    return `<svg id="bOca" viewBox="0 0 280 150" role="img" aria-label="鍵 ID ${id || "なし"} の指紋オカリナ" style="width:100%;max-width:360px;color:var(--ink)">
      <path d="M22 78 C30 34 150 20 232 52 C262 64 262 100 232 112 C170 132 60 128 30 104 C22 98 20 88 22 78Z" fill="var(--paper)" stroke="var(--ink)" stroke-width="2"/>
      <path d="M232 52 L268 44 L270 58 L240 66" fill="var(--paper)" stroke="var(--ink)" stroke-width="2"/>
      <path d="M40 112 C90 124 170 124 224 108" fill="none" stroke="var(--line)" stroke-width="5"/>
      ${holes}<text x="140" y="146" text-anchor="middle" class="mono" font-size="13" fill="var(--ink)">${group}</text></svg>`;
  }
  function stepper() {
    return `<ol class="steps">${STEPS.map(([k, n, d], i) => `<li data-step="${k}" class="${i < reached ? "done" : i === reached ? "active" : ""}"><b>${i + 1} ${n}</b><span>${d}</span></li>`).join("")}</ol>`;
  }
  function page() {
    const ok = window.Sigma2 && window.SONNET_BIP39 && globalThis.crypto && crypto.subtle;
    if (!ok) return `<h1>BIP だけで入場</h1><p class="verdict">この環境では使えません：安全な接続（https か localhost）と Ed25519 に対応したブラウザが必要です。</p>`;
    return `<h1>BIP だけで入場</h1>
      <p class="lede">チケットがなくても、BIP39 の単語から作った σ2 の鍵だけで入れます。<b>練習モード</b>です：席には座れず、ラウンドの成績にもなりませんが、署名・検証・地図での練習・Candy Flash の記録まで進めます。あとでチケットを開けば、同じ鍵がその席に登録されます。</p>
      <div id="bSteps">${stepper()}</div>
      <p class="note">工程名はオカリナづくり（粘土 → 成形 → 穴あけ → 型 → 試奏）にたとえたものです。暗号の処理そのものは σ2（BIP39 → SLIP-0010 → Ed25519）です。</p>
      <div class="bipgrid">
        <div class="panel"><h2>1 粘土 — 単語</h2>
          <textarea id="bMn" class="mono" autocomplete="off" spellcheck="false" placeholder="12〜24 語（この端末の中だけで使います）"></textarea>
          <div class="row"><input id="bPass" type="password" autocomplete="off" placeholder="パスフレーズ（任意）" class="field">
            <button class="btn solid" type="button" id="bRestore">単語から入場</button></div>
          <div class="row"><button class="btn" type="button" id="bNew">新しい 12 語で入場</button><button class="btn" type="button" id="bLoad">この端末の鍵で入場</button></div>
          <div id="bWords" hidden><p class="verdict">この 12 語を紙に書いてオフラインで保管してください。画面を閉じると二度と表示しません。チャット・Kaggle・サーバーには入力しないでください。</p><p class="mono" id="bWordsText"></p></div>
        </div>
        <div class="panel"><h2>2 成形 · 3 穴あけ</h2>
          <p>鍵 ID：<b class="mono" id="bId">なし</b></p><div id="bFig">${fingerprint(null)}</div>
          <p class="note">穴の配置は鍵 ID から決めた指紋です（たとえ。音程の意味はありません）。同じ単語なら、どの端末でも同じ形になります。</p></div>
        <div class="panel"><h2>4 型に並べる</h2>
          <p class="note">この端末に保存すると、次からは単語を入れずに入れます（秘密鍵は取り出せない形で保存）。共用の端末では保存しないでください。</p>
          <div class="row"><button class="btn" type="button" id="bSave" disabled>この端末に保存</button><button class="btn" type="button" id="bSkip" disabled>保存しないで進む</button></div></div>
        <div class="panel"><h2>5 試奏 — 練習ラウンド</h2>
          <p class="note">今のセッションの楽譜に署名し、この端末で検証します。Candy Flash の欄は、Sonnet-Score の鍵が <span class="mono">Placeholder</span> の間は合成データです（計測値ではありません）。</p>
          <div class="row"><button class="btn solid" type="button" id="bPlay" disabled>署名して試奏</button></div>
          <p class="mono" id="bPlayOut" aria-live="polite"></p><div id="bCandy"></div></div>
      </div>
      <div class="panel"><h2>6 本番へ</h2>
        <p>BIP だけでできないこと：席に座る · <span class="mono">POST /keys</span>（チケットのチャレンジが必要）· ラウンドの成績。Pop Pass のチケット URL をアドレス欄に貼ると、この鍵で席に登録できます。</p>
        <div class="row"><button class="btn" type="button" data-go="sonnet://carnav/map">地図で練習</button><button class="btn" type="button" data-go="sonnet://keys/">署名の鍵</button><button class="btn" type="button" data-go="sonnet://simulate/">入場シミュレーション</button></div></div>
      <p class="mono" id="bOut" aria-live="polite"></p>`;
  }
  function candyTable(rows) {
    return `<div class="scroll"><table class="mono"><tr><th>tick</th><th>key_id</th><th>bench</th><th>event</th><th></th></tr>${rows.map(r =>
      `<tr><td>${r.tick}</td><td>${esc(r.key_id)}</td><td>${r.benchmark_score.toFixed(3)}</td><td title="${esc(r.event_type || "")}">${esc(r.event_type ? r.event_type.split("_")[0] : "—")}</td><td>合成</td></tr>`).join("")}</table></div>
      <p class="note">source: ${PLACEHOLDER} · api v${VERSION} · player bip:${esc(rows[0].player_id.slice(4))}</p>`;
  }
  function mount() {
    if (!$("bRestore")) return;
    const say = (t, bad) => { $("bOut").textContent = t; $("bOut").classList.toggle("bad", !!bad); };
    const redraw = () => {
      $("bSteps").innerHTML = stepper();
      const k = window.Keys && Keys.key;
      $("bId").textContent = k ? k.id : "なし"; $("bFig").innerHTML = fingerprint(k ? k.id : null);
      for (const b of ["bSave", "bSkip"]) $(b).disabled = !k;
      $("bPlay").disabled = !k || reached < 4;
    };
    const entered = (k, msg) => { Keys.use(k); reached = Math.max(reached, 3); played = null; $("bCandy").innerHTML = ""; $("bPlayOut").textContent = ""; say(msg); redraw(); };
    const guard = fn => async () => { try { await fn(); } catch (e) { say(String(e.message || e), true); } };
    if (Keys.key) reached = Math.max(reached, 3);
    redraw();
    $("bRestore").onclick = guard(async () => {
      const k = await Sigma2.keyFromMnemonic($("bMn").value, $("bPass").value); $("bMn").value = ""; $("bPass").value = "";
      $("bWords").hidden = true; entered(k, "単語から鍵を作りました（入力欄は消去済み）。練習モードで入場中です。");
    });
    $("bNew").onclick = guard(async () => {
      const m = await Sigma2.newMnemonic(12); const k = await Sigma2.keyFromMnemonic(m);
      $("bWordsText").textContent = m; $("bWords").hidden = false; entered(k, "新しい 12 語で鍵を作りました。単語を控えてから先へ進んでください。");
    });
    $("bLoad").onclick = guard(async () => { const k = await Sigma2.load(); if (!k) throw new Error("この端末に保存された鍵はありません"); entered(k, "この端末の鍵で入場しました。"); });
    $("bSave").onclick = guard(async () => { await Sigma2.save(Keys.key); reached = Math.max(reached, 4); $("bWords").hidden = true; say("この端末に保存しました。"); redraw(); });
    $("bSkip").onclick = () => { reached = Math.max(reached, 4); $("bWords").hidden = true; say("保存せずに進みます（次回も単語が必要です）。"); redraw(); };
    $("bPlay").onclick = guard(async () => {
      const k = Keys.key, s = await Sigma2.signScore(window.__lastScore, k), id = await Sigma2.verifyScore(s, [k.id]);
      const rows = await synthetic(k.id);
      played = { score: s, rows }; reached = Math.max(reached, 5);
      $("bPlayOut").textContent = `署名 OK · 検証 OK（鍵 ${id}）· ${(s.notes || []).length} 音 · 練習（席なし）`;
      $("bCandy").innerHTML = candyTable(rows); say("試奏できました。本番はチケットから。"); redraw();
    });
  }

  window.Candy = { PLACEHOLDER, VERSION, CANDY_MODE, classify, hint, synthetic, UserKey, mountHeader,
    bip: { page, mount, get reached() { return reached; }, get played() { return played; } } };
})();
