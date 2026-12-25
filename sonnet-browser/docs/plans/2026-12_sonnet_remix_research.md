# Sonnet browser: purpose, and research on a remix device for the parked car (2026-12-21)

## Purpose, as you described it
- The browser exists for learning geometry: notes and symbols drawn with a pen go onto a score.
- As a car navigation: driving into a town shows street musicians and the music that is playing as generated scores on the screen; the car also gets automatically generated music tracks (genres to be found later).
- In the car: quick net browsing and optimized map research. Two FIKU (A and B) work with local APIs and with the many APIs the browser calls.
- Next: for someone who is parked and browsing or map-researching, a composition device to remix the music that is playing, by intuition.

## What already exists in the repository
- `cure_oracle/sonnet_remix.py`: a remix layer. Five eras (baroque, classical, beethoven, romantic, inner_world) times three styles (orchestral, electronic, ambient) pick an instrument palette; tempo, melody clarity and layer intensity come from a three-number state (focus, calm, energy).
- `cure_oracle/midi_export.py`, `sonnet_score.py`: score and MIDI.
- The browser draws a staff from the visit order (dwell time = note value, revisit = repeat sign, home = da capo, login = coda); `ocarina.js`: wheel speed sets tempo, rain sets note value.
- This session: `silhouette.py` and `chartui.js` (shapes to points), `paperframe.js` (two signers), per-cell MENTE vectors with `mv1:` fingerprints.

## Safety rule (proposed, decide it first)
The remix controls stay **locked unless the car is confirmed parked**. "Unknown" counts as moving. The input is the car's speed signal (the ocarina module already takes wheel speed); the lock is applied in the page, not left to the person. While moving, the music only plays and the score only shows; no pad, no pen. This is a design rule, not something I have tested in a real car.

## Idea to test first: one coefficient per cell
A remix pad of 8 cells, each cell one musical dimension, each with **one MENTE coefficient** (the same rule as the rest of the project):
`density, register, tempo, swing, ornament, dynamics, harmonic tension, timbre`.
A remix is then a pure function of (the track's seed, the 8 coefficients). Consequences worth testing:
1. Reproducible: the same track and pad give the same remix, so a remix can be shared as 8 numbers or as its `mv1:` fingerprint, and a friend can check that they got the same one.
2. Intuitive: moving one cell changes one dimension; the pad is an 8-slider or 2-D touch layout while parked.
3. Gradual: the pad starts at neutral (all 0.5) and returns there on reset.
Open question: does a person find 8 cells understandable, or do 3 to 4 cells with presets work better? A small user test while parked decides this, not me.

## Pen and geometry
Drawn shapes could become symbols on the staff: for example FIKU shapes (line, circle, cross, triangle, spiral, knot, mountain) as phrase shapes. Not designed yet; the 22-point silhouette code gives a way to read a drawn outline.

## Originality and licensing
Generate only original tracks and scores. Street musicians on the map are generated figures, not recognised real people or recordings. Remixing here means changing our own generated track, not third-party music. A genre list comes later; each genre needs its own checks for originality.

## API etiquette (many APIs)
"Keep calling" must not mean hammering: one minimum interval per API (the news bay uses 15 minutes per feed), caching, back-off after errors, a timeout, and each player's own keys. A single hub in the browser that records the last call time per API would keep all of this in one place; not built.

## Decisions I need
1. The safety rule above: accept it, or change it?
2. Pad: 8 cells as listed, or fewer?
3. First genres to try (a short list is enough).

## Decision (2026-12-21): safety rule accepted, with one tightening
Accepted: remix controls and the pen work **only when the car is confirmed parked**; unknown counts as moving.
Tightened while building it: speed 0 alone does not unlock, because a stop at a red light is not parking. Unlocking needs all of: a fresh speed signal (at most 5 s old) that is exactly 0; the car says it is parked (gear P or the parking brake on); both held for 3 s; and a person's confirmation. Any violation (speed above 0, a stale, missing or odd signal, gear leaving P with the brake off) locks at once and clears the confirmation.
Built: `desktop/sonnet/remixpad.js` (`ParkGuard`, `Pad` with 8 cells, one coefficient each, neutral 0.5, an `mv1:` fingerprint that equals `mente_commit` for layout `remix-pad`) and the page `sonnet://remix/`. Tests: `tests/backend/test_remixpad.py`.
Not built: no real vehicle connection (the page has an input panel that stands in for the signal), no audio, no pen, no choice of genres. It has not been tried in a car. Gear P or the parking brake is read from whatever the vehicle exposes; if a car exposes neither, the pad stays locked, which is the safe side.

## Sound (2026-12-21)
Built: `desktop/sonnet/remixaudio.js`. An original track is generated per bar from (seed, bar number, the pad's 8 coefficients); nothing is sampled. The notes are a pure function on integers (a small integer random generator, no trig), so every machine gets the same notes; WebAudio oscillators make the sound. Cells: density (only adds notes as it grows), register (base note), tempo (70 to 150 BPM), swing (delay of the off-beat 16ths), ornament (grace notes), dynamics (velocity), tension (scale from pentatonic to diminished), timbre (wave from sine to square, and a filter).
The page `sonnet://remix/` has Play and Stop buttons (a press starts the sound; browsers require one), a seed, and a volume capped at 0.3. The pad is read at each bar, so a remix takes effect at the next bar. The music is not locked by the park guard; changing it is.
Checked: in the browser, an offline render is real sound (rms and peak in range, no NaN, not clipping), the same input gives the same samples to 1e-6 (the browser's float rounding differs in the ninth decimal), a different pad gives a different sound; the live player starts, plays, stops and stops again when the page is left.
Not checked: how it sounds to a person (I cannot listen; the demo WAV is for you to judge), a real car, speakers, or Bluetooth latency. Not built: genres, the staff display of the playing music, pen input, street musicians. Whether the Play button should work while the car is moving is open: today Stop is always available and Play is too; in the car, music would start with the navigation.

## Albums by genre, thumbnail and the lettering search (2026-12-21)
Built: `desktop/sonnet/albums.js` and an "アルバム" block on `sonnet://remix/`.
- **26 genres**, each an album named `Sonnet-browser_<Genre>_remix` (for example `Sonnet-browser_EDM_remix`, `_IDM_`, `_Post-Classical_`, `_Minimal-Techno_`, `_Psychedelic-Trance_`, `_Ballet-Music_`, `_RnB_`, and house, techno, trance, dubstep, trip-hop, lo-fi hip hop, hip hop, neo-soul, synthwave, city pop, bossa nova, cool jazz, glitch, minimalism, cinematic, chamber, disco, breakbeat, future bass). The tempo cell only reaches 70 to 150 BPM, so slower or faster genres (very slow ambient, drum and bass) are left out.
- Each album is only a **starting point**: a preset of the 8 pad cells and a tempo, chosen by hand. It is not a composition; the detailed work comes later. Choosing one replaces the pad (the same park guard applies), and the new pad's `mv1:` fingerprint is shown.
- **Thumbnail**: the picture you supplied is not in the repository. The page shows a picture you pick (file chooser, kept in memory and sent nowhere, images up to 5 MB) or, if present, `desktop/sonnet/local/album_thumb.jpg` or `.png` (the `local/` folder is ignored by git). The lettering area of that picture is a transparent button (fractions x .565, y .637, w .37, h .151 of the picture; change `THUMB_HOT` in `index.html` for another picture) with the label "サムネイルの文字：検索を開く".
- **Search form** opens from that button, before or during playback, and only when the car is confirmed parked (the same rule as the pad; the form closes if the car starts moving, and while locked the button only shows why). It searches the albums (and offers "next album" in list order) and a small generic list of hairstyle names (evening updo 夜会巻き, chignon, braids, bob, ponytail, half-up, waves, straight). There is **no wig or shopping service** behind it: "AI wig" has no provider and the shopping bay is reserved and not connected, so the form says so.
- Third-party names: the lettering in your picture is a brand name; I did not put the name or the picture in any public file (a test scans the repository for it). The picture is yours to use; I make no claim of affiliation with the brand it names.
- Not built: the actual genre compositions, a wig provider, real recommendation of the next song (it is list order only), a saved thumbnail across page reloads (the picker choice lasts until the page is reloaded; the `local/` file is picked up automatically).

### Update (2026-12-21, later): search policy, placeholder word, logo
- **Search while moving**: decided "for now": the search form opens while the car is moving (`POLICY.searchWhileMoving = true` in `index.html`; set it to `false` to go back to parked-only). Everything that changes the pad, including choosing a genre or "next album", is still behind the park guard. A touch form while driving is a distraction risk; a voice or passenger path would be safer, and nothing here has been tested in a car.
- **Search word**: the hairstyle names (including the evening updo) are removed. The search box shows `placeholder`, and searching `placeholder`, `hair`, `wig`, `髪型` or `ウィッグ` shows one placeholder slot: no hairstyle list, no provider, shopping bay reserved and not connected.
- **Logo**: the lettering area of your picture is covered by a patch (white, sized to the old lettering plus 10 px, with no dark pixel of the picture inside it) carrying the text "Sonnet Browser" in two lines, in red. It is drawn on top of the picture by the page; the picture itself is not changed or stored. A checkbox turns it off. `desktop/sonnet/logo_sonnet_browser.svg` is the same logo as a file. The same area is the search button.
- FIKU-A and FIKU-B candidates: `docs/plans/2026-12_fiku_ab_candidates.md`.

### Update (2026-12-21, night): black wordmark and the DJ-set cover
- The "Sonnet Browser" lettering is now **black** and drawn letter by letter from music-notation shapes (stems with flags, note heads, slurs, a bass-clef B, five-line staves, ties) in a slanted broad-nib style; no font is used (`desktop/sonnet/logo.js`; file `logo_sonnet_browser.svg`).
- **DJ-set cover** `dj_set_cover.svg`: a black record on cream, the wordmark and "GENESIS MESH ℵ₀℘φ" on the white label, five staff lines, and a ring of bars taken from 16 bars of the generated remix track (seed 2026, neutral pad). Both files are made by `node desktop/sonnet/tools/make_logo_files.js`; a test checks that the files match the generator.
- On the remix page the cover is the default thumbnail. If you pick your own picture (or place one in `desktop/sonnet/local/`), the black wordmark is drawn over its lettering area instead.
- The glyphs ℵ₀ ℘ φ depend on the viewer's fonts; the cover names several math-capable fonts, and a viewer without any of them will show a fallback.

### Update (2026-12-21, late): FIKU values and the face-off page
`desktop/sonnet/fiku.js`, `gems.js`, page `sonnet://duel/`, tests `tests/backend/test_fiku.py`. Luna (A) plays `Post-Classical` and sits at sigma cell **L_3_2**; Lenia Fairy (B) plays `Psychedelic Trance` and sits at **G_6_4**. A cell is derived from the album's pad (x from density, y from dynamics), so changing the album moves it. The gauge compares "sound momentum" (mean of density, dynamics and tempo cells) and says nothing about which album is better. More than six fairies: the six gem colours continue, each round lighter.
Fix found on the way: the `gridnode/1` validator accepted rows 0..4 only; the chart has six rows (0..5, as in the example cell `G_0_5` of the notes). It now accepts 0..5.
