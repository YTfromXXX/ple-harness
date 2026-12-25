"""Remix albums by genre, the thumbnail that the player supplies, and the lettering hotspot that opens a search (only when parked)."""

import json
import shutil
import struct
import subprocess
import zlib
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
D = REPO / "desktop" / "sonnet"
NODE = shutil.which("node")
pytestmark = pytest.mark.skipif(not NODE, reason="node not installed")

UNIT = r"""
const A = require(process.argv[2]), R = require(process.argv[3]); const o = {}; const t = (f) => { try { f(); return null; } catch (e) { return e.message; } };
o.n = A.GENRES.length; o.ids = new Set(A.GENRES.map(g => g.id)).size; o.albums = new Set(A.GENRES.map(g => g.album)).size;
o.names = ["idm", "edm", "post-classical", "minimal-techno", "psytrance", "ballet", "rnb"].map(i => A.BY_ID[i].album);
o.ranges = A.GENRES.every(g => g.preset.length === 8 && g.preset.every(v => Number.isInteger(v) && v >= 0 && v <= 1000));
o.bpm = A.GENRES.every(g => g.bpm >= 70 && g.bpm <= 150 && R.bpmOf(g.preset) === g.bpm);
o.coeff = [A.tempoCoeff(70), A.tempoCoeff(150), A.tempoCoeff(128), t(() => A.tempoCoeff(69)), t(() => A.tempoCoeff(151)), t(() => A.tempoCoeff(100.5))];
o.sound = A.GENRES.every(g => R.compose(1, 0, g.preset).length > 0);                          // every preset makes a valid bar
o.s1 = A.search("edm").albums.map(g => g.id); o.s2 = A.search("ミニマル").albums.map(g => g.id); o.s3 = A.search("placeholder"); o.s4 = [A.search("PlaceHolder").placeholder !== null, A.search("wig").placeholder !== null, A.search("ウィッグ").placeholder !== null, A.search("夜会巻き").placeholder, A.search("夜会巻き").albums.length];
o.s5 = A.search("EDM remix").albums.length; o.s6 = A.search("zzz"); o.s7 = A.search("ballet").placeholder; o.s8 = Object.keys(A.PLACEHOLDER).sort();
o.bad = [t(() => A.search("")), t(() => A.search("x".repeat(81))), t(() => A.search("a\nb")), t(() => A.search(5))];
o.next = [A.next("edm").id, A.next(A.GENRES[A.GENRES.length - 1].id).id, t(() => A.next("nope"))];
console.log(JSON.stringify(o));
"""


def _node(tmp_path, js, *args):
    f = tmp_path / "t.js"
    f.write_text(js, encoding="utf-8")
    return subprocess.run([NODE, str(f), *args], capture_output=True, text=True, timeout=120)


def test_genres_presets_and_offline_search(tmp_path):
    r = _node(tmp_path, UNIT, str(D / "albums.js"), str(D / "remixaudio.js"))
    assert r.returncode == 0, r.stderr[-700:]
    o = json.loads(r.stdout)
    assert o["n"] >= 24 and o["ids"] == o["albums"] == o["n"]
    assert o["names"] == ["Sonnet-browser_IDM_remix", "Sonnet-browser_EDM_remix", "Sonnet-browser_Post-Classical_remix", "Sonnet-browser_Minimal-Techno_remix",
                          "Sonnet-browser_Psychedelic-Trance_remix", "Sonnet-browser_Ballet-Music_remix", "Sonnet-browser_RnB_remix"]
    assert o["ranges"] and o["bpm"] and o["sound"] and o["coeff"][:3] == [0, 1000, 725] and all(o["coeff"][3:])
    assert o["s1"] == ["edm"] and o["s2"] == ["minimal-techno", "minimalism"] and o["s3"]["albums"] == [] and o["s3"]["placeholder"]["id"] == "placeholder"
    assert "未接続" in o["s3"]["placeholder"]["note"] and o["s4"] == [True, True, True, None, 0] and o["s5"] == 1 and o["s6"] == {"albums": [], "placeholder": None}      # the evening-updo word no longer matches anything
    assert o["s7"] is None and o["s8"] == ["en", "id", "ja", "note", "tags"] and all(o["bad"])
    assert o["next"][0] == "post-classical" and o["next"][1] == "idm" and o["next"][2]            # in list order, wrapping at the end


def _png(path, w=8, h=8):
    raw = b"".join(b"\x00" + bytes([200, 30, 30]) * w for _ in range(h))
    def chunk(t, d):
        return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)
    path.write_bytes(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))


PAGE_JS = r"""
const {chromium} = require('playwright');
(async () => {
  const b = await chromium.launch(); const errs = [], outside = [];
  const p = await b.newPage({viewport: {width: 1280, height: 1100}}); p.on('pageerror', e => errs.push(e.message));
  await p.route(/^https?:\/\//, r => { const u = r.request().url(); if (!/fonts\.(googleapis|gstatic)\.com/.test(u)) outside.push(u); r.abort(); });
  await p.goto('file://' + process.argv[2], {waitUntil: 'domcontentloaded'});
  const r = {}; const val = () => p.$$eval('#rxPad [data-cell]', c => c.map(x => Number(x.value)));
  await p.click('#pageList [data-go="sonnet://remix/"]'); await p.waitForSelector('#rxHot'); await p.waitForTimeout(300);
  r.genreButtons = await p.$$eval('#rxAlbums [data-genre]', b => b.length); r.disabled0 = await p.$$eval('#rxAlbums [data-genre]', b => b.every(x => x.disabled));
  r.logo0 = await p.evaluate(() => ({ logoHidden: document.getElementById('rxLogo').hidden, thumbHidden: document.getElementById('rxThumb').hidden, kind: document.getElementById('rxThumb').dataset.kind, src: document.getElementById('rxThumb').src.split('/').pop(), w: document.getElementById('rxThumb').naturalWidth }));
  await p.setInputFiles('#rxThumbFile', process.argv[3]); await p.waitForTimeout(300);
  r.thumb = await p.$eval('#rxThumb', x => ({ shown: !x.hidden, w: x.naturalWidth, blob: x.src.startsWith('blob:') })); r.noneHidden = await p.$eval('#rxThumbNone', x => x.hidden);
  r.logo = await p.$eval('#rxLogo', x => ({ shown: !x.hidden, label: x.querySelector('svg').getAttribute('aria-label'), texts: x.querySelectorAll('text').length, stroke: x.querySelector('svg > g').getAttribute('stroke'), pos: [x.style.left, x.style.top, x.style.width, x.style.height] }));
  await p.uncheck('#rxLogoOn'); r.logoOff = await p.$eval('#rxLogo', x => x.hidden); await p.check('#rxLogoOn'); r.logoOn = await p.$eval('#rxLogo', x => !x.hidden);
  await p.setInputFiles('#rxThumbFile', { name: 'x.txt', mimeType: 'text/plain', buffer: Buffer.from('hello') }); r.notImage = await p.textContent('#rxState'); r.thumbKept = await p.$eval('#rxThumb', x => x.src.startsWith('blob:'));
  r.hot = await p.$eval('#rxHot', x => ({ label: x.getAttribute('aria-label'), pos: [x.style.left, x.style.top, x.style.width, x.style.height] }));
  r.stateMoving = await p.textContent('#rxState');
  await p.click('#rxHot'); r.hidden0 = await p.$eval('#rxSearch', x => x.hidden); r.focus0 = await p.evaluate(() => document.activeElement.id);        // the car is "moving" (no signal): the form still opens
  r.ph = await p.getAttribute('#rxSq', 'placeholder');
  await p.fill('#rxSq', 'placeholder'); await p.press('#rxSq', 'Enter'); r.placeholder = await p.textContent('#rxSOut');
  await p.fill('#rxSq', '夜会巻き'); await p.press('#rxSq', 'Enter'); r.oldWord = await p.textContent('#rxSOut');
  await p.fill('#rxSq', 'edm'); await p.press('#rxSq', 'Enter'); r.edm = await p.textContent('#rxSOut');
  await p.click('#rxSOut [data-pick="edm"]'); r.pickMoving = await p.textContent('#rxState'); r.padUnchanged = await val(); r.nowMoving = await p.textContent('#rxNow');
  await p.click('#rxNext'); r.nextMoving = await p.textContent('#rxState'); r.formOpen = await p.$eval('#rxSearch', x => !x.hidden);
  await p.click('#rxAlbums [data-genre="ballet"]', { force: true }).catch(() => {}); r.genreMoving = await p.$$eval('#rxAlbums [data-genre]', b => b.every(x => x.disabled));
  await p.fill('#rxSpeed', '0'); await p.selectOption('#rxGear', 'P');
  await p.waitForFunction(() => !document.getElementById('rxConfirm').disabled, null, {timeout: 9000}); await p.click('#rxConfirm'); await p.waitForTimeout(700);
  r.enabled = await p.$$eval('#rxAlbums [data-genre]', b => b.every(x => !x.disabled)); r.formStays = await p.$eval('#rxSearch', x => !x.hidden);
  await p.fill('#rxSq', 'edm'); await p.press('#rxSq', 'Enter'); await p.click('#rxSOut [data-pick="edm"]'); r.now = await p.textContent('#rxNow'); r.padEdm = await val(); r.fpEdm = await p.textContent('#rxFp');
  await p.click('#rxNext'); r.next = await p.textContent('#rxNow');
  await p.fill('#rxSq', '<img src=x onerror=alert(1)>'); await p.press('#rxSq', 'Enter'); r.xss = await p.$$eval('#rxSOut img', x => x.length); r.none = await p.textContent('#rxSOut');
  await p.click('#rxAlbums [data-genre="ballet"]'); r.ballet = await val(); r.nowBallet = await p.textContent('#rxNow');
  await p.fill('#rxSpeed', '8'); await p.dispatchEvent('#rxSpeed', 'change'); await p.waitForTimeout(900);
  r.movingForm = await p.$eval('#rxSearch', x => !x.hidden); r.movingDisabled = await p.$$eval('#rxAlbums [data-genre]', b => b.every(x => x.disabled)); r.keepsPreset = await val();
  await p.fill('#rxSq', 'placeholder'); await p.press('#rxSq', 'Enter'); r.searchWhileMoving = await p.textContent('#rxSOut');
  r.outside = outside; r.errs = errs; console.log(JSON.stringify(r)); await b.close();
})().catch(e => { console.error(e.message); process.exit(3); });
"""


def test_album_page_thumbnail_hotspot_and_genre_presets(tmp_path):
    png = tmp_path / "thumb.png"
    _png(png)
    r = _node(tmp_path, PAGE_JS, str(D / "index.html"), str(png))
    if "Cannot find module" in r.stderr:
        pytest.skip("playwright not available")
    assert r.returncode == 0, r.stderr[-800:]
    o = json.loads(r.stdout)
    assert o["errs"] == [] and o["outside"] == []
    assert o["genreButtons"] >= 24 and o["disabled0"] is True and o["logo0"]["thumbHidden"] is False and o["logo0"]["w"] > 0 and o["logo0"]["logoHidden"] == (o["logo0"]["kind"] != "user") and (o["logo0"]["kind"] != "cover" or o["logo0"]["src"] == "dj_set_cover.svg")      # with no picture of your own the built-in cover shows and has no patch
    assert o["thumb"] == {"shown": True, "w": 8, "blob": True} and o["noneHidden"] is True and o["thumbKept"] is True and "NG" in o["notImage"]       # a picture the player picks stays in memory; a text file is refused
    assert o["logo"]["shown"] is True and o["logo"]["label"] == "Sonnet Browser" and o["logo"]["texts"] == 0 and o["logo"]["stroke"] == "#000" and o["logo"]["pos"] == ["57.9%", "65.1%", "34.4%", "12.4%"] and o["logoOff"] is True and o["logoOn"] is True
    assert o["hot"]["label"] == "サムネイルのロゴ：検索を開く" and o["hot"]["pos"] == o["logo"]["pos"]
    assert o["hidden0"] is False and o["focus0"] == "rxSq" and o["ph"] == "placeholder"                                                          # decided: the search form opens while the car is moving
    assert "placeholder" in o["placeholder"] and "未接続" in o["placeholder"] and "見つかりません" in o["oldWord"] and "Sonnet-browser_EDM_remix" in o["edm"]
    assert "ロック中" in o["pickMoving"] and o["padUnchanged"] == [500] * 8 and "まだ選んでいません" in o["nowMoving"] and "ロック中" in o["nextMoving"] and o["formOpen"] is True and o["genreMoving"] is True    # but changing the pad is still locked
    assert o["enabled"] is True and o["formStays"] is True
    import sys
    sys.path.insert(0, str(REPO))
    from cure_oracle.qpu_lego import layout as L
    spec = L.uniform("remix-pad", 1, 64, 8)
    assert "Sonnet-browser_EDM_remix" in o["now"] and "128 BPM" in o["now"]
    assert o["padEdm"] == [800, 650, 725, 0, 100, 850, 200, 800] and o["fpEdm"] == L.mente_commit(spec, [v / 1000 for v in o["padEdm"]])          # 128 BPM is cell value 725 on the tempo scale
    assert "Sonnet-browser_" in o["next"] and "EDM" not in o["next"] and o["xss"] == 0 and "見つかりません" in o["none"]
    assert o["ballet"] == [500, 550, 325, 0, 600, 500, 400, 250] and "Ballet-Music" in o["nowBallet"]
    assert o["movingForm"] is True and o["movingDisabled"] is True and o["keepsPreset"] == o["ballet"] and "placeholder" in o["searchWhileMoving"]


def test_no_third_party_brand_name_in_public_files():
    brand = ["vi" + "dal", "sas" + "soon"]
    files = subprocess.run(["git", "ls-files", "-co", "--exclude-standard"], cwd=REPO, capture_output=True, text=True).stdout.split()
    hits = []
    for f in files:
        if f.endswith((".png", ".jpg", ".jpeg", ".gif", ".ico", ".woff", ".woff2", ".pdf")):
            continue
        try:
            t = (REPO / f).read_text(encoding="utf-8").lower()
        except (UnicodeDecodeError, FileNotFoundError, IsADirectoryError):
            continue
        if any(b in t for b in brand):
            hits.append(f)
    assert hits == []
    assert subprocess.run(["git", "check-ignore", "-q", "desktop/sonnet/local/album_thumb.jpg"], cwd=REPO).returncode == 0       # a picture placed there is never committed


def test_logo_and_cover_files_match_their_generator_and_are_black_music_lettering(tmp_path):
    import xml.etree.ElementTree as ET
    out = subprocess.run([NODE, "-e", "const L=require('./desktop/sonnet/logo.js'),T=require('./desktop/sonnet/tools/make_logo_files.js');process.stdout.write(JSON.stringify({logo:L.svg({background:'#fff'})+'\\n',cover:T.cover(),again:T.cover()===T.cover()}))"], cwd=REPO, capture_output=True, text=True, timeout=60)
    assert out.returncode == 0, out.stderr[-500:]
    g = json.loads(out.stdout)
    assert g["again"] is True and (D / "logo_sonnet_browser.svg").read_text(encoding="utf-8") == g["logo"] and (D / "dj_set_cover.svg").read_text(encoding="utf-8") == g["cover"]      # the files are what the generator makes
    for name in ("logo_sonnet_browser.svg", "dj_set_cover.svg"):
        ET.fromstring((D / name).read_text(encoding="utf-8"))                                                                   # well-formed XML
    logo = (D / "logo_sonnet_browser.svg").read_text(encoding="utf-8")
    assert "<text" not in logo and 'stroke="#000"' in logo and "#e30613" not in logo and "<title>Sonnet Browser</title>" in logo                    # drawn shapes, black, no font, no red
    cover = (D / "dj_set_cover.svg").read_text(encoding="utf-8")
    assert "GENESIS MESH ℵ₀℘φ" in cover and "Sonnet Browser" not in cover.replace("aria-label=\"Sonnet Browser DJ set cover\"", "").replace("<title>Sonnet Browser DJ set</title>", "") and cover.count("<line") >= 64 + 5
