"""Apply codes to the 8-slot command wheel, and record / replay actions.

apply_codes() is the only thing that turns a code block into game state.
It checks every line against the item catalog (item exists, action exists,
parameter in range, slot 0–7, BIND only on a slot holding that item) and
either applies the whole block or raises CodeError and changes nothing.

ActionRecorder keeps a SHA-256 hash chain of what players actually did, so
a replay can be verified before it is shown or shared.
"""

from __future__ import annotations

import copy
import hashlib
import json
from dataclasses import asdict, dataclass, field

from ppc_sdk.codes import CodeError, CodeLine, Op, Phase
from ppc_sdk.items import ItemCatalog

WHEEL_SLOTS = 8


@dataclass
class Slot:
    item_id: str | None = None
    action_id: str | None = None
    params: dict[str, int] = field(default_factory=dict)


@dataclass
class CommandWheel:
    slots: list[Slot] = field(default_factory=lambda: [Slot() for _ in range(WHEEL_SLOTS)])

    def to_dict(self) -> dict:
        return {"slots": [asdict(s) for s in self.slots]}


@dataclass
class ApplyResult:
    wheel: CommandWheel
    events: list[int]
    skipped_lines: list[int]  # 1-based line numbers skipped by IF_PHASE


def _slot(value: int, line_no: int) -> int:
    if not 0 <= value < WHEEL_SLOTS:
        raise CodeError(f"slot {value} out of range 0..{WHEEL_SLOTS - 1}", line_no)
    return value


def apply_codes(
    lines: list[CodeLine],
    catalog: ItemCatalog,
    phase: Phase,
    wheel: CommandWheel | None = None,
) -> ApplyResult:
    """Apply a parsed code block. All-or-nothing: on error the input wheel is untouched."""
    work = copy.deepcopy(wheel) if wheel is not None else CommandWheel()
    events: list[int] = []
    skipped: list[int] = []
    skip_next = False

    for no, line in enumerate(lines, start=1):
        if skip_next:
            skipped.append(no)
            skip_next = False
            continue

        if line.op is Op.IF_PHASE:
            try:
                wanted = Phase(line.value)
            except ValueError:
                raise CodeError(f"unknown phase {line.value}", no) from None
            skip_next = wanted is not phase
            continue

        if line.op is Op.STORY_EVENT:
            events.append(line.value)
            continue

        try:
            item = catalog.by_index(line.item)
        except KeyError as exc:
            raise CodeError(str(exc.args[0]), no) from None

        if line.op is Op.GIVE_ITEM:
            work.slots[_slot(line.value, no)] = Slot(item_id=item.item_id)

        elif line.op is Op.BIND_ACTION:
            slot = work.slots[_slot(line.value, no)]
            if slot.item_id != item.item_id:
                raise CodeError(f"slot {line.value} does not hold {item.item_id}", no)
            try:
                action = item.action(line.action)
            except KeyError as exc:
                raise CodeError(str(exc.args[0]), no) from None
            slot.action_id = action.action_id
            slot.params = {p.name: p.default for p in action.params}

        elif line.op is Op.SET_PARAM:
            try:
                action = item.action(line.action)
            except KeyError as exc:
                raise CodeError(str(exc.args[0]), no) from None
            p_index, value = line.value >> 24, line.value & 0xFFFFFF
            if p_index >= len(action.params):
                raise CodeError(f"{action.action_id} has no param #{p_index}", no)
            spec = action.params[p_index]
            if not spec.minimum <= value <= spec.maximum:
                raise CodeError(
                    f"{action.action_id}.{spec.name}={value} outside {spec.minimum}..{spec.maximum}", no
                )
            targets = [s for s in work.slots if s.item_id == item.item_id and s.action_id == action.action_id]
            if not targets:
                raise CodeError(f"no slot has {item.item_id}.{action.action_id} bound", no)
            for s in targets:
                s.params[spec.name] = value

        else:  # pragma: no cover - parse() only yields known opcodes
            raise CodeError(f"opcode {line.op!r} not allowed here", no)

    return ApplyResult(wheel=work, events=events, skipped_lines=skipped)


# ── action replay ─────────────────────────────────────────────────────────────

GENESIS = "0" * 64


@dataclass(frozen=True)
class ReplayEntry:
    tick: int
    slot: int
    action_id: str
    params: dict
    prev_hash: str
    hash: str


def _entry_hash(prev_hash: str, tick: int, slot: int, action_id: str, params: dict) -> str:
    payload = json.dumps(
        {"prev": prev_hash, "tick": tick, "slot": slot, "action": action_id, "params": params},
        sort_keys=True, separators=(",", ":"),
    )
    return hashlib.sha256(payload.encode()).hexdigest()


class ActionRecorder:
    """Hash-chained log of actions fired from the wheel."""

    def __init__(self) -> None:
        self.entries: list[ReplayEntry] = []

    def record(self, tick: int, wheel: CommandWheel, slot: int) -> ReplayEntry:
        if not 0 <= slot < WHEEL_SLOTS:
            raise ValueError("slot out of range")
        s = wheel.slots[slot]
        if s.action_id is None:
            raise ValueError(f"slot {slot} has no bound action")
        if self.entries and tick < self.entries[-1].tick:
            raise ValueError("ticks must not go backwards")
        prev = self.entries[-1].hash if self.entries else GENESIS
        params = dict(s.params)
        entry = ReplayEntry(tick, slot, s.action_id, params, prev,
                            _entry_hash(prev, tick, slot, s.action_id, params))
        self.entries.append(entry)
        return entry

    def export(self) -> list[dict]:
        return [asdict(e) for e in self.entries]


def verify_replay(entries: list[dict]) -> list[ReplayEntry]:
    """Check the chain and return typed entries; raises ValueError if tampered."""
    prev = GENESIS
    out: list[ReplayEntry] = []
    for i, raw in enumerate(entries):
        e = ReplayEntry(**raw)
        if e.prev_hash != prev or e.hash != _entry_hash(prev, e.tick, e.slot, e.action_id, e.params):
            raise ValueError(f"replay entry {i} does not match the chain")
        out.append(e)
        prev = e.hash
    return out
