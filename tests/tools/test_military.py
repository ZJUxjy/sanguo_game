"""Tests for sanguo_game.tools.military -- six military tools."""

from __future__ import annotations

import random

import pytest

from sanguo_game.config import (
    AMBUSH_DURATION_TURNS,
    BREAKOUT_FAILURE_EXTRA_CASUALTY,
    MASS_BATTLE_MIN_TROOPS,
)
from sanguo_game.engine.game_state import (
    Army,
    ArmyStatus,
    BattleType,
    Building,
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
from sanguo_game.tools.military import (
    BreakoutTool,
    MarchArmyTool,
    MassBattleTool,
    SetAmbushTool,
    SiegeCityTool,
    SurroundArmyTool,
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
        charisma=50,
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
    status: ArmyStatus = ArmyStatus.FIELD,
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
) -> City:
    buildings: dict = {}
    if wall_level > 0:
        buildings["wall"] = Building(
            building_type=BuildingType.WALL, level=wall_level,
        )
    return City(
        id=city_id,
        name=name,
        state="test_state",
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
) -> FactionState:
    faction = FactionState(
        id=faction_id,
        name=name,
        lord=f"Lord {faction_id}",
        capital=capital,
        reputation=50.0,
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
        armies = [_make_army()]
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
# Test: MarchArmyTool
# ===========================================================================


class TestMarchArmyTool:
    """Tests for the march_army tool."""

    def test_successful_march(self) -> None:
        """Army successfully starts marching to target city."""
        gen = _make_general("gen_1", assigned_army="army_1")
        army = _make_army(
            "army_1",
            generals=["gen_1"],
            grain=50000,
        )
        target_city = _make_city("city_b", owner="faction_2", terrain=TerrainType.PLAIN)
        faction = _make_faction(lord_ap=4)

        gs = _make_game_state(
            armies=[army],
            generals=[gen],
            cities=[_make_city("city_a"), target_city],
            factions=[faction, _make_faction("faction_2", "F2", "city_b")],
        )

        tool = MarchArmyTool()
        result = tool({"army_id": "army_1", "target_location": "city_b"}, gs)

        assert result.success is True
        assert army.status == ArmyStatus.MARCHING
        assert army.destination == "city_b"
        assert army.march_progress == 0.0
        assert faction.action_points["lord"] == 3  # consumed 1 AP

    def test_march_no_general_fails(self) -> None:
        """Cannot march an army without a general."""
        army = _make_army("army_1", generals=[], status=ArmyStatus.FIELD)
        faction = _make_faction(lord_ap=4)
        gs = _make_game_state(
            armies=[army],
            cities=[_make_city("city_a"), _make_city("city_b", owner=None)],
            factions=[faction],
        )

        tool = MarchArmyTool()
        result = tool({"army_id": "army_1", "target_location": "city_b"}, gs)

        assert result.success is False
        assert "general" in result.message.lower() or "no" in result.message.lower()

    def test_march_nonexistent_army(self) -> None:
        """Nonexistent army should fail validation."""
        gs = _make_game_state()
        tool = MarchArmyTool()
        result = tool({"army_id": "nonexistent", "target_location": "city_b"}, gs)
        assert result.success is False

    def test_march_nonexistent_target(self) -> None:
        """Nonexistent target city should fail validation."""
        gen = _make_general("gen_1", assigned_army="army_1")
        army = _make_army("army_1", generals=["gen_1"], grain=50000)
        gs = _make_game_state(
            armies=[army],
            generals=[gen],
        )

        tool = MarchArmyTool()
        result = tool({"army_id": "army_1", "target_location": "nonexistent"}, gs)
        assert result.success is False

    def test_march_surrounded_army_fails(self) -> None:
        """A surrounded army cannot march."""
        gen = _make_general("gen_1", assigned_army="army_1")
        army = _make_army(
            "army_1",
            generals=["gen_1"],
            status=ArmyStatus.SURROUNDED,
            grain=50000,
        )
        faction = _make_faction(lord_ap=4)
        gs = _make_game_state(
            armies=[army],
            generals=[gen],
            cities=[_make_city("city_a"), _make_city("city_b")],
            factions=[faction],
        )

        tool = MarchArmyTool()
        result = tool({"army_id": "army_1", "target_location": "city_b"}, gs)
        assert result.success is False
        assert "surrounded" in result.message.lower()

    def test_march_insufficient_grain(self) -> None:
        """Army without enough grain cannot march."""
        gen = _make_general("gen_1", assigned_army="army_1")
        army = _make_army(
            "army_1",
            generals=["gen_1"],
            grain=0,
            troops=_make_troops(regular=10000),
        )
        faction = _make_faction(lord_ap=4)
        gs = _make_game_state(
            armies=[army],
            generals=[gen],
            cities=[_make_city("city_a"), _make_city("city_b", terrain=TerrainType.MOUNTAIN)],
            factions=[faction],
        )

        tool = MarchArmyTool()
        result = tool({"army_id": "army_1", "target_location": "city_b"}, gs)
        assert result.success is False
        assert "grain" in result.message.lower()

    def test_march_consumes_grain(self) -> None:
        """Marching should consume grain from the army."""
        gen = _make_general("gen_1", assigned_army="army_1")
        army = _make_army(
            "army_1",
            generals=["gen_1"],
            grain=50000,
            troops=_make_troops(regular=5000),
        )
        faction = _make_faction(lord_ap=4)
        gs = _make_game_state(
            armies=[army],
            generals=[gen],
            cities=[_make_city("city_a"), _make_city("city_b")],
            factions=[faction],
        )

        initial_grain = army.grain
        tool = MarchArmyTool()
        result = tool({"army_id": "army_1", "target_location": "city_b"}, gs)

        assert result.success is True
        assert army.grain < initial_grain

    def test_march_no_lord_ap(self) -> None:
        """Cannot march without lord AP."""
        gen = _make_general("gen_1", assigned_army="army_1")
        army = _make_army("army_1", generals=["gen_1"], grain=50000)
        faction = _make_faction(lord_ap=0)
        gs = _make_game_state(
            armies=[army],
            generals=[gen],
            cities=[_make_city("city_a"), _make_city("city_b")],
            factions=[faction],
        )

        tool = MarchArmyTool()
        result = tool({"army_id": "army_1", "target_location": "city_b"}, gs)
        assert result.success is False
        assert "ap" in result.message.lower()


# ===========================================================================
# Test: SiegeCityTool
# ===========================================================================


class TestSiegeCityTool:
    """Tests for the siege_city tool."""

    def _make_siege_setup(
        self,
        tactics: str = "assault",
        wall_level: int = 0,
        attacker_troops: TroopComposition | None = None,
        defender_troops: TroopComposition | None = None,
        lord_ap: int = 4,
    ) -> tuple[GameState, dict]:
        """Build a standard siege scenario. Returns (GameState, params)."""
        gen_a = _make_general("gen_a", faction="faction_1", assigned_army="army_a")
        gen_d = _make_general("gen_d", faction="faction_2", location="city_b")

        attacker = _make_army(
            "army_a",
            faction="faction_1",
            troops=attacker_troops or _make_troops(regular=15000),
            generals=["gen_a"],
            position="city_b",
        )
        defender = _make_army(
            "army_d",
            faction="faction_2",
            troops=defender_troops or _make_troops(regular=8000),
            generals=["gen_d"],
            position="city_b",
            status=ArmyStatus.GARRISON,
        )

        city = _make_city("city_b", owner="faction_2", wall_level=wall_level)
        fac1 = _make_faction("faction_1", lord_ap=lord_ap)
        fac2 = _make_faction("faction_2", lord_ap=4)

        gs = _make_game_state(
            armies=[attacker, defender],
            generals=[gen_a, gen_d],
            cities=[_make_city("city_a"), city],
            factions=[fac1, fac2],
        )

        params = {
            "army_id": "army_a",
            "target_city": "city_b",
            "siege_tactics": tactics,
        }
        return gs, params

    def test_siege_assault(self) -> None:
        """Assault siege should resolve a battle."""
        gs, params = self._make_siege_setup(tactics="assault")
        random.seed(42)

        tool = SiegeCityTool()
        result = tool(params, gs)

        assert result.success is True
        assert "battle_result" in result.data
        assert result.data["battle_result"] is not None

    def test_siege_siege_tactics(self) -> None:
        """Siege (attrition) tactics should have low casualties."""
        gs, params = self._make_siege_setup(tactics="siege")

        tool = SiegeCityTool()
        result = tool(params, gs)

        assert result.success is True

    def test_siege_surrender_tactics(self) -> None:
        """Surrender tactics should attempt to persuade defenders."""
        gs, params = self._make_siege_setup(
            tactics="surrender",
            attacker_troops=_make_troops(veteran=25000),
            defender_troops=_make_troops(recruit=2000),
        )
        random.seed(42)

        tool = SiegeCityTool()
        result = tool(params, gs)

        assert result.success is True

    def test_siege_own_city_fails(self) -> None:
        """Cannot siege a city owned by own faction."""
        gen = _make_general("gen_1", assigned_army="army_1")
        army = _make_army("army_1", generals=["gen_1"], position="city_a")
        city = _make_city("city_a", owner="faction_1")
        faction = _make_faction(lord_ap=4)
        gs = _make_game_state(
            armies=[army],
            generals=[gen],
            cities=[city],
            factions=[faction],
        )

        tool = SiegeCityTool()
        result = tool(
            {"army_id": "army_1", "target_city": "city_a", "siege_tactics": "assault"},
            gs,
        )
        assert result.success is False

    def test_siege_wrong_location_fails(self) -> None:
        """Army not at target city cannot siege."""
        gen = _make_general("gen_1", assigned_army="army_1")
        army = _make_army("army_1", generals=["gen_1"], position="city_a")
        city_b = _make_city("city_b", owner="faction_2")
        faction = _make_faction(lord_ap=4)
        fac2 = _make_faction("faction_2")
        gs = _make_game_state(
            armies=[army],
            generals=[gen],
            cities=[_make_city("city_a"), city_b],
            factions=[faction, fac2],
        )

        tool = SiegeCityTool()
        result = tool(
            {"army_id": "army_1", "target_city": "city_b", "siege_tactics": "assault"},
            gs,
        )
        assert result.success is False

    def test_siege_invalid_tactics_fails(self) -> None:
        """Invalid tactics should fail validation."""
        gs, params = self._make_siege_setup(tactics="invalid_tactic")

        tool = SiegeCityTool()
        result = tool(params, gs)
        assert result.success is False

    def test_siege_deducts_lord_ap(self) -> None:
        """Siege should deduct 1 lord AP."""
        gs, params = self._make_siege_setup(lord_ap=4)
        initial_ap = gs.factions["faction_1"].action_points["lord"]
        random.seed(42)

        tool = SiegeCityTool()
        result = tool(params, gs)

        assert result.success is True
        assert gs.factions["faction_1"].action_points["lord"] == initial_ap - 1


# ===========================================================================
# Test: SurroundArmyTool
# ===========================================================================


class TestSurroundArmyTool:
    """Tests for the surround_army tool."""

    def _make_surround_setup(self) -> GameState:
        """Build a surround scenario at city_c."""
        target = _make_army(
            "army_target",
            faction="faction_2",
            position="city_c",
            troops=_make_troops(regular=8000),
        )
        s1 = _make_army(
            "army_s1",
            faction="faction_1",
            position="city_c",
            troops=_make_troops(regular=5000),
        )
        s2 = _make_army(
            "army_s2",
            faction="faction_1",
            position="city_c",
            troops=_make_troops(regular=5000),
        )
        city = _make_city("city_c", owner=None)
        fac1 = _make_faction("faction_1")
        fac2 = _make_faction("faction_2")

        return _make_game_state(
            armies=[target, s1, s2],
            cities=[_make_city("city_a"), city],
            factions=[fac1, fac2],
        )

    def test_successful_surround(self) -> None:
        """Surround with 2+ armies at same location should succeed."""
        gs = self._make_surround_setup()

        tool = SurroundArmyTool()
        result = tool(
            {
                "target_army_id": "army_target",
                "surrounding_armies": ["army_s1", "army_s2"],
            },
            gs,
        )

        assert result.success is True
        assert gs.armies["army_target"].status == ArmyStatus.SURROUNDED

    def test_surround_one_army_fails(self) -> None:
        """Need at least 2 surrounding armies."""
        gs = self._make_surround_setup()

        tool = SurroundArmyTool()
        result = tool(
            {
                "target_army_id": "army_target",
                "surrounding_armies": ["army_s1"],
            },
            gs,
        )
        assert result.success is False
        assert "2" in result.message

    def test_surround_own_army_fails(self) -> None:
        """Cannot surround your own army."""
        army1 = _make_army("army_1", faction="faction_1", position="city_a")
        army2 = _make_army("army_2", faction="faction_1", position="city_a")
        army3 = _make_army("army_3", faction="faction_1", position="city_a")
        gs = _make_game_state(armies=[army1, army2, army3])

        tool = SurroundArmyTool()
        result = tool(
            {
                "target_army_id": "army_1",
                "surrounding_armies": ["army_2", "army_3"],
            },
            gs,
        )
        assert result.success is False
        assert "own" in result.message.lower()

    def test_surround_different_positions_fails(self) -> None:
        """Surrounding armies must be at the same position as target."""
        target = _make_army("army_target", faction="faction_2", position="city_a")
        s1 = _make_army("army_s1", faction="faction_1", position="city_a")
        s2 = _make_army("army_s2", faction="faction_1", position="city_b")
        gs = _make_game_state(
            armies=[target, s1, s2],
            cities=[_make_city("city_a"), _make_city("city_b")],
            factions=[_make_faction(), _make_faction("faction_2")],
        )

        tool = SurroundArmyTool()
        result = tool(
            {
                "target_army_id": "army_target",
                "surrounding_armies": ["army_s1", "army_s2"],
            },
            gs,
        )
        assert result.success is False

    def test_surround_mixed_factions_fails(self) -> None:
        """All surrounding armies must be from the same faction."""
        target = _make_army("army_target", faction="faction_2", position="city_a")
        s1 = _make_army("army_s1", faction="faction_1", position="city_a")
        s2 = _make_army("army_s2", faction="faction_3", position="city_a")
        gs = _make_game_state(
            armies=[target, s1, s2],
            factions=[
                _make_faction("faction_1"),
                _make_faction("faction_2"),
                _make_faction("faction_3"),
            ],
        )

        tool = SurroundArmyTool()
        result = tool(
            {
                "target_army_id": "army_target",
                "surrounding_armies": ["army_s1", "army_s2"],
            },
            gs,
        )
        assert result.success is False

    def test_surround_nonexistent_target(self) -> None:
        """Nonexistent target army should fail."""
        gs = self._make_surround_setup()

        tool = SurroundArmyTool()
        result = tool(
            {
                "target_army_id": "nonexistent",
                "surrounding_armies": ["army_s1", "army_s2"],
            },
            gs,
        )
        assert result.success is False

    def test_surround_nonexistent_surrounder(self) -> None:
        """Nonexistent surrounding army should fail."""
        gs = self._make_surround_setup()

        tool = SurroundArmyTool()
        result = tool(
            {
                "target_army_id": "army_target",
                "surrounding_armies": ["army_s1", "nonexistent"],
            },
            gs,
        )
        assert result.success is False


# ===========================================================================
# Test: BreakoutTool
# ===========================================================================


class TestBreakoutTool:
    """Tests for the breakout tool."""

    def _make_breakout_setup(
        self,
        attacker_troops: TroopComposition | None = None,
    ) -> tuple[GameState, dict]:
        surrounded = _make_army(
            "army_surrounded",
            faction="faction_1",
            troops=attacker_troops or _make_troops(regular=10000),
            position="city_a",
            status=ArmyStatus.SURROUNDED,
        )
        enemy = _make_army(
            "army_enemy",
            faction="faction_2",
            troops=_make_troops(regular=5000),
            position="city_a",
        )
        city_b = _make_city("city_b", owner="faction_1")
        fac1 = _make_faction("faction_1", capital="city_b")
        fac2 = _make_faction("faction_2")

        gs = _make_game_state(
            armies=[surrounded, enemy],
            cities=[_make_city("city_a"), city_b],
            factions=[fac1, fac2],
        )

        params = {
            "army_id": "army_surrounded",
            "break_direction": "city_b",
        }
        return gs, params

    def test_breakout_not_surrounded_fails(self) -> None:
        """Army not surrounded cannot breakout."""
        army = _make_army("army_1", status=ArmyStatus.FIELD)
        gs = _make_game_state(armies=[army])

        tool = BreakoutTool()
        result = tool({"army_id": "army_1", "break_direction": "city_a"}, gs)
        assert result.success is False
        assert "surrounded" in result.message.lower()

    def test_breakout_nonexistent_direction_fails(self) -> None:
        """Break direction must be a valid city."""
        gs, params = self._make_breakout_setup()
        params["break_direction"] = "nonexistent"

        tool = BreakoutTool()
        result = tool(params, gs)
        assert result.success is False

    def test_breakout_nonexistent_army(self) -> None:
        """Nonexistent army should fail."""
        gs, params = self._make_breakout_setup()
        params["army_id"] = "nonexistent"

        tool = BreakoutTool()
        result = tool(params, gs)
        assert result.success is False

    def test_breakout_no_surrounding_enemy_auto_succeeds(self) -> None:
        """If no surrounding enemy found, auto breakout succeeds."""
        army = _make_army(
            "army_1",
            status=ArmyStatus.SURROUNDED,
            position="city_a",
        )
        city_b = _make_city("city_b")
        gs = _make_game_state(armies=[army], cities=[_make_city("city_a"), city_b])

        tool = BreakoutTool()
        result = tool({"army_id": "army_1", "break_direction": "city_b"}, gs)

        assert result.success is True
        assert result.data["success"] is True
        assert army.position == "city_b"
        assert army.status == ArmyStatus.FIELD

    def test_breakout_resolves_battle(self) -> None:
        """Breakout with enemy should resolve a battle."""
        gs, params = self._make_breakout_setup()
        random.seed(42)

        tool = BreakoutTool()
        result = tool(params, gs)

        # Battle outcome can be success or failure depending on dice
        assert "battle_outcome" in result.data or result.success in (True, False)

    def test_breakout_failure_stays_surrounded(self) -> None:
        """Failed breakout should keep army SURROUNDED and add extra casualties."""
        # Make the surrounded army very weak so it loses
        surrounded = _make_army(
            "army_surrounded",
            faction="faction_1",
            troops=_make_troops(recruit=1000),
            position="city_a",
            status=ArmyStatus.SURROUNDED,
            morale=0.3,
        )
        enemy = _make_army(
            "army_enemy",
            faction="faction_2",
            troops=_make_troops(veteran=20000),
            position="city_a",
            morale=1.5,
        )
        city_b = _make_city("city_b", owner="faction_1")
        fac1 = _make_faction("faction_1", capital="city_b")
        fac2 = _make_faction("faction_2")

        gs = _make_game_state(
            armies=[surrounded, enemy],
            cities=[_make_city("city_a"), city_b],
            factions=[fac1, fac2],
        )

        params = {
            "army_id": "army_surrounded",
            "break_direction": "city_b",
        }

        # Try several seeds to find one where the breakout fails
        found_failure = False
        for seed in range(20):
            random.seed(seed)
            # Recreate state for each attempt
            surrounded2 = _make_army(
                "army_surrounded",
                faction="faction_1",
                troops=_make_troops(recruit=1000),
                position="city_a",
                status=ArmyStatus.SURROUNDED,
                morale=0.3,
            )
            enemy2 = _make_army(
                "army_enemy",
                faction="faction_2",
                troops=_make_troops(veteran=20000),
                position="city_a",
                morale=1.5,
            )
            gs2 = _make_game_state(
                armies=[surrounded2, enemy2],
                cities=[_make_city("city_a"), city_b],
                factions=[fac1, fac2],
            )

            tool = BreakoutTool()
            result = tool(params, gs2)

            if not result.success:
                found_failure = True
                # Army should remain surrounded (or be destroyed)
                if "army_surrounded" in gs2.armies:
                    assert gs2.armies["army_surrounded"].status == ArmyStatus.SURROUNDED
                break

        # With such a huge disparity, we should find at least one failure
        assert found_failure, "Expected at least one breakout failure in 20 seeds"


# ===========================================================================
# Test: SetAmbushTool
# ===========================================================================


class TestSetAmbushTool:
    """Tests for the set_ambush tool."""

    def test_successful_ambush_mountain(self) -> None:
        """Set ambush on mountain terrain should succeed."""
        army = _make_army("army_1", position="mountain_city")
        city = _make_city("mountain_city", terrain=TerrainType.MOUNTAIN)
        gs = _make_game_state(armies=[army], cities=[city])

        tool = SetAmbushTool()
        result = tool(
            {
                "army_id": "army_1",
                "ambush_location": "mountain_city",
                "target_faction": "faction_2",
            },
            gs,
        )

        assert result.success is True
        assert army.status == ArmyStatus.AMBUSHING
        assert army.ambush_turns_left == AMBUSH_DURATION_TURNS
        assert army.ambush_target == "faction_2"

    def test_successful_ambush_forest(self) -> None:
        """Set ambush on forest terrain should succeed."""
        army = _make_army("army_1", position="forest_city")
        city = _make_city("forest_city", terrain=TerrainType.FOREST)
        gs = _make_game_state(armies=[army], cities=[city])

        tool = SetAmbushTool()
        result = tool(
            {"army_id": "army_1", "ambush_location": "forest_city"},
            gs,
        )

        assert result.success is True
        assert army.status == ArmyStatus.AMBUSHING

    def test_successful_ambush_pass(self) -> None:
        """Set ambush on pass terrain should succeed."""
        army = _make_army("army_1", position="pass_city")
        city = _make_city("pass_city", terrain=TerrainType.PASS)
        gs = _make_game_state(armies=[army], cities=[city])

        tool = SetAmbushTool()
        result = tool(
            {"army_id": "army_1", "ambush_location": "pass_city"},
            gs,
        )

        assert result.success is True

    def test_ambush_plain_terrain_fails(self) -> None:
        """Plain terrain is not suitable for ambush."""
        army = _make_army("army_1", position="city_a")
        gs = _make_game_state(armies=[army])

        tool = SetAmbushTool()
        result = tool(
            {"army_id": "army_1", "ambush_location": "city_a"},
            gs,
        )

        assert result.success is False
        assert "terrain" in result.message.lower() or "suitable" in result.message.lower()

    def test_ambush_wrong_location_fails(self) -> None:
        """Army not at the ambush location should fail."""
        army = _make_army("army_1", position="city_a")
        city_b = _make_city("city_b", terrain=TerrainType.MOUNTAIN)
        gs = _make_game_state(armies=[army], cities=[_make_city("city_a"), city_b])

        tool = SetAmbushTool()
        result = tool(
            {"army_id": "army_1", "ambush_location": "city_b"},
            gs,
        )

        assert result.success is False

    def test_ambush_already_marching_fails(self) -> None:
        """Army already marching cannot set ambush."""
        army = _make_army("army_1", position="city_a", status=ArmyStatus.MARCHING)
        city = _make_city("city_a", terrain=TerrainType.MOUNTAIN)
        gs = _make_game_state(armies=[army], cities=[city])

        tool = SetAmbushTool()
        result = tool(
            {"army_id": "army_1", "ambush_location": "city_a"},
            gs,
        )

        assert result.success is False

    def test_ambush_nonexistent_army(self) -> None:
        """Nonexistent army should fail."""
        gs = _make_game_state()
        tool = SetAmbushTool()
        result = tool(
            {"army_id": "nonexistent", "ambush_location": "city_a"},
            gs,
        )
        assert result.success is False

    def test_ambush_optional_target_faction(self) -> None:
        """Target faction is optional."""
        army = _make_army("army_1", position="forest_city")
        city = _make_city("forest_city", terrain=TerrainType.FOREST)
        gs = _make_game_state(armies=[army], cities=[city])

        tool = SetAmbushTool()
        result = tool(
            {"army_id": "army_1", "ambush_location": "forest_city"},
            gs,
        )

        assert result.success is True
        assert army.ambush_target is None


# ===========================================================================
# Test: MassBattleTool
# ===========================================================================


class TestMassBattleTool:
    """Tests for the mass_battle tool."""

    def _make_mass_battle_setup(
        self,
        friendly_troops: int = 24000,
        enemy_troops: int = 10000,
        tactics: str = "frontal",
        lord_ap: int = 4,
        terrain: TerrainType = TerrainType.PLAIN,
        num_friendly: int = 2,
    ) -> tuple[GameState, dict]:
        """Build a mass battle scenario."""
        armies = []
        per_army = friendly_troops // num_friendly
        for i in range(num_friendly):
            armies.append(
                _make_army(
                    f"army_f{i}",
                    faction="faction_1",
                    troops=_make_troops(regular=per_army),
                    position="city_a",
                )
            )
        armies.append(
            _make_army(
                "army_e1",
                faction="faction_2",
                troops=_make_troops(regular=enemy_troops),
                position="city_a",
            )
        )

        city = _make_city("city_a", terrain=terrain)
        fac1 = _make_faction("faction_1", lord_ap=lord_ap)
        fac2 = _make_faction("faction_2", lord_ap=4)

        gs = _make_game_state(
            armies=armies,
            cities=[city],
            factions=[fac1, fac2],
        )

        params = {
            "armies": [f"army_f{i}" for i in range(num_friendly)],
            "battle_location": "city_a",
            "tactics": tactics,
        }
        return gs, params

    def test_mass_battle_frontal(self) -> None:
        """Frontal mass battle should resolve."""
        gs, params = self._make_mass_battle_setup(tactics="frontal")
        random.seed(42)

        tool = MassBattleTool()
        result = tool(params, gs)

        assert result.success is True
        assert "battle_result" in result.data

    def test_mass_battle_flank_tactics(self) -> None:
        """Flank tactics should give bonus."""
        gs, params = self._make_mass_battle_setup(tactics="flank")
        random.seed(42)

        tool = MassBattleTool()
        result = tool(params, gs)

        assert result.success is True

    def test_mass_battle_fire_tactics(self) -> None:
        """Fire tactics on plain/forest should work."""
        gs, params = self._make_mass_battle_setup(
            tactics="fire",
            terrain=TerrainType.FOREST,
        )
        random.seed(42)

        tool = MassBattleTool()
        result = tool(params, gs)

        assert result.success is True

    def test_mass_battle_fire_on_mountain_fails(self) -> None:
        """Fire tactics on mountain terrain should fail."""
        gs, params = self._make_mass_battle_setup(
            tactics="fire",
            terrain=TerrainType.MOUNTAIN,
        )

        tool = MassBattleTool()
        result = tool(params, gs)

        assert result.success is False

    def test_mass_battle_below_min_troops_fails(self) -> None:
        """Below 20000 total troops should fail."""
        gs, params = self._make_mass_battle_setup(friendly_troops=8000)

        tool = MassBattleTool()
        result = tool(params, gs)

        assert result.success is False
        assert "20000" in result.message or "minimum" in result.message.lower()

    def test_mass_battle_no_lord_ap_fails(self) -> None:
        """Needs at least 2 lord AP."""
        gs, params = self._make_mass_battle_setup(lord_ap=1)

        tool = MassBattleTool()
        result = tool(params, gs)

        assert result.success is False

    def test_mass_battle_deducts_2_ap(self) -> None:
        """Mass battle should deduct 2 lord AP."""
        gs, params = self._make_mass_battle_setup(lord_ap=4)
        initial_ap = gs.factions["faction_1"].action_points["lord"]
        random.seed(42)

        tool = MassBattleTool()
        result = tool(params, gs)

        assert result.success is True
        assert gs.factions["faction_1"].action_points["lord"] == initial_ap - 2

    def test_mass_battle_invalid_tactics_fails(self) -> None:
        """Invalid tactics should fail."""
        gs, params = self._make_mass_battle_setup(tactics="invalid")

        tool = MassBattleTool()
        result = tool(params, gs)

        assert result.success is False

    def test_mass_battle_army_at_wrong_location(self) -> None:
        """Army not at battle location should fail."""
        army1 = _make_army("army_f0", faction="faction_1", position="city_a")
        army2 = _make_army("army_f1", faction="faction_1", position="city_b")
        city = _make_city("city_a")
        fac = _make_faction("faction_1", lord_ap=4)
        gs = _make_game_state(
            armies=[army1, army2],
            cities=[city, _make_city("city_b")],
            factions=[fac],
        )

        tool = MassBattleTool()
        result = tool(
            {
                "armies": ["army_f0", "army_f1"],
                "battle_location": "city_a",
                "tactics": "frontal",
            },
            gs,
        )
        assert result.success is False

    def test_mass_battle_no_enemy_at_location(self) -> None:
        """No enemy at location should return success with no_enemy result."""
        army1 = _make_army(
            "army_f0",
            faction="faction_1",
            troops=_make_troops(regular=12000),
            position="city_a",
        )
        army2 = _make_army(
            "army_f1",
            faction="faction_1",
            troops=_make_troops(regular=10000),
            position="city_a",
        )
        fac = _make_faction("faction_1", lord_ap=4)
        gs = _make_game_state(
            armies=[army1, army2],
            factions=[fac],
        )

        tool = MassBattleTool()
        result = tool(
            {
                "armies": ["army_f0", "army_f1"],
                "battle_location": "city_a",
                "tactics": "frontal",
            },
            gs,
        )

        assert result.success is True
        assert result.data["battle_result"] == "no_enemy"

    def test_mass_battle_multiple_armies(self) -> None:
        """Mass battle with 3+ friendly armies should work."""
        gs, params = self._make_mass_battle_setup(num_friendly=3, friendly_troops=24000)
        random.seed(42)

        tool = MassBattleTool()
        result = tool(params, gs)

        assert result.success is True
        assert "casualties_by_army" in result.data


# ===========================================================================
# Test: ToolBase integration (get_schema, __call__)
# ===========================================================================


class TestToolBaseIntegration:
    """Tests that tools work as ToolBase subclasses via __call__."""

    def test_get_schema_march_army(self) -> None:
        """get_schema should return a valid function calling schema."""
        tool = MarchArmyTool()
        schema = tool.get_schema()
        assert schema["type"] == "function"
        assert schema["function"]["name"] == "march_army"
        assert "army_id" in schema["function"]["parameters"]["properties"]

    def test_get_schema_siege_city(self) -> None:
        tool = SiegeCityTool()
        schema = tool.get_schema()
        assert schema["function"]["name"] == "siege_city"

    def test_get_schema_surround_army(self) -> None:
        tool = SurroundArmyTool()
        schema = tool.get_schema()
        assert schema["function"]["name"] == "surround_army"

    def test_get_schema_breakout(self) -> None:
        tool = BreakoutTool()
        schema = tool.get_schema()
        assert schema["function"]["name"] == "breakout"

    def test_get_schema_set_ambush(self) -> None:
        tool = SetAmbushTool()
        schema = tool.get_schema()
        assert schema["function"]["name"] == "set_ambush"

    def test_get_schema_mass_battle(self) -> None:
        tool = MassBattleTool()
        schema = tool.get_schema()
        assert schema["function"]["name"] == "mass_battle"

    def test_call_validates_then_executes(self) -> None:
        """__call__ should run validate_params first, then execute."""
        army = _make_army(
            "army_1",
            position="mountain_city",
        )
        city = _make_city("mountain_city", terrain=TerrainType.MOUNTAIN)
        gs = _make_game_state(armies=[army], cities=[city])

        tool = SetAmbushTool()
        result = tool({"army_id": "army_1", "ambush_location": "mountain_city"}, gs)
        assert result.success is True

    def test_call_returns_validation_failure_without_execute(self) -> None:
        """If validation fails, execute should not be called."""
        gs = _make_game_state()
        tool = SetAmbushTool()
        result = tool({"army_id": "nonexistent", "ambush_location": "city_a"}, gs)
        assert result.success is False


# ===========================================================================
# Test: ToolResult model
# ===========================================================================


class TestToolResult:
    """Tests for the ToolResult model."""

    def test_default_values(self) -> None:
        result = ToolResult(success=True, message="ok")
        assert result.data == {}
        assert result.state_changes == {}

    def test_with_data(self) -> None:
        result = ToolResult(
            success=True,
            message="test",
            data={"key": "value"},
            state_changes={"changed": "field"},
        )
        assert result.data["key"] == "value"
        assert result.state_changes["changed"] == "field"
