"""
sanguo_game.engine.economy -- Economy system: income, resources, seasons.

Handles city income calculation, troop maintenance, resource shortages,
desertion mechanics, grain transport, and the full economy settlement
cycle executed at the start of every turn (Phase 0).
"""

from __future__ import annotations

from typing import Dict, List, Optional, Tuple

from pydantic import BaseModel

from sanguo_game.config import (
    BUILDING_PROJECTS,
    GRAIN_TRANSPORT_MODES,
    MORALE_SUPPLY_SHORTAGE,
    PROSPERITY_INCOME,
    SEASON_FACTORS,
    SHORTAGE_LEVELS,
    SOLDIER_QUALITY,
    get_season,
)
from sanguo_game.engine.game_state import (
    Army,
    City,
    FactionState,
    GameState,
    SoldierQuality,
    TroopComposition,
)
from sanguo_game.map.map_data import GameMap


# ---------------------------------------------------------------------------
# Income calculations
# ---------------------------------------------------------------------------


def _building_multiplier(building_level: int) -> float:
    """Calculate the multiplier from a building level.

    Level 1 = 1.0, level 5 = 1.6.
    Formula: 1.0 + (level - 1) * 0.15
    """
    return 1.0 + (building_level - 1) * 0.15


def _get_building_level(city: City, building_type: str) -> int:
    """Return the level of a building in a city, defaulting to 1."""
    building = city.buildings.get(building_type)
    if building is not None:
        return building.level
    return 1


def calculate_city_income(
    city: City, game_state: GameState
) -> Tuple[int, int]:
    """Calculate gold and grain income for a city.

    gold_income = base_gold[prosperity] * market_level * (1 - enemy_field_ratio) * season_factor
    grain_income = base_grain[prosperity] * farm_level * (1 - enemy_field_ratio) * season_factor

    Returns (gold_income, grain_income).
    """
    if city.owner is None:
        return (0, 0)

    prosperity_data = PROSPERITY_INCOME.get(city.prosperity)
    if prosperity_data is None:
        return (0, 0)

    base_gold = prosperity_data["gold"]
    base_grain = prosperity_data["grain"]

    market_level = _building_multiplier(_get_building_level(city, "market"))
    farm_level = _building_multiplier(_get_building_level(city, "farm"))

    enemy_ratio = get_enemy_field_ratio(city.id, city.owner, game_state)

    season_name = get_season(game_state.turn)
    season_factor = SEASON_FACTORS[season_name]

    gold_income = int(
        base_gold
        * market_level
        * (1 - enemy_ratio)
        * season_factor["gold"]
    )
    grain_income = int(
        base_grain
        * farm_level
        * (1 - enemy_ratio)
        * season_factor["grain"]
    )

    return (max(gold_income, 0), max(grain_income, 0))


def calculate_faction_income(
    faction_id: str, game_state: GameState
) -> Tuple[int, int]:
    """Total income from all faction cities. Returns (gold, grain)."""
    total_gold = 0
    total_grain = 0
    for city in game_state.get_faction_cities(faction_id):
        gold, grain = calculate_city_income(city, game_state)
        total_gold += gold
        total_grain += grain
    return (total_gold, total_grain)


# ---------------------------------------------------------------------------
# Maintenance calculations
# ---------------------------------------------------------------------------


def calculate_maintenance_cost(troops: TroopComposition) -> Tuple[int, int]:
    """Calculate total gold and grain maintenance cost for troops.

    Uses per-quality costs from config.SOLDIER_QUALITY.
    Returns (gold_cost, grain_cost).
    """
    gold_cost = 0
    grain_cost = 0
    for quality_name in ("recruit", "regular", "veteran", "elite"):
        count = getattr(troops, quality_name, 0)
        if count == 0:
            continue
        quality_data = SOLDIER_QUALITY[quality_name]
        gold_cost += int(count * quality_data["gold_cost"])
        grain_cost += int(count * quality_data["grain_cost"])
    return (gold_cost, grain_cost)


def calculate_faction_maintenance(
    faction_id: str, game_state: GameState
) -> Tuple[int, int]:
    """Total maintenance for all faction armies. Returns (gold, grain)."""
    total_gold = 0
    total_grain = 0
    for army in game_state.get_faction_armies(faction_id):
        gold, grain = calculate_maintenance_cost(army.troops)
        total_gold += gold
        total_grain += grain
    return (total_gold, total_grain)


# ---------------------------------------------------------------------------
# Shortage detection and penalties
# ---------------------------------------------------------------------------


class ShortageResult(BaseModel):
    """Result of a resource shortage check."""

    resource: str  # "gold" or "grain"
    level: str  # "none", "mild", "moderate", "severe"
    shortage_amount: int = 0
    shortage_ratio: float = 0.0  # shortfall / total_need


def check_shortage(total_need: int, available: int) -> ShortageResult:
    """Check resource shortage level based on config.SHORTAGE_LEVELS.

    If available >= total_need, no shortage.
    Otherwise classify the shortfall ratio:
    - mild: shortfall < 20% of need
    - moderate: shortfall 20-50% of need
    - severe: shortfall >= 50% of need

    Returns a ShortageResult with the determined level.
    """
    if total_need <= 0:
        return ShortageResult(resource="unknown", level="none")

    if available >= total_need:
        return ShortageResult(
            resource="unknown",
            level="none",
            shortage_amount=0,
            shortage_ratio=0.0,
        )

    shortfall = total_need - available
    ratio = shortfall / total_need

    # Determine severity level based on config thresholds
    # SHORTAGE_LEVELS is ordered: mild (0.20), moderate (0.50), severe (inf)
    if ratio < SHORTAGE_LEVELS["mild"]["threshold"]:
        level = "mild"
    elif ratio < SHORTAGE_LEVELS["moderate"]["threshold"]:
        level = "moderate"
    else:
        level = "severe"

    return ShortageResult(
        resource="unknown",
        level=level,
        shortage_amount=shortfall,
        shortage_ratio=ratio,
    )


def check_resource_shortage(
    resource: str, total_need: int, available: int
) -> ShortageResult:
    """Check shortage for a named resource. Convenience wrapper around check_shortage."""
    result = check_shortage(total_need, available)
    result.resource = resource
    return result


def apply_shortage_penalties(
    faction_id: str, shortage: ShortageResult, game_state: GameState
) -> List[str]:
    """Apply shortage penalties to faction.

    Mild: loyalty -1 per general, morale -5%
    Moderate: loyalty -2, desertion 3%, morale -10%, combat power -10%
    Severe: loyalty -3, desertion 8%, morale -20%, combat power -25%, no recruiting

    Returns list of penalty event descriptions.
    """
    events: List[str] = []
    faction = game_state.get_faction(faction_id)
    if faction is None or not faction.is_alive:
        return events

    if shortage.level == "none":
        return events

    level_config = SHORTAGE_LEVELS[shortage.level]
    loyalty_penalty = level_config["loyalty_penalty"]
    desertion_rate = level_config["desertion_rate"]

    resource_name = shortage.resource

    # Apply loyalty penalty to all generals
    generals = game_state.get_faction_generals(faction_id)
    for general in generals:
        general.loyalty = max(0, general.loyalty - loyalty_penalty)
    events.append(
        f"{faction.name}: {resource_name} shortage ({shortage.level}) - "
        f"loyalty -{loyalty_penalty} for {len(generals)} generals"
    )

    # Apply morale penalty
    morale_penalty = MORALE_SUPPLY_SHORTAGE.get(shortage.level, 0.0)
    if morale_penalty != 0.0:
        armies = game_state.get_faction_armies(faction_id)
        for army in armies:
            army.morale = max(0.0, army.morale + morale_penalty)
        events.append(
            f"{faction.name}: morale {morale_penalty} for {len(armies)} armies"
        )

    # Apply desertion
    if desertion_rate > 0:
        total_deserters = apply_desertion(faction_id, desertion_rate, game_state)
        if total_deserters > 0:
            events.append(
                f"{faction.name}: {total_deserters} troops deserted "
                f"({desertion_rate:.0%} desertion rate)"
            )

    return events


def apply_desertion(
    faction_id: str, rate: float, game_state: GameState
) -> int:
    """Apply desertion to all faction armies. Remove troops from lowest quality first.

    Returns total deserters.
    """
    total_deserters = 0
    armies = game_state.get_faction_armies(faction_id)

    for army in armies:
        # Total troops in this army
        total_troops = army.troops.total
        if total_troops == 0:
            continue

        deserters = int(total_troops * rate)
        if deserters == 0:
            continue

        remaining = deserters
        # Remove from lowest quality first: recruit -> regular -> veteran -> elite
        for quality_name in ("recruit", "regular", "veteran", "elite"):
            if remaining <= 0:
                break
            current = getattr(army.troops, quality_name)
            removed = min(current, remaining)
            setattr(army.troops, quality_name, current - removed)
            remaining -= removed

        total_deserters += deserters - remaining

    return total_deserters


# ---------------------------------------------------------------------------
# Enemy field ratio
# ---------------------------------------------------------------------------


def get_enemy_field_ratio(
    city_id: str, faction_id: str, game_state: GameState
) -> float:
    """Calculate enemy troop presence ratio at a city.

    Ratio = enemy troops / (friendly troops + enemy troops).
    Returns 0 if no enemies or no troops at all.
    """
    # Get all armies at this city
    friendly_troops = 0
    enemy_troops = 0

    for army in game_state.armies.values():
        if army.position == city_id:
            troop_count = army.troops.total
            if army.faction == faction_id:
                friendly_troops += troop_count
            else:
                # Check if this faction is an enemy (at war)
                # For simplicity, any non-friendly army at the city counts as enemy
                # presence that disrupts economy
                diplomacy = game_state.get_diplomacy(faction_id, army.faction)
                from sanguo_game.engine.game_state import DiplomacyRelation

                if diplomacy.relation == DiplomacyRelation.AT_WAR:
                    enemy_troops += troop_count

    total = friendly_troops + enemy_troops
    if total == 0 or enemy_troops == 0:
        return 0.0

    return enemy_troops / total


# ---------------------------------------------------------------------------
# Grain transport
# ---------------------------------------------------------------------------


def transport_grain(
    from_city: str,
    to_city: str,
    amount: int,
    game_state: GameState,
    game_map: GameMap,
    mode: str = "land",
) -> dict:
    """Transport grain between cities.

    - Deduct grain from source city stock
    - Calculate loss: distance * loss_per_tile (config.GRAIN_TRANSPORT_MODES)
    - Add remaining to destination city stock
    - Returns {success, delivered_amount, lost_amount, cost_time}

    For multi-hop paths, we calculate the shortest path distance.
    """
    source = game_state.get_city(from_city)
    dest = game_state.get_city(to_city)

    if source is None or dest is None:
        return {
            "success": False,
            "delivered_amount": 0,
            "lost_amount": 0,
            "cost_time": 0,
            "error": "City not found",
        }

    if source.grain_stock < amount:
        return {
            "success": False,
            "delivered_amount": 0,
            "lost_amount": 0,
            "cost_time": 0,
            "error": "Insufficient grain stock",
        }

    if amount <= 0:
        return {
            "success": False,
            "delivered_amount": 0,
            "lost_amount": 0,
            "cost_time": 0,
            "error": "Amount must be positive",
        }

    transport_config = GRAIN_TRANSPORT_MODES.get(mode)
    if transport_config is None:
        return {
            "success": False,
            "delivered_amount": 0,
            "lost_amount": 0,
            "cost_time": 0,
            "error": f"Unknown transport mode: {mode}",
        }

    # Calculate path and raw grid distance using the map
    try:
        from sanguo_game.map.pathfinding import dijkstra

        path, _cost = dijkstra(game_map, from_city, to_city)
        # Sum raw grid distances along the path
        distance = 0
        for i in range(len(path) - 1):
            distance += game_map.get_distance(path[i], path[i + 1])
    except (ValueError, KeyError):
        # Fallback: try direct road
        if game_map.is_connected(from_city, to_city):
            distance = game_map.get_distance(from_city, to_city)
        else:
            return {
                "success": False,
                "delivered_amount": 0,
                "lost_amount": 0,
                "cost_time": 0,
                "error": "No path between cities",
            }

    # Calculate loss
    loss_per_tile = transport_config["loss_per_tile"]
    lost_amount = int(amount * distance * loss_per_tile)
    lost_amount = min(lost_amount, amount)  # Can't lose more than sending
    delivered = amount - lost_amount

    # Calculate travel time
    speed = transport_config["speed"]
    if speed is not None:
        cost_time = distance / speed
    else:
        cost_time = 0  # Army carries its own

    # Apply changes
    source.grain_stock -= amount
    dest.grain_stock += delivered

    return {
        "success": True,
        "delivered_amount": delivered,
        "lost_amount": lost_amount,
        "cost_time": round(cost_time, 2),
    }


# ---------------------------------------------------------------------------
# Full economy settlement (Phase 0)
# ---------------------------------------------------------------------------


def settle_economy(game_state: GameState) -> dict:
    """Settle all economy for the turn (Phase 0).

    For each faction:
    1. Calculate income from all cities (gold + grain)
    2. Calculate maintenance cost (gold + grain)
    3. Apply income to faction gold and city grain stocks
    4. Deduct maintenance
    5. Check for shortages and apply penalties

    Returns dict with settlement details (income, expenses, shortages per faction).
    """
    settlement: Dict[str, dict] = {}

    for faction_id, faction in game_state.factions.items():
        if not faction.is_alive:
            continue

        faction_record: Dict = {
            "income": {"gold": 0, "grain": 0},
            "maintenance": {"gold": 0, "grain": 0},
            "shortages": [],
            "penalties": [],
        }

        # Step 1 & 3: Calculate and apply income
        total_gold_income, total_grain_income = calculate_faction_income(
            faction_id, game_state
        )
        faction_record["income"]["gold"] = total_gold_income
        faction_record["income"]["grain"] = total_grain_income

        # Gold goes to faction treasury
        faction.gold += total_gold_income

        # Grain goes to city stocks (distributed proportionally)
        faction_cities = game_state.get_faction_cities(faction_id)
        if faction_cities and total_grain_income > 0:
            # Distribute grain to cities, prioritizing by garrison size
            total_garrison = 0
            city_garrison_map: Dict[str, int] = {}
            for city in faction_cities:
                garrison = game_state.get_city_garrison(city.id)
                troops = garrison.troops.total if garrison else 0
                city_garrison_map[city.id] = troops
                total_garrison += troops

            if total_garrison > 0:
                remaining_grain = total_grain_income
                cities_list = list(faction_cities)
                for i, city in enumerate(cities_list):
                    if i == len(cities_list) - 1:
                        # Last city gets the remainder to avoid rounding issues
                        city.grain_stock += remaining_grain
                    else:
                        share = int(
                            total_grain_income
                            * city_garrison_map[city.id]
                            / total_garrison
                        )
                        city.grain_stock += share
                        remaining_grain -= share
            else:
                # No garrisons: distribute equally
                per_city = total_grain_income // len(faction_cities)
                remaining = total_grain_income - per_city * len(faction_cities)
                for i, city in enumerate(faction_cities):
                    city.grain_stock += per_city
                    if i == 0:
                        city.grain_stock += remaining

        # Step 2 & 4: Calculate and deduct maintenance
        gold_maint, grain_maint = calculate_faction_maintenance(
            faction_id, game_state
        )
        faction_record["maintenance"]["gold"] = gold_maint
        faction_record["maintenance"]["grain"] = grain_maint

        # Deduct gold maintenance from faction treasury
        actual_gold_spent = min(gold_maint, faction.gold)
        faction.gold -= actual_gold_spent

        # Deduct grain maintenance from city stocks (collect from all cities)
        grain_remaining = grain_maint
        for city in faction_cities:
            if grain_remaining <= 0:
                break
            taken = min(city.grain_stock, grain_remaining)
            city.grain_stock -= taken
            grain_remaining -= taken

        actual_grain_spent = grain_maint - grain_remaining

        # Step 5: Check for shortages and apply penalties
        # Check gold shortage
        if gold_maint > 0:
            gold_shortage = check_resource_shortage(
                "gold", gold_maint, actual_gold_spent
            )
            if gold_shortage.level != "none":
                faction_record["shortages"].append(gold_shortage.model_dump())
                penalty_events = apply_shortage_penalties(
                    faction_id, gold_shortage, game_state
                )
                faction_record["penalties"].extend(penalty_events)

        # Check grain shortage
        if grain_maint > 0:
            grain_shortage = check_resource_shortage(
                "grain", grain_maint, actual_grain_spent
            )
            if grain_shortage.level != "none":
                faction_record["shortages"].append(grain_shortage.model_dump())
                penalty_events = apply_shortage_penalties(
                    faction_id, grain_shortage, game_state
                )
                faction_record["penalties"].extend(penalty_events)

        settlement[faction_id] = faction_record

    return settlement
