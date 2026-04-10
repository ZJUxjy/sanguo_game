"""Tests for sanguo_game.engine.economy."""

from __future__ import annotations

import json
import tempfile
from pathlib import Path

import pytest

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
from sanguo_game.engine.economy import (
    ShortageResult,
    apply_desertion,
    apply_shortage_penalties,
    calculate_city_income,
    calculate_faction_income,
    calculate_faction_maintenance,
    calculate_maintenance_cost,
    check_resource_shortage,
    check_shortage,
    get_enemy_field_ratio,
    settle_economy,
    transport_grain,
)
from sanguo_game.engine.game_state import (
    Army,
    ArmyStatus,
    Building,
    BuildingType,
    City,
    DiplomacyRelation,
    DiplomacyState,
    FactionState,
    GameState,
    General,
    GeneralType,
    Season,
    TerrainType,
    TroopComposition,
    TurnPhase,
)
from sanguo_game.map.map_data import GameMap


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


def _make_city(
    city_id: str = "city_a",
    name: str = "Test City A",
    prosperity: int = 5,
    owner: str | None = "faction_1",
    grain_stock: int = 0,
    market_level: int = 1,
    farm_level: int = 1,
) -> City:
    buildings = {}
    if market_level > 0:
        buildings["market"] = Building(
            building_type=BuildingType.MARKET, level=market_level
        )
    if farm_level > 0:
        buildings["farm"] = Building(
            building_type=BuildingType.FARM, level=farm_level
        )
    return City(
        id=city_id,
        name=name,
        state="test_state",
        terrain=TerrainType.PLAIN,
        defense=3,
        prosperity=prosperity,
        owner=owner,
        buildings=buildings,
        grain_stock=grain_stock,
    )


def _make_faction(
    faction_id: str = "faction_1", gold: int = 5000
) -> FactionState:
    return FactionState(
        id=faction_id,
        name=f"Faction {faction_id}",
        lord=f"Lord {faction_id}",
        gold=gold,
    )


def _make_army(
    army_id: str = "army_1",
    faction: str = "faction_1",
    troops: TroopComposition | None = None,
    position: str = "city_a",
    status: ArmyStatus = ArmyStatus.GARRISON,
    morale: float = 1.0,
) -> Army:
    return Army(
        id=army_id,
        faction=faction,
        troops=troops or TroopComposition(),
        position=position,
        status=status,
        morale=morale,
    )


def _make_general(
    general_id: str = "gen_1",
    faction: str = "faction_1",
    location: str = "city_a",
    loyalty: int = 80,
) -> General:
    return General(
        id=general_id,
        name=f"General {general_id}",
        faction=faction,
        type=GeneralType.MARTIAL,
        martial=70,
        intellect=60,
        politics=50,
        charisma=65,
        command=75,
        loyalty=loyalty,
        location=location,
    )


def _make_game_state(
    turn: int = 1,
    cities: dict | None = None,
    factions: dict | None = None,
    armies: dict | None = None,
    generals: dict | None = None,
    diplomacy: dict | None = None,
) -> GameState:
    return GameState(
        turn=turn,
        phase=TurnPhase.TURN_START,
        season=Season.SPRING,
        cities=cities or {},
        factions=factions or {},
        armies=armies or {},
        generals=generals or {},
        diplomacy=diplomacy or {},
    )


def _make_map() -> GameMap:
    """Create a simple test map with 3 connected cities."""
    cities_data = [
        {"id": "city_a", "name": "City A", "state": "S1", "terrain": "plain", "defense": 3, "prosperity": 5},
        {"id": "city_b", "name": "City B", "state": "S2", "terrain": "plain", "defense": 2, "prosperity": 3},
        {"id": "city_c", "name": "City C", "state": "S3", "terrain": "mountain", "defense": 4, "prosperity": 7},
    ]
    roads_data = [
        {"from": "city_a", "to": "city_b", "distance": 3, "terrain": "plain"},
        {"from": "city_b", "to": "city_a", "distance": 3, "terrain": "plain"},
        {"from": "city_b", "to": "city_c", "distance": 5, "terrain": "mountain"},
        {"from": "city_c", "to": "city_b", "distance": 5, "terrain": "mountain"},
    ]
    with tempfile.NamedTemporaryFile(
        mode="w", suffix=".json", delete=False
    ) as cf:
        json.dump(cities_data, cf)
        cf.flush()
        cities_path = Path(cf.name)

    with tempfile.NamedTemporaryFile(
        mode="w", suffix=".json", delete=False
    ) as rf:
        json.dump(roads_data, rf)
        rf.flush()
        roads_path = Path(rf.name)

    return GameMap(cities_path, roads_path)


# ---------------------------------------------------------------------------
# Test: calculate_city_income
# ---------------------------------------------------------------------------


class TestCalculateCityIncome:
    def test_basic_income_prosperity_5_spring(self):
        """Prosperity 5, default buildings (level 1), turn 1 (spring)."""
        city = _make_city(prosperity=5, owner="faction_1")
        gs = _make_game_state(turn=1)
        gold, grain = calculate_city_income(city, gs)

        base = PROSPERITY_INCOME[5]
        season = SEASON_FACTORS["spring"]
        expected_gold = int(base["gold"] * 1.0 * 1.0 * season["gold"])
        expected_grain = int(base["grain"] * 1.0 * 1.0 * season["grain"])

        assert gold == expected_gold
        assert grain == expected_grain

    def test_no_owner_no_income(self):
        city = _make_city(prosperity=8, owner=None)
        gs = _make_game_state()
        gold, grain = calculate_city_income(city, gs)
        assert gold == 0
        assert grain == 0

    def test_building_levels_affect_income(self):
        """Market level 3 and farm level 5 should multiply income."""
        city = _make_city(prosperity=5, market_level=3, farm_level=5)
        gs = _make_game_state(turn=1)
        gold, grain = calculate_city_income(city, gs)

        base = PROSPERITY_INCOME[5]
        season = SEASON_FACTORS["spring"]
        market_mult = 1.0 + (3 - 1) * 0.15  # 1.3
        farm_mult = 1.0 + (5 - 1) * 0.15  # 1.6

        expected_gold = int(base["gold"] * market_mult * 1.0 * season["gold"])
        expected_grain = int(base["grain"] * farm_mult * 1.0 * season["grain"])

        assert gold == expected_gold
        assert grain == expected_grain

    def test_autumn_bonus(self):
        """Autumn (turn 3) gives grain x1.5 and gold x1.2."""
        city = _make_city(prosperity=5)
        gs = _make_game_state(turn=3)
        gold, grain = calculate_city_income(city, gs)

        base = PROSPERITY_INCOME[5]
        season = SEASON_FACTORS["autumn"]
        expected_gold = int(base["gold"] * 1.0 * 1.0 * season["gold"])
        expected_grain = int(base["grain"] * 1.0 * 1.0 * season["grain"])

        assert gold == expected_gold
        assert grain == expected_grain
        # Verify autumn gives higher grain than spring
        spring_gold, spring_grain = calculate_city_income(
            city, _make_game_state(turn=1)
        )
        assert grain > spring_grain
        assert gold > spring_gold

    def test_winter_penalty(self):
        """Winter (turn 4) reduces both gold and grain."""
        city = _make_city(prosperity=5)
        gs = _make_game_state(turn=4)
        gold, grain = calculate_city_income(city, gs)

        base = PROSPERITY_INCOME[5]
        season = SEASON_FACTORS["winter"]
        expected_gold = int(base["gold"] * 1.0 * 1.0 * season["gold"])
        expected_grain = int(base["grain"] * 1.0 * 1.0 * season["grain"])

        assert gold == expected_gold
        assert grain == expected_grain
        assert gold < base["gold"]
        assert grain < base["grain"]

    def test_enemy_field_ratio_reduces_income(self):
        """Enemy troops at a city reduce income."""
        city = _make_city(city_id="city_a", prosperity=5, owner="f1")
        # Friendly garrison: 1000 troops
        friendly_army = _make_army(
            army_id="a1",
            faction="f1",
            troops=TroopComposition(regular=1000),
            position="city_a",
            status=ArmyStatus.GARRISON,
        )
        # Enemy field army: 1000 troops
        enemy_army = _make_army(
            army_id="a2",
            faction="f2",
            troops=TroopComposition(regular=1000),
            position="city_a",
            status=ArmyStatus.FIELD,
        )
        gs = _make_game_state(
            armies={"a1": friendly_army, "a2": enemy_army},
            diplomacy={
                "f1|f2": DiplomacyState(
                    faction_a="f1",
                    faction_b="f2",
                    relation=DiplomacyRelation.AT_WAR,
                )
            },
        )

        gold, grain = calculate_city_income(city, gs)

        base = PROSPERITY_INCOME[5]
        season = SEASON_FACTORS["spring"]
        # enemy_ratio = 1000 / (1000 + 1000) = 0.5
        expected_gold = int(base["gold"] * 1.0 * 0.5 * season["gold"])
        expected_grain = int(base["grain"] * 1.0 * 0.5 * season["grain"])

        assert gold == expected_gold
        assert grain == expected_grain

    def test_different_prosperity_levels(self):
        """Verify income scales with prosperity."""
        gs = _make_game_state(turn=1)
        for prosperity in [1, 5, 10]:
            city = _make_city(prosperity=prosperity)
            gold, grain = calculate_city_income(city, gs)
            base = PROSPERITY_INCOME[prosperity]
            assert gold > 0
            assert grain > 0
            assert gold == int(base["gold"] * 1.0 * 1.0 * SEASON_FACTORS["spring"]["gold"])
            assert grain == int(base["grain"] * 1.0 * 1.0 * SEASON_FACTORS["spring"]["grain"])


# ---------------------------------------------------------------------------
# Test: calculate_faction_income
# ---------------------------------------------------------------------------


class TestCalculateFactionIncome:
    def test_multiple_cities(self):
        city_a = _make_city(city_id="ca", prosperity=5, owner="f1")
        city_b = _make_city(city_id="cb", prosperity=7, owner="f1")
        gs = _make_game_state(cities={"ca": city_a, "cb": city_b})
        gold, grain = calculate_faction_income("f1", gs)

        gold_a, grain_a = calculate_city_income(city_a, gs)
        gold_b, grain_b = calculate_city_income(city_b, gs)

        assert gold == gold_a + gold_b
        assert grain == grain_a + grain_b

    def test_no_cities(self):
        gs = _make_game_state()
        gold, grain = calculate_faction_income("f1", gs)
        assert gold == 0
        assert grain == 0

    def test_only_owned_cities_count(self):
        city_a = _make_city(city_id="ca", prosperity=5, owner="f1")
        city_b = _make_city(city_id="cb", prosperity=7, owner="f2")
        gs = _make_game_state(cities={"ca": city_a, "cb": city_b})
        gold, grain = calculate_faction_income("f1", gs)
        gold_a, _ = calculate_city_income(city_a, gs)
        assert gold == gold_a


# ---------------------------------------------------------------------------
# Test: calculate_maintenance_cost
# ---------------------------------------------------------------------------


class TestCalculateMaintenanceCost:
    def test_empty_troops(self):
        troops = TroopComposition()
        gold, grain = calculate_maintenance_cost(troops)
        assert gold == 0
        assert grain == 0

    def test_single_quality(self):
        troops = TroopComposition(regular=1000)
        gold, grain = calculate_maintenance_cost(troops)
        assert gold == int(1000 * SOLDIER_QUALITY["regular"]["gold_cost"])
        assert grain == int(1000 * SOLDIER_QUALITY["regular"]["grain_cost"])

    def test_mixed_quality(self):
        troops = TroopComposition(recruit=500, veteran=200, elite=100)
        gold, grain = calculate_maintenance_cost(troops)
        expected_gold = (
            int(500 * SOLDIER_QUALITY["recruit"]["gold_cost"])
            + int(200 * SOLDIER_QUALITY["veteran"]["gold_cost"])
            + int(100 * SOLDIER_QUALITY["elite"]["gold_cost"])
        )
        expected_grain = (
            int(500 * SOLDIER_QUALITY["recruit"]["grain_cost"])
            + int(200 * SOLDIER_QUALITY["veteran"]["grain_cost"])
            + int(100 * SOLDIER_QUALITY["elite"]["grain_cost"])
        )
        assert gold == expected_gold
        assert grain == expected_grain

    def test_elite_most_expensive(self):
        troops_r = TroopComposition(regular=1000)
        troops_e = TroopComposition(elite=1000)
        gold_r, grain_r = calculate_maintenance_cost(troops_r)
        gold_e, grain_e = calculate_maintenance_cost(troops_e)
        assert gold_e > gold_r
        assert grain_e > grain_r


# ---------------------------------------------------------------------------
# Test: calculate_faction_maintenance
# ---------------------------------------------------------------------------


class TestCalculateFactionMaintenance:
    def test_multiple_armies(self):
        a1 = _make_army(
            army_id="a1",
            faction="f1",
            troops=TroopComposition(regular=1000),
        )
        a2 = _make_army(
            army_id="a2",
            faction="f1",
            troops=TroopComposition(veteran=500),
        )
        gs = _make_game_state(armies={"a1": a1, "a2": a2})
        gold, grain = calculate_faction_maintenance("f1", gs)

        g1, gr1 = calculate_maintenance_cost(a1.troops)
        g2, gr2 = calculate_maintenance_cost(a2.troops)
        assert gold == g1 + g2
        assert grain == gr1 + gr2

    def test_no_armies(self):
        gs = _make_game_state()
        gold, grain = calculate_faction_maintenance("f1", gs)
        assert gold == 0
        assert grain == 0


# ---------------------------------------------------------------------------
# Test: check_shortage
# ---------------------------------------------------------------------------


class TestCheckShortage:
    def test_no_shortage(self):
        result = check_shortage(1000, 1000)
        assert result.level == "none"

    def test_surplus(self):
        result = check_shortage(1000, 2000)
        assert result.level == "none"

    def test_mild_shortage(self):
        # 10% shortfall < 20% threshold
        result = check_shortage(1000, 900)
        assert result.level == "mild"
        assert result.shortage_amount == 100
        assert abs(result.shortage_ratio - 0.1) < 0.01

    def test_moderate_shortage(self):
        # 30% shortfall, between 20% and 50%
        result = check_shortage(1000, 700)
        assert result.level == "moderate"
        assert result.shortage_amount == 300
        assert abs(result.shortage_ratio - 0.3) < 0.01

    def test_severe_shortage(self):
        # 60% shortfall >= 50%
        result = check_shortage(1000, 400)
        assert result.level == "severe"
        assert result.shortage_amount == 600
        assert abs(result.shortage_ratio - 0.6) < 0.01

    def test_boundary_mild_moderate(self):
        # Exactly 20% shortfall -> moderate (>= threshold)
        result = check_shortage(1000, 800)
        assert result.level == "moderate"

    def test_boundary_moderate_severe(self):
        # Exactly 50% shortfall -> severe (>= threshold)
        result = check_shortage(1000, 500)
        assert result.level == "severe"

    def test_zero_need(self):
        result = check_shortage(0, 0)
        assert result.level == "none"

    def test_resource_name(self):
        result = check_resource_shortage("gold", 1000, 500)
        assert result.resource == "gold"
        assert result.level == "severe"


# ---------------------------------------------------------------------------
# Test: apply_desertion
# ---------------------------------------------------------------------------


class TestApplyDesertion:
    def test_no_troops(self):
        army = _make_army(troops=TroopComposition())
        gs = _make_game_state(armies={"a1": army})
        deserters = apply_desertion("faction_1", 0.08, gs)
        assert deserters == 0

    def test_desertion_removes_lowest_first(self):
        troops = TroopComposition(recruit=100, regular=100, veteran=100, elite=100)
        army = _make_army(troops=troops)
        gs = _make_game_state(
            armies={"a1": army},
            factions={"faction_1": _make_faction()},
        )
        # 10% desertion from 400 total = 40 deserters
        deserters = apply_desertion("faction_1", 0.10, gs)
        assert deserters == 40
        # All 40 should come from recruits (lowest quality)
        assert army.troops.recruit == 60
        assert army.troops.regular == 100
        assert army.troops.veteran == 100
        assert army.troops.elite == 100

    def test_desertion_overflow_to_higher_quality(self):
        troops = TroopComposition(recruit=10, regular=100, veteran=100, elite=100)
        army = _make_army(troops=troops)
        gs = _make_game_state(
            armies={"a1": army},
            factions={"faction_1": _make_faction()},
        )
        # 20% of 310 = 62 deserters
        deserters = apply_desertion("faction_1", 0.20, gs)
        assert deserters == 62
        # 10 from recruit, 52 from regular
        assert army.troops.recruit == 0
        assert army.troops.regular == 48
        assert army.troops.veteran == 100
        assert army.troops.elite == 100

    def test_desertion_multiple_armies(self):
        a1 = _make_army(
            army_id="a1",
            troops=TroopComposition(regular=1000),
        )
        a2 = _make_army(
            army_id="a2",
            troops=TroopComposition(regular=1000),
        )
        gs = _make_game_state(
            armies={"a1": a1, "a2": a2},
            factions={"faction_1": _make_faction()},
        )
        # 10% of 2000 = 200 deserters total
        deserters = apply_desertion("faction_1", 0.10, gs)
        assert deserters == 200
        assert a1.troops.regular == 900
        assert a2.troops.regular == 900


# ---------------------------------------------------------------------------
# Test: apply_shortage_penalties
# ---------------------------------------------------------------------------


class TestApplyShortagePenalties:
    def test_no_penalties_for_none(self):
        shortage = ShortageResult(resource="gold", level="none")
        gs = _make_game_state(factions={"f1": _make_faction()})
        events = apply_shortage_penalties("f1", shortage, gs)
        assert events == []

    def test_mild_shortage_reduces_loyalty(self):
        general = _make_general(general_id="g1", faction="f1", loyalty=80)
        army = _make_army(
            army_id="a1",
            faction="f1",
            troops=TroopComposition(regular=100),
            morale=1.0,
        )
        gs = _make_game_state(
            factions={"f1": _make_faction()},
            generals={"g1": general},
            armies={"a1": army},
        )
        shortage = ShortageResult(
            resource="gold", level="mild", shortage_amount=100, shortage_ratio=0.1
        )
        events = apply_shortage_penalties("f1", shortage, gs)
        assert len(events) > 0
        assert general.loyalty == 79  # -1 for mild
        assert army.morale == pytest.approx(0.95)  # -0.05 for mild

    def test_severe_shortage(self):
        general = _make_general(general_id="g1", faction="f1", loyalty=80)
        army = _make_army(
            army_id="a1",
            faction="f1",
            troops=TroopComposition(recruit=1000),
            morale=1.0,
        )
        gs = _make_game_state(
            factions={"f1": _make_faction()},
            generals={"g1": general},
            armies={"a1": army},
        )
        shortage = ShortageResult(
            resource="grain", level="severe", shortage_amount=500, shortage_ratio=0.6
        )
        events = apply_shortage_penalties("f1", shortage, gs)
        assert general.loyalty == 77  # -3 for severe
        assert army.morale == pytest.approx(0.75)  # -0.25 for severe
        # 8% desertion from 1000 = 80
        assert army.troops.recruit == 920


# ---------------------------------------------------------------------------
# Test: get_enemy_field_ratio
# ---------------------------------------------------------------------------


class TestGetEnemyFieldRatio:
    def test_no_enemies(self):
        army = _make_army(
            army_id="a1",
            faction="f1",
            troops=TroopComposition(regular=1000),
            position="city_a",
        )
        gs = _make_game_state(armies={"a1": army})
        ratio = get_enemy_field_ratio("city_a", "f1", gs)
        assert ratio == 0.0

    def test_equal_forces(self):
        friendly = _make_army(
            army_id="a1",
            faction="f1",
            troops=TroopComposition(regular=1000),
            position="city_a",
        )
        enemy = _make_army(
            army_id="a2",
            faction="f2",
            troops=TroopComposition(regular=1000),
            position="city_a",
        )
        gs = _make_game_state(
            armies={"a1": friendly, "a2": enemy},
            diplomacy={
                "f1|f2": DiplomacyState(
                    faction_a="f1",
                    faction_b="f2",
                    relation=DiplomacyRelation.AT_WAR,
                )
            },
        )
        ratio = get_enemy_field_ratio("city_a", "f1", gs)
        assert ratio == pytest.approx(0.5)

    def test_neutral_not_counted(self):
        """Neutral (non-war) factions should not count as enemy for economy."""
        friendly = _make_army(
            army_id="a1",
            faction="f1",
            troops=TroopComposition(regular=1000),
            position="city_a",
        )
        neutral = _make_army(
            army_id="a2",
            faction="f2",
            troops=TroopComposition(regular=1000),
            position="city_a",
        )
        gs = _make_game_state(
            armies={"a1": friendly, "a2": neutral},
            diplomacy={
                "f1|f2": DiplomacyState(
                    faction_a="f1",
                    faction_b="f2",
                    relation=DiplomacyRelation.NEUTRAL,
                )
            },
        )
        ratio = get_enemy_field_ratio("city_a", "f1", gs)
        assert ratio == 0.0

    def test_no_troops_at_city(self):
        gs = _make_game_state()
        ratio = get_enemy_field_ratio("city_a", "f1", gs)
        assert ratio == 0.0


# ---------------------------------------------------------------------------
# Test: settle_economy (full cycle)
# ---------------------------------------------------------------------------


class TestSettleEconomy:
    def test_basic_settlement(self):
        """One faction with one city and one army."""
        city = _make_city(
            city_id="city_a",
            prosperity=5,
            owner="f1",
            grain_stock=0,
        )
        faction = _make_faction(faction_id="f1", gold=1000)
        army = _make_army(
            army_id="a1",
            faction="f1",
            troops=TroopComposition(regular=1000),
            position="city_a",
            status=ArmyStatus.GARRISON,
        )
        general = _make_general(general_id="g1", faction="f1")
        gs = _make_game_state(
            turn=1,
            cities={"city_a": city},
            factions={"f1": faction},
            armies={"a1": army},
            generals={"g1": general},
        )

        result = settle_economy(gs)

        assert "f1" in result
        assert result["f1"]["income"]["gold"] > 0
        assert result["f1"]["income"]["grain"] > 0
        assert result["f1"]["maintenance"]["gold"] > 0
        assert result["f1"]["maintenance"]["grain"] > 0

        # Faction gold should have increased by income - maintenance
        assert faction.gold > 0

    def test_gold_shortage(self):
        """Faction with no gold and high maintenance triggers shortage."""
        city = _make_city(
            city_id="city_a",
            prosperity=1,  # Low income
            owner="f1",
            grain_stock=0,
        )
        faction = _make_faction(faction_id="f1", gold=0)
        army = _make_army(
            army_id="a1",
            faction="f1",
            troops=TroopComposition(elite=5000),  # Very expensive
            position="city_a",
            status=ArmyStatus.GARRISON,
            morale=1.0,
        )
        general = _make_general(general_id="g1", faction="f1", loyalty=80)
        gs = _make_game_state(
            turn=1,
            cities={"city_a": city},
            factions={"f1": faction},
            armies={"a1": army},
            generals={"g1": general},
        )

        result = settle_economy(gs)

        # Should have shortage recorded
        assert len(result["f1"]["shortages"]) > 0 or len(result["f1"]["penalties"]) > 0

    def test_dead_faction_skipped(self):
        faction = _make_faction(faction_id="f1", gold=100)
        faction.is_alive = False
        gs = _make_game_state(factions={"f1": faction})
        result = settle_economy(gs)
        # Dead faction should not appear in results
        assert "f1" not in result

    def test_grain_distributed_to_cities(self):
        """Grain income should be added to city stocks."""
        city = _make_city(
            city_id="city_a",
            prosperity=8,
            owner="f1",
            grain_stock=100,
        )
        faction = _make_faction(faction_id="f1", gold=5000)
        army = _make_army(
            army_id="a1",
            faction="f1",
            troops=TroopComposition(regular=500),
            position="city_a",
            status=ArmyStatus.GARRISON,
        )
        gs = _make_game_state(
            turn=1,
            cities={"city_a": city},
            factions={"f1": faction},
            armies={"a1": army},
        )

        settle_economy(gs)

        # City grain should have changed (income added, maintenance possibly deducted)
        assert city.grain_stock != 100  # Something happened

    def test_season_cycle(self):
        """Verify income changes across seasons."""
        city = _make_city(prosperity=5, owner="f1")
        results = {}
        for turn in range(1, 9):  # 2 full years
            gs = _make_game_state(
                turn=turn,
                cities={"c": city.model_copy(update={"owner": "f1"})},
                factions={"f1": _make_faction()},
            )
            gold, grain = calculate_city_income(
                gs.cities["c"], gs
            )
            season = get_season(turn)
            results[season] = (gold, grain)

        # Autumn should have highest grain
        assert results["autumn"][1] > results["spring"][1]
        assert results["autumn"][1] > results["summer"][1]
        # Winter should have lowest gold
        assert results["winter"][0] < results["autumn"][0]


# ---------------------------------------------------------------------------
# Test: transport_grain
# ---------------------------------------------------------------------------


class TestTransportGrain:
    def test_basic_transport(self):
        city_a = _make_city(city_id="city_a", grain_stock=1000, owner="f1")
        city_b = _make_city(city_id="city_b", grain_stock=0, owner="f1")
        gs = _make_game_state(
            cities={"city_a": city_a, "city_b": city_b},
            factions={"f1": _make_faction()},
        )
        game_map = _make_map()

        result = transport_grain("city_a", "city_b", 500, gs, game_map, mode="land")

        assert result["success"] is True
        assert result["delivered_amount"] > 0
        assert result["lost_amount"] >= 0
        assert city_a.grain_stock == 500  # 1000 - 500
        assert city_b.grain_stock == result["delivered_amount"]
        assert result["delivered_amount"] + result["lost_amount"] == 500

    def test_insufficient_stock(self):
        city_a = _make_city(city_id="city_a", grain_stock=100, owner="f1")
        city_b = _make_city(city_id="city_b", grain_stock=0, owner="f1")
        gs = _make_game_state(
            cities={"city_a": city_a, "city_b": city_b},
        )
        game_map = _make_map()

        result = transport_grain("city_a", "city_b", 500, gs, game_map)
        assert result["success"] is False
        assert "Insufficient" in result.get("error", "")

    def test_invalid_city(self):
        gs = _make_game_state()
        game_map = _make_map()

        result = transport_grain("nonexist_a", "nonexist_b", 100, gs, game_map)
        assert result["success"] is False

    def test_land_transport_loss(self):
        """Land transport has 5% loss per tile."""
        city_a = _make_city(city_id="city_a", grain_stock=10000)
        city_b = _make_city(city_id="city_b", grain_stock=0)
        gs = _make_game_state(
            cities={"city_a": city_a, "city_b": city_b},
        )
        game_map = _make_map()

        result = transport_grain("city_a", "city_b", 1000, gs, game_map, mode="land")

        # Distance from city_a to city_b is 3 tiles
        # Loss = 1000 * 3 * 0.05 = 150
        assert result["success"] is True
        assert result["lost_amount"] == 150
        assert result["delivered_amount"] == 850

    def test_water_transport_less_loss(self):
        """Water transport has 3% loss per tile."""
        city_a = _make_city(city_id="city_a", grain_stock=10000)
        city_b = _make_city(city_id="city_b", grain_stock=0)
        gs = _make_game_state(
            cities={"city_a": city_a, "city_b": city_b},
        )
        game_map = _make_map()

        result = transport_grain("city_a", "city_b", 1000, gs, game_map, mode="water")

        # Distance = 3, loss_per_tile = 0.03
        # Loss = 1000 * 3 * 0.03 = 90
        assert result["success"] is True
        assert result["lost_amount"] == 90
        assert result["delivered_amount"] == 910

    def test_army_mode_no_loss(self):
        """Army mode has 0% loss per tile."""
        city_a = _make_city(city_id="city_a", grain_stock=10000)
        city_b = _make_city(city_id="city_b", grain_stock=0)
        gs = _make_game_state(
            cities={"city_a": city_a, "city_b": city_b},
        )
        game_map = _make_map()

        result = transport_grain("city_a", "city_b", 1000, gs, game_map, mode="army")

        assert result["success"] is True
        assert result["lost_amount"] == 0
        assert result["delivered_amount"] == 1000

    def test_zero_amount(self):
        city_a = _make_city(city_id="city_a", grain_stock=1000)
        city_b = _make_city(city_id="city_b", grain_stock=0)
        gs = _make_game_state(
            cities={"city_a": city_a, "city_b": city_b},
        )
        game_map = _make_map()

        result = transport_grain("city_a", "city_b", 0, gs, game_map)
        assert result["success"] is False

    def test_multi_hop_transport(self):
        """Transport across multiple hops (city_a -> city_b -> city_c)."""
        city_a = _make_city(city_id="city_a", grain_stock=10000)
        city_c = _make_city(city_id="city_c", grain_stock=0)
        gs = _make_game_state(
            cities={"city_a": city_a, "city_c": city_c},
        )
        game_map = _make_map()

        # city_a -> city_c: path is city_a -> city_b -> city_c
        # distance = 3 + 5 = 8 tiles
        result = transport_grain("city_a", "city_c", 1000, gs, game_map, mode="land")

        assert result["success"] is True
        # Loss = 1000 * 8 * 0.05 = 400
        assert result["lost_amount"] == 400
        assert result["delivered_amount"] == 600


# ---------------------------------------------------------------------------
# Test: season helpers (integration)
# ---------------------------------------------------------------------------


class TestSeasonIntegration:
    def test_season_rotation(self):
        """Seasons cycle every 4 turns."""
        assert get_season(1) == "spring"
        assert get_season(2) == "summer"
        assert get_season(3) == "autumn"
        assert get_season(4) == "winter"
        assert get_season(5) == "spring"
        assert get_season(8) == "winter"

    def test_season_factors_affect_income(self):
        city = _make_city(prosperity=5)
        incomes = {}
        for turn in range(1, 5):
            gs = _make_game_state(turn=turn)
            gold, grain = calculate_city_income(city, gs)
            incomes[get_season(turn)] = (gold, grain)

        # Autumn has best grain
        assert incomes["autumn"][1] == max(g for _, g in incomes.values())
        # Winter has worst gold and grain
        assert incomes["winter"][0] == min(g for g, _ in incomes.values())
