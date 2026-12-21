"""Weapon-command item catalog.

Each item has a stable numeric index (used inside codes), a slug id, a
high-resolution asset budget and a list of actions with bounded parameters.
Codes can only refer to items and actions registered here, and parameter
values are range-checked against ParamSpec.
"""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field
from enum import Enum
from typing import Iterator

_SLUG_RE = re.compile(r"^[a-z][a-z0-9_]{1,31}$")

MAX_ITEM_INDEX = 0xFFFF
MAX_ACTIONS = 0xFF
MAX_PARAMS = 0xFF
MAX_PARAM_VALUE = 0xFFFFFF  # 24 bits inside a SET_PARAM code line


class ItemCategory(str, Enum):
    LIGHTER = "lighter"
    LAPTOP = "laptop"
    CARD = "card"
    TOY_VEHICLE = "toy_vehicle"
    BLADE = "blade"


@dataclass(frozen=True)
class ParamSpec:
    name: str
    minimum: int
    maximum: int
    default: int

    def __post_init__(self) -> None:
        if not _SLUG_RE.match(self.name):
            raise ValueError(f"param name {self.name!r} is not a slug")
        if not 0 <= self.minimum <= self.default <= self.maximum <= MAX_PARAM_VALUE:
            raise ValueError(f"param {self.name}: need 0 <= min <= default <= max <= {MAX_PARAM_VALUE}")


@dataclass(frozen=True)
class ActionSpec:
    action_id: str
    name_ja: str
    params: tuple[ParamSpec, ...] = ()
    cooldown_ticks: int = 0

    def __post_init__(self) -> None:
        if not _SLUG_RE.match(self.action_id):
            raise ValueError(f"action id {self.action_id!r} is not a slug")
        if len(self.params) > MAX_PARAMS:
            raise ValueError("too many params")


@dataclass(frozen=True)
class AssetSpec:
    model: str            # glTF 2.0 binary inside the item's asset bundle
    texture_px: int       # base-colour texture edge length
    triangle_budget: int  # LOD0 triangle cap

    def __post_init__(self) -> None:
        if not self.model.endswith(".glb") or "/" in self.model or ".." in self.model:
            raise ValueError("model must be a bare .glb file name")
        if self.texture_px not in (512, 1024, 2048, 4096, 8192):
            raise ValueError("texture_px must be a power of two from 512 to 8192")
        if not 0 < self.triangle_budget <= 500_000:
            raise ValueError("triangle_budget must be 1..500000")


@dataclass(frozen=True)
class ItemSpec:
    item_id: str
    index: int
    name_ja: str
    category: ItemCategory
    asset: AssetSpec
    actions: tuple[ActionSpec, ...] = field(default_factory=tuple)

    def __post_init__(self) -> None:
        if not _SLUG_RE.match(self.item_id):
            raise ValueError(f"item id {self.item_id!r} is not a slug")
        if not 1 <= self.index <= MAX_ITEM_INDEX:
            raise ValueError("item index must be 1..65535")
        if not self.actions or len(self.actions) > MAX_ACTIONS:
            raise ValueError("an item needs 1..255 actions")
        ids = [a.action_id for a in self.actions]
        if len(set(ids)) != len(ids):
            raise ValueError(f"duplicate action ids in {self.item_id}")

    def action(self, index: int) -> ActionSpec:
        if not 0 <= index < len(self.actions):
            raise KeyError(f"{self.item_id} has no action #{index}")
        return self.actions[index]

    def to_dict(self) -> dict:
        d = asdict(self)
        d["category"] = self.category.value
        return d


class ItemCatalog:
    def __init__(self, items: list[ItemSpec] | None = None) -> None:
        self._by_id: dict[str, ItemSpec] = {}
        self._by_index: dict[int, ItemSpec] = {}
        for item in items or []:
            self.register(item)

    def register(self, item: ItemSpec) -> None:
        if item.item_id in self._by_id:
            raise ValueError(f"item id {item.item_id} already registered")
        if item.index in self._by_index:
            raise ValueError(f"item index {item.index:#06x} already registered")
        self._by_id[item.item_id] = item
        self._by_index[item.index] = item

    def get(self, item_id: str) -> ItemSpec:
        return self._by_id[item_id]

    def by_index(self, index: int) -> ItemSpec:
        try:
            return self._by_index[index]
        except KeyError:
            raise KeyError(f"no item with index {index:#06x}") from None

    def __iter__(self) -> Iterator[ItemSpec]:
        return iter(sorted(self._by_index.values(), key=lambda i: i.index))

    def __len__(self) -> int:
        return len(self._by_id)


def builtin_catalog() -> ItemCatalog:
    """The launch items. Brand and franchise names (e.g. Zippo, Lightsaber)
    are not used: original designs avoid needing a trademark licence."""
    return ItemCatalog([
        ItemSpec(
            item_id="oil_lighter", index=0x0001, name_ja="オリジナル・オイルライター",
            category=ItemCategory.LIGHTER,
            asset=AssetSpec(model="oil_lighter.glb", texture_px=4096, triangle_budget=60_000),
            actions=(
                ActionSpec("flip_open", "フタを開ける"),
                ActionSpec("ignite", "着火", (ParamSpec("flame_height", 1, 10, 3),), cooldown_ticks=2),
                ActionSpec("engrave_reveal", "刻印を浮かび上がらせる", (ParamSpec("pattern", 0, 255, 0),)),
            ),
        ),
        ItemSpec(
            item_id="laptop", index=0x0002, name_ja="ノートパソコン",
            category=ItemCategory.LAPTOP,
            asset=AssetSpec(model="laptop.glb", texture_px=2048, triangle_budget=40_000),
            actions=(
                ActionSpec("open_lid", "画面を開く"),
                ActionSpec("hack_terminal", "端末に侵入", (ParamSpec("difficulty", 1, 5, 2),), cooldown_ticks=10),
                ActionSpec("show_mente", "MENTE スコアを表示"),
            ),
        ),
        ItemSpec(
            item_id="tarot_card", index=0x0003, name_ja="タロットカード",
            category=ItemCategory.CARD,
            asset=AssetSpec(model="tarot_card.glb", texture_px=2048, triangle_budget=2_000),
            actions=(
                ActionSpec("draw", "カードを引く", (ParamSpec("arcana", 0, 21, 0),)),
                ActionSpec("reveal", "表にする"),
                ActionSpec("throw", "投げる", (ParamSpec("power", 1, 10, 5),), cooldown_ticks=3),
            ),
        ),
        ItemSpec(
            item_id="toy_airplane", index=0x0004, name_ja="飛行機のおもちゃ",
            category=ItemCategory.TOY_VEHICLE,
            asset=AssetSpec(model="toy_airplane.glb", texture_px=2048, triangle_budget=20_000),
            actions=(
                ActionSpec("launch", "飛ばす", (ParamSpec("speed", 1, 10, 4),), cooldown_ticks=5),
                ActionSpec("loop", "宙返り"),
                ActionSpec("scout", "偵察", (ParamSpec("range", 1, 8, 3),), cooldown_ticks=8),
            ),
        ),
        ItemSpec(
            item_id="energy_blade", index=0x0005, name_ja="バトルフィールド・エナジーブレード",
            category=ItemCategory.BLADE,
            asset=AssetSpec(model="energy_blade.glb", texture_px=4096, triangle_budget=80_000),
            actions=(
                # colour: 0 = pink #FF69B4, 1 = QPU blue #00c8c0, 2 = gold #f5c518
                ActionSpec("ignite", "刃を展開", (ParamSpec("colour", 0, 2, 0),
                                                 ParamSpec("blade_length", 1, 10, 8))),
                ActionSpec("swing", "斬る", (ParamSpec("power", 1, 10, 5),), cooldown_ticks=2),
                ActionSpec("parry", "受け流す", cooldown_ticks=4),
                ActionSpec("retract", "刃を収める"),
            ),
        ),
    ])
