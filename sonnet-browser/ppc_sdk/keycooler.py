"""Keyboard-layout cooling devices for field D (QWERTY cooler / AZERTY cooler).

Each cooler is a coil bank whose cells sit where the keys of a 60 % keyboard
sit; one key unit (1u) is U_M metres on the coil face, and a cell's cooling
capacity is proportional to its face area. The space bar is the main cell, and
its width (space_u, nominal 6.25u) is the "variable ratio" the benchmark sweeps.

Control follows the low-latency driver design in the source notes:
  * SoA keymaps — normal_map[256], shift_map[256] (scancode → Latin-1 char) and
    reverse_map[256] (char → scancode | 0x80 if Shift) per layout; switching
    layout swaps the active table (pointer swap, no copying)
  * a single-producer / single-consumer ring of 64 16-bit events (128 bytes)
  * top half: push raw scancodes; bottom half: pop, translate in O(1), switch cells

So QWERTY and AZERTY have identical byte frames (3 x 256 B + 128 B = 14
cache lines of 64 B). What differs is physical: cell shapes (ANSI vs ISO),
the space-cell width, and the Shift events AZERTY needs for digits — which
cost ring slots and game-loop ticks.

Scancodes are PS/2 set-1 make codes; E0-prefixed keys (right Alt/Ctrl, Win,
Menu) are folded into otherwise unused slots 0x5B–0x61.
"""

from __future__ import annotations

import math
import time
from array import array
from dataclasses import dataclass, field

U_M = 0.4                 # metres per key unit on the coil face
Q_FACE_KW_M2 = 30.0       # cooling per m² of active coil face
FAN_FRACTION = 0.03       # fan kW per kW of cooling for a 1u cell
NOMINAL_SPACE_U = 6.25
RING_SIZE = 64
CACHE_LINE = 64
LSHIFT = 0x2A
BREAK = 0x100

# cells the controller can switch, in priority order: main cell first
COOLING_ALPHABET = " 1234567890qwertyuiopasdfghjklzxcvbnm"


@dataclass(frozen=True)
class Key:
    scancode: int
    normal: str
    shift: str
    width_u: float
    row: int
    x_u: float
    height_rows: int = 1      # ISO Enter spans two rows

    @property
    def area_u2(self) -> float:
        if self.height_rows == 2:         # ISO Enter: 1.5u top + 1.25u bottom
            return 1.5 + 1.25
        return self.width_u


def _row(row: int, spec: list[tuple]) -> list[Key]:
    keys, x = [], 0.0
    for sc, n, s, w, *rest in spec:
        keys.append(Key(sc, n, s, w, row, x, rest[0] if rest else 1))
        x += w
    return keys


def _bottom(space_u: float) -> list[tuple]:
    return [(0x1D, "", "", 1.25), (0x5B, "", "", 1.25), (0x38, "", "", 1.25), (0x39, " ", " ", space_u),
            (0x60, "", "", 1.25), (0x5C, "", "", 1.25), (0x5D, "", "", 1.25), (0x61, "", "", 1.25)]


def qwerty_ansi(space_u: float = NOMINAL_SPACE_U) -> list[Key]:
    digits = "1234567890"
    shifted = "!@#$%^&*()"
    r0 = [(0x29, "`", "~", 1)] + [(0x02 + i, d, shifted[i], 1) for i, d in enumerate(digits)] + \
         [(0x0C, "-", "_", 1), (0x0D, "=", "+", 1), (0x0E, "", "", 2)]
    r1 = [(0x0F, "", "", 1.5)] + [(0x10 + i, c, c.upper(), 1) for i, c in enumerate("qwertyuiop")] + \
         [(0x1A, "[", "{", 1), (0x1B, "]", "}", 1), (0x2B, "\\", "|", 1.5)]
    r2 = [(0x3A, "", "", 1.75)] + [(0x1E + i, c, c.upper(), 1) for i, c in enumerate("asdfghjkl")] + \
         [(0x27, ";", ":", 1), (0x28, "'", '"', 1), (0x1C, "", "", 2.25)]
    r3 = [(LSHIFT, "", "", 2.25)] + [(0x2C + i, c, c.upper(), 1) for i, c in enumerate("zxcvbnm")] + \
         [(0x33, ",", "<", 1), (0x34, ".", ">", 1), (0x35, "/", "?", 1), (0x36, "", "", 2.75)]
    return _row(0, r0) + _row(1, r1) + _row(2, r2) + _row(3, r3) + _row(4, _bottom(space_u))


def azerty_iso(space_u: float = NOMINAL_SPACE_U) -> list[Key]:
    top = ["&", "é", '"', "'", "(", "-", "è", "_", "ç", "à"]
    r0 = [(0x29, "²", "", 1)] + [(0x02 + i, ch, "1234567890"[i], 1) for i, ch in enumerate(top)] + \
         [(0x0C, ")", "°", 1), (0x0D, "=", "+", 1), (0x0E, "", "", 2)]
    r1 = [(0x0F, "", "", 1.5)] + [(0x10 + i, c, c.upper(), 1) for i, c in enumerate("azertyuiop")] + \
         [(0x1A, "^", "¨", 1), (0x1B, "$", "£", 1), (0x1C, "", "", 1.5, 2)]
    r2 = [(0x3A, "", "", 1.75)] + [(0x1E + i, c, c.upper(), 1) for i, c in enumerate("qsdfghjklm")] + \
         [(0x28, "ù", "%", 1), (0x2B, "*", "µ", 1)]
    r3 = [(LSHIFT, "", "", 1.25), (0x56, "<", ">", 1)] + \
         [(0x2C + i, c, c.upper(), 1) for i, c in enumerate("wxcvbn")] + \
         [(0x32, ",", "?", 1), (0x33, ";", ".", 1), (0x34, ":", "/", 1), (0x35, "!", "§", 1), (0x36, "", "", 2.75)]
    return _row(0, r0) + _row(1, r1) + _row(2, r2) + _row(3, r3) + _row(4, _bottom(space_u))


LAYOUTS = {"qwerty": qwerty_ansi, "azerty": azerty_iso}


# ── byte frames ──────────────────────────────────────────────────────────────

@dataclass
class Keymap:
    """SoA tables, each exactly 256 bytes (4 cache lines)."""
    normal_map: bytearray
    shift_map: bytearray
    reverse_map: bytearray

    @classmethod
    def build(cls, keys: list[Key]) -> "Keymap":
        normal, shift, rev = bytearray(256), bytearray(256), bytearray(256)
        for k in keys:
            if k.normal:
                normal[k.scancode] = ord(k.normal.encode("latin-1"))
                rev[normal[k.scancode]] = k.scancode
            if k.shift:
                shift[k.scancode] = ord(k.shift.encode("latin-1"))
                if not rev[shift[k.scancode]]:
                    rev[shift[k.scancode]] = k.scancode | 0x80
        return cls(normal, shift, rev)

    @property
    def nbytes(self) -> int:
        return len(self.normal_map) + len(self.shift_map) + len(self.reverse_map)


class SpscRing:
    """Single-producer/single-consumer ring of 16-bit events. head is written
    only by the producer (top half), tail only by the consumer (bottom half)."""

    def __init__(self, size: int = RING_SIZE) -> None:
        if size & (size - 1):
            raise ValueError("ring size must be a power of two")
        self.buf = array("H", [0] * size)
        self.mask = size - 1
        self.head = 0
        self.tail = 0
        self.dropped = 0

    @property
    def nbytes(self) -> int:
        return self.buf.itemsize * len(self.buf)

    def push(self, value: int) -> bool:
        if self.head - self.tail > self.mask:
            self.dropped += 1
            return False
        self.buf[self.head & self.mask] = value
        self.head += 1
        return True

    def pop(self) -> int | None:
        if self.tail == self.head:
            return None
        v = self.buf[self.tail & self.mask]
        self.tail += 1
        return v

    def __len__(self) -> int:
        return self.head - self.tail


# ── the cooler ───────────────────────────────────────────────────────────────

@dataclass
class KeyCooler:
    layout: str
    space_u: float = NOMINAL_SPACE_U
    keys: list[Key] = field(init=False)
    keymap: Keymap = field(init=False)
    ring: SpscRing = field(init=False)
    active: set[int] = field(init=False, default_factory=set)
    pending: list[int] = field(init=False, default_factory=list)
    shift_down: bool = field(init=False, default=False)
    events_total: int = field(init=False, default=0)

    def __post_init__(self) -> None:
        self.keys = LAYOUTS[self.layout](self.space_u)
        self.keymap = Keymap.build(self.keys)
        self.ring = SpscRing()
        self.by_sc = {k.scancode: k for k in self.keys}

    # geometry / capacity
    @property
    def width_u(self) -> float:
        return max(sum(k.width_u for k in self.keys if k.row == r) for r in range(5))

    @property
    def face_area_u2(self) -> float:
        return sum(k.area_u2 for k in self.keys)

    def cell_capacity_kw(self, k: Key) -> float:
        return k.area_u2 * U_M * U_M * Q_FACE_KW_M2

    def cell_fan_kw(self, k: Key) -> float:
        return self.cell_capacity_kw(k) * FAN_FRACTION * k.area_u2 ** -0.15   # bigger fan, better efficiency

    def alphabet_keys(self) -> list[Key]:
        out = []
        for ch in COOLING_ALPHABET:
            r = self.keymap.reverse_map[ord(ch)]
            out.append(self.by_sc[r & 0x7F])
        return out

    @property
    def capacity_kw(self) -> float:
        return sum(self.cell_capacity_kw(self.by_sc[sc]) for sc in self.active if sc != LSHIFT)

    @property
    def fan_kw(self) -> float:
        return sum(self.cell_fan_kw(self.by_sc[sc]) for sc in self.active if sc != LSHIFT)

    @property
    def design_capacity_kw(self) -> float:
        return sum(self.cell_capacity_kw(k) for k in self.alphabet_keys())

    # control: characters → scancode events (keyboard side)
    def press(self, ch: str) -> None:
        r = self.keymap.reverse_map[ord(ch.encode("latin-1"))]
        if not r:
            raise KeyError(f"{ch!r} is not on the {self.layout} cooler")
        sc = r & 0x7F
        if r & 0x80:
            self.pending += [LSHIFT, sc, LSHIFT | BREAK]
        else:
            self.pending.append(sc)

    def release(self, ch: str) -> None:
        r = self.keymap.reverse_map[ord(ch.encode("latin-1"))]
        self.pending.append((r & 0x7F) | BREAK)

    def top_half(self) -> int:
        """Move pending events into the ring until it is full."""
        n = 0
        while self.pending and self.ring.push(self.pending[0]):
            self.pending.pop(0)
            n += 1
        return n

    def bottom_half(self, budget: int) -> int:
        """Pop up to `budget` events, translate via the active SoA table, switch cells."""
        n = 0
        normal, shift = self.keymap.normal_map, self.keymap.shift_map
        while n < budget:
            v = self.ring.pop()
            if v is None:
                break
            n += 1
            sc, brk = v & 0xFF, v & BREAK
            if sc == LSHIFT:
                self.shift_down = not brk
                continue
            ch = (shift if self.shift_down else normal)[sc]
            if not ch:
                continue
            if brk:
                self.active.discard(sc)
            else:
                self.active.add(sc)
        self.events_total += n
        return n

    def set_target(self, capacity_kw: float) -> None:
        """Choose the shortest alphabet prefix that meets the target and queue the changes."""
        want, total = set(), 0.0
        for ch, k in zip(COOLING_ALPHABET, self.alphabet_keys()):
            if total >= capacity_kw:
                break
            want.add((ch, k.scancode))
            total += self.cell_capacity_kw(k)
        want_sc = {sc for _, sc in want}
        queued_on = {v for v in self.pending if not v & BREAK}
        for ch, sc in sorted(want, key=lambda t: COOLING_ALPHABET.index(t[0])):
            if sc not in self.active and sc not in queued_on:
                self.press(ch)
        for ch, k in zip(COOLING_ALPHABET, self.alphabet_keys()):
            if k.scancode in self.active and k.scancode not in want_sc and (k.scancode | BREAK) not in self.pending:
                self.release(ch)


# ── benchmark ────────────────────────────────────────────────────────────────

def bench_row(layout: str, space_u: float, events_per_tick: int = 16) -> dict:
    c = KeyCooler(layout, space_u)
    for ch in COOLING_ALPHABET:
        c.press(ch)
    events = len(c.pending)
    ticks = 0
    while c.pending or len(c.ring):
        c.top_half()
        c.bottom_half(events_per_tick)
        ticks += 1
    keymap_b, ring_b = c.keymap.nbytes, c.ring.nbytes
    return {
        "layout": layout, "space_u": space_u, "space_ratio": round(space_u / NOMINAL_SPACE_U, 3),
        "keys": len(c.keys), "keymap_bytes": keymap_b, "ring_bytes": ring_b,
        "cache_lines": (keymap_b + ring_b) // CACHE_LINE,
        "board_m": [round(c.width_u * U_M, 2), round(5 * U_M, 2)],
        "face_m2": round(c.face_area_u2 * U_M * U_M, 2),
        "usable_m2": round(sum(k.area_u2 for k in c.alphabet_keys()) * U_M * U_M, 2),
        "capacity_kw": round(c.capacity_kw, 1), "fan_kw": round(c.fan_kw, 2),
        "eer": round(c.capacity_kw / c.fan_kw, 1),
        "kw_per_byte": round(c.capacity_kw / (keymap_b + ring_b), 3),
        "events_full_on": events, "ticks_full_on": ticks,
    }


def measure_ns_per_event(layout: str, rounds: int = 200) -> float:
    """Wall-clock cost of top+bottom half per event in this Python process (machine-dependent)."""
    c = KeyCooler(layout)
    t0, n = time.perf_counter(), 0
    for _ in range(rounds):
        for ch in COOLING_ALPHABET:
            c.press(ch)
        for ch in COOLING_ALPHABET:
            c.release(ch)
        while c.pending or len(c.ring):
            c.top_half()
            n += c.bottom_half(RING_SIZE)
    return (time.perf_counter() - t0) / n * 1e9


def benchmark(space_values: tuple = (4.0, 5.0, 6.25, 7.0)) -> list[dict]:
    return [bench_row(layout, s) for s in space_values for layout in LAYOUTS]


def ceil_div(a: int, b: int) -> int:
    return -(-a // b) if b else math.inf
