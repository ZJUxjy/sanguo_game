"""
sanguo_game.engine.game_state -- Pydantic models for the complete game state.

Every mutable game object lives here.  ``GameState`` is the single source of
truth; all engine modules and agents read from / write to one shared instance.
"""

from __future__ import annotations

from enum import Enum
from typing import Dict, List, Optional, Tuple

from pydantic import BaseModel, Field, computed_field

from sanguo_game.config import (
    SEASON_ORDER,
    SOLDIER_QUALITY,
    get_season,
)

# ---------------------------------------------------------------------------
# Enums
# ---------------------------------------------------------------------------


class TerrainType(str, Enum):
    PLAIN = "plain"
    MOUNTAIN = "mountain"
    WATER = "water"
    PASS = "pass"
    FOREST = "forest"
    DESERT = "desert"


class Season(str, Enum):
    SPRING = "spring"
    SUMMER = "summer"
    AUTUMN = "autumn"
    WINTER = "winter"


class SoldierQuality(str, Enum):
    RECRUIT = "recruit"
    REGULAR = "regular"
    VETERAN = "veteran"
    ELITE = "elite"


class BattleType(str, Enum):
    ENCOUNTER = "encounter"
    SIEGE = "siege"
    MASS_BATTLE = "mass_battle"
    SURROUND = "surround"
    BREAKOUT = "breakout"
    AMBUSH = "ambush"


class DiplomacyRelation(str, Enum):
    NEUTRAL = "neutral"
    ALLIED = "allied"
    AT_WAR = "at_war"


class GeneralType(str, Enum):
    MARTIAL = "martial"        # 武将
    STRATEGIST = "strategist"  # 文将
    LORD = "lord"              # 主公 (treated as martial for combat)


class ArmyStatus(str, Enum):
    GARRISON = "garrison"      # 驻扎城中
    FIELD = "field"            # 野外驻军
    MARCHING = "marching"      # 行军中
    SURROUNDED = "surrounded"  # 被包围
    SIEGING = "sieging"        # 攻城中
    AMBUSHING = "ambushing"    # 设伏中


class BuildingType(str, Enum):
    WALL = "wall"
    FARM = "farm"
    MARKET = "market"
    BARRACKS = "barracks"
    ACADEMY = "academy"


class TurnPhase(str, Enum):
    TURN_START = "turn_start"            # Phase 0: Auto-settle
    FIRST_HALF_ACTION = "first_half"     # Phase 1: First half actions
    FIRST_HALF_SETTLE = "first_settle"   # Phase 2: First half settlement
    SECOND_HALF_ACTION = "second_half"   # Phase 3: Second half actions
    SECOND_HALF_SETTLE = "second_settle" # Phase 4: Second half settlement
    TURN_END = "turn_end"                # Phase 5: Cleanup


# ---------------------------------------------------------------------------
# Core Models
# ---------------------------------------------------------------------------


class TroopComposition(BaseModel):
    """Troops broken down by quality level."""

    recruit: int = 0
    regular: int = 0
    veteran: int = 0
    elite: int = 0

    @computed_field
    @property
    def total(self) -> int:
        """Total head-count across all quality tiers."""
        return self.recruit + self.regular + self.veteran + self.elite

    @computed_field
    @property
    def weighted_combat_power(self) -> float:
        """Sum of troops * quality combat factor (from config)."""
        power = 0.0
        for quality_name in ("recruit", "regular", "veteran", "elite"):
            count = getattr(self, quality_name, 0)
            factor = SOLDIER_QUALITY[quality_name]["combat_factor"]
            power += count * factor
        return power

    def quality_count(self, quality: SoldierQuality) -> int:
        """Return troop count for a specific quality level."""
        return getattr(self, quality.value, 0)

    def remove_troops(self, count: int) -> int:
        """Remove troops from lowest quality first. Returns actual removed."""
        removed = 0
        for quality in ("recruit", "regular", "veteran", "elite"):
            if removed >= count:
                break
            available = getattr(self, quality)
            to_remove = min(available, count - removed)
            setattr(self, quality, available - to_remove)
            removed += to_remove
        return removed


class Building(BaseModel):
    building_type: BuildingType
    level: int = 1   # 1-5
    max_level: int = 5


class BuildingProject(BaseModel):
    """Active construction project."""

    building_type: BuildingType
    target_level: int
    turns_remaining: int
    investment: int


class City(BaseModel):
    id: str
    name: str
    state: str  # 州郡
    terrain: TerrainType
    defense: int  # 1-5 star rating
    prosperity: int  # 1-10
    owner: Optional[str] = None  # faction_id
    buildings: Dict[str, Building] = Field(default_factory=dict)  # building_type -> Building
    active_projects: List[BuildingProject] = Field(default_factory=list)
    grain_stock: int = 0  # 粮草库存（本地化）


class General(BaseModel):
    id: str
    name: str
    faction: str  # faction_id
    type: GeneralType
    martial: int  # 武力 1-100
    intellect: int  # 智力 1-100
    politics: int  # 政治 1-100
    charisma: int  # 魅力 1-100
    command: int  # 统帅 1-100
    loyalty: int  # 忠诚 0-100
    location: str  # city_id
    assigned_army: Optional[str] = None  # army_id if leading troops
    is_captured: bool = False
    captured_by: Optional[str] = None  # faction_id


class Army(BaseModel):
    id: str
    faction: str  # faction_id
    troops: TroopComposition = Field(default_factory=TroopComposition)
    generals: List[str] = Field(default_factory=list)  # general IDs (max 1 martial + 1 strategist)
    position: str  # city_id or road segment
    status: ArmyStatus = ArmyStatus.GARRISON
    grain: int = 0  # carried grain
    morale: float = 1.0  # 0.0-1.5

    # March state
    destination: Optional[str] = None  # target city
    march_progress: float = 0.0  # 0.0-1.0

    # Ambush state
    ambush_target: Optional[str] = None  # faction_id to ambush
    ambush_turns_left: int = 0


class DiplomacyState(BaseModel):
    """Pairwise diplomacy between two factions."""

    faction_a: str
    faction_b: str
    relation: DiplomacyRelation = DiplomacyRelation.NEUTRAL
    alliance_terms: Optional[Dict] = None  # terms dict if allied
    war_turn: Optional[int] = None  # turn when war started
    peace_treaty: Optional[Dict] = None  # active peace terms


class Treasure(BaseModel):
    id: str
    name: str
    value: int  # gold value
    owner: Optional[str] = None  # faction_id
    location: Optional[str] = None  # city_id if unclaimed
    favor_bonus: int = 0  # goodwill when gifted
    special: Optional[str] = None  # special effect
    rep_bonus: float = 0.0  # reputation bonus per turn


class FactionState(BaseModel):
    id: str
    name: str
    lord: str  # lord name
    capital: Optional[str] = None  # city_id
    gold: int = 0
    reputation: float = 50.0
    action_points: Dict[str, int] = Field(default_factory=dict)  # "lord" -> AP, "general_id" -> AP
    is_alive: bool = True

    # Internal instability (only meaningful for ma_teng)
    han_sui_erxin: float = 40.0
    inactive_turns: int = 0  # for reputation inactivity penalty

    def deduct_ap(self, key: str, amount: int) -> None:
        """Deduct action points for a given key (e.g. 'lord' or a general_id)."""
        current = self.action_points.get(key, 0)
        self.action_points[key] = max(0, current - amount)


class Message(BaseModel):
    id: str
    sender: str  # faction_id
    recipient: str  # faction_id
    content: str
    turn_sent: int
    delivery_turn: int  # when it arrives
    urgency: str = "normal"
    is_delivered: bool = False
    reply_to: Optional[str] = None  # message_id


class BattleRecord(BaseModel):
    turn: int
    phase: str
    battle_type: BattleType
    attacker_faction: str
    defender_faction: str
    location: str
    attacker_cp: float
    defender_cp: float
    result: str  # "大胜"/"小胜"/"险胜"/"惨胜"/"战败"/"溃败" -- should match combat.BattleOutcome values
    attacker_casualties: int
    defender_casualties: int
    city_captured: bool = False


# ---------------------------------------------------------------------------
# Top-level GameState
# ---------------------------------------------------------------------------


class GameState(BaseModel):
    """Single source of truth for all game state."""

    turn: int = 1
    phase: TurnPhase = TurnPhase.TURN_START
    season: Season = Season.SPRING

    cities: Dict[str, City] = Field(default_factory=dict)  # city_id -> City
    factions: Dict[str, FactionState] = Field(default_factory=dict)  # faction_id -> FactionState
    generals: Dict[str, General] = Field(default_factory=dict)  # general_id -> General
    armies: Dict[str, Army] = Field(default_factory=dict)  # army_id -> Army
    treasures: Dict[str, Treasure] = Field(default_factory=dict)  # treasure_id -> Treasure
    diplomacy: Dict[str, DiplomacyState] = Field(default_factory=dict)  # "a|b" -> DiplomacyState

    messages: List[Message] = Field(default_factory=list)  # pending/active messages
    battle_log: List[BattleRecord] = Field(default_factory=list)
    event_log: List[Dict] = Field(default_factory=list)  # turn events

    model_config = {"arbitrary_types_allowed": True}

    # ------------------------------------------------------------------
    # Computed helpers
    # ------------------------------------------------------------------

    def get_faction_cities(self, faction_id: str) -> List[City]:
        """All cities owned by *faction_id*."""
        return [c for c in self.cities.values() if c.owner == faction_id]

    def get_faction_armies(self, faction_id: str) -> List[Army]:
        """All armies belonging to *faction_id*."""
        return [a for a in self.armies.values() if a.faction == faction_id]

    def get_faction_generals(self, faction_id: str) -> List[General]:
        """All generals in service of *faction_id* (excluding captured)."""
        return [
            g for g in self.generals.values()
            if g.faction == faction_id and not g.is_captured
        ]

    def get_city_garrison(self, city_id: str) -> Optional[Army]:
        """The garrison army stationed in *city_id*, if any."""
        for army in self.armies.values():
            if army.position == city_id and army.status == ArmyStatus.GARRISON:
                return army
        return None

    def get_field_armies_at(self, city_id: str, faction_id: str) -> List[Army]:
        """Non-garrison armies of *faction_id* at or near *city_id*."""
        return [
            a for a in self.armies.values()
            if a.position == city_id
            and a.faction == faction_id
            and a.status != ArmyStatus.GARRISON
        ]

    # -- Diplomacy helpers ------------------------------------------------

    @staticmethod
    def _diplomacy_key(faction_a: str, faction_b: str) -> str:
        """Canonical key for a pair of factions (sorted alphabetically)."""
        a, b = sorted((faction_a, faction_b))
        return f"{a}|{b}"

    def get_diplomacy(self, faction_a: str, faction_b: str) -> DiplomacyState:
        """Return the DiplomacyState for a pair, creating a default if absent."""
        key = self._diplomacy_key(faction_a, faction_b)
        if key not in self.diplomacy:
            self.diplomacy[key] = DiplomacyState(
                faction_a=faction_a, faction_b=faction_b,
            )
        return self.diplomacy[key]

    def are_allied(self, faction_a: str, faction_b: str) -> bool:
        """True if the two factions share an alliance."""
        return self.get_diplomacy(faction_a, faction_b).relation == DiplomacyRelation.ALLIED

    def are_at_war(self, faction_a: str, faction_b: str) -> bool:
        """True if the two factions are at war."""
        return self.get_diplomacy(faction_a, faction_b).relation == DiplomacyRelation.AT_WAR

    # -- Season helper ----------------------------------------------------

    def get_current_season(self) -> Season:
        """Compute the current season from the turn counter."""
        season_name = get_season(self.turn)
        return Season(season_name)

    # -- Convenience ------------------------------------------------------

    def get_general(self, general_id: str) -> Optional[General]:
        """Look up a general by ID."""
        return self.generals.get(general_id)

    def get_city(self, city_id: str) -> Optional[City]:
        """Look up a city by ID."""
        return self.cities.get(city_id)

    def get_faction(self, faction_id: str) -> Optional[FactionState]:
        """Look up a faction by ID."""
        return self.factions.get(faction_id)

    def get_army(self, army_id: str) -> Optional[Army]:
        """Look up an army by ID."""
        return self.armies.get(army_id)
