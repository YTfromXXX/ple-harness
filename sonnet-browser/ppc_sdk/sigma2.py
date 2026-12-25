"""σ2 — per-user Ed25519 signatures for sonnetscore/1, with BIP39 key backup.

σ1 (`sonnetscore.sign`) is HMAC-SHA256 with one shared key. Whoever holds that
key can sign for anyone, so it is never handed to users. σ2 replaces it for
anything a user signs:

    each user        makes an Ed25519 key on their own device (or restores it
                     from a BIP39 mnemonic) and keeps the private half there
    we distribute    this spec and the verifier (Python here, the browser copy
                     in desktop/sonnet/sigma2.js) — nothing secret
    the server       stores public keys only, e.g. registered at Pop Pass login

Signature string, kept in the score's `sigma` field and the `.sntab`
`#sigma` line:
    s2:<public key, base64url 43>:<signature, base64url 86>
Signed bytes: b"sonnetscore/1 sigma2\\0" + sonnetscore.canonical(score).

Key backup (optional): BIP39 English mnemonic, 12-24 words
    seed = PBKDF2-HMAC-SHA512(NFKD(words), "mnemonic" + NFKD(passphrase), 2048)
    key  = SLIP-0010 ed25519, path m/8017'/0'/<account>' (all hardened)
8017 is this project's own purpose number, not a registered wallet path, so
keys derived here differ from any wallet's keys for the same words. Use a
mnemonic made for Sonnet, not a wallet's: the words themselves are the secret,
and they never leave the device (not to a server, Kaggle or a chat).

The word list is the BIP39 English list (2048 words), as shipped by
trezor/python-mnemonic (MIT); its SHA-256 is checked on load.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
import unicodedata
from dataclasses import dataclass
from pathlib import Path

from .sonnetscore import ScoreError, canonical, validate

PREFIX = "s2"
DOMAIN = b"sonnetscore/1 sigma2\x00"
PURPOSE = 8017
WORDLIST_SHA256 = "2f5eed53a4727b4bf8880d8f3f199efc90e58503646d9ff8eff3a2ed3b24dbda"
HARD = 0x80000000


class SigmaError(ScoreError):
    pass


def _words() -> list[str]:
    data = (Path(__file__).parent / "data" / "bip39_english.txt").read_bytes()
    if hashlib.sha256(data).hexdigest() != WORDLIST_SHA256:
        raise SigmaError("BIP39 word list does not match its checksum")
    return data.decode().split()


WORDS = _words()
INDEX = {w: i for i, w in enumerate(WORDS)}


def _b64(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def _unb64(s: str) -> bytes:
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def _nfkd(s: str) -> str:
    return unicodedata.normalize("NFKD", s)


# ---------- BIP39 ----------

def entropy_to_mnemonic(entropy: bytes) -> str:
    if len(entropy) not in (16, 20, 24, 28, 32):
        raise SigmaError("entropy must be 128-256 bits in steps of 32")
    cs = len(entropy) * 8 // 32
    bits = int.from_bytes(entropy, "big") << cs | hashlib.sha256(entropy).digest()[0] >> (8 - cs)
    n = (len(entropy) * 8 + cs) // 11
    return " ".join(WORDS[(bits >> (11 * (n - 1 - i))) & 2047] for i in range(n))


def mnemonic_to_entropy(mnemonic: str) -> bytes:
    words = _nfkd(mnemonic).lower().split()
    if len(words) not in (12, 15, 18, 21, 24):
        raise SigmaError("a mnemonic has 12, 15, 18, 21 or 24 words")
    bad = [w for w in words if w not in INDEX]
    if bad:
        raise SigmaError(f"not in the BIP39 English list: {', '.join(bad[:3])}")
    bits = 0
    for w in words:
        bits = bits << 11 | INDEX[w]
    cs = len(words) * 11 // 33
    entropy = (bits >> cs).to_bytes(len(words) * 11 * 32 // 33 // 8, "big")
    if bits & ((1 << cs) - 1) != hashlib.sha256(entropy).digest()[0] >> (8 - cs):
        raise SigmaError("checksum does not match (a word is wrong or out of order)")
    return entropy


def new_mnemonic(words: int = 12) -> str:
    return entropy_to_mnemonic(secrets.token_bytes(words * 11 * 32 // 33 // 8))


def mnemonic_to_seed(mnemonic: str, passphrase: str = "") -> bytes:
    mnemonic_to_entropy(mnemonic)                           # refuse typos before deriving
    m = " ".join(_nfkd(mnemonic).lower().split())
    return hashlib.pbkdf2_hmac("sha512", m.encode(), ("mnemonic" + _nfkd(passphrase)).encode(), 2048)


# ---------- SLIP-0010 (ed25519: hardened only) ----------

def slip10(seed: bytes, path: list[int]) -> tuple[bytes, bytes]:
    i = hmac.new(b"ed25519 seed", seed, hashlib.sha512).digest()
    key, chain = i[:32], i[32:]
    for idx in path:
        if idx < HARD:
            raise SigmaError("ed25519 supports hardened derivation only")
        i = hmac.new(chain, b"\x00" + key + idx.to_bytes(4, "big"), hashlib.sha512).digest()
        key, chain = i[:32], i[32:]
    return key, chain


def path(account: int = 0) -> list[int]:
    return [PURPOSE | HARD, HARD, account | HARD]


# ---------- keys and signatures ----------

def _ed():
    try:
        from cryptography.hazmat.primitives.asymmetric import ed25519
    except ImportError as e:                                # pragma: no cover
        raise SigmaError("σ2 needs the 'cryptography' package") from e
    return ed25519


@dataclass(frozen=True)
class Key:
    private: bytes = b""                                    # 32-byte Ed25519 seed; empty = verify only
    public: bytes = b""

    @property
    def id(self) -> str:
        return key_id(self.public)

    def __repr__(self) -> str:                              # never print the private half
        return f"Key(id={self.id}, private={'yes' if self.private else 'no'})"


def key_from_private(priv: bytes) -> Key:
    from cryptography.hazmat.primitives import serialization as s
    pub = _ed().Ed25519PrivateKey.from_private_bytes(priv).public_key().public_bytes(s.Encoding.Raw, s.PublicFormat.Raw)
    return Key(priv, pub)


def generate() -> Key:
    return key_from_private(secrets.token_bytes(32))


def key_from_mnemonic(mnemonic: str, passphrase: str = "", account: int = 0) -> Key:
    return key_from_private(slip10(mnemonic_to_seed(mnemonic, passphrase), path(account))[0])


def key_id(public: bytes) -> str:
    """Short public handle, safe to show and to store server side."""
    return hashlib.sha256(public).hexdigest()[:16]


def message(score: dict) -> bytes:
    return DOMAIN + canonical(validate(score))


def sign_score(score: dict, key: Key) -> dict:
    if not key.private:
        raise SigmaError("a public key cannot sign")
    sig = _ed().Ed25519PrivateKey.from_private_bytes(key.private).sign(message(score))
    return dict(score, sigma=f"{PREFIX}:{_b64(key.public)}:{_b64(sig)}")


def parse(sigma: str | None) -> tuple[bytes, bytes]:
    parts = (sigma or "").split(":")
    if len(parts) != 3 or parts[0] != PREFIX:
        raise SigmaError("not a σ2 signature (s2:<key>:<sig>)")
    try:
        pub, sig = _unb64(parts[1]), _unb64(parts[2])
    except ValueError as e:
        raise SigmaError("σ2: bad base64url") from e
    if len(pub) != 32 or len(sig) != 64:
        raise SigmaError("σ2: key must be 32 bytes and signature 64")
    return pub, sig


def verify_score(score: dict, trusted: set[str] | None = None) -> str:
    """Returns the signer's key id. Raises if the signature is bad, or if
    `trusted` (a set of key ids) is given and the signer is not in it."""
    pub, sig = parse(score.get("sigma"))
    try:
        _ed().Ed25519PublicKey.from_public_bytes(pub).verify(sig, message(score))
    except Exception as e:
        if isinstance(e, ScoreError):
            raise
        raise SigmaError("σ2: signature does not match this score") from e
    kid = key_id(pub)
    if trusted is not None and kid not in trusted:
        raise SigmaError(f"σ2: key {kid} is not registered")
    return kid


def sign_bytes(key: Key, msg: bytes) -> bytes:
    if not key.private:
        raise SigmaError("a public key cannot sign")
    return _ed().Ed25519PrivateKey.from_private_bytes(key.private).sign(msg)


def verify_bytes(public: bytes, sig: bytes, msg: bytes) -> bool:
    try:
        _ed().Ed25519PublicKey.from_public_bytes(public).verify(sig, msg)
        return True
    except Exception:
        return False
