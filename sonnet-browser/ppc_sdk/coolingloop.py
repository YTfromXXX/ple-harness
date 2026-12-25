"""Field D — cooling plant inside the game loop.

Each tick:
  1. field C's FeederNetwork ticks; its rack feeders hand over their heat (kW)
  2. building heat = 104 FCUs (field A) x fcu_cooling_kw x occupancy, where
     occupancy follows how many MENTE members are present
  3. the controller sets a capacity target (heat + gain x (T - T_set)) and splits
     it across the QWERTY and AZERTY coolers by design capacity; each cooler
     queues key events (top half → SPSC ring) and switches cells within its
     per-tick event budget (bottom half)
  4. loop temperature integrates (heat - capacity) / thermal mass
  5. cooling_demand = capacity / design capacity goes back to field C, which
     scales the chiller, pump and cooling-tower feeders

The thermal mass is game-scaled so changes are visible within seconds.
"""

from __future__ import annotations

import json
from pathlib import Path

from ppc_sdk.keycooler import KeyCooler
from ppc_sdk.lvsizing import FeederNetwork, size_design

DATA = Path(__file__).resolve().parent / "data" / "field_d" / "coolers.json"
FCU_COUNT = 104


def load_config(path: Path = DATA) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))


class CoolingPlant:
    def __init__(self, network: FeederNetwork | None = None, config: dict | None = None,
                 members_total: int = 16) -> None:
        self.cfg = config or load_config()
        self.loop = self.cfg["loop"]
        self.network = network or FeederNetwork(size_design())
        self.coolers = {c["id"]: KeyCooler(c["layout"], c["space_u"]) for c in self.cfg["coolers"]}
        self.members_total = members_total
        self.members_present = members_total
        self.temp_c = self.loop["t_start_c"]
        self.t = 0.0

    @property
    def design_capacity_kw(self) -> float:
        return sum(c.design_capacity_kw for c in self.coolers.values())

    def set_members_present(self, n: int) -> None:
        self.members_present = max(0, min(self.members_total, n))

    def building_heat_kw(self) -> float:
        occ = self.loop["base_occupancy"] + (1 - self.loop["base_occupancy"]) * \
            self.members_present / max(1, self.members_total)
        return FCU_COUNT * self.loop["fcu_cooling_kw"] * occ

    def tick(self, dt: float) -> dict:
        self.t += dt
        c_state = self.network.tick(dt)
        rack_heat = c_state["heat_to_field_d_kw"]
        heat = rack_heat + self.building_heat_kw()
        target = max(0.0, heat + self.loop["gain_kw_per_k"] * (self.temp_c - self.loop["t_set_c"]))
        design = self.design_capacity_kw
        coolers = {}
        for cid, c in self.coolers.items():
            c.set_target(target * c.design_capacity_kw / design)
            c.top_half()
            used = c.bottom_half(self.loop["events_per_tick"])
            coolers[cid] = {"capacity_kw": round(c.capacity_kw, 1), "fan_kw": round(c.fan_kw, 2),
                            "cells_on": len(c.active), "events": used, "backlog": len(c.pending) + len(c.ring),
                            "dropped": c.ring.dropped}
        capacity = sum(c.capacity_kw for c in self.coolers.values())
        self.temp_c += (heat - capacity) / self.loop["thermal_mass_kj_k"] * dt
        demand = min(1.2, capacity / design) if design else 0.0
        self.network.set_cooling_demand(demand)
        return {"t": round(self.t, 3), "temp_c": round(self.temp_c, 3), "heat_kw": round(heat, 1),
                "rack_heat_kw": rack_heat, "capacity_kw": round(capacity, 1), "target_kw": round(target, 1),
                "cooling_demand": round(demand, 3), "coolers": coolers, "c_load_kw": c_state["load_kw"]}

    def run(self, seconds: float) -> list[dict]:
        dt = 1.0 / self.loop["tick_hz"]
        return [self.tick(dt) for _ in range(int(round(seconds * self.loop["tick_hz"])))]
