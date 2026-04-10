"""
sanguo_game.engine.combat -- Combat system: battle resolution, casualties, siege.

Handles combat power calculation, battle resolution with multiple outcome levels,
casualty computation, reputation changes, siege mechanics, and battle-result
application to the game state.
"""

from __future__ import annotations

import random
from enum import Enum
from typing import Dict, List, Optional, Tuple

from pydantic import BaseModel, Field

from sanguo_game.config import (
    AMBUSH_ATTACKER_BONUS,
    AMBUSH_DEFENDER_PENALTY,
    BATTLE_INTENSITY,
    COMBAT_RANDOM_RANGE,
    ENCOUNTER_FIRST_STRIKE_BONUS,
    MASS_BATTLE_MIN_TROOPS,
    MAX_FORTIFICATION_BONUS,
    MORALE_RANGE,
    REPUTATION_BATTLE_BASE,
    REPUTATION_LOSS,
    ROUT_CASUALTY_THRESHOLD,
    SURROUND_CP_PENALTY,
    TERRAIN_MODIFIERS,
    UNDERDOG_BONUS_CAP,
    UNDERDOG_BONUS_CAP_MASS_BATTLE,
)
from sanguo_game.engine.game_state import (
    Army,
    ArmyStatus,
    BattleRecord,
    BattleType,
    GeneralType,
    GameState,
    TerrainType,
)


# ---------------------------------------------------------------------------
# Battle outcome types
# ---------------------------------------------------------------------------


class BattleOutcome(str, Enum):
    """Possible battle outcomes, ordered from best to worst for the attacker."""

    GREAT_VICTORY = "大胜"       # attacker CP > defender CP * 1.5
    MINOR_VICTORY = "小胜"       # attacker CP > defender CP * 1.2
    NARROW_VICTORY = "险胜"     # attacker CP > defender CP * 1.0
    PYRRHIC_VICTORY = "惨胜"    # attacker CP < defender CP but dice reversed
    DEFEAT = "战败"             # attacker CP < defender CP
    ROUT = "溃败"               # attacker CP < defender CP * 0.6


class BattleResult(BaseModel):
    """Complete result of a resolved battle."""

    outcome: BattleOutcome
    attacker_cp: float
    defender_cp: float
    attacker_casualties: int
    defender_casualties: int
    city_captured: bool = False
    generals_captured: List[str] = Field(default_factory=list)
    attacker_routed: bool = False
    defender_routed: bool = False
    reputation_change: float = 0.0


# ---------------------------------------------------------------------------
# Combat power calculation
# ---------------------------------------------------------------------------


def calculate_combat_power(
    army: Army,
    game_state: GameState,
    is_attacker: bool = True,
    terrain: TerrainType = TerrainType.PLAIN,
) -> float:
    """Calculate CombatPower (CP) for an army.

    CP = base_troops * quality_factor
        * (1 + general_bonus / 200)
        * (1 + terrain_bonus)
        * morale_factor

    Parameters
    ----------
    army : Army
        The army whose CP is being calculated.
    game_state : GameState
        Current game state (used to look up generals).
    is_attacker : bool
        True if this army is attacking (uses attack terrain modifier).
    terrain : TerrainType
        The terrain where the battle takes place.

    Returns
    -------
    float
        The combat power value.
    """
    total = army.troops.total
    if total == 0:
        return 0.0

    # Base quality factor
    quality_factor = army.troops.weighted_combat_power / total

    # General bonus
    general_bonus = 0.0
    for general_id in army.generals:
        general = game_state.get_general(general_id)
        if general is None:
            continue
        if general.type in (GeneralType.MARTIAL, GeneralType.LORD):
            general_bonus += general.martial
        elif general.type == GeneralType.STRATEGIST:
            general_bonus += general.intellect / 2.0

    # Terrain bonus
    terrain_key = terrain.value
    terrain_data = TERRAIN_MODIFIERS.get(terrain_key, {})
    if is_attacker:
        terrain_bonus = terrain_data.get("attack", 0.0)
    else:
        terrain_bonus = terrain_data.get("defense", 0.0)

    # Morale factor (clamped to valid range)
    morale_factor = max(MORALE_RANGE[0], min(MORALE_RANGE[1], army.morale))

    cp = (
        total
        * quality_factor
        * (1 + general_bonus / 200.0)
        * (1 + terrain_bonus)
        * morale_factor
    )

    return max(0.0, cp)


# ---------------------------------------------------------------------------
# Casualty calculation
# ---------------------------------------------------------------------------


def calculate_casualties(
    winner_cp: float,
    loser_cp: float,
    loser_troops: int,
    winner_troops: int,
    intensity: float = 0.15,
) -> Tuple[int, int]:
    """Calculate casualties for both sides.

    winner_casualty_ratio = 0.05 + (loser_CP / winner_CP) * intensity
    loser_casualty_ratio = 0.25 + (winner_CP / loser_CP) * intensity

    The loser_casualty_ratio is capped at 0.75 (75%).

    Parameters
    ----------
    winner_cp : float
        CP of the winning side.
    loser_cp : float
        CP of the losing side.
    loser_troops : int
        Total troops of the losing side.
    winner_troops : int
        Total troops of the winning side.
    intensity : float
        Battle intensity modifier from config BATTLE_INTENSITY.

    Returns
    -------
    Tuple[int, int]
        (winner_casualties, loser_casualties)
    """
    # Avoid division by zero
    if winner_cp <= 0:
        return (winner_troops, 0)
    if loser_cp <= 0:
        return (0, loser_troops)

    cp_ratio_wl = loser_cp / winner_cp  # < 1.0 when winner is stronger
    cp_ratio_lw = winner_cp / loser_cp  # > 1.0 when winner is stronger

    winner_casualty_ratio = 0.05 + cp_ratio_wl * intensity
    loser_casualty_ratio = 0.25 + cp_ratio_lw * intensity

    # Cap loser casualties at 75%
    loser_casualty_ratio = min(loser_casualty_ratio, 0.75)

    winner_casualties = int(winner_troops * winner_casualty_ratio)
    loser_casualties = int(loser_troops * loser_casualty_ratio)

    # Ensure casualties don't exceed total troops
    winner_casualties = min(winner_casualties, winner_troops)
    loser_casualties = min(loser_casualties, loser_troops)

    return (winner_casualties, loser_casualties)


# ---------------------------------------------------------------------------
# Reputation change
# ---------------------------------------------------------------------------


def calculate_reputation_change(
    winner_faction: str,
    loser_faction: str,
    battle_type: BattleType,
    result: BattleResult,
    game_state: GameState,
) -> float:
    """Calculate reputation gain/loss from battle.

    reputation_gain = base_gain + underdog_bonus
    base_gain from config.REPUTATION_BATTLE_BASE
    underdog_bonus = min(cap, (1 - own_troops/enemy_troops) * 3) when outnumbered
    cap = 2.0 normally, 4.0 for mass_battle

    Parameters
    ----------
    winner_faction : str
        The faction ID of the winner.
    loser_faction : str
        The faction ID of the loser.
    battle_type : BattleType
        Type of battle fought.
    result : BattleResult
        The battle result.
    game_state : GameState
        Current game state.

    Returns
    -------
    float
        Reputation change for the winner (positive = gain, but for defeat it is
        applied as penalty to the loser).
    """
    base_gain = REPUTATION_BATTLE_BASE.get(battle_type.value, 1)

    # Scale by outcome level
    outcome_multipliers = {
        BattleOutcome.GREAT_VICTORY: 1.5,
        BattleOutcome.MINOR_VICTORY: 1.2,
        BattleOutcome.NARROW_VICTORY: 1.0,
        BattleOutcome.PYRRHIC_VICTORY: 0.8,
        BattleOutcome.DEFEAT: 0.0,
        BattleOutcome.ROUT: 0.0,
    }
    multiplier = outcome_multipliers.get(result.outcome, 1.0)

    # Underdog bonus: compute total troops for each faction in the battle
    winner_troops = sum(
        a.troops.total
        for a in game_state.armies.values()
        if a.faction == winner_faction
    )
    loser_troops = sum(
        a.troops.total
        for a in game_state.armies.values()
        if a.faction == loser_faction
    )

    underdog_bonus = 0.0
    if loser_troops > 0 and winner_troops < loser_troops:
        ratio = 1 - (winner_troops / loser_troops)
        underdog_bonus = ratio * 3.0
        cap = (
            UNDERDOG_BONUS_CAP_MASS_BATTLE
            if battle_type == BattleType.MASS_BATTLE
            else UNDERDOG_BONUS_CAP
        )
        underdog_bonus = min(underdog_bonus, cap)

    return base_gain * multiplier + underdog_bonus


# ---------------------------------------------------------------------------
# Battle resolution
# ---------------------------------------------------------------------------


def _determine_outcome(
    attacker_final_cp: float,
    defender_final_cp: float,
    attacker_raw_won: bool,
) -> BattleOutcome:
    """Determine battle outcome from final CP values.

    If attacker_raw_won is True, the attacker had higher raw CP (before dice).
    If False but attacker still has higher final CP, it is a pyrrhic victory
    (dice reversed the raw CP advantage).
    """
    if defender_final_cp <= 0:
        return BattleOutcome.GREAT_VICTORY

    ratio = attacker_final_cp / defender_final_cp

    if ratio >= 1.5:
        return BattleOutcome.GREAT_VICTORY
    elif ratio >= 1.2:
        return BattleOutcome.MINOR_VICTORY
    elif ratio > 1.0:
        if attacker_raw_won:
            return BattleOutcome.NARROW_VICTORY
        else:
            return BattleOutcome.PYRRHIC_VICTORY
    elif ratio >= 0.6:
        return BattleOutcome.DEFEAT
    else:
        return BattleOutcome.ROUT


def resolve_battle(
    attacker_army: Army,
    defender_army: Army,
    battle_type: BattleType,
    game_state: GameState,
    terrain: TerrainType = TerrainType.PLAIN,
    fortification_bonus: float = 0.0,
    is_ambush: bool = False,
    is_surrounded: bool = False,
) -> BattleResult:
    """Resolve a battle between two armies.

    Steps
    -----
    1. Calculate CP for both sides.
    2. Apply battle-type modifiers (ambush, surround, encounter, siege).
    3. Apply +-25% random dice to each side.
    4. Compare final CP and determine outcome level.
    5. Calculate casualties based on winner/loser.
    6. Apply rout rule: casualties >= 60% -> routed.
    7. Calculate reputation change (with underdog bonus).

    Parameters
    ----------
    attacker_army : Army
        The attacking army.
    defender_army : Army
        The defending army.
    battle_type : BattleType
        Type of battle.
    game_state : GameState
        Current game state.
    terrain : TerrainType
        Terrain of the battle site.
    fortification_bonus : float
        Fortification bonus for the defender (e.g., from city walls).
    is_ambush : bool
        Whether the attacker is ambushing.
    is_surrounded : bool
        Whether the defender is surrounded.

    Returns
    -------
    BattleResult
    """
    # 1. Calculate base CP for both sides
    attacker_cp = calculate_combat_power(
        attacker_army, game_state, is_attacker=True, terrain=terrain,
    )
    defender_cp = calculate_combat_power(
        defender_army, game_state, is_attacker=False, terrain=terrain,
    )

    # 2. Apply battle-type modifiers
    if is_ambush or battle_type == BattleType.AMBUSH:
        attacker_cp *= (1 + AMBUSH_ATTACKER_BONUS)
        defender_cp *= (1 - AMBUSH_DEFENDER_PENALTY)

    if is_surrounded or battle_type == BattleType.SURROUND:
        defender_cp *= (1 - SURROUND_CP_PENALTY)

    if battle_type == BattleType.ENCOUNTER:
        # Attacker gets first-strike bonus
        attacker_cp *= (1 + ENCOUNTER_FIRST_STRIKE_BONUS)

    if battle_type == BattleType.SIEGE:
        # Defender gets fortification bonus
        defender_cp *= (1 + fortification_bonus)

    # Record raw CP ratio before dice (to detect pyrrhic victory)
    attacker_raw_won = attacker_cp >= defender_cp

    # 3. Apply random dice (+-25%)
    lo, hi = COMBAT_RANDOM_RANGE
    attacker_dice = random.uniform(lo, hi)
    defender_dice = random.uniform(lo, hi)

    attacker_final = attacker_cp * (1 + attacker_dice)
    defender_final = defender_cp * (1 + defender_dice)

    # Ensure final CP is non-negative
    attacker_final = max(0.0, attacker_final)
    defender_final = max(0.0, defender_final)

    # 4. Determine outcome
    outcome = _determine_outcome(attacker_final, defender_final, attacker_raw_won)

    # Determine winner/loser for casualty calc
    attacker_won = outcome in (
        BattleOutcome.GREAT_VICTORY,
        BattleOutcome.MINOR_VICTORY,
        BattleOutcome.NARROW_VICTORY,
        BattleOutcome.PYRRHIC_VICTORY,
    )

    intensity_data = BATTLE_INTENSITY.get(battle_type.value, {})
    intensity = intensity_data.get("intensity", 0.15)

    if attacker_won:
        winner_casualties, loser_casualties = calculate_casualties(
            attacker_final, defender_final,
            defender_army.troops.total, attacker_army.troops.total,
            intensity=intensity,
        )
        attacker_casualties = winner_casualties
        defender_casualties = loser_casualties
        winner_faction = attacker_army.faction
        loser_faction = defender_army.faction
    else:
        winner_casualties, loser_casualties = calculate_casualties(
            defender_final, attacker_final,
            attacker_army.troops.total, defender_army.troops.total,
            intensity=intensity,
        )
        attacker_casualties = loser_casualties
        defender_casualties = winner_casualties
        winner_faction = defender_army.faction
        loser_faction = attacker_army.faction

    # 5. Check rout (casualties >= 60%)
    attacker_routed = False
    defender_routed = False

    attacker_total = attacker_army.troops.total
    defender_total = defender_army.troops.total

    if attacker_total > 0 and attacker_casualties / attacker_total >= ROUT_CASUALTY_THRESHOLD:
        attacker_routed = True
    if defender_total > 0 and defender_casualties / defender_total >= ROUT_CASUALTY_THRESHOLD:
        defender_routed = True

    # 6. Calculate reputation change
    rep_result = BattleResult(
        outcome=outcome,
        attacker_cp=attacker_final,
        defender_cp=defender_final,
        attacker_casualties=attacker_casualties,
        defender_casualties=defender_casualties,
    )

    if attacker_won:
        reputation_change = calculate_reputation_change(
            winner_faction, loser_faction, battle_type, rep_result, game_state,
        )
    else:
        reputation_change = -calculate_reputation_change(
            winner_faction, loser_faction, battle_type, rep_result, game_state,
        )

    # 7. Determine captured generals (from routed side)
    captured: List[str] = []
    if attacker_routed:
        captured.extend(attacker_army.generals)
    if defender_routed:
        captured.extend(defender_army.generals)

    # City capture: attacker wins and defender is at the city they were defending
    city_captured = attacker_won and battle_type == BattleType.SIEGE

    return BattleResult(
        outcome=outcome,
        attacker_cp=attacker_final,
        defender_cp=defender_final,
        attacker_casualties=attacker_casualties,
        defender_casualties=defender_casualties,
        city_captured=city_captured,
        generals_captured=captured,
        attacker_routed=attacker_routed,
        defender_routed=defender_routed,
        reputation_change=reputation_change,
    )


# ---------------------------------------------------------------------------
# Siege resolution
# ---------------------------------------------------------------------------


def resolve_siege(
    attacker_army: Army,
    target_city: str,
    tactics: str,
    game_state: GameState,
) -> BattleResult:
    """Resolve siege battle.

    Parameters
    ----------
    attacker_army : Army
        The attacking army.
    target_city : str
        City ID being besieged.
    tactics : str
        One of ``"assault"`` (强攻), ``"siege"`` (围困), ``"surrender"`` (劝降).
    game_state : GameState
        Current game state.

    Returns
    -------
    BattleResult
    """
    city = game_state.get_city(target_city)
    if city is None:
        raise ValueError(f"City '{target_city}' not found")

    # Get defender army (garrison or field army in the city)
    defender_army = game_state.get_city_garrison(target_city)
    if defender_army is None:
        # No garrison -- look for any defending army at the city
        owner = city.owner
        if owner:
            defending_armies = game_state.get_field_armies_at(target_city, owner)
            if defending_armies:
                defender_army = defending_armies[0]

    if defender_army is None:
        # No defender: auto-capture
        return BattleResult(
            outcome=BattleOutcome.GREAT_VICTORY,
            attacker_cp=calculate_combat_power(attacker_army, game_state, True, city.terrain),
            defender_cp=0.0,
            attacker_casualties=0,
            defender_casualties=0,
            city_captured=True,
        )

    # Calculate fortification bonus from city walls
    wall_building = city.buildings.get("wall")
    wall_level = wall_building.level if wall_building else 0
    fort_bonus = wall_level * MAX_FORTIFICATION_BONUS / 5.0  # max 0.50 at level 5

    if tactics == "assault":
        # Direct assault: standard battle with fortification bonus
        return resolve_battle(
            attacker_army=attacker_army,
            defender_army=defender_army,
            battle_type=BattleType.SIEGE,
            game_state=game_state,
            terrain=city.terrain,
            fortification_bonus=fort_bonus,
        )

    elif tactics == "siege":
        # Siege (围困): low casualties, attrition-based
        # Simulate a reduced-intensity battle
        attacker_cp = calculate_combat_power(
            attacker_army, game_state, True, city.terrain,
        )
        defender_cp = calculate_combat_power(
            defender_army, game_state, False, city.terrain,
        )
        defender_cp *= (1 + fort_bonus)

        # Low casualties for siege: 5% attrition for both sides
        attacker_casualties = max(1, int(attacker_army.troops.total * 0.05))
        defender_casualties = max(1, int(defender_army.troops.total * 0.05))

        # Morale drops for defender
        # (morale adjustment applied in apply_battle_result)

        # Determine outcome based on power ratio
        ratio = attacker_cp / defender_cp if defender_cp > 0 else float("inf")
        if ratio >= 1.5:
            outcome = BattleOutcome.GREAT_VICTORY
        elif ratio >= 1.2:
            outcome = BattleOutcome.MINOR_VICTORY
        elif ratio > 1.0:
            outcome = BattleOutcome.NARROW_VICTORY
        else:
            outcome = BattleOutcome.DEFEAT

        attacker_won = outcome in (
            BattleOutcome.GREAT_VICTORY,
            BattleOutcome.MINOR_VICTORY,
            BattleOutcome.NARROW_VICTORY,
        )

        return BattleResult(
            outcome=outcome,
            attacker_cp=attacker_cp,
            defender_cp=defender_cp,
            attacker_casualties=attacker_casualties,
            defender_casualties=defender_casualties,
            city_captured=attacker_won,
            defender_routed=False,
            attacker_routed=False,
            reputation_change=REPUTATION_BATTLE_BASE.get("siege", 2) if attacker_won else 0,
        )

    elif tactics == "surrender":
        # Persuade surrender: success based on power ratio + morale + diplomacy
        attacker_cp = calculate_combat_power(
            attacker_army, game_state, True, city.terrain,
        )
        defender_cp = calculate_combat_power(
            defender_army, game_state, False, city.terrain,
        )
        defender_cp *= (1 + fort_bonus)

        # Success probability based on power ratio and defender morale
        power_ratio = attacker_cp / defender_cp if defender_cp > 0 else float("inf")
        morale_factor = 1.0 - (defender_army.morale / MORALE_RANGE[1])  # lower morale = easier

        # Base success chance
        success_chance = min(0.9, max(0.1, (power_ratio - 1.0) * 0.3 + morale_factor * 0.4))

        if random.random() < success_chance:
            # Surrender accepted
            defender_casualties = defender_army.troops.total  # whole army surrenders
            return BattleResult(
                outcome=BattleOutcome.GREAT_VICTORY,
                attacker_cp=attacker_cp,
                defender_cp=defender_cp,
                attacker_casualties=0,
                defender_casualties=0,  # no deaths, they surrender
                city_captured=True,
                generals_captured=list(defender_army.generals),
                defender_routed=True,
            )
        else:
            # Surrender refused -- falls back to assault with reduced morale
            defender_army.morale = max(MORALE_RANGE[0], defender_army.morale - 0.1)
            return resolve_battle(
                attacker_army=attacker_army,
                defender_army=defender_army,
                battle_type=BattleType.SIEGE,
                game_state=game_state,
                terrain=city.terrain,
                fortification_bonus=fort_bonus,
            )
    else:
        raise ValueError(f"Unknown siege tactics: '{tactics}'. Must be 'assault', 'siege', or 'surrender'")


# ---------------------------------------------------------------------------
# Apply battle result to game state
# ---------------------------------------------------------------------------


def _remove_casualties(army: Army, casualties: int) -> None:
    """Remove casualties from an army, distributed proportionally across quality tiers."""
    if casualties <= 0:
        return

    total = army.troops.total
    if total == 0:
        return

    # Cap casualties at total
    casualties = min(casualties, total)

    # Distribute proportionally across quality tiers
    remaining = casualties
    for quality in ("elite", "veteran", "regular", "recruit"):
        if remaining <= 0:
            break
        count = getattr(army.troops, quality, 0)
        # Proportional share
        share = int(casualties * (count / total))
        actual = min(share, count, remaining)
        setattr(army.troops, quality, count - actual)
        remaining -= actual

    # If any remaining due to rounding, remove from the largest tier
    while remaining > 0:
        best_quality = max(
            ("recruit", "regular", "veteran", "elite"),
            key=lambda q: getattr(army.troops, q, 0),
        )
        count = getattr(army.troops, best_quality, 0)
        if count <= 0:
            break
        remove = min(count, remaining)
        setattr(army.troops, best_quality, count - remove)
        remaining -= remove


def _find_nearest_friendly_city(
    army: Army, game_state: GameState,
) -> Optional[str]:
    """Find the nearest friendly city for retreat.

    For simplicity, returns the closest city owned by the army's faction
    (by position string match or first available).
    """
    faction_cities = game_state.get_faction_cities(army.faction)
    if not faction_cities:
        return None

    # Prefer the capital if available
    faction = game_state.get_faction(army.faction)
    if faction and faction.capital:
        return faction.capital

    # Otherwise just return the first one
    return faction_cities[0].id


def apply_battle_result(
    result: BattleResult,
    attacker_army: Army,
    defender_army: Army,
    game_state: GameState,
    target_city_id: Optional[str] = None,
    battle_type: BattleType = BattleType.ENCOUNTER,
) -> None:
    """Apply battle result to game state.

    Effects applied:
    - Remove casualties from both armies.
    - Handle rout (remove army from game state).
    - Handle retreat (move to nearest friendly city).
    - Handle city capture (transfer ownership).
    - Handle general capture.
    - Update faction reputation.
    - Add to battle log.

    Parameters
    ----------
    result : BattleResult
        The resolved battle result.
    attacker_army : Army
        The attacking army.
    defender_army : Army
        The defending army.
    game_state : GameState
        Current game state (mutated in place).
    target_city_id : Optional[str]
        City ID being attacked (for siege battles).
    """
    # 1. Remove casualties
    _remove_casualties(attacker_army, result.attacker_casualties)
    _remove_casualties(defender_army, result.defender_casualties)

    # 2. Handle routed armies
    if result.attacker_routed:
        # Remove attacker army from game
        game_state.armies.pop(attacker_army.id, None)
        # Capture attacker's generals
        for gen_id in attacker_army.generals:
            gen = game_state.get_general(gen_id)
            if gen and not gen.is_captured:
                gen.is_captured = True
                gen.captured_by = defender_army.faction
    elif result.attacker_casualties > 0 and attacker_army.troops.total > 0:
        # Survived but took losses -- check if attacker needs to retreat
        attacker_won = result.outcome in (
            BattleOutcome.GREAT_VICTORY,
            BattleOutcome.MINOR_VICTORY,
            BattleOutcome.NARROW_VICTORY,
            BattleOutcome.PYRRHIC_VICTORY,
        )
        if not attacker_won:
            # Attacker lost but wasn't routed: retreat
            retreat_city = _find_nearest_friendly_city(attacker_army, game_state)
            if retreat_city:
                attacker_army.position = retreat_city
                attacker_army.status = ArmyStatus.GARRISON

    if result.defender_routed:
        # Remove defender army from game
        game_state.armies.pop(defender_army.id, None)
        # Capture defender's generals
        for gen_id in defender_army.generals:
            gen = game_state.get_general(gen_id)
            if gen and not gen.is_captured:
                gen.is_captured = True
                gen.captured_by = attacker_army.faction
    elif result.defender_casualties > 0 and defender_army.troops.total > 0:
        # Defender survived but lost: retreat if city captured
        if result.city_captured:
            retreat_city = _find_nearest_friendly_city(defender_army, game_state)
            if retreat_city:
                defender_army.position = retreat_city
                defender_army.status = ArmyStatus.GARRISON

    # 3. Handle captured generals (from result, for non-rout cases)
    for gen_id in result.generals_captured:
        gen = game_state.get_general(gen_id)
        if gen and not gen.is_captured:
            gen.is_captured = True
            # Captured by the winning side
            attacker_won = result.outcome in (
                BattleOutcome.GREAT_VICTORY,
                BattleOutcome.MINOR_VICTORY,
                BattleOutcome.NARROW_VICTORY,
                BattleOutcome.PYRRHIC_VICTORY,
            )
            gen.captured_by = attacker_army.faction if attacker_won else defender_army.faction

    # 4. Handle city capture
    if result.city_captured and target_city_id:
        city = game_state.get_city(target_city_id)
        if city:
            attacker_won = result.outcome in (
                BattleOutcome.GREAT_VICTORY,
                BattleOutcome.MINOR_VICTORY,
                BattleOutcome.NARROW_VICTORY,
                BattleOutcome.PYRRHIC_VICTORY,
            )
            if attacker_won:
                city.owner = attacker_army.faction
                # Move attacker army into the city
                attacker_army.position = target_city_id
                attacker_army.status = ArmyStatus.GARRISON

    # 5. Update reputation
    if result.reputation_change != 0:
        attacker_won = result.outcome in (
            BattleOutcome.GREAT_VICTORY,
            BattleOutcome.MINOR_VICTORY,
            BattleOutcome.NARROW_VICTORY,
            BattleOutcome.PYRRHIC_VICTORY,
        )
        if attacker_won:
            faction = game_state.get_faction(attacker_army.faction)
            if faction:
                faction.reputation = max(
                    0, min(100, faction.reputation + result.reputation_change),
                )
            # Reputation loss for loser
            loser_faction = game_state.get_faction(defender_army.faction)
            if loser_faction:
                casualty_pct = (
                    result.defender_casualties / max(1, defender_army.troops.total + result.defender_casualties)
                )
                if casualty_pct >= 0.5:
                    loss = REPUTATION_LOSS["major"]
                elif casualty_pct >= 0.3:
                    loss = REPUTATION_LOSS["moderate"]
                else:
                    loss = REPUTATION_LOSS["minor"]
                loser_faction.reputation = max(0, loser_faction.reputation - loss)
        else:
            # Attacker lost
            faction = game_state.get_faction(attacker_army.faction)
            if faction:
                casualty_pct = (
                    result.attacker_casualties / max(1, attacker_army.troops.total + result.attacker_casualties)
                )
                if casualty_pct >= 0.5:
                    loss = REPUTATION_LOSS["major"]
                elif casualty_pct >= 0.3:
                    loss = REPUTATION_LOSS["moderate"]
                else:
                    loss = REPUTATION_LOSS["minor"]
                faction.reputation = max(0, faction.reputation - loss)

    # 6. Add to battle log
    record = BattleRecord(
        turn=game_state.turn,
        phase=game_state.phase.value,
        battle_type=battle_type,
        attacker_faction=attacker_army.faction,
        defender_faction=defender_army.faction,
        location=target_city_id or defender_army.position,
        attacker_cp=result.attacker_cp,
        defender_cp=result.defender_cp,
        result=result.outcome.value,
        attacker_casualties=result.attacker_casualties,
        defender_casualties=result.defender_casualties,
        city_captured=result.city_captured,
    )

    game_state.battle_log.append(record)
