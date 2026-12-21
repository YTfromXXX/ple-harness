/* Net search layer for the Sonnet browser (sonnet://search): one box that routes a query to the first layer able to answer, from the lowest layer upward.
   Layers: the ChartUI search device (two words, "<object> <part>"), map search (local gazetteer, mapsearch.js), Sonnet pages (offline index of this browser's own pages), reserved shopping and sports-travel bays (not connected),
   the MENTE search device (on: it wraps map answers with a MENTE vector and fingerprint) and a reserved news bay (classical and ballet music; no feed is connected). Nothing here leaves the page: no network request is made. */
"use strict";
const NetSearch = (() => {
  const LAYERS = [
    { id: "map", name: "地図の検索装置", status: "on" },
    { id: "pages", name: "Sonnet ページ検索", status: "on" },
    { id: "shopping", name: "ショッピング枠", status: "reserved" },
    { id: "sports_travel", name: "スポーツ・旅行枠", status: "reserved" },
    { id: "news_feeds", name: "ニュース（旅行の記録・音楽。自分のフィード）", status: "on" },
    { id: "mente", name: "MENTE 検索装置", status: "on" },
    { id: "chartui", name: "ChartUI 検索装置", status: "on" },
  ];
  const norm = (s) => String(s).normalize("NFKC").toLowerCase();

  /** Text typed in the address bar that is not a URL goes to search. */
  function looksLikeSearch(t) {
    t = String(t || "").trim();
    if (!t || /^[a-z][a-z0-9+.-]*:/i.test(t)) return false;
    return /\s/.test(t) || /[^\x00-\x7f]/.test(t) || !t.includes(".");
  }

  function pageHits(q, pages) {
    const words = norm(q).split(/\s+/).filter(Boolean);
    return pages.map(([url, name, id]) => {
      const hay = norm(`${name} ${id} ${url}`);
      const score = words.reduce((s, w) => s + (hay.includes(w) ? 1 : 0), 0);
      return { url, name, id, score };
    }).filter(h => h.score === words.length && words.length).sort((a, b) => a.name.localeCompare(b.name));
  }

  /** Returns {layer, result} for the first layer that answers; layers that are reserved or off never answer. */
  function route(q, pages = [], mapSearch = globalThis.MapSearch, chartui = globalThis.ChartUI) {
    if (typeof q !== "string" || !q.trim() || q.length > 200) return { layer: null, error: "query must be 1..200 characters" };
    if (chartui && LAYERS.find(l => l.id === "chartui").status === "on") {                      // "<object> <part>", for example 「ペンギン 骨格」
      try { return { layer: "chartui", result: chartui.search(q) }; } catch { /* not a ChartUI query */ }
    }
    if (mapSearch) {
      try { const r = mapSearch.search(q); if (r.kind === "route" || (r.kind === "place" && r.places.length)) return { layer: "map", result: r }; } catch { /* not a map query */ }
    }
    const hits = pageHits(q, pages);
    if (hits.length) return { layer: "pages", result: hits };
    return { layer: null, result: [] };
  }
  /** MENTE layer: wraps a map answer with its vector and fingerprint; other answers pass through unchanged. */
  async function withMente(r, mente = globalThis.MenteSearch) {
    if (!mente || r.layer !== "map") return r;
    return Object.assign({}, r, { mente: await mente.annotate(r.result) });
  }
  const layerStatus = () => LAYERS.map(l => Object.assign({}, l));
  return { LAYERS, looksLikeSearch, pageHits, route, withMente, layerStatus };
})();
if (typeof module !== "undefined") module.exports = NetSearch;
globalThis.NetSearch = NetSearch;
