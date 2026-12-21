# desktop/sonnet — the browser

Static pages, no build step. Open `index.html`.

- `sigma2.js` makes and checks Ed25519 signatures (same results as `ppc_sdk/sigma2.py`).
- `candy.js` handles BIP-only entry and the Candy Flash lane (synthetic while the key is a placeholder).
- `quiz.js` + `quiz.data.js` run the car-navigation quiz; answers match the Python bank.
- `map.js` draws the car-navigation map.
- `searchbay.js` places the search devices on that map page: Mapbox and PurpleAir URL builders (preview only, no requests), the four notation pairs, and two reserved empty bays (shopping, sports and travel).
- `mapsearch.js` is the map's search device: a 12-place gazetteer (approximate coordinates), a query parser ("東京駅から愛知県上空"), great-circle routes, a flat Web Mercator view and a spin-orbit view whose radius is a PM2.5 mass concentration. The concentration is a seeded SYNTHETIC curve, not a measurement.
- `netsearch.js` is the net-search layer (`sonnet://search/`; text typed in the address bar that is not a URL goes there). It routes to the map search or an offline index of the browser's own pages; the shopping and sports-travel bays are reserved, and the MENTE search device is ON (`mentesearch.js`) and the ChartUI search device is ON (`chartui.js`). It makes no network request.
- `mentesearch.js` is the MENTE search device: it wraps a map answer with an 8-cell MENTE vector (one coefficient per cell, permille integers) and the same `mv1:` fingerprint that `cure_oracle/qpu_lego/layout.py` makes for the layout "search-device" (a test checks both). Modes: `retest` (search again from scratch, compare, optionally with a fingerprint you were given) and `main` (API, not connected).
- `chartui.js` is the ChartUI search device: a two-word query ("ペンギン 骨格") runs a JavaScript port of the Python silhouette pipeline (19 skeleton and 3 epidermis points, a coarse FIKU hint; a test checks identical points) and a trajectory retest with a MENTE fingerprint (layout "penguin-orbit"). The segmenter `toy-local` is synthetic; `sam3` is a slot for a real segmentation API and is NOT connected.
- `paperframe.js` is the white-paper frame (`sonnet://paper/`): look -> symbols -> frame -> signed, with two scientists (FIKU A and B), a dual MENTE search over FIKU shapes and rare metals, up to 8 knowledge lines, and a frame signed with two distinct σ2 keys (verified in Python in a test).
- `newsbay.js` is the news bay (`sonnet://news/`): feeds the player chooses, fetched only on a button press (at most once per 15 minutes per feed) or pasted by hand; headline and link only; travel records and music first. No default feeds.
- `remixpad.js` is the remix pad (`sonnet://remix/`) and its park guard: controls work only when the car is confirmed parked (fresh speed exactly 0, gear P or parking brake on, held 3 s, and a person confirms); unknown counts as moving. 8 cells, one coefficient each, with an `mv1:` fingerprint. No audio yet, and no real vehicle connection (a demo input panel stands in).
- `remixaudio.js` makes the sound for the remix pad: an original track generated per bar from (seed, bar, the 8 coefficients) with WebAudio oscillators; the notes are deterministic. Play starts on a button press; volume is capped at 0.3.
- `albums.js` lists 26 remix albums by genre (`Sonnet-browser_<Genre>_remix`) with pad presets and tempos, and an offline search over them and over generic hairstyle names. No artwork is stored: the thumbnail is a picture you pick or place in `desktop/sonnet/local/` (git-ignored).
- `logo_sonnet_browser.svg` is the "Sonnet Browser" text logo that the remix page draws over the lettering area of the album thumbnail.
- `*.data.js` files are generated from `ppc_sdk`; regenerate them with the CLI instead of editing by hand.
