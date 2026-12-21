"""The in-game "notebook" item: a chained ledger of economy events (notebook/1).

The city sandbox's four districts are the four tables 東 南 西 北. Each entry
is one economy event:
    buy / sell   item × qty at price_jpy each (cash moves the other way)
    fare         a ride paid by the actor (car-nav legs)
    fuel / toll  running costs
    move         a district change, no cash
Every entry carries h = sha256(previous h + canonical event), so editing or
dropping a line breaks the chain from that line on (`verify`). The same file
is what a Kaggle notebook writes, so the in-game "notebook replay" screen and
a Kaggle run replay identically (`replay`).
"""

from __future__ import annotations

import csv
import hashlib
import io
import json
from typing import Iterator

FORMAT = "notebook/1"
DISTRICTS = ("東", "南", "西", "北")
KINDS = ("buy", "sell", "fare", "fuel", "toll", "move")
GENESIS = "0" * 64
CSV_COLS = ("seq", "t", "kind", "actor", "district", "item", "qty", "price_jpy", "leg", "cash_delta", "h")


class NotebookError(ValueError):
    pass


def _canon(ev: dict) -> bytes:
    return json.dumps(ev, ensure_ascii=False, separators=(",", ":"), sort_keys=True).encode()


def _check(ev: dict, i: int) -> dict:
    p = f"entries[{i}]"
    if ev.get("kind") not in KINDS:
        raise NotebookError(f"{p}: kind must be one of {', '.join(KINDS)}")
    if ev.get("district") not in DISTRICTS:
        raise NotebookError(f"{p}: district must be one of {''.join(DISTRICTS)}")
    if not isinstance(ev.get("actor"), str) or not ev["actor"].strip():
        raise NotebookError(f"{p}: actor required")
    if not isinstance(ev.get("t"), (int, float)) or ev["t"] < 0:
        raise NotebookError(f"{p}: t must be seconds >= 0")
    qty, price = ev.get("qty", 1), ev.get("price_jpy", 0)
    if not isinstance(qty, int) or qty < 1 or not isinstance(price, int) or price < 0:
        raise NotebookError(f"{p}: qty >= 1 and price_jpy >= 0 must be integers")
    if ev["kind"] in ("buy", "sell") and not ev.get("item"):
        raise NotebookError(f"{p}: {ev['kind']} needs an item")
    if ev["kind"] == "move" and price:
        raise NotebookError(f"{p}: move carries no price")
    allowed = {"t", "kind", "actor", "district", "item", "qty", "price_jpy", "leg"}
    extra = set(ev) - allowed
    if extra:
        raise NotebookError(f"{p}: unknown fields {', '.join(sorted(extra))}")
    return {k: ev[k] for k in sorted(ev)}


def cash_delta(ev: dict) -> int:
    total = ev.get("qty", 1) * ev.get("price_jpy", 0)
    return total if ev["kind"] == "sell" else (0 if ev["kind"] == "move" else -total)


class Notebook:
    def __init__(self, title: str = "notebook"):
        self.title = title
        self.entries: list[dict] = []

    @property
    def head(self) -> str:
        return self.entries[-1]["h"] if self.entries else GENESIS

    def record(self, **ev) -> dict:
        clean = _check(ev, len(self.entries))
        if self.entries and clean["t"] < self.entries[-1]["event"]["t"]:
            raise NotebookError("events must be recorded in time order")
        h = hashlib.sha256(self.head.encode() + _canon(clean)).hexdigest()
        entry = {"seq": len(self.entries), "event": clean, "h": h}
        self.entries.append(entry)
        return entry

    def to_doc(self) -> dict:
        return {"format": FORMAT, "title": self.title, "entries": self.entries, "head": self.head}

    def to_csv(self) -> str:
        buf = io.StringIO()
        w = csv.writer(buf, lineterminator="\n")
        w.writerow(CSV_COLS)
        for e in self.entries:
            ev = e["event"]
            w.writerow([e["seq"], ev["t"], ev["kind"], ev["actor"], ev["district"], ev.get("item", ""),
                        ev.get("qty", 1), ev.get("price_jpy", 0), ev.get("leg", ""), cash_delta(ev), e["h"]])
        return "﻿" + buf.getvalue()


def verify(doc: dict) -> int:
    """Checks the chain; returns the number of entries. Raises at the first broken line."""
    if doc.get("format") != FORMAT:
        raise NotebookError(f"not a {FORMAT} document")
    head = GENESIS
    for i, e in enumerate(doc.get("entries", [])):
        if e.get("seq") != i:
            raise NotebookError(f"entries[{i}]: sequence broken")
        clean = _check(e.get("event", {}), i)
        if hashlib.sha256(head.encode() + _canon(clean)).hexdigest() != e.get("h"):
            raise NotebookError(f"entries[{i}]: chain broken (edited, reordered or dropped before here)")
        head = e["h"]
    if doc.get("head", head) != head:
        raise NotebookError("head does not match the last entry")
    return len(doc.get("entries", []))


def replay(doc: dict) -> Iterator[dict]:
    """State after each entry: cash per actor, stock per actor, spend per district, where each actor is."""
    verify(doc)
    cash: dict[str, int] = {}
    stock: dict[str, dict[str, int]] = {}
    district: dict[str, int] = {d: 0 for d in DISTRICTS}
    where: dict[str, str] = {}
    for e in doc["entries"]:
        ev = e["event"]
        a, d = ev["actor"], cash_delta(ev)
        cash[a] = cash.get(a, 0) + d
        if ev["kind"] in ("buy", "sell"):
            s = stock.setdefault(a, {})
            s[ev["item"]] = s.get(ev["item"], 0) + (ev.get("qty", 1) if ev["kind"] == "buy" else -ev.get("qty", 1))
        if d < 0:
            district[ev["district"]] += -d
        where[a] = ev["district"]
        yield {"seq": e["seq"], "t": ev["t"], "kind": ev["kind"], "actor": a, "cash_delta": d,
               "cash": dict(cash), "stock": {k: dict(v) for k, v in stock.items()},
               "spend_by_district": dict(district), "where": dict(where)}


def sample() -> Notebook:
    """A short drive through the four districts (illustrative, made-up amounts)."""
    nb = Notebook("サンプル: 4 区画ドライブ")
    nb.record(t=0, kind="buy", actor="driver", district="東", item="coffee", qty=2, price_jpy=180)
    nb.record(t=40, kind="fare", actor="driver", district="東", price_jpy=500, leg="L1")
    nb.record(t=95, kind="move", actor="driver", district="南", leg="L1")
    nb.record(t=120, kind="toll", actor="driver", district="南", price_jpy=300, leg="L2")
    nb.record(t=180, kind="sell", actor="driver", district="西", item="coffee", qty=1, price_jpy=250)
    nb.record(t=240, kind="fuel", actor="driver", district="北", price_jpy=2400, leg="L3")
    return nb
