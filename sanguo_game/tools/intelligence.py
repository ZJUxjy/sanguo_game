"""
sanguo_game.tools.intelligence -- Two intelligence tools for agent actions.

Tools:
    scout           -- Scout a city for military and economic intelligence.
    view_situation  -- View global, regional, or local strategic situation.
"""

from __future__ import annotations

import random
from typing import Dict, List, Optional

from sanguo_game.engine.game_state import (
    Army,
    ArmyStatus,
    City,
    DiplomacyRelation,
    FactionState,
    GameState,
    General,
)
from sanguo_game.tools.base import ToolBase, ToolResult


# =====================================================================
# 1. scout
# =====================================================================


class ScoutTool(ToolBase):
    """Scout a city for military and economic intelligence.

    Light scouting returns approximate troops and visible generals.
    Deep scouting returns exact details with a 30% detection risk if
    the target has armies present.
    """

    name: str = "scout"
    description: str = (
        "Scout a city for military and economic intelligence. "
        "Light scouting gives approximate information; deep scouting "
        "gives exact details but has a 30% chance of detection if "
        "enemy armies are present."
    )
    parameters: Dict = {
        "type": "object",
        "properties": {
            "faction_id": {
                "type": "string",
                "description": "ID of the faction performing the scout.",
            },
            "target": {
                "type": "string",
                "description": "City ID to scout.",
            },
            "scout_depth": {
                "type": "string",
                "enum": ["light", "deep"],
                "description": "Scout depth: 'light' or 'deep'.",
            },
        },
        "required": ["faction_id", "target", "scout_depth"],
    }

    # ---------- validation ----------

    def validate_params(self, params: Dict, game_state: GameState) -> ToolResult:
        faction_id = params.get("faction_id", "")
        target = params.get("target", "")
        scout_depth = params.get("scout_depth", "")

        faction = game_state.get_faction(faction_id)
        if faction is None:
            return ToolResult(
                success=False, message=f"Faction '{faction_id}' not found"
            )

        target_city = game_state.get_city(target)
        if target_city is None:
            return ToolResult(
                success=False, message=f"Target city '{target}' not found"
            )

        if scout_depth not in ("light", "deep"):
            return ToolResult(
                success=False,
                message=f"Invalid scout depth '{scout_depth}'. Must be 'light' or 'deep'",
            )

        return ToolResult(success=True, message="Validation passed")

    # ---------- execution ----------

    def execute(self, params: Dict, game_state: GameState, **kwargs) -> ToolResult:
        faction_id = params["faction_id"]
        target = params["target"]
        scout_depth = params["scout_depth"]

        city = game_state.get_city(target)
        assert city is not None

        # Find armies at the target city (belonging to the city owner)
        target_armies = [
            a for a in game_state.armies.values() if a.position == target
        ]

        # Find generals at the target city
        target_generals = [
            g
            for g in game_state.generals.values()
            if g.location == target and not g.is_captured
        ]

        # Check detection risk for deep scouting
        detected = False
        if scout_depth == "deep":
            # Check if target city has armies (enemy presence)
            enemy_armies = [
                a for a in target_armies if a.faction != faction_id
            ]
            if enemy_armies:
                detected = random.random() < 0.30

        if scout_depth == "light":
            total_troops = sum(a.troops.total for a in target_armies)
            # Approximate range: 70%-130% of actual
            approx_low = int(total_troops * 0.7)
            approx_high = int(total_troops * 1.3)

            visible_generals = [
                {"id": g.id, "name": g.name} for g in target_generals
            ]

            scout_data = {
                "city_id": target,
                "owner": city.owner,
                "approximate_troops_range": (approx_low, approx_high),
                "visible_generals": visible_generals,
            }

        else:  # deep
            total_troops = sum(a.troops.total for a in target_armies)
            all_generals = [
                {
                    "id": g.id,
                    "name": g.name,
                    "martial": g.martial,
                    "intellect": g.intellect,
                    "command": g.command,
                    "charisma": g.charisma,
                }
                for g in target_generals
            ]

            # Economic status
            defense_level = city.defense
            economic_status = {
                "prosperity": city.prosperity,
                "grain_stock": city.grain_stock,
                "buildings": {
                    k: {"level": v.level}
                    for k, v in city.buildings.items()
                },
            }

            active_projects = [
                {
                    "building_type": p.building_type.value,
                    "target_level": p.target_level,
                    "turns_remaining": p.turns_remaining,
                }
                for p in city.active_projects
            ]

            scout_data = {
                "city_id": target,
                "owner": city.owner,
                "exact_troops": total_troops,
                "troops_by_army": [
                    {
                        "army_id": a.id,
                        "faction": a.faction,
                        "troops": a.troops.total,
                        "status": a.status.value,
                    }
                    for a in target_armies
                ],
                "all_generals_with_stats": all_generals,
                "defense_level": defense_level,
                "economic_status": economic_status,
                "active_projects": active_projects,
            }

        scout_data["detected"] = detected

        return ToolResult(
            success=True,
            message=(
                f"{'Deep' if scout_depth == 'deep' else 'Light'} scout of "
                f"'{target}' completed"
                + (" -- DETECTED!" if detected else "")
            ),
            data=scout_data,
            state_changes={"detected": detected} if detected else {},
        )


# =====================================================================
# 2. view_situation
# =====================================================================


class ViewSituationTool(ToolBase):
    """View the strategic situation at global, regional, or local scope.

    This is a free action (no AP cost) that provides intelligence on
    the current game state from the perspective of a faction.
    """

    name: str = "view_situation"
    description: str = (
        "View the strategic situation.  Global scope shows each faction's "
        "city count and estimated troops.  Regional scope shows cities and "
        "armies in the faction's region.  Local scope shows dynamics "
        "adjacent to faction territory."
    )
    parameters: Dict = {
        "type": "object",
        "properties": {
            "faction_id": {
                "type": "string",
                "description": "ID of the faction viewing the situation.",
            },
            "scope": {
                "type": "string",
                "enum": ["global", "regional", "local"],
                "description": "Scope of the intelligence view.",
            },
        },
        "required": ["faction_id", "scope"],
    }

    # ---------- validation ----------

    def validate_params(self, params: Dict, game_state: GameState) -> ToolResult:
        faction_id = params.get("faction_id", "")
        scope = params.get("scope", "")

        faction = game_state.get_faction(faction_id)
        if faction is None:
            return ToolResult(
                success=False, message=f"Faction '{faction_id}' not found"
            )

        if scope not in ("global", "regional", "local"):
            return ToolResult(
                success=False,
                message=f"Invalid scope '{scope}'. Must be 'global', 'regional', or 'local'",
            )

        return ToolResult(success=True, message="Validation passed")

    # ---------- execution ----------

    def execute(self, params: Dict, game_state: GameState, **kwargs) -> ToolResult:
        faction_id = params["faction_id"]
        scope = params["scope"]

        if scope == "global":
            intel_data = self._global_intel(faction_id, game_state)
        elif scope == "regional":
            intel_data = self._regional_intel(faction_id, game_state)
        else:
            intel_data = self._local_intel(faction_id, game_state)

        return ToolResult(
            success=True,
            message=f"Situation report ({scope} scope) for '{faction_id}'",
            data={
                "scope": scope,
                "intelligence_data": intel_data,
            },
            state_changes={},
        )

    # ---------- scope implementations ----------

    def _global_intel(self, faction_id: str, game_state: GameState) -> Dict:
        """Global intelligence: each faction's city count, estimated troops, diplomacy."""
        faction_data: Dict = {}

        for fid, faction in game_state.factions.items():
            if not faction.is_alive:
                continue

            cities = game_state.get_faction_cities(fid)
            armies = game_state.get_faction_armies(fid)
            total_troops = sum(a.troops.total for a in armies)

            # Collect diplomacy relations
            diplomacy_relations: Dict[str, str] = {}
            for other_fid in game_state.factions:
                if other_fid == fid:
                    continue
                diplo = game_state.get_diplomacy(fid, other_fid)
                diplomacy_relations[other_fid] = diplo.relation.value

            faction_data[fid] = {
                "name": faction.name,
                "city_count": len(cities),
                "estimated_troops": total_troops,
                "gold_estimate": faction.gold,
                "reputation": faction.reputation,
                "diplomacy": diplomacy_relations,
            }

        return faction_data

    def _regional_intel(self, faction_id: str, game_state: GameState) -> Dict:
        """Regional intelligence: all cities and armies in the faction's region."""
        faction_cities = game_state.get_faction_cities(faction_id)

        # Determine faction's region(s) -- collect all states
        regions = set()
        for city in faction_cities:
            regions.add(city.state)

        # Gather all cities and armies in those regions
        regional_cities: List[Dict] = []
        for city in game_state.cities.values():
            if city.state in regions:
                regional_cities.append(
                    {
                        "city_id": city.id,
                        "name": city.name,
                        "state": city.state,
                        "owner": city.owner,
                        "prosperity": city.prosperity,
                        "defense": city.defense,
                    }
                )

        regional_armies: List[Dict] = []
        seen_positions = set()
        for army in game_state.armies.values():
            # Include armies at cities in faction regions
            if army.position in game_state.cities:
                army_city = game_state.cities[army.position]
                if army_city.state in regions:
                    pos_key = army.position
                    if pos_key not in seen_positions or army.faction == faction_id:
                        regional_armies.append(
                            {
                                "army_id": army.id,
                                "faction": army.faction,
                                "position": army.position,
                                "status": army.status.value,
                                "estimated_troops": army.troops.total,
                            }
                        )
                    seen_positions.add(pos_key)

        return {
            "regions": list(regions),
            "cities": regional_cities,
            "armies": regional_armies,
        }

    def _local_intel(self, faction_id: str, game_state: GameState) -> Dict:
        """Local intelligence: dynamics adjacent to faction territory."""
        faction_cities = game_state.get_faction_cities(faction_id)
        faction_city_ids = {c.id for c in faction_cities}

        # Gather adjacent dynamics: cities where faction has presence
        # plus armies at or near those cities
        local_cities: List[Dict] = []
        local_armies: List[Dict] = []

        for city in faction_cities:
            # Gather armies at this city
            armies_at_city = [
                a for a in game_state.armies.values() if a.position == city.id
            ]

            garrison = game_state.get_city_garrison(city.id)
            garrison_size = garrison.troops.total if garrison else 0

            enemy_armies = [
                a for a in armies_at_city if a.faction != faction_id
            ]
            friendly_armies = [
                a for a in armies_at_city if a.faction == faction_id
            ]

            local_cities.append(
                {
                    "city_id": city.id,
                    "name": city.name,
                    "owner": city.owner,
                    "garrison_size": garrison_size,
                    "friendly_armies_count": len(friendly_armies),
                    "friendly_troops": sum(
                        a.troops.total for a in friendly_armies
                    ),
                    "enemy_armies_count": len(enemy_armies),
                    "enemy_troops": sum(
                        a.troops.total for a in enemy_armies
                    ),
                    "grain_stock": city.grain_stock,
                }
            )

            for army in armies_at_city:
                local_armies.append(
                    {
                        "army_id": army.id,
                        "faction": army.faction,
                        "position": army.position,
                        "status": army.status.value,
                        "troops": army.troops.total,
                        "morale": army.morale,
                    }
                )

        return {
            "cities": local_cities,
            "armies": local_armies,
        }
