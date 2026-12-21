"""A 12-hole alto C ocarina for the car-nav: design, fingering, camera + mic input.

Instrument (our own design; no maker's or game's marks)
    An ocarina is a Helmholtz resonator: f = c/(2π)·sqrt(K/V), where K is the
    sum of the conductances A/L_eff of every open hole plus the voicing window.
    Pitch depends on how much is open, not where. `design()` sizes the 12
    holes so that opening them one by one in `ORDER` climbs the C-major scale
    A4 → F6 (equal temperament, A4 = 440 Hz); `chart()` then searches all
    4096 hole combinations for each chromatic note.

Input
    Camera (hand tracking): fingertips in normalised image coordinates, from
      "front"  (手前)     an eye-level camera behind the hands; the image is not
                          mirrored, so the player's left is on the image's left;
      "mirror" (鏡面レンズ) a camera in front of the player. Its raw image is
                          left-right reversed; set displayed_mirrored when the
                          frame was already flipped for a selfie-style display.
      A hole counts as covered when any fingertip lies within its radius plus
      a tolerance. The thumb holes sit on the underside and are never visible.
    Microphone: `detect_pitch` (autocorrelation) gives the sounding pitch;
      `fuse` picks the thumb state that best explains it with the holes the
      camera saw.

Car
    Wheel speed sets the tempo (one beat every 4 wheel revolutions), and rain
    intensity sets the note value (rain classes: light < 2.5 mm/h,
    moderate < 7.6, heavy < 50, violent ≥ 50).
"""

from __future__ import annotations

import math
from itertools import product
from typing import Iterable

C_SOUND = 343.0          # m/s at 20 °C
A4 = 440.0
VOLUME_M3 = 62e-6        # 62 cm³ inner volume
WALL_M = 3.0e-3          # wall thickness at the holes
END_CORR = 1.7           # L_eff = t + 1.7 r (both ends flanged, ≈ 0.85 r each)
LENGTH_MM = 160.0
NAMES = ("C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B")

# hole id → (x mm along the body, y mm across, face, finger)
HOLES = {
    "S1": (22.0, 34.0, "top", "left pinky (side)"),
    "L4": (20.0, 20.0, "top", "left pinky"),
    "L3": (38.0, 13.0, "top", "left ring"),
    "L2": (55.0, 10.0, "top", "left middle"),
    "L1": (72.0, 11.0, "top", "left index"),
    "R1": (94.0, 13.0, "top", "right index"),
    "R2": (110.0, 16.0, "top", "right middle"),
    "R3": (126.0, 21.0, "top", "right ring"),
    "R4": (141.0, 28.0, "top", "right pinky"),
    "S2": (132.0, 38.0, "top", "right pinky (side)"),
    "LT": (64.0, 30.0, "back", "left thumb"),
    "RT": (100.0, 30.0, "back", "right thumb"),
}
ORDER = ("S2", "S1", "R4", "R3", "R2", "R1", "L4", "L3", "L2", "L1", "RT", "LT")
BIT = {h: i for i, h in enumerate(ORDER)}           # fingering mask bit = 1 → hole OPEN
VISIBLE = tuple(h for h in ORDER if HOLES[h][2] == "top")
THUMBS = ("LT", "RT")
DIATONIC = ("A4", "B4", "C5", "D5", "E5", "F5", "G5", "A5", "B5", "C6", "D6", "E6", "F6")
VIEWS = ("front", "mirror")
TIRE_DIAMETER_M = 0.63   # e.g. 195/65 R15
RAIN_CLASSES = ((0.0, None), (2.5, "half"), (7.6, "quarter"), (50.0, "eighth"), (math.inf, "sixteenth"))


def note_freq(name: str) -> float:
    pc, octave = name[:-1], int(name[-1])
    n = NAMES.index(pc) + 12 * (octave + 1) - 69      # semitones from A4
    return A4 * 2 ** (n / 12)


def cents(f: float, ref: float) -> float:
    return 1200 * math.log2(f / ref)


def _k(f: float) -> float:
    return VOLUME_M3 * (2 * math.pi * f / C_SOUND) ** 2


def _radius(k: float) -> float:
    """Radius (m) whose conductance πr²/(t + 1.7r) equals k."""
    a, b, c = math.pi, -END_CORR * k, -k * WALL_M
    return (-b + math.sqrt(b * b - 4 * a * c)) / (2 * a)


def design() -> dict:
    """Window conductance and hole diameters for the diatonic opening order."""
    freqs = [note_freq(n) for n in DIATONIC]
    window = _k(freqs[0])
    holes = {}
    for i, h in enumerate(ORDER):
        k = _k(freqs[i + 1]) - _k(freqs[i])
        x, y, face, finger = HOLES[h]
        holes[h] = {"x": x, "y": y, "face": face, "finger": finger, "k_mm": k * 1e3,
                    "d_mm": 2e3 * _radius(k)}
    return {"volume_cm3": VOLUME_M3 * 1e6, "wall_mm": WALL_M * 1e3, "window_k_mm": window * 1e3, "holes": holes}


DESIGN = design()


def mask_of(open_holes: Iterable[str]) -> int:
    return sum(1 << BIT[h] for h in open_holes)


def open_of(mask: int) -> list[str]:
    return [h for h in ORDER if mask >> BIT[h] & 1]


def freq_of(mask: int) -> float:
    k = DESIGN["window_k_mm"] + sum(DESIGN["holes"][h]["k_mm"] for h in open_of(mask))
    return C_SOUND / (2 * math.pi) * math.sqrt(k * 1e-3 / VOLUME_M3)


_ALL = [(m, freq_of(m)) for m in range(1 << len(ORDER))]


def fingering(note: str) -> dict:
    """Best fingering for a note: the diatonic one when it exists, else the
    nearest combination (ties → fewest open holes). |cents| > 15 is flagged."""
    target = note_freq(note)
    if note in DIATONIC:
        mask = (1 << DIATONIC.index(note)) - 1
    else:
        below = max((n for n in DIATONIC if note_freq(n) < target), key=note_freq, default=DIATONIC[0])
        home = (1 << DIATONIC.index(below)) - 1
        close = [mf for mf in _ALL if abs(cents(mf[1], target)) <= 5]
        if close:   # easiest to reach from the natural note below: fewest holes changed
            mask = min(close, key=lambda mf: (bin(mf[0] ^ home).count("1"), abs(cents(mf[1], target))))[0]
        else:
            mask = min(_ALL, key=lambda mf: (round(abs(cents(mf[1], target)), 3), bin(mf[0]).count("1")))[0]
    off = cents(freq_of(mask), target)
    return {"note": note, "freq": round(target, 2), "mask": mask, "open": open_of(mask),
            "cents": round(off, 1), "ok": abs(off) <= 15}


def chart() -> list[dict]:
    lo, hi = note_freq("A4"), note_freq("F6")
    out = []
    for octave in (4, 5, 6):
        for pc in NAMES:
            n = f"{pc}{octave}"
            if lo - 1 <= note_freq(n) <= hi + 1:
                out.append(fingering(n))
    return out


# ---------- camera: hands → covered holes ----------

def project(hole: str, view: str, displayed_mirrored: bool = False) -> tuple[float, float]:
    """Image position (0..1) of a top-face hole for a calibrated, centred instrument."""
    if view not in VIEWS:
        raise ValueError(f"view must be one of {VIEWS}")
    x, y, face, _ = HOLES[hole]
    u, v = 0.1 + 0.8 * x / LENGTH_MM, 0.3 + 0.4 * y / 45.0
    if view == "mirror" and not displayed_mirrored:
        u = 1.0 - u
    return round(u, 6), round(v, 6)


def covered(tips: Iterable[tuple[float, float]], view: str, displayed_mirrored: bool = False,
            tol: float = 0.012) -> set[str]:
    """Visible holes that have a fingertip on them."""
    tips = list(tips)
    out = set()
    for h in VISIBLE:
        u, v = project(h, view, displayed_mirrored)
        r = DESIGN["holes"][h]["d_mm"] / 2 / LENGTH_MM * 0.8 + tol
        if any((tu - u) ** 2 + (tv - v) ** 2 <= r * r for tu, tv in tips):
            out.add(h)
    return out


def player_side(image_side: str, view: str, displayed_mirrored: bool = False) -> str:
    """Which of the player's hands appears on `image_side` ("left"/"right") of the frame."""
    flip = view == "mirror" and not displayed_mirrored
    return {"left": "right", "right": "left"}[image_side] if flip else image_side


# ---------- microphone ----------

def detect_pitch(samples: list[float], rate: int, fmin: float = 400.0, fmax: float = 1500.0) -> float | None:
    """Fundamental frequency by normalised autocorrelation with parabolic peak
    interpolation; None when the signal is too quiet or not periodic."""
    n = len(samples)
    if n < 64:
        return None
    mean = sum(samples) / n
    x = [s - mean for s in samples]
    energy = sum(s * s for s in x)
    if energy / n < 1e-6:
        return None
    lo, hi = max(2, int(rate / fmax)), min(n // 2, int(rate / fmin) + 1)

    def r(lag: int) -> float:
        return sum(x[i] * x[i + lag] for i in range(n - lag)) / (n - lag)

    vals = {lag: r(lag) for lag in range(lo - 1, hi + 2)}
    top = max(vals[lag] for lag in range(lo, hi + 1))
    if top < 0.3 * energy / n:
        return None
    # the first local peak close to the highest one: avoids picking a whole number of periods (octave errors)
    best = next(lag for lag in range(lo, hi + 1)
                if vals[lag] >= 0.85 * top and vals[lag] >= vals[lag - 1] and vals[lag] >= vals[lag + 1])
    a, b, c = vals[best - 1], vals[best], vals[best + 1]
    den = a - 2 * b + c
    shift = 0.5 * (a - c) / den if den else 0.0
    return rate / (best + shift)


def fuse(seen_covered: set[str], pitch: float | None) -> dict:
    """Combine the camera's visible holes with the microphone's pitch to settle the thumbs."""
    base = [h for h in VISIBLE if h not in seen_covered]
    options = []
    for lt, rt in product((False, True), repeat=2):
        opened = base + [t for t, o in (("LT", lt), ("RT", rt)) if o]
        m = mask_of(opened)
        options.append((m, freq_of(m)))
    if pitch is None:
        return {"mask": None, "thumbs": "unknown", "freq": None, "cents": None, "certain": False}
    m, f = min(options, key=lambda mf: abs(cents(pitch, mf[1])))
    err = cents(pitch, f)
    return {"mask": m, "thumbs": {t: ("open" if m >> BIT[t] & 1 else "closed") for t in THUMBS},
            "freq": round(f, 2), "cents": round(err, 1), "certain": abs(err) <= 50}


# ---------- car: wheels and rain → tempo and note value ----------

def wheel_bpm(speed_kmh: float) -> int:
    rpm = max(speed_kmh, 0.0) * 1000 / 60 / (math.pi * TIRE_DIAMETER_M)
    return int(min(240, max(40, math.floor(rpm / 4 + 0.5))))


def rain_value(mm_per_h: float) -> str | None:
    if mm_per_h <= 0:
        return None
    for upper, value in RAIN_CLASSES[1:]:
        if mm_per_h < upper:
            return value
    return "sixteenth"


MOTIF = ("C5", "E5", "G5", "A5", "G5", "E5", "D5", "C5", "D5", "E5", "G5", "C6")  # our own phrase


def phrase(speed_kmh: float, rain_mm_h: float, leg: str = "L1", motif: tuple[str, ...] = MOTIF) -> dict:
    """The motif as a sonnetscore/1 document with ocarina fingerings, for .sntab."""
    value = rain_value(rain_mm_h) or "whole"
    notes = [{"marks": [], "value": value, "ties": 0, "fing": fingering(n)["mask"], "leg": leg} for n in motif]
    return {"format": "sonnetscore/1", "bpm": wheel_bpm(speed_kmh), "time": "4/4", "notes": notes, "sigma": None}


def data_js() -> dict:
    """What desktop/sonnet needs to draw and play the instrument."""
    return {"design": DESIGN, "order": list(ORDER), "chart": chart(), "motif": list(MOTIF),
            "motif_masks": [fingering(n)["mask"] for n in MOTIF],
            "motif_freqs": [round(freq_of(fingering(n)["mask"]), 2) for n in MOTIF],
            "projection": {h: {"front": project(h, "front"), "mirror": project(h, "mirror")} for h in VISIBLE},
            "tire_m": TIRE_DIAMETER_M, "rain_classes": [[u if u != math.inf else None, v] for u, v in RAIN_CLASSES]}
