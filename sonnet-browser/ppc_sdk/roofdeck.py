"""Field A roof deck: steel deck, joists and girders for gravity, snow drift and shear.

Inputs: ppc_sdk/data/roof_deck (21 design files) + roof_deck/snow (10 snow files).

Load model (EN 1991-1-3 style, simplified)
    roof snow        s = mu1 Ce Ct sk
    drift at a projection of height h (parapet, cooling tower):
                     mu2 = gamma h / sk  limited to [0.8, 2.0]
                     ls  = 2 h           limited to [5, 15] m
                     extra(d) = (mu2 - mu1) sk (1 - d / ls) for distance d < ls
    dead             finishes + deck + joist self weight, cooling tower as area load
    ULS              max(1.35 G + 1.5 Q, 1.35 G + 1.5 S); SLS = G + S
Members
    deck   lightest profile with c_allow / span² >= ULS pressure and shear >= diaphragm demand
    joist  span 6 m along x, simply supported, numerical w(x) incl. drift; M, V, deflection
    girder span 6 m along y, joist reactions as point loads + self weight
Diaphragm: v = w_lat L / (2 D), chord force = w_lat L² / (8 D).

"Generator" view: loads flow deck → joists → girders → columns like power
flowing to a plant, and meltwater from the snow falls the 32 m downpipe to a
turbine; the energy figure is computed from that, not assumed.
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass, field
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parent / "data" / "roof_deck"
G = 9.81
N_SEG = 60


class RoofError(ValueError):
    pass


def _read_dir(d: Path) -> dict[str, dict]:
    out = {}
    for p in sorted(Path(d).glob("*.json")):
        try:
            out[p.name] = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise RoofError(f"{p.name}: {exc}") from None
    return out


@dataclass
class MemberResult:
    member_id: str
    kind: str
    section: str
    span_m: float
    line: tuple            # ((x0, y0), (x1, y1)) at roof level
    m_ed_knm: float
    v_ed_kn: float
    m_rd_knm: float
    v_rd_kn: float
    defl_mm: float
    defl_limit_mm: float
    reactions_kn: tuple
    depth_mm: float

    @property
    def utilisation(self) -> float:
        return max(self.m_ed_knm / self.m_rd_knm, self.v_ed_kn / self.v_rd_kn, self.defl_mm / self.defl_limit_mm)


@dataclass
class RoofDesign:
    files: list[str]
    snow_files: list[str]
    sk: float
    deck: dict
    pattern: str
    deck_pressure_kpa: float
    deck_capacity_kpa: float
    shear_demand_kn_m: float
    shear_capacity_kn_m: float
    chord_kn: float
    joists: list[MemberResult] = field(default_factory=list)
    girders: list[MemberResult] = field(default_factory=list)
    bays: list[dict] = field(default_factory=list)
    generator: dict = field(default_factory=dict)
    snow_fn: object = None
    load_to_columns_kn: float = 0.0

    @property
    def ok(self) -> bool:
        return (self.deck_pressure_kpa <= self.deck_capacity_kpa and self.shear_demand_kn_m <= self.shear_capacity_kn_m
                and all(m.utilisation <= 1.0 for m in self.joists + self.girders))

    def summary(self) -> dict:
        return {"deck": self.deck["id"], "pattern": self.pattern, "joists": len(self.joists),
                "girders": len(self.girders), "ok": self.ok,
                "max_joist_util": round(max(m.utilisation for m in self.joists), 3),
                "max_girder_util": round(max(m.utilisation for m in self.girders), 3),
                "load_to_columns_kn": round(self.load_to_columns_kn, 1), "generator": self.generator}


class SnowField:
    """Characteristic snow load s(x, y) in kPa including drifts."""

    def __init__(self, size, sk, f, parapet_h, equipment) -> None:
        self.W, self.D = size
        self.sk, self.f = sk, f
        self.base = f["mu1"] * f["ce"] * f["ct"] * sk
        self.parapet = self._drift_params(parapet_h)
        self.equipment = [(e["rect"], self._drift_params(e["height_m"])) for e in equipment]

    def _drift_params(self, h):
        lo, hi = self.f["mu2_limits"]
        mu2 = min(hi, max(lo, self.f["gamma_kn_m3"] * h / self.sk))
        ls = min(self.f["ls_limits_m"][1], max(self.f["ls_limits_m"][0], 2 * h))
        return mu2, ls

    def _extra(self, d, params) -> float:
        mu2, ls = params
        if d >= ls:
            return 0.0
        return max(0.0, (mu2 - self.f["mu1"]) * self.sk * (1 - d / ls))

    @staticmethod
    def _dist_rect(x, y, r) -> float:
        rx, ry, rw, rd = r
        dx = max(rx - x, 0.0, x - (rx + rw))
        dy = max(ry - y, 0.0, y - (ry + rd))
        return math.hypot(dx, dy)

    def inside_equipment(self, x, y) -> bool:
        return any(self._dist_rect(x, y, r) == 0.0 for r, _ in self.equipment)

    def __call__(self, x: float, y: float) -> float:
        if self.inside_equipment(x, y):
            return 0.0
        d_edge = min(x, self.W - x, y, self.D - y)
        extra = self._extra(d_edge, self.parapet)
        for r, params in self.equipment:
            extra = max(extra, self._extra(self._dist_rect(x, y, r), params))
        return self.base + extra


def _beam_actions(L, w_fn, point_loads=()):
    """Simply supported beam: distributed w(x) [kN/m] + point loads [(a, P)]. Returns R0, R1, Mmax, Vmax."""
    dx = L / N_SEG
    xs = [i * dx for i in range(N_SEG + 1)]
    ws = [w_fn(x) for x in xs]
    total = sum((ws[i] + ws[i + 1]) / 2 * dx for i in range(N_SEG)) + sum(P for _, P in point_loads)
    moment0 = sum((ws[i] + ws[i + 1]) / 2 * dx * (xs[i] + dx / 2) for i in range(N_SEG)) + \
        sum(P * a for a, P in point_loads)
    r1 = moment0 / L
    r0 = total - r1
    v, m, mmax, vmax = r0, 0.0, 0.0, abs(r0)
    pls = sorted(point_loads)
    k = 0
    for i in range(N_SEG):
        while k < len(pls) and pls[k][0] <= xs[i] + 1e-9:
            v -= pls[k][1]
            k += 1
        seg_w = (ws[i] + ws[i + 1]) / 2 * dx
        m += v * dx - seg_w * dx / 2
        v -= seg_w
        mmax, vmax = max(mmax, abs(m)), max(vmax, abs(v))
    return r0, r1, mmax, vmax


def _pick(sections, L, uls_actions, sls_mmax, steel, defl_div, kind, mid, line):
    fy, E = steel["fy_mpa"], steel["e_gpa"] * 1e3
    for s in sections:
        r0, r1, M, V = uls_actions(s)
        m_rd = s["wpl_mm3"] * fy / steel["gamma_m0"] / 1e6
        v_rd = s["av_mm2"] * fy / math.sqrt(3) / steel["gamma_m0"] / 1e3
        m_sls = sls_mmax(s)
        w_eq = 8 * m_sls / L ** 2                                # kN/m equivalent uniform
        defl = 5 * w_eq * (L * 1e3) ** 4 / (384 * E * s["iy_mm4"])
        res = MemberResult(mid, kind, s["id"], L, line, round(M, 2), round(V, 2), round(m_rd, 1), round(v_rd, 1),
                           round(defl, 1), round(L * 1e3 / defl_div, 1), (round(r0, 2), round(r1, 2)), s["h_mm"])
        if res.utilisation <= 1.0:
            return res
    raise RoofError(f"{mid}: no {kind} section works")


def design_roof(data_dir: Path = DATA_DIR) -> RoofDesign:
    d = _read_dir(data_dir)
    snow = _read_dir(Path(data_dir) / "snow")
    if len(d) != 21 or len(snow) != 10:
        raise RoofError(f"expected 21 design + 10 snow files, found {len(d)} + {len(snow)}")
    geo, steel = d["01_geometry.json"], d["02_steel.json"]
    W, D = geo["size_m"]
    bay = geo["bay_m"]
    dead = sum(d["06_dead_loads.json"].values())
    live = d["07_live_load.json"]["roof_kpa"]
    combos = d["08_load_combinations.json"]
    lim = d["09_deflection_limits.json"]
    equip = d["11_rooftop_equipment.json"]["equipment"]
    shear = d["12_diaphragm_shear.json"]
    sk = snow["s00_site.json"]["sk_kpa"]
    sf = SnowField((W, D), sk, snow["s01_factors.json"], d["10_parapet.json"]["height_m"], equip)
    bays = [v for k, v in d.items() if "_bay_" in k]
    if len(bays) != geo["bays_x"] * geo["bays_y"]:
        raise RoofError("bay files do not cover the roof")

    def equip_kpa(x, y):
        for e in equip:
            if SnowField._dist_rect(x, y, e["rect"]) == 0.0:
                return e["operating_kn"] / (e["rect"][2] * e["rect"][3])
        return 0.0

    def area_uls(x, y, g_extra=0.0):
        g = dead + g_extra + equip_kpa(x, y)
        return max(c["G"] * g + c["Q"] * live + c["S"] * sf(x, y) for c in combos["uls"])

    def area_sls(x, y, g_extra=0.0):
        g = dead + g_extra + equip_kpa(x, y)
        return max(c["G"] * g + c["Q"] * live + c["S"] * sf(x, y) for c in combos["sls"])

    # deck: one profile + fastener pattern for the whole roof; pressure checked per bay at its joist spacing
    roof_weight = None
    for deck in d["03_deck_catalogue.json"]["decks"]:
        g_deck = deck["mass_kg_m2"] * G / 1000
        worst_p, worst_cap = 0.0, math.inf
        for b in bays:
            bx, by, bw, bd = b["rect"]
            p = max(area_uls(bx + i * bw / 12, by + j * bd / 12, g_deck)
                    for i in range(13) for j in range(13) if not sf.inside_equipment(bx + i * bw / 12, by + j * bd / 12))
            cap = deck["c_allow"] / b["joist_spacing_m"] ** 2
            if p / cap > worst_p / worst_cap if worst_cap != math.inf else True:
                worst_p, worst_cap = p, cap
        if worst_p > worst_cap:
            continue
        roof_weight = (dead + g_deck) * W * D + sum(e["operating_kn"] for e in equip)
        w_lat = max(shear["wind_line_kn_m"], shear["seismic_coeff"] * roof_weight / W)
        v = w_lat * W / (2 * D)
        for pattern in ("A", "B"):
            if deck["shear_kn_m"][pattern] >= v:
                chosen = (deck, pattern, worst_p, worst_cap, v, deck["shear_kn_m"][pattern], w_lat * W ** 2 / (8 * D))
                break
        else:
            continue
        break
    else:
        raise RoofError("no deck profile meets pressure and diaphragm shear")
    deck, pattern, p_deck, cap_deck, v_dem, v_cap, chord = chosen
    g_deck = deck["mass_kg_m2"] * G / 1000

    # joists
    joists: list[MemberResult] = []
    reactions: dict[float, list[tuple[float, float, float]]] = {}   # girder x -> [(y, P_uls, P_sls)]
    jsec = d["04_joist_catalogue.json"]["sections"]
    for b in sorted(bays, key=lambda b: (b["rect"][1], b["rect"][0])):
        bx, by, bw, bd = b["rect"]
        s = b["joist_spacing_m"]
        n = round(bd / s)
        for k in range(1, n):
            y = by + k * bd / n
            trib = bd / n

            def uls(sec, y=y, trib=trib, bx=bx):
                sw = sec["kg_m"] * G / 1000
                return _beam_actions(bw, lambda x: area_uls(bx + x, y, g_deck) * trib + 1.35 * sw)

            def sls(sec, y=y, trib=trib, bx=bx):
                sw = sec["kg_m"] * G / 1000
                return _beam_actions(bw, lambda x: area_sls(bx + x, y, g_deck) * trib + sw)[2]

            res = _pick(jsec, bw, uls, sls, steel, lim["joist"], "joist", f"J-{b['bay']}-{k}",
                        ((bx, y), (bx + bw, y)))
            joists.append(res)
            sec = next(x for x in jsec if x["id"] == res.section)
            sw = sec["kg_m"] * G / 1000
            r0s, r1s, _, _ = _beam_actions(bw, lambda x, y=y, trib=trib, bx=bx: area_sls(bx + x, y, g_deck) * trib + sw)
            reactions.setdefault(bx, []).append((y, res.reactions_kn[0], r0s))
            reactions.setdefault(bx + bw, []).append((y, res.reactions_kn[1], r1s))

    # girders along y at each x line, spans between columns (y = 0, 6, 12)
    girders: list[MemberResult] = []
    gsec = d["05_girder_catalogue.json"]["sections"]
    total_to_columns = 0.0
    for x in sorted(reactions):
        for j in range(geo["bays_y"]):
            y0 = j * bay
            pts = [(y - y0, P) for y, P, _ in reactions[x] if y0 < y < y0 + bay]
            pts_sls = [(y - y0, P) for y, _, P in reactions[x] if y0 < y < y0 + bay]

            def uls(sec, pts=pts):
                sw = sec["kg_m"] * G / 1000
                return _beam_actions(bay, lambda _x: 1.35 * sw, pts)

            def sls(sec, pts=pts_sls):
                sw = sec["kg_m"] * G / 1000
                return _beam_actions(bay, lambda _x: sw, pts)[2]

            res = _pick(gsec, bay, uls, sls, steel, lim["girder"], "girder", f"G-x{x:g}-{j + 1}",
                        ((x, y0), (x, y0 + bay)))
            girders.append(res)
            total_to_columns += sum(res.reactions_kn)

    # snow → meltwater → turbine
    gen = d["14_generator.json"]
    months = [v for k, v in sorted(snow.items()) if "month" in k]
    area = W * D - sum(e["rect"][2] * e["rect"][3] for e in equip)
    season_kwh, monthly = 0.0, []
    for mth in months:
        mass = mth["snowfall_cm"] / 100 * area * gen["snow_density_kg_m3"]
        kwh = mass * G * gen["head_m"] * gen["turbine_efficiency"] / 3.6e6
        monthly.append({"month": mth["month"], "water_m3": round(mass / 1000, 2), "kwh": round(kwh, 3)})
        season_kwh += kwh
    peak_snow_mass = sum(sf(x + 0.25, y + 0.25) for x in [i * 0.5 for i in range(int(W * 2))]
                         for y in [j * 0.5 for j in range(int(D * 2))]) * 0.25 * 1000 / G
    generator = {"head_m": gen["head_m"], "efficiency": gen["turbine_efficiency"],
                 "season_kwh": round(season_kwh, 2), "monthly": monthly,
                 "design_snow_t": round(peak_snow_mass / 1000, 1),
                 "design_snow_potential_kwh": round(peak_snow_mass * G * gen["head_m"] * gen["turbine_efficiency"] / 3.6e6, 2)}

    rd = RoofDesign(sorted(d), sorted(snow), sk, deck, pattern, round(p_deck, 2), round(cap_deck, 2),
                    round(v_dem, 2), v_cap, round(chord, 1), joists, girders, bays, generator, sf,
                    total_to_columns)
    return rd
