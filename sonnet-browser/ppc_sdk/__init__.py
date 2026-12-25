"""PPC SDK — weapon-command items, Action-Replay-style codes and signed story packs
for Physical Prompt Chess (PinkPop OS).

Modules
-------
ppc_sdk.items      item (weapon command) catalog: lighter, laptop, tarot card, toy airplane
ppc_sdk.codes      Action-Replay-style code format: 16-hex-digit lines, conditionals, CRC32
ppc_sdk.runtime    applies codes to the 8-slot command wheel; hash-chained action replay
ppc_sdk.adapters   how a wheel reaches a game: PPC itself, or a publisher's official mod API
ppc_sdk.storypack  .ppcpack: Ed25519-signed story packs for online distribution
ppc_sdk.cli        ``python -m ppc_sdk`` — launcher and pack tooling

Codes act on PPC's own item and command tables, never on another program's
memory. External games are reached only through adapters that use the
publisher's official mod or scripting interface (see ppc_sdk.adapters).
"""

from __future__ import annotations

SDK_VERSION: str = "1.0"
PACK_FORMAT: str = "ppcpack/1"

__all__ = ["SDK_VERSION", "PACK_FORMAT"]
