"""IQ Par — golf-style scoring for a golf-ball collection crew and its ad budget.

Inputs: ppc_sdk/data/iq_par (rules, two crew patterns, ad tiers).

Crew pay
    machine IQ      collection efficiency, standard 100 -> golf label (Eagle / Par+ / Par / Par-)
    load index      "ショッターBMI": work load only (steps, climb, squats, balls), standard 22.0.
                    Body weight is never an input to pay.
    score           w_iq * IQ/100 + w_load * load/22
    pay rules       an array of rules evaluated side by side:
                    given  - base x the pattern's own coefficients (reproduces the pasted table)
                    fixed  - the pay pool split by score
                    piece  - balls x yen per ball
                    hybrid - minimum wage x hours guaranteed, the rest of the pool split by score
    checks          each member's hourly rate >= minimum wage; total within the team budget
    feasibility     smallest labour cost (crew x hours x minimum wage) for 1-4 members and 2-3 h

Ad budget ("資金投入枠")
    impressions = spend / CPM x 1000; unique reach = cap (1 - exp(-impressions / cap))
    sign-ups = reach x CTR x CVR; value = sign-ups x lifetime value
    budget is placed in steps where the next step adds the most value (or sign-ups),
    after each tier's minimum share. Par = break-even cost per sign-up = lifetime value / target ROAS;
    CPA / Par -> golf label (Eagle <= 0.6, Birdie <= 0.85, Par <= 1.0, Bogey <= 1.3).
"""

from __future__ import annotations

import json
import math
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parent / "data" / "iq_par"


class IqParError(ValueError):
    pass


def _load(data_dir: Path) -> dict:
    files = {p.name: p for p in sorted(Path(data_dir).glob("*.json"))}
    need = ["00_rules.json", "20_ads.json"]
    for n in need:
        if n not in files:
            raise IqParError(f"missing input file {n}")
    docs = {n: json.loads(p.read_text(encoding="utf-8")) for n, p in files.items()}
    patterns = [d for n, d in docs.items() if n.startswith("1")]
    if not patterns:
        raise IqParError("no crew pattern files (1x_*.json)")
    return {"rules": docs["00_rules.json"], "ads": docs["20_ads.json"], "patterns": patterns, "files": list(files)}


def golf_label(iq: float, rules: dict) -> str:
    for g in rules["golf_labels"]:
        if iq >= g["min_iq"]:
            return g["label"]
    return rules["golf_labels"][-1]["label"]


def score(m: dict, rules: dict) -> float:
    w = rules["score_weights"]
    return (w["machine_iq"] * m["machine_iq"] / rules["machine_iq_standard"]
            + w["load_index"] * m["load_index"] / rules["load_index_standard"])


def _split(pool: float, weights: list[float]) -> list[float]:
    total = sum(weights)
    return [pool * w / total for w in weights] if total > 0 else [pool / len(weights)] * len(weights)


def pay_table(pattern: dict, rules: dict) -> dict:
    ms, h = pattern["members"], pattern["hours"]
    floor = rules["min_wage_jpy_per_h"] * h
    pool = pattern["total_pay_jpy"]
    scores = [score(m, rules) for m in ms]
    out = {}
    for rule in rules["pay_rules"]:
        rid = rule["id"]
        if rid == "given":
            pays = [rules["base_pay_jpy"] * m["coef"] if len(ms) > 1 else m["pay_given_jpy"] for m in ms]
        elif rid == "fixed":
            pays = _split(pool, scores)
        elif rid == "piece":
            pays = [m["balls"] * rule["yen_per_ball"] for m in ms]
        elif rid == "hybrid":
            rest = pool - floor * len(ms)
            pays = [floor + r for r in _split(max(rest, 0.0), scores)]
        else:
            raise IqParError(f"unknown pay rule {rid!r}")
        rows = [{"id": m["id"], "role_ja": m["role_ja"], "label": golf_label(m["machine_iq"], rules),
                 "score": round(s, 3), "pay_jpy": round(p), "hourly_jpy": round(p / h),
                 "below_min_wage": p / h < rules["min_wage_jpy_per_h"] - 1e-9}
                for m, s, p in zip(ms, scores, pays)]
        total = sum(r["pay_jpy"] for r in rows)
        out[rid] = {"name_ja": rule["name_ja"], "rows": rows, "total_jpy": total,
                    "within_budget": total <= pattern["budget_jpy"][1],
                    "min_wage_ok": not any(r["below_min_wage"] for r in rows)}
    return out


def feasibility(rules: dict, budget_max: float, sizes=(1, 2, 3, 4), hours=(2.0, 2.5, 3.0)) -> list[dict]:
    w = rules["min_wage_jpy_per_h"]
    return [{"members": n, "hours": h, "min_cost_jpy": round(n * h * w), "fits": n * h * w <= budget_max}
            for n in sizes for h in hours]


def _tier_result(t: dict, spend: float) -> dict:
    impr = spend / t["cpm_jpy"] * 1000
    reach = t["reach_cap"] * (1 - math.exp(-impr / t["reach_cap"]))
    signups = reach * t["ctr"] * t["cvr"]
    return {"spend": spend, "impressions": impr, "reach": reach, "signups": signups,
            "value": signups * t.get("ltv_jpy", 0.0)}


def stroke_label(cpa: float, par: float) -> str:
    r = cpa / par
    for limit, name in ((0.6, "Eagle"), (0.85, "Birdie"), (1.0, "Par"), (1.3, "Bogey")):
        if r <= limit:
            return name
    return "Double Bogey+"


def allocate_ads(ads: dict) -> dict:
    tiers = {t["id"]: t for t in ads["tiers"]}
    step, budget = ads["step_jpy"], ads["budget_jpy"]
    key = "value" if ads.get("objective", "value") == "value" else "signups"
    spend = {tid: math.ceil(ads["min_share"].get(tid, 0.0) * budget / step) * step for tid in tiers}
    if sum(spend.values()) > budget:
        raise IqParError("minimum shares exceed the budget")
    while sum(spend.values()) + step <= budget + 1e-9:
        gain = {tid: _tier_result(t, spend[tid] + step)[key] - _tier_result(t, spend[tid])[key]
                for tid, t in tiers.items()}
        spend[max(gain, key=gain.get)] += step
    rows = []
    for tid, t in tiers.items():
        r = _tier_result(t, spend[tid])
        cpa = r["spend"] / r["signups"] if r["signups"] else float("inf")
        par = t["ltv_jpy"] / ads["target_roas"]
        rows.append({"par_cpa_jpy": round(par), "id": tid, "name_ja": t["name_ja"], "spend_jpy": round(r["spend"]), "share": r["spend"] / budget,
                     "reach": round(r["reach"]), "signups": round(r["signups"], 1), "value_jpy": round(r["value"]),
                     "cpa_jpy": round(cpa), "label": stroke_label(cpa, par)})
    total_signups = sum(r["signups"] for r in rows)
    total_value = sum(r["value_jpy"] for r in rows)
    cpa = budget / total_signups if total_signups else float("inf")
    par = total_value / ads["target_roas"] / total_signups if total_signups else 0.0
    return {"budget_jpy": budget, "target_roas": ads["target_roas"], "par_cpa_jpy": round(par), "objective": key,
            "tiers": rows, "signups": round(total_signups, 1), "value_jpy": total_value,
            "roas": round(total_value / budget, 2), "cpa_jpy": round(cpa), "label": stroke_label(cpa, par)}


def simulate(data_dir: Path = DATA_DIR) -> dict:
    d = _load(data_dir)
    rules = d["rules"]
    crews = []
    for p in d["patterns"]:
        crews.append({"id": p["id"], "name_ja": p["name_ja"], "hours": p["hours"], "budget_jpy": p["budget_jpy"],
                      "total_pay_jpy": p["total_pay_jpy"], "pay": pay_table(p, rules),
                      "pool_over_budget": p["total_pay_jpy"] > p["budget_jpy"][1]})
    budget_max = max(p["budget_jpy"][1] for p in d["patterns"])
    return {"files": len(d["files"]), "min_wage_jpy_per_h": rules["min_wage_jpy_per_h"], "crews": crews,
            "feasibility": feasibility(rules, budget_max), "budget_max_jpy": budget_max,
            "ads": allocate_ads(d["ads"])}
