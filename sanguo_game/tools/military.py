"""
sanguo_game.tools.military -- Six military tools for agent actions.

Tools:
    march_army    -- Move an army to a target location.
    siege_city    -- Attack or besiege an enemy city.
    surround_army -- Surround an enemy army with multiple friendly armies.
    breakout      -- Attempt to break out of a surround.
    set_ambush    -- Set an ambush at a location.
    mass_battle   -- Initiate a large-scale battle involving many armies.
"""

from __future__ import annotations

import random
from typing import Dict, List, Optional

from sanguo_game.config import (
    AMBUSH_DURATION_TURNS,
    BREAKOUT_FAILURE_EXTRA_CASUALTY,
    GRAIN_CARRY_TURNS,
    MASS_BATTLE_MIN_TROOPS,
    TERRAIN_MODIFIERS,
)
from sanguo_game.engine.combat import (
    BattleOutcome,
    BattleResult,
    apply_battle_result,
    calculate_combat_power,
    resolve_battle,
    resolve_siege,
)
from sanguo_game.engine.game_state import (
    Army,
    ArmyStatus,
    BattleType,
    GameState,
    TerrainType,
    TroopComposition,
)
from sanguo_game.engine.validator import (
    validate_action_points,
    validate_army_has_general,
    validate_army_ownership,
    validate_army_status,
    validate_march,
    validate_siege,
)
from sanguo_game.tools.base import ToolBase, ToolResult


# =====================================================================
# 1. march_army
# =====================================================================


class MarchArmyTool(ToolBase):
    """Move an army to a target location.

    Validates ownership, general assignment, status, AP, and target reachability.
    Consumes grain proportional to troop count and distance.
    """

    name: str = "march_army"
    description: str = (
        "Move an army to a target city.  The army must have a general, "
        "not be already marching, and the faction must have available AP."
    )
    parameters: Dict = {
        "type": "object",
        "properties": {
            "army_id": {"type": "string", "description": "ID of the army to march."},
            "target_location": {
                "type": "string",
                "description": "City ID of the march destination.",
            },
            "general_id": {
                "type": "string",
                "description": "Optional general ID for direction change.",
            },
        },
        "required": ["army_id", "target_location"],
    }

    # ---------- validation ----------

    def validate_params(self, params: Dict, game_state: GameState) -> ToolResult:
        army_id = params.get("army_id", "")
        target = params.get("target_location", "")
        army = game_state.get_army(army_id)
        if army is None:
            return ToolResult(success=False, message=f"Army '{army_id}' not found")

        # Composite march validation
        result = validate_march(army_id, target, army.faction, game_state)
        if not result.valid:
            return ToolResult(success=False, message=result.reason)

        # Check not surrounded
        if army.status == ArmyStatus.SURROUNDED:
            return ToolResult(
                success=False,
                message=f"Army '{army_id}' is surrounded and cannot march",
            )

        # Check grain sufficiency (rough estimate)
        target_city = game_state.get_city(target)
        if target_city is None:
            return ToolResult(
                success=False, message=f"Target city '{target}' not found"
            )

        # Grain needed = troops * grain_cost_per_unit
        # We use a simple factor based on terrain
        terrain_key = target_city.terrain.value
        terrain_coeff = TERRAIN_MODIFIERS.get(terrain_key, {}).get("march", 1.0)
        grain_needed = int(army.troops.total * terrain_coeff * 0.5)
        if army.grain < grain_needed:
            return ToolResult(
                success=False,
                message=(
                    f"Not enough grain: need {grain_needed}, "
                    f"army has {army.grain}"
                ),
            )

        return ToolResult(success=True, message="Validation passed")

    # ---------- execution ----------

    def execute(self, params: Dict, game_state: GameState, **kwargs) -> ToolResult:
        army_id = params["army_id"]
        target = params["target_location"]
        army = game_state.get_army(army_id)
        assert army is not None

        target_city = game_state.get_city(target)
        assert target_city is not None

        terrain_key = target_city.terrain.value
        terrain_coeff = TERRAIN_MODIFIERS.get(terrain_key, {}).get("march", 1.0)

        # Calculate march time (distance x terrain coefficient)
        # For simplicity we use terrain_coeff directly as a proxy for distance
        march_time = round(terrain_coeff, 2)

        # Consume grain
        grain_consumed = int(army.troops.total * terrain_coeff * 0.5)
        grain_consumed = min(grain_consumed, army.grain)
        army.grain -= grain_consumed

        # Deduct lord AP
        faction = game_state.get_faction(army.faction)
        if faction:
            current_ap = faction.action_points.get("lord", 0)
            faction.action_points["lord"] = max(0, current_ap - 1)

        # Set army state
        army.status = ArmyStatus.MARCHING
        army.destination = target
        army.march_progress = 0.0

        return ToolResult(
            success=True,
            message=f"Army '{army_id}' marching to '{target}'",
            data={
                "new_position": army.position,
                "destination": target,
                "march_time": march_time,
                "grain_consumed": grain_consumed,
            },
            state_changes={
                "army_id": army_id,
                "status": ArmyStatus.MARCHING.value,
                "destination": target,
                "grain_consumed": grain_consumed,
            },
        )


# =====================================================================
# 2. siege_city
# =====================================================================


class SiegeCityTool(ToolBase):
    """Attack or besiege an enemy city.

    Supports three tactics: assault (direct attack), siege (attrition),
    and surrender (persuade the defenders to give up).
    """

    name: str = "siege_city"
    description: str = (
        "Attack an enemy city using assault, siege, or surrender tactics. "
        "The army must be at the target city, which must be owned by an enemy."
    )
    parameters: Dict = {
        "type": "object",
        "properties": {
            "army_id": {
                "type": "string",
                "description": "ID of the attacking army.",
            },
            "target_city": {
                "type": "string",
                "description": "City ID to besiege.",
            },
            "siege_tactics": {
                "type": "string",
                "enum": ["assault", "siege", "surrender"],
                "description": "Siege tactics: assault, siege, or surrender.",
            },
        },
        "required": ["army_id", "target_city", "siege_tactics"],
    }

    def validate_params(self, params: Dict, game_state: GameState) -> ToolResult:
        army_id = params.get("army_id", "")
        target_city = params.get("target_city", "")
        tactics = params.get("siege_tactics", "")
        army = game_state.get_army(army_id)
        if army is None:
            return ToolResult(success=False, message=f"Army '{army_id}' not found")

        result = validate_siege(army_id, target_city, tactics, army.faction, game_state)
        if not result.valid:
            return ToolResult(success=False, message=result.reason)

        # Army must be at the target city
        if army.position != target_city:
            return ToolResult(
                success=False,
                message=(
                    f"Army '{army_id}' is at '{army.position}', "
                    f"not at target city '{target_city}'"
                ),
            )

        return ToolResult(success=True, message="Validation passed")

    def execute(self, params: Dict, game_state: GameState, **kwargs) -> ToolResult:
        army_id = params["army_id"]
        target_city = params["target_city"]
        tactics = params["siege_tactics"]
        army = game_state.get_army(army_id)
        assert army is not None

        # Deduct lord AP
        faction = game_state.get_faction(army.faction)
        if faction:
            current_ap = faction.action_points.get("lord", 0)
            faction.action_points["lord"] = max(0, current_ap - 1)

        # Set army status
        army.status = ArmyStatus.SIEGING

        # Resolve siege
        battle_result = resolve_siege(army, target_city, tactics, game_state)

        # Determine defender for apply_battle_result
        defender = game_state.get_city_garrison(target_city)
        if defender is None:
            city = game_state.get_city(target_city)
            if city and city.owner:
                defending_armies = game_state.get_field_armies_at(
                    target_city, city.owner
                )
                if defending_armies:
                    defender = defending_armies[0]

        if defender is not None:
            apply_battle_result(
                battle_result,
                army,
                defender,
                game_state,
                target_city_id=target_city,
                battle_type=BattleType.SIEGE,
            )

        city_captured = battle_result.city_captured

        return ToolResult(
            success=True,
            message=(
                f"Siege of '{target_city}' with '{tactics}' tactics: "
                f"{battle_result.outcome.value}"
            ),
            data={
                "battle_result": battle_result.outcome.value,
                "attacker_casualties": battle_result.attacker_casualties,
                "defender_casualties": battle_result.defender_casualties,
                "city_captured": city_captured,
            },
            state_changes={
                "army_id": army_id,
                "status": army.status.value,
                "city_captured": city_captured,
                "target_city": target_city,
            },
        )


# =====================================================================
# 3. surround_army
# =====================================================================


class SurroundArmyTool(ToolBase):
    """Surround an enemy army with >= 2 friendly armies.

    All surrounding armies must be adjacent to the target and belong to
    the same faction.
    """

    name: str = "surround_army"
    description: str = (
        "Surround an enemy army with multiple friendly armies. "
        "Requires at least 2 surrounding armies, all adjacent to the "
        "target, all belonging to the same faction."
    )
    parameters: Dict = {
        "type": "object",
        "properties": {
            "target_army_id": {
                "type": "string",
                "description": "ID of the enemy army to surround.",
            },
            "surrounding_armies": {
                "type": "array",
                "items": {"type": "string"},
                "description": "List of army IDs to perform the surround.",
            },
        },
        "required": ["target_army_id", "surrounding_armies"],
    }

    def validate_params(self, params: Dict, game_state: GameState) -> ToolResult:
        target_id = params.get("target_army_id", "")
        surrounding_ids = params.get("surrounding_armies", [])

        target = game_state.get_army(target_id)
        if target is None:
            return ToolResult(
                success=False, message=f"Target army '{target_id}' not found"
            )

        # Need >= 2 surrounding armies
        if len(surrounding_ids) < 2:
            return ToolResult(
                success=False,
                message="Need at least 2 surrounding armies",
            )

        # All surrounding armies must exist
        surrounding_armies: List[Army] = []
        for sid in surrounding_ids:
            s_army = game_state.get_army(sid)
            if s_army is None:
                return ToolResult(
                    success=False, message=f"Surrounding army '{sid}' not found"
                )
            surrounding_armies.append(s_army)

        # All must be same faction
        factions = {a.faction for a in surrounding_armies}
        if len(factions) != 1:
            return ToolResult(
                success=False,
                message="All surrounding armies must belong to the same faction",
            )

        # Target must be enemy of surrounding faction
        surround_faction = surrounding_armies[0].faction
        if target.faction == surround_faction:
            return ToolResult(
                success=False,
                message="Cannot surround your own army",
            )

        # All surrounding armies must be at the same position as the target
        for s_army in surrounding_armies:
            if s_army.position != target.position:
                return ToolResult(
                    success=False,
                    message=(
                        f"Surrounding army '{s_army.id}' is at "
                        f"'{s_army.position}', not at target position "
                        f"'{target.position}'"
                    ),
                )

        return ToolResult(success=True, message="Validation passed")

    def execute(self, params: Dict, game_state: GameState, **kwargs) -> ToolResult:
        target_id = params["target_army_id"]
        surrounding_ids = params["surrounding_armies"]

        target = game_state.get_army(target_id)
        assert target is not None

        # Set target army to SURROUNDED
        target.status = ArmyStatus.SURROUNDED

        # Set surrounding armies to surrounding mode (FIELD status is fine;
        # we do not have a dedicated "surrounding" status)
        for sid in surrounding_ids:
            s_army = game_state.get_army(sid)
            if s_army is not None:
                s_army.status = ArmyStatus.FIELD

        return ToolResult(
            success=True,
            message=f"Army '{target_id}' is now surrounded",
            data={
                "surround_success": True,
                "surrounded_army_status": ArmyStatus.SURROUNDED.value,
                "surrounding_armies": surrounding_ids,
            },
            state_changes={
                "target_army_id": target_id,
                "target_status": ArmyStatus.SURROUNDED.value,
            },
        )


# =====================================================================
# 4. breakout
# =====================================================================


class BreakoutTool(ToolBase):
    """Attempt to break out of a surround.

    The army must be SURROUNDED.  A breakout battle is resolved; success
    moves the army to the break direction, failure adds extra casualties.
    """

    name: str = "breakout"
    description: str = (
        "Attempt to break out of a surround.  The army must currently be "
        "SURROUNDED.  On success the army moves to the specified direction; "
        "on failure it suffers 30% extra casualties."
    )
    parameters: Dict = {
        "type": "object",
        "properties": {
            "army_id": {
                "type": "string",
                "description": "ID of the surrounded army.",
            },
            "break_direction": {
                "type": "string",
                "description": "City ID to break toward.",
            },
        },
        "required": ["army_id", "break_direction"],
    }

    def validate_params(self, params: Dict, game_state: GameState) -> ToolResult:
        army_id = params.get("army_id", "")
        break_dir = params.get("break_direction", "")
        army = game_state.get_army(army_id)
        if army is None:
            return ToolResult(success=False, message=f"Army '{army_id}' not found")

        if army.status != ArmyStatus.SURROUNDED:
            return ToolResult(
                success=False,
                message=(
                    f"Army '{army_id}' is not surrounded "
                    f"(status: {army.status.value})"
                ),
            )

        # Break direction must be a valid city
        target_city = game_state.get_city(break_dir)
        if target_city is None:
            return ToolResult(
                success=False,
                message=f"Break direction city '{break_dir}' not found",
            )

        return ToolResult(success=True, message="Validation passed")

    def execute(self, params: Dict, game_state: GameState, **kwargs) -> ToolResult:
        army_id = params["army_id"]
        break_dir = params["break_direction"]
        army = game_state.get_army(army_id)
        assert army is not None

        # Find a surrounding enemy army to fight
        surrounding_enemies = [
            a
            for a in game_state.armies.values()
            if a.position == army.position
            and a.faction != army.faction
            and a.id != army_id
        ]

        if not surrounding_enemies:
            # No surrounding enemy found -- auto breakout
            army.status = ArmyStatus.FIELD
            army.position = break_dir
            return ToolResult(
                success=True,
                message=f"Army '{army_id}' broke out (no surrounding enemy found)",
                data={
                    "success": True,
                    "casualties": 0,
                    "new_position": break_dir,
                },
                state_changes={
                    "army_id": army_id,
                    "status": ArmyStatus.FIELD.value,
                    "position": break_dir,
                },
            )

        # Fight the nearest surrounding army
        defender = surrounding_enemies[0]
        target_city = game_state.get_city(break_dir)
        terrain = target_city.terrain if target_city else TerrainType.PLAIN

        battle_result = resolve_battle(
            attacker_army=army,
            defender_army=defender,
            battle_type=BattleType.BREAKOUT,
            game_state=game_state,
            terrain=terrain,
        )

        attacker_won = battle_result.outcome in (
            BattleOutcome.GREAT_VICTORY,
            BattleOutcome.MINOR_VICTORY,
            BattleOutcome.NARROW_VICTORY,
            BattleOutcome.PYRRHIC_VICTORY,
        )

        if attacker_won:
            # Move to break direction, clear SURROUNDED
            old_position = army.position
            army.status = ArmyStatus.FIELD
            army.position = break_dir

            # Apply casualties via apply_battle_result
            apply_battle_result(
                battle_result, army, defender, game_state,
                battle_type=BattleType.BREAKOUT,
            )

            # Re-apply position (apply_battle_result may have changed it)
            if army.id in game_state.armies:
                army.position = break_dir
                army.status = ArmyStatus.FIELD

            return ToolResult(
                success=True,
                message=f"Army '{army_id}' successfully broke out to '{break_dir}'",
                data={
                    "success": True,
                    "casualties": battle_result.attacker_casualties,
                    "new_position": break_dir,
                    "battle_outcome": battle_result.outcome.value,
                },
                state_changes={
                    "army_id": army_id,
                    "status": ArmyStatus.FIELD.value,
                    "position": break_dir,
                },
            )
        else:
            # Failed: extra 30% casualties, stay SURROUNDED
            extra_casualties = int(
                army.troops.total * BREAKOUT_FAILURE_EXTRA_CASUALTY
            )

            # Apply battle result first
            apply_battle_result(
                battle_result, army, defender, game_state,
                battle_type=BattleType.BREAKOUT,
            )

            # Apply extra casualties
            if army.id in game_state.armies and extra_casualties > 0:
                total = army.troops.total
                to_remove = min(extra_casualties, total)
                # Remove proportionally from recruit tier first
                for q in ("recruit", "regular", "veteran", "elite"):
                    if to_remove <= 0:
                        break
                    count = getattr(army.troops, q, 0)
                    remove = min(count, to_remove)
                    setattr(army.troops, q, count - remove)
                    to_remove -= remove

            # Stay SURROUNDED
            if army.id in game_state.armies:
                army.status = ArmyStatus.SURROUNDED

            total_casualties = (
                battle_result.attacker_casualties + extra_casualties
            )

            return ToolResult(
                success=False,
                message=(
                    f"Army '{army_id}' failed to break out. "
                    f"Extra casualties: {extra_casualties}"
                ),
                data={
                    "success": False,
                    "casualties": total_casualties,
                    "extra_casualties": extra_casualties,
                    "new_position": army.position if army.id in game_state.armies else "destroyed",
                    "battle_outcome": battle_result.outcome.value,
                },
                state_changes={
                    "army_id": army_id,
                    "status": ArmyStatus.SURROUNDED.value,
                },
            )


# =====================================================================
# 5. set_ambush
# =====================================================================


class SetAmbushTool(ToolBase):
    """Set an ambush at the army's current location.

    The location must have suitable terrain (mountain, forest, or pass).
    The army enters AMBUSHING status for up to 3 turns.
    """

    name: str = "set_ambush"
    description: str = (
        "Set an ambush at the current location.  The terrain must be "
        "mountain, forest, or pass.  The army will be in AMBUSHING status "
        "for up to 3 turns."
    )
    parameters: Dict = {
        "type": "object",
        "properties": {
            "army_id": {
                "type": "string",
                "description": "ID of the army to set ambush.",
            },
            "ambush_location": {
                "type": "string",
                "description": "City ID or location where the ambush is set.",
            },
            "target_faction": {
                "type": "string",
                "description": "Optional faction ID to target.",
            },
        },
        "required": ["army_id", "ambush_location"],
    }

    AMBUSH_TERRAINS = {
        TerrainType.MOUNTAIN,
        TerrainType.FOREST,
        TerrainType.PASS,
    }

    def validate_params(self, params: Dict, game_state: GameState) -> ToolResult:
        army_id = params.get("army_id", "")
        location = params.get("ambush_location", "")
        army = game_state.get_army(army_id)
        if army is None:
            return ToolResult(success=False, message=f"Army '{army_id}' not found")

        # Army must be at the ambush location
        if army.position != location:
            return ToolResult(
                success=False,
                message=(
                    f"Army '{army_id}' is at '{army.position}', "
                    f"not at ambush location '{location}'"
                ),
            )

        # Check terrain
        city = game_state.get_city(location)
        if city is None:
            return ToolResult(
                success=False, message=f"Location '{location}' not found"
            )

        if city.terrain not in self.AMBUSH_TERRAINS:
            return ToolResult(
                success=False,
                message=(
                    f"Terrain at '{location}' is '{city.terrain.value}', "
                    f"not suitable for ambush "
                    f"(must be mountain, forest, or pass)"
                ),
            )

        # Army must not already be in action
        if army.status in (ArmyStatus.MARCHING, ArmyStatus.SIEGING, ArmyStatus.AMBUSHING):
            return ToolResult(
                success=False,
                message=(
                    f"Army '{army_id}' is already in action "
                    f"(status: {army.status.value})"
                ),
            )

        return ToolResult(success=True, message="Validation passed")

    def execute(self, params: Dict, game_state: GameState, **kwargs) -> ToolResult:
        army_id = params["army_id"]
        location = params["ambush_location"]
        target_faction = params.get("target_faction")
        army = game_state.get_army(army_id)
        assert army is not None

        army.status = ArmyStatus.AMBUSHING
        army.ambush_target = target_faction
        army.ambush_turns_left = AMBUSH_DURATION_TURNS

        return ToolResult(
            success=True,
            message=f"Army '{army_id}' set ambush at '{location}'",
            data={
                "ambush_set": True,
                "location": location,
                "turns_active": AMBUSH_DURATION_TURNS,
                "target_faction": target_faction,
            },
            state_changes={
                "army_id": army_id,
                "status": ArmyStatus.AMBUSHING.value,
                "ambush_turns_left": AMBUSH_DURATION_TURNS,
            },
        )


# =====================================================================
# 6. mass_battle
# =====================================================================


class MassBattleTool(ToolBase):
    """Initiate a large-scale battle with many armies.

    Requires total troops >= 20000, all armies at the same location,
    and lord AP >= 2.
    """

    name: str = "mass_battle"
    description: str = (
        "Initiate a mass battle involving multiple armies at a location. "
        "Total friendly troops must be at least 20000, and the lord must "
        "have at least 2 AP."
    )
    parameters: Dict = {
        "type": "object",
        "properties": {
            "armies": {
                "type": "array",
                "items": {"type": "string"},
                "description": "List of friendly army IDs participating.",
            },
            "battle_location": {
                "type": "string",
                "description": "City ID where the battle takes place.",
            },
            "tactics": {
                "type": "string",
                "enum": ["frontal", "flank", "desperate", "fire"],
                "description": "Battle tactics to employ.",
            },
        },
        "required": ["armies", "battle_location", "tactics"],
    }

    TACTICS_BONUSES = {
        "frontal": 0.0,
        "flank": 0.10,
        "desperate": -0.10,
        "fire": 0.20,
    }

    FIRE_TERRAINS = {TerrainType.FOREST, TerrainType.PLAIN}

    def validate_params(self, params: Dict, game_state: GameState) -> ToolResult:
        army_ids = params.get("armies", [])
        location = params.get("battle_location", "")
        tactics = params.get("tactics", "")

        # Validate tactics
        if tactics not in self.TACTICS_BONUSES:
            return ToolResult(
                success=False,
                message=f"Invalid tactics '{tactics}'",
            )

        # Validate armies exist and gather them
        armies: List[Army] = []
        for aid in army_ids:
            army = game_state.get_army(aid)
            if army is None:
                return ToolResult(
                    success=False, message=f"Army '{aid}' not found"
                )
            armies.append(army)

        if not armies:
            return ToolResult(success=False, message="No armies specified")

        # All armies must be at the same location
        faction_id = armies[0].faction
        for army in armies:
            if army.position != location:
                return ToolResult(
                    success=False,
                    message=(
                        f"Army '{army.id}' is at '{army.position}', "
                        f"not at battle location '{location}'"
                    ),
                )
            if army.faction != faction_id:
                return ToolResult(
                    success=False,
                    message=(
                        f"Army '{army.id}' belongs to '{army.faction}', "
                        f"not '{faction_id}'"
                    ),
                )

        # Total troops >= 20000
        total_troops = sum(a.troops.total for a in armies)
        if total_troops < MASS_BATTLE_MIN_TROOPS:
            return ToolResult(
                success=False,
                message=(
                    f"Total troops ({total_troops}) below minimum "
                    f"({MASS_BATTLE_MIN_TROOPS}) for mass battle"
                ),
            )

        # Lord AP >= 2
        ap_result = validate_action_points(faction_id, "lord", 2, game_state)
        if not ap_result.valid:
            return ToolResult(success=False, message=ap_result.reason)

        # Fire tactics requires suitable terrain
        if tactics == "fire":
            city = game_state.get_city(location)
            if city and city.terrain not in self.FIRE_TERRAINS:
                return ToolResult(
                    success=False,
                    message=(
                        f"Fire tactics not available on "
                        f"'{city.terrain.value}' terrain"
                    ),
                )

        return ToolResult(success=True, message="Validation passed")

    def execute(self, params: Dict, game_state: GameState, **kwargs) -> ToolResult:
        army_ids = params["armies"]
        location = params["battle_location"]
        tactics = params["tactics"]

        armies = [game_state.get_army(aid) for aid in army_ids]
        armies = [a for a in armies if a is not None]
        assert armies

        faction_id = armies[0].faction
        faction = game_state.get_faction(faction_id)

        # Deduct lord AP (cost 2)
        if faction:
            current_ap = faction.action_points.get("lord", 0)
            faction.action_points["lord"] = max(0, current_ap - 2)

        # Aggregate friendly CP
        city = game_state.get_city(location)
        terrain = city.terrain if city else TerrainType.PLAIN

        total_friendly_cp = sum(
            calculate_combat_power(a, game_state, is_attacker=True, terrain=terrain)
            for a in armies
        )

        # Apply tactics bonus
        tactics_bonus = self.TACTICS_BONUSES.get(tactics, 0.0)
        if tactics == "fire" and city and city.terrain not in self.FIRE_TERRAINS:
            tactics_bonus = 0.0  # safety check

        total_friendly_cp *= (1 + tactics_bonus)

        # Find enemy armies at location
        enemy_armies = [
            a
            for a in game_state.armies.values()
            if a.position == location
            and a.faction != faction_id
            and a.id not in army_ids
        ]

        if not enemy_armies:
            return ToolResult(
                success=True,
                message="No enemy armies at location for mass battle",
                data={
                    "battle_result": "no_enemy",
                    "casualties_by_army": {},
                    "reputation_change": 0.0,
                },
                state_changes={},
            )

        # Aggregate enemy CP
        total_enemy_cp = sum(
            calculate_combat_power(a, game_state, is_attacker=False, terrain=terrain)
            for a in enemy_armies
        )

        # Simulate battle outcome using resolve_battle between aggregated
        # forces.  We use the largest army from each side as the "primary"
        # for the battle resolution, then distribute casualties proportionally.
        primary_attacker = max(armies, key=lambda a: a.troops.total)
        primary_defender = max(enemy_armies, key=lambda a: a.troops.total)

        # Create a temporary aggregated "army" for battle resolution
        # We use the primary army but scale its troops for battle purposes
        battle_result = resolve_battle(
            attacker_army=primary_attacker,
            defender_army=primary_defender,
            battle_type=BattleType.MASS_BATTLE,
            game_state=game_state,
            terrain=terrain,
        )

        # Apply the battle result to primary combatants
        apply_battle_result(
            battle_result,
            primary_attacker,
            primary_defender,
            game_state,
            target_city_id=location,
            battle_type=BattleType.MASS_BATTLE,
        )

        # Distribute casualties proportionally to other participating armies
        attacker_won = battle_result.outcome in (
            BattleOutcome.GREAT_VICTORY,
            BattleOutcome.MINOR_VICTORY,
            BattleOutcome.NARROW_VICTORY,
            BattleOutcome.PYRRHIC_VICTORY,
        )

        casualties_by_army: Dict[str, int] = {}
        total_friendly_troops = sum(a.troops.total for a in armies)
        total_enemy_troops = sum(a.troops.total for a in enemy_armies)

        # Distribute attacker casualties proportionally
        if battle_result.attacker_casualties > 0 and total_friendly_troops > 0:
            for army in armies:
                if army.id == primary_attacker.id:
                    continue  # already handled by apply_battle_result
                share = army.troops.total / total_friendly_troops
                army_casualties = int(battle_result.attacker_casualties * share)
                if army_casualties > 0 and army.troops.total > 0:
                    to_remove = min(army_casualties, army.troops.total)
                    for q in ("recruit", "regular", "veteran", "elite"):
                        if to_remove <= 0:
                            break
                        count = getattr(army.troops, q, 0)
                        remove = min(count, to_remove)
                        setattr(army.troops, q, count - remove)
                        to_remove -= remove
                casualties_by_army[army.id] = army_casualties

        # Distribute defender casualties proportionally
        if battle_result.defender_casualties > 0 and total_enemy_troops > 0:
            for army in enemy_armies:
                if army.id == primary_defender.id:
                    continue  # already handled by apply_battle_result
                share = army.troops.total / total_enemy_troops
                army_casualties = int(battle_result.defender_casualties * share)
                if army_casualties > 0 and army.troops.total > 0:
                    to_remove = min(army_casualties, army.troops.total)
                    for q in ("recruit", "regular", "veteran", "elite"):
                        if to_remove <= 0:
                            break
                        count = getattr(army.troops, q, 0)
                        remove = min(count, to_remove)
                        setattr(army.troops, q, count - remove)
                        to_remove -= remove
                casualties_by_army[army.id] = army_casualties

        # Record primary combatant casualties too
        casualties_by_army[primary_attacker.id] = battle_result.attacker_casualties
        casualties_by_army[primary_defender.id] = battle_result.defender_casualties

        rep_change = battle_result.reputation_change

        return ToolResult(
            success=True,
            message=(
                f"Mass battle at '{location}': "
                f"{battle_result.outcome.value} "
                f"(tactics: {tactics})"
            ),
            data={
                "battle_result": battle_result.outcome.value,
                "casualties_by_army": casualties_by_army,
                "reputation_change": rep_change,
                "tactics": tactics,
            },
            state_changes={
                "battle_location": location,
                "battle_outcome": battle_result.outcome.value,
            },
        )
