"""
sanguo_game.tools.domestic -- Four domestic tools for agent actions.

Tools:
    recruit_troops  -- Recruit soldiers in a city using a general.
    collect_tax     -- View income breakdown for a city or all cities.
    develop_city    -- Start a building project in a city.
    assign_general  -- Assign a general to garrison, army, embassy, or scout duty.
"""

from __future__ import annotations

import uuid
from typing import Dict, List, Optional

from sanguo_game.config import (
    BUILDING_PROJECTS,
    PROSPERITY_INCOME,
    RECRUIT_GOLD_PER_SOLDIER,
)
from sanguo_game.engine.economy import calculate_city_income
from sanguo_game.engine.game_state import (
    Army,
    ArmyStatus,
    Building,
    BuildingProject,
    BuildingType,
    City,
    FactionState,
    GameState,
    General,
    TroopComposition,
)
from sanguo_game.engine.validator import (
    validate_action_points,
    validate_city_ownership,
    validate_develop,
    validate_general_available,
    validate_general_in_city,
    validate_recruit,
    validate_resources,
)
from sanguo_game.tools.base import ToolBase, ToolResult


# =====================================================================
# 1. recruit_troops
# =====================================================================


class RecruitTroopsTool(ToolBase):
    """Recruit soldiers in a city using a general.

    Validates city ownership, general presence/availability, AP, and gold.
    Caps recruitment at prosperity-based maximum. Deducts gold and AP.
    """

    name: str = "recruit_troops"
    description: str = (
        "Recruit soldiers in a city.  The city must be owned by the faction, "
        "the general must be in the city and available, and the faction must "
        "have enough gold and the general must have AP."
    )
    parameters: Dict = {
        "type": "object",
        "properties": {
            "city_id": {
                "type": "string",
                "description": "ID of the city to recruit in.",
            },
            "general_id": {
                "type": "string",
                "description": "ID of the general performing recruitment.",
            },
            "amount": {
                "type": "integer",
                "description": "Number of soldiers to recruit.",
            },
        },
        "required": ["city_id", "general_id", "amount"],
    }

    # ---------- validation ----------

    def validate_params(self, params: Dict, game_state: GameState) -> ToolResult:
        city_id = params.get("city_id", "")
        general_id = params.get("general_id", "")
        amount = params.get("amount", 0)
        city = game_state.get_city(city_id)
        if city is None:
            return ToolResult(success=False, message=f"City '{city_id}' not found")

        # Composite recruit validation
        result = validate_recruit(city_id, general_id, amount, city.owner, game_state)
        if not result.valid:
            return ToolResult(success=False, message=result.reason)

        return ToolResult(success=True, message="Validation passed")

    # ---------- execution ----------

    def execute(self, params: Dict, game_state: GameState, **kwargs) -> ToolResult:
        city_id = params["city_id"]
        general_id = params["general_id"]
        amount = params["amount"]

        city = game_state.get_city(city_id)
        general = game_state.get_general(general_id)
        assert city is not None
        assert general is not None

        faction = game_state.get_faction(city.owner)

        # Calculate max recruitment based on prosperity
        prosperity_data = PROSPERITY_INCOME.get(city.prosperity)
        recruit_mult = prosperity_data["recruit_mult"] if prosperity_data else 1.0
        base_recruit = 1000
        max_recruit = int(base_recruit * recruit_mult * (general.charisma / 100))

        # Cap amount at max_recruit
        actual_recruit = min(amount, max_recruit)

        # Recalculate gold cost based on actual amount
        gold_spent = actual_recruit * RECRUIT_GOLD_PER_SOLDIER

        # Deduct gold
        if faction:
            faction.gold -= gold_spent

        # Add troops to city garrison (create one if needed)
        garrison = game_state.get_city_garrison(city_id)
        if garrison is None:
            # Create a new garrison army
            garrison_id = f"garrison_{city_id}"
            garrison = Army(
                id=garrison_id,
                faction=city.owner,
                troops=TroopComposition(recruit=actual_recruit),
                position=city_id,
                status=ArmyStatus.GARRISON,
            )
            game_state.armies[garrison_id] = garrison
        else:
            garrison.troops.recruit += actual_recruit

        # Deduct general AP
        if faction:
            current_ap = faction.action_points.get(general_id, 0)
            faction.action_points[general_id] = max(0, current_ap - 1)

        garrison_size = garrison.troops.total

        return ToolResult(
            success=True,
            message=(
                f"Recruited {actual_recruit} soldiers in '{city_id}' "
                f"(max {max_recruit})"
            ),
            data={
                "recruited": actual_recruit,
                "gold_spent": gold_spent,
                "city_garrison_size": garrison_size,
            },
            state_changes={
                "city_id": city_id,
                "recruited": actual_recruit,
                "gold_spent": gold_spent,
                "general_id": general_id,
            },
        )


# =====================================================================
# 2. collect_tax
# =====================================================================


class CollectTaxTool(ToolBase):
    """View income breakdown for a city or all cities.

    This is mainly for viewing -- income is auto-settled each turn.
    Validates city ownership.
    """

    name: str = "collect_tax"
    description: str = (
        "View income breakdown for a specific city or all faction cities. "
        "Income is automatically collected each turn; this tool is for "
        "informational purposes."
    )
    parameters: Dict = {
        "type": "object",
        "properties": {
            "faction_id": {
                "type": "string",
                "description": "ID of the faction viewing income.",
            },
            "city_id": {
                "type": "string",
                "description": "Optional city ID. If not provided, all cities are shown.",
            },
        },
        "required": ["faction_id"],
    }

    # ---------- validation ----------

    def validate_params(self, params: Dict, game_state: GameState) -> ToolResult:
        faction_id = params.get("faction_id", "")
        faction = game_state.get_faction(faction_id)
        if faction is None:
            return ToolResult(
                success=False, message=f"Faction '{faction_id}' not found"
            )

        city_id = params.get("city_id")
        if city_id is not None:
            result = validate_city_ownership(city_id, faction_id, game_state)
            if not result.valid:
                return ToolResult(success=False, message=result.reason)

        return ToolResult(success=True, message="Validation passed")

    # ---------- execution ----------

    def execute(self, params: Dict, game_state: GameState, **kwargs) -> ToolResult:
        faction_id = params["faction_id"]
        city_id = params.get("city_id")

        if city_id:
            cities = [game_state.get_city(city_id)]
        else:
            cities = game_state.get_faction_cities(faction_id)

        cities_data: List[Dict] = []
        for city in cities:
            if city is None:
                continue
            gold_income, grain_income = calculate_city_income(city, game_state)
            cities_data.append(
                {
                    "city_id": city.id,
                    "city_name": city.name,
                    "gold_income": gold_income,
                    "grain_income": grain_income,
                    "prosperity": city.prosperity,
                    "breakdown": {
                        "prosperity_level": city.prosperity,
                        "market_level": city.buildings.get("market").level
                        if city.buildings.get("market")
                        else 1,
                        "farm_level": city.buildings.get("farm").level
                        if city.buildings.get("farm")
                        else 1,
                    },
                }
            )

        return ToolResult(
            success=True,
            message=f"Income breakdown for {len(cities_data)} cities",
            data={"cities": cities_data},
            state_changes={},
        )


# =====================================================================
# 3. develop_city
# =====================================================================


class DevelopCityTool(ToolBase):
    """Start a building project in a city.

    Validates city ownership, general availability, no duplicate project,
    investment range, building not at max level, and gold.
    """

    name: str = "develop_city"
    description: str = (
        "Start a building project in a city.  The general must be available "
        "with AP, the city must not have an active project of the same type, "
        "and the faction must have enough gold."
    )
    parameters: Dict = {
        "type": "object",
        "properties": {
            "city_id": {
                "type": "string",
                "description": "ID of the city to develop.",
            },
            "project": {
                "type": "string",
                "enum": ["wall", "farm", "market", "barracks", "academy"],
                "description": "Building project type.",
            },
            "investment": {
                "type": "integer",
                "description": "Gold to invest in the project.",
            },
            "general_id": {
                "type": "string",
                "description": "ID of the general overseeing the project.",
            },
        },
        "required": ["city_id", "project", "investment", "general_id"],
    }

    # ---------- validation ----------

    def validate_params(self, params: Dict, game_state: GameState) -> ToolResult:
        city_id = params.get("city_id", "")
        project = params.get("project", "")
        investment = params.get("investment", 0)
        general_id = params.get("general_id", "")
        city = game_state.get_city(city_id)
        if city is None:
            return ToolResult(success=False, message=f"City '{city_id}' not found")

        # Composite develop validation
        result = validate_develop(
            city_id, project, investment, general_id, city.owner, game_state
        )
        if not result.valid:
            return ToolResult(success=False, message=result.reason)

        return ToolResult(success=True, message="Validation passed")

    # ---------- execution ----------

    def execute(self, params: Dict, game_state: GameState, **kwargs) -> ToolResult:
        city_id = params["city_id"]
        project = params["project"]
        investment = params["investment"]
        general_id = params["general_id"]

        city = game_state.get_city(city_id)
        assert city is not None

        faction = game_state.get_faction(city.owner)

        # Determine current and target levels
        existing = city.buildings.get(project)
        current_level = existing.level if existing else 0
        target_level = current_level + 1

        # Deduct gold
        if faction:
            faction.gold -= investment

        # Deduct general AP
        if faction:
            current_ap = faction.action_points.get(general_id, 0)
            faction.action_points[general_id] = max(0, current_ap - 1)

        # Create building project
        building_project = BuildingProject(
            building_type=BuildingType(project),
            target_level=target_level,
            turns_remaining=2,
            investment=investment,
        )
        city.active_projects.append(building_project)

        return ToolResult(
            success=True,
            message=(
                f"Started '{project}' project in '{city_id}' "
                f"(level {current_level} -> {target_level})"
            ),
            data={
                "project_started": True,
                "investment": investment,
                "turns_remaining": 2,
                "current_level": current_level,
                "target_level": target_level,
            },
            state_changes={
                "city_id": city_id,
                "project": project,
                "investment": investment,
                "general_id": general_id,
            },
        )


# =====================================================================
# 4. assign_general
# =====================================================================


class AssignGeneralTool(ToolBase):
    """Assign a general to garrison, lead_army, embassy, or scout duty.

    Validates that the general is available (not captured, not assigned
    elsewhere) and that the target is appropriate.
    """

    name: str = "assign_general"
    description: str = (
        "Assign a general to garrison duty, lead an army, embassy work, "
        "or scout duty.  The general must be available (not captured, "
        "not assigned elsewhere)."
    )
    parameters: Dict = {
        "type": "object",
        "properties": {
            "general_id": {
                "type": "string",
                "description": "ID of the general to assign.",
            },
            "assignment": {
                "type": "string",
                "enum": ["garrison", "lead_army", "embassy", "scout"],
                "description": "Type of assignment.",
            },
            "target": {
                "type": "string",
                "description": "City ID or army ID for the assignment.",
            },
        },
        "required": ["general_id", "assignment", "target"],
    }

    # ---------- validation ----------

    def validate_params(self, params: Dict, game_state: GameState) -> ToolResult:
        general_id = params.get("general_id", "")
        assignment = params.get("assignment", "")
        target = params.get("target", "")

        # General must exist
        general = game_state.get_general(general_id)
        if general is None:
            return ToolResult(
                success=False, message=f"General '{general_id}' not found"
            )

        # General must be available
        result = validate_general_available(general_id, game_state)
        if not result.valid:
            return ToolResult(success=False, message=result.reason)

        # Validate assignment type
        valid_assignments = {"garrison", "lead_army", "embassy", "scout"}
        if assignment not in valid_assignments:
            return ToolResult(
                success=False,
                message=(
                    f"Invalid assignment '{assignment}'. "
                    f"Must be one of {valid_assignments}"
                ),
            )

        # Target validation depends on assignment type
        if assignment == "garrison":
            city = game_state.get_city(target)
            if city is None:
                return ToolResult(
                    success=False,
                    message=f"Garrison target city '{target}' not found",
                )

        elif assignment == "lead_army":
            army = game_state.get_army(target)
            if army is None:
                return ToolResult(
                    success=False,
                    message=f"Army '{target}' not found",
                )
            # Army should belong to same faction
            if army.faction != general.faction:
                return ToolResult(
                    success=False,
                    message=(
                        f"Army '{target}' belongs to '{army.faction}', "
                        f"not '{general.faction}'"
                    ),
                )

        elif assignment in ("embassy", "scout"):
            city = game_state.get_city(target)
            if city is None:
                return ToolResult(
                    success=False,
                    message=f"Target city '{target}' not found",
                )

        return ToolResult(success=True, message="Validation passed")

    # ---------- execution ----------

    def execute(self, params: Dict, game_state: GameState, **kwargs) -> ToolResult:
        general_id = params["general_id"]
        assignment = params["assignment"]
        target = params["target"]

        general = game_state.get_general(general_id)
        assert general is not None

        faction = game_state.get_faction(general.faction)
        ap_cost = 0 if assignment == "garrison" else 1

        # Update general location
        new_location = target
        new_army = None

        if assignment == "garrison":
            general.location = target
            general.assigned_army = None

        elif assignment == "lead_army":
            army = game_state.get_army(target)
            assert army is not None
            general.location = army.position
            general.assigned_army = target
            if general_id not in army.generals:
                army.generals.append(general_id)
            new_location = army.position
            new_army = target

        elif assignment in ("embassy", "scout"):
            general.location = target
            general.assigned_army = None

        # Deduct AP
        if faction and ap_cost > 0:
            current_ap = faction.action_points.get(general_id, 0)
            faction.action_points[general_id] = max(0, current_ap - ap_cost)

        return ToolResult(
            success=True,
            message=(
                f"General '{general_id}' assigned to '{assignment}' "
                f"at '{new_location}'"
            ),
            data={
                "general_id": general_id,
                "new_assignment": assignment,
                "new_location": new_location,
                "assigned_army": new_army,
            },
            state_changes={
                "general_id": general_id,
                "assignment": assignment,
                "location": new_location,
            },
        )
