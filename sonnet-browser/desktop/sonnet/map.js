/* Car-nav map for the Sonnet browser (sonnet://carnav/map).
   Default: a schematic map of our own sandbox city, drawn in SVG in the palette of the
   user's Mapbox street style (orange roads on pale ground, grey borders, spaced labels).
   Optional: the real Mapbox style, loaded only after the user enters a public token
   (pk.…) and a style URL. Nothing is fetched before that.
   The weekly maintenance score (410) is drawn as a ring road through its five stops. */
"use strict";
const MapView = (() => {
  const VB = { w: 1000, h: 640 };
  const MAPBOX_VER = "3.4.0";
  const DEFAULT_VIEW = { lat: 35.565, lng: -84.247, zoom: 5.78 };
  // our own sandbox: four districts and fictional places (x, y in map units)
  const DISTRICTS = [["東", "HIGASHI", 760, 210], ["南", "MINAMI", 560, 520], ["西", "NISHI", 210, 400], ["北", "KITA", 330, 130]];
  const PLACES = {
    keys: ["鍵屋", 640, 150], station: ["駅前", 820, 300], library: ["図書館", 640, 400], workshop: ["工房", 450, 470],
    clock: ["時計台", 420, 260], light: ["灯台", 900, 560], port: ["港町", 760, 520], hill: ["丘の上", 160, 170],
    mill: ["風車", 120, 520], lake: ["湖畔", 300, 580], market: ["市場", 540, 250], theatre: ["劇場", 260, 360],
    forest: ["北の森", 470, 70], shop: ["楽器店", 900, 120],
  };
  const ROADS = [["hill", "forest"], ["forest", "keys"], ["keys", "shop"], ["shop", "station"], ["hill", "theatre"], ["theatre", "clock"],
    ["clock", "market"], ["market", "keys"], ["market", "station"], ["clock", "workshop"], ["workshop", "library"], ["library", "station"],
    ["library", "port"], ["port", "light"], ["station", "light"], ["theatre", "mill"], ["mill", "lake"], ["lake", "workshop"],
    ["workshop", "port"], ["forest", "clock"], ["hill", "mill"]];
  // the 410 maintenance score: weekly ring backup → keyid → verify → device → log, Coda → rotate
  const MAINT = [["backup", "keys", "q"], ["keyid", "station", "q"], ["verify", "library", "d"], ["device", "workshop", "d"], ["log", "clock", "d"]];
  const CODA = ["rotate", "light", "o"];
  const DRIVE = ["hill", "theatre", "clock", "market", "station", "library", "port", "light"];
  let view = { x: 0, y: 0, w: VB.w, h: VB.h }, layers = { labels: true, roads: true, borders: true, maint: true, drive: true, car: true };
  let gl = null;

  function jitter(a, b, k) {           // deterministic bend for a road between two places
    const s = Math.sin((a[1] * 12.9898 + b[2] * 78.233 + k) * 43758.5453);
    return (s - Math.floor(s) - 0.5) * 70;
  }
  function road(a, b, k = 1) {
    const [, x1, y1] = PLACES[a], [, x2, y2] = PLACES[b];
    const mx = (x1 + x2) / 2, my = (y1 + y2) / 2, dx = x2 - x1, dy = y2 - y1, L = Math.hypot(dx, dy) || 1;
    const j = jitter(PLACES[a], PLACES[b], k);
    return `M${x1} ${y1} Q${(mx - dy / L * j).toFixed(1)} ${(my + dx / L * j).toFixed(1)} ${x2} ${y2}`;
  }
  const path = (ids) => ids.slice(1).map((id, i) => road(ids[i], id).replace(/^M[^Q]*/, i ? "" : `M${PLACES[ids[0]][1]} ${PLACES[ids[0]][2]} `)).join(" ");
  const ocarina = (s = 1) => `<g transform="scale(${s})"><path d="M-22 2 C-16 -10 10 -12 22 -2 C25 2 14 8 0 8 C-12 8 -24 6 -22 2Z" fill="var(--paper)" stroke="var(--ink)" stroke-width="2"/>
    <path d="M4 -9 l-2 -7 h9 l-2 7" fill="var(--paper)" stroke="var(--ink)" stroke-width="1.6"/>
    ${[[-14, 0], [-8, -3], [-1, -4], [10, -4], [15, -1]].map(([x, y]) => `<circle cx="${x}" cy="${y}" r="1.7" fill="var(--ink)"/>`).join("")}</g>`;

  function svg() {
    const P = PLACES;
    let b = `<rect x="-2000" y="-2000" width="5000" height="5000" fill="var(--map)"/>`;
    if (layers.borders) b += `<g fill="none" stroke="var(--border)" stroke-width="1.4">
        <path d="M0 330 C180 310 330 350 500 320 S820 300 1000 340"/><path d="M500 0 C480 160 520 260 500 320 S470 520 520 640"/></g>`;
    if (layers.roads) b += `<g fill="none" stroke="var(--road)" stroke-width="2.4" stroke-linecap="round">${ROADS.map(([a, c]) => `<path d="${road(a, c)}"/>`).join("")}</g>`;
    if (layers.maint) {
      const ring = MAINT.map(m => m[1]);
      b += `<path d="${path([...ring, ring[0]])}" fill="none" stroke="var(--ink)" stroke-width="5" stroke-dasharray="2 9" stroke-linecap="round"/>`;
      b += `<path d="${road(MAINT[1][1], CODA[1])}" fill="none" stroke="var(--ink)" stroke-width="2" stroke-dasharray="10 6"/>`;
      [...MAINT, CODA].forEach(([leg, id, v], i) => {
        const [, x, y] = P[id], w = leg.length * 10.4 + 44, ox = x + 14 + w > VB.w - 8 ? x - 14 - w : x + 14;
        b += `<g transform="translate(${ox} ${y - 34})"><rect x="-2" width="${w}" height="27" y="-17" fill="var(--paper)" stroke="var(--ink)"/>
          <text x="5" y="3" font-size="17" class="mono" fill="var(--ink)">${i < 5 ? i + 1 : "𝄌"} ${leg} ${{ q: "♩", d: "𝅗𝅥", o: "𝅝" }[v]}</text></g>`;
      });
    }
    if (layers.drive) b += `<path id="driveRoute" d="${path(DRIVE)}" fill="none" stroke="var(--accent)" stroke-width="3.2" opacity=".85"/>`;
    for (const [, name, x, y] of Object.entries(P).map(([k, v]) => [k, ...v])) {
      b += `<circle cx="${x}" cy="${y}" r="4.6" fill="var(--ink)"/>`;
      if (layers.labels) b += `<text x="${x + 6}" y="${y - 7}" font-size="21" fill="var(--ink)" paint-order="stroke" stroke="var(--map)" stroke-width="5">${name}</text>`;
    }
    if (layers.labels) for (const [k, en, x, y] of DISTRICTS)
      b += `<text x="${x}" y="${y}" font-size="24" font-weight="700" letter-spacing="7" text-anchor="middle" fill="var(--ink)" opacity=".85">${k} ${en}</text>`;
    if (layers.car && layers.drive) b += `<g>${ocarina(1.7)}<animateMotion dur="${(28 * (1 - (window.CARNAV_RATE || 0))).toFixed(1)}s" repeatCount="indefinite" rotate="auto"><mpath href="#driveRoute"/></animateMotion></g>`;
    else if (layers.car) b += `<g transform="translate(${P.hill[1]} ${P.hill[2]})">${ocarina(1.7)}</g>`;
    return `<svg id="mapSvg" viewBox="${view.x} ${view.y} ${view.w} ${view.h}" role="img" aria-label="サンドボックス都市の地図">${b}</svg>`;
  }

  const LAYER_NAMES = [["labels", "地名ラベル", "place-labels"], ["roads", "道路", "road-network"], ["borders", "区境", "admin"],
    ["maint", "保守ルート 410", "maintenance-ring"], ["drive", "走行ルート", "drive-route"], ["car", "オカリナ車", "car-icon"]];

  function page() {
    const steps = (window.SONNET_STATUS_ART && window.SONNET_STATUS_ART.steps) || {};
    return `<h1>カーナビ地図</h1>
      <p class="lede">自前のサンドボックス都市を、ストリート系スタイルの配色で描いた地図です。点線の環状路が毎週の保守スコア（410）、青い線が走行ルート、動くオカリナが車です。</p>
      ${searchPanel()}
      <div class="mapwrap">
        <div class="maplayers"><div class="mlhead"><b>レイヤー</b><span class="mono">${LAYER_NAMES.length}/${LAYER_NAMES.length}</span></div>
          ${LAYER_NAMES.map(([k, n, id]) => `<label class="mlrow"><input type="checkbox" data-layer="${k}" ${layers[k] ? "checked" : ""}> <span>${n}</span> <span class="mono id">${id}</span></label>`).join("")}
        </div>
        <div class="mapbox" id="mapBox">
          <div id="mapCanvas">${svg()}</div>
          <div class="mapctl" role="group" aria-label="地図の操作">
            <button type="button" class="mbtn" data-z="in" aria-label="拡大">＋</button>
            <button type="button" class="mbtn" data-z="out" aria-label="縮小">−</button>
            <button type="button" class="mbtn" data-z="reset" aria-label="北を上に戻す">▲</button>
          </div>
          <div class="mapstat mono"><span id="mapZoom"></span><span id="mapXY">—</span></div>
        </div>
      </div>
      <h2 style="margin-top:14px">保守ルート（410 の楽譜・毎週 ‖: :‖、年に一度 Coda）</h2>
      <ol class="note mlsteps">${MAINT.concat([CODA]).map(([leg, id]) => `<li><b class="mono">${leg}</b> ${PLACES[id][0]} — ${steps[leg] || ""}</li>`).join("")}</ol>
      <details class="panel" style="margin-top:14px"><summary><b>Mapbox のスタイルで表示</b>（任意）</summary>
        <p class="note">Mapbox の公開トークン（pk.）とスタイル URL を入れたときだけ、Mapbox GL JS ${MAPBOX_VER} を読み込みます。トークンはこのページのメモリにだけ置き、保存も送信もしません（Mapbox への地図要求を除く）。Mapbox のパスワードは入力しないでください。</p>
        <div class="row"><input id="mbToken" class="mono" type="password" autocomplete="off" placeholder="pk.…" style="flex:1 1 200px;padding:5px;border:1px solid var(--ink);background:var(--paper)">
          <input id="mbStyle" class="mono" placeholder="mapbox://styles/<ユーザー名>/<スタイルID>" style="flex:2 1 260px;padding:5px;border:1px solid var(--ink);background:var(--paper)">
          <button class="btn solid" type="button" id="mbGo">表示</button></div>
        <p class="mono note" id="mbOut"></p></details>
      ${bayPanel()}`;
  }

  function searchPanel() {
    if (!window.MapSearch) return "";
    return `<form id="msForm" class="row" autocomplete="off" style="margin:10px 0"><input id="msQ" class="mono" placeholder="例: 東京駅から愛知県上空" aria-label="地図の検索" style="flex:1 1 280px;padding:6px;border:1px solid var(--ink);background:var(--paper)">
      <button class="btn solid" type="submit">検索</button></form><div id="msOut" aria-live="polite"></div>`;
  }
  let spinTimer = null;
  function runSearch(q) {
    const out = document.getElementById("msOut"); if (!out) return;
    if (spinTimer) { clearInterval(spinTimer); spinTimer = null; }
    let r; try { r = window.MapSearch.search(q); } catch (e) { out.innerHTML = `<p class="mono note">NG  ${esc(e.message)}</p>`; return; }
    if (r.kind === "place") {
      out.innerHTML = r.places.length ? `<ul class="note">${r.places.map(p => `<li><b>${esc(p.name)}</b> <span class="mono">${p.lat.toFixed(4)}, ${p.lng.toFixed(4)}</span>（約 ±1 km）</li>`).join("")}</ul><p class="mono note" id="msMente"></p>` : `<p class="mono note">見つかりません（登録は ${window.MapSearch.PLACES.length} か所）</p>`;
      if (r.places.length && window.MenteSearch) window.MenteSearch.annotate(r).then(a => { const m = document.getElementById("msMente"); if (m) m.textContent = `MENTE 検索装置 · ${a.layout} · ${a.fingerprint}`; }).catch(() => {});
      return;
    }
    if (r.kind === "unresolved") { out.innerHTML = `<p class="mono note">${r.same ? "出発地と目的地が同じです" : "見つかりません: " + esc(r.missing.join(", "))}</p>`; return; }
    const d = r.route, f = (v, n = 1) => v.toFixed(n);
    out.innerHTML = `<p class="note"><b>${esc(r.from.name)}</b> → <b>${esc(r.to.name)}</b>${d.overhead ? "（上空 " + d.maxAltM + " m まで弧を描く）" : ""}：
        大圏距離 <b class="mono">${f(d.km)} km</b>、初期方位 <b class="mono">${f(d.bearing)}°</b>、平面（直線）との最大差 <b class="mono">${f(d.gapKm, 2)} km</b></p>
      <div class="row" style="gap:12px;align-items:flex-start">
        <figure style="flex:1 1 320px;margin:0"><figcaption class="note"><b>平面</b>（Mapbox 風・メルカトル）　実線＝大圏の曲線、破線＝平面の直線</figcaption>${window.MapSearch.planSvg(d)}</figure>
        <figure style="flex:1 1 320px;margin:0"><figcaption class="note"><b>スピン軌道</b>（PurpleAir 風）　半径＝PM2.5 質量濃度、色＝濃さ</figcaption>${window.MapSearch.spinSvg(d)}</figure></div>
      <p class="note mono">PM2.5（合成値）: 最小 ${f(d.concMin)} / 平均 ${f(d.concMean)} / 最大 ${f(d.concMax)} µg/m³　断面 1 km² の管の中の質量 ≈ <b>${f(d.massKg, 0)} kg</b>（1 km³ の枠は濃度 µg/m³ がそのまま kg）</p>
      <p class="mono note" id="msMente"></p>
      <p class="note">※ 濃度は検索語から作った<b>合成の曲線で測定値ではありません</b>。地名の座標は約 1 km の精度の近似です。実測の PurpleAir 値には自分のキーと取得処理が必要で、まだ作っていません。</p>`;
    if (window.MenteSearch) window.MenteSearch.annotate(r).then(a => { const m = document.getElementById("msMente"); if (m) m.textContent = `MENTE 検索装置 · ${a.layout} · ${a.fingerprint}`; }).catch(e => { const m = document.getElementById("msMente"); if (m) m.textContent = "MENTE: " + e.message; });
    const dots = document.getElementById("spinDots"), line = document.getElementById("spinLine"); let ph = 0;
    spinTimer = setInterval(() => {
      if (!document.getElementById("spinDots")) { clearInterval(spinTimer); spinTimer = null; return; }
      ph += 0.18; const pts = window.MapSearch.orbitPoints(d, ph);
      line.setAttribute("points", pts.map(q => `${q.x.toFixed(1)},${q.y.toFixed(1)}`).join(" "));
      dots.innerHTML = pts.map(q => `<circle cx="${q.x.toFixed(1)}" cy="${q.y.toFixed(1)}" r="${(2.2 + 1.6 * (q.z + 1) / 2).toFixed(1)}" fill="${window.MapSearch.color(q.c)}" opacity="${(0.45 + 0.55 * (q.z + 1) / 2).toFixed(2)}"/>`).join("");
    }, 80);
  }
  function bindSearch() {
    const f = document.getElementById("msForm"); if (!f) return;
    f.onsubmit = (e) => { e.preventDefault(); runSearch(document.getElementById("msQ").value); };
    if (window.__mapQuery) { document.getElementById("msQ").value = window.__mapQuery; runSearch(window.__mapQuery); window.__mapQuery = null; }
  }

  const esc = (t) => String(t).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  function bayPanel() {
    const SB = window.SearchBay; if (!SB) return "";
    const field = 'class="mono" style="padding:5px;border:1px solid var(--ink);background:var(--paper)"';
    return `<details class="panel" style="margin-top:14px" id="bayPanel"><summary><b>検索装置の配置</b>（Mapbox・PurpleAir・空き枠）</summary>
      <p class="note">ここでは URL を作って確認するだけで、通信はしません。キーは自分のものを、送るその瞬間にだけメモリで使う設計です（保存・送信なし、表示は伏せ字）。</p>
      <ul class="note" id="bayList">${SB.NOTATIONS.map(n => `<li><b>${esc(n.loop)}</b> <span class="mono">${esc(n.notation)}</span></li>`).join("")}</ul>
      <div class="row"><input id="sbQuery" ${field} placeholder="地名・住所（Mapbox の検索）" style="flex:2 1 200px">
        <input id="sbToken" ${field} type="password" autocomplete="off" placeholder="pk.…" style="flex:1 1 160px">
        <button class="btn solid" type="button" id="sbGeo">Mapbox の URL</button></div>
      <div class="row" style="margin-top:6px"><input id="sbNW" ${field} value="139.5,35.8" aria-label="北西 経度,緯度" style="flex:1 1 120px">
        <input id="sbSE" ${field} value="139.9,35.5" aria-label="南東 経度,緯度" style="flex:1 1 120px">
        <button class="btn solid" type="button" id="sbAir">PurpleAir の URL</button></div>
      <p class="mono note" id="sbOut" style="word-break:break-all"></p>
      <p class="note"><b>空き枠</b>：${SB.slots().map(x => `<span class="mono">${esc(x.slot)}（${x.status === "reserved" ? "予約済み・未接続" : esc(x.provider)}）</span>`).join(" ／ ")}</p></details>`;
  }
  function bindBays() {
    const SB = window.SearchBay, out = document.getElementById("sbOut"); if (!SB || !out) return;
    const num2 = (id) => document.getElementById(id).value.split(",").map(v => Number(v.trim()));
    const show = (f) => { try { const r = f(); out.textContent = "GET " + SB.redact(r.url) + (Object.keys(r.headers).length ? "   " + Object.keys(r.headers).join(", ") + ": （キーは送信時に付ける）" : ""); } catch (e) { out.textContent = "NG  " + e.message; } };
    document.getElementById("sbGeo").onclick = () => show(() => SB.PROVIDERS.mapbox.geocode(document.getElementById("sbQuery").value, document.getElementById("sbToken").value.trim()));
    document.getElementById("sbAir").onclick = () => show(() => SB.PROVIDERS.purpleair.sensors(num2("sbNW"), num2("sbSE")));
  }

  function redraw() { const c = document.getElementById("mapCanvas"); if (c) { c.innerHTML = svg(); bindPointer(); } status(); }
  function status() {
    const z = document.getElementById("mapZoom"); if (z) z.textContent = (VB.w / view.w).toFixed(2) + "×";
  }
  function zoom(f, cx = view.x + view.w / 2, cy = view.y + view.h / 2) {
    const w = Math.min(VB.w * 1.5, Math.max(VB.w / 6, view.w * f)), h = w * VB.h / VB.w;
    view = { x: cx - (cx - view.x) * w / view.w, y: cy - (cy - view.y) * h / view.h, w, h };
    redraw();
  }
  function bindPointer() {
    const s = document.getElementById("mapSvg"); if (!s) return;
    let drag = null;
    const toMap = (e) => { const r = s.getBoundingClientRect(); return [view.x + (e.clientX - r.left) / r.width * view.w, view.y + (e.clientY - r.top) / r.height * view.h]; };
    s.onpointermove = (e) => {
      const [x, y] = toMap(e); document.getElementById("mapXY").textContent = `${x.toFixed(0)}, ${y.toFixed(0)}`;
      if (drag) { const r = s.getBoundingClientRect(); view.x = drag.x - (e.clientX - drag.cx) / r.width * view.w; view.y = drag.y - (e.clientY - drag.cy) / r.height * view.h; s.setAttribute("viewBox", `${view.x} ${view.y} ${view.w} ${view.h}`); }
    };
    s.onpointerdown = (e) => { drag = { cx: e.clientX, cy: e.clientY, x: view.x, y: view.y }; s.setPointerCapture(e.pointerId); };
    s.onpointerup = () => { drag = null; };
    s.onwheel = (e) => { e.preventDefault(); const [x, y] = toMap(e); zoom(e.deltaY > 0 ? 1.15 : 1 / 1.15, x, y); };
  }

  function loadMapbox(token, style) {
    const out = document.getElementById("mbOut");
    if (!/^pk\.[A-Za-z0-9._-]{20,}$/.test(token)) { out.textContent = "NG  公開トークン（pk. で始まるもの）を入れてください。sk. は使いません。"; return; }
    if (!/^mapbox:\/\/styles\/[A-Za-z0-9_-]+\/[A-Za-z0-9]+$/.test(style)) { out.textContent = "NG  スタイル URL は mapbox://styles/<ユーザー名>/<スタイルID> の形です。"; return; }
    const ready = () => {
      try {
        window.mapboxgl.accessToken = token;
        const box = document.getElementById("mapCanvas"); box.innerHTML = ""; box.style.height = "460px";
        if (gl) gl.remove();
        gl = new window.mapboxgl.Map({ container: box, style, center: [DEFAULT_VIEW.lng, DEFAULT_VIEW.lat], zoom: DEFAULT_VIEW.zoom });
        const el = document.createElement("div"); el.innerHTML = `<svg width="56" height="36" viewBox="-28 -18 56 36">${ocarina(1)}</svg>`;
        new window.mapboxgl.Marker({ element: el }).setLngLat([DEFAULT_VIEW.lng, DEFAULT_VIEW.lat]).addTo(gl);
        gl.on("move", () => { const c = gl.getCenter(); document.getElementById("mapZoom").textContent = gl.getZoom().toFixed(2);
          document.getElementById("mapXY").textContent = `${c.lat.toFixed(3)}, ${c.lng.toFixed(3)}`; });
        gl.on("error", (e) => { out.textContent = "NG  " + ((e && e.error && e.error.message) || "Mapbox の読み込みに失敗しました"); });
        out.textContent = "Mapbox のスタイルを読み込み中…";
      } catch (e) { out.textContent = "NG  " + e.message; }
    };
    if (window.mapboxgl) return ready();
    const css = document.createElement("link"); css.rel = "stylesheet"; css.href = `https://unpkg.com/mapbox-gl@${MAPBOX_VER}/dist/mapbox-gl.css`;
    const js = document.createElement("script"); js.src = `https://unpkg.com/mapbox-gl@${MAPBOX_VER}/dist/mapbox-gl.js`;
    js.onload = ready; js.onerror = () => { out.textContent = "NG  Mapbox GL JS を読み込めませんでした（この環境ではネットワークが制限されている可能性があります）。"; };
    document.head.append(css, js);
  }

  function mount() {
    view = { x: 0, y: 0, w: VB.w, h: VB.h }; gl = null;
    bindPointer(); status();
    document.querySelectorAll("[data-layer]").forEach(c => c.onchange = () => { layers[c.dataset.layer] = c.checked; redraw(); });
    document.querySelectorAll(".mbtn").forEach(b => b.onclick = () => b.dataset.z === "reset" ? (view = { x: 0, y: 0, w: VB.w, h: VB.h }, redraw()) : zoom(b.dataset.z === "in" ? 1 / 1.4 : 1.4));
    bindBays(); bindSearch();
    document.getElementById("mbGo").onclick = () => loadMapbox(document.getElementById("mbToken").value.trim(), document.getElementById("mbStyle").value.trim());
  }
  return { page, mount, svg, PLACES, MAINT, CODA, get layers() { return layers; }, get view() { return view; } };
})();
globalThis.MapView = MapView;
