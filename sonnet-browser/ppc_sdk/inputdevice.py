"""Input devices for ``ppcinput/1``: the four-table roulette.

Picture a caddie watching four mahjong tables. Each table plays its turn in
order (East, South, West, North) and discards one tile; the tiles drop into a
roulette that collects them, and when the roulette has a full set it deals one
``ppcinput/1`` document.

    table   East / South / West / North
            IQ Par:        structure / civil / electrical / mechanical (one hole each)
            QPU Pop Pass:  seats A / B / C / D
    discard one entry (a scorecard hole or a seat), from any device
    caddie  checks each discard the moment it lands, through the same rules as
            ``inputs.validate``, and names the table at fault
    deal    the collected discards as one validated document

Every input device (CLI prompts, the ticket form, a file, a sensor) only
produces discards, so they all share one set of rules. A discard out of turn
waits in the roulette until its table's turn; a table may discard again to
replace its tile before the deal.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable

from ppc_sdk import inputs

WINDS = ("東", "南", "西", "北")
IQPAR_TABLES = inputs.FIELDS  # structure, civil, electrical, mechanical
PASS_TABLES = ("A", "B", "C", "D")


@dataclass
class Discard:
    """One entry from one table."""

    table: str
    tile: dict


@dataclass
class Roulette:
    """Collects one discard per table, in turn order, and deals a document."""

    game: str  # "iqpar" or "qpu_pass"
    tables: tuple[str, ...]
    collected: dict[str, dict] = field(default_factory=dict)
    turn: int = 0

    def __post_init__(self):
        if self.game not in ("iqpar", "qpu_pass"):
            raise ValueError(f"unknown game {self.game!r}")

    @classmethod
    def for_game(cls, game: str) -> "Roulette":
        return cls(game, IQPAR_TABLES if game == "iqpar" else PASS_TABLES)

    @property
    def current(self) -> str | None:
        for i in range(len(self.tables)):
            t = self.tables[(self.turn + i) % len(self.tables)]
            if t not in self.collected:
                return t
        return None

    def wind(self, table: str) -> str:
        return WINDS[self.tables.index(table) % len(WINDS)]

    def caddie(self, d: Discard) -> list[str]:
        """Checks one discard alone; returns messages, empty when it is fine."""
        if d.table not in self.tables:
            return [f"unknown table {d.table!r}"]
        # alongside the tiles already in the roulette, so clashes between
        # tables (two seats on one QPU) are caught at the discard
        others = {t: v for t, v in self.collected.items() if t != d.table}
        doc = self._doc({**others, d.table: d.tile})
        try:
            inputs.validate(doc)
        except inputs.InputError as e:
            return [f"{p.rsplit('/', 1)[-1]}: {m}" for p, m in e.errors]
        return []

    def discard(self, d: Discard) -> list[str]:
        """Takes a discard; returns the caddie's messages (kept only if empty)."""
        problems = self.caddie(d)
        if not problems:
            self.collected[d.table] = d.tile
            if d.table == self.tables[self.turn % len(self.tables)]:
                self.turn += 1
        return problems

    @property
    def full(self) -> bool:
        return all(t in self.collected for t in self.tables)

    def deal(self, device: str, extra: dict | None = None) -> dict:
        """Returns the validated, normalised ``ppcinput/1`` document."""
        if not self.full:
            raise inputs.InputError([("", f"tables still to discard: {', '.join(t for t in self.tables if t not in self.collected)}")])
        return inputs.validate(self._doc(self.collected, device=device, extra=extra))

    def raw(self, device: str, extra: dict | None = None) -> dict:
        return self._doc(self.collected, device=device, extra=extra)

    def _doc(self, tiles: dict[str, dict], device: str = "cli",
             extra: dict | None = None) -> dict:
        extra = extra or {}
        if self.game == "iqpar":
            rows = []
            for t in self.tables:
                if t in tiles:
                    rows.append({"hole": self.tables.index(t) + 1, "field": t, **tiles[t]})
            block = {"scorecard": rows, **extra}
        else:
            seats = [{"seat": t, **tiles[t]} for t in self.tables if t in tiles]
            block = {"round": 1, "seats": seats, **extra}
        return {"schema": inputs.SCHEMA, "source": {"device": device}, self.game: block}


Ask = Callable[[str], str]


def _ask_int(ask: Ask, prompt: str, default: int | None = None) -> int | None:
    raw = ask(prompt + (f" [{default}]" if default is not None else "") + ": ").strip()
    if not raw:
        return default
    try:
        return int(raw)
    except ValueError:
        return None


def prompt_iqpar(ask: Ask, say: Callable[[str], None]) -> Roulette:
    """CLI device: one hole per table, re-asking a table until the caddie passes it."""
    r = Roulette.for_game("iqpar")
    while (t := r.current) is not None:
        say(f"── {r.wind(t)}卓  {t}  (HOLE {r.tables.index(t) + 1})")
        tile: dict[str, Any] = {
            "task_ja": ask("  課題: ").strip(),
            "par": _ask_int(ask, "  PAR (3-6)", 4),
            "strokes": _ask_int(ask, "  打数"),
        }
        for msg in r.discard(Discard(t, tile)):
            say(f"  ✗ キャディ: {msg}")
    return r


def prompt_pass(ask: Ask, say: Callable[[str], None], backends: list[str]) -> Roulette:
    """CLI device: one seat per table; blank game qubits means none."""
    r = Roulette.for_game("qpu_pass")
    say("  QPU: " + ", ".join(f"{i + 1}={b}" for i, b in enumerate(backends)))
    while (t := r.current) is not None:
        say(f"── {r.wind(t)}卓  SEAT {t}")
        pick = _ask_int(ask, "  QPU 番号")
        backend = backends[pick - 1] if pick and 1 <= pick <= len(backends) else f"#{pick}"
        status = ask("  状態 verify/active/retired [verify]: ").strip() or "verify"
        tile: dict[str, Any] = {"backend": backend, "status": status}
        game = _ask_int(ask, "  ゲーム設定 qubit（なしは空欄）")
        if game is not None:
            tile["game_qubits"] = game
        for msg in r.discard(Discard(t, tile)):
            say(f"  ✗ キャディ: {msg}")
    return r
