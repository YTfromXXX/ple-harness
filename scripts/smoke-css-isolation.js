// Browser check of the two root layouts. Start `yarn build && yarn start` (port 3000) and the ChartUI local endpoint (python python_vm_api/local_graphql_server.py), then: NODE_PATH=$(npm root -g) node scripts/smoke-css-isolation.js
// Expected: site {tailwind:true,bootstrap:false}, monitor {tailwind:false,bootstrap:true}, siteAgain.bootstrap false, img.ok true, animated true.
const { chromium } = require("playwright");
const rules = (p) => p.evaluate(() => { let t = ""; for (const s of document.styleSheets) { try { for (const r of s.cssRules) t += r.cssText + "\n"; } catch (e) {} } return t; });
(async () => {
  const b = await chromium.launch(); const p = await b.newPage({ viewport: { width: 960, height: 640 } });
  const out = {};
  await p.goto("http://127.0.0.1:3000/", { waitUntil: "networkidle" });
  let css = await rules(p); out.site = { tailwind: css.includes("--tw-"), bootstrap: css.includes(".btn-primary") || css.includes("--bs-") };
  await p.click('a[href="/monitor"]').catch(() => {});
  await p.goto("http://127.0.0.1:3000/monitor", { waitUntil: "networkidle" });
  css = await rules(p); out.monitor = { tailwind: css.includes("--tw-"), bootstrap: css.includes(".btn-primary") && css.includes("--bs-") };
  await p.check("#luna6"); await p.waitForTimeout(2500);
  const txt = await p.innerText("body"); out.monitorShowsDoors = /AVAILABLE|ZZZ|NO_ENTRY|NO ENTRY/.test(txt);
  const btn = await p.evaluate(() => { const e = document.querySelector("button"); return e ? getComputedStyle(e).borderRadius + "|" + getComputedStyle(e).backgroundColor : null; }); out.firstButtonStyle = btn;
  await p.goto("http://127.0.0.1:3000/monitor/dock", { waitUntil: "networkidle" });
  out.img = await p.evaluate(() => { const i = document.querySelector("img"); return { ok: i.complete && i.naturalWidth > 0, w: i.naturalWidth }; });
  const a = await p.screenshot({ clip: { x: 0, y: 40, width: 960, height: 600 } }); await p.waitForTimeout(1100); const c = await p.screenshot({ clip: { x: 0, y: 40, width: 960, height: 600 } });
  out.animated = Buffer.compare(a, c) !== 0;
  await p.goto("http://127.0.0.1:3000/", { waitUntil: "networkidle" }); css = await rules(p); out.siteAgain = { bootstrap: css.includes(".btn-primary") || css.includes("--bs-") };
  console.log(JSON.stringify(out)); await b.close();
})();
