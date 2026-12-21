/* Map search for the Sonnet browser car-nav: a small local gazetteer, a query parser ("東京駅から愛知県上空"), great-circle routes and the two views of them:
   a flat one (Web Mercator, like a street-map plane) and a spin-orbit one (a helix around the route whose radius is a PM2.5 mass concentration).
   Everything is computed here. No network. PLACE COORDINATES are approximate (about 1 km), typed from memory. The PM2.5 profile is SYNTHETIC (a seeded curve), not a measurement:
   real PurpleAir readings need the player's own key and the fetch step, which is not built. */
"use strict";
const MapSearch = (() => {
  const R = 6371.0088;                                   // mean Earth radius, km
  const rad = (d) => d * Math.PI / 180, deg = (r) => r * 180 / Math.PI;
  const norm = (s) => String(s).normalize("NFKC").toLowerCase().replace(/\s+/g, "");
  const PLACES = [  // [id, [names], lat, lng]
    ["tokyo", ["東京駅", "tokyo station", "tokyo"], 35.6812, 139.7671], ["shinjuku", ["新宿駅", "shinjuku station", "shinjuku"], 35.6896, 139.7006],
    ["yokohama", ["横浜駅", "yokohama station", "yokohama"], 35.4658, 139.6223], ["fuji", ["富士山", "mount fuji", "mt fuji", "fuji"], 35.3606, 138.7274],
    ["shizuoka", ["静岡駅", "shizuoka station", "shizuoka"], 34.9718, 138.3890], ["hamamatsu", ["浜松駅", "hamamatsu station", "hamamatsu"], 34.7036, 137.7347],
    ["toyohashi", ["豊橋駅", "toyohashi station", "toyohashi"], 34.7627, 137.3819], ["nagoya", ["名古屋駅", "nagoya station", "nagoya"], 35.1709, 136.8815],
    ["aichi", ["愛知県", "愛知", "aichi", "aichi prefecture", "愛知県庁"], 35.1802, 136.9066], ["centrair", ["中部国際空港", "セントレア", "centrair", "chubu centrair airport"], 34.8584, 136.8054],
    ["kyoto", ["京都駅", "kyoto station", "kyoto"], 34.9858, 135.7588], ["osaka", ["大阪駅", "osaka station", "osaka"], 34.7025, 135.4959],
  ];
  const ALT_DEFAULT_M = 10000;

  function find(name, limit = 5) {
    const q = norm(name); if (!q) return [];
    const hits = [];
    for (const [id, names, lat, lng] of PLACES) {
      let best = 0;
      for (const n of names.map(norm)) best = Math.max(best, n === q ? 3 : n.startsWith(q) ? 2 : n.includes(q) ? 1 : 0);
      if (best) hits.push({ id, name: names[0], lat, lng, score: best });
    }
    return hits.sort((a, b) => b.score - a.score || a.name.localeCompare(b.name)).slice(0, limit);
  }

  /** "東京駅から愛知県上空" / "tokyo to aichi" / "A → B": returns {from, to, overhead} or {place}. */
  function parse(raw) {
    if (typeof raw !== "string" || !raw.trim() || raw.length > 200 || /[\u0000-\u001f\u007f]/.test(raw)) throw new Error("query must be 1..200 printable characters");
    let s = raw.normalize("NFKC").trim();
    const overhead = /上空|overhead|\babove\b/i.test(s);
    s = s.replace(/の?様な検索$|のような検索$/, "").replace(/上空|overhead|\babove\b/gi, "").trim();
    const m = /^(.+?)\s*(?:から|\bto\b|->|→)\s*(.+)$/i.exec(s);
    return m ? { from: m[1].trim(), to: m[2].trim(), overhead } : { place: s, overhead };
  }

  function unit(lat, lng) { const p = rad(lat), l = rad(lng); return [Math.cos(p) * Math.cos(l), Math.cos(p) * Math.sin(l), Math.sin(p)]; }
  function dist(a, b) {   // haversine, km
    const dp = rad(b.lat - a.lat), dl = rad(b.lng - a.lng);
    const h = Math.sin(dp / 2) ** 2 + Math.cos(rad(a.lat)) * Math.cos(rad(b.lat)) * Math.sin(dl / 2) ** 2;
    return 2 * R * Math.asin(Math.min(1, Math.sqrt(h)));
  }
  function bearing(a, b) {
    const p1 = rad(a.lat), p2 = rad(b.lat), dl = rad(b.lng - a.lng);
    return (deg(Math.atan2(Math.sin(dl) * Math.cos(p2), Math.cos(p1) * Math.sin(p2) - Math.sin(p1) * Math.cos(p2) * Math.cos(dl))) + 360) % 360;
  }
  function greatCircle(a, b, n = 64) {
    const u = unit(a.lat, a.lng), v = unit(b.lat, b.lng);
    const d = Math.acos(Math.max(-1, Math.min(1, u[0] * v[0] + u[1] * v[1] + u[2] * v[2])));
    if (d < 1e-9) return Array.from({ length: n + 1 }, () => ({ lat: a.lat, lng: a.lng }));
    return Array.from({ length: n + 1 }, (_, i) => {
      const t = i / n, f = Math.sin((1 - t) * d) / Math.sin(d), g = Math.sin(t * d) / Math.sin(d);
      const x = f * u[0] + g * v[0], y = f * u[1] + g * v[1], z = f * u[2] + g * v[2];
      return { lat: deg(Math.atan2(z, Math.hypot(x, y))), lng: deg(Math.atan2(y, x)) };
    });
  }
  const merc = (p) => [rad(p.lng), Math.log(Math.tan(Math.PI / 4 + rad(Math.max(-85, Math.min(85, p.lat))) / 2))];
  const unmerc = ([x, y]) => ({ lat: deg(2 * Math.atan(Math.exp(y)) - Math.PI / 2), lng: deg(x) });

  /** FNV-1a seeded phases so the same query always gives the same synthetic curve. */
  function seed(str) { let h = 2166136261; for (const c of str) { h ^= c.codePointAt(0); h = Math.imul(h, 16777619) >>> 0; } return h / 4294967296; }
  function pm25(t, s) {   // µg/m³, SYNTHETIC: a smooth seeded curve between 3 and 45
    const v = 14 + 9 * Math.sin(2 * Math.PI * (2 * t + s)) + 6 * Math.sin(2 * Math.PI * (5 * t + 3 * s)) + 5 * Math.exp(-((t - (0.3 + 0.4 * s)) ** 2) / 0.01);
    return Math.max(3, Math.min(45, v));
  }
  /** PM2.5 mass in a tube of 1 km² cross-section along the path. 1 km³ = 1e9 m³ and 1 µg/m³ x 1e9 m³ = 1e9 µg = 1 kg, so a cell's mass in kg equals its concentration in µg/m³. */
  const massKg = (conc, lengthKm) => { let s = 0; for (let i = 0; i < conc.length - 1; i++) s += (conc[i] + conc[i + 1]) / 2; return s * lengthKm / (conc.length - 1); };

  function route(from, to, { overhead = false, altM = ALT_DEFAULT_M, n = 64, label = "" } = {}) {
    if (![from, to].every(p => p && Number.isFinite(p.lat) && Number.isFinite(p.lng) && Math.abs(p.lat) <= 90 && Math.abs(p.lng) <= 180)) throw new Error("bad coordinates");
    if (!(Number.isInteger(n) && n >= 8 && n <= 256) || !(altM >= 0 && altM <= 20000)) throw new Error("n must be 8..256 and altitude 0..20000 m");
    const gc = greatCircle(from, to, n), km = dist(from, to), s = seed(label || `${from.lat},${from.lng}>${to.lat},${to.lng}`);
    const a = merc(from), b = merc(to);
    const planar = Array.from({ length: n + 1 }, (_, i) => unmerc([a[0] + (b[0] - a[0]) * i / n, a[1] + (b[1] - a[1]) * i / n]));
    const gap = Math.max(...gc.map((p, i) => dist(p, planar[i])));
    const alt = gc.map((_, i) => overhead ? altM * Math.sin(Math.PI * i / n) : 0);
    const conc = gc.map((_, i) => pm25(i / n, s));
    return { from, to, km, bearing: bearing(from, to), gc, planar, gapKm: gap, overhead, alt, maxAltM: overhead ? altM : 0, conc, massKg: massKg(conc, km),
             concMin: Math.min(...conc), concMax: Math.max(...conc), concMean: conc.reduce((x, y) => x + y, 0) / conc.length, synthetic: true };
  }

  function search(raw) {
    const q = parse(raw);
    if (q.place !== undefined) return { kind: "place", query: q, places: find(q.place) };
    const f = find(q.from, 1)[0], t = find(q.to, 1)[0];
    if (!f || !t) return { kind: "unresolved", query: q, missing: [!f && q.from, !t && q.to].filter(Boolean) };
    if (f.id === t.id) return { kind: "unresolved", query: q, missing: [], same: true };
    return { kind: "route", query: q, from: f, to: t, route: route(f, t, { overhead: q.overhead, label: raw.normalize("NFKC") }) };
  }

  // ---- drawing (strings) ----
  const color = (c) => { const k = Math.max(0, Math.min(1, (c - 3) / 42)); return `hsl(${Math.round(190 - 170 * k)} 70% ${Math.round(48 - 8 * k)}%)`; };
  function planSvg(r, W = 520, H = 300) {
    const pts = [...r.gc, ...r.planar].map(merc), pad = 40;
    const xs = pts.map(p => p[0]), ys = pts.map(p => p[1]);
    let [x0, x1, y0, y1] = [Math.min(...xs), Math.max(...xs), Math.min(...ys), Math.max(...ys)];
    const k = Math.min((W - 2 * pad) / Math.max(x1 - x0, 1e-6), (H - 2 * pad) / Math.max(y1 - y0, 1e-6));
    const X = (p) => (pad + (merc(p)[0] - x0) * k).toFixed(1), Y = (p) => (H - pad - (merc(p)[1] - y0) * k).toFixed(1);
    const line = (ps) => ps.map(p => `${X(p)},${Y(p)}`).join(" ");
    let grid = "";
    for (let lng = Math.ceil(deg(x0)); lng <= deg(x1); lng++) grid += `<line x1="${X({ lat: 0, lng })}" y1="0" x2="${X({ lat: 0, lng })}" y2="${H}" stroke="var(--line)" stroke-width=".6"/><text x="${X({ lat: 0, lng })}" y="${H - 4}" font-size="9" fill="var(--mute)">${lng}°E</text>`;
    for (let lat = Math.ceil(deg(unmerc([0, y0]).lat * Math.PI / 180)); lat <= unmerc([0, y1]).lat; lat++) grid += `<line x1="0" y1="${Y({ lat, lng: 0 })}" x2="${W}" y2="${Y({ lat, lng: 0 })}" stroke="var(--line)" stroke-width=".6"/><text x="2" y="${Number(Y({ lat, lng: 0 })) - 2}" font-size="9" fill="var(--mute)">${lat}°N</text>`;
    const sx = (p) => pad + (merc(p)[0] - x0) * k, sy = (p) => H - pad - (merc(p)[1] - y0) * k;      // unrounded, so the enlarged gap is not noise from rounding
    const devPx = r.gc.map((p, i) => Math.hypot(sx(p) - sx(r.planar[i]), sy(p) - sy(r.planar[i])));
    const exag = Math.min(400, 0.22 * (H - 2 * pad) / Math.max(Math.max(...devPx), 1e-6));          // the real gap is about a kilometre; the drawn one is enlarged so the bend can be seen
    const bent = r.gc.map((p, i) => `${(sx(r.planar[i]) + exag * (sx(p) - sx(r.planar[i]))).toFixed(1)},${(sy(r.planar[i]) + exag * (sy(p) - sy(r.planar[i]))).toFixed(1)}`).join(" ");
    const arc = r.overhead ? r.gc.map((p, i) => `${sx(p).toFixed(1)},${(sy(p) - 0.2 * (H - 2 * pad) * r.alt[i] / Math.max(r.maxAltM, 1)).toFixed(1)}`).join(" ") : "";
    return `<svg id="planSvg" viewBox="0 0 ${W} ${H}" role="img" aria-label="平面（メルカトル）">${grid}
      <polyline points="${line(r.planar)}" fill="none" stroke="var(--mute)" stroke-width="1.6" stroke-dasharray="5 4"/>
      <polyline points="${line(r.gc)}" fill="none" stroke="var(--accent)" stroke-width="1.2" opacity=".6"/>
      <polyline points="${bent}" fill="none" stroke="var(--accent)" stroke-width="2.4"/>
      ${arc ? `<polyline points="${arc}" fill="none" stroke="var(--ink)" stroke-width="1.6" stroke-dasharray="2 3"/>` : ""}
      <text x="8" y="14" font-size="10" fill="var(--mute)">青の実線＝大圏の曲線（差を ×${Math.round(exag)} に拡大）</text>${arc ? `<text x="8" y="27" font-size="10" fill="var(--mute)">点線＝上空 ${r.maxAltM} m の弧（高さは誇張）</text>` : ""}
      ${[r.from, r.to].map((p, i) => `<circle cx="${X(p)}" cy="${Y(p)}" r="4.5" fill="var(--ink)"/><text x="${Number(X(p)) + 7}" y="${Number(Y(p)) - 6}" font-size="12" fill="var(--ink)">${i ? "B" : "A"}</text>`).join("")}</svg>`;
  }
  function orbitPoints(r, phase, W = 520, H = 300) {
    const n = r.conc.length - 1, pitch = Math.max(r.km / 10, 1), pad = 24, rmax = (H - 2 * pad) / 2;
    return r.conc.map((c, i) => {
      const s = r.km * i / n, ph = 2 * Math.PI * (s / pitch) + phase, rr = rmax * c / 45;
      return { x: pad + (W - 2 * pad) * i / n, y: H / 2 + rr * Math.sin(ph), z: Math.cos(ph), c };
    });
  }
  function spinSvg(r, phase = 0, W = 520, H = 300) {
    const p = orbitPoints(r, phase, W, H);
    const dots = p.map(q => `<circle cx="${q.x.toFixed(1)}" cy="${q.y.toFixed(1)}" r="${(2.2 + 1.6 * (q.z + 1) / 2).toFixed(1)}" fill="${color(q.c)}" opacity="${(0.45 + 0.55 * (q.z + 1) / 2).toFixed(2)}"/>`).join("");
    return `<svg id="spinSvg" viewBox="0 0 ${W} ${H}" role="img" aria-label="スピン軌道（半径がPM2.5質量濃度）"><line x1="24" y1="${H / 2}" x2="${W - 24}" y2="${H / 2}" stroke="var(--line)" stroke-dasharray="3 5"/>
      <polyline id="spinLine" points="${p.map(q => `${q.x.toFixed(1)},${q.y.toFixed(1)}`).join(" ")}" fill="none" stroke="var(--mute)" stroke-width=".8" opacity=".6"/><g id="spinDots">${dots}</g></svg>`;
  }
  return { PLACES, find, parse, dist, bearing, greatCircle, merc, unmerc, pm25, massKg, route, search, planSvg, spinSvg, orbitPoints, color, R };
})();
if (typeof module !== "undefined") module.exports = MapSearch;
globalThis.MapSearch = MapSearch;
