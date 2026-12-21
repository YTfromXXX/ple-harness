"""QPU Pop Pass as a game login: one signed ticket per seat, opened by a URL.

A player reaches the game from one of today's ads, and each ad becomes an entry channel:
    iqpar     the IQ Par scorecard ad (QR on the card)
    poppass   the QPU Pop Pass ticket board
    campaign  the IBM quantum campaign / Backend League page
    kaggle    a Kaggle notebook output (stand-in: chartui/ple-key-check)
    launcher  the ppc_sdk CLI launcher

Entry URL:   https://<game host>/play?t=<ticket>&src=<channel>[&next=/path]
Ticket:      base64url(payload) "." base64url(HMAC-SHA256(secret, payload))
Payload:     v, round, seat, backend, kind (pass|memorial), ch, iat, exp, nonce
             Published values only: no game_qubits, no player identity.

`admit()` decides whether a URL opens a session. It never trusts the channel
or the referrer for anything but the starting screen: the seat, backend and
expiry come only from the signed payload. Each ticket opens one session
(the nonce is spent). `next` must be a local path, or it is reset to "/".
The secret comes from PPC_PASS_SECRET; `simulate()` uses a throwaway one.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import ipaddress
import json
import os
import secrets
import urllib.parse
from dataclasses import asdict, dataclass, field
from typing import Iterable

from .inputdevice import WINDS
from .inputs import SEAT_IDS

SECRET_ENV = "PPC_PASS_SECRET"
HOSTS_ENV = "PPC_GAME_HOSTS"
DEFAULT_HOSTS = ("play.example.test", "localhost", "127.0.0.1")
CHANNELS = {  # channel -> first screen after login
    "iqpar": "scorecard",
    "poppass": "seat_board",
    "campaign": "league",
    "kaggle": "notebook_replay",
    "launcher": "chapter_select",
}
STAND_IN_NOTEBOOK = "https://www.kaggle.com/code/chartui/ple-key-check"
REFERRERS = (  # (host, path prefix, channel) — a hint only, never proof
    ("www.kaggle.com", "/code/chartui/", "kaggle"),
    ("claude.ai", "/artifact/", "campaign"),
)
KNOWN_PARAMS = {"t", "src", "next"}
MAX_URL = 2048
TTL = 7 * 24 * 3600


class TicketError(ValueError):
    pass


def secret_from_env() -> bytes:
    value = os.environ.get(SECRET_ENV, "")
    if len(value) < 32:
        raise TicketError(f"{SECRET_ENV} must be set to at least 32 characters")
    return value.encode()


def game_hosts() -> tuple[str, ...]:
    env = os.environ.get(HOSTS_ENV, "")
    return tuple(h.strip().lower() for h in env.split(",") if h.strip()) or DEFAULT_HOSTS


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def _unb64(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def _sign(secret: bytes, body: bytes) -> bytes:
    return hmac.new(secret, body, hashlib.sha256).digest()


def encode(payload: dict, secret: bytes) -> str:
    body = json.dumps(payload, separators=(",", ":"), sort_keys=True).encode()
    return f"{_b64(body)}.{_b64(_sign(secret, body))}"


def decode(ticket: str, secret: bytes) -> dict:
    try:
        body_b64, sig_b64 = ticket.split(".")
        body, sig = _unb64(body_b64), _unb64(sig_b64)
    except (ValueError, TypeError) as e:
        raise TicketError("malformed ticket") from e
    if not hmac.compare_digest(sig, _sign(secret, body)):
        raise TicketError("bad signature")
    try:
        payload = json.loads(body)
    except ValueError as e:
        raise TicketError("malformed ticket") from e
    if payload.get("v") != 1 or payload.get("seat") not in SEAT_IDS:
        raise TicketError("unsupported ticket")
    return payload


def issue(doc: dict, channel: str, secret: bytes, now: int, ttl: int = TTL) -> list[dict]:
    """One ticket per seat of a normalised ppcinput/1 document."""
    if channel not in CHANNELS:
        raise TicketError(f"unknown channel {channel!r}")
    qp = doc.get("qpu_pass") or {}
    out = []
    for s in qp.get("seats", []):
        payload = {"v": 1, "round": qp["round"], "seat": s["seat"], "backend": s["backend"],
                   "kind": "memorial" if s["status"] == "retired" else "pass", "ch": channel,
                   "iat": now, "exp": now + ttl, "nonce": secrets.token_hex(8)}
        out.append({"seat": s["seat"], "backend": s["backend"], "ticket": encode(payload, secret)})
    return out


def entry_url(ticket: str, channel: str, host: str = DEFAULT_HOSTS[0], next_path: str | None = None) -> str:
    q = {"t": ticket, "src": channel}
    if next_path:
        q["next"] = next_path
    return f"https://{host}/play?{urllib.parse.urlencode(q)}"


def _local_path(value: str | None) -> tuple[str, bool]:
    """A safe in-game path for `next`; the flag says it had to be replaced."""
    if not value:
        return "/", False
    p = urllib.parse.urlsplit(value)
    if (p.scheme or p.netloc or not value.startswith("/") or value.startswith("//")
            or "\\" in value or any(ord(c) < 32 for c in value)):
        return "/", True
    return value, False


def _host_ok(parts: urllib.parse.SplitResult, hosts: Iterable[str]) -> bool:
    host = (parts.hostname or "").lower()
    if host not in set(hosts):
        return False
    if parts.scheme == "https":
        return True
    try:
        loop = host == "localhost" or ipaddress.ip_address(host).is_loopback
    except ValueError:
        loop = False
    return parts.scheme == "http" and loop


def referrer_channel(referrer: str | None) -> str | None:
    if not referrer:
        return None
    p = urllib.parse.urlsplit(referrer)
    for host, prefix, ch in REFERRERS:
        if (p.hostname or "").lower() == host and p.path.startswith(prefix):
            return ch
    return "foreign"


@dataclass
class Admission:
    ok: bool
    reason: str
    seat: str | None = None
    backend: str | None = None
    table: str | None = None
    mode: str | None = None          # play | view (memorial tickets)
    start: str | None = None
    next: str = "/"
    flags: list[str] = field(default_factory=list)
    round: int | None = None


def admit(url: str, secret: bytes, now: int, spent: set[str], referrer: str | None = None,
          hosts: Iterable[str] | None = None) -> Admission:
    """Decide whether `url` opens a game session. Spends the ticket's nonce on success."""
    if len(url) > MAX_URL:
        return Admission(False, "url too long")
    parts = urllib.parse.urlsplit(url.strip())
    if parts.scheme not in ("https", "http"):
        return Admission(False, f"scheme {parts.scheme or '(none)'} refused")
    if not _host_ok(parts, hosts or game_hosts()):
        return Admission(False, "not a game host")
    if parts.path != "/play":
        return Admission(False, "not the login path")
    q = urllib.parse.parse_qs(parts.query, keep_blank_values=True)
    flags = []
    extra = sorted(k for k in q if k not in KNOWN_PARAMS and not k.startswith("utm_"))
    if extra:
        flags.append("ignored params: " + ",".join(extra))
    if any(len(q.get(k, [])) > 1 for k in KNOWN_PARAMS):
        return Admission(False, "repeated parameter")
    ticket = (q.get("t") or [""])[0]
    if not ticket:
        return Admission(False, "no ticket")
    try:
        p = decode(ticket, secret)
    except TicketError as e:
        return Admission(False, str(e))
    if now >= int(p["exp"]):
        return Admission(False, "expired")
    if now < int(p["iat"]) - 300:
        return Admission(False, "not yet valid")
    if p["nonce"] in spent:
        return Admission(False, "already used")
    src = (q.get("src") or [""])[0]
    channel = src if src in CHANNELS else p["ch"]
    if src and src not in CHANNELS:
        flags.append(f"unknown src {src!r}")
    ref = referrer_channel(referrer)
    if ref == "foreign":
        flags.append("foreign referrer")
    elif ref and ref != channel:
        flags.append(f"src {channel} but referrer {ref}")
    nxt, replaced = _local_path((q.get("next") or [None])[0])
    if replaced:
        flags.append("next reset to /")
    spent.add(p["nonce"])
    memorial = p["kind"] == "memorial"
    return Admission(True, "admitted", seat=p["seat"], backend=p["backend"],
                     table=WINDS[SEAT_IDS.index(p["seat"]) % 4], mode="view" if memorial else "play",
                     start="seat_board" if memorial else CHANNELS[channel], next=nxt, flags=flags,
                     round=p.get("round"))


def _retamper(ticket: str, **changes) -> str:
    body, sig = ticket.split(".")
    payload = json.loads(_unb64(body))
    payload.update(changes)
    return f"{_b64(json.dumps(payload, separators=(',', ':'), sort_keys=True).encode())}.{sig}"


def simulate(doc: dict, now: int, secret: bytes | None = None) -> list[dict]:
    """Entry from many URLs against tickets issued for `doc` (a normalised ppcinput/1)."""
    secret = secret or secrets.token_bytes(32)
    host = DEFAULT_HOSTS[0]
    t = {x["seat"]: x["ticket"] for x in issue(doc, "poppass", secret, now)}
    seats = list(t)
    a = seats[0]
    fresh = lambda s=a: issue({"qpu_pass": {"round": doc["qpu_pass"]["round"], "seats": [
        next(x for x in doc["qpu_pass"]["seats"] if x["seat"] == s)]}}, "poppass", secret, now)[0]["ticket"]
    retired = dict(next(x for x in doc["qpu_pass"]["seats"] if x["seat"] == a), status="retired")
    memorial = issue({"qpu_pass": {"round": 1, "seats": [retired]}}, "poppass", secret, now)[0]["ticket"]
    cases = [
        ("IQ Par ad QR", entry_url(t[a], "iqpar"), None),
        ("Pop Pass ticket board", entry_url(t[seats[1 % len(seats)]], "poppass"), None),
        ("Campaign page (artifact)", entry_url(t[seats[2 % len(seats)]], "campaign"), "https://claude.ai/artifact/EXAMPLE"),
        ("Kaggle notebook output", entry_url(t[seats[3 % len(seats)]], "kaggle"), STAND_IN_NOTEBOOK),
        ("Same ticket again (replay)", entry_url(t[a], "iqpar"), None),
        ("Seat edited in ticket", entry_url(_retamper(fresh(), seat="P"), "poppass"), None),
        ("Expired ticket", entry_url(fresh(), "poppass"), "@expired"),
        ("Look-alike host", entry_url(fresh(), "poppass", host="play.example.test.evil.example"), None),
        ("http on a public host", entry_url(fresh(), "poppass").replace("https://", "http://"), None),
        ("javascript: URL", "javascript:alert(document.cookie)", None),
        ("Open redirect via next", entry_url(fresh(), "poppass", next_path="https://evil.example/"), None),
        ("Protocol-relative next", entry_url(fresh(), "poppass", next_path="//evil.example"), None),
        ("Safe in-game next", entry_url(fresh(), "poppass", next_path="/round/1/seat"), None),
        ("src says campaign, came from Kaggle", entry_url(fresh(), "campaign"), STAND_IN_NOTEBOOK),
        ("Another account's notebook", entry_url(fresh(), "kaggle"), "https://www.kaggle.com/code/someone-else/copy"),
        ("Extra game_qubits param", entry_url(fresh(), "poppass") + "&game_qubits=999&utm_source=x", None),
        ("Two tickets in one URL", entry_url(fresh(), "poppass") + "&t=" + fresh(), None),
        ("No ticket", f"https://{host}/play?src=iqpar", None),
        ("Memorial (retired) seat", entry_url(memorial, "poppass"), None),
    ]
    spent: set[str] = set()
    rows = []
    for name, url, ref in cases:
        when = now + TTL + 1 if ref == "@expired" else now
        ref = None if ref == "@expired" else ref
        adm = admit(url, secret, when, spent, referrer=ref)
        rows.append({"case": name, "url": url, "referrer": ref, "at": when, **asdict(adm)})
    return rows
