"""What are the two Gemini keys, really? A simulation of the contest's key designs.

The contest idea: Google users link their accounts in the car-nav game space,
bring their own real GEMINI_API_KEY, and we distribute GEMINI_CANDY_FLASH__API_KEY.
Three questions decide what these keys can be:

  1. Can a Gemini key say who the player is?
     No. A Gemini API key belongs to a Google Cloud project, not to a person,
     and signing in with Google proves a person, not a key. The two never meet
     unless Sonnet binds them itself. Identity stays with σ2 (the player's own
     Ed25519 key, BIP39 backup); a Google sign-in only adds "one person, one
     key per round" (``Linker``), kept as a salted hash of the Google subject.

  2. Can we hand out one real Gemini key to every player?
     No. Anything that reaches a player's browser or notebook can be copied out
     and shared. ``simulate()`` below puts numbers on it (under assumptions that
     are printed with the result; the output is a model, not a measurement).

  3. So what is GEMINI_CANDY_FLASH__API_KEY?
     A Sonnet-Score credential, not a Google key: ``candy1.<claims>.<signature>``,
     an Ed25519-signed, per-player, scoped, expiring token (``mint`` / ``check``).
     It names the σ2 key id it was issued to, the lane (candy-flash), a call
     quota and an expiry. The real Gemini key stays on the server (or with the
     player, for their own GEMINI_API_KEY). The token is checked offline against
     the public key, so it also works where a scoring notebook has no internet.
     The value ``Placeholder`` stands for "no token yet" and keeps the lane synthetic.

Whether a Kaggle competition's scoring run has internet access depends on that
competition's rules; check them before relying on live calls.
"""

from __future__ import annotations

import base64
import hashlib
import json
import random
import re
import statistics
from dataclasses import dataclass, field

from . import sigma2

PREFIX = "candy1"
LANE = "candy-flash"
DOMAIN = b"sonnet candy/1\0"
DEFAULT_TTL = 14 * 86400
KEY_ID_RE = re.compile(r"^[0-9a-f]{16}$")


class TokenError(ValueError):
    pass


def _b64(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).decode().rstrip("=")


def _unb64(s: str) -> bytes:
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def _canon(claims: dict) -> bytes:
    return json.dumps(claims, ensure_ascii=False, separators=(",", ":"), sort_keys=True).encode()


# ---------- the token ----------

def mint(server: sigma2.Key, kid: str, now: int, *, quota: int = 40, ttl: int = DEFAULT_TTL,
         gh: str | None = None, nonce: bytes | None = None) -> str:
    """Issue a Candy Flash token to the σ2 key ``kid``. ``gh`` is the Google-link hash, if linked."""
    if not KEY_ID_RE.match(kid):
        raise TokenError("kid must be a σ2 key id")
    if not (1 <= quota <= 10_000 and 60 <= ttl <= 90 * 86400):
        raise TokenError("quota 1..10000, ttl 1 minute..90 days")
    claims = {"v": 1, "lane": LANE, "kid": kid, "quota": quota, "iat": int(now), "exp": int(now) + ttl,
              "n": _b64(nonce if nonce is not None else _random(8))}
    if gh:
        claims["gh"] = gh
    body = _b64(_canon(claims))
    return f"{PREFIX}.{body}.{_b64(sigma2.sign_bytes(server, DOMAIN + body.encode()))}"


def _random(n: int) -> bytes:
    import secrets
    return secrets.token_bytes(n)


def check(token: str, server_public: bytes, now: int, kid: str | None = None) -> dict:
    """Verify offline. Returns the claims, or raises TokenError (never echoing the token)."""
    parts = token.split(".") if isinstance(token, str) else []
    if len(parts) != 3 or parts[0] != PREFIX:
        raise TokenError("not a candy1 token")
    try:
        claims = json.loads(_unb64(parts[1]))
        sig = _unb64(parts[2])
    except Exception as e:
        raise TokenError("token is not well formed") from e
    if not sigma2.verify_bytes(server_public, sig, DOMAIN + parts[1].encode()):
        raise TokenError("signature does not match Sonnet-Score's key")
    if claims.get("v") != 1 or claims.get("lane") != LANE:
        raise TokenError("wrong version or lane")
    if not (claims["iat"] <= now < claims["exp"]):
        raise TokenError("token is expired or not yet valid")
    if kid is not None and claims["kid"] != kid:
        raise TokenError("token was issued to another key")
    return claims


def hint(token: str) -> str:
    """Safe to show: never more than the prefix and the last 4 characters."""
    return f"{PREFIX}.…{token[-4:]}" if isinstance(token, str) and token.startswith(PREFIX + ".") else "—"


# ---------- Google link: one person, one key per round ----------

def link_hash(google_sub: str, salt: bytes) -> str:
    """Salted hash of the Google account subject. The subject itself is never stored."""
    if len(salt) < 16:
        raise ValueError("salt must be at least 16 bytes")
    return hashlib.sha256(b"sonnet google-link/1\0" + salt + b"\0" + google_sub.encode()).hexdigest()[:32]


@dataclass
class Linker:
    """Binds one Google account (as a hash) to one σ2 key per round."""
    by_gh: dict = field(default_factory=dict)
    by_kid: dict = field(default_factory=dict)

    def bind(self, gh: str, kid: str, round_: int) -> str:
        a, b = (gh, round_), (kid, round_)
        if a in self.by_gh and self.by_gh[a] != kid:
            return "conflict: this Google account already has another key this round"
        if b in self.by_kid and self.by_kid[b] != gh:
            return "conflict: this key is already linked to another Google account"
        if a in self.by_gh:
            return "unchanged"
        self.by_gh[a], self.by_kid[b] = kid, gh
        return "linked"


# ---------- the simulation ----------

ASSUMPTIONS = {
    "players": 200,
    "days": 14,
    "leak_per_player_day": 0.004,        # chance a player posts or loses what their browser/notebook holds
    "calls_per_player_day": 30,          # honest use
    "pool_per_day": 8000,                # calls per day the one real Gemini key can serve (a made-up number)
    "abuse_per_day": 10_000,             # what an attacker burns once a usable credential is public
    "token_quota_per_day": 40,           # per candy1 token
    "revoke_after_days": 1,              # how long a leaked token stays usable before Sonnet revokes it
    "trials": 400,
}

DESIGNS = {
    "A": "全員に本物の Gemini 鍵を 1 本配る",
    "B": "プレイヤーごとの candy1 トークン（本物の鍵はサーバーに置く）",
    "C": "各自の GEMINI_API_KEY だけ（Sonnet は何も配らない）",
}


def _trial(design: str, a: dict, rng: random.Random) -> dict:
    n, days = a["players"], a["days"]
    leaked_at: dict[int, int] = {}                    # player -> first day the credential is public
    served = wanted = 0
    abuse = 0
    for day in range(days):
        for p in range(n):
            if p not in leaked_at and rng.random() < a["leak_per_player_day"]:
                leaked_at[p] = day
        if design == "A":
            attacked = bool(leaked_at)                # one leak exposes the single shared key
            demand = n * a["calls_per_player_day"] + (a["abuse_per_day"] if attacked else 0)
            cap = a["pool_per_day"]
            share = min(1.0, cap / demand)            # everybody is cut back in proportion
            wanted += n * a["calls_per_player_day"]
            served += n * a["calls_per_player_day"] * share
            abuse += (demand - n * a["calls_per_player_day"]) * share
        elif design == "B":
            live = [p for p, d in leaked_at.items() if day - d < a["revoke_after_days"]]
            abused = len(live) * a["token_quota_per_day"]          # each leaked token burns at most its own quota
            wanted += n * a["calls_per_player_day"]
            honest = n * min(a["calls_per_player_day"], a["token_quota_per_day"])
            served += max(0, min(honest, a["pool_per_day"] - abused))      # the server's real key is a shared pool too
            abuse += abused
        else:                                         # C: each player's own key and own quota
            wanted += n * a["calls_per_player_day"]
            served += n * a["calls_per_player_day"]
    return {"availability": served / wanted, "abuse": abuse, "leaks": len(leaked_at),
            "first_leak": min(leaked_at.values()) if leaked_at else None}


def simulate(seed: int = 8017, assumptions: dict | None = None) -> dict:
    a = dict(ASSUMPTIONS, **(assumptions or {}))
    out = {}
    for design in DESIGNS:
        rng = random.Random(f"{seed}/{design}")
        rows = [_trial(design, a, rng) for _ in range(a["trials"])]
        av = sorted(r["availability"] for r in rows)
        out[design] = {
            "name": DESIGNS[design],
            "availability_mean": round(statistics.fmean(av), 3),
            "availability_p05": round(av[int(0.05 * (len(av) - 1))], 3),
            "abuse_calls_mean": round(statistics.fmean(r["abuse"] for r in rows)),
            "runs_with_a_leak": round(sum(r["leaks"] > 0 for r in rows) / len(rows), 3),
            # by construction, not simulated:
            "attributable": design == "B",           # the token names the σ2 key it was issued to
            "revocable_per_player": design == "B",
            "offline_check": design == "B",          # Ed25519 signature, no network
            "real_key_reaches_players": design == "A",
        }
    return {"seed": seed, "assumptions": a, "results": out,
            "note": "モデルの出力です。前提（assumptions）を変えると数値は変わります。実測ではありません。"}


def data_js() -> dict:
    return simulate()
