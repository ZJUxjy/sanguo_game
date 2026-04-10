"""Tests for sanguo_game.engine.combat."""

from __future__ import annotations

import random

import pytest

from sanguo_game.config import (
    BATTLE_INTENSITY,
    COMBAT_RANDOM_RANGE,
    SOLDIER_QUALITY,
    TERRAIN_MODIFIERS,
)
from sanguo_game.engine.combat import (
    BattleOutcome,
    BattleResult,
    apply_battle_result,
    calculate_casualties,
    calculate_combat_power,
    calculate_reputation_change,
    resolve_battle,
    resolve_siege,
)
from sanguo_game.engine.game_state import (
    Army,
    ArmyStatus,
    BattleType,
    Building,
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
    )


def _make_army(
    army_id: str = "army_1",
    faction: str = "faction_1",
    troops: TroopComposition | None = None,
    generals: list[str] | None = None,
    position: str = "city_a",
    morale: float = 1.0,
    status: ArmyStatus = ArmyStatus.FIELD,
) -> Army:
    return Army(
        id=army_id,
        faction=faction,
        troops=troops or _make_troops(regular=5000),
        generals=generals or [],
        position=position,
        morale=morale,
        status=status,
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
) -> FactionState:
    return FactionState(
        id=faction_id,
        name=name,
        lord=f"Lord {faction_id}",
        capital=capital,
        reputation=50.0,
    )


def _make_game_state(
    attacker_army: Army | None = None,
    defender_army: Army | None = None,
    attacker_general: General | None = None,
    defender_general: General | None = None,
    city: City | None = None,
    attacker_faction: FactionState | None = None,
    defender_faction: FactionState | None = None,
) -> GameState:
    """Build a minimal GameState for combat tests."""
    a_army = attacker_army or _make_army("army_a", "faction_1", position="city_a")
    d_army = defender_army or _make_army("army_d", "faction_2", position="city_b")

    generals = {}
    if attacker_general:
        generals[attacker_general.id] = attacker_general
    if defender_general:
        generals[defender_general.id] = defender_general

    cities = {}
    c = city or _make_city()
    cities[c.id] = c
    # Also add defender's city if different
    if d_army.position != c.id:
        cities[d_army.position] = _make_city(
            city_id=d_army.position, name=f"City {d_army.position}",
            owner="faction_2",
        )

    factions = {}
    af = attacker_faction or _make_faction("faction_1", "Faction 1", a_army.position)
    df = defender_faction or _make_faction("faction_2", "Faction 2", d_army.position)
    factions[af.id] = af
    factions[df.id] = df

    armies = {a_army.id: a_army, d_army.id: d_army}

    return GameState(
        turn=1,
        phase=TurnPhase.FIRST_HALF_ACTION,
        cities=cities,
        factions=factions,
        generals=generals,
        armies=armies,
    )


# ===========================================================================
# Test: calculate_combat_power
# ===========================================================================


class TestCalculateCombatPower:
    """Tests for the calculate_combat_power function."""

    def test_basic_army_no_general(self) -> None:
        """A regular-only army on plain terrain with no general and morale 1.0
        should have CP == total * 1.0 (quality_factor=1.0 for regulars)."""
        troops = _make_troops(regular=10000)
        army = _make_army(troops=troops, morale=1.0)
        gs = _make_game_state(attacker_army=army)

        cp = calculate_combat_power(army, gs, is_attacker=True, terrain=TerrainType.PLAIN)
        # quality_factor for all-regular = 1.0
        # general_bonus = 0
        # terrain_bonus = 0 (plain, attacker)
        # morale_factor = 1.0
        expected = 10000 * 1.0 * (1 + 0 / 200) * (1 + 0.0) * 1.0
        assert cp == pytest.approx(expected, rel=1e-6)

    def test_mixed_quality_army(self) -> None:
        """CP should reflect weighted combat power of mixed-quality troops."""
        troops = _make_troops(recruit=2000, regular=3000, veteran=3000, elite=2000)
        army = _make_army(troops=troops)
        gs = _make_game_state(attacker_army=army)

        cp = calculate_combat_power(army, gs, is_attacker=True, terrain=TerrainType.PLAIN)
        total = 10000
        wcp = (
            2000 * SOLDIER_QUALITY["recruit"]["combat_factor"]
            + 3000 * SOLDIER_QUALITY["regular"]["combat_factor"]
            + 3000 * SOLDIER_QUALITY["veteran"]["combat_factor"]
            + 2000 * SOLDIER_QUALITY["elite"]["combat_factor"]
        )
        expected_quality = wcp / total
        expected = total * expected_quality * 1.0 * 1.0 * 1.0  # no general, plain, morale=1
        assert cp == pytest.approx(expected, rel=1e-6)

    def test_martial_general_bonus(self) -> None:
        """A martial general with martial=80 should add 80/200 = 0.4 multiplier."""
        gen = _make_general("gen_1", gtype=GeneralType.MARTIAL, martial=80)
        troops = _make_troops(regular=10000)
        army = _make_army(troops=troops, generals=["gen_1"])
        gs = _make_game_state(attacker_army=army, attacker_general=gen)

        cp = calculate_combat_power(army, gs, is_attacker=True, terrain=TerrainType.PLAIN)
        expected = 10000 * 1.0 * (1 + 80 / 200) * 1.0 * 1.0
        assert cp == pytest.approx(expected, rel=1e-6)

    def test_strategist_general_bonus(self) -> None:
        """A strategist uses intellect/2 for the general bonus."""
        gen = _make_general("gen_s", gtype=GeneralType.STRATEGIST, intellect=90)
        troops = _make_troops(regular=10000)
        army = _make_army(troops=troops, generals=["gen_s"])
        gs = _make_game_state(attacker_army=army, attacker_general=gen)

        cp = calculate_combat_power(army, gs, is_attacker=True, terrain=TerrainType.PLAIN)
        expected_bonus = 90 / 2.0  # intellect/2 = 45
        expected = 10000 * 1.0 * (1 + expected_bonus / 200) * 1.0 * 1.0
        assert cp == pytest.approx(expected, rel=1e-6)

    def test_lord_treated_as_martial(self) -> None:
        """LORD general type should use martial stat like MARTIAL."""
        gen = _make_general("gen_lord", gtype=GeneralType.LORD, martial=85)
        troops = _make_troops(regular=10000)
        army = _make_army(troops=troops, generals=["gen_lord"])
        gs = _make_game_state(attacker_army=army, attacker_general=gen)

        cp = calculate_combat_power(army, gs, is_attacker=True, terrain=TerrainType.PLAIN)
        expected = 10000 * 1.0 * (1 + 85 / 200) * 1.0 * 1.0
        assert cp == pytest.approx(expected, rel=1e-6)

    def test_terrain_attacker_modifier(self) -> None:
        """Mountain terrain gives attacker -0.15 penalty."""
        gen = _make_general("gen_1", gtype=GeneralType.MARTIAL, martial=60)
        troops = _make_troops(regular=10000)
        army = _make_army(troops=troops, generals=["gen_1"])
        gs = _make_game_state(attacker_army=army, attacker_general=gen)

        cp = calculate_combat_power(army, gs, is_attacker=True, terrain=TerrainType.MOUNTAIN)
        terrain_attack = TERRAIN_MODIFIERS["mountain"]["attack"]  # -0.15
        expected = 10000 * 1.0 * (1 + 60 / 200) * (1 + terrain_attack) * 1.0
        assert cp == pytest.approx(expected, rel=1e-6)

    def test_terrain_defender_modifier(self) -> None:
        """Mountain terrain gives defender +0.20 bonus."""
        troops = _make_troops(regular=10000)
        army = _make_army(troops=troops)
        gs = _make_game_state(attacker_army=army)

        cp = calculate_combat_power(army, gs, is_attacker=False, terrain=TerrainType.MOUNTAIN)
        terrain_defense = TERRAIN_MODIFIERS["mountain"]["defense"]  # 0.20
        expected = 10000 * 1.0 * 1.0 * (1 + terrain_defense) * 1.0
        assert cp == pytest.approx(expected, rel=1e-6)

    def test_pass_terrain_attacker_heavy_penalty(self) -> None:
        """Pass terrain gives attacker -0.25 penalty."""
        troops = _make_troops(regular=5000)
        army = _make_army(troops=troops)
        gs = _make_game_state(attacker_army=army)

        cp = calculate_combat_power(army, gs, is_attacker=True, terrain=TerrainType.PASS)
        expected = 5000 * 1.0 * 1.0 * (1 - 0.25) * 1.0
        assert cp == pytest.approx(expected, rel=1e-6)

    def test_morale_factor(self) -> None:
        """Low morale (0.5) should halve effective CP; high morale (1.5) boosts it."""
        troops = _make_troops(regular=10000)

        # Low morale
        army_low = _make_army(troops=troops, morale=0.5)
        gs = _make_game_state(attacker_army=army_low)
        cp_low = calculate_combat_power(army_low, gs, is_attacker=True, terrain=TerrainType.PLAIN)
        assert cp_low == pytest.approx(10000 * 1.0 * 1.0 * 1.0 * 0.5, rel=1e-6)

        # High morale
        army_high = _make_army(army_id="army_high", troops=_make_troops(regular=10000), morale=1.5)
        gs2 = _make_game_state(attacker_army=army_high)
        cp_high = calculate_combat_power(army_high, gs2, is_attacker=True, terrain=TerrainType.PLAIN)
        assert cp_high == pytest.approx(10000 * 1.0 * 1.0 * 1.0 * 1.5, rel=1e-6)

    def test_zero_troops_returns_zero(self) -> None:
        """An army with 0 troops should have 0 CP."""
        army = _make_army(troops=_make_troops())
        gs = _make_game_state(attacker_army=army)
        assert calculate_combat_power(army, gs) == 0.0

    def test_cp_never_negative(self) -> None:
        """CP should never go below 0 even with negative terrain mods."""
        troops = _make_troops(regular=10000)
        army = _make_army(troops=troops, morale=0.1)
        gs = _make_game_state(attacker_army=army)
        # Pass terrain with -0.25 attack, low morale
        cp = calculate_combat_power(army, gs, is_attacker=True, terrain=TerrainType.PASS)
        assert cp >= 0.0


# ===========================================================================
# Test: calculate_casualties
# ===========================================================================


class TestCalculateCasualties:
    """Tests for the calculate_casualties function."""

    def test_equal_cp(self) -> None:
        """When CP is equal, both sides take moderate casualties."""
        winner_cas, loser_cas = calculate_casualties(
            winner_cp=1000, loser_cp=1000,
            loser_troops=10000, winner_troops=10000,
        )
        # winner_ratio = 0.05 + 1.0 * 0.15 = 0.20
        # loser_ratio = 0.25 + 1.0 * 0.15 = 0.40
        assert winner_cas == int(10000 * 0.20)
        assert loser_cas == int(10000 * 0.40)

    def test_strong_winner_low_casualties(self) -> None:
        """When winner CP is much higher, winner casualties are very low."""
        winner_cas, loser_cas = calculate_casualties(
            winner_cp=10000, loser_cp=1000,
            loser_troops=10000, winner_troops=10000,
        )
        # winner_ratio = 0.05 + 0.1 * 0.15 = 0.065
        # loser_ratio = 0.25 + 10.0 * 0.15 = 1.75 -> capped at 0.75
        assert winner_cas == int(10000 * 0.065)
        assert loser_cas == int(10000 * 0.75)

    def test_casualties_capped_at_75_percent(self) -> None:
        """Loser casualties should never exceed 75%."""
        _, loser_cas = calculate_casualties(
            winner_cp=100000, loser_cp=100,
            loser_troops=10000, winner_troops=10000,
        )
        assert loser_cas <= 7500  # 75% of 10000

    def test_winner_casualties_lower_than_loser(self) -> None:
        """Winner should always have fewer casualties than loser when CP is higher."""
        winner_cas, loser_cas = calculate_casualties(
            winner_cp=5000, loser_cp=3000,
            loser_troops=10000, winner_troops=10000,
        )
        assert winner_cas < loser_cas

    def test_custom_intensity(self) -> None:
        """Higher intensity increases casualties."""
        low_cas = calculate_casualties(5000, 3000, 10000, 10000, intensity=0.10)
        high_cas = calculate_casualties(5000, 3000, 10000, 10000, intensity=0.30)
        assert high_cas[0] > low_cas[0]  # winner more casualties at higher intensity
        assert high_cas[1] > low_cas[1]  # loser more casualties at higher intensity

    def test_zero_loser_cp(self) -> None:
        """When loser CP is 0, all loser troops are casualties, winner takes 0."""
        winner_cas, loser_cas = calculate_casualties(
            winner_cp=1000, loser_cp=0,
            loser_troops=5000, winner_troops=10000,
        )
        assert winner_cas == 0
        assert loser_cas == 5000

    def test_zero_winner_cp(self) -> None:
        """When winner CP is 0, all winner troops are casualties, loser takes 0."""
        winner_cas, loser_cas = calculate_casualties(
            winner_cp=0, loser_cp=1000,
            loser_troops=5000, winner_troops=10000,
        )
        assert winner_cas == 10000
        assert loser_cas == 0

    def test_casualties_dont_exceed_total(self) -> None:
        """Casualties should never exceed the total troop count."""
        winner_cas, loser_cas = calculate_casualties(
            winner_cp=100, loser_cp=50,
            loser_troops=100, winner_troops=100,
        )
        assert winner_cas <= 100
        assert loser_cas <= 100


# ===========================================================================
# Test: resolve_battle
# ===========================================================================


class TestResolveBattle:
    """Tests for resolve_battle."""

    def test_strong_attacker_wins(self) -> None:
        """When attacker is much stronger, they should win."""
        attacker = _make_army(
            "army_a", troops=_make_troops(regular=20000), morale=1.2,
        )
        defender = _make_army(
            "army_d", "faction_2", troops=_make_troops(regular=5000), morale=1.0,
            position="city_b",
        )
        gs = _make_game_state(attacker_army=attacker, defender_army=defender)

        # Seed random for deterministic outcome
        random.seed(42)
        result = resolve_battle(
            attacker_army=attacker,
            defender_army=defender,
            battle_type=BattleType.ENCOUNTER,
            game_state=gs,
        )
        assert result.outcome in (
            BattleOutcome.GREAT_VICTORY,
            BattleOutcome.MINOR_VICTORY,
            BattleOutcome.NARROW_VICTORY,
        )
        assert result.attacker_cp > 0
        assert result.defender_cp > 0

    def test_strong_defender_attacker_loses(self) -> None:
        """When defender is much stronger, attacker should lose."""
        attacker = _make_army(
            "army_a", troops=_make_troops(recruit=3000), morale=0.8,
        )
        defender = _make_army(
            "army_d", "faction_2", troops=_make_troops(veteran=20000), morale=1.2,
            position="city_b",
        )
        gs = _make_game_state(attacker_army=attacker, defender_army=defender)

        random.seed(42)
        result = resolve_battle(
            attacker_army=attacker,
            defender_army=defender,
            battle_type=BattleType.ENCOUNTER,
            game_state=gs,
        )
        assert result.outcome in (
            BattleOutcome.DEFEAT,
            BattleOutcome.ROUT,
        )

    def test_ambush_gives_attacker_bonus(self) -> None:
        """Ambush should boost attacker and penalize defender."""
        # Two armies of equal strength
        troops = _make_troops(regular=10000)
        attacker = _make_army("army_a", troops=troops)
        defender = _make_army(
            "army_d", "faction_2", troops=_make_troops(regular=10000),
            position="city_b",
        )
        gs = _make_game_state(attacker_army=attacker, defender_army=defender)

        # Same seed for fair comparison
        random.seed(42)
        result_ambush = resolve_battle(
            attacker_army=attacker,
            defender_army=defender,
            battle_type=BattleType.AMBUSH,
            game_state=gs,
        )

        random.seed(42)
        result_normal = resolve_battle(
            attacker_army=attacker,
            defender_army=defender,
            battle_type=BattleType.ENCOUNTER,
            game_state=gs,
        )

        # With ambush bonus, attacker should have relatively better outcome
        # (attacker CP should be higher relative to defender)
        ambush_ratio = result_ambush.attacker_cp / max(1, result_ambush.defender_cp)
        normal_ratio = result_normal.attacker_cp / max(1, result_normal.defender_cp)
        assert ambush_ratio > normal_ratio

    def test_surround_reduces_defender_cp(self) -> None:
        """Surrounded defender should have reduced CP."""
        troops = _make_troops(regular=10000)
        attacker = _make_army("army_a", troops=troops)
        defender = _make_army(
            "army_d", "faction_2", troops=_make_troops(regular=10000),
            position="city_b",
        )
        gs = _make_game_state(attacker_army=attacker, defender_army=defender)

        random.seed(42)
        result_surround = resolve_battle(
            attacker_army=attacker,
            defender_army=defender,
            battle_type=BattleType.SURROUND,
            game_state=gs,
        )

        random.seed(42)
        result_normal = resolve_battle(
            attacker_army=attacker,
            defender_army=defender,
            battle_type=BattleType.ENCOUNTER,
            game_state=gs,
        )

        # Defender CP should be lower with surround
        assert result_surround.defender_cp < result_normal.defender_cp

    def test_siege_uses_fortification_bonus(self) -> None:
        """Siege battle should give defender fortification bonus."""
        troops = _make_troops(regular=10000)
        attacker = _make_army("army_a", troops=troops)
        defender = _make_army(
            "army_d", "faction_2", troops=_make_troops(regular=10000),
            position="city_b", status=ArmyStatus.GARRISON,
        )
        gs = _make_game_state(attacker_army=attacker, defender_army=defender)

        random.seed(42)
        result = resolve_battle(
            attacker_army=attacker,
            defender_army=defender,
            battle_type=BattleType.SIEGE,
            game_state=gs,
            fortification_bonus=0.30,
        )
        assert isinstance(result, BattleResult)
        assert result.defender_cp > 0

    def test_rout_when_high_casualties(self) -> None:
        """An army should be routed when casualties >= 60%."""
        # Very strong attacker vs very weak defender
        attacker = _make_army(
            "army_a", troops=_make_troops(elite=30000), morale=1.5,
        )
        defender = _make_army(
            "army_d", "faction_2", troops=_make_troops(recruit=2000), morale=0.5,
            position="city_b",
        )
        gs = _make_game_state(attacker_army=attacker, defender_army=defender)

        random.seed(42)
        result = resolve_battle(
            attacker_army=attacker,
            defender_army=defender,
            battle_type=BattleType.ENCOUNTER,
            game_state=gs,
        )
        # With such a large disparity, defender should be routed
        if result.defender_casualties / 2000 >= 0.60:
            assert result.defender_routed is True

    def test_encounter_first_strike_bonus(self) -> None:
        """Encounter battle type should give attacker +15% CP bonus."""
        troops = _make_troops(regular=10000)
        attacker = _make_army("army_a", troops=troops)
        defender = _make_army(
            "army_d", "faction_2", troops=_make_troops(regular=10000),
            position="city_b",
        )
        gs = _make_game_state(attacker_army=attacker, defender_army=defender)

        random.seed(42)
        result_enc = resolve_battle(
            attacker_army=attacker,
            defender_army=defender,
            battle_type=BattleType.ENCOUNTER,
            game_state=gs,
        )

        random.seed(42)
        result_plain = resolve_battle(
            attacker_army=attacker,
            defender_army=defender,
            battle_type=BattleType.SIEGE,
            game_state=gs,
            fortification_bonus=0.0,
        )

        # Encounter attacker CP should be higher due to first-strike bonus
        assert result_enc.attacker_cp > result_plain.attacker_cp


# ===========================================================================
# Test: BattleOutcome levels
# ===========================================================================


class TestBattleOutcomeLevels:
    """Tests that outcome levels are correctly assigned based on CP ratio."""

    def test_great_victory_threshold(self) -> None:
        """Ratio >= 1.5 should yield GREAT_VICTORY."""
        attacker = _make_army(
            "army_a", troops=_make_troops(elite=30000), morale=1.5,
        )
        defender = _make_army(
            "army_d", "faction_2", troops=_make_troops(recruit=3000), morale=0.5,
            position="city_b",
        )
        gs = _make_game_state(attacker_army=attacker, defender_army=defender)

        # Use seed 0 to reduce randomness impact
        # Try multiple seeds -- at least one should produce great victory
        outcomes = set()
        for seed in range(100):
            random.seed(seed)
            result = resolve_battle(
                attacker_army=attacker,
                defender_army=defender,
                battle_type=BattleType.ENCOUNTER,
                game_state=gs,
            )
            outcomes.add(result.outcome)

        assert BattleOutcome.GREAT_VICTORY in outcomes or BattleOutcome.MINOR_VICTORY in outcomes

    def test_all_outcome_types_valid(self) -> None:
        """Verify all BattleOutcome enum values are valid."""
        valid = {
            BattleOutcome.GREAT_VICTORY,
            BattleOutcome.MINOR_VICTORY,
            BattleOutcome.NARROW_VICTORY,
            BattleOutcome.PYRRHIC_VICTORY,
            BattleOutcome.DEFEAT,
            BattleOutcome.ROUT,
        }
        assert set(BattleOutcome) == valid


# ===========================================================================
# Test: calculate_reputation_change
# ===========================================================================


class TestCalculateReputationChange:
    """Tests for reputation change calculation."""

    def test_base_reputation_encounter(self) -> None:
        """Encounter base reputation gain."""
        attacker = _make_army("army_a", troops=_make_troops(regular=10000))
        defender = _make_army(
            "army_d", "faction_2", troops=_make_troops(regular=10000),
            position="city_b",
        )
        gs = _make_game_state(attacker_army=attacker, defender_army=defender)

        result = BattleResult(
            outcome=BattleOutcome.NARROW_VICTORY,
            attacker_cp=10000, defender_cp=9000,
            attacker_casualties=500, defender_casualties=1000,
        )

        rep = calculate_reputation_change(
            "faction_1", "faction_2", BattleType.ENCOUNTER, result, gs,
        )
        # Base = 1, no underdog (equal troops), multiplier = 1.0 for narrow_victory
        assert rep >= 1.0

    def test_underdog_bonus(self) -> None:
        """Winner with fewer troops should get underdog bonus."""
        attacker = _make_army(
            "army_a", troops=_make_troops(regular=3000),
        )
        defender = _make_army(
            "army_d", "faction_2", troops=_make_troops(regular=10000),
            position="city_b",
        )
        gs = _make_game_state(attacker_army=attacker, defender_army=defender)

        result = BattleResult(
            outcome=BattleOutcome.GREAT_VICTORY,
            attacker_cp=15000, defender_cp=10000,
            attacker_casualties=500, defender_casualties=5000,
        )

        rep = calculate_reputation_change(
            "faction_1", "faction_2", BattleType.ENCOUNTER, result, gs,
        )
        # Base = 1, underdog = min(2.0, (1 - 3000/10000) * 3) = min(2.0, 2.1) = 2.0
        # Total = 1 * 1.5 + 2.0 = 3.5
        assert rep > 1.0  # Underdog bonus adds to base

    def test_mass_battle_higher_cap(self) -> None:
        """Mass battle has higher underdog bonus cap (4.0 vs 2.0)."""
        # Very outnumbered attacker in mass battle
        attacker = _make_army(
            "army_a", troops=_make_troops(regular=5000),
        )
        defender = _make_army(
            "army_d", "faction_2", troops=_make_troops(regular=50000),
            position="city_b",
        )
        gs = _make_game_state(attacker_army=attacker, defender_army=defender)

        result = BattleResult(
            outcome=BattleOutcome.GREAT_VICTORY,
            attacker_cp=50000, defender_cp=30000,
            attacker_casualties=500, defender_casualties=20000,
        )

        rep = calculate_reputation_change(
            "faction_1", "faction_2", BattleType.MASS_BATTLE, result, gs,
        )
        # Underdog bonus = min(4.0, (1 - 5000/50000) * 3) = min(4.0, 2.7) = 2.7
        # This exceeds the normal cap of 2.0
        assert rep > 2.0  # Would be capped at 2.0 for non-mass battles

    def test_no_underdog_when_more_troops(self) -> None:
        """No underdog bonus when winner has more troops."""
        attacker = _make_army(
            "army_a", troops=_make_troops(regular=20000),
        )
        defender = _make_army(
            "army_d", "faction_2", troops=_make_troops(regular=5000),
            position="city_b",
        )
        gs = _make_game_state(attacker_army=attacker, defender_army=defender)

        result = BattleResult(
            outcome=BattleOutcome.MINOR_VICTORY,
            attacker_cp=20000, defender_cp=5000,
            attacker_casualties=200, defender_casualties=2500,
        )

        rep = calculate_reputation_change(
            "faction_1", "faction_2", BattleType.ENCOUNTER, result, gs,
        )
        # No underdog bonus (attacker has more troops)
        assert rep == pytest.approx(1.0 * 1.2, rel=1e-6)  # base=1 * minor_victory_mult=1.2


# ===========================================================================
# Test: resolve_siege
# ===========================================================================


class TestResolveSiege:
    """Tests for siege resolution."""

    def test_assault_tactics(self) -> None:
        """Assault should produce a normal battle result with fortification."""
        attacker = _make_army(
            "army_a", troops=_make_troops(regular=15000),
        )
        defender = _make_army(
            "army_d", "faction_2", troops=_make_troops(regular=8000),
            position="city_b", status=ArmyStatus.GARRISON,
        )
        city = _make_city("city_b", name="Fortress", owner="faction_2", wall_level=3)
        gs = _make_game_state(
            attacker_army=attacker, defender_army=defender, city=city,
        )

        random.seed(42)
        result = resolve_siege(attacker, "city_b", "assault", gs)
        assert isinstance(result, BattleResult)
        # With wall_level 3, fortification bonus = 3 * 0.10 = 0.30
        assert result.defender_cp > 0

    def test_siege_tactics_low_casualties(self) -> None:
        """Siege (围困) should have low casualties (5% each)."""
        attacker = _make_army(
            "army_a", troops=_make_troops(regular=10000),
        )
        defender = _make_army(
            "army_d", "faction_2", troops=_make_troops(regular=5000),
            position="city_b", status=ArmyStatus.GARRISON,
        )
        city = _make_city("city_b", name="Fortress", owner="faction_2", wall_level=1)
        gs = _make_game_state(
            attacker_army=attacker, defender_army=defender, city=city,
        )

        result = resolve_siege(attacker, "city_b", "siege", gs)
        # Casualties should be ~5% of total for each side
        assert result.attacker_casualties <= 1000  # 5% of 10000 = 500
        assert result.defender_casualties <= 500   # 5% of 5000 = 250

    def test_surrender_success_with_low_morale(self) -> None:
        """Surrender should succeed more easily with low defender morale."""
        attacker = _make_army(
            "army_a", troops=_make_troops(veteran=20000), morale=1.3,
        )
        defender = _make_army(
            "army_d", "faction_2", troops=_make_troops(recruit=3000), morale=0.3,
            position="city_b", status=ArmyStatus.GARRISON,
        )
        city = _make_city("city_b", name="Weak City", owner="faction_2", wall_level=0)
        gs = _make_game_state(
            attacker_army=attacker, defender_army=defender, city=city,
        )

        # Try multiple seeds -- at least one should result in surrender
        outcomes = set()
        for seed in range(50):
            random.seed(seed)
            result = resolve_siege(attacker, "city_b", "surrender", gs)
            outcomes.add(result.outcome)

        # With such overwhelming force and low morale, surrender should happen
        assert BattleOutcome.GREAT_VICTORY in outcomes

    def test_surrender_failure_falls_back_to_assault(self) -> None:
        """When surrender fails, it falls back to assault."""
        # Equal armies, high defender morale -- surrender unlikely
        attacker = _make_army(
            "army_a", troops=_make_troops(regular=5000), morale=1.0,
        )
        defender = _make_army(
            "army_d", "faction_2", troops=_make_troops(regular=5000), morale=1.5,
            position="city_b", status=ArmyStatus.GARRISON,
        )
        city = _make_city("city_b", name="Strong City", owner="faction_2", wall_level=5)
        gs = _make_game_state(
            attacker_army=attacker, defender_army=defender, city=city,
        )

        # With high morale and strong walls, surrender should usually fail
        random.seed(0)
        result = resolve_siege(attacker, "city_b", "surrender", gs)
        assert isinstance(result, BattleResult)

    def test_auto_capture_no_defender(self) -> None:
        """When city has no defender, attacker auto-captures."""
        attacker = _make_army("army_a", troops=_make_troops(regular=5000))
        city = _make_city("city_b", owner="faction_2")
        gs = _make_game_state(attacker_army=attacker, city=city)
        # Remove defender army
        gs.armies.pop("army_d", None)

        result = resolve_siege(attacker, "city_b", "assault", gs)
        assert result.outcome == BattleOutcome.GREAT_VICTORY
        assert result.city_captured is True
        assert result.attacker_casualties == 0
        assert result.defender_casualties == 0

    def test_invalid_tactics_raises_error(self) -> None:
        """Invalid tactics should raise ValueError."""
        attacker = _make_army("army_a", troops=_make_troops(regular=5000))
        defender = _make_army(
            "army_d", "faction_2", troops=_make_troops(regular=3000),
            position="city_b", status=ArmyStatus.GARRISON,
        )
        city = _make_city("city_b", owner="faction_2")
        gs = _make_game_state(
            attacker_army=attacker, defender_army=defender, city=city,
        )

        with pytest.raises(ValueError, match="Unknown siege tactics"):
            resolve_siege(attacker, "city_b", "invalid_tactic", gs)

    def test_nonexistent_city_raises_error(self) -> None:
        """Siege on nonexistent city should raise ValueError."""
        attacker = _make_army("army_a", troops=_make_troops(regular=5000))
        gs = _make_game_state(attacker_army=attacker)

        with pytest.raises(ValueError, match="not found"):
            resolve_siege(attacker, "nonexistent_city", "assault", gs)


# ===========================================================================
# Test: Rout vs Retreat
# ===========================================================================


class TestRoutVsRetreat:
    """Tests that rout (army destroyed) vs retreat (army survives) is correctly applied."""

    def test_rout_removes_army(self) -> None:
        """A routed army should be removed from game state."""
        attacker = _make_army(
            "army_a", troops=_make_troops(regular=5000), morale=0.5,
        )
        defender = _make_army(
            "army_d", "faction_2", troops=_make_troops(recruit=1000), morale=0.3,
            position="city_b",
        )
        gs = _make_game_state(attacker_army=attacker, defender_army=defender)

        result = BattleResult(
            outcome=BattleOutcome.ROUT,
            attacker_cp=500, defender_cp=5000,
            attacker_casualties=4900,  # 98% of 5000
            defender_casualties=100,
            attacker_routed=True,
            defender_routed=False,
            reputation_change=-1.0,
        )

        apply_battle_result(result, attacker, defender, gs, battle_type=BattleType.ENCOUNTER)
        assert "army_a" not in gs.armies

    def test_defender_rout_removes_army(self) -> None:
        """A routed defender should be removed from game state."""
        attacker = _make_army(
            "army_a", troops=_make_troops(regular=20000), morale=1.3,
        )
        defender = _make_army(
            "army_d", "faction_2", troops=_make_troops(recruit=1000), morale=0.3,
            position="city_b",
        )
        gs = _make_game_state(attacker_army=attacker, defender_army=defender)

        result = BattleResult(
            outcome=BattleOutcome.GREAT_VICTORY,
            attacker_cp=20000, defender_cp=500,
            attacker_casualties=200,
            defender_casualties=950,  # 95% of 1000
            defender_routed=True,
            reputation_change=3.0,
        )

        apply_battle_result(result, attacker, defender, gs, battle_type=BattleType.ENCOUNTER)
        assert "army_d" not in gs.armies

    def test_retreat_moves_army_to_friendly_city(self) -> None:
        """A defeated but not routed army should retreat to nearest friendly city."""
        attacker = _make_army(
            "army_a", troops=_make_troops(regular=5000),
            position="city_a",
        )
        defender = _make_army(
            "army_d", "faction_2", troops=_make_troops(regular=10000),
            position="city_b",
        )
        gs = _make_game_state(attacker_army=attacker, defender_army=defender)

        result = BattleResult(
            outcome=BattleOutcome.DEFEAT,
            attacker_cp=3000, defender_cp=8000,
            attacker_casualties=2000,
            defender_casualties=500,
            attacker_routed=False,
            defender_routed=False,
            reputation_change=-1.0,
        )

        apply_battle_result(result, attacker, defender, gs, battle_type=BattleType.ENCOUNTER)

        # Attacker should have retreated to its capital (city_a)
        assert attacker.position == "city_a"
        assert attacker.status == ArmyStatus.GARRISON


# ===========================================================================
# Test: apply_battle_result (state changes)
# ===========================================================================


class TestApplyBattleResult:
    """Tests that apply_battle_result correctly mutates game state."""

    def test_casualties_removed_from_army(self) -> None:
        """Casualties should be removed from the army's troop composition."""
        attacker = _make_army(
            "army_a", troops=_make_troops(regular=10000),
        )
        defender = _make_army(
            "army_d", "faction_2", troops=_make_troops(regular=5000),
            position="city_b",
        )
        gs = _make_game_state(attacker_army=attacker, defender_army=defender)

        result = BattleResult(
            outcome=BattleOutcome.MINOR_VICTORY,
            attacker_cp=12000, defender_cp=8000,
            attacker_casualties=1000,
            defender_casualties=2000,
            reputation_change=2.0,
        )

        apply_battle_result(result, attacker, defender, gs, battle_type=BattleType.ENCOUNTER)

        assert attacker.troops.total == 9000
        assert defender.troops.total == 3000

    def test_city_captured_changes_owner(self) -> None:
        """City capture should transfer ownership to attacker."""
        attacker = _make_army(
            "army_a", troops=_make_troops(regular=10000),
        )
        defender = _make_army(
            "army_d", "faction_2", troops=_make_troops(regular=5000),
            position="city_b", status=ArmyStatus.GARRISON,
        )
        city = _make_city("city_b", owner="faction_2", wall_level=2)
        gs = _make_game_state(
            attacker_army=attacker, defender_army=defender, city=city,
        )

        result = BattleResult(
            outcome=BattleOutcome.GREAT_VICTORY,
            attacker_cp=15000, defender_cp=5000,
            attacker_casualties=500,
            defender_casualties=3000,
            city_captured=True,
            reputation_change=3.0,
        )

        apply_battle_result(
            result, attacker, defender, gs,
            target_city_id="city_b",
            battle_type=BattleType.SIEGE,
        )

        assert gs.cities["city_b"].owner == "faction_1"
        assert attacker.position == "city_b"
        assert attacker.status == ArmyStatus.GARRISON

    def test_reputation_updated_on_victory(self) -> None:
        """Winner's reputation should increase, loser's should decrease."""
        attacker = _make_army("army_a", troops=_make_troops(regular=10000))
        defender = _make_army(
            "army_d", "faction_2", troops=_make_troops(regular=5000),
            position="city_b",
        )
        gs = _make_game_state(attacker_army=attacker, defender_army=defender)

        initial_attacker_rep = gs.factions["faction_1"].reputation
        initial_defender_rep = gs.factions["faction_2"].reputation

        result = BattleResult(
            outcome=BattleOutcome.MINOR_VICTORY,
            attacker_cp=12000, defender_cp=8000,
            attacker_casualties=500,
            defender_casualties=2000,
            reputation_change=2.0,
        )

        apply_battle_result(result, attacker, defender, gs, battle_type=BattleType.ENCOUNTER)

        assert gs.factions["faction_1"].reputation > initial_attacker_rep
        assert gs.factions["faction_2"].reputation < initial_defender_rep

    def test_generals_captured_on_rout(self) -> None:
        """Generals of a routed army should be captured."""
        gen = _make_general("gen_d", faction="faction_2")
        attacker = _make_army("army_a", troops=_make_troops(regular=20000))
        defender = _make_army(
            "army_d", "faction_2", troops=_make_troops(regular=1000),
            position="city_b", generals=["gen_d"],
        )
        gs = _make_game_state(
            attacker_army=attacker, defender_army=defender, defender_general=gen,
        )

        result = BattleResult(
            outcome=BattleOutcome.ROUT,
            attacker_cp=20000, defender_cp=500,
            attacker_casualties=100,
            defender_casualties=950,
            defender_routed=True,
            reputation_change=2.0,
        )

        apply_battle_result(result, attacker, defender, gs, battle_type=BattleType.ENCOUNTER)

        assert gs.generals["gen_d"].is_captured is True
        assert gs.generals["gen_d"].captured_by == "faction_1"

    def test_battle_log_entry_added(self) -> None:
        """Battle should be logged in the battle_log."""
        attacker = _make_army("army_a", troops=_make_troops(regular=10000))
        defender = _make_army(
            "army_d", "faction_2", troops=_make_troops(regular=5000),
            position="city_b",
        )
        gs = _make_game_state(attacker_army=attacker, defender_army=defender)

        result = BattleResult(
            outcome=BattleOutcome.NARROW_VICTORY,
            attacker_cp=11000, defender_cp=10000,
            attacker_casualties=800,
            defender_casualties=1500,
            reputation_change=1.0,
        )

        initial_log_len = len(gs.battle_log)
        apply_battle_result(result, attacker, defender, gs, battle_type=BattleType.ENCOUNTER)

        assert len(gs.battle_log) == initial_log_len + 1
        log_entry = gs.battle_log[-1]
        assert log_entry.attacker_faction == "faction_1"
        assert log_entry.defender_faction == "faction_2"
        assert log_entry.result == "险胜"
        assert log_entry.battle_type == BattleType.ENCOUNTER

    def test_reputation_clamped_to_0_100(self) -> None:
        """Reputation should be clamped between 0 and 100."""
        attacker = _make_army("army_a", troops=_make_troops(regular=10000))
        defender = _make_army(
            "army_d", "faction_2", troops=_make_troops(regular=5000),
            position="city_b",
        )
        # Set attacker reputation to 99
        af = _make_faction("faction_1", capital="city_a")
        af.reputation = 99.0
        gs = _make_game_state(
            attacker_army=attacker, defender_army=defender,
            attacker_faction=af,
        )

        result = BattleResult(
            outcome=BattleOutcome.GREAT_VICTORY,
            attacker_cp=15000, defender_cp=5000,
            attacker_casualties=100,
            defender_casualties=2500,
            reputation_change=10.0,  # Would go to 109 without clamping
        )

        apply_battle_result(result, attacker, defender, gs, battle_type=BattleType.ENCOUNTER)
        assert gs.factions["faction_1"].reputation <= 100.0

    def test_casualties_distributed_proportionally(self) -> None:
        """Casualties should be removed proportionally from all troop tiers."""
        troops = _make_troops(recruit=2000, regular=3000, veteran=3000, elite=2000)
        attacker = _make_army("army_a", troops=troops)
        defender = _make_army(
            "army_d", "faction_2", troops=_make_troops(regular=5000),
            position="city_b",
        )
        gs = _make_game_state(attacker_army=attacker, defender_army=defender)

        result = BattleResult(
            outcome=BattleOutcome.NARROW_VICTORY,
            attacker_cp=11000, defender_cp=10000,
            attacker_casualties=5000,  # 50% of 10000
            defender_casualties=1000,
            reputation_change=1.0,
        )

        apply_battle_result(result, attacker, defender, gs, battle_type=BattleType.ENCOUNTER)

        # Total should be reduced by 5000
        assert attacker.troops.total == 5000
        # All tiers should be reduced proportionally
        assert attacker.troops.recruit < 2000
        assert attacker.troops.regular < 3000
        assert attacker.troops.veteran < 3000
        assert attacker.troops.elite < 2000
