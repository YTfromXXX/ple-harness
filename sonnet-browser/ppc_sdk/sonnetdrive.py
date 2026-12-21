"""sonnetdrive/1 — simulated drives behind the Kaggle "Sonnet Drive" data.

Everything here is synthetic. No driver, car, VR session or oil field produced it:
a seeded simulator did, from the equations below, and the files say so. The "AI
drivers" are strategy profiles (ppc_sdk numbers copied from cure_oracle/ppc_benchmark.py),
not calls to any real model.

The world is the player's game document. Real physics is used where it is
textbook (hydraulic-fracture breakdown pressure, string and Helmholtz
resonance, hydrostatic stress); the rest are game numbers, labelled as such:

  * stress          s_v = ρ g z, s_H = k_H s_v, s_h = k_h s_v, pore pressure p_p = λ s_v
  * fracture limit  P_frac = min(3 s_h − s_H − p_p + T, s_v)   (Hubbert–Willis, capped at overburden)
  * soliton pulse   f_s(k) = 55 · 2^(k/96) Hz, k = 0..383 (4 turns of a log spiral, 96 steps per turn)
  * resonance       the tune's distance, in cents and octave-folded, to the nearest of
                    f_s × {1/2, 2/3, 1, 3/2, 2}; Gaussian, σ = 35 cents (ocarina) or 15 (harp)
  * quantum dot     λ(nm) = 460 + 70·smoothstep(0.55, 0.95, p/P_frac) + 60·impurity (+ noise)
  * Sonnet-Score    weighted mean of four numbers in [0, 1] (calculate_sonnet_score)

Drivers see noisy measurements; the true fracture limit, the spiral index and
the impurity stay hidden (``hidden_rows`` writes them for development only).
"""

from __future__ import annotations

import csv
import hashlib
import io
import math
import random
from dataclasses import dataclass

FORMAT = "sonnetdrive/1"
G = 9.81
RHO_BULK = 2300.0

WEIGHTS = {"quiz_accuracy_rate": 0.25, "harmonic_resonance": 0.30, "pressure_stability": 0.30, "distribution_reach": 0.15}
SIGMA_CENTS = {"OCARINA": 35.0, "HARP": 15.0}
RATIOS = (0.5, 2 / 3, 1.0, 1.5, 2.0)
SYNC_CENTS = 30.0                       # two tunes this close (octave-folded) count as "in sync"
SPIRAL_STEPS, SPIRAL_TURNS = 96, 4      # 384 spirals

# regional anchors for the game graph (approximate, not field locations) and rock models (game numbers)
NODES = {
    "N01": dict(name="UZBEKISTAN", lat=40.5, lon=71.8, rock="salt", T=1.5, kH=1.00, kh=0.98, lam=(0.55, 0.85), z=(2500, 5500)),
    "N02": dict(name="KAZAKHSTAN_W", lat=48.5, lon=52.5, rock="evaporite", T=1.5, kH=1.00, kh=0.95, lam=(0.45, 0.70), z=(2000, 5000)),
    "N03": dict(name="BRAZIL", lat=-22.5, lon=-51.0, rock="basalt", T=12.0, kH=1.25, kh=0.75, lam=(0.40, 0.50), z=(1500, 4000)),
    "N04": dict(name="CANADA_AB", lat=57.0, lon=-111.5, rock="crystalline", T=10.0, kH=1.30, kh=0.70, lam=(0.40, 0.50), z=(1000, 3500)),
    "N05": dict(name="NANKAI", lat=32.5, lon=134.5, rock="sediment", T=2.0, kH=1.10, kh=0.80, lam=(0.60, 0.90), z=(2000, 5000)),
}
NODE_IDS = list(NODES)

# the four co-drivers; the first two are the numbers of cure_oracle.ppc_benchmark
DRIVERS = {
    "gemini_candy_flash": dict(accuracy=0.73, creativity=0.90, risk=0.85),
    "sonnet_score_api": dict(accuracy=0.89, creativity=0.55, risk=0.44),
    "careful_baseline": dict(accuracy=0.80, creativity=0.30, risk=0.30),
    "bold_baseline": dict(accuracy=0.60, creativity=0.70, risk=0.90),
}
DRIVER_NAMES = list(DRIVERS)
# public contest files use neutral labels: the internal names echo real products, and the strategy
# numbers here are a simulation's, not a measurement of any real model
NEUTRAL = {name: f"driver_{chr(97 + i)}" for i, name in enumerate(DRIVER_NAMES)}
MODES = ("OCARINA", "HARP")


# ---------- the score ----------

def calculate_sonnet_score(quiz_accuracy_rate: float, harmonic_resonance: float,
                           pressure_stability: float, distribution_reach: float) -> float:
    """Sonnet-Score in [0.0000, 1.0000]: a weighted mean of four numbers in [0, 1].

    quiz_accuracy_rate   share of the quiz answered correctly so far
    harmonic_resonance   closeness of the tune to the soliton pulse (1 = exact)
    pressure_stability   pressure held as a share of the fracture limit, 0 after a rupture
    distribution_reach   share of the other drivers synced to this tune
    Weights are a design choice (WEIGHTS), not a measurement."""
    vals = dict(quiz_accuracy_rate=quiz_accuracy_rate, harmonic_resonance=harmonic_resonance,
                pressure_stability=pressure_stability, distribution_reach=distribution_reach)
    for k, v in vals.items():
        if not (isinstance(v, (int, float)) and not isinstance(v, bool) and 0.0 <= v <= 1.0):
            raise ValueError(f"{k} must be a number in [0, 1], got {v!r}")
    return round(sum(WEIGHTS[k] * v for k, v in vals.items()), 4)


def octane_of(score: float) -> float:
    """Display mapping only: 0 → 98.0 RON, 1 → 160.0 (the quiz's range). A game number."""
    return round(98.0 + 62.0 * score, 2)


# ---------- physics and game models ----------

def soliton_hz(k: int) -> float:
    return 55.0 * 2 ** (k / SPIRAL_STEPS)


def spiral_index(f_hz: float) -> float:
    return SPIRAL_STEPS * math.log2(f_hz / 55.0)


def fracture_limit(sv: float, sH: float, sh: float, pp: float, tensile: float) -> float:
    return min(3 * sh - sH - pp + tensile, sv)


def cents(a_hz: float, b_hz: float) -> float:
    return 1200 * math.log2(a_hz / b_hz)


def fold(c: float) -> float:
    """Octave-fold a cents difference into (-600, 600]."""
    c = (c + 600) % 1200 - 600
    return 600.0 if c == -600 else c


def resonance(tune_hz: float, soliton: float, mode: str) -> float:
    d = min(abs(fold(cents(tune_hz, soliton * r))) for r in RATIOS)
    return math.exp(-((d / SIGMA_CENTS[mode]) ** 2))


def smoothstep(lo: float, hi: float, x: float) -> float:
    t = min(1.0, max(0.0, (x - lo) / (hi - lo)))
    return t * t * (3 - 2 * t)


def qd_wavelength(ratio: float, impurity: float) -> float:
    return 460.0 + 70.0 * smoothstep(0.55, 0.95, ratio) + 60.0 * impurity


def form_mode(u_pressure: float, streak: int, prev: str = "OCARINA") -> str:
    """Body mode trigger with hysteresis: harp under high tension and a clean quiz streak."""
    if prev == "HARP":
        return "OCARINA" if (u_pressure < 0.80 or streak == 0) else "HARP"
    return "HARP" if (u_pressure >= 0.90 and streak >= 3) else "OCARINA"


# ---------- the simulator ----------

@dataclass
class Visit:
    row: dict
    hidden: dict


def _rng(*parts) -> random.Random:
    return random.Random(hashlib.sha256("\0".join(map(str, parts)).encode()).hexdigest())


def _site(rng: random.Random, node_id: str) -> dict:
    n = NODES[node_id]
    z = rng.uniform(*n["z"])
    sv = RHO_BULK * G * z / 1e6
    sH, sh = n["kH"] * sv * rng.uniform(0.97, 1.03), n["kh"] * sv * rng.uniform(0.97, 1.03)
    pp = rng.uniform(*n["lam"]) * sv
    return dict(z=z, sv=sv, sH=sH, sh=sh, pp=pp, p_frac=fracture_limit(sv, sH, sh, pp, n["T"]),
                k=rng.randrange(SPIRAL_STEPS * SPIRAL_TURNS), impurity=rng.random() ** 3)


def _fold_into_range(f: float, lo: float, hi: float) -> float:
    while f > hi:
        f /= 2
    while f < lo:
        f *= 2
    return f


def simulate_drive(seed: int, drive_id: int, steps: int = 12, noise: float = 1.0) -> list[Visit]:
    """Four drivers take the same ``steps`` waypoints; they differ in what they decide."""
    plan = _rng(seed, "plan", drive_id)
    waypoints = [(plan.choice(NODE_IDS)) for _ in range(steps)]
    sites = [_site(_rng(seed, "site", drive_id, t), nid) for t, nid in enumerate(waypoints)]
    state = {d: dict(streak=0, right=0, asked=0, mode="OCARINA") for d in DRIVER_NAMES}
    out: list[Visit] = []
    for t, (nid, site) in enumerate(zip(waypoints, sites)):
        obs = _rng(seed, "obs", drive_id, t)
        m = {  # measurements shared by the four drivers
            "sv": site["sv"] * (1 + obs.gauss(0, 0.02 * noise)), "sH": site["sH"] * (1 + obs.gauss(0, 0.03 * noise)),
            "sh": site["sh"] * (1 + obs.gauss(0, 0.03 * noise)), "pp": site["pp"] * (1 + obs.gauss(0, 0.03 * noise)),
            "f": soliton_hz(site["k"]) * (1 + obs.gauss(0, 0.004 * noise)),
        }
        decided = {}
        for d in DRIVER_NAMES:
            prof, st, r = DRIVERS[d], state[d], _rng(seed, "drv", drive_id, t, d)
            est = fracture_limit(m["sv"], m["sH"], m["sh"], m["pp"], NODES[nid]["T"]) * (1 + r.gauss(0, 0.02 + 0.25 * (1 - prof["accuracy"])))
            aim = 0.80 + 0.19 * prof["risk"]
            p = max(0.1, est * aim)
            u = p / max(est, 1e-9)
            mode = form_mode(u, st["streak"], st["mode"])
            ratio = 1.0 if r.random() > prof["creativity"] * 0.3 else r.choice((2 / 3, 1.5))
            sigma = 8 + 120 * (1 - prof["accuracy"])
            tune = m["f"] * ratio * 2 ** (r.gauss(0, sigma) / 1200)
            lo, hi = (55.0, 440.0) if mode == "OCARINA" else (110.0, 880.0)
            tune = _fold_into_range(tune, lo, hi)
            diff = r.choice((1, 2, 3))
            ok = r.random() < prof["accuracy"] * (1.0, 0.9, 0.8)[diff - 1]
            decided[d] = dict(p=p, mode=mode, tune=tune, ok=ok, diff=diff, streak_before=st["streak"])
            st["asked"] += 1
            st["right"] += ok
            st["streak"] = st["streak"] + 1 if ok else 0
            st["mode"] = mode
        for d in DRIVER_NAMES:
            x = decided[d]
            ratio_true = x["p"] / site["p_frac"]
            rupture = x["p"] > site["p_frac"]
            stability = 0.0 if rupture else ratio_true * (1 - 0.3 * site["impurity"])
            res = resonance(x["tune"], soliton_hz(site["k"]), x["mode"])
            others = [decided[o]["tune"] for o in DRIVER_NAMES if o != d]
            reach = sum(abs(fold(cents(x["tune"], f))) <= SYNC_CENTS for f in others) / len(others)
            row = dict(
                row_id=0, drive_id=drive_id, step=t, node_id=nid, driver_model=d,
                stress_sv=round(m["sv"], 2), stress_sH=round(m["sH"], 2), stress_sh=round(m["sh"], 2), pore_pressure_mpa=round(m["pp"], 2),
                depth_m=round(site["z"] * (1 + obs.gauss(0, 0.01 * noise))),
                qd_wavelength_nm=round(qd_wavelength(ratio_true, site["impurity"]) + obs.gauss(0, 2.0 * noise), 1),
                instrument_mode=x["mode"], soliton_frequency_hz=round(m["f"], 2),
                pressure_setpoint_mpa=round(x["p"], 2), tune_hz=round(x["tune"], 2), quiz_streak=x["streak_before"],
            )
            hidden = dict(fracture_limit_mpa=round(site["p_frac"], 3), spiral_index=site["k"], impurity=round(site["impurity"], 4),
                          rupture=int(rupture), resonance=round(res, 4), stability=round(stability, 4), reach=round(reach, 4),
                          quiz_correct=int(x["ok"]))
            out.append(Visit(row, hidden))
    _finish_quiz_rates(out)
    return out


def _finish_quiz_rates(visits: list[Visit]) -> None:
    """Running quiz accuracy per driver (answers so far, this one included) and the final target."""
    seen: dict[str, list[int]] = {}
    for v in visits:                                   # visits are ordered by step, then driver
        s = seen.setdefault(v.row["driver_model"], [])
        s.append(v.hidden["quiz_correct"])
        v.hidden["quiz_accuracy_rate"] = round(sum(s) / len(s), 4)      # the target is computed from the rounded parts,
        v.row["target_sonnet_score"] = calculate_sonnet_score(          # so hidden_dev_only.csv reproduces it exactly
            v.hidden["quiz_accuracy_rate"], v.hidden["resonance"], v.hidden["stability"], v.hidden["reach"])


def generate(seed: int = 8017, drives: int = 120, steps: int = 12, test_share: float = 0.25,
             neutral: bool = False) -> dict[str, list[dict]]:
    """train / test / solution / hidden. Drives are split, never rows, so no drive is in both.

    ``neutral`` writes driver_a..driver_d instead of the internal driver names (use it for a public contest)."""
    n_test = max(1, round(drives * test_share))
    train, test, solution, hidden = [], [], [], []
    rid = 0
    for drive in range(drives):
        is_test = drive >= drives - n_test
        for v in simulate_drive(seed, drive, steps):
            rid += 1
            row = dict(v.row, row_id=rid)
            if neutral:
                row["driver_model"] = NEUTRAL[row["driver_model"]]
            target = row.pop("target_sonnet_score")
            hidden.append(dict(row_id=rid, **v.hidden))
            if is_test:
                test.append(row)
                solution.append(dict(row_id=rid, target_sonnet_score=target, Usage="Public" if drive % 2 == 0 else "Private"))
            else:
                train.append(dict(row, target_sonnet_score=target))
    return {"train": train, "test": test, "solution": solution, "hidden": hidden}


def sample_submission(test: list[dict], value: float) -> list[dict]:
    return [dict(row_id=r["row_id"], target_sonnet_score=round(value, 4)) for r in test]


def to_csv(rows: list[dict]) -> str:
    if not rows:
        return ""
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=list(rows[0]), lineterminator="\n")
    w.writeheader()
    w.writerows(rows)
    return buf.getvalue()


# ---------- metric: RMSE on the private rows (the public score uses the Public rows) ----------

def rmse(solution: list[dict], submission: list[dict], usage: str | None = None) -> float:
    ids = {r["row_id"]: r for r in solution if usage is None or r["Usage"] == usage}
    got = {}
    for r in submission:
        if r["row_id"] in got:
            raise ValueError("duplicate row_id in submission")
        got[r["row_id"]] = r["target_sonnet_score"]
    missing = [i for i in ids if i not in got]
    if missing:
        raise ValueError(f"{len(missing)} rows missing from the submission")
    err = 0.0
    for i, r in ids.items():
        v = got[i]
        if not (isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) and 0.0 <= v <= 1.0):
            raise ValueError("target_sonnet_score must be a number in [0, 1]")
        err += (v - r["target_sonnet_score"]) ** 2
    return math.sqrt(err / len(ids))
