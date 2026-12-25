# Showing the monitor without CSS clashes: options and what was verified (2026-12-27)

The clash: the app's pages use Tailwind (its reset restyles every element) and the ChartUI layer's components are written for Bootstrap (class names such as `container`, `btn`, `form-check`).

| Option | Isolation | Cost | State |
|---|---|---|---|
| **A. Two root layouts** (Next route groups): `(site)` loads Tailwind, `(monitor)` loads Bootstrap | complete: each group is its own `<html>`; moving between them is a full page load | none at run time | **built and checked in a browser** (site: Tailwind only; monitor: Bootstrap only; no leak after going back) |
| **B. Moving picture (animated SVG)** of the 19 door states, made by ChartUI `tools/render_dock_svg.py` | complete: one self-contained file in an `<img>`, no script, no framework CSS, no network | 16 KB; shows state only, no clicks | **built**: loads and animates in the browser; reduced-motion setting shows the still picture; works the same inside a WebView, a head unit or a Unity UI texture |
| C. Unity WebGL monitor in an `<iframe>` | complete (own document) | a Unity project, a WebGL build (tens of MB), WebGL2 on the device, wasm/data MIME types (`_headers` in `sonnet-browser/deploy` already sets `application/wasm`) | **not built**: only the scene data JSON exists (`unity_webgl_coords.json`, wardrobe manifest). Not for car head units or weak phones; fine for desktop |
| D. Pre-rendered video (mp4/webm) | complete | heavy for what it shows; cannot show live states | not built; only worth it for a trailer |
| E. `<canvas>` drawn by our own script | complete | script + a CSP that allows it | not built; B covers the need without script |

Decision proposed: **A for the interactive pages, B for anything light or embedded (car-navigation shell, APK WebView, the `.com` landing page), C later and only as an optional rich view.** The same picture can feed C (as a texture) so nothing is thrown away.

Not verified: the look under Safari/iOS; SMIL support inside every in-car browser (if one lacks it, it shows the still picture, which is the state anyway); contrast and screen-reader behaviour beyond the `<title>`/`<desc>` in the SVG.
