"""Field D cooling tower: 25-year life-cycle cost from 50 input files.

Files (ppc_sdk/data/tower_lcc): 10 project/tariff/link files, 3 tower options,
12 monthly climate/load files and 25 yearly escalation/event files.

Per month and option
    cooling load      Q = peak (field D cooler design capacity) x load_factor
    condenser water   T_cw = wet bulb + approach
    chiller COP       cop_ref - slope (T_cw - t_ref), floored at cop_min
    heat rejected     Q (1 + 1/COP)
    fan energy        (fan_kw + spray pump) x hours x max(0.15, load)³ (VFD)
    evaporation       heat rejected [kWh] x 3600 / 2450 kJ/kg; none in dry mode
                      (hybrid below its dry-switch wet bulb); makeup = evap x c / (c - 1)
Yearly costs escalate per the year files and are discounted at the project rate;
capex + install at year 0, component replacements in their years, residual value
credited at year 25. Results feed back to field C: an option whose tower power
(fans + spray pump) exceeds the C feeders for ct_fan_1/2 is flagged. The index
file may name a `selected` option (chosen for the project even if not cheapest);
its premium over the cheapest option is reported. An option may carry a
`c_feeder_upgrade` block: the field C feeders it needs re-cabled are priced per
metre of their field C route length (cable + labour + strip-out) plus a per-circuit
cost, and added to that option's initial cost at year 0.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parent / "data" / "tower_lcc"
LATENT_KJ_KG = 2450.0


class LccError(ValueError):
    pass


@dataclass
class OptionResult:
    option_id: str
    name: str
    capex_jpy: float
    npv_jpy: float
    annual: dict
    breakdown: dict = field(default_factory=dict)
    fan_kw_total: float = 0.0
    c_feeder_ok: bool = True


def load_inputs(data_dir: Path = DATA_DIR) -> tuple[dict, list[str]]:
    files = sorted(Path(data_dir).glob("*.json"))
    if len(files) != 50:
        raise LccError(f"expected 50 input files, found {len(files)}")
    docs = {}
    for p in files:
        try:
            docs[p.name] = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise LccError(f"{p.name}: {exc}") from None
    return docs, [p.name for p in files]


def peak_cooling_kw() -> float:
    from ppc_sdk.coolingloop import CoolingPlant
    return CoolingPlant().design_capacity_kw


def c_fan_feeder_kw() -> float:
    from ppc_sdk.lvsizing import size_design
    d = size_design()
    return sum(f.kw for f in d.feeders if f.link and f.link["tag"].startswith("ct_fan"))


def c_feeder_lengths() -> dict[str, float]:
    from ppc_sdk.lvsizing import size_design
    return {f.feeder_id: f.length_m for f in size_design().feeders}


def upgrade_cost(spec: dict, lengths: dict[str, float]) -> tuple[float, float]:
    """Return (cost JPY, cable metres) for an option's field C feeder upgrade."""
    missing = [f for f in spec["feeders"] if f not in lengths]
    if missing:
        raise LccError(f"c_feeder_upgrade: feeders not in field C: {missing}")
    metres = sum(lengths[f] for f in spec["feeders"])
    per_m = spec["cable_jpy_per_m"] + spec["labour_jpy_per_m"] + spec["removal_jpy_per_m"]
    return metres * per_m + spec["per_circuit_jpy"] * len(spec["feeders"]), metres


def evaluate(data_dir: Path = DATA_DIR, peak_kw: float | None = None, c_fan_kw: float | None = None,
             feeder_lengths: dict[str, float] | None = None) -> dict:
    docs, files = load_inputs(data_dir)
    proj = docs["00_project.json"]
    power = docs["01_tariff_power.json"]["jpy_per_kwh"]
    water = docs["02_tariff_water.json"]["jpy_per_m3"]
    treat = docs["03_water_treatment.json"]["jpy_per_m3_makeup"]
    labour = docs["04_maintenance.json"]["labour_jpy_per_h"]
    chil = docs["06_chiller_interaction.json"]
    resid = docs["08_residual.json"]["residual_fraction"]
    months = [v for k, v in sorted(docs.items()) if "_month_" in k]
    years = [v for k, v in sorted(docs.items()) if "_year_" in k]
    index = docs["09_options_index.json"]
    names = index["options"]
    selected = index.get("selected")
    options = {v["id"]: v for k, v in docs.items() if "_option_" in k}
    if len(months) != 12 or len(years) != proj["period_years"] or set(names) != set(options):
        raise LccError("inputs inconsistent: need 12 months, one file per year and every indexed option")
    if selected is not None and selected not in options:
        raise LccError(f"selected option {selected!r} is not indexed")
    peak = peak_kw if peak_kw is not None else peak_cooling_kw()
    c_fan = c_fan_kw if c_fan_kw is not None else c_fan_feeder_kw()
    r = proj["discount_rate"]

    results = []
    for oid in names:
        o = options[oid]
        energy_fan = energy_chiller = makeup = 0.0
        for m in months:
            q = peak * m["load_factor"]
            t_cw = m["wet_bulb_c"] + o["approach_k"]
            cop = max(chil["cop_min"], chil["cop_ref"] - chil["slope_per_k"] * (t_cw - chil["t_ref_c"]))
            rejected_kwh = q * (1 + 1 / cop) * m["hours"]
            energy_chiller += q / cop * m["hours"]
            energy_fan += (o["fan_kw"] + o["spray_pump_kw"]) * m["hours"] * max(0.15, m["load_factor"]) ** 3
            dry = o["dry_below_wb_c"] is not None and m["wet_bulb_c"] < o["dry_below_wb_c"]
            if not dry:
                evap_m3 = rejected_kwh * 3600 / LATENT_KJ_KG / 1000
                makeup += evap_m3 * o["cycles"] / (o["cycles"] - 1)
        annual = {"fan_kwh": round(energy_fan), "chiller_kwh": round(energy_chiller), "makeup_m3": round(makeup, 1)}
        up_jpy = up_m = 0.0
        if o.get("c_feeder_upgrade"):
            if feeder_lengths is None:
                feeder_lengths = c_feeder_lengths()
            up_jpy, up_m = upgrade_cost(o["c_feeder_upgrade"], feeder_lengths)
        npv = o["capex_jpy"] + o["install_jpy"] + up_jpy
        tower_kw = o["fan_kw"] + o["spray_pump_kw"]
        bd = {"capex+install": npv, "c_upgrade": round(up_jpy), "c_upgrade_m": up_m, "energy": 0.0, "water": 0.0, "maintenance": 0.0, "components": 0.0,
              "residual": 0.0}
        esc = {"power": 1.0, "water": 1.0, "labour": 1.0}
        for y in years:
            n = y["year"]
            for k in esc:
                esc[k] *= 1 + y["escalation"][k]
            disc = (1 + r) ** -n
            hf = y["hours_factor"]
            e = (energy_fan + energy_chiller) * hf * power * esc["power"] * disc
            w = makeup * hf * (water + treat) * esc["water"] * disc
            mnt = o["maintenance_h_per_year"] * labour * esc["labour"] * disc
            comp = sum(c["jpy"] for c in o["components"] if n in c["years"]) * disc
            comp += sum(ev["jpy"] for ev in y["events"] if ev["option"] in ("*", oid)) * disc
            bd["energy"] += e
            bd["water"] += w
            bd["maintenance"] += mnt
            bd["components"] += comp
            npv += e + w + mnt + comp
        credit = resid * o["capex_jpy"] * (1 + r) ** -proj["period_years"]
        bd["residual"] = -credit
        npv -= credit
        results.append(OptionResult(oid, o["name_ja"], o["capex_jpy"], round(npv),
                                    annual, {k: round(v) for k, v in bd.items()}, tower_kw,
                                    tower_kw <= c_fan + 1e-9))
    results.sort(key=lambda x: x.npv_jpy)
    sel = next(o for o in results if o.option_id == (selected or results[0].option_id))
    return {"files": len(files), "period_years": proj["period_years"], "discount_rate": r, "peak_cooling_kw": round(peak, 1),
            "c_fan_feeder_kw": c_fan, "options": results, "recommended": results[0].option_id,
            "selected": sel.option_id, "selected_premium_jpy": sel.npv_jpy - results[0].npv_jpy,
            "selected_c_feeder_ok": sel.c_feeder_ok}
