"""Field C — switchboard and feeder layout with LV cable sizing.

Reads the 30 input files in ppc_sdk/data/field_c (system, cable catalogue,
derating, routes, interfaces, switchboard, 8 floor files, 16 single-feeder
files) and sizes 32 feeders plus their branch circuits against voltage-drop
limits. FCU branch lengths come from field A's geometry, so moving a window in
field A changes the cable design here.

The result is consumed three ways:
  * design report   — `python -m ppc_sdk lvsize`
  * game loop       — FeederNetwork.tick(dt): demand, current, VD, breaker I²t trips
  * QPU job bus     — FeederNetwork.to_qasm(): OpenQASM 3 status register (1 bit / feeder)
and is coupled to field D: rack feeders are heat sources for the cooling loop,
and D's cooling demand drives the chiller / pump / fan feeders.

Method (simplified IEC 60364-5-52 style): Ib from kW, pf and voltage; breaker
In = next standard rating >= Ib; cable = smallest size/runs with
Iz x k_ambient x k_group >= In; then upsized until feeder VD <= feeder limit
and feeder + branch VD <= total limit for every branch. Short-circuit and
disconnection-time checks are not modelled.
"""

from __future__ import annotations

import json
import math
from dataclasses import asdict, dataclass, field
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parent / "data" / "field_c"
SQRT3 = math.sqrt(3)


class DesignError(ValueError):
    pass


@dataclass(frozen=True)
class Cable:
    mm2: float
    iz_a: float
    r_ohm_km: float
    x_ohm_km: float


@dataclass
class BranchResult:
    branch_id: str
    name: str
    kw: float
    length_m: float
    ib_a: float
    in_a: int
    mm2: float
    vd_pct: float
    total_vd_pct: float
    limit_pct: float
    category: str

    @property
    def ok(self) -> bool:
        return self.total_vd_pct <= self.limit_pct + 1e-9


@dataclass
class FeederResult:
    index: int
    feeder_id: str
    name: str
    section: str
    kw: float
    pf: float
    phases: int
    length_m: float
    ib_a: float
    in_a: int
    mm2: float
    runs: int
    iz_a: float
    vd_pct: float
    limit_pct: float
    category: str
    branches: list[BranchResult] = field(default_factory=list)
    link: dict | None = None
    upgraded_from: dict | None = None

    @property
    def worst_total_vd_pct(self) -> float:
        return max([b.total_vd_pct for b in self.branches], default=self.vd_pct)

    @property
    def ok(self) -> bool:
        return self.vd_pct <= self.limit_pct + 1e-9 and all(b.ok for b in self.branches)

    def to_dict(self) -> dict:
        d = asdict(self)
        d["worst_total_vd_pct"] = round(self.worst_total_vd_pct, 3)
        d["ok"] = self.ok
        return d


@dataclass
class Design:
    system: dict
    switchboard: dict
    interfaces: dict
    feeders: list[FeederResult]
    input_files: list[str]

    @property
    def branch_count(self) -> int:
        return sum(len(f.branches) for f in self.feeders)

    @property
    def demand_kw(self) -> float:
        return self.system["diversity"] * sum(f.kw for f in self.feeders)

    @property
    def msb_current_a(self) -> float:
        return self.demand_kw * 1000 / (SQRT3 * self.system["supply"]["voltage_3ph_v"] * 0.9)

    @property
    def ok(self) -> bool:
        return all(f.ok for f in self.feeders) and self.msb_current_a <= self.switchboard["incomer_a"]

    def feeder(self, feeder_id: str) -> FeederResult:
        for f in self.feeders:
            if f.feeder_id == feeder_id:
                return f
        raise KeyError(feeder_id)

    def to_dict(self) -> dict:
        return {"switchboard": self.switchboard["id"], "input_files": len(self.input_files),
                "feeders": [f.to_dict() for f in self.feeders], "branch_circuits": self.branch_count,
                "demand_kw": round(self.demand_kw, 1), "msb_current_a": round(self.msb_current_a, 1),
                "incomer_a": self.switchboard["incomer_a"], "ok": self.ok}


# ── electrical helpers ───────────────────────────────────────────────────────

def design_current(kw: float, phases: int, pf: float, system: dict) -> float:
    s = system["supply"]
    if phases == 3:
        return kw * 1000 / (SQRT3 * s["voltage_3ph_v"] * pf)
    return kw * 1000 / (s["voltage_1ph_v"] * pf)


def voltage_drop_pct(ib: float, length_m: float, cable: Cable, runs: int, phases: int,
                     pf: float, system: dict) -> float:
    sin = math.sqrt(max(0.0, 1 - pf * pf))
    z = (cable.r_ohm_km * pf + cable.x_ohm_km * sin) * length_m / 1000 / runs
    s = system["supply"]
    if phases == 3:
        return SQRT3 * ib * z / s["voltage_3ph_v"] * 100
    return 2 * ib * z / s["voltage_1ph_v"] * 100


def breaker_rating(ib: float, system: dict) -> int:
    for r in system["breaker_ratings_a"]:
        if r >= ib:
            return r
    raise DesignError(f"no breaker rating for {ib:.0f} A")


def _lookup(table: dict, key: int) -> float:
    best = None
    for k in sorted(table, key=float):
        if float(k) <= key:
            best = table[k]
    return table[min(table, key=float)] if best is None else best


# ── loading inputs ───────────────────────────────────────────────────────────

def _read(path: Path) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise DesignError(f"{path.name}: {exc}") from None


def _fcu_branches(spec: dict) -> list[dict]:
    """Branch circuits to every FCU of one floor, lengths measured on field A."""
    from ppc_sdk.fields import ppc_mansion   # local import: fields imports this module

    if spec.get("field") != "A":
        raise DesignError("branches_from_field supports field A only")
    bx, by = spec["board_xy"]
    out = []
    for p in ppc_mansion():
        if p.tag.startswith(spec["tag_prefix"]):
            cx, cy = p.x + p.w / 2, p.y + p.d / 2
            length = abs(cx - bx) + abs(cy - by) + spec["drop_m"]
            out.append({"id": p.tag.upper().replace("_", "-"), "name_ja": f"FCU {p.tag.rsplit('_', 1)[1]}",
                        "kw": spec["kw_each"], "phases": 1, "pf": spec["pf"],
                        "length_m": round(length, 1), "category": "power", "fcu_tag": p.tag})
    if not out:
        raise DesignError(f"no FCUs with prefix {spec['tag_prefix']} in field A")
    return out


def load_inputs(data_dir: Path = DATA_DIR) -> tuple[dict, list[dict], list[str]]:
    files = sorted(p for p in Path(data_dir).glob("*.json"))
    by_name = {p.name: p for p in files}
    needed = ["00_system.json", "01_cable_catalogue.json", "02_derating.json",
              "03_routes.json", "04_interfaces.json", "05_switchboard.json"]
    for n in needed:
        if n not in by_name:
            raise DesignError(f"missing input file {n}")
    base = {n.split("_", 1)[1].removesuffix(".json"): _read(by_name[n]) for n in needed}
    feeders: list[dict] = []
    for p in files:
        if p.name in needed:
            continue
        doc = _read(p)
        for fd in doc.get("feeders", []):
            fd = dict(fd)
            fd["_file"] = p.name
            fd["_floor"] = doc.get("floor", 1)
            if "branches_from_field" in fd:
                fd["branches"] = _fcu_branches(fd["branches_from_field"])
                fd["kw"] = round(fd["kw"] + sum(b["kw"] for b in fd["branches"]), 3)
            feeders.append(fd)
    return base, feeders, [p.name for p in files]


# ── sizing ───────────────────────────────────────────────────────────────────

def _candidates(catalogue: list[Cable], max_runs: int):
    for runs in range(1, max_runs + 1):
        for c in catalogue:
            yield runs, c


def _size_branch(b: dict, feeder_vd: float, system: dict, catalogue: list[Cable], k_amb: float) -> BranchResult | None:
    ib = design_current(b["kw"], b["phases"], b["pf"], system)
    in_a = breaker_rating(ib, system)
    limit = system["vd_limits_pct"]["total"][b["category"]]
    for c in catalogue:
        if c.mm2 > system["branch_max_mm2"]:
            break
        if c.iz_a * k_amb < in_a:
            continue
        vd = voltage_drop_pct(ib, b["length_m"], c, 1, b["phases"], b["pf"], system)
        if feeder_vd + vd <= limit:
            return BranchResult(b["id"], b.get("name_ja", b["id"]), b["kw"], b["length_m"], round(ib, 2),
                                in_a, c.mm2, round(vd, 3), round(feeder_vd + vd, 3), limit, b["category"])
    return None


def _size_feeder(index: int, section: str, fd: dict, kw: float, length: float, k: float, k_amb: float,
                 system: dict, catalogue: list[Cable]) -> FeederResult:
    fid = fd["id"]
    ib = design_current(kw, fd["phases"], fd["pf"], system)
    in_a = breaker_rating(ib, system)
    limit = min(system["vd_limits_pct"]["feeder"], system["vd_limits_pct"]["total"][fd["category"]])
    for runs, c in _candidates(catalogue, system["max_parallel_runs"]):
        if runs * c.iz_a * k < in_a:
            continue
        vd = voltage_drop_pct(ib, length, c, runs, fd["phases"], fd["pf"], system)
        if vd > limit:
            continue
        branches = [_size_branch(b, vd, system, catalogue, k_amb) for b in fd.get("branches", [])]
        if any(b is None for b in branches):
            continue
        return FeederResult(index, fid, fd["name_ja"], section, kw, fd["pf"], fd["phases"],
                            length, round(ib, 1), in_a, c.mm2, runs, round(runs * c.iz_a * k, 1),
                            round(vd, 3), limit, fd["category"], branches, fd.get("link"))
    raise DesignError(f"{fid}: no cable meets ampacity and voltage-drop limits")


def size_design(data_dir: Path = DATA_DIR) -> Design:
    base, raw, files = load_inputs(data_dir)
    system, routes = base["system"], base["routes"]["routes"]
    catalogue = [Cable(**c) for c in base["cable_catalogue"]["sizes"]]
    der = base["derating"]
    k_amb = _lookup(der["ambient_factor"], int(der["ambient_c"]))
    iface = base["interfaces"]
    d_tags = set(iface["field_d"]["cooling_equipment"]) | set(iface["field_d"]["heat_sources"])

    by_id = {}
    for fd in raw:
        if fd["id"] in by_id:
            raise DesignError(f"duplicate feeder {fd['id']}")
        by_id[fd["id"]] = fd
    order = [(s["id"], fid) for s in base["switchboard"]["sections"] for fid in s["feeders"]]
    if sorted(fid for _, fid in order) != sorted(by_id):
        missing = set(by_id) ^ {fid for _, fid in order}
        raise DesignError(f"switchboard and feeder files disagree: {sorted(missing)}")

    results: list[FeederResult] = []
    for index, (section, fid) in enumerate(order):
        fd = by_id[fid]
        link = fd.get("link")
        if link and (link.get("field") != "D" or link.get("tag") not in d_tags):
            raise DesignError(f"{fid}: link {link} is not in 04_interfaces.json")
        route = routes[fd["route"]]
        length = route["base_m"] + route["per_floor_m"] * (fd["_floor"] - 1) + fd.get("extra_m", 0)
        k = k_amb * _lookup(der["grouping_factor"], int(route["tray_group"]))
        chosen = _size_feeder(index, section, fd, fd["kw"], length, k, k_amb, system, catalogue)
        up = fd.get("upgrade")
        if up:
            if up["from_kw"] >= fd["kw"]:
                raise DesignError(f"{fid}: upgrade must increase kW ({up['from_kw']} -> {fd['kw']})")
            before = _size_feeder(index, section, fd, up["from_kw"], length, k, k_amb, system, catalogue)
            chosen.upgraded_from = {"kw": up["from_kw"], "in_a": before.in_a, "mm2": before.mm2,
                                    "runs": before.runs, "vd_pct": before.vd_pct,
                                    "for_option": up.get("for_option")}
        results.append(chosen)
    return Design(system, base["switchboard"], iface, results, files)


# ── game loop + QPU coupling ─────────────────────────────────────────────────

class FeederNetwork:
    """Runtime view of the design for a game loop (call tick() at interfaces.game_loop.tick_hz)."""

    def __init__(self, design: Design) -> None:
        self.design = design
        gl = design.interfaces["game_loop"]
        self.lo, self.hi = gl["demand_range"]
        self.trip_constant = gl["trip_constant"]
        self.demand = {f.feeder_id: 1.0 for f in design.feeders}
        self.heat = {f.feeder_id: 0.0 for f in design.feeders}
        self.tripped: set[str] = set()
        self.t = 0.0

    def set_demand(self, feeder_id: str, factor: float) -> None:
        self.design.feeder(feeder_id)
        self.demand[feeder_id] = min(self.hi, max(self.lo, factor))

    def overload(self, feeder_id: str, factor: float) -> None:
        """Game event: force a load beyond the normal range (e.g. a sabotage card)."""
        self.design.feeder(feeder_id)
        self.demand[feeder_id] = max(0.0, factor)

    def set_cooling_demand(self, factor: float) -> None:
        """Signal from field D: scales every cooling-equipment feeder."""
        for f in self.design.feeders:
            if f.link and f.link.get("role") == "cooling_equipment":
                self.set_demand(f.feeder_id, factor)

    def reset(self, feeder_id: str) -> None:
        self.tripped.discard(feeder_id)
        self.heat[feeder_id] = 0.0

    def tick(self, dt: float) -> dict:
        self.t += dt
        rows, heat_kw, total_kw = [], 0.0, 0.0
        for f in self.design.feeders:
            d = 0.0 if f.feeder_id in self.tripped else self.demand[f.feeder_id]
            current = f.ib_a * d
            ratio = current / f.in_a
            if ratio > 1.05:
                self.heat[f.feeder_id] += (ratio * ratio - 1) * dt
            else:
                self.heat[f.feeder_id] = max(0.0, self.heat[f.feeder_id] - dt)
            if self.heat[f.feeder_id] >= self.trip_constant:
                self.tripped.add(f.feeder_id)
            vd = f.vd_pct * d
            fault = f.feeder_id in self.tripped or vd > f.limit_pct
            kw = f.kw * d
            total_kw += kw
            if f.link and f.link.get("role") == "heat_source":
                heat_kw += kw
            rows.append({"id": f.feeder_id, "current_a": round(current, 1), "vd_pct": round(vd, 3),
                         "tripped": f.feeder_id in self.tripped, "fault": fault})
        return {"t": round(self.t, 3), "feeders": rows, "load_kw": round(total_kw, 1),
                "heat_to_field_d_kw": round(heat_kw, 2)}

    def status_bits(self) -> list[int]:
        state = self.tick(0.0)
        return [1 if r["fault"] else 0 for r in state["feeders"]]

    def to_qasm(self) -> str:
        """OpenQASM 3 status register: X on each faulted feeder, then measure.
        A state encoding for the cure-oracle QPU job bus; nothing is run here."""
        q = self.design.interfaces["qpu"]
        reg, width = q["register"], q["width"]
        bits = self.status_bits()
        if len(bits) != width:
            raise DesignError(f"QPU register width {width} != {len(bits)} feeders")
        lines = ["OPENQASM 3.0;", 'include "stdgates.inc";',
                 f"// PPC field C: bit i = 1 when feeder i is tripped or over its VD limit (t={self.t:g}s)",
                 f"qubit[{width}] {reg};", f"bit[{width}] status;", f"reset {reg};"]
        lines += [f"x {reg}[{i}];  // {self.design.feeders[i].feeder_id}" for i, b in enumerate(bits) if b]
        lines.append(f"status = measure {reg};")
        return "\n".join(lines) + "\n"
