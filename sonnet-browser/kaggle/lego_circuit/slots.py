"""Sonnet-Score-API claims, distributed login value, game-loop rolling code, signed slots, and an API catalog with a route chooser.

Claims (12 items) are a signed record. `value` starts as the literal "placeholder"; during "open" or "live" the operator replaces it with a
commitment ("v1:" + hash prefix) of a random word phrase that is handed to the player once. The literal "placeholder" can never log anyone in.
Login secret = phrase | first-signature timestamp (iat0) | key handle, so the value alone is useless without the first signature's time.
Game loop: every tick (default 30 s) a rolling 8-digit code is derived from that secret, so a captured code is good for one tick only.
Slots are permissions the operator signs (indicator or benchmark-parameter slots) and bind to a player's KEY HANDLE. Nobody here stores,
receives or forwards a player's real API key; the operator sells and verifies slots, the player keeps the key. No payment code is included.
"""
import base64, hashlib, hmac, importlib.util, json, secrets, time
from pathlib import Path

_here = Path(__file__).parent


def _load(name):
    s = importlib.util.spec_from_file_location(name, _here / f"{name}.py")
    m = importlib.util.module_from_spec(s); s.loader.exec_module(m)
    return m


G = _load("sendgate")
STATES = ("maintenance", "open", "live")
CLAIMS = ("iss", "aud", "handle", "iat0", "exp", "state", "value", "mente", "cpup", "indicator_slots", "benchmark_slots", "nonce")
TICK = 30


class SlotError(ValueError):
    pass


def _b64(b):
    return base64.urlsafe_b64encode(b).decode().rstrip("=")


def _unb64(s):
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def is_fingerprint(x) -> bool:
    """A per-cell MENTE vector fingerprint: "mv1:" + 16 hex (cure_oracle.qpu_lego.layout.mente_commit). The claim set stays 12 items; its "mente" item
    is either one coefficient or this fingerprint of one coefficient per cell."""
    return isinstance(x, str) and len(x) == 20 and x.startswith("mv1:") and all(ch in "0123456789abcdef" for ch in x[4:])


def validate_claims(c: dict) -> dict:
    if not isinstance(c, dict) or set(c) != set(CLAIMS):
        raise SlotError("claims must have exactly these items: " + ", ".join(CLAIMS))
    if c["state"] not in STATES or not (isinstance(c["handle"], str) and c["handle"].startswith("kh1-")):
        raise SlotError("bad state or key handle")
    if not (isinstance(c["iat0"], int) and isinstance(c["exp"], int) and c["iat0"] < c["exp"]):
        raise SlotError("bad times")
    if not (isinstance(c["value"], str) and (c["value"] == "placeholder" or c["value"].startswith("v1:"))):
        raise SlotError("value must be 'placeholder' or a v1 commitment, never the phrase itself")
    if not (is_fingerprint(c["mente"]) or (isinstance(c["mente"], (int, float)) and not isinstance(c["mente"], bool) and 0 <= c["mente"] <= 1)):
        raise SlotError("mente must be 0..1 or a per-cell fingerprint (mv1:...)")
    if not (isinstance(c["cpup"], list) and len(c["cpup"]) <= 8 and all(isinstance(x, str) and 0 < len(x) <= 24 for x in c["cpup"])):
        raise SlotError("cpup: at most 8 short names")
    for k in ("indicator_slots", "benchmark_slots"):
        if not (isinstance(c[k], int) and not isinstance(c[k], bool) and 0 <= c[k] <= 64):
            raise SlotError(f"{k} must be 0..64")
    return c


def new_claims(handle: str, now: int, state: str = "maintenance", days: int = 30, mente: "float | str" = 0.0, cpup=(), indicator_slots=0, benchmark_slots=0) -> dict:
    return validate_claims({"iss": "sonnet-score-api", "aud": "player", "handle": handle, "iat0": int(now), "exp": int(now) + days * 86400,
                            "state": state, "value": "placeholder", "mente": mente, "cpup": list(cpup),
                            "indicator_slots": indicator_slots, "benchmark_slots": benchmark_slots, "nonce": secrets.token_hex(8)})


def _words():
    from ppc_sdk import sigma2
    return sigma2._words()


def distribute(claims: dict, state: str) -> tuple[dict, str | None]:
    """Returns (claims, phrase). In maintenance nothing is replaced and phrase is None; otherwise a fresh 6-word phrase and its commitment."""
    if state not in STATES:
        raise SlotError("unknown state")
    c = dict(validate_claims(claims), state=state)
    if state == "maintenance":
        return c, None
    w = _words()
    phrase = " ".join(w[secrets.randbelow(len(w))] for _ in range(6))
    c["value"] = "v1:" + hashlib.sha256(phrase.encode()).hexdigest()[:16]
    return c, phrase


def login_secret(phrase: str, claims: dict) -> str:
    c = validate_claims(claims)
    if c["value"] == "placeholder" or not phrase or phrase.strip().lower() == "placeholder":
        raise SlotError("the placeholder cannot log in")
    if "v1:" + hashlib.sha256(phrase.encode()).hexdigest()[:16] != c["value"]:
        raise SlotError("phrase does not match this record")
    return f"{phrase}|{c['iat0']}|{c['handle']}"


def rolling_code(secret: str, tick: int, mente: "float | str | None" = None) -> str:
    """mente is bound in when given, so a client that claims another MENTE value gets another code. It is either one coefficient (0..1, to 3 decimals)
    or a per-cell vector fingerprint ("mv1:..." from cure_oracle.qpu_lego.qpu.mente_commit, one coefficient per cell)."""
    if isinstance(mente, str):
        if not (mente.startswith("mv1:") and len(mente) == 20 and all(c in "0123456789abcdef" for c in mente[4:])):
            raise SlotError("a MENTE vector fingerprint looks like mv1: plus 16 hex characters")
        extra = b"|m" + mente.encode()
    else:
        extra = b"" if mente is None else b"|m" + f"{float(mente):.3f}".encode()
    d = hmac.new(secret.encode(), b"knot-roll/1" + str(int(tick)).encode() + extra, hashlib.sha256).digest()
    return f"{int.from_bytes(d[:4], 'big') % 10**8:08d}"


def check_code(secret: str, code: str, now: float, skew: int = 1, used: set | None = None, mente: "float | str | None" = None) -> bool:
    t = int(now) // TICK
    for k in range(t - skew, t + skew + 1):
        if hmac.compare_digest(code, rolling_code(secret, k, mente)):
            if used is not None:
                if (secret, k) in used:
                    return False
                used.add((secret, k))
            return True
    return False


# ---- signed slots ----------------------------------------------------------------------------

def issue_slot(operator_key, handle: str, kind: str, number: int, now: int, days: int = 30) -> dict:
    from cryptography.hazmat.primitives.asymmetric import ed25519
    if kind not in ("indicator", "benchmark") or not operator_key.private or not handle.startswith("kh1-"):
        raise SlotError("bad slot request")
    s = {"handle": handle, "kind": kind, "no": int(number), "iat": int(now), "exp": int(now) + days * 86400}
    sig = ed25519.Ed25519PrivateKey.from_private_bytes(operator_key.private).sign(b"knot-slot/1" + G.canon(s))
    return dict(s, sig=_b64(sig))


def verify_slot(slot: dict, operator_public: bytes, handle: str, now: float) -> dict:
    from cryptography.hazmat.primitives.asymmetric import ed25519
    from cryptography.exceptions import InvalidSignature
    s = {k: slot.get(k) for k in ("handle", "kind", "no", "iat", "exp")}
    try:
        ed25519.Ed25519PublicKey.from_public_bytes(operator_public).verify(_unb64(slot.get("sig", "")), b"knot-slot/1" + G.canon(s))
    except (InvalidSignature, ValueError, TypeError):
        raise SlotError("slot not signed by the operator")
    if s["handle"] != handle:
        raise SlotError("slot belongs to a different key handle")
    if now > s["exp"]:
        raise SlotError("slot expired")
    return s


# ---- API catalog and route chooser -----------------------------------------------------------

CATALOG = {
    "local-engine": {"role": "indicator-compute", "tier": "scene", "player_key": False, "slot": None, "enabled": True, "cost": 0, "sends": False},
    "sonnet-score-api": {"role": "score-sign-verify", "tier": "summary", "player_key": False, "slot": "benchmark", "enabled": True, "cost": 1, "sends": True},
    "gemini-flash": {"role": "describe-explain", "tier": "curves", "player_key": True, "slot": "indicator", "enabled": True, "cost": 2, "sends": True},
    "market-data-feed": {"role": "price-input", "tier": "none", "player_key": True, "slot": "benchmark", "enabled": False, "cost": 2, "sends": False},
}
FREE_SLOTS = {"indicator": 1, "benchmark": 1}   # the first slot of each kind is free; the second and later are paid (price is not in this code)
PROFILE = {"gemini-flash": "gamers and benchmark users", "sonnet-score-api": "education and research"}   # who the API is meant for; not verified here


def paid_slots_needed(kind: str, wanted: int) -> int:
    if kind not in FREE_SLOTS or not isinstance(wanted, int) or wanted < 0:
        raise SlotError("bad slot request")
    return max(0, wanted - FREE_SLOTS[kind])


def effective_slots(claims: dict) -> dict:
    """What a player may use: at least the free slots, or the number the signed claims say, whichever is larger."""
    c = validate_claims(claims)
    return {"indicator": max(FREE_SLOTS["indicator"], c["indicator_slots"]), "benchmark": max(FREE_SLOTS["benchmark"], c["benchmark_slots"])}


TIER_RANK = {"none": 0, "summary": 1, "curves": 2, "scene": 3}


def plan_route(role: str, tier_needed: str, slots_owned: set[str], catalog: dict = CATALOG) -> list[str]:
    """Usable APIs for a role, best first: nothing sent beats something sent; then fewer keys; then lower cost. Disabled or unaffordable entries are skipped."""
    ok = [n for n, e in catalog.items() if e["role"] == role and e["enabled"] and TIER_RANK[e["tier"]] >= TIER_RANK[tier_needed]
          and (e["slot"] is None or e["slot"] in slots_owned)]
    return sorted(ok, key=lambda n: (catalog[n]["sends"], catalog[n]["player_key"], catalog[n]["cost"], n))
