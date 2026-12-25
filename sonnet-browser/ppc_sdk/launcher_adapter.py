"""W4 / T7 — launcher connection for the Sonnet browser.

A launcher opens a game session from a Pop Pass login URL, receives what the
car-nav produced during the drive (the notebook/1 ledger and the score as
.sntab) and closes the session with a manifest of hashes.

    LauncherAdapter      the interface: available / launch / handoff / close
    LocalLauncher        our own city sandbox, files under a session directory
    ThirdPartyLauncher   a placeholder for an outside game launcher; it refuses
                         everything until a licence is in place (licensed=False)

No outside launcher is named or contacted here. Hooking a commercial game
launcher needs that publisher's written permission and its own SDK; until
then the registry only offers "local".
"""

from __future__ import annotations

import hashlib
import json
import time
import uuid
from abc import ABC, abstractmethod
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Callable

from . import keyreg, notebook_item, passlogin, sigma2, sonnetscore, sonnettab

FORMAT = "launchsession/1"


class LaunchError(RuntimeError):
    pass


class LaunchRefused(LaunchError):
    """The login URL was not admitted; `reason` comes from passlogin.admit."""

    def __init__(self, reason: str):
        super().__init__(reason)
        self.reason = reason


class NotLicensedError(LaunchError):
    pass


@dataclass
class Session:
    id: str
    launcher: str
    admission: dict
    opened_at: int
    dir: str | None = None
    files: dict[str, str] = field(default_factory=dict)   # name -> sha256
    closed_at: int | None = None
    challenge: str | None = None                          # keyreg/1 token for this seat (play mode)
    signer: str | None = None                             # σ2 key id of the handed-over score


class LauncherAdapter(ABC):
    name = "abstract"
    licensed = False

    @abstractmethod
    def available(self) -> bool: ...

    @abstractmethod
    def launch(self, url: str, referrer: str | None = None) -> Session: ...

    @abstractmethod
    def handoff(self, session: Session, notebook: dict, score: dict) -> dict: ...

    @abstractmethod
    def close(self, session: Session) -> dict: ...


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


class LocalLauncher(LauncherAdapter):
    """Sessions for our own sandbox. `root` holds one directory per session."""

    name = "local"
    licensed = True

    def __init__(self, root: str | Path, secret: bytes, hosts: tuple[str, ...] | None = None,
                 clock: Callable[[], float] = time.time, registry: keyreg.Registry | None = None,
                 require_sigma: bool = False):
        """With a `registry`, each play session gets a key-registration challenge and a
        σ2-signed score must come from the seat's registered key. `require_sigma`
        also refuses unsigned scores."""
        self.root = Path(root)
        self.registry = registry
        self.require_sigma = require_sigma
        self.secret = secret
        self.hosts = hosts
        self.clock = clock
        self.spent: set[str] = set()
        self.sessions: dict[str, Session] = {}

    def available(self) -> bool:
        return True

    def launch(self, url: str, referrer: str | None = None) -> Session:
        now = int(self.clock())
        a = passlogin.admit(url, self.secret, now, self.spent, referrer=referrer, hosts=self.hosts)
        if not a.ok:
            raise LaunchRefused(a.reason)
        s = Session(uuid.uuid4().hex[:12], self.name, asdict(a), now)
        d = self.root / s.id
        d.mkdir(parents=True)
        s.dir = str(d)
        if self.registry is not None and a.mode == "play":
            s.challenge = keyreg.challenge(a, self.secret, now, (self.hosts or passlogin.game_hosts())[0])
        self.sessions[s.id] = s
        return s

    def register_key(self, session: Session, request: dict) -> dict:
        """Bind the user's σ2 public key to this session's seat (see ppc_sdk.keyreg)."""
        self._open(session)
        if self.registry is None:
            raise LaunchError("this launcher keeps no key registry")
        if request.get("challenge") != session.challenge:
            raise LaunchError("request answers another session's challenge")
        return self.registry.register(request, self.secret, int(self.clock()), seat=session.admission["seat"])

    def _check_signer(self, session: Session, score: dict) -> str | None:
        a = session.admission
        if not score.get("sigma"):
            if self.require_sigma:
                raise LaunchError("unsigned score: this launcher requires a σ2 signature")
            return None
        if self.registry is None:
            return sigma2.verify_score(score)
        trusted = self.registry.trusted(a["round"], a["seat"])
        if not trusted:
            raise LaunchError(f"seat {a['seat']} has no registered key")
        return sigma2.verify_score(score, trusted)

    def _open(self, session: Session) -> Path:
        if self.sessions.get(session.id) is not session:
            raise LaunchError("unknown session")
        if session.closed_at is not None:
            raise LaunchError("session already closed")
        if session.admission["mode"] != "play":
            raise LaunchError("view-only (memorial) session takes no handoff")
        return Path(session.dir)

    def handoff(self, session: Session, notebook: dict, score: dict) -> dict:
        d = self._open(session)
        entries = notebook_item.verify(notebook)          # raises on a broken chain
        signer = self._check_signer(session, sonnetscore.validate(score))
        text = sonnettab.dumps(score)
        files = {"notebook.json": json.dumps(notebook, ensure_ascii=False, indent=1).encode(),
                 "score" + sonnettab.EXT: text.encode()}
        for name, data in files.items():
            (d / name).write_bytes(data)
            session.files[name] = _sha(data)
        session.signer = signer
        return {"entries": entries, "notes": len(score["notes"]), "files": dict(session.files), "signer": signer}

    def close(self, session: Session) -> dict:
        d = self._open(session)
        for name, h in session.files.items():               # nothing changed on disk since handoff
            if _sha((d / name).read_bytes()) != h:
                raise LaunchError(f"{name} changed after handoff")
        session.closed_at = int(self.clock())
        a = session.admission
        manifest = {"format": FORMAT, "id": session.id, "launcher": self.name,
                    "seat": a["seat"], "table": a["table"], "backend": a["backend"], "start": a["start"],
                    "opened_at": session.opened_at, "closed_at": session.closed_at,
                    "files": session.files, "signer": session.signer, "flags": a["flags"]}
        (d / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=1), encoding="utf-8")
        return manifest


class ThirdPartyLauncher(LauncherAdapter):
    """Placeholder for an outside game launcher. Every call refuses until licensed."""

    def __init__(self, name: str = "third-party"):
        self.name = name

    def _refuse(self, *_a, **_k):
        raise NotLicensedError(f"{self.name}: no licence or SDK agreement for this launcher; not connected")

    def available(self) -> bool:
        return False

    launch = handoff = close = _refuse


REGISTRY: dict[str, type[LauncherAdapter]] = {"local": LocalLauncher}


def get(name: str, **kwargs) -> LauncherAdapter:
    if name not in REGISTRY:
        return ThirdPartyLauncher(name)
    return REGISTRY[name](**kwargs)


def demo(root: str | Path, now: int | None = None) -> dict:
    """One drive end to end with a throwaway secret: login URL → session → handoff → manifest."""
    import secrets as _s
    from .inputs import load
    from .ocarina import phrase
    now = int(now if now is not None else time.time())
    secret = _s.token_bytes(32)
    doc = load(str(Path(__file__).parent / "data" / "inputs" / "sample_input.json"))
    t = passlogin.issue(doc, "launcher", secret, now)[0]
    url = passlogin.entry_url(t["ticket"], "launcher", next_path="/carnav")
    reg = keyreg.Registry(Path(root) / "keys.json")
    lau = LocalLauncher(root, secret, clock=lambda: now, registry=reg, require_sigma=True)
    s = lau.launch(url)
    key = sigma2.generate()                                # on a real device: the user's own key
    registered = lau.register_key(s, keyreg.request(s.challenge, key))
    try:
        lau.launch(url)
        replay = "admitted twice"
    except LaunchRefused as e:
        replay = e.reason
    got = lau.handoff(s, notebook_item.sample().to_doc(), sigma2.sign_score(phrase(40, 3.0, "L1"), key))
    man = lau.close(s)
    refused = {}
    for name in ("third-party",):
        try:
            get(name).launch(url)
        except NotLicensedError as e:
            refused[name] = str(e)
    return {"registered": registered, "manifest": man, "handoff": got, "second_launch": replay, "refused": refused}
