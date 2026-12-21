"""sonnetexercise/1: a signed claim that a player worked a given sonnet exercise sheet. No numpy needed to make, sign or verify one.

The claim carries the layout id, the seed, the 28 MENTE coefficients (one per cell, as integer permille 0..1000 so no float text is ever signed),
their fingerprint (`mente_commit`, "mv1:..."), the 14-line sheet, and the sheet's SHA-256. Optional `score_digest` ties it to a sonnetscore/1 session
by that score's digest (never the score itself). The player signs with their own sigma2 (Ed25519) key; the server keeps public keys only.
Signed bytes: b"sonnetexercise/1 sigma2\\0" + canonical JSON of the claim without "sigma". Canonical = sorted keys, no spaces, UTF-8.
Checked on `validate`: exact keys, ranges, every line's iambic distance recomputed, digest and fingerprint recomputed from the carried values.
Not checked here: that the sheet really came out of the engine for that seed (see `regenerates`: it needs numpy and the same numpy version).
"""
from __future__ import annotations

import hashlib
import json
import re

from . import layout as L

FORMAT = "sonnetexercise/1"
DOMAIN = b"sonnetexercise/1 sigma2\x00"
BODY_KEYS = {"format", "layout", "seed", "mente", "mente_commit", "sheet", "sheet_digest", "score_digest", "iat"}
_HEX64 = re.compile(r"^[0-9a-f]{64}$")


class ClaimError(ValueError):
    pass


def canon(o) -> bytes:
    return json.dumps(o, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()


def _lines_digest(lines: list[dict]) -> str:
    return hashlib.sha256(canon(lines)).hexdigest()


def permille(mente) -> list[int]:
    """Floats 0..1 -> integer permille, one per cell. Rounds to 3 decimals, the same rounding `mente_commit` uses."""
    spec = L.SONNET
    return [round(x * 1000) for x in L.validate_mente(spec, mente)]


def make(sheet: dict, mente, iat: int, score_digest: str | None = None) -> dict:
    """sheet: the dict from sonnet_exercise_engine_from_qpu.sheet(); mente: 28 numbers 0..1 (rounded to 3 decimals)."""
    pm = permille(mente)
    lines = [{"stress": l["stress"], "steps": list(l["steps"]), "iambic_distance": l["iambic_distance"]} for l in sheet["lines"]]
    claim = {"format": FORMAT, "layout": L.layout_id(L.SONNET), "seed": int(sheet["seed"]), "mente": pm,
             "mente_commit": L.mente_commit(L.SONNET, [p / 1000 for p in pm]), "sheet": lines, "sheet_digest": _lines_digest(lines),
             "score_digest": score_digest, "iat": int(iat)}
    return validate(claim)


def _int(x, lo, hi, what):
    if isinstance(x, bool) or not isinstance(x, int) or not lo <= x <= hi:
        raise ClaimError(f"{what} must be an integer in {lo}..{hi}")
    return x


def validate(c) -> dict:
    """Raises ClaimError unless c is a well-formed, internally consistent claim (signed or not). Returns c."""
    if not isinstance(c, dict) or not BODY_KEYS <= set(c) <= BODY_KEYS | {"sigma"}:
        raise ClaimError("unexpected or missing keys")
    if c["format"] != FORMAT:
        raise ClaimError("not a sonnetexercise/1 claim")
    if c["layout"] != L.layout_id(L.SONNET):
        raise ClaimError("claim is for another layout")
    _int(c["seed"], 0, 2**32 - 1, "seed"); _int(c["iat"], 0, 2**40, "iat")
    pm = c["mente"]
    if not isinstance(pm, list) or len(pm) != L.SONNET.cells:
        raise ClaimError(f"mente needs {L.SONNET.cells} values, one per cell")
    for p in pm:
        _int(p, 0, 1000, "each MENTE value (permille)")
    if c["mente_commit"] != L.mente_commit(L.SONNET, [p / 1000 for p in pm]):
        raise ClaimError("mente_commit does not match the MENTE values")
    lines = c["sheet"]
    if not isinstance(lines, list) or len(lines) != L.LINES:
        raise ClaimError(f"the sheet needs {L.LINES} lines")
    for i, ln in enumerate(lines):
        if not isinstance(ln, dict) or set(ln) != {"stress", "steps", "iambic_distance"}:
            raise ClaimError(f"line {i}: unexpected keys")
        st, steps = ln["stress"], ln["steps"]
        if not (isinstance(st, str) and len(st) == L.SYLLABLES and set(st) <= {"x", "/"}):
            raise ClaimError(f"line {i}: stress must be {L.SYLLABLES} characters of x and /")
        if not (isinstance(steps, list) and len(steps) == L.SYLLABLES):
            raise ClaimError(f"line {i}: steps must have {L.SYLLABLES} values")
        for s in steps:
            _int(s, 0, 3, f"line {i} step")
        want = sum(("/" if k % 2 else "x") != ch for k, ch in enumerate(st))
        if ln["iambic_distance"] != want or isinstance(ln["iambic_distance"], bool):
            raise ClaimError(f"line {i}: iambic_distance does not match the stress pattern")
    if c["sheet_digest"] != _lines_digest(lines):
        raise ClaimError("sheet_digest does not match the sheet")
    sd = c["score_digest"]
    if sd is not None and not (isinstance(sd, str) and _HEX64.match(sd)):
        raise ClaimError("score_digest must be null or 64 lowercase hex characters")
    return c


def message(c: dict) -> bytes:
    return DOMAIN + canon({k: v for k, v in validate(c).items() if k != "sigma"})


def sign(c: dict, key) -> dict:
    """key: a ppc_sdk.sigma2.Key with a private half (the player's own)."""
    from ppc_sdk import sigma2
    sig = sigma2.sign_bytes(key, message(c))
    return dict({k: v for k, v in c.items() if k != "sigma"}, sigma=f"{sigma2.PREFIX}:{sigma2._b64(key.public)}:{sigma2._b64(sig)}")


def verify(c: dict, trusted: set[str] | None = None) -> str:
    """Returns the signer's key id. Raises ClaimError on a bad claim or signature, or when `trusted` (key ids) is given and the signer is not in it."""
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


def regenerates(c: dict) -> bool:
    """Re-runs the engine from the claim's seed and MENTE values and compares the sheet digest. Needs numpy. A different numpy version may
    legitimately give a different sheet, so treat False as 'could not confirm', not as proof of forgery."""
    from .sonnet_exercise_engine_from_qpu import sheet
    validate(c)
    s = sheet(seed=c["seed"], mente=[p / 1000 for p in c["mente"]])
    return _lines_digest([{"stress": l["stress"], "steps": l["steps"], "iambic_distance": l["iambic_distance"]} for l in s["lines"]]) == c["sheet_digest"]
