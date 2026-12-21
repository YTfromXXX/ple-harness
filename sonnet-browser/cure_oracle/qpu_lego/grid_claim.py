"""gridnode/1: a signed grid-node update whose label is a blinded commitment instead of a bare hash.

Replaces the design notes' `str_hash` (sha256 of a small label, invertible by a dictionary; see docs/papers/2026-12_hash_concealment.md).
The player commits to the label with 128 secret random bits and signs the claim with their own sigma2 key. The OS keeps public keys, the
commitment and a nonce ledger; it never sees the label or the blinder unless the player chooses to open the commitment. Numpy-free.
Signed bytes: b"gridnode/1 sigma2\\0" + canonical JSON of the claim without `sigma`.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import re
import secrets

from .exercise_claim import ClaimError, canon

FORMAT = "gridnode/1"
DOMAIN = b"gridnode/1 sigma2\x00"
COMMIT_DOMAIN = b"hashconceal/1 commit\x00"          # same construction as kaggle/lego_circuit/hash_conceal.py
BODY_KEYS = {"format", "game", "cell", "color", "commit", "merkle_root", "nonce", "iat"}
GAMES = {"SPIRAL_FAIRY": "G", "FAIRY_LIFE_GAME": "L"}
LABELS = {"S": ("SWEET", "FLOWERY", "FRUITY"), "R": ("SOUR", "CITRUS", "DAIRY"),
          "B": ("BITTER", "NUTTY", "VEGETAL"), "P": ("SPICY", "WARM", "SHARP")}
_HEX64, _COMMIT, _NONCE, _CELL = re.compile(r"^[0-9a-f]{64}$"), re.compile(r"^c1:[0-9a-f]{64}$"), re.compile(r"^[0-9a-f]{16,32}$"), re.compile(r"^([GL])_([0-7])_([0-5])$")
WINDOW = 600


def commit(label: str, r: bytes | None = None) -> tuple[str, bytes]:
    """Returns ("c1:<hex>", blinder). The blinder stays with the player."""
    r = r if r is not None else secrets.token_bytes(16)
    if len(r) < 16:
        raise ClaimError("blinder must be at least 128 bits")
    b = label.encode()
    return "c1:" + hashlib.sha256(COMMIT_DOMAIN + len(b).to_bytes(2, "big") + b + r).hexdigest(), r


def make(game: str, cell: str, color: str, commitment: str, merkle_root: str, iat: int, nonce: str | None = None) -> dict:
    return validate({"format": FORMAT, "game": game, "cell": cell, "color": color, "commit": commitment, "merkle_root": merkle_root,
                     "nonce": nonce or secrets.token_hex(8), "iat": iat})


def validate(c) -> dict:
    if not isinstance(c, dict) or not (set(c) == BODY_KEYS or set(c) == BODY_KEYS | {"sigma"}):
        raise ClaimError("claim must have exactly: " + ", ".join(sorted(BODY_KEYS)) + " (+ sigma)")
    if c["format"] != FORMAT or c["game"] not in GAMES or c["color"] not in LABELS:
        raise ClaimError("unknown format, game or colour letter")
    m = _CELL.match(c["cell"]) if isinstance(c["cell"], str) else None
    if not m or m.group(1) != GAMES[c["game"]]:
        raise ClaimError("cell is not on this game's 8x6 grid")
    if not (isinstance(c["commit"], str) and _COMMIT.match(c["commit"])):
        raise ClaimError("commit must be c1: + 64 hex (a bare label hash is not accepted)")
    if not (isinstance(c["merkle_root"], str) and _HEX64.match(c["merkle_root"])):
        raise ClaimError("merkle_root must be 64 hex")
    if not (isinstance(c["nonce"], str) and _NONCE.match(c["nonce"])):
        raise ClaimError("nonce must be 16..32 hex")
    if not (isinstance(c["iat"], int) and not isinstance(c["iat"], bool) and c["iat"] > 0):
        raise ClaimError("iat must be a positive integer")
    return c


def message(c: dict) -> bytes:
    return DOMAIN + canon({k: v for k, v in validate(c).items() if k != "sigma"})


def sign(c: dict, key) -> dict:
    from ppc_sdk import sigma2
    sig = sigma2.sign_bytes(key, message(c))
    return dict({k: v for k, v in c.items() if k != "sigma"}, sigma=f"{sigma2.PREFIX}:{sigma2._b64(key.public)}:{sigma2._b64(sig)}")


def verify(c: dict, trusted: set[str] | None = None) -> str:
    from ppc_sdk import sigma2
    try:
        pub, sig = sigma2.parse(c.get("sigma") if isinstance(c, dict) else None)
    except ValueError as e:
        raise ClaimError(str(e)) from None
    if not sigma2.verify_bytes(pub, sig, message(c)):
        raise ClaimError("signature does not match this claim")
    kid = sigma2.key_id(pub)
    if trusted is not None and kid not in trusted:
        raise ClaimError(f"key {kid} is not registered")
    return kid


def open_commit(c: dict, label: str, blinder: bytes) -> bool:
    """The player's voluntary reveal: the label must belong to the claim's colour letter and match the commitment."""
    validate(c)
    return label in LABELS[c["color"]] and len(blinder) >= 16 and hmac.compare_digest(commit(label, blinder)[0], c["commit"])


ZERO = "0" * 64


def _h(body: dict) -> str:
    return hashlib.sha256(canon(body)).hexdigest()


class Ledger:
    """Replay guard with a tamper-evident file.

    Each accepted claim is one JSON line {..., i, prev, h}: h = sha256(canonical body), prev = the previous line's h. Lines are fsynced before the nonce is
    consumed in memory, and the file is reloaded and chain-checked at start (a damaged line or a broken chain raises ClaimError: no partial replay guard).
    A nonce only matters while its claim could still pass the time window, so compact() moves older claims out of the live file into an immutable archive segment
    and starts the new live file with a checkpoint line holding the current node per cell. Archive segments plus the live file form one continuous chain.
    The file holds key ids, nonces, cells, commitments and roots only: no labels, blinders or signatures."""

    def __init__(self, clock, window: int = WINDOW, path=None, max_live: int = 10000):
        import threading
        from pathlib import Path
        self.clock, self.window, self.max_live, self.lock = clock, window, max_live, threading.Lock()
        self.path = Path(path) if path else None
        self.seen: set[tuple[str, str]] = set()
        self.nodes: dict[tuple[str, str], dict] = {}
        self.next_i, self.head, self.live = 0, ZERO, 0
        if self.path:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_name(self.path.name + ".new")
            if not self.path.exists() and tmp.exists():      # crash between the two renames of a compaction: finish it
                os.replace(tmp, self.path)
            if self.path.exists():
                self._load()

    def _load(self) -> None:
        first = True
        for n, line in enumerate(self.path.read_text(encoding="utf-8").splitlines(), 1):
            if not line.strip():
                continue
            try:
                e = json.loads(line)
                h = e.pop("h")
                i, prev = e["i"], e["prev"]
            except (ValueError, KeyError, AttributeError):
                raise ClaimError(f"nonce ledger is damaged at line {n}; refusing to start with a partial replay guard") from None
            if _h(e) != h or (not first and (prev != self.head or i != self.next_i)):
                raise ClaimError(f"nonce ledger chain is broken at line {n}; refusing to start")
            if first and ((prev == ZERO and i != 0) or (prev != ZERO and e.get("kind") != "checkpoint")):
                raise ClaimError(f"nonce ledger chain is broken at line {n}; refusing to start")
            first = False
            self.head, self.next_i, self.live = h, i + 1, self.live + 1
            for c in e.get("nodes", []) if e.get("kind") == "checkpoint" else [e]:
                self.nodes[(c["game"], c["cell"])] = c
                if e.get("kind") != "checkpoint":
                    self.seen.add((c["key_id"], c["nonce"]))

    def _write(self, f, body: dict) -> str:
        body = dict(body, i=self.next_i, prev=self.head)
        h = _h(body)
        f.write(json.dumps(dict(body, h=h), sort_keys=True) + "\n")
        return h

    def accept(self, c: dict, trusted: set[str] | None = None) -> str:
        kid = verify(c, trusted)
        if abs(int(self.clock()) - c["iat"]) > self.window:
            raise ClaimError("claim is outside the time window")
        with self.lock:
            if (kid, c["nonce"]) in self.seen:
                raise ClaimError("nonce already used")
            e = {"kind": "claim", "t": int(self.clock()), "key_id": kid, "nonce": c["nonce"], "game": c["game"], "cell": c["cell"],
                 "color": c["color"], "commit": c["commit"], "merkle_root": c["merkle_root"], "iat": c["iat"]}
            h = ZERO
            if self.path:                                   # write first: if it fails nothing is consumed in memory
                with self.path.open("a", encoding="utf-8") as f:
                    h = self._write(f, e)
                    f.flush()
                    os.fsync(f.fileno())
                e = dict(e, i=self.next_i, prev=self.head)
                self.head, self.next_i, self.live = h, self.next_i + 1, self.live + 1
            self.seen.add((kid, c["nonce"]))
            self.nodes[(c["game"], c["cell"])] = e
            if self.path and self.live >= self.max_live:
                self._compact()
        return kid

    def compact(self) -> dict:
        with self.lock:
            return self._compact()

    def _compact(self) -> dict:
        """Archive claims whose nonce can no longer pass the time window (accepted more than 2*window+60 s ago)."""
        if not self.path:
            return {"archived": 0}
        cutoff = int(self.clock()) - (2 * self.window + 60)
        lines = [json.loads(l) for l in self.path.read_text(encoding="utf-8").splitlines() if l.strip()]
        old = [e for e in lines if e["kind"] == "claim" and e["t"] < cutoff]
        if not old:
            return {"archived": 0}
        keep = [e for e in lines if e["kind"] == "claim" and e["t"] >= cutoff]
        seg = self.path.with_name(f"{self.path.stem}.{lines[0]['i']}-{lines[-1]['i']}.archive.jsonl")
        tmp = self.path.with_name(self.path.name + ".new")
        saved = (self.next_i, self.head)
        try:
            self._write_live(tmp, keep, len(old), seg)
        except BaseException:
            self.next_i, self.head = saved
            tmp.unlink(missing_ok=True)
            raise
        os.replace(self.path, seg)                           # immutable archive of the old live file, then the new one takes its place
        os.replace(tmp, self.path)
        self.live = len(keep) + 1
        return {"archived": len(old), "segment": seg.name, "live": self.live, "previous_head": saved[1], "head": self.head}

    def _write_live(self, tmp, keep, n_old, seg) -> None:
        """New live file: a checkpoint (the current node per cell) then the claims we keep, re-chained from the old head."""
        nodes = [{k: v for k, v in n.items() if k not in ("i", "prev")} for n in self.nodes.values()]
        with tmp.open("w", encoding="utf-8") as f:
            h = self._write(f, {"kind": "checkpoint", "t": int(self.clock()), "archived": n_old, "archive": seg.name, "nodes": nodes})
            self.head, self.next_i = h, self.next_i + 1
            for e in keep:
                e = {k: v for k, v in e.items() if k not in ("i", "prev", "h")}
                self.head = self._write(f, e)
                self.next_i += 1
            f.flush()
            os.fsync(f.fileno())

    def verify_chain(self) -> dict:
        """Re-reads the live file and checks it again (what an operator runs to detect edits since start)."""
        with self.lock:
            if not self.path or not self.path.exists():
                return {"ok": True, "records": 0, "head": self.head}
            try:
                twin = Ledger.__new__(Ledger)
                twin.path, twin.seen, twin.nodes, twin.next_i, twin.head, twin.live = self.path, set(), {}, 0, ZERO, 0
                twin._load()
            except ClaimError as e:
                return {"ok": False, "reason": str(e)}
            return {"ok": twin.head == self.head, "records": twin.live, "head": twin.head}
