"""cure_oracle/sonnet_score_public_engine.py — Sonnet Score Public Engine.

cure-S1-r47 — B地点第五十画面 (Phase BC / S1 milestone)
ワトソンの部屋(FIKUマス×全世界会議CPU複合体) × Gemini-Candy-Flash個別API鍵
× バナーフィードバック(ゲーム進行連動ポップアップ) × スコアリスト(スマートコントラクト形式)
× Sonnet-Score-API パブリック配布.

S1 マイルストーン:
  r47 は cure-S1-r47 として新シリーズ S1 の起点となる.
  Sonnet-Score-API を外部公開し、古典楽譜/即興音楽スコアを
  .cure / .imp / .hyb 拡張子に格納してユーザーがスマートコントラクト形式で記録する.

ワトソンの部屋 (Watson Room):
  天城シミュレーションフィールド内のFIKUグリッド (7×7 = 49セル).
  各セルが全世界会議CPUの1コアに対応.
  プレイヤーはAPIスロットを増設しパラメーターを調整できる.

Gemini-Candy-Flash-API:
  プレイヤーが個別にAPI鍵を増設した際にベンチマーク/イベントを発火.
  GeminiCandyFlash (cure_oracle.gemini_candy) との連携を想定.

バナーポップアップ:
  ゲーム状態(GAME_START/PHASE_CHANGE/BINGO_ACHIEVED/SLOT_ADDED/SCORE_RECORDED)
  に応じてポップアップを慎重に配置.

スコアリスト:
  .cure 古典楽譜 / .imp 即興音楽 / .hyb ハイブリッド
  コンテンツハッシュ(Keccak-256ライク) + スマートコントラクト状態(DRAFT→SIGNED→VERIFIED→ARCHIVED)
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from enum import Enum
from typing import Optional
import uuid

# ── constants ─────────────────────────────────────────────────────────────────

CURRENT_REV: int = 47
SPEC_REV: str = "cure-S1-r47"           # S1 マイルストーン
S1_MILESTONE: str = "S1"

WATSON_ROOM_GRID: int = 7               # 7×7 FIKU グリッド = 49セル
WATSON_ROOM_CELLS: int = WATSON_ROOM_GRID * WATSON_ROOM_GRID  # 49
MAX_API_SLOTS_PER_PLAYER: int = 7       # プレイヤーあたり最大スロット数
GEMINI_CANDY_FLASH_VERSION: str = "2.0" # Gemini-Candy-Flash API バージョン
AMAGI_WATSON_BONUS: float = 0.820       # 天城ワトソンボーナス
AMAGI_SEED: int = 1968
SCORE_EXT_CLASSICAL: str = ".cure"      # 古典楽譜拡張子
SCORE_EXT_IMPROVISED: str = ".imp"      # 即興音楽拡張子
SCORE_EXT_HYBRID: str = ".hyb"          # ハイブリッド拡張子
BANNER_MAX_POPUPS: int = 5              # 最大ポップアップ数


# ── enums ─────────────────────────────────────────────────────────────────────

class FikuMas(str, Enum):
    """FIKUマス — ワトソンの部屋グリッドセル形状."""
    LINE     = "LINE"      # 一列縦隊
    CIRCLE   = "CIRCLE"    # 包囲陣形
    CROSS    = "CROSS"     # 十字封鎖
    TRIANGLE = "TRIANGLE"  # 三角連携
    SPIRAL   = "SPIRAL"    # 追跡螺旋
    KNOT     = "KNOT"      # 陣営交差点
    MOUNTAIN = "MOUNTAIN"  # 富士山型陣形


class ApiSlotType(str, Enum):
    GEMINI_CANDY_FLASH = "GEMINI_CANDY_FLASH"  # Gemini-Candy-Flash
    SS_FEEDBACK        = "SS_FEEDBACK"          # ss feedbacksystem
    GLOBAL_COUNCIL     = "GLOBAL_COUNCIL"       # 全世界広告会議
    SONNET_SCORE       = "SONNET_SCORE"         # Sonnet-Score-API


class ScoreFormat(str, Enum):
    CLASSICAL  = "CLASSICAL"   # 古典楽譜 (.cure)
    IMPROVISED = "IMPROVISED"  # 即興音楽 (.imp)
    HYBRID     = "HYBRID"      # ハイブリッド (.hyb)


class BannerPopupTrigger(str, Enum):
    GAME_START     = "GAME_START"      # ゲーム開始時
    PHASE_CHANGE   = "PHASE_CHANGE"    # フェーズ切替時
    BINGO_ACHIEVED = "BINGO_ACHIEVED"  # BINGO達成時
    SLOT_ADDED     = "SLOT_ADDED"      # スロット増設時
    SCORE_RECORDED = "SCORE_RECORDED"  # スコア記録時


class SmartContractState(str, Enum):
    DRAFT    = "DRAFT"     # 草稿
    SIGNED   = "SIGNED"    # 署名済み
    VERIFIED = "VERIFIED"  # 検証済み
    ARCHIVED = "ARCHIVED"  # アーカイブ済み


# ── FIKU shape → CPU weight map ───────────────────────────────────────────────

_FIKU_CPU_WEIGHT: dict[FikuMas, float] = {
    FikuMas.LINE:     1.0,
    FikuMas.CIRCLE:   1.2,
    FikuMas.CROSS:    1.5,
    FikuMas.TRIANGLE: 1.3,
    FikuMas.SPIRAL:   1.4,
    FikuMas.KNOT:     1.6,
    FikuMas.MOUNTAIN: 2.0,  # 天城フィールド最高地点ボーナス
}

_SCORE_FORMAT_EXT: dict[ScoreFormat, str] = {
    ScoreFormat.CLASSICAL:  SCORE_EXT_CLASSICAL,
    ScoreFormat.IMPROVISED: SCORE_EXT_IMPROVISED,
    ScoreFormat.HYBRID:     SCORE_EXT_HYBRID,
}


# ── dataclasses ───────────────────────────────────────────────────────────────

@dataclass
class WatsonRoomSlot:
    slot_id: str
    fiku_mas: FikuMas
    api_slot_type: ApiSlotType
    player_id: str
    params: dict
    cpu_weight: float
    tick: int

    def to_dict(self) -> dict:
        return {
            "slot_id": self.slot_id,
            "fiku_mas": self.fiku_mas.value,
            "api_slot_type": self.api_slot_type.value,
            "player_id": self.player_id,
            "params": self.params,
            "cpu_weight": self.cpu_weight,
            "tick": self.tick,
        }


@dataclass
class GeminiFlashKey:
    key_id: str
    player_id: str
    api_version: str
    benchmark_score: float    # 0.0〜1.0
    event_triggered: bool
    event_type: Optional[str]
    tick: int

    def to_dict(self) -> dict:
        return {
            "key_id": self.key_id,
            "player_id": self.player_id,
            "api_version": self.api_version,
            "benchmark_score": self.benchmark_score,
            "event_triggered": self.event_triggered,
            "event_type": self.event_type,
            "tick": self.tick,
        }


@dataclass
class BannerPopup:
    popup_id: str
    trigger: BannerPopupTrigger
    content: str
    game_phase: str
    priority: int    # 1=低 / 3=中 / 5=高
    tick: int

    def to_dict(self) -> dict:
        return {
            "popup_id": self.popup_id,
            "trigger": self.trigger.value,
            "content": self.content,
            "game_phase": self.game_phase,
            "priority": self.priority,
            "tick": self.tick,
        }


@dataclass
class ScoreRecord:
    record_id: str
    player_id: str
    score_format: ScoreFormat
    extension: str
    title: str
    content_hash: str         # SHA-256 of content
    contract_state: SmartContractState
    block_height: int         # スマートコントラクト風 block height
    tick: int

    def to_dict(self) -> dict:
        return {
            "record_id": self.record_id,
            "player_id": self.player_id,
            "score_format": self.score_format.value,
            "extension": self.extension,
            "title": self.title,
            "content_hash": self.content_hash,
            "contract_state": self.contract_state.value,
            "block_height": self.block_height,
            "tick": self.tick,
        }


@dataclass
class WatsonRoomResult:
    result_id: str
    total_watson_slots: int
    total_cpu_weight: float
    gemini_flash_keys: int
    banner_popups: int
    score_records: int
    verified_scores: int
    amagi_bonus: float
    s1_milestone: str
    tick: int

    def to_dict(self) -> dict:
        return {
            "result_id": self.result_id,
            "total_watson_slots": self.total_watson_slots,
            "total_cpu_weight": self.total_cpu_weight,
            "gemini_flash_keys": self.gemini_flash_keys,
            "banner_popups": self.banner_popups,
            "score_records": self.score_records,
            "verified_scores": self.verified_scores,
            "amagi_bonus": self.amagi_bonus,
            "s1_milestone": self.s1_milestone,
            "tick": self.tick,
        }


# ── session ───────────────────────────────────────────────────────────────────

class SonnetScorePublicSession:
    """Sonnet-Score-API パブリックセッション (S1 milestone).

    ワトソンの部屋(FIKUグリッド) × Gemini-Candy-Flash個別API鍵
    × バナーポップアップ × スコアリスト(スマートコントラクト).
    """

    def __init__(self, session_id: str) -> None:
        self.session_id = session_id
        self.tick: int = 0
        self._block_height: int = 1968  # AMAGI_SEED ベースの初期ブロック高
        self.watson_slots: list[WatsonRoomSlot] = []
        self.gemini_flash_keys: list[GeminiFlashKey] = []
        self.banner_popups: list[BannerPopup] = []
        self.score_records: list[ScoreRecord] = []
        self.results: list[WatsonRoomResult] = []
        self._log: list[str] = []

    def add_watson_slot(
        self,
        fiku_mas: FikuMas,
        api_slot_type: ApiSlotType,
        player_id: str,
        params: Optional[dict] = None,
    ) -> WatsonRoomSlot:
        """ワトソンの部屋にAPIスロットを増設する."""
        player_slots = [s for s in self.watson_slots if s.player_id == player_id]
        if len(player_slots) >= MAX_API_SLOTS_PER_PLAYER:
            raise ValueError(
                f"Player {player_id} reached max slots ({MAX_API_SLOTS_PER_PLAYER})"
            )
        cpu_weight = _FIKU_CPU_WEIGHT[fiku_mas]
        slot = WatsonRoomSlot(
            slot_id=f"WS-{len(self.watson_slots):03d}",
            fiku_mas=fiku_mas,
            api_slot_type=api_slot_type,
            player_id=player_id,
            params=params or {},
            cpu_weight=cpu_weight,
            tick=self.tick,
        )
        self.watson_slots.append(slot)
        self._log.append(
            f"[tick={self.tick}] WATSON_SLOT {slot.slot_id} "
            f"fiku={fiku_mas.value} type={api_slot_type.value} "
            f"player={player_id} weight={cpu_weight}"
        )
        self.tick += 1
        return slot

    def add_gemini_flash_key(
        self,
        player_id: str,
        benchmark_score: float = 0.900,
        event_type: Optional[str] = None,
    ) -> GeminiFlashKey:
        """プレイヤーがGemini-Candy-Flash-API鍵を個別増設する."""
        event_triggered = event_type is not None
        key = GeminiFlashKey(
            key_id=str(uuid.uuid4()),
            player_id=player_id,
            api_version=GEMINI_CANDY_FLASH_VERSION,
            benchmark_score=benchmark_score,
            event_triggered=event_triggered,
            event_type=event_type,
            tick=self.tick,
        )
        self.gemini_flash_keys.append(key)
        self._log.append(
            f"[tick={self.tick}] GEMINI_FLASH_KEY player={player_id} "
            f"v={GEMINI_CANDY_FLASH_VERSION} bench={benchmark_score:.3f} "
            f"event={event_type}"
        )
        self.tick += 1
        return key

    def trigger_banner_popup(
        self,
        trigger: BannerPopupTrigger,
        content: str,
        game_phase: str,
        priority: int = 3,
    ) -> BannerPopup:
        """ゲーム進行連動バナーポップアップを慎重に発火する."""
        if len(self.banner_popups) >= BANNER_MAX_POPUPS:
            raise ValueError(f"Banner popup limit reached ({BANNER_MAX_POPUPS})")
        popup = BannerPopup(
            popup_id=f"BNP-{len(self.banner_popups):02d}",
            trigger=trigger,
            content=content,
            game_phase=game_phase,
            priority=min(max(priority, 1), 5),
            tick=self.tick,
        )
        self.banner_popups.append(popup)
        self._log.append(
            f"[tick={self.tick}] BANNER_POPUP {popup.popup_id} "
            f"trigger={trigger.value} phase={game_phase} priority={priority}"
        )
        self.tick += 1
        return popup

    def record_score(
        self,
        player_id: str,
        score_format: ScoreFormat,
        title: str,
        content: str,
        contract_state: SmartContractState = SmartContractState.DRAFT,
    ) -> ScoreRecord:
        """スコアをスマートコントラクト形式で記録する (.cure/.imp/.hyb)."""
        ext = _SCORE_FORMAT_EXT[score_format]
        content_hash = hashlib.sha256(content.encode()).hexdigest()[:16]
        self._block_height += 1
        rec = ScoreRecord(
            record_id=str(uuid.uuid4()),
            player_id=player_id,
            score_format=score_format,
            extension=ext,
            title=title,
            content_hash=content_hash,
            contract_state=contract_state,
            block_height=self._block_height,
            tick=self.tick,
        )
        self.score_records.append(rec)
        self._log.append(
            f"[tick={self.tick}] SCORE_RECORD player={player_id} "
            f"format={score_format.value} ext={ext} "
            f"hash={content_hash} state={contract_state.value} "
            f"block={self._block_height}"
        )
        self.tick += 1
        return rec

    def compute_public_result(self) -> WatsonRoomResult:
        """S1 パブリック集計."""
        total_cpu = round(
            sum(s.cpu_weight for s in self.watson_slots), 4
        )
        verified = [r for r in self.score_records
                    if r.contract_state == SmartContractState.VERIFIED]
        res = WatsonRoomResult(
            result_id=str(uuid.uuid4()),
            total_watson_slots=len(self.watson_slots),
            total_cpu_weight=total_cpu,
            gemini_flash_keys=len(self.gemini_flash_keys),
            banner_popups=len(self.banner_popups),
            score_records=len(self.score_records),
            verified_scores=len(verified),
            amagi_bonus=AMAGI_WATSON_BONUS,
            s1_milestone=S1_MILESTONE,
            tick=self.tick,
        )
        self.results.append(res)
        self._log.append(
            f"[tick={self.tick}] S1_RESULT slots={len(self.watson_slots)} "
            f"cpu_total={total_cpu} gemini={len(self.gemini_flash_keys)} "
            f"popups={len(self.banner_popups)} scores={len(self.score_records)} "
            f"verified={len(verified)} milestone={S1_MILESTONE}"
        )
        self.tick += 1
        return res

    def get_session_summary(self) -> dict:
        return {
            "total_watson_slots": len(self.watson_slots),
            "gemini_flash_keys": len(self.gemini_flash_keys),
            "banner_popups": len(self.banner_popups),
            "score_records": len(self.score_records),
            "results_computed": len(self.results),
            "s1_milestone": S1_MILESTONE,
            "watson_room_grid": WATSON_ROOM_GRID,
            "watson_room_cells": WATSON_ROOM_CELLS,
            "max_api_slots_per_player": MAX_API_SLOTS_PER_PLAYER,
            "gemini_candy_flash_version": GEMINI_CANDY_FLASH_VERSION,
            "amagi_watson_bonus": AMAGI_WATSON_BONUS,
            "amagi_seed": AMAGI_SEED,
            "score_extensions": {
                "classical":  SCORE_EXT_CLASSICAL,
                "improvised": SCORE_EXT_IMPROVISED,
                "hybrid":     SCORE_EXT_HYBRID,
            },
        }

    def to_dict(self) -> dict:
        return {
            "spec_rev": SPEC_REV,
            "rev": CURRENT_REV,
            "s1_milestone": S1_MILESTONE,
            "session_id": self.session_id,
            "tick": self.tick,
            "session_summary": self.get_session_summary(),
            "watson_slots": [s.to_dict() for s in self.watson_slots],
            "gemini_flash_keys": [k.to_dict() for k in self.gemini_flash_keys],
            "banner_popups": [p.to_dict() for p in self.banner_popups],
            "score_records": [r.to_dict() for r in self.score_records],
            "results": [r.to_dict() for r in self.results],
            "session_log": list(self._log),
        }


# ── default session ───────────────────────────────────────────────────────────

def default_sonnet_score_public_session(
    session_id: str = "sonnet-score-public-default",
) -> SonnetScorePublicSession:
    """
    Default Sonnet-Score-API S1 セッション.

    ワトソンの部屋: FIKUマス×7 (全FIKU形状1スロットずつ)
      MOUNTAIN × SONNET_SCORE (Player-CEO, weight=2.0)
      LINE     × GEMINI_CANDY_FLASH (Player-N, weight=1.0)
      CIRCLE   × SS_FEEDBACK (Player-Activist, weight=1.2)
      CROSS    × GLOBAL_COUNCIL (Player-Kiral, weight=1.5)
      TRIANGLE × SONNET_SCORE (Player-CloneKiral, weight=1.3)
      SPIRAL   × GEMINI_CANDY_FLASH (Player-Ninja, weight=1.4)
      KNOT     × SS_FEEDBACK (Player-TomJohn, weight=1.6)

    Gemini-Candy-Flash: プレイヤー×3 (CEO/N/Activist)
      CEO      bench=0.950 event=BENCHMARK_COMPLETE
      N        bench=0.880 event=BANNER_CREATION_TRIGGERED
      Activist bench=0.820 event=None

    バナーポップアップ×3:
      GAME_START  priority=5 — 「Sonnet-Score-API S1 リリース」
      SLOT_ADDED  priority=3 — 「ワトソンの部屋: MountainスロットAPI増設完了」
      SCORE_RECORDED priority=2 — 「スコアを記録しました (.cure)」

    スコアリスト×3:
      Player-CEO  CLASSICAL  .cure  VERIFIED
      Player-N    IMPROVISED .imp   SIGNED
      Player-CEO  HYBRID     .hyb   DRAFT

    結果計算: total_cpu=10.0, gemini=3, popups=3, scores=3(verified=1)
    """
    s = SonnetScorePublicSession(session_id=session_id)

    # tick=0〜6: ワトソンの部屋 FIKUスロット×7
    s.add_watson_slot(FikuMas.MOUNTAIN, ApiSlotType.SONNET_SCORE,       "Player-CEO",
                      {"role": "CEO", "priority": "HIGH"})
    s.add_watson_slot(FikuMas.LINE,     ApiSlotType.GEMINI_CANDY_FLASH,  "Player-N",
                      {"ability": "BANNER_CREATION"})
    s.add_watson_slot(FikuMas.CIRCLE,   ApiSlotType.SS_FEEDBACK,         "Player-Activist",
                      {"faction": "GEMINI_RESEARCH"})
    s.add_watson_slot(FikuMas.CROSS,    ApiSlotType.GLOBAL_COUNCIL,      "Player-Kiral",
                      {"role": "KIRAL", "command": "TENCHI"})
    s.add_watson_slot(FikuMas.TRIANGLE, ApiSlotType.SONNET_SCORE,        "Player-CloneKiral",
                      {"ability": "CLONE_BANNER"})
    s.add_watson_slot(FikuMas.SPIRAL,   ApiSlotType.GEMINI_CANDY_FLASH,  "Player-Ninja",
                      {"stealth": True})
    s.add_watson_slot(FikuMas.KNOT,     ApiSlotType.SS_FEEDBACK,         "Player-TomJohn",
                      {"faction": "SCIENTOLOGY_ANIM", "neutral": True})

    # tick=7〜9: Gemini-Candy-Flash 個別API鍵×3
    s.add_gemini_flash_key("Player-CEO",      benchmark_score=0.950,
                           event_type="BENCHMARK_COMPLETE")
    s.add_gemini_flash_key("Player-N",        benchmark_score=0.880,
                           event_type="BANNER_CREATION_TRIGGERED")
    s.add_gemini_flash_key("Player-Activist", benchmark_score=0.820,
                           event_type=None)

    # tick=10〜12: バナーポップアップ×3
    s.trigger_banner_popup(
        BannerPopupTrigger.GAME_START,
        "Sonnet-Score-API S1 — パブリックリリース開始",
        game_phase="OPENING", priority=5,
    )
    s.trigger_banner_popup(
        BannerPopupTrigger.SLOT_ADDED,
        "ワトソンの部屋: MountainスロットAPI増設完了 (weight=2.0)",
        game_phase="MIDGAME", priority=3,
    )
    s.trigger_banner_popup(
        BannerPopupTrigger.SCORE_RECORDED,
        "スコアを記録しました (.cure) — ブロック #1969",
        game_phase="MIDGAME", priority=2,
    )

    # tick=13〜15: スコアリスト×3
    s.record_score(
        "Player-CEO", ScoreFormat.CLASSICAL,
        "天城越えシンフォニー Op.47",
        "cure-S1-r47 classical score content MOUNTAIN FIKU theme",
        SmartContractState.VERIFIED,
    )
    s.record_score(
        "Player-N", ScoreFormat.IMPROVISED,
        "バナー制作 即興組曲",
        "cure-S1-r47 improvised score BANNER_CREATION SNS_ROUTE_PRED theme",
        SmartContractState.SIGNED,
    )
    s.record_score(
        "Player-CEO", ScoreFormat.HYBRID,
        "ワトソンの部屋 ハイブリッド組曲",
        "cure-S1-r47 hybrid score WATSON_ROOM FIKU_MAS composite theme",
        SmartContractState.DRAFT,
    )

    # tick=16: 結果計算
    s.compute_public_result()

    return s
