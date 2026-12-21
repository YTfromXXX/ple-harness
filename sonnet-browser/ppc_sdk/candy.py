"""Two Gemini keys in Sonnet, and the Placeholder rule for the Sonnet-Score one.

GEMINI_API_KEY
    The player's own key, brought by the player to extend Sonnet-Browser.
    In the browser it lives in page memory only (never stored, never in a
    score, never sent anywhere but Google's Gemini endpoint, and only on an
    explicit "check" click). It is not an identity: identity is the σ2 key.

GEMINI_CANDY_FLASH__API_KEY
    The key Sonnet-Score maintains for the Gemini-Candy-Flash lane (the
    per-player key slot of cure_oracle/sonnet_score_public_engine.py,
    API v2.0: benchmark score + event). It never reaches the browser; the
    browser only learns the lane's mode.

    While its value is the literal ``Placeholder`` (or it is missing), the
    lane runs on synthetic data: records shaped like GeminiFlashKey.to_dict()
    but derived from the player's σ2 key id with SHA-256, so they are
    reproducible, identical in Python and in the browser, carry
    ``"synthetic": true``, and contain no measured value.

The value of a key is never returned by any function here; ``hint`` shows
at most the first four and last four characters of a real key.
"""

from __future__ import annotations

import hashlib
import os
import re
from typing import Mapping

USER_ENV = "GEMINI_API_KEY"
CANDY_ENV = "GEMINI_CANDY_FLASH__API_KEY"
PLACEHOLDER = "Placeholder"
VERSION = "2.0"                     # GEMINI_CANDY_FLASH_VERSION of the public engine
EVENTS = (None, "BENCHMARK_COMPLETE", "BANNER_CREATION_TRIGGERED")
GEMINI_KEY = re.compile(r"^AIza[0-9A-Za-z_-]{35}$")
KEY_ID = re.compile(r"^[0-9a-f]{16}$")
TOKEN_SHAPE = re.compile(r"^candy1\.[A-Za-z0-9_-]{20,1024}\.[A-Za-z0-9_-]{86}$")


def classify(value: str | None) -> str:
    """missing | placeholder | gemini | token | invalid — the format only, nothing is called.

    ``token`` is a Sonnet-Score ``candy1.…`` credential (ppc_sdk/keysim.py), not a Google key."""
    if value is None or not value.strip():
        return "missing"
    v = value.strip()
    if v == PLACEHOLDER:
        return "placeholder"
    if TOKEN_SHAPE.match(v):
        return "token"
    return "gemini" if GEMINI_KEY.match(v) else "invalid"


def hint(value: str | None) -> str:
    kind = classify(value)
    if kind == "gemini":
        v = value.strip()
        return f"{v[:4]}…{v[-4:]}"
    if kind == "token":
        return f"candy1.…{value.strip()[-4:]}"
    return {"missing": "未設定", "placeholder": PLACEHOLDER, "invalid": "形式が違います"}[kind]


def lane(env: Mapping[str, str] | None = None) -> dict:
    """Mode of the two keys from the environment; never their values."""
    env = os.environ if env is None else env
    user, candy = classify(env.get(USER_ENV)), classify(env.get(CANDY_ENV))
    mode = {"gemini": "live", "token": "token"}.get(candy, "synthetic")
    return {"user_key": user, "candy_key": candy, "candy_mode": mode, "version": VERSION}


def _digest(key_id: str, i: int) -> bytes:
    return hashlib.sha256(f"gemini-candy-flash/{VERSION}\0{key_id}\0{i}".encode()).digest()


def synthetic(key_id: str, n: int = 3, tick0: int = 0) -> list[dict]:
    """Placeholder records for one σ2 key id (16 hex), shaped like GeminiFlashKey.to_dict()."""
    if not KEY_ID.match(key_id):
        raise ValueError("key_id must be a σ2 key id (16 lowercase hex)")
    if not 1 <= n <= 16:
        raise ValueError("n must be 1..16")
    out = []
    for i in range(n):
        h = _digest(key_id, i)
        event = EVENTS[h[2] % len(EVENTS)]
        out.append({
            "key_id": "synthetic-" + h[:6].hex(),
            "player_id": "bip:" + key_id,
            "api_version": VERSION,
            "benchmark_score": (700 + (int.from_bytes(h[:2], "big") * 290 + 32767) // 65535) / 1000,
            "event_triggered": event is not None,
            "event_type": event,
            "tick": tick0 + i,
            "synthetic": True,
            "source": PLACEHOLDER,
        })
    return out


# What a player who entered with BIP39 words only (no Pop Pass ticket) can do.
BIP_ONLY = {
    "mode": "practice",
    "seat": None,
    "can": ["sign scores with the σ2 key", "verify scores locally", "practice round on the map",
            "Candy Flash lane (synthetic while Placeholder)", "keep the key on this device"],
    "cannot": ["take a seat", "POST /keys (needs a ticket's challenge)", "count toward a round"],
    "next": "open a Pop Pass ticket URL: the same key is registered to the seat",
}


def practice_entry(key_id: str, env: Mapping[str, str] | None = None) -> dict:
    """The BIP-only entry state for a σ2 key id: practice mode plus the Candy Flash lane."""
    info = lane(env)
    return dict(BIP_ONLY, key_id=key_id, candy=info,
                records=synthetic(key_id) if info["candy_mode"] == "synthetic" else [])
