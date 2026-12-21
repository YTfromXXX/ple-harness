"""Send gate: what may leave your machine for an outside API, chosen explicitly, plus a two-step check.

1. Selection. A manifest lists exactly which fields of a scene are sent (checklist or a tier). Anything not selected is not in the payload.
   Camera pictures, audio, secrets, e-mail and phone numbers can never be selected.
2. Approval ticket (factor 1, who): an Ed25519 signature (sigma2 key) over the payload digest, the audience (which API), the purpose and an expiry.
   A ticket works once, only for that digest and only for that audience.
3. Key proof (factor 2, possession): the API key is treated like an account name, not a password you send. Its public face is a non-reversible
   key handle (kh1-XXXX-...), safe to show. To prove you hold the key, you answer a short-lived challenge with an HMAC; the key itself is never sent.
   The proof is bound to the audience and purpose, so a proof made for one API cannot be replayed to another.
Nothing here makes a network call: `release` hands the payload to a sender you pass in; the default sender refuses.
"""
import base64, hashlib, hmac, json, os, time

AUDIENCES = ("gemini-flash", "sonnet-score-api")
FIELDS = ("chambers", "counts", "curves", "tubespec")
NEVER = {"camera", "pixels", "audio", "secret", "api_key", "email", "phone"}
TIERS = {"none": (), "summary": ("chambers", "counts"), "curves": ("chambers", "counts", "curves"),
         "scene": ("chambers", "counts", "curves", "tubespec")}
TTL = 60


class GateError(ValueError):
    pass


def _norm(o):
    """Make Python's JSON text match JavaScript's: 1.0 is written 1, and non-ASCII is not escaped."""
    if isinstance(o, float):
        if o != o or o in (float("inf"), float("-inf")):
            raise GateError("no NaN or infinity")
        return int(o) if o.is_integer() else o
    if isinstance(o, dict):
        return {k: _norm(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [_norm(v) for v in o]
    return o


def canon(o) -> bytes:
    return json.dumps(_norm(o), sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()


def build_manifest(scene: dict, selected, audience: str, purpose: str, bars: tuple[int, int] | None = None) -> dict:
    """selected: a tier name (str) or an iterable of field names. Returns the exact payload plus its digest."""
    if audience not in AUDIENCES:
        raise GateError("unknown audience")
    if not purpose or len(purpose) > 80:
        raise GateError("say in at most 80 characters why this is sent")
    names = TIERS.get(selected) if isinstance(selected, str) else tuple(selected)
    if names is None:
        raise GateError("unknown tier")
    if set(names) & NEVER:
        raise GateError("that kind of data can never be selected")
    if not set(names) <= set(FIELDS) or len(set(names)) != len(names):
        raise GateError("unknown or repeated field")
    lo, hi = bars if bars else (0, scene["n"])
    if not 0 <= lo < hi <= scene["n"]:
        raise GateError("bad bar range")
    payload = {}
    for f in names:
        if f == "chambers":
            payload[f] = list(scene["chambers"])
        elif f == "counts":
            payload[f] = {"chambers": len(scene["chambers"]), "bars": hi - lo}
        elif f == "curves":
            payload[f] = {c: v[lo:hi] for c, v in scene["curves"].items()}
        elif f == "tubespec":
            payload[f] = scene["tubespec"]
    body = canon(payload)
    return {"audience": audience, "purpose": purpose, "fields": list(names), "payload": payload,
            "bytes": len(body), "digest": hashlib.sha256(body).hexdigest()}


# ---- key handle and proof of possession -------------------------------------------------------

def _hk(api_key: str, info: bytes, n: int) -> bytes:
    if len(api_key) < 8:
        raise GateError("key too short")
    prk = hmac.new(b"knot-gate/1", api_key.encode(), hashlib.sha256).digest()
    return hmac.new(prk, info + b"\x01", hashlib.sha256).digest()[:n]


def key_handle(api_key: str) -> str:
    """Non-reversible public name of a key (like a username). Safe to show and log."""
    s = base64.b32encode(_hk(api_key, b"handle", 10)).decode().rstrip("=")
    return "kh1-" + "-".join(s[i:i + 4] for i in range(0, 16, 4))


def challenge(audience: str, purpose: str, now: float | None = None) -> dict:
    if audience not in AUDIENCES:
        raise GateError("unknown audience")
    return {"nonce": os.urandom(16).hex(), "audience": audience, "purpose": purpose, "exp": int((now or time.time()) + TTL)}


def _mac(api_key: str, ch: dict) -> str:
    return hmac.new(_hk(api_key, b"proof", 32), canon(ch), hashlib.sha256).hexdigest()


def respond(api_key: str, ch: dict) -> str:
    return _mac(api_key, ch)


class Gate:
    """Holds what the verifier must remember: used nonces and used tickets."""

    def __init__(self, api_key: str, signer_public: bytes):
        self._key, self._pub, self._seen = api_key, signer_public, set()
        self.handle = key_handle(api_key)

    def sign_ticket(self, manifest: dict, signing_key, now: float | None = None) -> dict:
        from ppc_sdk import sigma2
        from cryptography.hazmat.primitives.asymmetric import ed25519
        if not signing_key.private:
            raise GateError("a public key cannot approve")
        t = {"digest": manifest["digest"], "audience": manifest["audience"], "purpose": manifest["purpose"],
             "exp": int((now or time.time()) + TTL), "tid": os.urandom(8).hex()}
        sig = ed25519.Ed25519PrivateKey.from_private_bytes(signing_key.private).sign(b"knot-ticket/1" + canon(t))
        return dict(t, sig=base64.urlsafe_b64encode(sig).decode().rstrip("="))

    def release(self, manifest: dict, ticket: dict, ch: dict, proof: str, sender=None, now: float | None = None, log=None):
        """Both factors must pass; then the payload goes to `sender` (default: refuse, no network here). `log` (digestlog.DigestLog) records the outcome, digest only."""
        try:
            out = self._release(manifest, ticket, ch, proof, sender, now)
        except GateError as e:
            if log is not None:
                log.add(now, manifest, "refused", str(e)[:60])
            raise
        if log is not None:
            log.add(now, manifest, "sent", "")
        return out

    def check(self, manifest, ticket, ch, proof, now=None) -> dict:
        """Both factors, with no side effects: nothing is marked used. Returns the verified ticket fields."""
        from cryptography.hazmat.primitives.asymmetric import ed25519
        from cryptography.exceptions import InvalidSignature
        now = now or time.time()
        t = {k: ticket.get(k) for k in ("digest", "audience", "purpose", "exp", "tid")}
        try:
            sig = base64.urlsafe_b64decode(ticket.get("sig", "") + "==")
            ed25519.Ed25519PublicKey.from_public_bytes(self._pub).verify(sig, b"knot-ticket/1" + canon(t))
        except (InvalidSignature, ValueError, TypeError):
            raise GateError("factor 1 failed: ticket not signed by the approved key")
        if t["digest"] != manifest["digest"] or t["audience"] != manifest["audience"] or t["purpose"] != manifest["purpose"]:
            raise GateError("ticket is for a different payload, API or purpose")
        if hashlib.sha256(canon(manifest["payload"])).hexdigest() != manifest["digest"]:
            raise GateError("payload changed after approval")
        if now > t["exp"] or now > ch.get("exp", 0):
            raise GateError("expired")
        if (ch.get("audience"), ch.get("purpose")) != (t["audience"], t["purpose"]):
            raise GateError("proof is bound to a different API or purpose")
        if not hmac.compare_digest(proof or "", _mac(self._key, ch)):
            raise GateError("factor 2 failed: key proof does not match")
        if ("t", t["tid"]) in self._seen or ("n", ch["nonce"]) in self._seen:
            raise GateError("already used")
        return t

    def consume(self, t: dict, ch: dict) -> None:
        """Marks the ticket and the challenge as used. Raises if either was used before."""
        for used in (("t", t["tid"]), ("n", ch["nonce"])):
            if used in self._seen:
                raise GateError("already used")
        self._seen.update({("t", t["tid"]), ("n", ch["nonce"])})

    def tattoo(self, manifest: dict, tick: int) -> str:
        """A short mark for one arm (one API route): a keyed hash of the audience, the payload digest and the tick. Not secret, but only this key can make it."""
        d = hmac.new(_hk(self._key, b"tattoo", 32), f"{manifest['audience']}|{manifest['digest']}|{int(tick)}".encode(), hashlib.sha256).hexdigest()
        return d[:10]

    def _release(self, manifest, ticket, ch, proof, sender, now):
        t = self.check(manifest, ticket, ch, proof, now)
        self.consume(t, ch)
        if sender is None:
            raise GateError("no sender configured: this module makes no network call")
        return sender(manifest["audience"], manifest["payload"])
