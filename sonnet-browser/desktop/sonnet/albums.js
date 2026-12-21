/* Remix albums of the Sonnet browser: one album per genre, named "Sonnet-browser_<Genre>_remix", each with a starting preset for the remix pad (8 cells, permille) and a tempo.
   The presets are only starting points chosen by hand, not finished compositions (those come later); the tempo cell can only reach 70-150 BPM, so genres slower or faster than that are left out.
   Also a small offline search over the albums, plus one placeholder slot for hair and wig search. There is no wig or shopping service behind it: the shopping bay is reserved and
   not connected, and "AI wig" has no provider. No artwork or third-party name is stored here: the album thumbnail is a picture the player supplies (see the remix page). */
"use strict";
const Albums = (() => {
  const tempoCoeff = (bpm) => { if (!Number.isInteger(bpm) || bpm < 70 || bpm > 150) throw new Error("tempo must be 70..150 BPM"); return Math.ceil((bpm - 70) * 1000 / 80); };
  // [id, 日本語, English, bpm, density, register, swing, ornament, dynamics, tension, timbre]
  const ROWS = [
    ["idm", "IDM", "IDM", 100, 750, 600, 150, 800, 600, 700, 600], ["edm", "EDM", "EDM", 128, 800, 650, 0, 100, 850, 200, 800],
    ["post-classical", "ポスト・クラシカル", "Post-Classical", 72, 400, 450, 0, 300, 350, 350, 150], ["minimal-techno", "ミニマル・テクノ", "Minimal Techno", 126, 450, 350, 100, 0, 600, 500, 550],
    ["psytrance", "サイケデリック・トランス", "Psychedelic Trance", 145, 900, 500, 0, 200, 800, 800, 850], ["ballet", "バレエ音楽", "Ballet Music", 96, 500, 550, 0, 600, 500, 400, 250],
    ["rnb", "R&B", "R&B", 80, 450, 400, 600, 350, 550, 300, 350], ["house", "ハウス", "House", 124, 650, 500, 100, 150, 700, 250, 600],
    ["techno", "テクノ", "Techno", 130, 700, 400, 0, 50, 750, 600, 700], ["trance", "トランス", "Trance", 138, 800, 600, 0, 250, 750, 400, 750],
    ["dubstep", "ダブステップ", "Dubstep", 140, 600, 250, 350, 100, 850, 700, 900], ["trip-hop", "トリップ・ホップ", "Trip-Hop", 85, 400, 350, 650, 250, 500, 500, 400],
    ["lofi", "ローファイ・ヒップホップ", "Lo-fi Hip Hop", 78, 450, 450, 700, 200, 300, 250, 250], ["hip-hop", "ヒップホップ", "Hip Hop", 90, 500, 300, 600, 150, 750, 350, 500],
    ["neo-soul", "ネオ・ソウル", "Neo-Soul", 82, 450, 450, 650, 400, 450, 300, 300], ["synthwave", "シンセウェイヴ", "Synthwave", 110, 600, 550, 0, 100, 650, 300, 800],
    ["city-pop", "シティ・ポップ", "City Pop", 108, 600, 600, 250, 300, 600, 200, 450], ["bossa-nova", "ボサノヴァ", "Bossa Nova", 120, 450, 500, 450, 300, 400, 300, 150],
    ["cool-jazz", "クール・ジャズ", "Cool Jazz", 100, 500, 550, 600, 450, 400, 500, 250], ["glitch", "グリッチ", "Glitch", 110, 700, 650, 200, 900, 600, 800, 700],
    ["minimalism", "ミニマル・ミュージック", "Minimalism", 120, 600, 500, 0, 0, 500, 100, 350], ["cinematic", "シネマティック", "Cinematic", 80, 350, 450, 0, 300, 550, 600, 300],
    ["chamber", "室内楽", "Chamber", 90, 450, 550, 0, 500, 450, 350, 100], ["disco", "ディスコ", "Disco", 118, 700, 550, 250, 200, 700, 150, 550],
    ["breakbeat", "ブレイクビーツ", "Breakbeat", 135, 750, 400, 450, 250, 750, 450, 650], ["future-bass", "フューチャー・ベース", "Future Bass", 150, 700, 600, 200, 300, 800, 300, 850],
  ];
  const GENRES = ROWS.map(([id, ja, en, bpm, d, r, sw, o, dy, te, ti]) => ({ id, ja, en, bpm, album: `Sonnet-browser_${en.replace(/&/g, "n").replace(/[^A-Za-z0-9]+/g, "-").replace(/^-|-$/g, "")}_remix`, preset: [d, r, tempoCoeff(bpm), sw, o, dy, te, ti] }));
  const BY_ID = Object.fromEntries(GENRES.map(g => [g.id, g]));
  const norm = (s) => String(s).normalize("NFKC").toLowerCase();

  /** The slot where hair and wig search will go. For now it is only a placeholder: no hairstyle list, no provider, nothing connected. */
  const PLACEHOLDER = { id: "placeholder", ja: "placeholder", en: "placeholder", tags: ["placeholder", "hair", "wig", "髪型", "ウィッグ"], note: "Sonnet-browser の枠です。髪型・ウィッグの提供元はなく、ショッピング枠も予約済み・未接続です。" };

  function search(q) {
    if (typeof q !== "string" || !q.trim() || q.length > 80 || /[\u0000-\u001f\u007f]/.test(q)) throw new Error("search text: 1..80 printable characters");
    const w = norm(q).split(/\s+/).filter(Boolean);
    const albums = GENRES.filter(g => w.every(x => [g.id, g.ja, g.en, g.album].some(t => norm(t).includes(x))));
    const placeholder = w.every(x => [PLACEHOLDER.id, ...PLACEHOLDER.tags].some(t => norm(t).includes(x))) ? PLACEHOLDER : null;
    return { albums, placeholder };
  }
  /** The next album after `id`, in list order (wraps). A fixed rule, not a recommendation. */
  function next(id) { const i = GENRES.findIndex(g => g.id === id); if (i < 0) throw new Error("unknown genre"); return GENRES[(i + 1) % GENRES.length]; }
  return { GENRES, BY_ID, PLACEHOLDER, tempoCoeff, search, next };
})();
if (typeof module !== "undefined") module.exports = Albums;
globalThis.Albums = Albums;
