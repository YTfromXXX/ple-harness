"""layout.py (no numpy): the register layout (v1 = 136 qubits, v2 = 256), its LEGO-cell notation, hologram coordinates, MENTE slots, resource ledger,
and hardware job packing. Sampling and analysis live in qpu.py (they need numpy).

Notation (one reading of "GHOST/SHELL // :: TOTAL/CELL ||"; change the definitions, keep the idea):
    GHOST 17 // SHELL 136 :: TOTAL 136 || CELL 8x17
  SHELL = physical qubits, GHOST = logical units (one per cell), `//` = how many shell qubits fold into ghosts (integer division by the cell size),
  TOTAL = all qubits, `||` = the cells run side by side and independent of each other, CELL 8x17 = 17 cells of 8.

Honesty rules: a layout is a plan, not a computer. Each cell (at most 16 qubits) is simulated exactly on its own; cells are independent, so the joint
state is a product state (a plan of independent blocks, with no entanglement between blocks). Nothing here is "quantum-secure", and nothing here reaches IBM or any network.
"""
from __future__ import annotations

import hashlib
import json
import math
import re
from dataclasses import dataclass


MAX_CELL = 16                                       # most qubits one cell may have (exact simulation limit)

GOLDEN_ANGLE = math.pi * (3 - math.sqrt(5))
BRICKS = {"free": 1024, "optional": 2024}          # LEGO bricks that stand for one qubit in the picture (free tier / optional tier)
MAX_FULL_SIM = 26                                   # beyond this a whole-register statevector is not practical on one machine


@dataclass(frozen=True)
class QpuSpec:
    name: str
    version: int
    cell_sizes: tuple[int, ...]

    def __post_init__(self):
        if not self.cell_sizes or any(not 1 <= c <= MAX_CELL for c in self.cell_sizes):
            raise ValueError(f"every cell must have 1..{MAX_CELL} qubits")

    @property
    def qubits(self) -> int:
        return sum(self.cell_sizes)

    @property
    def cells(self) -> int:
        return len(self.cell_sizes)


def uniform(name: str, version: int, qubits: int, cell: int) -> QpuSpec:
    if qubits % cell:
        raise ValueError("qubits must be a multiple of the cell size")
    return QpuSpec(name, version, (cell,) * (qubits // cell))


V1 = uniform("qpu-v1", 1, 136, 8)     # 17 cells of 8
V2 = uniform("qpu-v2", 2, 256, 8)     # 32 cells of 8


# ---- notation and identity ---------------------------------------------------------------------------------------
def _runs(sizes) -> str:
    out, i = [], 0
    while i < len(sizes):
        j = i
        while j < len(sizes) and sizes[j] == sizes[i]:
            j += 1
        out.append(f"{sizes[i]}x{j - i}"); i = j
    return ",".join(out)


def notation(spec: QpuSpec) -> str:
    return f"GHOST {spec.cells} // SHELL {spec.qubits} :: TOTAL {spec.qubits} || CELL {_runs(spec.cell_sizes)}"


_NOTE = re.compile(r"^GHOST (\d+) // SHELL (\d+) :: TOTAL (\d+) \|\| CELL ((?:\d+x\d+)(?:,\d+x\d+)*)$")


def parse_notation(s: str) -> tuple[int, ...]:
    """Returns the cell sizes if the line is consistent (ghost = number of cells, shell = total = sum of cells)."""
    m = _NOTE.match(s.strip())
    if not m:
        raise ValueError("not a GHOST // SHELL :: TOTAL || CELL line")
    ghost, shell, total = int(m[1]), int(m[2]), int(m[3])
    sizes = tuple(int(a) for run in m[4].split(",") for a, b in [run.split("x")] for _ in range(int(b)))
    if ghost != len(sizes) or shell != total or total != sum(sizes):
        raise ValueError("GHOST, SHELL, TOTAL and CELL do not agree")
    if any(not 1 <= c <= MAX_CELL for c in sizes):
        raise ValueError(f"cell sizes must be 1..{MAX_CELL}")
    return sizes


def layout_id(spec: QpuSpec) -> str:
    """Short fingerprint of the layout (name, version, cells). It identifies a plan; it proves nothing about quantum hardware."""
    body = json.dumps({"n": spec.name, "v": spec.version, "c": list(spec.cell_sizes)}, sort_keys=True, separators=(",", ":")).encode()
    return f"{spec.name}:{hashlib.sha256(body).hexdigest()[:12]}"


# ---- addresses, hologram coordinates, MENTE slots -----------------------------------------------------------------
def locate(spec: QpuSpec, q: int) -> tuple[int, int]:
    """Qubit number -> (cell, position inside the cell)."""
    if not 0 <= q < spec.qubits:
        raise IndexError("no such qubit")
    for c, size in enumerate(spec.cell_sizes):
        if q < size:
            return c, q
        q -= size
    raise AssertionError


def hologram(spec: QpuSpec, q: int) -> tuple[float, float, float]:
    """Cells sit on a golden-angle spiral; the qubits of a cell sit on a small ring standing on the spiral's radial direction."""
    c, l = locate(spec, q)
    a, R = c * GOLDEN_ANGLE, math.sqrt(c + 0.5)
    r, phi = 0.3, 2 * math.pi * l / spec.cell_sizes[c]
    return (round(R * math.cos(a) + r * math.cos(phi) * math.cos(a), 6),
            round(R * math.sin(a) + r * math.cos(phi) * math.sin(a), 6),
            round(r * math.sin(phi) + 0.05 * c, 6))


def mente_slots(spec: QpuSpec) -> list[str]:
    """One MENTE coefficient (0..1) per cell (decided): v1 has 17, v2 has 32, flowering adds one per petal, the sonnet engine has 28."""
    return [f"m{c:03d}" for c in range(spec.cells)]


def validate_mente(spec: QpuSpec, values) -> list[float]:
    """Exactly one finite number in 0..1 per cell, in cell order."""
    v = list(values)
    if len(v) != spec.cells:
        raise ValueError(f"{spec.name} needs {spec.cells} MENTE coefficients (one per cell), got {len(v)}")
    for c, x in enumerate(v):
        if isinstance(x, bool) or not isinstance(x, (int, float)) or not 0 <= x <= 1:
            raise ValueError(f"MENTE coefficient of cell {c} must be a number in 0..1")
    return [float(x) for x in v]


def mente_commit(spec: QpuSpec, values) -> str:
    """Fingerprint of the whole per-cell vector ("mv1:" + 16 hex), for binding into a login code or a signed claim. It names the layout, the cell numbers
    and every coefficient rounded to 3 decimals, so changing any one cell, reordering cells or using another layout changes it."""
    v = validate_mente(spec, values)
    body = layout_id(spec) + "|" + ",".join(f"{c:03d}:{x:.3f}" for c, x in enumerate(v))
    return "mv1:" + hashlib.sha256(body.encode()).hexdigest()[:16]


def ledger(spec: QpuSpec, shots_per_cell: int = 4096) -> dict:
    n = spec.qubits
    return {"layout": layout_id(spec), "notation": notation(spec), "qubits": n, "cells": spec.cells, "ghosts": spec.cells,
            "hologram_points": n, "mente_coefficients": spec.cells, "bricks_free": n * BRICKS["free"], "bricks_optional": n * BRICKS["optional"],
            "full_state": f"2^{n} amplitudes (about 10^{n * math.log10(2):.1f})", "can_simulate_whole": n <= MAX_FULL_SIM,
            "largest_cell_state_bytes": 16 * 2 ** max(spec.cell_sizes), "shots_total": spec.cells * shots_per_cell}


def plan_jobs(spec: QpuSpec, device_qubits: int = 156) -> list[dict]:
    """Packs whole cells into jobs of at most `device_qubits` (first-fit, biggest first). Cells are independent, so each job can run on its own.
    Not checked: whether each cell fits a connected patch of a real device's coupling map, queue limits, or noise."""
    if device_qubits < max(spec.cell_sizes):
        raise ValueError("device smaller than the largest cell")
    jobs: list[dict] = []
    for c in sorted(range(spec.cells), key=lambda i: -spec.cell_sizes[i]):
        for j in jobs:
            if j["qubits"] + spec.cell_sizes[c] <= device_qubits:
                j["cells"].append(c); j["qubits"] += spec.cell_sizes[c]; break
        else:
            jobs.append({"cells": [c], "qubits": spec.cell_sizes[c]})
    for j in jobs:
        j["cells"].sort()
    return jobs


# ---- the sonnet exercise layout (kept here so verifiers need no numpy) ---------------------------------------------
LINES, SYLLABLES, BITS = 14, 10, 3
SONNET = uniform("sonnet-exercise", 1, LINES * SYLLABLES * BITS, 15)     # 420 qubits, 28 cells
