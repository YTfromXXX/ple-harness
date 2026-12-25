"""Unified input schema ``ppcinput/1`` for IQ Par and QPU Pop Pass.

One JSON document, from any input device (file, CLI, form, sensor), feeds both
games. ``validate()`` checks it and returns a normalised copy; every problem is
reported at once with its JSON path, so a form can mark each bad field.

    {
      "schema": "ppcinput/1",
      "source":   {"device": "file|cli|form|sensor", ...free fields},
      "iqpar": {                                       optional
        "pattern":   "<id of a crew pattern in data/iq_par>",   optional
        "scorecard": [{"hole", "field", "task_ja", "par", "strokes"}]
      },
      "qpu_pass": {                                    optional
        "round": 1,
        "seats": [{"seat", "backend", "status", "game_qubits"?, "price_jpy"?}]
      }
    }

At least one of ``iqpar`` / ``qpu_pass`` is required.

Normalisation adds:
    scorecard rows  ``diff`` (strokes - par) and ``label`` (Albatross .. Double Bogey+),
                    plus totals.
    seats           the published ``processor`` / ``qubits`` from data/qpu; a game-loop
                    value that differs stays as ``game_qubits`` with ``qubits_override``;
                    ``pass_kind`` is ``memorial`` for a retired backend, else ``admit``.

``ad_view()`` gives the fields an ad or a QPU list may print: published values
only, never ``game_qubits``.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

SCHEMA = "ppcinput/1"
DATA = Path(__file__).resolve().parent / "data"
DEVICES = ("file", "cli", "form", "sensor")
FIELDS = ("structure", "civil", "electrical", "mechanical")
STATUSES = ("verify", "active", "retired")
SEAT_IDS = tuple("ABCDEFGHIJKLMNOP")
HOLE_LABELS = {-3: "Albatross", -2: "Eagle", -1: "Birdie", 0: "Par", 1: "Bogey"}


class InputError(ValueError):
    """Raised with every problem found; ``errors`` lists ``(path, message)``."""

    def __init__(self, errors: list[tuple[str, str]]):
        self.errors = errors
        super().__init__("; ".join(f"{p}: {m}" for p, m in errors))


def published_backends(data_dir: Path = DATA) -> dict[str, dict]:
    doc = json.loads((Path(data_dir) / "qpu" / "00_backends.json").read_text(encoding="utf-8"))
    return doc["backends"]


def pattern_ids(data_dir: Path = DATA) -> list[str]:
    out = []
    for p in sorted((Path(data_dir) / "iq_par").glob("1*.json")):
        out.append(json.loads(p.read_text(encoding="utf-8"))["id"])
    return out


def hole_label(strokes: int, par: int) -> str:
    d = strokes - par
    if d <= -3:
        return "Albatross"
    if d >= 2:
        return "Double Bogey+"
    return HOLE_LABELS[d]


def _int(v: Any, path: str, errors: list, lo: int | None = None, hi: int | None = None) -> int | None:
    if isinstance(v, bool) or not isinstance(v, int):
        errors.append((path, f"must be an integer, got {v!r}"))
        return None
    if (lo is not None and v < lo) or (hi is not None and v > hi):
        errors.append((path, f"must be in [{lo}, {hi}], got {v}"))
        return None
    return v


def _unknown(obj: dict, allowed: set, path: str, errors: list) -> None:
    for k in sorted(set(obj) - allowed):
        errors.append((f"{path}/{k}", "unknown field"))


def _scorecard(block: dict, errors: list, data_dir: Path) -> dict:
    _unknown(block, {"pattern", "scorecard"}, "/iqpar", errors)
    out: dict[str, Any] = {}
    if "pattern" in block:
        ids = pattern_ids(data_dir)
        if block["pattern"] not in ids:
            errors.append(("/iqpar/pattern", f"unknown pattern {block['pattern']!r}; known: {', '.join(ids)}"))
        out["pattern"] = block["pattern"]
    rows = block.get("scorecard")
    if not isinstance(rows, list) or not rows:
        errors.append(("/iqpar/scorecard", "must be a non-empty list"))
        return out
    seen, norm = set(), []
    for i, r in enumerate(rows):
        p = f"/iqpar/scorecard/{i}"
        if not isinstance(r, dict):
            errors.append((p, "must be an object"))
            continue
        _unknown(r, {"hole", "field", "task_ja", "par", "strokes"}, p, errors)
        hole = _int(r.get("hole"), p + "/hole", errors, 1, 18)
        if hole is not None:
            if hole in seen:
                errors.append((p + "/hole", f"duplicate hole {hole}"))
            seen.add(hole)
        if r.get("field") not in FIELDS:
            errors.append((p + "/field", f"must be one of {', '.join(FIELDS)}"))
        task = r.get("task_ja")
        if not isinstance(task, str) or not task.strip():
            errors.append((p + "/task_ja", "must be a non-empty string"))
        par = _int(r.get("par"), p + "/par", errors, 3, 6)
        strokes = _int(r.get("strokes"), p + "/strokes", errors, 1, 20)
        if None not in (hole, par, strokes):
            norm.append({"hole": hole, "field": r["field"], "task_ja": task, "par": par,
                         "strokes": strokes, "diff": strokes - par, "label": hole_label(strokes, par)})
    norm.sort(key=lambda x: x["hole"])
    out["scorecard"] = norm
    out["total"] = {"par": sum(x["par"] for x in norm), "strokes": sum(x["strokes"] for x in norm)}
    out["total"]["diff"] = out["total"]["strokes"] - out["total"]["par"]
    return out


def _seats(block: dict, errors: list, data_dir: Path) -> dict:
    _unknown(block, {"round", "seats"}, "/qpu_pass", errors)
    out: dict[str, Any] = {"round": _int(block.get("round", 1), "/qpu_pass/round", errors, 1, 99)}
    rows = block.get("seats")
    if not isinstance(rows, list) or not rows:
        errors.append(("/qpu_pass/seats", "must be a non-empty list"))
        return out
    published = published_backends(data_dir)
    seen_seat, seen_backend, norm = set(), set(), []
    for i, s in enumerate(rows):
        p = f"/qpu_pass/seats/{i}"
        if not isinstance(s, dict):
            errors.append((p, "must be an object"))
            continue
        _unknown(s, {"seat", "backend", "status", "game_qubits", "price_jpy"}, p, errors)
        ok = True
        if s.get("seat") not in SEAT_IDS:
            errors.append((p + "/seat", "must be a letter A-P")); ok = False
        elif s["seat"] in seen_seat:
            errors.append((p + "/seat", f"duplicate seat {s['seat']}")); ok = False
        seen_seat.add(s.get("seat"))
        b = s.get("backend")
        if b not in published:
            errors.append((p + "/backend", f"unknown backend {b!r}; add it to data/qpu first")); ok = False
        elif b in seen_backend:
            errors.append((p + "/backend", f"{b} already has a seat")); ok = False
        seen_backend.add(b)
        status = s.get("status", "verify")
        if status not in STATUSES:
            errors.append((p + "/status", f"must be one of {', '.join(STATUSES)}")); ok = False
        game = s.get("game_qubits")
        if game is not None and _int(game, p + "/game_qubits", errors, 1, 100000) is None:
            ok = False
        price = s.get("price_jpy")
        if price is not None and _int(price, p + "/price_jpy", errors, 0) is None:
            ok = False
        if not ok:
            continue
        pub = published[b]
        override = game is not None and game != pub["qubits"]
        norm.append({"seat": s["seat"], "backend": b, "processor": pub["processor"], "qubits": pub["qubits"],
                     "game_qubits": game if override else None, "qubits_override": override,
                     "status": status, "pass_kind": "memorial" if status == "retired" else "admit",
                     "price_jpy": price})
    norm.sort(key=lambda x: x["seat"])
    out["seats"] = norm
    return out


def validate(doc: Any, data_dir: Path = DATA) -> dict:
    """Checks a ``ppcinput/1`` document and returns its normalised form.

    Raises:
      InputError: listing every problem found.
    """
    errors: list[tuple[str, str]] = []
    if not isinstance(doc, dict):
        raise InputError([("", "document must be a JSON object")])
    if doc.get("schema") != SCHEMA:
        errors.append(("/schema", f"must be {SCHEMA!r}"))
    _unknown(doc, {"schema", "source", "iqpar", "qpu_pass"}, "", errors)
    source = doc.get("source") or {}
    if not isinstance(source, dict) or source.get("device") not in DEVICES:
        errors.append(("/source/device", f"must be one of {', '.join(DEVICES)}"))
    out: dict[str, Any] = {"schema": SCHEMA, "source": source if isinstance(source, dict) else {}}
    if "iqpar" not in doc and "qpu_pass" not in doc:
        errors.append(("", "needs iqpar, qpu_pass or both"))
    for key, fn in (("iqpar", _scorecard), ("qpu_pass", _seats)):
        if key in doc:
            if isinstance(doc[key], dict):
                out[key] = fn(doc[key], errors, data_dir)
            else:
                errors.append((f"/{key}", "must be an object"))
    if errors:
        raise InputError(errors)
    return out


def load(path: str | Path, data_dir: Path = DATA) -> dict:
    try:
        doc = json.loads(Path(path).read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        raise InputError([("", f"not valid JSON: {e}")]) from e
    return validate(doc, data_dir)


AD_SEAT_FIELDS = ("seat", "backend", "processor", "qubits", "status", "pass_kind", "price_jpy")


def ad_view(normalised: dict) -> dict:
    """Fields an ad or public QPU list may print: published values only."""
    out: dict[str, Any] = {}
    if "iqpar" in normalised:
        out["iqpar"] = {k: normalised["iqpar"][k] for k in ("scorecard", "total") if k in normalised["iqpar"]}
    if "qpu_pass" in normalised:
        q = normalised["qpu_pass"]
        out["qpu_pass"] = {"round": q.get("round"),
                           "seats": [{k: s[k] for k in AD_SEAT_FIELDS} for s in q.get("seats", [])]}
    return out


def to_raw(normalised: dict) -> dict:
    """The raw ``ppcinput/1`` document a normalised one came from.

    Drops every derived field (diff, label, total, processor, qubits,
    pass_kind, qubits_override) so ``validate(to_raw(validate(d)))`` equals
    ``validate(d)``. Only a game value that differed from the published count
    survives, as ``game_qubits``.
    """
    out: dict[str, Any] = {"schema": SCHEMA, "source": dict(normalised.get("source") or {})}
    if "iqpar" in normalised:
        q = normalised["iqpar"]
        block: dict[str, Any] = {"scorecard": [{k: h[k] for k in ("hole", "field", "task_ja", "par", "strokes")}
                                               for h in q.get("scorecard", [])]}
        if "pattern" in q:
            block["pattern"] = q["pattern"]
        out["iqpar"] = block
    if "qpu_pass" in normalised:
        q = normalised["qpu_pass"]
        seats = []
        for s in q.get("seats", []):
            raw = {"seat": s["seat"], "backend": s["backend"], "status": s["status"]}
            if s.get("game_qubits") is not None:
                raw["game_qubits"] = s["game_qubits"]
            if s.get("price_jpy") is not None:
                raw["price_jpy"] = s["price_jpy"]
            seats.append(raw)
        out["qpu_pass"] = {"round": q.get("round", 1), "seats": seats}
    return out
