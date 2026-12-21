"""Live check: reconcile Pop Pass seats with a real backend list.

The live list comes from ``cure ibm-setup --verify --snapshot FILE`` run
wherever the IBM token lives (a PC, Colab). That ``qpusnapshot/1`` file holds
only backend names, qubit counts, queue and the operational flag, so it can be
brought here, shared and committed. The token and instance never are.

For each seat:
    listed + operational      -> active
    listed + not operational  -> stays verify ("maintenance")
    not listed                -> stays verify ("not_listed"); a backend missing
                                 from ONE instance's list may only be outside
                                 its plan, so it becomes retired only with
                                 ``retire_missing=True``
    live qubits != published  -> "registry_mismatch": fix data/qpu (and
                                 cure_initial) after checking the public spec
Live backends with no seat are reported as ROUND 02 candidates.
"""

from __future__ import annotations

import copy
import json
from pathlib import Path

from ppc_sdk.inputs import published_backends

SNAPSHOT = "qpusnapshot/1"


class SnapshotError(ValueError):
    pass


def load_snapshot(path: str | Path) -> dict:
    try:
        doc = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as e:
        raise SnapshotError(f"cannot read snapshot: {e}") from e
    return check_snapshot(doc)


def check_snapshot(doc: dict) -> dict:
    if not isinstance(doc, dict) or doc.get("format") != SNAPSHOT:
        raise SnapshotError(f"not a {SNAPSHOT} file (make one with: cure ibm-setup --verify --snapshot FILE)")
    if "instance" in doc or "token" in doc:
        raise SnapshotError("snapshot carries an instance or token; regenerate it with --snapshot")
    rows = doc.get("qpu_backends")
    if not isinstance(rows, list):
        raise SnapshotError("qpu_backends must be a list")
    for i, r in enumerate(rows):
        if not isinstance(r, dict) or not isinstance(r.get("name"), str):
            raise SnapshotError(f"qpu_backends/{i}: needs a name")
    return doc


def reconcile(raw_input: dict, snap: dict, retire_missing: bool = False) -> dict:
    """Returns the report and an updated copy of the raw ``ppcinput/1`` document."""
    live = {r["name"]: r for r in snap["qpu_backends"]}
    published = published_backends()
    updated = copy.deepcopy(raw_input)
    seats = updated.get("qpu_pass", {}).get("seats", [])
    report, seated = [], set()
    for s in seats:
        b = s.get("backend")
        seated.add(b)
        r = live.get(b)
        before = s.get("status", "verify")
        pub = published.get(b, {}).get("qubits")
        row = {"seat": s.get("seat"), "backend": b, "before": before, "published_qubits": pub,
               "live_qubits": r.get("qubits") if r else None, "queue": r.get("queue") if r else None}
        if r is None:
            row["finding"] = "not_listed"
            after = "retired" if retire_missing else before
        elif r.get("operational") is False:
            row["finding"] = "maintenance"
            after = "verify"
        else:
            row["finding"] = "operational"
            after = "active"
        if r and isinstance(r.get("qubits"), int) and pub is not None and r["qubits"] != pub:
            row["registry_mismatch"] = True
        row["after"] = after
        s["status"] = after
        report.append(row)
    candidates = sorted(n for n in live if n not in seated)
    updated.setdefault("source", {})["live_check"] = {"snapshot_taken_at": snap.get("taken_at"),
                                                      "retire_missing": retire_missing}
    return {"seats": report, "round_02_candidates": candidates,
            "unregistered": [n for n in candidates if n not in published],
            "taken_at": snap.get("taken_at"), "updated": updated}
