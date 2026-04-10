"""Tests for sanguo_game.tools.domestic -- four domestic tools."""

from __future__ import annotations

import pytest

from sanguo_game.config import (
    BUILDING_PROJECTS,
    PROSPERITY_INCOME,
    RECRUIT_GOLD_PER_SOLDIER,
)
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
    GeneralType,
    TerrainType,
    TroopComposition,
    TurnPhase,
)
from sanguo_game.tools.base import ToolResult
from sanguo_game.tools.domestic import (
    AssignGeneralTool,
    CollectTaxTool,
    DevelopCityTool,
    RecruitTroopsTool,
)


# ---------------------------------------------------------------------------
# Helpers / Fixtures
# ---------------------------------------------------------------------------


def _make_troops(
    recruit: int = 0,
    regular: int = 0,
    veteran: int = 0,
    elite: int = 0,
) -> TroopComposition:
    return TroopComposition(
        recruit=recruit, regular=regular, veteran=veteran, elite=elite,
    )


def _make_general(
    general_id: str = "gen_1",
    faction: str = "faction_1",
    gtype: GeneralType = GeneralType.MARTIAL,
    martial: int = 70,
    intellect: int = 50,
    charisma: int = 60,
    location: str = "city_a",
    assigned_army: str | None = None,
    is_captured: bool = False,
) -> General:
    return General(
        id=general_id,
        name=f"General {general_id}",
        faction=faction,
        type=gtype,
        martial=martial,
        intellect=intellect,
        politics=50,
        charisma=charisma,
        command=50,
        loyalty=80,
        location=location,
        assigned_army=assigned_army,
        is_captured=is_captured,
    )


def _make_army(
    army_id: str = "army_1",
    faction: str = "faction_1",
    troops: TroopComposition | None = None,
    generals: list[str] | None = None,
    position: str = "city_a",
    morale: float = 1.0,
    status: ArmyStatus = ArmyStatus.GARRISON,
    grain: int = 10000,
) -> Army:
    return Army(
        id=army_id,
        faction=faction,
        troops=troops or _make_troops(regular=5000),
        generals=generals or [],
        position=position,
        morale=morale,
        status=status,
        grain=grain,
    )


def _make_city(
    city_id: str = "city_a",
    name: str = "Test City A",
    owner: str | None = "faction_1",
    terrain: TerrainType = TerrainType.PLAIN,
    prosperity: int = 5,
    wall_level: int = 0,
    state: str = "test_state",
) -> City:
    buildings: dict = {}
    if wall_level > 0:
        buildings["wall"] = Building(
            building_type=BuildingType.WALL, level=wall_level,
        )
    return City(
        id=city_id,
        name=name,
        state=state,
        terrain=terrain,
        defense=3,
        prosperity=prosperity,
        owner=owner,
        buildings=buildings,
    )


def _make_faction(
    faction_id: str = "faction_1",
    name: str = "Test Faction 1",
    capital: str | None = "city_a",
    lord_ap: int = 4,
    gold: int = 50000,
) -> FactionState:
    faction = FactionState(
        id=faction_id,
        name=name,
        lord=f"Lord {faction_id}",
        capital=capital,
        reputation=50.0,
        gold=gold,
    )
    faction.action_points["lord"] = lord_ap
    return faction


def _make_game_state(
    armies: list[Army] | None = None,
    generals: list[General] | None = None,
    cities: list[City] | None = None,
    factions: list[FactionState] | None = None,
) -> GameState:
    """Build a GameState for tool tests."""
    if armies is None:
        armies = []
    if cities is None:
        cities = [_make_city()]
    if factions is None:
        factions = [_make_faction()]

    gs = GameState(
        turn=1,
        phase=TurnPhase.FIRST_HALF_ACTION,
    )
    for army in armies:
        gs.armies[army.id] = army
    for gen in (generals or []):
        gs.generals[gen.id] = gen
    for city in cities:
        gs.cities[city.id] = city
    for fac in factions:
        gs.factions[fac.id] = fac

    return gs


# ===========================================================================
# Test: RecruitTroopsTool
# ===========================================================================


class TestRecruitTroopsTool:
    """Tests for the recruit_troops tool."""

    def _make_recruit_setup(
        self,
        amount: int = 500,
        gold: int = 50000,
        prosperity: int = 5,
        charisma: int = 60,
        general_ap: int = 1,
    ) -> tuple[GameState, dict]:
        gen = _make_general("gen_1", location="city_a", charisma=charisma)
        faction = _make_faction(gold=gold)
        faction.action_points["gen_1"] = general_ap
        city = _make_city("city_a", prosperity=prosperity)

        gs = _make_game_state(
            armies=[],
            generals=[gen],
            cities=[city],
            factions=[faction],
        )

        params = {
            "city_id": "city_a",
            "general_id": "gen_1",
            "amount": amount,
        }
        return gs, params

    def test_successful_recruit(self) -> None:
        """Recruit soldiers successfully in a city."""
        gs, params = self._make_recruit_setup(amount=500, gold=50000)

        tool = RecruitTroopsTool()
        result = tool(params, gs)

        assert result.success is True
        assert result.data["recruited"] > 0
        assert result.data["gold_spent"] > 0
        assert "city_garrison_size" in result.data

    def test_recruit_creates_garrison(self) -> None:
        """Recruiting in a city without a garrison should create one."""
        gs, params = self._make_recruit_setup(amount=500)

        tool = RecruitTroopsTool()
        result = tool(params, gs)

        assert result.success is True
        garrison = gs.get_city_garrison("city_a")
        assert garrison is not None
        assert garrison.troops.recruit > 0

    def test_recruit_adds_to_existing_garrison(self) -> None:
        """Recruiting should add to an existing garrison army."""
        garrison = _make_army(
            f"garrison_city_a",
            faction="faction_1",
            troops=_make_troops(regular=3000),
            position="city_a",
            status=ArmyStatus.GARRISON,
        )
        gs, params = self._make_recruit_setup(amount=500)
        gs.armies[garrison.id] = garrison

        initial_recruits = garrison.troops.recruit
        tool = RecruitTroopsTool()
        result = tool(params, gs)

        assert result.success is True
        assert garrison.troops.recruit > initial_recruits

    def test_recruit_deducts_gold(self) -> None:
        """Recruiting should deduct gold from the faction."""
        gs, params = self._make_recruit_setup(amount=500, gold=50000)
        initial_gold = gs.factions["faction_1"].gold

        tool = RecruitTroopsTool()
        result = tool(params, gs)

        assert result.success is True
        gold_spent = result.data["gold_spent"]
        assert gs.factions["faction_1"].gold == initial_gold - gold_spent

    def test_recruit_deducts_general_ap(self) -> None:
        """Recruiting should deduct 1 general AP."""
        gs, params = self._make_recruit_setup(general_ap=2)

        tool = RecruitTroopsTool()
        result = tool(params, gs)

        assert result.success is True
        assert gs.factions["faction_1"].action_points["gen_1"] == 1

    def test_recruit_not_enough_gold(self) -> None:
        """Should fail if not enough gold."""
        gs, params = self._make_recruit_setup(amount=500, gold=10)

        tool = RecruitTroopsTool()
        result = tool(params, gs)

        assert result.success is False
        assert "gold" in result.message.lower()

    def test_recruit_no_general_ap(self) -> None:
        """Should fail if general has no AP."""
        gs, params = self._make_recruit_setup(general_ap=0)

        tool = RecruitTroopsTool()
        result = tool(params, gs)

        assert result.success is False
        assert "ap" in result.message.lower()

    def test_recruit_nonexistent_city(self) -> None:
        """Should fail if city does not exist."""
        gen = _make_general("gen_1")
        faction = _make_faction()
        gs = _make_game_state(generals=[gen], factions=[faction])

        tool = RecruitTroopsTool()
        result = tool(
            {"city_id": "nonexistent", "general_id": "gen_1", "amount": 500},
            gs,
        )
        assert result.success is False

    def test_recruit_general_not_in_city(self) -> None:
        """Should fail if general is not in the target city."""
        gen = _make_general("gen_1", location="city_b")
        faction = _make_faction()
        faction.action_points["gen_1"] = 1
        city = _make_city("city_a")
        gs = _make_game_state(
            generals=[gen], cities=[city, _make_city("city_b")], factions=[faction],
        )

        tool = RecruitTroopsTool()
        result = tool(
            {"city_id": "city_a", "general_id": "gen_1", "amount": 500},
            gs,
        )
        assert result.success is False

    def test_recruit_capped_at_max(self) -> None:
        """Recruitment should be capped at prosperity-based maximum."""
        # Provide enough gold for the validation pass (amount * cost_per_soldier)
        gs, params = self._make_recruit_setup(
            amount=999999, prosperity=5, charisma=60, gold=99999900,
        )

        tool = RecruitTroopsTool()
        result = tool(params, gs)

        assert result.success is True
        # With prosperity 5 (recruit_mult=1.0) and charisma 60:
        # max_recruit = 1000 * 1.0 * (60/100) = 600
        assert result.data["recruited"] <= 600

    def test_recruit_negative_amount_fails(self) -> None:
        """Negative amount should fail validation."""
        gs, params = self._make_recruit_setup(amount=-100)

        tool = RecruitTroopsTool()
        result = tool(params, gs)

        assert result.success is False
        assert "positive" in result.message.lower()


# ===========================================================================
# Test: CollectTaxTool
# ===========================================================================


class TestCollectTaxTool:
    """Tests for the collect_tax tool."""

    def _make_tax_setup(
        self,
        num_cities: int = 1,
    ) -> tuple[GameState, dict]:
        cities = [_make_city("city_a", prosperity=5)]
        if num_cities > 1:
            for i in range(1, num_cities):
                cities.append(
                    _make_city(
                        f"city_{chr(ord('a') + i)}",
                        name=f"Test City {chr(ord('A') + i)}",
                        prosperity=5 + i,
                        state="test_state",
                    )
                )

        faction = _make_faction()
        gs = _make_game_state(cities=cities, factions=[faction])

        params = {"faction_id": "faction_1"}
        return gs, params

    def test_collect_tax_single_city(self) -> None:
        """View income for a single city."""
        gs, params = self._make_tax_setup()
        params["city_id"] = "city_a"

        tool = CollectTaxTool()
        result = tool(params, gs)

        assert result.success is True
        assert len(result.data["cities"]) == 1
        assert result.data["cities"][0]["city_id"] == "city_a"
        assert "gold_income" in result.data["cities"][0]
        assert "grain_income" in result.data["cities"][0]

    def test_collect_tax_all_cities(self) -> None:
        """View income for all faction cities."""
        gs, params = self._make_tax_setup(num_cities=3)

        tool = CollectTaxTool()
        result = tool(params, gs)

        assert result.success is True
        assert len(result.data["cities"]) == 3

    def test_collect_tax_includes_breakdown(self) -> None:
        """Income breakdown should include building levels."""
        city = _make_city("city_a", prosperity=5)
        city.buildings["market"] = Building(building_type=BuildingType.MARKET, level=3)
        city.buildings["farm"] = Building(building_type=BuildingType.FARM, level=2)

        faction = _make_faction()
        gs = _make_game_state(cities=[city], factions=[faction])

        tool = CollectTaxTool()
        result = tool({"faction_id": "faction_1", "city_id": "city_a"}, gs)

        assert result.success is True
        breakdown = result.data["cities"][0]["breakdown"]
        assert breakdown["market_level"] == 3
        assert breakdown["farm_level"] == 2

    def test_collect_tax_nonexistent_faction(self) -> None:
        """Should fail for nonexistent faction."""
        gs = _make_game_state()

        tool = CollectTaxTool()
        result = tool({"faction_id": "nonexistent"}, gs)

        assert result.success is False

    def test_collect_tax_unowned_city(self) -> None:
        """Should fail if city is not owned by faction."""
        city = _make_city("city_a", owner="faction_2")
        faction = _make_faction()
        gs = _make_game_state(cities=[city], factions=[faction, _make_faction("faction_2")])

        tool = CollectTaxTool()
        result = tool(
            {"faction_id": "faction_1", "city_id": "city_a"},
            gs,
        )

        assert result.success is False

    def test_collect_tax_no_state_changes(self) -> None:
        """Collecting tax should not change game state."""
        gs, params = self._make_tax_setup()

        tool = CollectTaxTool()
        result = tool(params, gs)

        assert result.success is True
        assert result.state_changes == {}


# ===========================================================================
# Test: DevelopCityTool
# ===========================================================================


class TestDevelopCityTool:
    """Tests for the develop_city tool."""

    def _make_develop_setup(
        self,
        project: str = "wall",
        investment: int = 10000,
        wall_level: int = 0,
        gold: int = 50000,
        general_ap: int = 1,
    ) -> tuple[GameState, dict]:
        gen = _make_general("gen_1", location="city_a")
        faction = _make_faction(gold=gold)
        faction.action_points["gen_1"] = general_ap
        city = _make_city("city_a", wall_level=wall_level)

        gs = _make_game_state(
            generals=[gen],
            cities=[city],
            factions=[faction],
        )

        params = {
            "city_id": "city_a",
            "project": project,
            "investment": investment,
            "general_id": "gen_1",
        }
        return gs, params

    def test_successful_develop(self) -> None:
        """Start a building project successfully."""
        gs, params = self._make_develop_setup()

        tool = DevelopCityTool()
        result = tool(params, gs)

        assert result.success is True
        assert result.data["project_started"] is True
        assert result.data["turns_remaining"] == 2
        assert result.data["current_level"] == 0
        assert result.data["target_level"] == 1

    def test_develop_creates_building_project(self) -> None:
        """A BuildingProject should be added to city's active_projects."""
        gs, params = self._make_develop_setup()

        tool = DevelopCityTool()
        result = tool(params, gs)

        assert result.success is True
        city = gs.get_city("city_a")
        assert len(city.active_projects) == 1
        assert city.active_projects[0].building_type == BuildingType.WALL
        assert city.active_projects[0].target_level == 1

    def test_develop_deducts_gold(self) -> None:
        """Developing should deduct gold from the faction."""
        gs, params = self._make_develop_setup(gold=50000)
        initial_gold = gs.factions["faction_1"].gold

        tool = DevelopCityTool()
        result = tool(params, gs)

        assert result.success is True
        assert gs.factions["faction_1"].gold == initial_gold - 10000

    def test_develop_deducts_general_ap(self) -> None:
        """Developing should deduct 1 general AP."""
        gs, params = self._make_develop_setup(general_ap=2)

        tool = DevelopCityTool()
        result = tool(params, gs)

        assert result.success is True
        assert gs.factions["faction_1"].action_points["gen_1"] == 1

    def test_develop_duplicate_project_fails(self) -> None:
        """Should fail if an active project of the same type exists."""
        gs, params = self._make_develop_setup()
        city = gs.get_city("city_a")
        city.active_projects.append(
            BuildingProject(
                building_type=BuildingType.WALL,
                target_level=1,
                turns_remaining=2,
                investment=5000,
            )
        )

        tool = DevelopCityTool()
        result = tool(params, gs)

        assert result.success is False
        assert "active" in result.message.lower() or "project" in result.message.lower()

    def test_develop_not_enough_gold(self) -> None:
        """Should fail if not enough gold."""
        gs, params = self._make_develop_setup(gold=100)

        tool = DevelopCityTool()
        result = tool(params, gs)

        assert result.success is False
        assert "gold" in result.message.lower()

    def test_develop_no_general_ap(self) -> None:
        """Should fail if general has no AP."""
        gs, params = self._make_develop_setup(general_ap=0)

        tool = DevelopCityTool()
        result = tool(params, gs)

        assert result.success is False

    def test_develop_max_level_building(self) -> None:
        """Should fail if building is at max level."""
        gs, params = self._make_develop_setup(wall_level=5)

        tool = DevelopCityTool()
        result = tool(params, gs)

        assert result.success is False
        assert "max" in result.message.lower()

    def test_develop_invalid_project_type(self) -> None:
        """Should fail for invalid building type."""
        gs, params = self._make_develop_setup(project="invalid_type")

        tool = DevelopCityTool()
        result = tool(params, gs)

        assert result.success is False

    def test_develop_investment_out_of_range(self) -> None:
        """Should fail if investment is outside cost range."""
        gs, params = self._make_develop_setup(investment=100)

        tool = DevelopCityTool()
        result = tool(params, gs)

        assert result.success is False
        assert "range" in result.message.lower() or "cost" in result.message.lower()

    def test_develop_general_not_in_city(self) -> None:
        """Should fail if general is not in the city."""
        gen = _make_general("gen_1", location="city_b")
        faction = _make_faction()
        faction.action_points["gen_1"] = 1
        city_a = _make_city("city_a")
        city_b = _make_city("city_b")
        gs = _make_game_state(
            generals=[gen],
            cities=[city_a, city_b],
            factions=[faction],
        )

        params = {
            "city_id": "city_a",
            "project": "wall",
            "investment": 10000,
            "general_id": "gen_1",
        }

        tool = DevelopCityTool()
        result = tool(params, gs)

        assert result.success is False

    def test_develop_upgrade_existing_building(self) -> None:
        """Upgrading an existing building should increment level."""
        gs, params = self._make_develop_setup(wall_level=2)

        tool = DevelopCityTool()
        result = tool(params, gs)

        assert result.success is True
        assert result.data["current_level"] == 2
        assert result.data["target_level"] == 3


# ===========================================================================
# Test: AssignGeneralTool
# ===========================================================================


class TestAssignGeneralTool:
    """Tests for the assign_general tool."""

    def _make_assign_setup(
        self,
        assignment: str = "garrison",
        target: str = "city_a",
    ) -> tuple[GameState, dict]:
        gen = _make_general("gen_1", location="city_a")
        faction = _make_faction()
        faction.action_points["gen_1"] = 1
        city = _make_city("city_a")

        gs = _make_game_state(
            generals=[gen],
            cities=[city],
            factions=[faction],
        )

        params = {
            "general_id": "gen_1",
            "assignment": assignment,
            "target": target,
        }
        return gs, params

    def test_assign_garrison(self) -> None:
        """Assign general to garrison duty."""
        gs, params = self._make_assign_setup(assignment="garrison")

        tool = AssignGeneralTool()
        result = tool(params, gs)

        assert result.success is True
        assert result.data["new_assignment"] == "garrison"
        assert result.data["new_location"] == "city_a"

    def test_assign_garrison_no_ap_cost(self) -> None:
        """Garrison assignment should not cost AP."""
        gs, params = self._make_assign_setup(assignment="garrison")
        gs.factions["faction_1"].action_points["gen_1"] = 0

        tool = AssignGeneralTool()
        result = tool(params, gs)

        assert result.success is True

    def test_assign_lead_army(self) -> None:
        """Assign general to lead an army."""
        army = _make_army(
            "army_1",
            faction="faction_1",
            position="city_a",
            status=ArmyStatus.FIELD,
        )
        gs, params = self._make_assign_setup(
            assignment="lead_army", target="army_1"
        )
        gs.armies[army.id] = army

        tool = AssignGeneralTool()
        result = tool(params, gs)

        assert result.success is True
        assert result.data["new_assignment"] == "lead_army"
        assert result.data["assigned_army"] == "army_1"
        assert "gen_1" in army.generals

    def test_assign_lead_army_updates_location(self) -> None:
        """Leading an army should move general to army's position."""
        army = _make_army(
            "army_1",
            faction="faction_1",
            position="city_a",
        )
        gs, params = self._make_assign_setup(
            assignment="lead_army", target="army_1"
        )
        gs.armies[army.id] = army

        tool = AssignGeneralTool()
        result = tool(params, gs)

        assert result.success is True
        gen = gs.get_general("gen_1")
        assert gen.location == "city_a"
        assert gen.assigned_army == "army_1"

    def test_assign_lead_army_deducts_ap(self) -> None:
        """Leading an army should cost 1 AP."""
        army = _make_army(
            "army_1",
            faction="faction_1",
            position="city_a",
        )
        gs, params = self._make_assign_setup(
            assignment="lead_army", target="army_1"
        )
        gs.armies[army.id] = army
        gs.factions["faction_1"].action_points["gen_1"] = 1

        tool = AssignGeneralTool()
        result = tool(params, gs)

        assert result.success is True
        assert gs.factions["faction_1"].action_points["gen_1"] == 0

    def test_assign_embassy(self) -> None:
        """Assign general to embassy duty."""
        gs, params = self._make_assign_setup(assignment="embassy")

        tool = AssignGeneralTool()
        result = tool(params, gs)

        assert result.success is True
        assert result.data["new_assignment"] == "embassy"

    def test_assign_scout(self) -> None:
        """Assign general to scout duty."""
        gs, params = self._make_assign_setup(assignment="scout")

        tool = AssignGeneralTool()
        result = tool(params, gs)

        assert result.success is True
        assert result.data["new_assignment"] == "scout"

    def test_assign_captured_general_fails(self) -> None:
        """Cannot assign a captured general."""
        gen = _make_general("gen_1", is_captured=True)
        faction = _make_faction()
        city = _make_city("city_a")
        gs = _make_game_state(generals=[gen], cities=[city], factions=[faction])

        tool = AssignGeneralTool()
        result = tool(
            {
                "general_id": "gen_1",
                "assignment": "garrison",
                "target": "city_a",
            },
            gs,
        )
        assert result.success is False
        assert "captured" in result.message.lower()

    def test_assign_already_assigned_general_fails(self) -> None:
        """Cannot assign a general already assigned to an army."""
        gen = _make_general("gen_1", assigned_army="army_existing")
        faction = _make_faction()
        city = _make_city("city_a")
        gs = _make_game_state(generals=[gen], cities=[city], factions=[faction])

        tool = AssignGeneralTool()
        result = tool(
            {
                "general_id": "gen_1",
                "assignment": "garrison",
                "target": "city_a",
            },
            gs,
        )
        assert result.success is False
        assert "assigned" in result.message.lower()

    def test_assign_invalid_assignment_fails(self) -> None:
        """Invalid assignment type should fail."""
        gs, params = self._make_assign_setup(assignment="invalid_type")

        tool = AssignGeneralTool()
        result = tool(params, gs)

        assert result.success is False

    def test_assign_nonexistent_general(self) -> None:
        """Nonexistent general should fail."""
        gs = _make_game_state()

        tool = AssignGeneralTool()
        result = tool(
            {
                "general_id": "nonexistent",
                "assignment": "garrison",
                "target": "city_a",
            },
            gs,
        )
        assert result.success is False

    def test_assign_lead_army_wrong_faction_fails(self) -> None:
        """Cannot assign general to lead army of a different faction."""
        army = _make_army(
            "army_1",
            faction="faction_2",
            position="city_a",
        )
        gen = _make_general("gen_1", faction="faction_1")
        faction1 = _make_faction("faction_1")
        faction2 = _make_faction("faction_2")
        city = _make_city("city_a")
        gs = _make_game_state(
            armies=[army],
            generals=[gen],
            cities=[city],
            factions=[faction1, faction2],
        )

        tool = AssignGeneralTool()
        result = tool(
            {
                "general_id": "gen_1",
                "assignment": "lead_army",
                "target": "army_1",
            },
            gs,
        )
        assert result.success is False

    def test_assign_lead_nonexistent_army_fails(self) -> None:
        """Cannot assign general to lead a nonexistent army."""
        gs, params = self._make_assign_setup(
            assignment="lead_army", target="nonexistent_army"
        )

        tool = AssignGeneralTool()
        result = tool(params, gs)

        assert result.success is False

    def test_assign_embassy_nonexistent_city_fails(self) -> None:
        """Embassy assignment to nonexistent city should fail."""
        gs, params = self._make_assign_setup(
            assignment="embassy", target="nonexistent"
        )

        tool = AssignGeneralTool()
        result = tool(params, gs)

        assert result.success is False


# ===========================================================================
# Test: ToolBase integration (get_schema)
# ===========================================================================


class TestDomesticToolSchemas:
    """Tests that domestic tools return valid schemas."""

    def test_get_schema_recruit_troops(self) -> None:
        tool = RecruitTroopsTool()
        schema = tool.get_schema()
        assert schema["function"]["name"] == "recruit_troops"
        assert "city_id" in schema["function"]["parameters"]["properties"]

    def test_get_schema_collect_tax(self) -> None:
        tool = CollectTaxTool()
        schema = tool.get_schema()
        assert schema["function"]["name"] == "collect_tax"

    def test_get_schema_develop_city(self) -> None:
        tool = DevelopCityTool()
        schema = tool.get_schema()
        assert schema["function"]["name"] == "develop_city"
        assert "project" in schema["function"]["parameters"]["properties"]

    def test_get_schema_assign_general(self) -> None:
        tool = AssignGeneralTool()
        schema = tool.get_schema()
        assert schema["function"]["name"] == "assign_general"
        assert "assignment" in schema["function"]["parameters"]["properties"]
