"""Monochrome pictures for the key-registration answers (POST /api/v1/pass/keys).

    201  registered / rotated   a ribbon bow that is also a tie: two notes bound together
    200  unchanged              an ocarina on the staff with a simile mark (same as before)
    409  conflict               two ocarinas aimed at one seat; a stamped (used) challenge
    410  expired                the maintenance score: a repeat to run every week
    400  bad signature          an eye whose iris scrolls notation and guitar tab
    422  malformed request      a hall of monitors, each showing a sign or an instrument

All shapes are drawn here from plain geometry. The reference photos the
designs started from (a hair bow advert, painted ocarinas, an auction hall)
are not traced or copied: no people, likenesses, logos, brands or artwork.
`svg(code, ink)` uses `ink` for every stroke; pass "currentColor" to inherit
the page colour (light and dark themes).
"""

from __future__ import annotations

import math

from . import ocarina, sonnettab
from .sonnetscore import FORMAT

W, H = 480, 300
CODES = (201, 200, 409, 410, 400, 422)
TITLE = {
    201: ("登録しました", "鍵と席が結ばれました"),
    200: ("変化なし", "同じ鍵はすでに登録済みです"),
    409: ("衝突", "チャレンジが使用済みか、席に別の鍵があります"),
    410: ("期限切れ", "5 分の拍が終わりました。入場し直して新しいチャレンジを"),
    400: ("署名が合いません", "鍵と署名が一致しません"),
    422: ("形式が正しくありません", "リクエストの形を確かめてください"),
}

# A score to keep the registration healthy, repeated weekly (a real sonnetscore/1).
MAINTENANCE = {"format": FORMAT, "bpm": 60, "time": "4/4", "sigma": None, "notes": [
    {"value": "quarter", "ties": 0, "marks": ["repeat_start"], "leg": "backup"},     # words still offline?
    {"value": "quarter", "ties": 0, "marks": [], "leg": "keyid"},                     # GET /keys shows my id
    {"value": "half", "ties": 0, "marks": [], "leg": "verify"},                       # sign + POST /verify
    {"value": "half", "ties": 0, "marks": ["segno"], "leg": "device"},                # IndexedDB key present
    {"value": "half", "ties": 0, "marks": ["repeat_end"], "leg": "log"},              # registry log unchanged
    {"value": "whole", "ties": 0, "marks": ["coda"], "leg": "rotate"},                # yearly: rotate with endorse
]}
MAINTENANCE_STEPS = {
    "backup": "12 語の控えがオフラインにある", "keyid": "GET /keys で自分の鍵 ID を確認",
    "verify": "楽譜に署名して POST /verify", "device": "端末に保存した鍵が読み込める",
    "log": "登録簿のログに覚えのない操作がない", "rotate": "年に一度、旧鍵の承認で差し替え",
}


def _f(x: float) -> str:
    return f"{x:.1f}".rstrip("0").rstrip(".")


def _staff(x0: float, x1: float, y0: float, ink: str, gap: float = 9) -> str:
    return "".join(f'<line x1="{_f(x0)}" x2="{_f(x1)}" y1="{_f(y0 + i * gap)}" y2="{_f(y0 + i * gap)}" '
                   f'stroke="{ink}" stroke-width=".9" opacity=".55"/>' for i in range(5))


def _note(x: float, y: float, ink: str, value: str = "quarter", stem_up: bool = True) -> str:
    fill = "none" if value in ("whole", "half") else ink
    s = (f'<ellipse cx="{_f(x)}" cy="{_f(y)}" rx="6.2" ry="4.4" transform="rotate(-20 {_f(x)} {_f(y)})" '
         f'fill="{fill}" stroke="{ink}" stroke-width="1.6"/>')
    if value != "whole":
        sx, ey = (x + 5.6, y - 30) if stem_up else (x - 5.6, y + 30)
        s += f'<line x1="{_f(sx)}" y1="{_f(y)}" x2="{_f(sx)}" y2="{_f(ey)}" stroke="{ink}" stroke-width="1.5"/>'
    return s


def _ocarina(cx: float, cy: float, s: float, ink: str, flip: bool = False, covered: int = 0) -> str:
    """Our own 12-hole outline: a rounded body, a mouthpiece, holes from ocarina.ORDER."""
    k = -1 if flip else 1
    body = (f'M{_f(cx - 95 * s * k)} {_f(cy + 6 * s)} '
            f'C{_f(cx - 70 * s * k)} {_f(cy - 40 * s)} {_f(cx + 40 * s * k)} {_f(cy - 46 * s)} {_f(cx + 92 * s * k)} {_f(cy - 6 * s)} '
            f'C{_f(cx + 104 * s * k)} {_f(cy + 6 * s)} {_f(cx + 60 * s * k)} {_f(cy + 30 * s)} {_f(cx)} {_f(cy + 30 * s)} '
            f'C{_f(cx - 50 * s * k)} {_f(cy + 30 * s)} {_f(cx - 100 * s * k)} {_f(cy + 22 * s)} {_f(cx - 95 * s * k)} {_f(cy + 6 * s)}Z')
    mx = cx + 30 * s * k
    out = [f'<path d="{body}" fill="none" stroke="{ink}" stroke-width="2"/>',
           f'<path d="M{_f(mx - 12 * s)} {_f(cy - 36 * s)} l{_f(-6 * s)} {_f(-26 * s)} h{_f(36 * s)} l{_f(-6 * s)} {_f(26 * s)}" '
           f'fill="none" stroke="{ink}" stroke-width="2"/>',
           f'<rect x="{_f(mx - 5 * s)}" y="{_f(cy - 40 * s)}" width="{_f(10 * s)}" height="{_f(5 * s)}" fill="{ink}"/>']
    pos = [(-70, 2), (-52, -6), (-30, -10), (-8, -12), (40, -12), (60, -8), (76, -2), (-60, 16), (-40, 12), (52, 12), (14, 18), (-14, 18)]
    for i, (dx, dy) in enumerate(pos):
        r = (4.6 if i in (3, 4) else 3.6) * s
        out.append(f'<circle cx="{_f(cx + dx * s * k)}" cy="{_f(cy + dy * s)}" r="{_f(r)}" '
                   f'fill="{ink if (covered >> i) & 1 else "none"}" stroke="{ink}" stroke-width="1.4"/>')
    return "".join(out)


def _bow(cx: float, cy: float, ink: str) -> str:
    """Ribbon bow: two loops and two tails around a knot, drawn as a tie between notes."""
    loops = (f'<path d="M{cx} {cy} C{cx - 30} {cy - 46} {cx - 86} {cy - 40} {cx - 74} {cy - 2} '
             f'C{cx - 64} {cy + 26} {cx - 26} {cy + 14} {cx} {cy}Z" fill="none" stroke="{ink}" stroke-width="2.2"/>'
             f'<path d="M{cx} {cy} C{cx + 30} {cy - 46} {cx + 86} {cy - 40} {cx + 74} {cy - 2} '
             f'C{cx + 64} {cy + 26} {cx + 26} {cy + 14} {cx} {cy}Z" fill="none" stroke="{ink}" stroke-width="2.2"/>')
    folds = "".join(f'<path d="M{cx + d * 8} {cy - 2} C{cx + d * 34} {cy - 26} {cx + d * 58} {cy - 22} {cx + d * 66} {cy - 6}" '
                    f'fill="none" stroke="{ink}" stroke-width=".9" opacity=".6"/>' for d in (-1, 1))
    tails = (f'<path d="M{cx - 6} {cy + 8} L{cx - 34} {cy + 64} l14 -6 l6 14 L{cx + 2} {cy + 10}" fill="none" stroke="{ink}" stroke-width="2"/>'
             f'<path d="M{cx + 6} {cy + 8} L{cx + 40} {cy + 58} l-15 -3 l-4 15 L{cx - 2} {cy + 10}" fill="none" stroke="{ink}" stroke-width="2"/>')
    knot = f'<rect x="{cx - 11}" y="{cy - 12}" width="22" height="24" rx="6" fill="{ink}"/>'
    return loops + folds + tails + knot


def _frame(code: int, body: str, ink: str) -> str:
    t, sub = TITLE[code]
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" role="img" '
            f'aria-label="{code} {t}" font-family="IBM Plex Sans JP, Helvetica, Arial, sans-serif" color="{ink}">'
            f'<rect x="1" y="1" width="{W - 2}" height="{H - 2}" fill="none" stroke="{ink}" stroke-width="1.5"/>'
            f'<text x="20" y="38" font-size="26" font-weight="700" fill="{ink}" font-family="IBM Plex Mono, monospace">{code}</text>'
            f'<text x="78" y="36" font-size="17" font-weight="600" fill="{ink}">{t}</text>'
            f'<text x="20" y="{H - 16}" font-size="12.5" fill="{ink}" opacity=".75">{sub}</text>{body}</svg>\n')


def _201(ink: str) -> str:
    y = 120
    b = _staff(30, 450, y, ink)
    b += _note(120, y + 27, ink, "half") + _note(360, y + 27, ink, "half")
    b += f'<path d="M126 {y + 36} C180 {y + 70} 300 {y + 70} 354 {y + 36}" fill="none" stroke="{ink}" stroke-width="2"/>'
    b += _bow(240, y + 52, ink)
    b += f'<text x="240" y="{y - 22}" font-size="12" text-anchor="middle" fill="{ink}" font-family="IBM Plex Mono, monospace">席 ⁀ 鍵</text>'
    return b


def _200(ink: str) -> str:
    y = 90
    b = _staff(30, 450, y, ink)
    for x in (70, 100):
        b += _note(x, y + 27, ink)
    b += f'<line x1="140" x2="140" y1="{y}" y2="{y + 36}" stroke="{ink}" stroke-width="1.4"/>'
    b += (f'<g transform="translate(180 {y + 18}) rotate(-30)"><line x1="-14" x2="14" y1="0" y2="0" stroke="{ink}" stroke-width="5"/></g>'
          f'<circle cx="170" cy="{y + 9}" r="3.2" fill="{ink}"/><circle cx="190" cy="{y + 27}" r="3.2" fill="{ink}"/>')
    b += f'<text x="180" y="{y + 58}" font-size="11" text-anchor="middle" fill="{ink}">simile（前と同じ）</text>'
    b += _ocarina(320, 210, 0.9, ink, covered=0b000011110000)
    return b


def _409(ink: str) -> str:
    b = _ocarina(140, 150, 0.75, ink, covered=0b111100001111)
    b += _ocarina(340, 150, 0.75, ink, flip=True, covered=0b000011111111)
    b += (f'<rect x="216" y="196" width="48" height="34" fill="none" stroke="{ink}" stroke-width="2"/>'
          f'<text x="240" y="219" font-size="15" text-anchor="middle" fill="{ink}" font-family="IBM Plex Mono, monospace">A</text>'
          f'<path d="M200 168 L232 196 M280 168 L248 196" stroke="{ink}" stroke-width="1.6" stroke-dasharray="4 3"/>')
    b += (f'<g transform="translate(240 82) rotate(-8)"><rect x="-58" y="-16" width="116" height="32" fill="none" stroke="{ink}" stroke-width="2.2"/>'
          f'<text y="6" font-size="13" text-anchor="middle" fill="{ink}" font-weight="700" letter-spacing="2">USED · 使用済</text></g>')
    return b


def _410(ink: str) -> str:
    y, x, step = 96, 40, 66
    b = _staff(30, 450, y, ink)
    b += f'<rect x="{x - 4}" y="{y}" width="3" height="36" fill="{ink}"/><line x1="{x + 2}" x2="{x + 2}" y1="{y}" y2="{y + 36}" stroke="{ink}"/>'
    b += f'<circle cx="{x + 8}" cy="{y + 13}" r="2.2" fill="{ink}"/><circle cx="{x + 8}" cy="{y + 23}" r="2.2" fill="{ink}"/>'
    xs = []
    for i, n in enumerate(MAINTENANCE["notes"]):
        nx = x + 34 + i * step
        xs.append(nx)
        b += _note(nx, y + 18 + (i % 3) * 4.5, ink, n["value"])
        b += f'<text x="{_f(nx)}" y="{y + 64}" font-size="10" text-anchor="middle" fill="{ink}" font-family="IBM Plex Mono, monospace">{n["leg"]}</text>'
    b += f'<text x="{_f(xs[3])}" y="{y - 10}" font-size="15" text-anchor="middle" fill="{ink}">𝄋</text>'
    rx = xs[4] + 26
    b += (f'<circle cx="{_f(rx - 10)}" cy="{y + 13}" r="2.2" fill="{ink}"/><circle cx="{_f(rx - 10)}" cy="{y + 23}" r="2.2" fill="{ink}"/>'
          f'<line x1="{_f(rx - 4)}" x2="{_f(rx - 4)}" y1="{y}" y2="{y + 36}" stroke="{ink}"/><rect x="{_f(rx)}" y="{y}" width="3" height="36" fill="{ink}"/>')
    b += f'<text x="{_f(xs[5])}" y="{y - 10}" font-size="11" text-anchor="middle" fill="{ink}" font-family="IBM Plex Mono, monospace">Coda</text>'
    lines = ["毎週 ‖: backup · keyid · verify · device · log :‖",
             "年に一度 Coda: rotate（旧鍵の承認で差し替え）",
             sonnettab.dumps(MAINTENANCE).splitlines()[1]]
    for i, t in enumerate(lines):
        b += f'<text x="30" y="{192 + i * 20}" font-size="{11.5 if i < 2 else 10.5}" fill="{ink}" font-family="IBM Plex Mono, monospace">{t}</text>'
    # a small clock face: the 5-minute window has run out
    b += (f'<circle cx="440" cy="40" r="20" fill="none" stroke="{ink}" stroke-width="1.6"/>'
          f'<path d="M440 40 L440 24 A16 16 0 0 1 453.9 32 Z" fill="{ink}" opacity=".85"/>')
    return b


def _400(ink: str) -> str:
    cx, cy = 240, 160
    b = (f'<defs><clipPath id="iris400"><circle cx="{cx}" cy="{cy}" r="54"/></clipPath></defs>'
         f'<path d="M{cx - 170} {cy} Q{cx} {cy - 120} {cx + 170} {cy} Q{cx} {cy + 120} {cx - 170} {cy}Z" fill="none" stroke="{ink}" stroke-width="2.4"/>')
    for i in range(9):                                                  # lashes
        a = math.pi * (0.18 + 0.08 * i)
        x0, y0 = cx - 150 * math.cos(a), cy - 98 * math.sin(a) + 18
        b += f'<line x1="{_f(x0)}" y1="{_f(y0)}" x2="{_f(x0 - 10 * math.cos(a))}" y2="{_f(y0 - 14 * math.sin(a))}" stroke="{ink}" stroke-width="1.4"/>'
    band = ""
    tabs = "0-5-7-7-5-3-5-7-9-7-5-0-5-7-7-5-3-5-7-9-7-5"
    for r in range(6):
        y = cy - 40 + r * 16
        band += f'<line x1="{cx - 120}" x2="{cx + 300}" y1="{y}" y2="{y}" stroke="{ink}" stroke-width=".8" opacity=".6"/>'
        band += (f'<text x="{cx - 116 + r * 9}" y="{y + 4}" font-size="10" fill="{ink}" font-family="IBM Plex Mono, monospace">'
                 f'{tabs[r * 2:] if r % 2 else "𝄋 ♩ ♪ 𝄞 ‖: :‖ ♩ ♪ D.S."}</text>')
    b += (f'<g clip-path="url(#iris400)"><g>{band}'
          f'<animateTransform attributeName="transform" type="translate" from="0 0" to="-140 0" dur="6s" repeatCount="indefinite"/></g></g>')
    b += f'<circle cx="{cx}" cy="{cy}" r="54" fill="none" stroke="{ink}" stroke-width="2.2"/>'
    b += f'<circle cx="{cx}" cy="{cy}" r="17" fill="{ink}"/>'
    b += f'<path d="M{cx - 7} {cy - 7} l14 14 M{cx + 7} {cy - 7} l-14 14" stroke="#fff" stroke-width="2.4"/>'
    b += f'<circle cx="{cx + 20}" cy="{cy - 22}" r="6" fill="none" stroke="{ink}" stroke-width="1.2"/>'
    return b


def _422(ink: str) -> str:
    b = ""
    icons = ("𝄞", "♩", "𝄋", "‖:", "♪", "D.C.", "𝄐", "%", "𝄢", "Coda")
    for i in range(8):                                                  # banner of screens along the top
        x = 22 + i * 56
        b += f'<rect x="{x}" y="48" width="50" height="26" fill="none" stroke="{ink}" stroke-width="1.2"/>'
        b += (_ocarina(x + 25, 63, 0.16, ink) if i % 2 == 0 else
              "".join(f'<line x1="{x + 6 + s * 8}" x2="{x + 6 + s * 8}" y1="52" y2="70" stroke="{ink}" stroke-width=".7"/>' for s in range(5)))
    rows = ((242, 6, 64, 40, 1.0), (186, 7, 56, 34, 0.85), (138, 8, 50, 28, 0.7), (106, 9, 44, 22, 0.55))
    k = 0
    for y, n, w, h, op in rows:                                          # rows of desks in perspective
        span = n * (w + 8) - 8
        for j in range(n):
            x = W / 2 - span / 2 + j * (w + 8)
            centre = y == rows[0][0] and j == n // 2
            b += f'<rect x="{_f(x)}" y="{_f(y - h)}" width="{w}" height="{h}" fill="{ink if centre else "none"}" stroke="{ink}" stroke-width="1.2" opacity="{op}"/>'
            b += f'<rect x="{_f(x + w / 2 - 4)}" y="{_f(y)}" width="8" height="{_f(h * .25)}" fill="{ink}" opacity="{op}"/>'
            if centre:
                b += (f'<text x="{_f(x + w / 2)}" y="{_f(y - h / 2 + 5)}" font-size="13" text-anchor="middle" fill="#fff" '
                      f'font-family="IBM Plex Mono, monospace" font-weight="700">{{?}}</text>')
            else:
                b += (f'<text x="{_f(x + w / 2)}" y="{_f(y - h / 2 + 5)}" font-size="{_f(14 * op)}" text-anchor="middle" '
                      f'fill="{ink}" opacity="{op}">{icons[k % len(icons)]}</text>')
                k += 1
        b += f'<line x1="{_f(W / 2 - span / 2 - 10)}" x2="{_f(W / 2 + span / 2 + 10)}" y1="{_f(y + h * .25 + 2)}" y2="{_f(y + h * .25 + 2)}" stroke="{ink}" opacity="{op}"/>'
    return b


DRAW = {201: _201, 200: _200, 409: _409, 410: _410, 400: _400, 422: _422}


def svg(code: int, ink: str = "#111", paper: str = "#fff") -> str:
    """`paper` colours the few marks drawn on solid ink (the pupil's X, the 422 screen)."""
    if code not in DRAW:
        raise KeyError(code)
    return _frame(code, DRAW[code](ink), ink).replace('"#fff"', f'"{paper}"')


def data_js() -> dict:
    return {"codes": list(CODES), "svg": {str(c): svg(c, "currentColor", "var(--paper)") for c in CODES},
            "maintenance": sonnettab.dumps(MAINTENANCE), "steps": MAINTENANCE_STEPS}


def gallery_html() -> str:
    cells = "".join(f'<figure>{svg(c)}</figure>' for c in CODES)
    return ("<!doctype html><meta charset='utf-8'><style>body{margin:0;background:#fff;display:grid;"
            "grid-template-columns:repeat(2,480px);gap:12px;padding:12px}figure{margin:0}</style>" + cells)
