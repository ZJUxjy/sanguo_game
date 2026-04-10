"""Tests for sanguo_game.engine.validator."""

from __future__ import annotations

import pytest

from sanguo_game.config import (
    BUILDING_PROJECTS,
    MAX_FIELD_ARMIES,
    RECRUIT_GOLD_PER_SOLDIER,
)
from sanguo_game.engine.game_state import (
    Army,
    ArmyStatus,
    BattleType,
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
from sanguo_game.engine.validator import (
    ValidationResult,
    validate_action_points,
    validate_army_has_general,
    validate_army_ownership,
    validate_army_position,
    validate_army_status,
    validate_building_project,
    validate_city_not_besieged,
    validate_city_ownership,
    validate_develop,
    validate_diplomacy_state,
    validate_general_available,
    validate_general_in_city,
    validate_march,
    validate_not_at_war,
    validate_recruit,
    validate_resources,
    validate_siege,
    validate_troop_limit,
)


# ---------------------------------------------------------------------------
# Helpers / Fixtures
# ---------------------------------------------------------------------------


def _make_troops(
    recruit: int = 0, regular: int = 0, veteran: int = 0, elite: int = 0,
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
        charisma=50,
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
    status: ArmyStatus = ArmyStatus.FIELD,
    grain: int = 100,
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
    grain_stock: int = 500,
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
        grain_stock=grain_stock,
    )


def _make_faction(
    faction_id: str = "faction_1",
    name: str = "Test Faction 1",
    capital: str | None = "city_a",
    gold: int = 10_000,
    ap_lord: int = 2,
) -> FactionState:
    return FactionState(
        id=faction_id,
        name=name,
        lord=f"Lord {faction_id}",
        capital=capital,
        gold=gold,
        action_points={"lord": ap_lord},
    )


def _make_game_state(**overrides) -> GameState:
    """Build a minimal GameState for validator tests."""
    faction_1 = overrides.pop("faction_1", _make_faction("faction_1"))
    faction_2 = overrides.pop("faction_2", _make_faction("faction_2", name="Test Faction 2", capital="city_b"))
    city_a = overrides.pop("city_a", _make_city("city_a", owner="faction_1"))
    city_b = overrides.pop("city_b", _make_city("city_b", name="Test City B", owner="faction_2"))
    gen_1 = overrides.pop("gen_1", _make_general("gen_1"))
    army_1 = overrides.pop("army_1", _make_army("army_1", generals=["gen_1"]))

    generals = {gen_1.id: gen_1}
    armies = {army_1.id: army_1}
    cities = {city_a.id: city_a, city_b.id: city_b}
    factions = {faction_1.id: faction_1, faction_2.id: faction_2}

    return GameState(
        turn=1,
        phase=TurnPhase.FIRST_HALF_ACTION,
        cities=cities,
        factions=factions,
        generals=generals,
        armies=armies,
    )


# ===========================================================================
# Test: ValidationResult
# ===========================================================================


class TestValidationResult:
    def test_ok_result(self) -> None:
        r = ValidationResult(valid=True, reason="")
        assert r.valid is True
        assert r.reason == ""

    def test_fail_result(self) -> None:
        r = ValidationResult(valid=False, reason="not enough gold")
        assert r.valid is False
        assert r.reason == "not enough gold"


# ===========================================================================
# Test: validate_action_points
# ===========================================================================


class TestValidateActionPoints:
    def test_has_enough_ap(self) -> None:
        gs = _make_game_state()
        result = validate_action_points("faction_1", "lord", 2, gs)
        assert result.valid is True

    def test_not_enough_ap(self) -> None:
        gs = _make_game_state()
        result = validate_action_points("faction_1", "lord", 3, gs)
        assert result.valid is False
        assert "Not enough AP" in result.reason

    def test_unknown_faction(self) -> None:
        gs = _make_game_state()
        result = validate_action_points("nonexistent", "lord", 1, gs)
        assert result.valid is False
        assert "not found" in result.reason

    def test_general_ap(self) -> None:
        gs = _make_game_state()
        gs.factions["faction_1"].action_points["gen_1"] = 1
        result = validate_action_points("faction_1", "gen_1", 1, gs)
        assert result.valid is True

    def test_zero_ap_needed(self) -> None:
        gs = _make_game_state()
        result = validate_action_points("faction_1", "lord", 0, gs)
        assert result.valid is True


# ===========================================================================
# Test: validate_resources
# ===========================================================================


class TestValidateResources:
    def test_has_enough_resources(self) -> None:
        gs = _make_game_state()
        result = validate_resources("faction_1", 5000, 0, gs)
        assert result.valid is True

    def test_not_enough_gold(self) -> None:
        gs = _make_game_state(faction_1=_make_faction(gold=100))
        result = validate_resources("faction_1", 500, 0, gs)
        assert result.valid is False
        assert "Not enough gold" in result.reason

    def test_not_enough_grain(self) -> None:
        gs = _make_game_state(city_a=_make_city(grain_stock=50))
        result = validate_resources("faction_1", 0, 100, gs)
        assert result.valid is False
        assert "Not enough grain" in result.reason

    def test_zero_resources_needed(self) -> None:
        gs = _make_game_state()
        result = validate_resources("faction_1", 0, 0, gs)
        assert result.valid is True

    def test_unknown_faction(self) -> None:
        gs = _make_game_state()
        result = validate_resources("nonexistent", 100, 0, gs)
        assert result.valid is False

    def test_exact_gold(self) -> None:
        gs = _make_game_state(faction_1=_make_faction(gold=500))
        result = validate_resources("faction_1", 500, 0, gs)
        assert result.valid is True

    def test_exact_grain(self) -> None:
        gs = _make_game_state(city_a=_make_city(grain_stock=100))
        result = validate_resources("faction_1", 0, 100, gs)
        assert result.valid is True


# ===========================================================================
# Test: validate_army_position
# ===========================================================================


class TestValidateArmyPosition:
    def test_correct_position(self) -> None:
        gs = _make_game_state()
        result = validate_army_position("army_1", "city_a", gs)
        assert result.valid is True

    def test_wrong_position(self) -> None:
        gs = _make_game_state()
        result = validate_army_position("army_1", "city_b", gs)
        assert result.valid is False
        assert "not at required location" in result.reason

    def test_unknown_army(self) -> None:
        gs = _make_game_state()
        result = validate_army_position("nonexistent", "city_a", gs)
        assert result.valid is False
        assert "not found" in result.reason


# ===========================================================================
# Test: validate_army_has_general
# ===========================================================================


class TestValidateArmyHasGeneral:
    def test_has_general(self) -> None:
        gs = _make_game_state()
        result = validate_army_has_general("army_1", gs)
        assert result.valid is True

    def test_no_general_field_army(self) -> None:
        gs = _make_game_state(army_1=_make_army("army_1", generals=[]))
        result = validate_army_has_general("army_1", gs)
        assert result.valid is False
        assert "no assigned general" in result.reason

    def test_no_general_garrison_excused(self) -> None:
        gs = _make_game_state(
            army_1=_make_army("army_1", generals=[], status=ArmyStatus.GARRISON),
        )
        result = validate_army_has_general("army_1", gs)
        assert result.valid is True

    def test_unknown_army(self) -> None:
        gs = _make_game_state()
        result = validate_army_has_general("nonexistent", gs)
        assert result.valid is False


# ===========================================================================
# Test: validate_army_status
# ===========================================================================


class TestValidateArmyStatus:
    def test_correct_status(self) -> None:
        gs = _make_game_state(army_1=_make_army("army_1", status=ArmyStatus.FIELD))
        result = validate_army_status("army_1", ArmyStatus.FIELD, gs)
        assert result.valid is True

    def test_wrong_status(self) -> None:
        gs = _make_game_state(army_1=_make_army("army_1", status=ArmyStatus.FIELD))
        result = validate_army_status("army_1", ArmyStatus.GARRISON, gs)
        assert result.valid is False
        assert "status is" in result.reason

    def test_marching_blocked_with_none(self) -> None:
        gs = _make_game_state(
            army_1=_make_army("army_1", status=ArmyStatus.MARCHING),
        )
        result = validate_army_status("army_1", None, gs)
        assert result.valid is False
        assert "marching" in result.reason

    def test_non_marching_ok_with_none(self) -> None:
        gs = _make_game_state(army_1=_make_army("army_1", status=ArmyStatus.FIELD))
        result = validate_army_status("army_1", None, gs)
        assert result.valid is True

    def test_unknown_army(self) -> None:
        gs = _make_game_state()
        result = validate_army_status("nonexistent", ArmyStatus.FIELD, gs)
        assert result.valid is False


# ===========================================================================
# Test: validate_army_ownership
# ===========================================================================


class TestValidateArmyOwnership:
    def test_correct_owner(self) -> None:
        gs = _make_game_state()
        result = validate_army_ownership("army_1", "faction_1", gs)
        assert result.valid is True

    def test_wrong_owner(self) -> None:
        gs = _make_game_state()
        result = validate_army_ownership("army_1", "faction_2", gs)
        assert result.valid is False
        assert "belongs to" in result.reason

    def test_unknown_army(self) -> None:
        gs = _make_game_state()
        result = validate_army_ownership("nonexistent", "faction_1", gs)
        assert result.valid is False


# ===========================================================================
# Test: validate_city_ownership
# ===========================================================================


class TestValidateCityOwnership:
    def test_correct_owner(self) -> None:
        gs = _make_game_state()
        result = validate_city_ownership("city_a", "faction_1", gs)
        assert result.valid is True

    def test_wrong_owner(self) -> None:
        gs = _make_game_state()
        result = validate_city_ownership("city_a", "faction_2", gs)
        assert result.valid is False
        assert "owned by" in result.reason

    def test_unowned_city(self) -> None:
        gs = _make_game_state(city_a=_make_city(owner=None))
        result = validate_city_ownership("city_a", "faction_1", gs)
        assert result.valid is False

    def test_unknown_city(self) -> None:
        gs = _make_game_state()
        result = validate_city_ownership("nonexistent", "faction_1", gs)
        assert result.valid is False


# ===========================================================================
# Test: validate_city_not_besieged
# ===========================================================================


class TestValidateCityNotBesieged:
    def test_not_besieged(self) -> None:
        gs = _make_game_state()
        result = validate_city_not_besieged("city_a", gs)
        assert result.valid is True

    def test_besieged_by_enemy(self) -> None:
        gs = _make_game_state()
        siege_army = _make_army(
            "siege_army", faction="faction_2",
            position="city_a", status=ArmyStatus.SIEGING,
        )
        gs.armies["siege_army"] = siege_army
        result = validate_city_not_besieged("city_a", gs)
        assert result.valid is False
        assert "under siege" in result.reason

    def test_own_army_sieging_does_not_count(self) -> None:
        """An army sieging its own faction's city should not block it."""
        gs = _make_game_state()
        own_siege_army = _make_army(
            "own_siege", faction="faction_1",
            position="city_a", status=ArmyStatus.SIEGING,
        )
        gs.armies["own_siege"] = own_siege_army
        result = validate_city_not_besieged("city_a", gs)
        assert result.valid is True

    def test_unknown_city(self) -> None:
        gs = _make_game_state()
        result = validate_city_not_besieged("nonexistent", gs)
        assert result.valid is False


# ===========================================================================
# Test: validate_general_available
# ===========================================================================


class TestValidateGeneralAvailable:
    def test_available_general(self) -> None:
        gs = _make_game_state()
        result = validate_general_available("gen_1", gs)
        # gen_1 is assigned to army_1 by default in helper
        # Let's make an unassigned one
        gs.generals["gen_free"] = _make_general("gen_free", assigned_army=None)
        result = validate_general_available("gen_free", gs)
        assert result.valid is True

    def test_captured_general(self) -> None:
        gs = _make_game_state()
        gs.generals["gen_cap"] = _make_general("gen_cap", is_captured=True)
        result = validate_general_available("gen_cap", gs)
        assert result.valid is False
        assert "captured" in result.reason

    def test_assigned_general(self) -> None:
        gs = _make_game_state()
        gs.generals["gen_busy"] = _make_general("gen_busy", assigned_army="army_1")
        result = validate_general_available("gen_busy", gs)
        assert result.valid is False
        assert "already assigned" in result.reason

    def test_unknown_general(self) -> None:
        gs = _make_game_state()
        result = validate_general_available("nonexistent", gs)
        assert result.valid is False


# ===========================================================================
# Test: validate_general_in_city
# ===========================================================================


class TestValidateGeneralInCity:
    def test_general_in_correct_city(self) -> None:
        gs = _make_game_state()
        result = validate_general_in_city("gen_1", "city_a", gs)
        assert result.valid is True

    def test_general_in_wrong_city(self) -> None:
        gs = _make_game_state()
        result = validate_general_in_city("gen_1", "city_b", gs)
        assert result.valid is False
        assert "not" in result.reason

    def test_unknown_general(self) -> None:
        gs = _make_game_state()
        result = validate_general_in_city("nonexistent", "city_a", gs)
        assert result.valid is False


# ===========================================================================
# Test: validate_diplomacy_state
# ===========================================================================


class TestValidateDiplomacyState:
    def test_correct_neutral(self) -> None:
        gs = _make_game_state()
        result = validate_diplomacy_state(
            "faction_1", "faction_2", DiplomacyRelation.NEUTRAL, gs,
        )
        assert result.valid is True

    def test_wrong_relation(self) -> None:
        gs = _make_game_state()
        result = validate_diplomacy_state(
            "faction_1", "faction_2", DiplomacyRelation.ALLIED, gs,
        )
        assert result.valid is False
        assert "expected" in result.reason

    def test_at_war(self) -> None:
        gs = _make_game_state()
        key = gs._diplomacy_key("faction_1", "faction_2")
        gs.diplomacy[key] = DiplomacyState(
            faction_a="faction_1", faction_b="faction_2",
            relation=DiplomacyRelation.AT_WAR,
        )
        result = validate_diplomacy_state(
            "faction_1", "faction_2", DiplomacyRelation.AT_WAR, gs,
        )
        assert result.valid is True


# ===========================================================================
# Test: validate_not_at_war
# ===========================================================================


class TestValidateNotAtWar:
    def test_not_at_war(self) -> None:
        gs = _make_game_state()
        result = validate_not_at_war("faction_1", "faction_2", gs)
        assert result.valid is True

    def test_at_war_fails(self) -> None:
        gs = _make_game_state()
        key = gs._diplomacy_key("faction_1", "faction_2")
        gs.diplomacy[key] = DiplomacyState(
            faction_a="faction_1", faction_b="faction_2",
            relation=DiplomacyRelation.AT_WAR,
        )
        result = validate_not_at_war("faction_1", "faction_2", gs)
        assert result.valid is False
        assert "at war" in result.reason


# ===========================================================================
# Test: validate_troop_limit
# ===========================================================================


class TestValidateTroopLimit:
    def test_under_limit(self) -> None:
        gs = _make_game_state(army_1=_make_army("army_1", status=ArmyStatus.FIELD))
        result = validate_troop_limit("faction_1", gs)
        assert result.valid is True

    def test_at_limit(self) -> None:
        gs = _make_game_state(army_1=_make_army("army_1", status=ArmyStatus.FIELD))
        # Add armies to reach the limit
        for i in range(1, MAX_FIELD_ARMIES):
            gs.armies[f"army_extra_{i}"] = _make_army(
                f"army_extra_{i}", status=ArmyStatus.FIELD,
            )
        result = validate_troop_limit("faction_1", gs)
        assert result.valid is False
        assert "field army limit" in result.reason

    def test_garrison_does_not_count(self) -> None:
        gs = _make_game_state(army_1=_make_army("army_1", status=ArmyStatus.GARRISON))
        # Add field armies just under the limit
        for i in range(MAX_FIELD_ARMIES - 1):
            gs.armies[f"field_{i}"] = _make_army(
                f"field_{i}", status=ArmyStatus.FIELD,
            )
        result = validate_troop_limit("faction_1", gs)
        assert result.valid is True

    def test_exactly_at_limit(self) -> None:
        gs = _make_game_state(army_1=_make_army("army_1", status=ArmyStatus.FIELD))
        # army_1 is 1 field army, add (MAX_FIELD_ARMIES - 1) more to reach exactly the limit
        for i in range(MAX_FIELD_ARMIES - 1):
            gs.armies[f"field_{i}"] = _make_army(
                f"field_{i}", status=ArmyStatus.FIELD,
            )
        # Now we have exactly MAX_FIELD_ARMIES field armies
        result = validate_troop_limit("faction_1", gs)
        assert result.valid is False


# ===========================================================================
# Test: validate_building_project
# ===========================================================================


class TestValidateBuildingProject:
    def test_no_active_project(self) -> None:
        gs = _make_game_state()
        result = validate_building_project("city_a", "wall", gs)
        assert result.valid is True

    def test_active_project_exists(self) -> None:
        gs = _make_game_state()
        gs.cities["city_a"].active_projects.append(
            BuildingProject(
                building_type=BuildingType.WALL,
                target_level=2,
                turns_remaining=3,
                investment=10000,
            ),
        )
        result = validate_building_project("city_a", "wall", gs)
        assert result.valid is False
        assert "already has an active" in result.reason

    def test_different_project_type_ok(self) -> None:
        gs = _make_game_state()
        gs.cities["city_a"].active_projects.append(
            BuildingProject(
                building_type=BuildingType.FARM,
                target_level=2,
                turns_remaining=3,
                investment=10000,
            ),
        )
        result = validate_building_project("city_a", "wall", gs)
        assert result.valid is True

    def test_unknown_city(self) -> None:
        gs = _make_game_state()
        result = validate_building_project("nonexistent", "wall", gs)
        assert result.valid is False


# ===========================================================================
# Test: validate_march (composite)
# ===========================================================================


class TestValidateMarch:
    def test_valid_march(self) -> None:
        gs = _make_game_state()
        result = validate_march("army_1", "city_b", "faction_1", gs)
        assert result.valid is True

    def test_wrong_ownership(self) -> None:
        gs = _make_game_state()
        result = validate_march("army_1", "city_b", "faction_2", gs)
        assert result.valid is False
        assert "belongs to" in result.reason

    def test_no_general(self) -> None:
        gs = _make_game_state(army_1=_make_army("army_1", generals=[]))
        result = validate_march("army_1", "city_b", "faction_1", gs)
        assert result.valid is False
        assert "no assigned general" in result.reason

    def test_already_marching(self) -> None:
        gs = _make_game_state(
            army_1=_make_army("army_1", status=ArmyStatus.MARCHING, generals=["gen_1"]),
        )
        result = validate_march("army_1", "city_b", "faction_1", gs)
        assert result.valid is False
        assert "marching" in result.reason

    def test_no_lord_ap(self) -> None:
        gs = _make_game_state(faction_1=_make_faction(ap_lord=0))
        result = validate_march("army_1", "city_b", "faction_1", gs)
        assert result.valid is False
        assert "Not enough AP" in result.reason

    def test_target_not_found(self) -> None:
        gs = _make_game_state()
        result = validate_march("army_1", "nonexistent", "faction_1", gs)
        assert result.valid is False
        assert "not found" in result.reason

    def test_garrison_army_no_general_passes(self) -> None:
        """Garrison armies are excused from the general requirement."""
        gs = _make_game_state(
            army_1=_make_army(
                "army_1", generals=[], status=ArmyStatus.GARRISON,
            ),
        )
        result = validate_march("army_1", "city_b", "faction_1", gs)
        # Garrison passes general check, but then fails on status check
        # because garrison is not marching and has no other restriction
        # Actually, garrison status is not FIELD so validate_army_status(None)
        # passes because garrison != marching. But the real question is:
        # Should a garrison army be allowed to march? The status check
        # only blocks marching armies, so this would pass.
        # This is acceptable since the march system itself handles garrison->field
        assert result.valid is True


# ===========================================================================
# Test: validate_siege (composite)
# ===========================================================================


class TestValidateSiege:
    def test_valid_siege_assault(self) -> None:
        gs = _make_game_state()
        # Move army to enemy city
        gs.armies["army_1"].position = "city_b"
        result = validate_siege("army_1", "city_b", "assault", "faction_1", gs)
        assert result.valid is True

    def test_valid_siege_siege_tactics(self) -> None:
        gs = _make_game_state()
        gs.armies["army_1"].position = "city_b"
        result = validate_siege("army_1", "city_b", "siege", "faction_1", gs)
        assert result.valid is True

    def test_valid_siege_surrender(self) -> None:
        gs = _make_game_state()
        gs.armies["army_1"].position = "city_b"
        result = validate_siege("army_1", "city_b", "surrender", "faction_1", gs)
        assert result.valid is True

    def test_own_city_cannot_be_sieged(self) -> None:
        gs = _make_game_state()
        result = validate_siege("army_1", "city_a", "assault", "faction_1", gs)
        assert result.valid is False
        assert "already owned" in result.reason

    def test_no_general(self) -> None:
        gs = _make_game_state(army_1=_make_army("army_1", generals=[]))
        result = validate_siege("army_1", "city_b", "assault", "faction_1", gs)
        assert result.valid is False
        assert "no assigned general" in result.reason

    def test_invalid_tactics(self) -> None:
        gs = _make_game_state()
        gs.armies["army_1"].position = "city_b"
        result = validate_siege("army_1", "city_b", "invalid_tactic", "faction_1", gs)
        assert result.valid is False
        assert "Invalid siege tactics" in result.reason

    def test_target_not_found(self) -> None:
        gs = _make_game_state()
        result = validate_siege("army_1", "nonexistent", "assault", "faction_1", gs)
        assert result.valid is False
        assert "not found" in result.reason

    def test_unowned_city_cannot_be_sieged(self) -> None:
        gs = _make_game_state(city_b=_make_city("city_b", owner=None))
        result = validate_siege("army_1", "city_b", "assault", "faction_1", gs)
        assert result.valid is False
        assert "unowned" in result.reason

    def test_no_lord_ap(self) -> None:
        gs = _make_game_state(faction_1=_make_faction(ap_lord=0))
        gs.armies["army_1"].position = "city_b"
        result = validate_siege("army_1", "city_b", "assault", "faction_1", gs)
        assert result.valid is False
        assert "Not enough AP" in result.reason


# ===========================================================================
# Test: validate_recruit (composite)
# ===========================================================================


class TestValidateRecruit:
    def test_valid_recruit(self) -> None:
        gs = _make_game_state(
            gen_1=_make_general("gen_1", assigned_army=None),
        )
        gs.factions["faction_1"].action_points["gen_1"] = 1
        result = validate_recruit("city_a", "gen_1", 100, "faction_1", gs)
        assert result.valid is True

    def test_wrong_city_owner(self) -> None:
        gs = _make_game_state()
        result = validate_recruit("city_b", "gen_1", 100, "faction_1", gs)
        assert result.valid is False
        assert "owned by" in result.reason

    def test_general_not_in_city(self) -> None:
        gs = _make_game_state(
            gen_1=_make_general("gen_1", location="city_b", assigned_army=None),
        )
        gs.factions["faction_1"].action_points["gen_1"] = 1
        result = validate_recruit("city_a", "gen_1", 100, "faction_1", gs)
        assert result.valid is False

    def test_general_captured(self) -> None:
        gs = _make_game_state(
            gen_1=_make_general("gen_1", is_captured=True),
        )
        gs.factions["faction_1"].action_points["gen_1"] = 1
        result = validate_recruit("city_a", "gen_1", 100, "faction_1", gs)
        assert result.valid is False
        assert "captured" in result.reason

    def test_general_already_assigned(self) -> None:
        gs = _make_game_state(
            gen_1=_make_general("gen_1", assigned_army="army_1"),
        )
        gs.factions["faction_1"].action_points["gen_1"] = 1
        result = validate_recruit("city_a", "gen_1", 100, "faction_1", gs)
        assert result.valid is False
        assert "already assigned" in result.reason

    def test_not_enough_gold(self) -> None:
        gs = _make_game_state(
            faction_1=_make_faction(gold=50),
            gen_1=_make_general("gen_1", assigned_army=None),
        )
        gs.factions["faction_1"].action_points["gen_1"] = 1
        result = validate_recruit("city_a", "gen_1", 100, "faction_1", gs)
        # 100 * RECRUIT_GOLD_PER_SOLDIER (10) = 1000 gold needed, only 50
        assert result.valid is False
        assert "Not enough gold" in result.reason

    def test_zero_amount(self) -> None:
        gs = _make_game_state(
            gen_1=_make_general("gen_1", assigned_army=None),
        )
        gs.factions["faction_1"].action_points["gen_1"] = 1
        result = validate_recruit("city_a", "gen_1", 0, "faction_1", gs)
        assert result.valid is False
        assert "must be positive" in result.reason

    def test_negative_amount(self) -> None:
        gs = _make_game_state(
            gen_1=_make_general("gen_1", assigned_army=None),
        )
        gs.factions["faction_1"].action_points["gen_1"] = 1
        result = validate_recruit("city_a", "gen_1", -100, "faction_1", gs)
        assert result.valid is False
        assert "must be positive" in result.reason

    def test_no_general_ap(self) -> None:
        gs = _make_game_state(
            gen_1=_make_general("gen_1", assigned_army=None),
        )
        # No general AP set
        result = validate_recruit("city_a", "gen_1", 100, "faction_1", gs)
        assert result.valid is False
        assert "Not enough AP" in result.reason

    def test_city_besieged(self) -> None:
        gs = _make_game_state(
            gen_1=_make_general("gen_1", assigned_army=None),
        )
        gs.factions["faction_1"].action_points["gen_1"] = 1
        siege_army = _make_army(
            "siege_army", faction="faction_2",
            position="city_a", status=ArmyStatus.SIEGING,
        )
        gs.armies["siege_army"] = siege_army
        result = validate_recruit("city_a", "gen_1", 100, "faction_1", gs)
        assert result.valid is False
        assert "under siege" in result.reason

    def test_exact_gold(self) -> None:
        amount = 100
        gold_needed = amount * RECRUIT_GOLD_PER_SOLDIER
        gs = _make_game_state(
            faction_1=_make_faction(gold=gold_needed),
            gen_1=_make_general("gen_1", assigned_army=None),
        )
        gs.factions["faction_1"].action_points["gen_1"] = 1
        result = validate_recruit("city_a", "gen_1", amount, "faction_1", gs)
        assert result.valid is True


# ===========================================================================
# Test: validate_develop (composite)
# ===========================================================================


class TestValidateDevelop:
    def test_valid_develop(self) -> None:
        gs = _make_game_state(
            gen_1=_make_general("gen_1", assigned_army=None),
        )
        gs.factions["faction_1"].action_points["gen_1"] = 1
        result = validate_develop(
            "city_a", "wall", 10_000, "gen_1", "faction_1", gs,
        )
        assert result.valid is True

    def test_wrong_city_owner(self) -> None:
        gs = _make_game_state(
            gen_1=_make_general("gen_1", assigned_army=None, location="city_b"),
        )
        gs.factions["faction_1"].action_points["gen_1"] = 1
        result = validate_develop(
            "city_b", "wall", 10_000, "gen_1", "faction_1", gs,
        )
        assert result.valid is False
        assert "owned by" in result.reason

    def test_general_not_in_city(self) -> None:
        gs = _make_game_state(
            gen_1=_make_general("gen_1", location="city_b", assigned_army=None),
        )
        gs.factions["faction_1"].action_points["gen_1"] = 1
        result = validate_develop(
            "city_a", "wall", 10_000, "gen_1", "faction_1", gs,
        )
        assert result.valid is False

    def test_general_captured(self) -> None:
        gs = _make_game_state(
            gen_1=_make_general("gen_1", is_captured=True),
        )
        gs.factions["faction_1"].action_points["gen_1"] = 1
        result = validate_develop(
            "city_a", "wall", 10_000, "gen_1", "faction_1", gs,
        )
        assert result.valid is False
        assert "captured" in result.reason

    def test_active_project_exists(self) -> None:
        gs = _make_game_state(
            gen_1=_make_general("gen_1", assigned_army=None),
        )
        gs.factions["faction_1"].action_points["gen_1"] = 1
        gs.cities["city_a"].active_projects.append(
            BuildingProject(
                building_type=BuildingType.WALL,
                target_level=2,
                turns_remaining=3,
                investment=10_000,
            ),
        )
        result = validate_develop(
            "city_a", "wall", 10_000, "gen_1", "faction_1", gs,
        )
        assert result.valid is False
        assert "already has an active" in result.reason

    def test_investment_too_low(self) -> None:
        gs = _make_game_state(
            gen_1=_make_general("gen_1", assigned_army=None),
        )
        gs.factions["faction_1"].action_points["gen_1"] = 1
        result = validate_develop(
            "city_a", "wall", 1_000, "gen_1", "faction_1", gs,
        )
        assert result.valid is False
        assert "outside cost range" in result.reason

    def test_investment_too_high(self) -> None:
        gs = _make_game_state(
            gen_1=_make_general("gen_1", assigned_army=None),
        )
        gs.factions["faction_1"].action_points["gen_1"] = 1
        result = validate_develop(
            "city_a", "wall", 50_000, "gen_1", "faction_1", gs,
        )
        assert result.valid is False
        assert "outside cost range" in result.reason

    def test_not_enough_gold(self) -> None:
        gs = _make_game_state(
            faction_1=_make_faction(gold=100),
            gen_1=_make_general("gen_1", assigned_army=None),
        )
        gs.factions["faction_1"].action_points["gen_1"] = 1
        result = validate_develop(
            "city_a", "wall", 10_000, "gen_1", "faction_1", gs,
        )
        assert result.valid is False
        assert "Not enough gold" in result.reason

    def test_building_at_max_level(self) -> None:
        gs = _make_game_state(
            gen_1=_make_general("gen_1", assigned_army=None),
            city_a=_make_city(wall_level=5),
        )
        gs.factions["faction_1"].action_points["gen_1"] = 1
        result = validate_develop(
            "city_a", "wall", 10_000, "gen_1", "faction_1", gs,
        )
        assert result.valid is False
        assert "max level" in result.reason

    def test_invalid_building_type(self) -> None:
        gs = _make_game_state(
            gen_1=_make_general("gen_1", assigned_army=None),
        )
        gs.factions["faction_1"].action_points["gen_1"] = 1
        result = validate_develop(
            "city_a", "invalid_building", 10_000, "gen_1", "faction_1", gs,
        )
        assert result.valid is False
        assert "Unknown building type" in result.reason

    def test_city_besieged(self) -> None:
        gs = _make_game_state(
            gen_1=_make_general("gen_1", assigned_army=None),
        )
        gs.factions["faction_1"].action_points["gen_1"] = 1
        siege_army = _make_army(
            "siege_army", faction="faction_2",
            position="city_a", status=ArmyStatus.SIEGING,
        )
        gs.armies["siege_army"] = siege_army
        result = validate_develop(
            "city_a", "wall", 10_000, "gen_1", "faction_1", gs,
        )
        assert result.valid is False
        assert "under siege" in result.reason

    def test_different_building_type_ok_with_active_project(self) -> None:
        gs = _make_game_state(
            gen_1=_make_general("gen_1", assigned_army=None),
        )
        gs.factions["faction_1"].action_points["gen_1"] = 1
        gs.cities["city_a"].active_projects.append(
            BuildingProject(
                building_type=BuildingType.WALL,
                target_level=2,
                turns_remaining=3,
                investment=10_000,
            ),
        )
        result = validate_develop(
            "city_a", "farm", 10_000, "gen_1", "faction_1", gs,
        )
        assert result.valid is True

    def test_no_general_ap(self) -> None:
        gs = _make_game_state(
            gen_1=_make_general("gen_1", assigned_army=None),
        )
        # No general AP set
        result = validate_develop(
            "city_a", "wall", 10_000, "gen_1", "faction_1", gs,
        )
        assert result.valid is False
        assert "Not enough AP" in result.reason

    def test_building_not_at_max_level_ok(self) -> None:
        gs = _make_game_state(
            gen_1=_make_general("gen_1", assigned_army=None),
            city_a=_make_city(wall_level=3),
        )
        gs.factions["faction_1"].action_points["gen_1"] = 1
        result = validate_develop(
            "city_a", "wall", 10_000, "gen_1", "faction_1", gs,
        )
        assert result.valid is True
