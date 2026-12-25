/* The "Sonnet Browser" wordmark: black, drawn letter by letter with music-notation shapes (stems with flags, note heads, slurs, a bass-clef B, five-line staves, ties),
   in a slanted broad-nib style (each stroke is drawn twice, offset a little to the right, so upright strokes are heavier than flat ones).
   One source for the remix page (inline) and for the files made by tools/make_logo_files.js (logo_sonnet_browser.svg and dj_set_cover.svg). Original drawing; no font is used. */
"use strict";
const Logo = (() => {
  const W = 250, H = 140;
  // glyph paths; each group is translated to its place. Baselines: line 1 at y=60, line 2 at y=116.
  const L1 = [
    [2, 'M27 -33 C15 -46 -2 -38 4 -25 C10 -14 29 -17 27 -5 C25 6 8 7 -1 -3', '<circle cx="29" cy="-34" r="2.4" fill="COLOR" stroke="none"/>'],      // S, ending in a note head
    [36, '<ellipse cx="11" cy="-12" rx="11" ry="7.5" transform="rotate(-24 11 -12)"/>', ''],                                                            // o: an open note head
    [62, 'M3 2 V-26 M3 -17 C7 -30 25 -30 25 -14 V2', ''], [92, 'M3 2 V-26 M3 -17 C7 -30 25 -30 25 -14 V2', ''],                                       // n, n: stems with slurs
    [122, 'M3 -12 H25 C25 -28 3 -28 3 -12 C3 4 21 5 26 -4', ''],                                                                                      // e
    [152, 'M11 -40 V-4 C11 3 17 4 24 -1 M2 -25 H23', '<circle cx="26" cy="-1" r="2.2" fill="COLOR" stroke="none"/>'],                                  // t
  ];
  const L2 = [
    [34, 'M3 -40 V2 M3 -40 C28 -43 28 -22 3 -22 M3 -22 C34 -25 34 3 3 1', '<circle cx="36" cy="-34" r="1.8" fill="COLOR" stroke="none"/><circle cx="36" cy="-26" r="1.8" fill="COLOR" stroke="none"/>'],   // B: bass-clef bowls and dots
    [76, 'M4 2 V-28 C6 -26 14 -34 22 -22', '<ellipse cx="2" cy="1" rx="5" ry="3.4" fill="COLOR" stroke="none" transform="rotate(-24 2 1)"/>'],          // r: an eighth note
    [102, '<ellipse cx="11" cy="-12" rx="11" ry="7.5" transform="rotate(-24 11 -12)"/>', ''],
    [128, 'M2 -28 C6 8 14 8 18 -14 C22 8 30 8 34 -28', ''],                                                                                            // w: two slurs
    [168, 'M20 -24 C10 -32 1 -22 11 -16 C21 -10 22 3 9 1 C4 0 1 -3 0 -5', ''],                                                                        // s
    [192, 'M3 -12 H25 C25 -28 3 -28 3 -12 C3 4 21 5 26 -4', ''],
    [222, 'M4 2 V-28 C6 -26 14 -34 22 -22', '<ellipse cx="2" cy="1" rx="5" ry="3.4" fill="COLOR" stroke="none" transform="rotate(-24 2 1)"/>'],
  ];
  function glyph([x, d, extra], base, color) {
    const body = d.startsWith("<") ? d : `<path d="${d}"/>`;
    return `<g transform="translate(${x} ${base})">${body}${extra.replace(/COLOR/g, color)}</g>`;
  }
  function pass(color) {
    return L1.map(g => glyph(g, 60, color)).join("") + L2.map(g => glyph(g, 116, color)).join("");
  }
  /** options: color (default black), staff (five thin lines behind each line), width in px (height follows), label. */
  function svg({ color = "#000", staff = true, width = 750, label = "Sonnet Browser", background = null } = {}) {
    const lines = (b, x0, x1) => [0, 7, 14, 21, 28].map(k => `M${x0} ${b - k}H${x1}`).join("");
    const stf = staff ? `<g stroke-width=".5" opacity=".45"><path d="${lines(60, 0, 184)}"/><path d="${lines(116, 34, 248)}"/></g>` : "";
    const ties = `<path d="M10 66 C70 71 120 71 172 66" stroke-width="1.4"/><path d="M40 131 C100 137 170 137 244 129" stroke-width="1.4"/>`;
    return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${W} ${H}" width="${width}" height="${Math.round(width * H / W)}" role="img" aria-label="${label}">` +
      `<title>${label}</title>${background ? `<rect width="${W}" height="${H}" fill="${background}"/>` : ""}` +
      `<g fill="none" stroke="${color}" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round">${stf}<g transform="skewX(-9) translate(14 0)">${pass(color)}<g transform="translate(1.25 0.3)">${pass(color)}</g></g>${ties}</g></svg>`;
  }
  return { W, H, svg };
})();
if (typeof module !== "undefined") module.exports = Logo;
globalThis.Logo = Logo;
