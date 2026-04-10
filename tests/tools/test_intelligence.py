"""Tests for sanguo_game.tools.intelligence -- two intelligence tools."""

from __future__ import annotations

import random

import pytest

from sanguo_game.engine.game_state import (
    Army,
    ArmyStatus,
    Building,
    BuildingProject,
    BuildingType,
    City,
    DiplomacyRelation,
    DiplomacyState,
    FactionState,
    GameState,
    General,
    GeneralType,
    TerrainType,
    TroopComposition,
    TurnPhase,
)
from sanguo_game.tools.base import ToolResult
from sanguo_game.tools.intelligence import (
    ScoutTool,
    ViewSituationTool,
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
    diplomacy: list[DiplomacyState] | None = None,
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
    for diplo in (diplomacy or []):
        key = GameState._diplomacy_key(diplo.faction_a, diplo.faction_b)
        gs.diplomacy[key] = diplo

    return gs


# ===========================================================================
# Test: ScoutTool
# ===========================================================================


class TestScoutTool:
    """Tests for the scout tool."""

    def _make_scout_setup(
        self,
        target_owner: str = "faction_2",
        has_enemy_armies: bool = True,
    ) -> tuple[GameState, dict]:
        gen = _make_general("gen_1", location="city_a")
        faction1 = _make_faction("faction_1")
        faction2 = _make_faction("faction_2")
        city_a = _make_city("city_a", owner="faction_1")
        city_b = _make_city(
            "city_b",
            name="Target City",
            owner=target_owner,
            prosperity=7,
        )

        armies = []
        if has_enemy_armies:
            armies.append(
                _make_army(
                    "army_def",
                    faction="faction_2",
                    troops=_make_troops(regular=8000),
                    position="city_b",
                    status=ArmyStatus.GARRISON,
                )
            )

        gs = _make_game_state(
            armies=armies,
            generals=[gen],
            cities=[city_a, city_b],
            factions=[faction1, faction2],
        )

        return gs, {
            "faction_id": "faction_1",
            "target": "city_b",
            "scout_depth": "light",
        }

    def test_light_scout_success(self) -> None:
        """Light scout should return approximate info."""
        gs, params = self._make_scout_setup()
        params["scout_depth"] = "light"

        tool = ScoutTool()
        result = tool(params, gs)

        assert result.success is True
        assert result.data["owner"] == "faction_2"
        assert "approximate_troops_range" in result.data
        low, high = result.data["approximate_troops_range"]
        assert low <= high
        assert result.data["detected"] is False

    def test_deep_scout_success(self) -> None:
        """Deep scout should return exact info."""
        gs, params = self._make_scout_setup()
        params["scout_depth"] = "deep"
        random.seed(99)  # Seed to avoid detection for this test

        tool = ScoutTool()
        result = tool(params, gs)

        assert result.success is True
        assert "exact_troops" in result.data
        assert "all_generals_with_stats" in result.data
        assert "defense_level" in result.data
        assert "economic_status" in result.data

    def test_deep_scout_shows_economic_details(self) -> None:
        """Deep scout should show building and project details."""
        city_b = _make_city("city_b", owner="faction_2", prosperity=8)
        city_b.buildings["market"] = Building(building_type=BuildingType.MARKET, level=3)
        city_b.active_projects.append(
            BuildingProject(
                building_type=BuildingType.FARM,
                target_level=2,
                turns_remaining=1,
                investment=8000,
            )
        )

        faction1 = _make_faction("faction_1")
        faction2 = _make_faction("faction_2")
        gs = _make_game_state(
            cities=[_make_city("city_a"), city_b],
            factions=[faction1, faction2],
        )

        params = {
            "faction_id": "faction_1",
            "target": "city_b",
            "scout_depth": "deep",
        }
        random.seed(99)

        tool = ScoutTool()
        result = tool(params, gs)

        assert result.success is True
        eco = result.data["economic_status"]
        assert eco["prosperity"] == 8
        assert "market" in eco["buildings"]
        assert eco["buildings"]["market"]["level"] == 3
        assert len(result.data["active_projects"]) == 1

    def test_deep_scout_detection_risk(self) -> None:
        """Deep scout has 30% detection risk when enemy armies are present."""
        gs, params = self._make_scout_setup(has_enemy_armies=True)
        params["scout_depth"] = "deep"

        detected_count = 0
        for seed in range(100):
            random.seed(seed)
            gs2, params2 = self._make_scout_setup(has_enemy_armies=True)
            params2["scout_depth"] = "deep"

            tool = ScoutTool()
            result = tool(params2, gs2)

            if result.data["detected"]:
                detected_count += 1

        # With 100 seeds, expect roughly 30 detections (allow 15-50 range)
        assert 10 <= detected_count <= 55, (
            f"Expected ~30 detections, got {detected_count}"
        )

    def test_deep_scout_no_detection_without_armies(self) -> None:
        """Deep scout should not be detected when no enemy armies present."""
        gs, params = self._make_scout_setup(has_enemy_armies=False)
        params["scout_depth"] = "deep"

        tool = ScoutTool()
        result = tool(params, gs)

        assert result.success is True
        assert result.data["detected"] is False

    def test_light_scout_no_detection(self) -> None:
        """Light scout should never trigger detection."""
        gs, params = self._make_scout_setup(has_enemy_armies=True)
        params["scout_depth"] = "light"

        tool = ScoutTool()
        result = tool(params, gs)

        assert result.data["detected"] is False

    def test_scout_nonexistent_city(self) -> None:
        """Scouting nonexistent city should fail."""
        gs = _make_game_state()

        tool = ScoutTool()
        result = tool(
            {
                "faction_id": "faction_1",
                "target": "nonexistent",
                "scout_depth": "light",
            },
            gs,
        )
        assert result.success is False

    def test_scout_invalid_depth(self) -> None:
        """Invalid scout depth should fail."""
        gs = _make_game_state()

        tool = ScoutTool()
        result = tool(
            {
                "faction_id": "faction_1",
                "target": "city_a",
                "scout_depth": "invalid",
            },
            gs,
        )
        assert result.success is False

    def test_scout_nonexistent_faction(self) -> None:
        """Scouting with nonexistent faction should fail."""
        gs = _make_game_state()

        tool = ScoutTool()
        result = tool(
            {
                "faction_id": "nonexistent",
                "target": "city_a",
                "scout_depth": "light",
            },
            gs,
        )
        assert result.success is False

    def test_scout_shows_generals_at_target(self) -> None:
        """Scout should show generals located at the target city."""
        gen = _make_general("gen_target", faction="faction_2", location="city_b")
        gs, params = self._make_scout_setup()
        gs.generals[gen.id] = gen
        params["scout_depth"] = "light"

        tool = ScoutTool()
        result = tool(params, gs)

        assert result.success is True
        visible = result.data["visible_generals"]
        gen_ids = [g["id"] for g in visible]
        assert "gen_target" in gen_ids


# ===========================================================================
# Test: ViewSituationTool
# ===========================================================================


class TestViewSituationTool:
    """Tests for the view_situation tool."""

    def _make_situation_setup(self) -> GameState:
        """Build a multi-faction game state for situation tests."""
        city_a = _make_city("city_a", name="City A", owner="faction_1", state="ji_zhou")
        city_b = _make_city("city_b", name="City B", owner="faction_1", state="ji_zhou")
        city_c = _make_city("city_c", name="City C", owner="faction_2", state="yan_zhou")

        gen1 = _make_general("gen_1", faction="faction_1", location="city_a")
        gen2 = _make_general("gen_2", faction="faction_2", location="city_c")

        army1 = _make_army(
            "army_1",
            faction="faction_1",
            troops=_make_troops(regular=5000),
            position="city_a",
            status=ArmyStatus.GARRISON,
        )
        army2 = _make_army(
            "army_2",
            faction="faction_2",
            troops=_make_troops(regular=3000),
            position="city_c",
            status=ArmyStatus.GARRISON,
        )

        faction1 = _make_faction("faction_1", name="Wei")
        faction2 = _make_faction("faction_2", name="Shu")
        faction3 = _make_faction("faction_3", name="Wu")
        faction3.is_alive = False

        diplo = DiplomacyState(
            faction_a="faction_1",
            faction_b="faction_2",
            relation=DiplomacyRelation.AT_WAR,
        )

        return _make_game_state(
            armies=[army1, army2],
            generals=[gen1, gen2],
            cities=[city_a, city_b, city_c],
            factions=[faction1, faction2, faction3],
            diplomacy=[diplo],
        )

    def test_global_scope(self) -> None:
        """Global scope should show all alive factions."""
        gs = self._make_situation_setup()

        tool = ViewSituationTool()
        result = tool(
            {"faction_id": "faction_1", "scope": "global"},
            gs,
        )

        assert result.success is True
        intel = result.data["intelligence_data"]
        # faction_3 is dead and should be excluded
        assert "faction_1" in intel
        assert "faction_2" in intel
        assert "faction_3" not in intel
        assert intel["faction_1"]["city_count"] == 2
        assert intel["faction_2"]["city_count"] == 1

    def test_global_shows_diplomacy(self) -> None:
        """Global scope should include diplomacy relations."""
        gs = self._make_situation_setup()

        tool = ViewSituationTool()
        result = tool(
            {"faction_id": "faction_1", "scope": "global"},
            gs,
        )

        intel = result.data["intelligence_data"]
        assert "diplomacy" in intel["faction_1"]
        assert intel["faction_1"]["diplomacy"]["faction_2"] == "at_war"

    def test_global_shows_troops(self) -> None:
        """Global scope should show estimated troop counts."""
        gs = self._make_situation_setup()

        tool = ViewSituationTool()
        result = tool(
            {"faction_id": "faction_1", "scope": "global"},
            gs,
        )

        intel = result.data["intelligence_data"]
        assert intel["faction_1"]["estimated_troops"] == 5000
        assert intel["faction_2"]["estimated_troops"] == 3000

    def test_regional_scope(self) -> None:
        """Regional scope should show cities and armies in faction's states."""
        gs = self._make_situation_setup()

        tool = ViewSituationTool()
        result = tool(
            {"faction_id": "faction_1", "scope": "regional"},
            gs,
        )

        assert result.success is True
        intel = result.data["intelligence_data"]
        assert "ji_zhou" in intel["regions"]
        regional_city_ids = [c["city_id"] for c in intel["cities"]]
        assert "city_a" in regional_city_ids
        assert "city_b" in regional_city_ids
        # city_c is in yan_zhou, not ji_zhou
        assert "city_c" not in regional_city_ids

    def test_local_scope(self) -> None:
        """Local scope should show dynamics at faction's cities."""
        gs = self._make_situation_setup()

        tool = ViewSituationTool()
        result = tool(
            {"faction_id": "faction_1", "scope": "local"},
            gs,
        )

        assert result.success is True
        intel = result.data["intelligence_data"]
        local_city_ids = [c["city_id"] for c in intel["cities"]]
        assert "city_a" in local_city_ids
        assert "city_b" in local_city_ids

    def test_local_shows_armies_at_cities(self) -> None:
        """Local scope should show friendly and enemy armies at cities."""
        gs = self._make_situation_setup()
        # Add enemy army at city_a
        enemy_army = _make_army(
            "army_enemy",
            faction="faction_2",
            troops=_make_troops(regular=2000),
            position="city_a",
        )
        gs.armies[enemy_army.id] = enemy_army

        tool = ViewSituationTool()
        result = tool(
            {"faction_id": "faction_1", "scope": "local"},
            gs,
        )

        intel = result.data["intelligence_data"]
        city_a_data = None
        for c in intel["cities"]:
            if c["city_id"] == "city_a":
                city_a_data = c
                break

        assert city_a_data is not None
        assert city_a_data["enemy_armies_count"] == 1
        assert city_a_data["enemy_troops"] == 2000

    def test_invalid_scope_fails(self) -> None:
        """Invalid scope should fail validation."""
        gs = self._make_situation_setup()

        tool = ViewSituationTool()
        result = tool(
            {"faction_id": "faction_1", "scope": "invalid"},
            gs,
        )

        assert result.success is False

    def test_nonexistent_faction_fails(self) -> None:
        """Nonexistent faction should fail validation."""
        gs = self._make_situation_setup()

        tool = ViewSituationTool()
        result = tool(
            {"faction_id": "nonexistent", "scope": "global"},
            gs,
        )

        assert result.success is False

    def test_no_state_changes(self) -> None:
        """Viewing situation should not modify game state."""
        gs = self._make_situation_setup()

        tool = ViewSituationTool()
        result = tool(
            {"faction_id": "faction_1", "scope": "global"},
            gs,
        )

        assert result.success is True
        assert result.state_changes == {}


# ===========================================================================
# Test: ToolBase integration (get_schema)
# ===========================================================================


class TestIntelligenceToolSchemas:
    """Tests that intelligence tools return valid schemas."""

    def test_get_schema_scout(self) -> None:
        tool = ScoutTool()
        schema = tool.get_schema()
        assert schema["function"]["name"] == "scout"
        assert "target" in schema["function"]["parameters"]["properties"]
        assert "scout_depth" in schema["function"]["parameters"]["properties"]

    def test_get_schema_view_situation(self) -> None:
        tool = ViewSituationTool()
        schema = tool.get_schema()
        assert schema["function"]["name"] == "view_situation"
        assert "scope" in schema["function"]["parameters"]["properties"]
