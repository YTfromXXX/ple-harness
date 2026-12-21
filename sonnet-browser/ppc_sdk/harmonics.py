"""String harmonics as geometry: the harp pluck and the guitar pinch harmonic (P.h).

Ideal string of vibrating length L, plucked at x (measured from the bridge) by
pulling it aside a height h and letting go (the harp lesson's "flex the string
with the finger, pluck, close the hand"). Mode n has frequency n·f1 and
amplitude
    a_n = 2·h·L² / (π²·n²·x·(L − x)) · sin(nπx/L)
so a mode whose node sits at the pluck point is not excited at all.

Pinch harmonic: the pick strikes at x_p and the side of the thumb touches the
string at x_c just after. The touch damps every mode that moves at x_c; the
modes with a node there (n·x_c/L an integer) ring on. `clarity` is that
mode's share of what survives; `level_db` is its level against the loudest
mode of an ordinary pluck at the same spot. Model used here:
    survival_n = exp(−(sin(nπ·x_c/L) / w)²),  w = 0.08
The pick sits a little beside the thumb (default 3 mm), so the surviving
modes are still excited. The loudest surviving mode is the harmonic you hear.

Harp harmonic: touching the middle of a string (x_c = L/2) leaves the even
modes, so the note sounds an octave up (n = 2).

`bb84()` is a textbook simulation of the BB84 key exchange with ideal qubits.
It is NOT string physics: WP-02 uses the strings only as a picture of it (two
ways of reading a string ↔ two bases), and says where the picture fails.
"""

from __future__ import annotations

import math
import random

A4 = 440.0
NAMES = ("C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B")
GUITAR_SCALE_MM = 648.0          # 25.5-inch scale
GUITAR_OPEN = {1: 329.63, 2: 246.94, 3: 196.00, 4: 146.83, 5: 110.00, 6: 82.41}  # standard tuning, string 1 = high E
WIDTH = 0.08
BEND = {"half": 1, "full": 2}    # Japanese チョーキング: full = a whole tone
AUDIBLE_DB = -48.0               # model threshold for "audible", not a hearing measurement
WP02_CASES = (                   # the tab in the W4 request: string 3, P.h at fret 5, then 7 with a full bend
    {"string": 3, "fret": 5, "pick_mm": 97.1},
    {"string": 3, "fret": 7, "pick_mm": 97.1, "bend": "full"},     # same hand position
    {"string": 3, "fret": 7, "pick_mm": 108.2, "bend": "full"},    # hand moved to the 1/4 point
)


def note_name(f: float) -> tuple[str, float]:
    n = 12 * math.log2(f / A4) + 69
    k = round(n)
    return f"{NAMES[k % 12]}{k // 12 - 1}", round(100 * (n - k), 1)


def fretted(string: int, fret: int, bend: str | None = None) -> dict:
    """Vibrating length and fundamental of a fretted (and optionally bent) guitar string."""
    if string not in GUITAR_OPEN or not 0 <= fret <= 24:
        raise ValueError("string 1-6, fret 0-24")
    L = GUITAR_SCALE_MM * 2 ** (-fret / 12)
    f1 = GUITAR_OPEN[string] * 2 ** ((fret + (BEND[bend] if bend else 0)) / 12)
    return {"string": string, "fret": fret, "bend": bend, "L_mm": L, "f1": f1}


def pluck_amplitudes(L: float, x: float, h: float = 1.0, modes: int = 16) -> list[float]:
    if not 0 < x < L:
        raise ValueError("pluck point must lie on the string")
    return [2 * h * L * L / (math.pi ** 2 * n * n * x * (L - x)) * math.sin(n * math.pi * x / L)
            for n in range(1, modes + 1)]


def survival(L: float, xc: float, modes: int = 16, w: float = WIDTH) -> list[float]:
    return [math.exp(-(math.sin(n * math.pi * xc / L) / w) ** 2) for n in range(1, modes + 1)]


def pinch(string: int, fret: int, pick_mm: float, bend: str | None = None,
          pick_offset_mm: float = 3.0, modes: int = 16) -> dict:
    """Which harmonic a pinch harmonic produces. `pick_mm` = thumb contact, mm from the bridge."""
    s = fretted(string, fret, bend)
    L, xc = s["L_mm"], pick_mm
    amps = pluck_amplitudes(L, xc + pick_offset_mm, modes=modes)
    surv = survival(L, xc, modes)
    spec = [abs(a) * v for a, v in zip(amps, surv)]
    n = max(range(modes), key=lambda i: spec[i]) + 1
    clarity = spec[n - 1] ** 2 / sum(v * v for v in spec)   # share of the surviving energy in that mode
    f = n * s["f1"]
    name, c = note_name(f)
    base, bc = note_name(s["f1"])
    return {**s, "pick_mm": pick_mm, "ratio": xc / L, "n": n, "freq": f, "note": name, "cents": c,
            "fundamental": base, "fundamental_cents": bc,
            "clarity": round(clarity, 3),
            "level_db": (db := round(20 * math.log10(spec[n - 1] / max(abs(v) for v in amps)), 1)),
            "audible": db >= AUDIBLE_DB,
            "spectrum": [round(v / max(spec), 4) for v in spec], "nodes_mm": [L * k / n for k in range(1, n)]}


def node_points(L: float, n: int) -> list[float]:
    return [L * k / n for k in range(1, n)]


# ---------- harp geometry ----------

def harp_strings(count: int = 22, top_mm: float = 1100.0, bottom_mm: float = 120.0, lowest: str = "C2") -> list[dict]:
    """A schematic lever harp: string lengths shrinking geometrically from low to high
    (each octave a fixed ratio), C strings red and F strings black as on a real harp."""
    letters = ("C", "D", "E", "F", "G", "A", "B")
    start, octave = letters.index(lowest[0]), int(lowest[1:])
    ratio = (bottom_mm / top_mm) ** (1 / (count - 1))
    out = []
    for i in range(count):
        k = start + i
        letter, o = letters[k % 7], octave + k // 7
        out.append({"i": i, "note": f"{letter}{o}", "length_mm": top_mm * ratio ** i,
                    "colour": "red" if letter == "C" else ("black" if letter == "F" else "white")})
    return out


def harp_harmonic(length_mm: float) -> dict:
    """Touch the middle of the string: odd modes are damped, the octave (n = 2) sounds."""
    surv = survival(length_mm, length_mm / 2, 8)
    n = max(range(8), key=lambda i: surv[i] / (i + 1) ** 2) + 1
    return {"touch_mm": length_mm / 2, "n": n, "survival": [round(v, 4) for v in surv]}


# ---------- BB84 (ideal qubits), used only as the thing the metaphor points at ----------

def bb84(n: int = 2000, eve: float = 0.0, seed: int = 1) -> dict:
    """Alice sends n qubits in random bases (+/×); Bob measures in random bases;
    Eve intercepts a fraction `eve` and resends in a random basis. Returns the
    sifted key length and the error rate Alice and Bob see on it."""
    rng = random.Random(seed)
    kept = errors = 0
    for _ in range(n):
        bit, a_basis = rng.getrandbits(1), rng.choice("+x")
        state_bit, state_basis = bit, a_basis
        if rng.random() < eve:
            e_basis = rng.choice("+x")
            e_bit = state_bit if e_basis == state_basis else rng.getrandbits(1)
            state_bit, state_basis = e_bit, e_basis
        b_basis = rng.choice("+x")
        b_bit = state_bit if b_basis == state_basis else rng.getrandbits(1)
        if b_basis == a_basis:
            kept += 1
            errors += b_bit != bit
    return {"sent": n, "sifted": kept, "errors": errors, "qber": errors / kept if kept else 0.0, "eve": eve}


# ---------- figures (monochrome SVG) ----------

def _svg(w: int, h: int, body: str, label: str) -> str:
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" '
            f'font-family="IBM Plex Sans JP, Helvetica, Arial, sans-serif" role="img" aria-label="{label}">'
            f'<rect width="{w}" height="{h}" fill="#fff"/>{body}</svg>\n')


def figure_pinch(cases: list[dict]) -> str:
    """One row per case: the string from bridge to fret, the touch point, and modes 1..n drawn as sines."""
    W, row = 1200, 210
    body = ['<text x="30" y="40" font-size="22" font-weight="700" fill="#111">Figure 1 — Pinch harmonic: the thumb touch picks the harmonic</text>',
            '<text x="30" y="66" font-size="14" fill="#555">bridge at left · fretted end at right · grey: modes damped by the touch · black: the mode that rings on</text>']
    for r, c in enumerate(cases):
        y0, x0, x1 = 100 + r * row, 60, 1000
        L = c["L_mm"]
        X = lambda mm: x0 + (x1 - x0) * mm / L
        label = f'string {c["string"]} fret {c["fret"]}' + (f' + {c["bend"]} bend' if c["bend"] else "")
        body.append(f'<text x="{x0}" y="{y0}" font-size="15" font-weight="700" fill="#111">{label} · L = {L:.1f} mm · '
                    f'touch {c["pick_mm"]:.0f} mm = {c["ratio"]:.3f} L</text>')
        mid = y0 + 90
        for n in sorted(set(range(1, 7)) | {c["n"]}):
            loud = n == c["n"] or (n % c["n"] == 0 and c["spectrum"][n - 1] > 0.2)
            amp = (34 if c["audible"] else 10) if loud else 13
            pts = " ".join(f"{X(L * i / 240):.1f},{mid - amp * math.sin(n * math.pi * i / 240):.1f}" for i in range(241))
            dash = ' stroke-dasharray="5 3"' if loud and not c["audible"] else ""
            body.append(f'<polyline points="{pts}" fill="none" stroke="{"#111" if loud else "#bbb"}" stroke-width="{2.4 if loud else 1}"{dash}/>')
        body.append(f'<line x1="{x0}" x2="{x1}" y1="{mid}" y2="{mid}" stroke="#111" stroke-width="1"/>')
        body.append(f'<rect x="{x0 - 8}" y="{mid - 44}" width="8" height="88" fill="#111"/><rect x="{x1}" y="{mid - 44}" width="4" height="88" fill="#111"/>')
        for nx in c["nodes_mm"]:
            body.append(f'<circle cx="{X(nx):.1f}" cy="{mid}" r="3.5" fill="#fff" stroke="#111"/>')
        tx = X(c["pick_mm"])
        body.append(f'<line x1="{tx:.1f}" x2="{tx:.1f}" y1="{mid - 56}" y2="{mid + 56}" stroke="#111" stroke-dasharray="4 4"/>')
        body.append(f'<text x="{tx + 6:.1f}" y="{mid - 46}" font-size="13" fill="#111">thumb + pick</text>')
        body.append(f'<text x="1012" y="{mid - 8}" font-size="15" fill="#111" font-weight="700">n = {c["n"]}</text>')
        body.append(f'<text x="1012" y="{mid + 14}" font-size="13" fill="#111">{c["fundamental"]} → {c["note"]}</text>')
        body.append(f'<text x="1012" y="{mid + 32}" font-size="13" fill="#555">{c["freq"]:.0f} Hz · {c["level_db"]:+.1f} dB</text>')
        if not c["audible"]:
            body.append(f'<text x="1012" y="{mid + 50}" font-size="13" fill="#111" font-weight="700">too faint (model)</text>')
    return _svg(W, 100 + row * len(cases), "".join(body), "Pinch harmonic geometry")


def figure_harp(strings: list[dict]) -> str:
    """The harp as geometry: strings shrinking along the neck, red C / black F,
    the pluck as a bent string, and the harmonic touch at the middle."""
    W, H = 1200, 720
    b = ['<text x="30" y="40" font-size="22" font-weight="700" fill="#111">Figure 2 — The harp pluck as geometry</text>',
         '<text x="30" y="66" font-size="14" fill="#555">thick line = C (red on the harp) · dashed = F (black) · high strings nearest the player</text>']
    base_y, left = 660, 90
    step = 520 / (len(strings) - 1)
    longest = strings[0]["length_mm"]
    neck = []
    for s in strings:
        x = left + s["i"] * step
        top = base_y - 540 * s["length_mm"] / longest
        neck.append((x, top))
        style = ('stroke="#111" stroke-width="3"' if s["colour"] == "red" else
                 'stroke="#111" stroke-width="1.4" stroke-dasharray="6 4"' if s["colour"] == "black" else 'stroke="#555" stroke-width="1"')
        b.append(f'<line x1="{x:.1f}" x2="{x:.1f}" y1="{top:.1f}" y2="{base_y}" {style}/>')
        if s["colour"] == "red":
            b.append(f'<text x="{x:.1f}" y="{base_y + 20}" font-size="11" text-anchor="middle" fill="#111">{s["note"]}</text>')
    b.append('<polyline points="' + " ".join(f"{x:.1f},{y - 6:.1f}" for x, y in neck) + '" fill="none" stroke="#111" stroke-width="5"/>')
    b.append(f'<line x1="{left - 20}" y1="{base_y}" x2="{left + 540}" y2="{base_y}" stroke="#111" stroke-width="8"/>')
    b.append(f'<line x1="{left - 20}" y1="{base_y}" x2="{neck[0][0] - 20:.1f}" y2="{neck[0][1] - 10:.1f}" stroke="#111" stroke-width="10"/>')
    # right panel: one string, pluck, release, closed hand, harmonic touch
    px, L = 720, 420
    b.append(f'<text x="{px}" y="110" font-size="15" font-weight="700" fill="#111">One string, three moments</text>')
    for k, (title, shape) in enumerate((("1 · finger pad on the string (2nd finger)", 0), ("2 · flex it, then let go", 1), ("3 · touch the middle: octave", 2))):
        y = 160 + k * 170
        b.append(f'<text x="{px}" y="{y - 14}" font-size="13" fill="#111">{title}</text>')
        b.append(f'<rect x="{px - 6}" y="{y + 40}" width="6" height="40" fill="#111"/><rect x="{px + L}" y="{y + 40}" width="6" height="40" fill="#111"/>')
        if shape == 0:
            b.append(f'<line x1="{px}" x2="{px + L}" y1="{y + 60}" y2="{y + 60}" stroke="#111" stroke-width="1.6"/>')
            b.append(f'<ellipse cx="{px + L * .5}" cy="{y + 49}" rx="16" ry="10" fill="none" stroke="#111" stroke-width="1.6"/>')
        elif shape == 1:
            b.append(f'<polyline points="{px},{y + 60} {px + L * .5},{y + 36} {px + L},{y + 60}" fill="none" stroke="#111" stroke-width="1.6"/>')
            b.append(f'<circle cx="{px + L * .5}" cy="{y + 22}" r="9" fill="none" stroke="#111" stroke-width="1.6"/>')
            b.append(f'<text x="{px + L * .5 + 16}" y="{y + 20}" font-size="12" fill="#555">hand closes after the pluck</text>')
            pts = " ".join(f"{px + L * i / 100:.1f},{y + 60 - 20 * math.sin(math.pi * i / 100):.1f}" for i in range(101))
            b.append(f'<polyline points="{pts}" fill="none" stroke="#bbb" stroke-width="1"/>')
        else:
            pts = " ".join(f"{px + L * i / 100:.1f},{y + 60 - 20 * math.sin(2 * math.pi * i / 100):.1f}" for i in range(101))
            b.append(f'<polyline points="{pts}" fill="none" stroke="#111" stroke-width="2.2"/>')
            b.append(f'<line x1="{px}" x2="{px + L}" y1="{y + 60}" y2="{y + 60}" stroke="#bbb" stroke-width="1"/>')
            b.append(f'<line x1="{px + L / 2}" x2="{px + L / 2}" y1="{y + 30}" y2="{y + 90}" stroke="#111" stroke-dasharray="4 4"/>')
            b.append(f'<text x="{px + L / 2 + 6}" y="{y + 98}" font-size="12" fill="#111">touch at L/2 → n = 2</text>')
    return _svg(W, H, "".join(b), "Harp pluck geometry")


def numbers(seed: int = 1) -> dict:
    """Every number WP-02 quotes, recomputed. `python -m ppc_sdk harmonics numbers`."""
    keep = ("string", "fret", "bend", "L_mm", "f1", "pick_mm", "ratio", "n", "freq", "note", "cents",
            "fundamental", "clarity", "level_db", "audible")
    harp = harp_strings()
    return {
        "model": {"width": WIDTH, "pick_offset_mm": 3.0, "audible_db": AUDIBLE_DB, "scale_mm": GUITAR_SCALE_MM},
        "pinch": [{k: (round(v, 3) if isinstance(v, float) else v) for k, v in pinch(**c).items() if k in keep}
                  for c in WP02_CASES],
        "harp": {"strings": len(harp), "lowest": harp[0]["note"], "highest": harp[-1]["note"],
                 "harmonic_at_middle": harp_harmonic(500.0)["n"]},
        "bb84": [bb84(4000, e, seed) for e in (0.0, 0.5, 1.0)],
    }
