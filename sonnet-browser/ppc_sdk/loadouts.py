"""Role loadouts: the equipment a character brings into a session.

A loadout is an ordinary code block (ppc_sdk.codes), so it goes through the
same parse/checksum/catalog checks as any story-pack code. When the target is
an external game, the loadout is handed to an adapter (ppc_sdk.adapters) —
the same rules apply: PPC itself, or a publisher's official mod API.
"""

from __future__ import annotations

from dataclasses import dataclass

from ppc_sdk.codes import CodeLine, Op, Phase, encode, parse, set_param_value as sp
from ppc_sdk.items import ItemCatalog, builtin_catalog
from ppc_sdk.runtime import ApplyResult, apply_codes


@dataclass(frozen=True)
class Loadout:
    role: str            # executive role, e.g. "C.E.O" (cure_oracle.amagi_executive)
    title_ja: str
    codes: str           # encoded code block incl. END/CRC

    def apply(self, phase: Phase = Phase.ACTION_PHASE, catalog: ItemCatalog | None = None) -> ApplyResult:
        return apply_codes(parse(self.codes), catalog or builtin_catalog(), phase)


def ceo_commander() -> Loadout:
    """C.E.O — fleet commander. Energy blade in gold, lighter, laptop on MENTE,
    toy airplane as the drone-fleet scout (range maxed during meetings)."""
    return Loadout(
        role="C.E.O",
        title_ja="C.E.O 艦隊司令装備",
        codes=encode([
            CodeLine(Op.GIVE_ITEM, 0x0005, 0, 0),                    # slot 0: energy blade
            CodeLine(Op.BIND_ACTION, 0x0005, 0, 0),                  #   ignite
            CodeLine(Op.SET_PARAM, 0x0005, 0, sp(0, 2)),             #   colour gold
            CodeLine(Op.SET_PARAM, 0x0005, 0, sp(1, 10)),            #   full length
            CodeLine(Op.GIVE_ITEM, 0x0001, 0, 1),                    # slot 1: oil lighter
            CodeLine(Op.BIND_ACTION, 0x0001, 2, 1),                  #   engrave_reveal
            CodeLine(Op.GIVE_ITEM, 0x0002, 0, 2),                    # slot 2: laptop
            CodeLine(Op.BIND_ACTION, 0x0002, 2, 2),                  #   show_mente
            CodeLine(Op.GIVE_ITEM, 0x0004, 0, 3),                    # slot 3: toy airplane
            CodeLine(Op.BIND_ACTION, 0x0004, 2, 3),                  #   scout
            CodeLine(Op.IF_PHASE, value=Phase.MEETING_PHASE),
            CodeLine(Op.SET_PARAM, 0x0004, 2, sp(0, 8)),             #   meeting: range 8
        ]),
    )


LOADOUTS = {"ceo": ceo_commander}


def get_loadout(name: str) -> Loadout:
    try:
        return LOADOUTS[name]()
    except KeyError:
        raise KeyError(f"unknown loadout {name!r}; known: {', '.join(sorted(LOADOUTS))}") from None
