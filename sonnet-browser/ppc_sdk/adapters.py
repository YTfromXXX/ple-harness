"""How a command wheel reaches a game.

There are exactly two integration kinds:

NATIVE            PPC's own client/server (this repo). Online play is fine:
                  the PPC server is the authority.
OFFICIAL_MOD_API  another publisher's game, through the mod or scripting
                  interface that publisher provides and permits. Offline
                  by default; online only with a reference to the
                  publisher's written permission (policy_url).

Memory patching, code injection and anti-cheat bypass are deliberately not
an integration kind, so an adapter of that sort cannot be registered.
Before targeting a purchased game, read its publisher's current mod policy
(Rockstar's published PC mod guidance, for example, covers single-player
only and excludes online play).
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Protocol

from ppc_sdk.runtime import CommandWheel


class Integration(str, Enum):
    NATIVE = "native"
    OFFICIAL_MOD_API = "official_mod_api"


@dataclass(frozen=True)
class AdapterInfo:
    name: str
    integration: Integration
    online_allowed: bool = False
    policy_url: str | None = None   # publisher permission for online use

    def __post_init__(self) -> None:
        if not isinstance(self.integration, Integration):
            raise ValueError("integration must be an Integration member")
        if (self.integration is Integration.OFFICIAL_MOD_API and self.online_allowed
                and not (self.policy_url or "").startswith("https://")):
            raise ValueError("online use of a third-party game needs the publisher's policy_url")


class GameAdapter(Protocol):
    info: AdapterInfo

    def deliver(self, wheel: CommandWheel, events: list[int]) -> dict: ...


class PPCNativeAdapter:
    """Delivers the wheel to the PPC game as a JSON command payload."""

    info = AdapterInfo(name="ppc-native", integration=Integration.NATIVE, online_allowed=True)

    def deliver(self, wheel: CommandWheel, events: list[int]) -> dict:
        return {
            "adapter": self.info.name,
            "commands": [
                {"slot": i, "item": s.item_id, "action": s.action_id, "params": s.params}
                for i, s in enumerate(wheel.slots) if s.item_id is not None
            ],
            "story_events": list(events),
        }


class AdapterRegistry:
    def __init__(self) -> None:
        self._adapters: dict[str, GameAdapter] = {}

    def register(self, adapter: GameAdapter) -> None:
        info = getattr(adapter, "info", None)
        if not isinstance(info, AdapterInfo):
            raise ValueError("adapter.info must be an AdapterInfo")
        if info.name in self._adapters:
            raise ValueError(f"adapter {info.name} already registered")
        self._adapters[info.name] = adapter

    def get(self, name: str) -> GameAdapter:
        return self._adapters[name]

    def for_session(self, name: str, online: bool) -> GameAdapter:
        adapter = self.get(name)
        if online and not adapter.info.online_allowed:
            raise PermissionError(f"adapter {name} is not allowed in online sessions")
        return adapter


def default_registry() -> AdapterRegistry:
    reg = AdapterRegistry()
    reg.register(PPCNativeAdapter())
    return reg
