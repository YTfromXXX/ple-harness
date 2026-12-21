/* Search bays for the Sonnet browser map (sonnet://carnav/map): where each search device sits, and what each one may ask of which service.
   Builds request URLs for a map provider (Mapbox) and an air-quality provider (PurpleAir) and keeps two reserved, empty bays (shopping, sports and travel).
   Nothing here makes a network request: it only builds and checks URLs. The player's own key is passed in by the caller at the moment of use, kept in memory only,
   and shown redacted. Endpoint shapes are written from memory of the providers' public docs and were NOT checked against them in this environment. */
"use strict";
const SearchBay = (() => {
  const LL = (lng, lat) => {
    if (!Number.isFinite(lng) || !Number.isFinite(lat) || Math.abs(lng) > 180 || Math.abs(lat) > 90) throw new Error("lng must be -180..180 and lat -90..90");
    return [lng, lat];
  };
  const text = (q, max = 256) => {
    if (typeof q !== "string" || !q.trim() || q.length > max || /[\u0000-\u001f\u007f]/.test(q)) throw new Error("text must be 1.." + max + " printable characters");
    return q.trim();
  };
  const mapboxToken = (t) => { if (!/^pk\.[A-Za-z0-9._-]{20,}$/.test(t || "")) throw new Error("Mapbox needs a public token (pk.), never sk."); return t; };

  /** "(A):(B)" and name("A"):("B") pairs as the notes write them. The split is at the LAST "):(" so inner parentheses are kept. */
  function pair(s) {
    if (typeof s !== "string") throw new Error("notation must be a string");
    const t = s.trim(), m = /^([A-Za-z_.]*)\(/.exec(t);
    const i = t.lastIndexOf("):(");
    if (!m || i < 0 || !t.endsWith(")")) throw new Error("not a (A):(B) pair");
    return { kind: m[1] || null, left: t.slice(m[0].length, i), right: t.slice(i + 3, -1) };
  }

  const PROVIDERS = {
    mapbox: {
      host: "api.mapbox.com", key: "query access_token (public pk. token)",
      geocode(q, token, { limit = 5, language = "ja" } = {}) {
        const u = new URL("https://api.mapbox.com/search/geocode/v6/forward");
        u.searchParams.set("q", text(q)); u.searchParams.set("limit", String(Math.min(10, Math.max(1, limit | 0)))); u.searchParams.set("language", language);
        u.searchParams.set("access_token", mapboxToken(token)); return { url: u.toString(), headers: {} };
      },
      route(from, to, token) {
        const [a, b] = [LL(...from), LL(...to)];
        const u = new URL(`https://api.mapbox.com/directions/v5/mapbox/driving/${a.join(",")};${b.join(",")}`);
        u.searchParams.set("geometries", "geojson"); u.searchParams.set("overview", "full"); u.searchParams.set("access_token", mapboxToken(token));
        return { url: u.toString(), headers: {} };
      },
    },
    purpleair: {
      host: "api.purpleair.com", key: "header X-API-KEY (the player's own read key)",
      sensors(nw, se, fields = ["pm2.5_60minute", "humidity", "temperature", "latitude", "longitude"]) {
        const [w, n] = LL(...nw), [e, s] = LL(...se);
        if (!(n > s && e > w)) throw new Error("bounding box needs north-west above and left of south-east");
        if (!Array.isArray(fields) || !fields.length || fields.length > 12 || !fields.every(f => /^[a-z0-9_.]{1,40}$/.test(f))) throw new Error("fields: 1..12 names of lowercase letters, digits, _ or .");
        const u = new URL("https://api.purpleair.com/v1/sensors");
        u.searchParams.set("fields", fields.join(",")); u.searchParams.set("location_type", "0");
        u.searchParams.set("nwlng", String(w)); u.searchParams.set("nwlat", String(n)); u.searchParams.set("selng", String(e)); u.searchParams.set("selat", String(s));
        return { url: u.toString(), headers: { "X-API-KEY": "<the player's key, added only when sending>" } };
      },
    },
  };

  /** Slots the future shopping, sports-and-travel and news APIs will take. `news_music` is for a LICENSED news provider (option C in docs/plans/2026-12_news_bay_provider.md); the player-chosen feeds of option A live in newsbay.js. A provider can be registered only with a full declaration. */
  const RESERVED = { shopping: null, sports_travel: null, news_music: null };
  function register(slot, decl) {
    if (!(slot in RESERVED)) throw new Error("unknown slot");
    if (RESERVED[slot]) throw new Error("slot already taken");
    const ok = decl && typeof decl.name === "string" && /^[a-z0-9.-]+\.[a-z]{2,}$/.test(decl.host || "") && ["header", "query", "none"].includes(decl.keyIn) && typeof decl.build === "function";
    if (!ok) throw new Error("a provider needs name, host (a domain), keyIn (header|query|none) and build()");
    RESERVED[slot] = Object.freeze({ name: decl.name, host: decl.host, keyIn: decl.keyIn, build: decl.build });
    return slot;
  }
  const slots = () => Object.entries(RESERVED).map(([k, v]) => ({ slot: k, status: v ? "taken" : "reserved", provider: v ? v.name : null }));

  /** Show a request without its secret. */
  const redact = (url) => url.replace(/(access_token=)[^&]*/g, "$1pk.••••");
  const hostOk = (url, host) => { try { const u = new URL(url); return u.protocol === "https:" && u.hostname === host; } catch { return false; } };

  /** The four notations as the notes write them, each kept verbatim with its parsed pair and the game loop it belongs to. */
  const NOTATIONS = [
    { id: "chartui-search", loop: "ChartUI search engine", notation: '(IF:MENTE(MetaのSAM 3（Segment Anything Model 3）)):("placeholder")', segmenter: "placeholder" },
    { id: "mente-device", loop: "MENTE search device", notation: "(.ChartUI):(retest or main(API))" },
    { id: "sonnet-browser", loop: "Sonnet browser", notation: "(API-A to URL B):(API-B to URL A)" },
    { id: "greeting-io", loop: "Sonnet and Chair ring-D, front or back end input/output", notation: 'string("ありがとうございます"):("おはようございます")' },
  ].map(n => Object.assign({ pair: pair(n.notation) }, n));

  /** "API-A to URL B" and "API-B to URL A": the two cross-wired routes, as {from, to}. */
  function crossWire(p) {
    const route = (s) => { const m = /^API-([AB]) to URL ([AB])$/.exec(s.trim()); if (!m) throw new Error("not an 'API-X to URL Y' route"); return { from: "API-" + m[1], to: "URL " + m[2] }; };
    const [r1, r2] = [route(p.left), route(p.right)];
    if (r1.from === r2.from || r1.to === r2.to) throw new Error("the two routes must use different APIs and different URLs");
    return [r1, r2];
  }

  return { pair, PROVIDERS, register, slots, redact, hostOk, NOTATIONS, crossWire, RESERVED };
})();
if (typeof module !== "undefined") module.exports = SearchBay;
globalThis.SearchBay = SearchBay;
