/* Writes logo_sonnet_browser.svg and dj_set_cover.svg next to the pages. Run: node desktop/sonnet/tools/make_logo_files.js
   The cover is original art: a black record with grooves, a white label that carries the wordmark and the title, five staff lines, and a ring of bars taken from 16 bars of the generated
   remix track (seed 2026, neutral pad): each bar is split in four and a bar is as tall as the notes sounding in it. Deterministic: the same inputs always give the same file. */
"use strict";
const fs = require("fs"), path = require("path");
const Logo = require("../logo.js"), A = require("../remixaudio.js");
const dir = path.join(__dirname, "..");

function bars() {
  const neutral = [500, 500, 500, 500, 500, 500, 500, 500], out = [];
  for (let b = 0; b < 16; b++) {
    const ev = A.compose(2026, b, neutral);
    for (let q = 0; q < 4; q++) {
      const lo = q * 4 * A.STEP, hi = lo + 4 * A.STEP;
      out.push(ev.filter(e => e.t >= lo && e.t < hi).reduce((s, e) => s + e.vel * (e.kind === "bass" ? 1.5 : 1), 0));
    }
  }
  const mx = Math.max(...out); return out.map(v => v / mx);
}
function cover() {
  const cx = 500, cy = 492, R = 338, label = 160, hs = bars(), n = hs.length;
  let g = "";
  for (let r = label + 18; r < R - 6; r += 9) g += `<circle cx="${cx}" cy="${cy}" r="${r}" fill="none" stroke="#2b2b2b" stroke-width="1.2"/>`;
  let radial = "";
  hs.forEach((h, i) => {
    const a = -Math.PI / 2 + (i + 0.5) * 2 * Math.PI / n, r0 = R + 14, r1 = r0 + 12 + h * 68;
    radial += `<line x1="${(cx + r0 * Math.cos(a)).toFixed(1)}" y1="${(cy + r0 * Math.sin(a)).toFixed(1)}" x2="${(cx + r1 * Math.cos(a)).toFixed(1)}" y2="${(cy + r1 * Math.sin(a)).toFixed(1)}" stroke="#000" stroke-width="7" stroke-linecap="round"/>`;
  });
  const staff = [0, 1, 2, 3, 4].map(k => `<line x1="0" y1="${454 + k * 19}" x2="1000" y2="${454 + k * 19}" stroke="#000" stroke-width="1" opacity=".22"/>`).join("");
  const inner = Logo.svg({ width: 300, staff: false, label: "" }).replace(/^<svg[^>]*>/, "").replace(/<title>.*?<\/title>/, "").replace(/<\/svg>$/, "");
  const k = 232 / Logo.W;   // the wordmark drawn about 230 wide inside the label
  return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1000 1000" width="1000" height="1000" role="img" aria-label="Sonnet Browser DJ set cover">
<title>Sonnet Browser DJ set</title><rect width="1000" height="1000" fill="#f2eee4"/>${staff}
<g>${radial}</g><circle cx="${cx}" cy="${cy}" r="${R}" fill="#0b0b0b"/>${g}
<path d="M${cx - R * 0.62} ${cy - R * 0.62} A ${R * 0.88} ${R * 0.88} 0 0 1 ${cx + R * 0.2} ${cy - R * 0.84}" fill="none" stroke="#fff" stroke-width="3" opacity=".12" stroke-linecap="round"/>
<circle cx="${cx}" cy="${cy}" r="${label}" fill="#fbfaf6"/>
<g transform="translate(${cx - 116} ${cy - 84}) scale(${k})">${inner}</g>
<text x="${cx}" y="${cy + 88}" text-anchor="middle" font-family="'Cambria Math','STIX Two Math','DejaVu Sans','Noto Sans Math',serif" font-size="17" letter-spacing="3.2" fill="#000">GENESIS MESH ℵ₀℘φ</text>
<text x="500" y="975" text-anchor="middle" font-family="'Helvetica Neue',Arial,sans-serif" font-size="20" letter-spacing="10" fill="#000">DJ SET · REMIX ALBUMS</text>
</svg>
`;
}
if (require.main === module) {
  fs.writeFileSync(path.join(dir, "logo_sonnet_browser.svg"), Logo.svg({ background: "#fff" }) + "\n");
  fs.writeFileSync(path.join(dir, "dj_set_cover.svg"), cover());
  console.log("wrote logo_sonnet_browser.svg and dj_set_cover.svg");
}
module.exports = { cover, bars };
