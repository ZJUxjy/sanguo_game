"""
sanguo_game.engine.validator -- Action legality checks.

Every public function returns a ``ValidationResult`` indicating whether the
requested action is legal under current game state.  Composite validators
(march, siege, recruit, develop) combine several atomic checks.
"""

from __future__ import annotations

from typing import Optional

from pydantic import BaseModel

from sanguo_game.config import (
    BUILDING_PROJECTS,
    MAX_FIELD_ARMIES,
    RECRUIT_GOLD_PER_SOLDIER,
)
from sanguo_game.engine.game_state import (
    Army,
    ArmyStatus,
    BuildingType,
    City,
    DiplomacyRelation,
    FactionState,
    GameState,
    General,
)


# ---------------------------------------------------------------------------
# Result model
# ---------------------------------------------------------------------------


class ValidationResult(BaseModel):
    """Result of an action legality check."""

    valid: bool
    reason: str = ""


def _ok() -> ValidationResult:
    """Shorthand for a passing validation."""
    return ValidationResult(valid=True, reason="")


def _fail(reason: str) -> ValidationResult:
    """Shorthand for a failing validation."""
    return ValidationResult(valid=False, reason=reason)


# ---------------------------------------------------------------------------
# Atomic validators
# ---------------------------------------------------------------------------


def validate_action_points(
    faction_id: str,
    ap_type: str,
    amount: int,
    game_state: GameState,
) -> ValidationResult:
    """Check if faction has enough action points.

    Parameters
    ----------
    faction_id : str
        The faction attempting the action.
    ap_type : str
        ``"lord"`` or a ``general_id``.
    amount : int
        AP cost of the action.
    game_state : GameState
        Current game state.

    Returns
    -------
    ValidationResult
    """
    faction = game_state.get_faction(faction_id)
    if faction is None:
        return _fail(f"Faction '{faction_id}' not found")

    available = faction.action_points.get(ap_type, 0)
    if available < amount:
        return _fail(
            f"Not enough AP: need {amount}, have {available} for '{ap_type}'"
        )
    return _ok()


def validate_resources(
    faction_id: str,
    gold_needed: int,
    grain_needed: int,
    game_state: GameState,
) -> ValidationResult:
    """Check if faction has enough gold and grain."""
    faction = game_state.get_faction(faction_id)
    if faction is None:
        return _fail(f"Faction '{faction_id}' not found")

    if faction.gold < gold_needed:
        return _fail(
            f"Not enough gold: need {gold_needed}, have {faction.gold}"
        )

    # Grain is stored per-city; check total across all faction cities
    if grain_needed > 0:
        total_grain = sum(
            c.grain_stock for c in game_state.get_faction_cities(faction_id)
        )
        if total_grain < grain_needed:
            return _fail(
                f"Not enough grain: need {grain_needed}, have {total_grain}"
            )

    return _ok()


def validate_army_position(
    army_id: str,
    required_location: str,
    game_state: GameState,
) -> ValidationResult:
    """Check if army is at the required location."""
    army = game_state.get_army(army_id)
    if army is None:
        return _fail(f"Army '{army_id}' not found")

    if army.position != required_location:
        return _fail(
            f"Army '{army_id}' is at '{army.position}', "
            f"not at required location '{required_location}'"
        )
    return _ok()


def validate_army_has_general(
    army_id: str,
    game_state: GameState,
) -> ValidationResult:
    """Check if army has at least one general assigned.

    Outgoing armies must have a general.  Garrison armies do not need one.
    """
    army = game_state.get_army(army_id)
    if army is None:
        return _fail(f"Army '{army_id}' not found")

    # Garrison armies are excused
    if army.status == ArmyStatus.GARRISON:
        return _ok()

    if not army.generals:
        return _fail(f"Army '{army_id}' has no assigned general")
    return _ok()


def validate_army_status(
    army_id: str,
    required_status: Optional[ArmyStatus],
    game_state: GameState,
) -> ValidationResult:
    """Check if army is in the correct status for the action.

    E.g., marching armies cannot act, surrounded armies can only breakout.
    """
    army = game_state.get_army(army_id)
    if army is None:
        return _fail(f"Army '{army_id}' not found")

    if required_status is None:
        # Any non-marching status is acceptable
        if army.status == ArmyStatus.MARCHING:
            return _fail(f"Army '{army_id}' is marching and cannot act")
        return _ok()

    if army.status != required_status:
        return _fail(
            f"Army '{army_id}' status is '{army.status.value}', "
            f"expected '{required_status.value}'"
        )
    return _ok()


def validate_army_ownership(
    army_id: str,
    faction_id: str,
    game_state: GameState,
) -> ValidationResult:
    """Check if army belongs to the faction."""
    army = game_state.get_army(army_id)
    if army is None:
        return _fail(f"Army '{army_id}' not found")

    if army.faction != faction_id:
        return _fail(
            f"Army '{army_id}' belongs to '{army.faction}', "
            f"not '{faction_id}'"
        )
    return _ok()


def validate_city_ownership(
    city_id: str,
    faction_id: str,
    game_state: GameState,
) -> ValidationResult:
    """Check if city is owned by the faction."""
    city = game_state.get_city(city_id)
    if city is None:
        return _fail(f"City '{city_id}' not found")

    if city.owner != faction_id:
        return _fail(
            f"City '{city_id}' is owned by '{city.owner}', not '{faction_id}'"
        )
    return _ok()


def validate_city_not_besieged(
    city_id: str,
    game_state: GameState,
) -> ValidationResult:
    """Check if city is not under siege (for recruit/develop actions).

    A city is considered besieged when there are enemy armies sieging at it.
    """
    city = game_state.get_city(city_id)
    if city is None:
        return _fail(f"City '{city_id}' not found")

    for army in game_state.armies.values():
        if (
            army.position == city_id
            and army.status == ArmyStatus.SIEGING
            and city.owner is not None
            and army.faction != city.owner
        ):
            return _fail(f"City '{city_id}' is under siege")

    return _ok()


def validate_general_available(
    general_id: str,
    game_state: GameState,
) -> ValidationResult:
    """Check if general is not captured and not already assigned to another army/task."""
    general = game_state.get_general(general_id)
    if general is None:
        return _fail(f"General '{general_id}' not found")

    if general.is_captured:
        return _fail(f"General '{general_id}' is captured")

    if general.assigned_army is not None:
        return _fail(
            f"General '{general_id}' is already assigned to army "
            f"'{general.assigned_army}'"
        )
    return _ok()


def validate_general_in_city(
    general_id: str,
    city_id: str,
    game_state: GameState,
) -> ValidationResult:
    """Check if general is in the specified city."""
    general = game_state.get_general(general_id)
    if general is None:
        return _fail(f"General '{general_id}' not found")

    if general.location != city_id:
        return _fail(
            f"General '{general_id}' is in '{general.location}', "
            f"not '{city_id}'"
        )
    return _ok()


def validate_diplomacy_state(
    faction_a: str,
    faction_b: str,
    expected: DiplomacyRelation,
    game_state: GameState,
) -> ValidationResult:
    """Check diplomacy relation matches expected (e.g., can't attack ally)."""
    diplo = game_state.get_diplomacy(faction_a, faction_b)
    if diplo.relation != expected:
        return _fail(
            f"Diplomacy between '{faction_a}' and '{faction_b}' is "
            f"'{diplo.relation.value}', expected '{expected.value}'"
        )
    return _ok()


def validate_not_at_war(
    faction_a: str,
    faction_b: str,
    game_state: GameState,
) -> ValidationResult:
    """Check factions are NOT at war (for forming alliance)."""
    diplo = game_state.get_diplomacy(faction_a, faction_b)
    if diplo.relation == DiplomacyRelation.AT_WAR:
        return _fail(
            f"Factions '{faction_a}' and '{faction_b}' are at war"
        )
    return _ok()


def validate_troop_limit(
    faction_id: str,
    game_state: GameState,
) -> ValidationResult:
    """Check faction has not exceeded MAX_FIELD_ARMIES limit for field armies."""
    field_armies = [
        a for a in game_state.armies.values()
        if a.faction == faction_id
        and a.status != ArmyStatus.GARRISON
    ]
    if len(field_armies) >= MAX_FIELD_ARMIES:
        return _fail(
            f"Faction '{faction_id}' has reached the field army limit "
            f"of {MAX_FIELD_ARMIES}"
        )
    return _ok()


def validate_building_project(
    city_id: str,
    building_type: str,
    game_state: GameState,
) -> ValidationResult:
    """Check no active project of same type exists in the city."""
    city = game_state.get_city(city_id)
    if city is None:
        return _fail(f"City '{city_id}' not found")

    for project in city.active_projects:
        if project.building_type == BuildingType(building_type):
            return _fail(
                f"City '{city_id}' already has an active "
                f"'{building_type}' project"
            )
    return _ok()


# ---------------------------------------------------------------------------
# Composite validators
# ---------------------------------------------------------------------------


def validate_faction_alive(faction_id: str, game_state: GameState) -> ValidationResult:
    """Check that a faction exists and is alive (not eliminated)."""
    faction = game_state.get_faction(faction_id)
    if faction is None:
        return ValidationResult(valid=False, reason=f"Faction '{faction_id}' not found")
    if not faction.is_alive:
        return ValidationResult(valid=False, reason=f"Faction '{faction_id}' is eliminated")
    return ValidationResult(valid=True)


def validate_march(
    army_id: str,
    target_city: str,
    faction_id: str,
    game_state: GameState,
) -> ValidationResult:
    """Composite validation for march action.

    Checks:
    - Army ownership
    - Army has general
    - Army not already marching
    - Army has AP (lord AP)
    - Target city exists
    """
    # Army ownership
    result = validate_army_ownership(army_id, faction_id, game_state)
    if not result.valid:
        return result

    # Army has general (non-garrison)
    result = validate_army_has_general(army_id, game_state)
    if not result.valid:
        return result

    # Army not already marching
    result = validate_army_status(army_id, None, game_state)
    if not result.valid:
        return result

    # Lord AP available
    result = validate_action_points(faction_id, "lord", 1, game_state)
    if not result.valid:
        return result

    # Target city exists
    target = game_state.get_city(target_city)
    if target is None:
        return _fail(f"Target city '{target_city}' not found")

    return _ok()


def validate_siege(
    army_id: str,
    target_city: str,
    tactics: str,
    faction_id: str,
    game_state: GameState,
) -> ValidationResult:
    """Composite validation for siege.

    Checks:
    - Army ownership
    - Target city exists and owned by enemy
    - Army has general
    - Lord AP available
    - Valid tactics
    """
    # Army ownership
    result = validate_army_ownership(army_id, faction_id, game_state)
    if not result.valid:
        return result

    # Army has general
    result = validate_army_has_general(army_id, game_state)
    if not result.valid:
        return result

    # Target city exists
    target = game_state.get_city(target_city)
    if target is None:
        return _fail(f"Target city '{target_city}' not found")

    # Target city owned by enemy
    if target.owner == faction_id:
        return _fail(f"City '{target_city}' is already owned by '{faction_id}'")
    if target.owner is None:
        return _fail(f"City '{target_city}' is unowned")

    # Lord AP available
    result = validate_action_points(faction_id, "lord", 1, game_state)
    if not result.valid:
        return result

    # Valid tactics
    valid_tactics = {"assault", "siege", "surrender"}
    if tactics not in valid_tactics:
        return _fail(
            f"Invalid siege tactics '{tactics}'. "
            f"Must be one of {valid_tactics}"
        )

    return _ok()


def validate_recruit(
    city_id: str,
    general_id: str,
    amount: int,
    faction_id: str,
    game_state: GameState,
) -> ValidationResult:
    """Composite validation for recruit action.

    Checks:
    - City owned by faction
    - City not besieged
    - General in city and available
    - General has AP
    - Amount is positive
    - Enough gold (amount * RECRUIT_GOLD_PER_SOLDIER)
    """
    # City owned by faction
    result = validate_city_ownership(city_id, faction_id, game_state)
    if not result.valid:
        return result

    # City not besieged
    result = validate_city_not_besieged(city_id, game_state)
    if not result.valid:
        return result

    # General in city
    result = validate_general_in_city(general_id, city_id, game_state)
    if not result.valid:
        return result

    # General available
    result = validate_general_available(general_id, game_state)
    if not result.valid:
        return result

    # Amount must be positive
    if amount <= 0:
        return _fail("Recruit amount must be positive")

    # General AP
    result = validate_action_points(faction_id, general_id, 1, game_state)
    if not result.valid:
        return result

    # Enough gold
    gold_needed = amount * RECRUIT_GOLD_PER_SOLDIER
    result = validate_resources(faction_id, gold_needed, 0, game_state)
    if not result.valid:
        return result

    return _ok()


def validate_develop(
    city_id: str,
    project: str,
    investment: int,
    general_id: str,
    faction_id: str,
    game_state: GameState,
) -> ValidationResult:
    """Composite validation for develop action.

    Checks:
    - City owned
    - City not besieged
    - General available with AP
    - No active project of same type
    - Investment within building cost range
    - Building not at max level
    """
    # City owned by faction
    result = validate_city_ownership(city_id, faction_id, game_state)
    if not result.valid:
        return result

    # City not besieged
    result = validate_city_not_besieged(city_id, game_state)
    if not result.valid:
        return result

    # General in city
    result = validate_general_in_city(general_id, city_id, game_state)
    if not result.valid:
        return result

    # General available
    result = validate_general_available(general_id, game_state)
    if not result.valid:
        return result

    # General AP
    result = validate_action_points(faction_id, general_id, 1, game_state)
    if not result.valid:
        return result

    # Valid building type
    if project not in BUILDING_PROJECTS:
        return _fail(f"Unknown building type '{project}'")

    # No active project of same type
    result = validate_building_project(city_id, project, game_state)
    if not result.valid:
        return result

    # Investment within cost range
    cost_range = BUILDING_PROJECTS[project]["cost_range"]
    if investment < cost_range[0] or investment > cost_range[1]:
        return _fail(
            f"Investment {investment} outside cost range "
            f"{cost_range} for '{project}'"
        )

    # Enough gold
    result = validate_resources(faction_id, investment, 0, game_state)
    if not result.valid:
        return result

    # Building not at max level
    city = game_state.get_city(city_id)
    if city is not None:
        existing = city.buildings.get(project)
        max_level = BUILDING_PROJECTS[project]["max_level"]
        if existing is not None and existing.level >= max_level:
            return _fail(
                f"Building '{project}' in city '{city_id}' is already at "
                f"max level {max_level}"
            )

    return _ok()
