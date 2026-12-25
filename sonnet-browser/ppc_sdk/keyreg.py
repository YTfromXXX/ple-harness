"""Public-key registration at Pop Pass login (keyreg/1).

After `passlogin.admit` lets a ticket in, the server ties a σ2 public key to
that seat, but only once the user proves they hold the private key:

  1. server   challenge(admission)  → a short-lived (5 min), single-use token
              naming round, seat, backend and host, HMAC'd with a key derived
              from the server secret (separate from ticket signing)
  2. device   request(challenge, key) → {challenge, pub, sig}
              sig = Ed25519 over b"sonnet keyreg/1\\0" + challenge
  3. server   Registry.register(request) → checks the token, its expiry and
              that it is unused, then the signature, and stores the public key

Rules:
  - one key per seat and round; registering the same key again is a no-op
  - a different key replaces the old one only with `endorse`: the OLD key's
    signature over b"sonnet keyreg/1 rotate\\0" + challenge + b"\\0" + new pub.
    A lost key is reset by an admin (`revoke`), never by the user alone.
  - view-only (memorial) seats get no challenge
  - only public keys and key ids are stored. Nothing here is secret, but the
    file is the trust anchor for verify_score, so write access is the server's.

`trusted(round, seat)` gives the set to pass to `sigma2.verify_score`.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import secrets
from pathlib import Path

from . import passlogin, sigma2
from .passlogin import Admission, TicketError

FORMAT = "keyreg/1"
REGISTRY_FORMAT = "keyregistry/1"
TTL = 300
DOMAIN = b"sonnet keyreg/1\x00"
ROTATE = b"sonnet keyreg/1 rotate\x00"


class RegError(ValueError):
    pass


def _key(secret: bytes) -> bytes:
    return hmac.new(secret, b"keyreg/1 challenge", hashlib.sha256).digest()


def challenge(adm: Admission, secret: bytes, now: int, host: str = passlogin.DEFAULT_HOSTS[0]) -> str:
    if not adm.ok:
        raise RegError("not admitted")
    if adm.mode != "play":
        raise RegError("view-only (memorial) seat: no key registration")
    payload = {"v": 1, "fmt": FORMAT, "round": adm.round, "seat": adm.seat, "backend": adm.backend,
               "aud": host, "iat": now, "exp": now + TTL, "n": secrets.token_hex(12)}
    return passlogin.encode(payload, _key(secret))


def read_challenge(token: str, secret: bytes) -> dict:
    try:
        p = passlogin.decode(token, _key(secret))
    except TicketError as e:
        raise RegError(f"challenge: {e}") from e
    if p.get("fmt") != FORMAT:
        raise RegError("challenge: not a keyreg/1 token")
    return p


def proof_message(token: str) -> bytes:
    return DOMAIN + token.encode()


def rotate_message(token: str, new_pub: bytes) -> bytes:
    return ROTATE + token.encode() + b"\x00" + new_pub


def request(token: str, key: sigma2.Key, old: sigma2.Key | None = None) -> dict:
    """What the device sends back. `old` signs the hand-over when replacing a key."""
    req = {"challenge": token, "pub": sigma2._b64(key.public),
           "sig": sigma2._b64(sigma2.sign_bytes(key, proof_message(token)))}
    if old is not None:
        req["endorse"] = sigma2._b64(sigma2.sign_bytes(old, rotate_message(token, key.public)))
    return req


class Registry:
    def __init__(self, path: str | Path | None = None):
        self.path = Path(path) if path else None
        self.doc = {"format": REGISTRY_FORMAT, "seats": {}, "used": {}, "log": []}
        if self.path and self.path.exists():
            doc = json.loads(self.path.read_text(encoding="utf-8"))
            if doc.get("format") != REGISTRY_FORMAT:
                raise RegError(f"{self.path}: not a {REGISTRY_FORMAT} file")
            self.doc = doc

    @staticmethod
    def slot(round_: int | None, seat: str) -> str:
        return f"{round_}/{seat}"

    def entry(self, round_: int | None, seat: str) -> dict | None:
        return self.doc["seats"].get(self.slot(round_, seat))

    def trusted(self, round_: int | None, seat: str) -> set[str]:
        e = self.entry(round_, seat)
        return {e["key_id"]} if e else set()

    def save(self) -> None:
        if not self.path:
            return
        tmp = self.path.with_suffix(self.path.suffix + ".tmp")
        tmp.write_text(json.dumps(self.doc, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        os.replace(tmp, self.path)

    def _log(self, now: int, action: str, slot: str, key_id: str | None, **extra) -> None:
        self.doc["log"].append({"t": now, "action": action, "slot": slot, "key_id": key_id, **extra})

    def register(self, req: dict, secret: bytes, now: int, seat: str | None = None) -> dict:
        """Check a request from `request()`; on success store the key. `seat`, if given,
        must match the challenge (the session's own seat)."""
        token = req.get("challenge") or ""
        c = read_challenge(token, secret)
        if seat is not None and c["seat"] != seat:
            raise RegError("challenge is for another seat")
        if now >= c["exp"]:
            raise RegError("challenge expired")
        self.doc["used"] = {n: e for n, e in self.doc["used"].items() if e > now}
        if c["n"] in self.doc["used"]:
            raise RegError("challenge already used")
        try:
            pub, sig = sigma2._unb64(req["pub"]), sigma2._unb64(req["sig"])
        except (KeyError, ValueError, TypeError) as e:
            raise RegError("request needs base64url pub and sig") from e
        if len(pub) != 32 or len(sig) != 64:
            raise RegError("pub must be 32 bytes and sig 64")
        if not sigma2.verify_bytes(pub, sig, proof_message(token)):
            raise RegError("signature does not prove the key")
        slot, kid = self.slot(c["round"], c["seat"]), sigma2.key_id(pub)
        old = self.doc["seats"].get(slot)
        action = "registered"
        if old and old["key_id"] == kid:
            action = "unchanged"
        elif old:
            end = req.get("endorse")
            try:
                ok = bool(end) and sigma2.verify_bytes(sigma2._unb64(old["pub"]), sigma2._unb64(end),
                                                      rotate_message(token, pub))
            except (ValueError, TypeError):
                ok = False
            if not ok:
                raise RegError(f"seat {c['seat']} already has key {old['key_id']}: "
                               "replace it with the old key's endorsement, or ask an admin to revoke")
            action = "rotated"
        self.doc["used"][c["n"]] = c["exp"]
        if action != "unchanged":
            self.doc["seats"][slot] = {"round": c["round"], "seat": c["seat"], "backend": c["backend"],
                                       "key_id": kid, "pub": req["pub"], "registered_at": now}
        self._log(now, action, slot, kid, **({"replaced": old["key_id"]} if action == "rotated" else {}))
        self.save()
        return {"action": action, "round": c["round"], "seat": c["seat"], "key_id": kid}

    def revoke(self, round_: int | None, seat: str, now: int, reason: str) -> dict:
        """Admin reset for a lost or leaked key."""
        slot = self.slot(round_, seat)
        old = self.doc["seats"].pop(slot, None)
        if not old:
            raise RegError(f"no key registered for {slot}")
        self._log(now, "revoked", slot, old["key_id"], reason=reason[:200])
        self.save()
        return {"action": "revoked", "slot": slot, "key_id": old["key_id"]}
