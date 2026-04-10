"""Tests for sanguo_game.engine.game_engine."""

from __future__ import annotations

import json
import tempfile
from pathlib import Path
from typing import Dict, List

import pytest

from sanguo_game.config import (
    GENERAL_AP_PER_HALF_TURN,
    INSTABILITY_REBELLION_THRESHOLD,
    LORD_AP_PER_HALF_TURN,
    MAX_TURNS,
    REPUTATION_INACTION_PENALTY,
    REPUTATION_INACTION_THRESHOLD,
    REPUTATION_NATURAL_DECAY,
    REPUTATION_RANGE,
    VICTORY_DOMINATION_CITIES_RATIO,
    VICTORY_EMPEROR_CITIES_RATIO,
    VICTORY_EMPEROR_MIN_REPUTATION,
)
from sanguo_game.engine.game_engine import GameEngine, create_game_engine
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
    Season,
    TerrainType,
    Treasure,
    TroopComposition,
    TurnPhase,
)
from sanguo_game.map.map_data import GameMap


# ---------------------------------------------------------------------------
# Fixtures -- minimal data for self-contained tests
# ---------------------------------------------------------------------------

MINIMAL_CITIES = [
    {"id": "C1", "name": "City1", "state": "S1", "terrain": "plain",
     "defense": 3, "prosperity": 5, "initial_owner": "f1",
     "initial_garrison": 5000, "is_capital": True, "special": None},
    {"id": "C2", "name": "City2", "state": "S2", "terrain": "plain",
     "defense": 3, "prosperity": 5, "initial_owner": "f1",
     "initial_garrison": 3000, "is_capital": False, "special": None},
    {"id": "C3", "name": "City3", "state": "S3", "terrain": "plain",
     "defense": 3, "prosperity": 5, "initial_owner": "f2",
     "initial_garrison": 4000, "is_capital": True, "special": None},
    {"id": "C4", "name": "City4", "state": "S4", "terrain": "plain",
     "defense": 3, "prosperity": 5, "initial_owner": "f3",
     "initial_garrison": 2000, "is_capital": True, "special": None},
]

MINIMAL_ROADS = [
    {"from": "C1", "to": "C2", "distance": 3, "terrain": "plain"},
    {"from": "C2", "to": "C1", "distance": 3, "terrain": "plain"},
    {"from": "C2", "to": "C3", "distance": 3, "terrain": "plain"},
    {"from": "C3", "to": "C2", "distance": 3, "terrain": "plain"},
    {"from": "C3", "to": "C4", "distance": 3, "terrain": "plain"},
    {"from": "C4", "to": "C3", "distance": 3, "terrain": "plain"},
    {"from": "C1", "to": "C3", "distance": 5, "terrain": "plain"},
    {"from": "C3", "to": "C1", "distance": 5, "terrain": "plain"},
]

MINIMAL_FACTIIONS = [
    {"id": "f1", "name": "Faction1", "lord": "Lord1", "capital": "C1",
     "initial_cities": ["C1", "C2"], "initial_gold": 50000,
     "initial_grain": 20000, "initial_reputation": 70,
     "personality": "test", "specialty": None},
    {"id": "f2", "name": "Faction2", "lord": "Lord2", "capital": "C3",
     "initial_cities": ["C3"], "initial_gold": 30000,
     "initial_grain": 10000, "initial_reputation": 60,
     "personality": "test", "specialty": None},
    {"id": "f3", "name": "Faction3", "lord": "Lord3", "capital": "C4",
     "initial_cities": ["C4"], "initial_gold": 20000,
     "initial_grain": 8000, "initial_reputation": 50,
     "personality": "test", "specialty": None},
]

MINIMAL_GENERALS = [
    {"id": "g_lord1", "name": "Lord1", "faction": "f1", "type": "lord",
     "martial": 70, "intellect": 70, "politics": 70, "charisma": 70,
     "command": 70, "loyalty": 100, "initial_location": "C1"},
    {"id": "g_gen1", "name": "Gen1", "faction": "f1", "type": "martial",
     "martial": 80, "intellect": 50, "politics": 40, "charisma": 60,
     "command": 75, "loyalty": 85, "initial_location": "C1"},
    {"id": "g_lord2", "name": "Lord2", "faction": "f2", "type": "lord",
     "martial": 65, "intellect": 65, "politics": 65, "charisma": 65,
     "command": 65, "loyalty": 100, "initial_location": "C3"},
    {"id": "g_lord3", "name": "Lord3", "faction": "f3", "type": "lord",
     "martial": 60, "intellect": 60, "politics": 60, "charisma": 60,
     "command": 60, "loyalty": 100, "initial_location": "C4"},
]

MINIMAL_EVENTS = [
    {"id": "evt_test", "name": "TestEvent", "description": "test",
     "trigger_condition": {"season": ["spring", "summer", "autumn", "winter"],
                           "probability": 1.0},
     "effects": {"gold": 1000, "grain": 500, "reputation": 2, "loyalty_all": 1}},
]

MINIMAL_TREASURES = [
    {"id": "jade_seal", "name": "传国玉玺",
     "description": "test seal", "value": 50000,
     "owner": "f2", "location": None, "favor": 0,
     "rep_bonus_per_turn": 0.5, "special": None},
]


@pytest.fixture()
def data_dir(tmp_path: Path) -> Path:
    """Create a temporary data directory with minimal JSON files."""
    (tmp_path / "cities.json").write_text(
        json.dumps(MINIMAL_CITIES, ensure_ascii=False), encoding="utf-8"
    )
    (tmp_path / "roads.json").write_text(
        json.dumps(MINIMAL_ROADS, ensure_ascii=False), encoding="utf-8"
    )
    (tmp_path / "factions.json").write_text(
        json.dumps(MINIMAL_FACTIIONS, ensure_ascii=False), encoding="utf-8"
    )
    (tmp_path / "generals.json").write_text(
        json.dumps(MINIMAL_GENERALS, ensure_ascii=False), encoding="utf-8"
    )
    (tmp_path / "events.json").write_text(
        json.dumps(MINIMAL_EVENTS, ensure_ascii=False), encoding="utf-8"
    )
    (tmp_path / "treasures.json").write_text(
        json.dumps(MINIMAL_TREASURES, ensure_ascii=False), encoding="utf-8"
    )
    return tmp_path


@pytest.fixture()
def engine(data_dir: Path) -> GameEngine:
    """Create a GameEngine from the minimal data directory."""
    return create_game_engine(data_dir)


def _make_engine_with_state(
    factions: Dict[str, FactionState],
    cities: Dict[str, City],
    armies: Dict[str, Army] = None,
    generals: Dict[str, General] = None,
) -> GameEngine:
    """Build an engine with a hand-crafted GameState (no file I/O)."""
    gs = GameState(
        turn=1,
        phase=TurnPhase.TURN_START,
        season=Season.SPRING,
        cities=cities,
        factions=factions,
        generals=generals or {},
        armies=armies or {},
    )
    # We need a minimal map for march processing
    # Build a minimal map from tmp files
    import tempfile as tf

    with tf.TemporaryDirectory() as td:
        tdp = Path(td)
        # Build city/road JSON from the cities dict
        cities_json = []
        for c in cities.values():
            cities_json.append({
                "id": c.id, "name": c.name, "state": c.state,
                "terrain": c.terrain.value, "defense": c.defense,
                "prosperity": c.prosperity,
            })
        roads_json = []
        # Add roads between all cities for connectivity
        city_ids = list(cities.keys())
        for i in range(len(city_ids)):
            for j in range(i + 1, len(city_ids)):
                roads_json.append({
                    "from": city_ids[i], "to": city_ids[j],
                    "distance": 3, "terrain": "plain"
                })
                roads_json.append({
                    "from": city_ids[j], "to": city_ids[i],
                    "distance": 3, "terrain": "plain"
                })

        (tdp / "cities.json").write_text(json.dumps(cities_json))
        (tdp / "roads.json").write_text(json.dumps(roads_json))
        game_map = GameMap(cities_path=tdp / "cities.json", roads_path=tdp / "roads.json")

    return GameEngine(game_state=gs, game_map=game_map)


# ---------------------------------------------------------------------------
# Tests: Turn initialization from data files
# ---------------------------------------------------------------------------


class TestInitialization:
    """Test that the engine initializes correctly from data files."""

    def test_factions_loaded(self, engine: GameEngine):
        assert len(engine.state.factions) == 3
        assert "f1" in engine.state.factions
        assert "f2" in engine.state.factions
        assert "f3" in engine.state.factions

    def test_faction_attributes(self, engine: GameEngine):
        f1 = engine.state.factions["f1"]
        assert f1.name == "Faction1"
        assert f1.lord == "Lord1"
        assert f1.capital == "C1"
        assert f1.gold == 50000
        assert f1.reputation == 70.0
        assert f1.is_alive is True

    def test_cities_loaded(self, engine: GameEngine):
        assert len(engine.state.cities) == 4
        c1 = engine.state.cities["C1"]
        assert c1.name == "City1"
        assert c1.owner == "f1"

    def test_generals_loaded(self, engine: GameEngine):
        assert len(engine.state.generals) == 4
        lord = engine.state.generals["g_lord1"]
        assert lord.faction == "f1"
        assert lord.type == GeneralType.LORD

    def test_armies_created(self, engine: GameEngine):
        assert len(engine.state.armies) > 0
        # Each owned city should have a garrison
        for army in engine.state.armies.values():
            assert army.troops.total > 0

    def test_treasures_loaded(self, engine: GameEngine):
        assert "jade_seal" in engine.state.treasures
        assert engine.state.treasures["jade_seal"].owner == "f2"

    def test_initial_diplomacy(self, engine: GameEngine):
        # All faction pairs should have a default diplomacy state
        for army_a in engine.state.armies.values():
            for army_b in engine.state.armies.values():
                if army_a.faction != army_b.faction:
                    diplo = engine.state.get_diplomacy(army_a.faction, army_b.faction)
                    assert diplo is not None

    def test_initial_season(self, engine: GameEngine):
        assert engine.state.season == Season.SPRING


# ---------------------------------------------------------------------------
# Tests: Phase 0 settlement
# ---------------------------------------------------------------------------


class TestPhase0:
    """Test Phase 0: turn start settlement."""

    def test_economy_settlement(self, engine: GameEngine):
        engine.state.phase = TurnPhase.TURN_START
        result = engine.phase_0_turn_start()

        assert "season" in result
        assert "economy" in result
        assert result["season"] == "spring"

    def test_building_advancement(self):
        cities = {
            "C1": City(
                id="C1", name="C1", state="S", terrain=TerrainType.PLAIN,
                defense=3, prosperity=5, owner="f1",
                active_projects=[
                    BuildingProject(
                        building_type=BuildingType.WALL,
                        target_level=2,
                        turns_remaining=1,
                        investment=5000,
                    )
                ],
            ),
        }
        factions = {"f1": FactionState(id="f1", name="F1", lord="L1")}
        eng = _make_engine_with_state(factions, cities)

        result = eng.advance_buildings()
        assert len(result) == 1
        assert result[0]["building_type"] == "wall"
        assert result[0]["new_level"] == 2
        assert len(eng.state.cities["C1"].active_projects) == 0

    def test_building_not_yet_complete(self):
        cities = {
            "C1": City(
                id="C1", name="C1", state="S", terrain=TerrainType.PLAIN,
                defense=3, prosperity=5, owner="f1",
                active_projects=[
                    BuildingProject(
                        building_type=BuildingType.WALL,
                        target_level=2,
                        turns_remaining=3,
                        investment=5000,
                    )
                ],
            ),
        }
        factions = {"f1": FactionState(id="f1", name="F1", lord="L1")}
        eng = _make_engine_with_state(factions, cities)

        result = eng.advance_buildings()
        assert len(result) == 0
        assert eng.state.cities["C1"].active_projects[0].turns_remaining == 2

    def test_reputation_decay(self):
        factions = {
            "f1": FactionState(id="f1", name="F1", lord="L1", reputation=80.0),
            "f2": FactionState(id="f2", name="F2", lord="L2", reputation=50.0),
        }
        cities = {
            "C1": City(id="C1", name="C1", state="S", terrain=TerrainType.PLAIN,
                       defense=3, prosperity=5, owner="f1"),
            "C2": City(id="C2", name="C2", state="S", terrain=TerrainType.PLAIN,
                       defense=3, prosperity=5, owner="f2"),
        }
        eng = _make_engine_with_state(factions, cities)

        result = eng._apply_reputation_decay()
        assert len(result) >= 1

        f1 = eng.state.factions["f1"]
        # Should have decayed by REPUTATION_NATURAL_DECAY
        assert f1.reputation < 80.0
        assert f1.reputation >= REPUTATION_RANGE[0]

    def test_reputation_inactivity_penalty(self):
        factions = {
            "f1": FactionState(
                id="f1", name="F1", lord="L1", reputation=50.0,
                inactive_turns=REPUTATION_INACTION_THRESHOLD + 1,
            ),
        }
        cities = {
            "C1": City(id="C1", name="C1", state="S", terrain=TerrainType.PLAIN,
                       defense=3, prosperity=5, owner="f1"),
        }
        eng = _make_engine_with_state(factions, cities)

        old_rep = eng.state.factions["f1"].reputation
        eng._apply_reputation_decay()

        # Should have decayed by natural decay + inactivity penalty
        expected_min_decay = REPUTATION_NATURAL_DECAY + REPUTATION_INACTION_PENALTY
        actual_decay = old_rep - eng.state.factions["f1"].reputation
        assert actual_decay >= expected_min_decay - 0.01


# ---------------------------------------------------------------------------
# Tests: March processing and encounter detection
# ---------------------------------------------------------------------------


class TestMarchAndEncounter:

    def test_march_arrival(self):
        armies = {
            "a1": Army(
                id="a1", faction="f1",
                troops=TroopComposition(regular=5000),
                position="C1", destination="C2",
                status=ArmyStatus.MARCHING,
                march_progress=0.5,
            ),
        }
        factions = {
            "f1": FactionState(id="f1", name="F1", lord="L1"),
        }
        cities = {
            "C1": City(id="C1", name="C1", state="S", terrain=TerrainType.PLAIN,
                       defense=3, prosperity=5, owner="f1"),
            "C2": City(id="C2", name="C2", state="S", terrain=TerrainType.PLAIN,
                       defense=3, prosperity=5, owner=None),
        }
        eng = _make_engine_with_state(factions, cities, armies)

        events = eng.process_marches()
        # With progress 0.5 and march time 3.0 (distance 3 * plain coefficient 1.0),
        # new progress = 0.5 + 1/3.0 = 0.833 which is < 1.0, so not arrived yet
        assert len(events) == 0
        assert eng.state.armies["a1"].status == ArmyStatus.MARCHING

    def test_march_arrival_complete(self):
        armies = {
            "a1": Army(
                id="a1", faction="f1",
                troops=TroopComposition(regular=5000),
                position="C1", destination="C2",
                status=ArmyStatus.MARCHING,
                march_progress=0.9,
            ),
        }
        factions = {
            "f1": FactionState(id="f1", name="F1", lord="L1"),
        }
        cities = {
            "C1": City(id="C1", name="C1", state="S", terrain=TerrainType.PLAIN,
                       defense=3, prosperity=5, owner="f1"),
            "C2": City(id="C2", name="C2", state="S", terrain=TerrainType.PLAIN,
                       defense=3, prosperity=5, owner=None),
        }
        eng = _make_engine_with_state(factions, cities, armies)

        events = eng.process_marches()
        # progress = 0.9 + 1/3.0 = 1.233 >= 1.0, so arrival
        assert len(events) == 1
        assert events[0]["arrived"] is True
        assert events[0]["to"] == "C2"
        assert eng.state.armies["a1"].status == ArmyStatus.FIELD
        assert eng.state.armies["a1"].position == "C2"

    def test_encounter_detection(self):
        armies = {
            "a1": Army(
                id="a1", faction="f1",
                troops=TroopComposition(regular=5000),
                position="C1", status=ArmyStatus.FIELD,
            ),
            "a2": Army(
                id="a2", faction="f2",
                troops=TroopComposition(regular=4000),
                position="C1", status=ArmyStatus.FIELD,
            ),
        }
        factions = {
            "f1": FactionState(id="f1", name="F1", lord="L1"),
            "f2": FactionState(id="f2", name="F2", lord="L2"),
        }
        cities = {
            "C1": City(id="C1", name="C1", state="S", terrain=TerrainType.PLAIN,
                       defense=3, prosperity=5, owner="f1"),
        }
        eng = _make_engine_with_state(factions, cities, armies)

        # Set at war
        diplo = eng.state.get_diplomacy("f1", "f2")
        diplo.relation = DiplomacyRelation.AT_WAR

        encounters = eng.check_encounters()
        assert len(encounters) == 1
        assert encounters[0]["city"] == "C1"

    def test_no_encounter_when_allied(self):
        armies = {
            "a1": Army(
                id="a1", faction="f1",
                troops=TroopComposition(regular=5000),
                position="C1", status=ArmyStatus.FIELD,
            ),
            "a2": Army(
                id="a2", faction="f2",
                troops=TroopComposition(regular=4000),
                position="C1", status=ArmyStatus.FIELD,
            ),
        }
        factions = {
            "f1": FactionState(id="f1", name="F1", lord="L1"),
            "f2": FactionState(id="f2", name="F2", lord="L2"),
        }
        cities = {
            "C1": City(id="C1", name="C1", state="S", terrain=TerrainType.PLAIN,
                       defense=3, prosperity=5, owner="f1"),
        }
        eng = _make_engine_with_state(factions, cities, armies)

        # Set allied
        diplo = eng.state.get_diplomacy("f1", "f2")
        diplo.relation = DiplomacyRelation.ALLIED

        encounters = eng.check_encounters()
        assert len(encounters) == 0


# ---------------------------------------------------------------------------
# Tests: Victory condition checks
# ---------------------------------------------------------------------------


class TestVictory:

    def test_domination_victory(self):
        """One faction owns all cities -> domination win."""
        factions = {
            "f1": FactionState(id="f1", name="F1", lord="L1", reputation=70.0),
        }
        cities = {
            "C1": City(id="C1", name="C1", state="S", terrain=TerrainType.PLAIN,
                       defense=3, prosperity=5, owner="f1"),
            "C2": City(id="C2", name="C2", state="S", terrain=TerrainType.PLAIN,
                       defense=3, prosperity=5, owner="f1"),
        }
        eng = _make_engine_with_state(factions, cities)

        victory = eng.check_victory()
        assert victory is not None
        assert victory["type"] == "domination"
        assert victory["winner"] == "f1"

    def test_emperor_victory(self):
        """Faction with >60% cities, jade seal, rep >= 90."""
        factions = {
            "f1": FactionState(id="f1", name="F1", lord="L1", reputation=95.0),
            "f2": FactionState(id="f2", name="F2", lord="L2", reputation=50.0),
        }
        cities = {
            "C1": City(id="C1", name="C1", state="S", terrain=TerrainType.PLAIN,
                       defense=3, prosperity=5, owner="f1"),
            "C2": City(id="C2", name="C2", state="S", terrain=TerrainType.PLAIN,
                       defense=3, prosperity=5, owner="f1"),
            "C3": City(id="C3", name="C3", state="S", terrain=TerrainType.PLAIN,
                       defense=3, prosperity=5, owner="f1"),
            "C4": City(id="C4", name="C4", state="S", terrain=TerrainType.PLAIN,
                       defense=3, prosperity=5, owner="f2"),
        }
        eng = _make_engine_with_state(factions, cities)

        # Add jade seal to f1
        eng.state.treasures["jade_seal"] = Treasure(
            id="jade_seal", name="传国玉玺", value=50000, owner="f1",
        )

        victory = eng.check_victory()
        assert victory is not None
        assert victory["type"] == "emperor"
        assert victory["winner"] == "f1"

    def test_no_emperor_without_seal(self):
        """Faction meets city and rep thresholds but lacks jade seal."""
        factions = {
            "f1": FactionState(id="f1", name="F1", lord="L1", reputation=95.0),
            "f2": FactionState(id="f2", name="F2", lord="L2", reputation=50.0),
        }
        cities = {
            "C1": City(id="C1", name="C1", state="S", terrain=TerrainType.PLAIN,
                       defense=3, prosperity=5, owner="f1"),
            "C2": City(id="C2", name="C2", state="S", terrain=TerrainType.PLAIN,
                       defense=3, prosperity=5, owner="f1"),
            "C3": City(id="C3", name="C3", state="S", terrain=TerrainType.PLAIN,
                       defense=3, prosperity=5, owner="f1"),
            "C4": City(id="C4", name="C4", state="S", terrain=TerrainType.PLAIN,
                       defense=3, prosperity=5, owner="f2"),
        }
        eng = _make_engine_with_state(factions, cities)

        # No jade seal added
        victory = eng.check_victory()
        # Should be None because emperor requires seal and domination requires ALL cities
        # f1 has 3/4 = 75% which is > 60% but not 100% for domination
        assert victory is None

    def test_no_victory_early(self):
        """No victory when no conditions met."""
        factions = {
            "f1": FactionState(id="f1", name="F1", lord="L1", reputation=50.0),
            "f2": FactionState(id="f2", name="F2", lord="L2", reputation=50.0),
        }
        cities = {
            "C1": City(id="C1", name="C1", state="S", terrain=TerrainType.PLAIN,
                       defense=3, prosperity=5, owner="f1"),
            "C2": City(id="C2", name="C2", state="S", terrain=TerrainType.PLAIN,
                       defense=3, prosperity=5, owner="f2"),
        }
        eng = _make_engine_with_state(factions, cities)

        victory = eng.check_victory()
        assert victory is None

    def test_turn_limit_victory(self):
        """After MAX_TURNS, highest score wins."""
        factions = {
            "f1": FactionState(id="f1", name="F1", lord="L1", reputation=70.0,
                               gold=50000),
            "f2": FactionState(id="f2", name="F2", lord="L2", reputation=50.0,
                               gold=20000),
        }
        cities = {
            "C1": City(id="C1", name="C1", state="S", terrain=TerrainType.PLAIN,
                       defense=3, prosperity=5, owner="f1"),
            "C2": City(id="C2", name="C2", state="S", terrain=TerrainType.PLAIN,
                       defense=3, prosperity=5, owner="f2"),
        }
        eng = _make_engine_with_state(factions, cities)
        eng.state.turn = MAX_TURNS + 1

        victory = eng.check_victory()
        assert victory is not None
        assert victory["type"] == "turn_limit"
        assert victory["winner"] == "f1"


# ---------------------------------------------------------------------------
# Tests: Faction score
# ---------------------------------------------------------------------------


class TestFactionScore:

    def test_score_calculation(self):
        factions = {
            "f1": FactionState(id="f1", name="F1", lord="L1", gold=10000,
                               reputation=70.0),
        }
        cities = {
            "C1": City(id="C1", name="C1", state="S", terrain=TerrainType.PLAIN,
                       defense=3, prosperity=5, owner="f1"),
            "C2": City(id="C2", name="C2", state="S", terrain=TerrainType.PLAIN,
                       defense=3, prosperity=5, owner="f1"),
        }
        armies = {
            "a1": Army(
                id="a1", faction="f1",
                troops=TroopComposition(regular=5000),
                position="C1", status=ArmyStatus.GARRISON,
            ),
        }
        eng = _make_engine_with_state(factions, cities, armies)

        score = eng.get_faction_score("f1")
        # cities=2 * 1000 + troops=5000 + gold/10=1000 + rep*10=700
        assert score == 2000 + 5000 + 1000 + 700

    def test_score_dead_faction(self):
        factions = {
            "f1": FactionState(id="f1", name="F1", lord="L1", gold=0,
                               reputation=0, is_alive=False),
        }
        cities = {}
        eng = _make_engine_with_state(factions, cities)

        score = eng.get_faction_score("f1")
        assert score == 0.0


# ---------------------------------------------------------------------------
# Tests: Faction elimination
# ---------------------------------------------------------------------------


class TestFactionElimination:

    def test_elimination_on_city_loss(self):
        factions = {
            "f1": FactionState(id="f1", name="F1", lord="L1"),
            "f2": FactionState(id="f2", name="F2", lord="L2"),
        }
        # f2 has no cities
        cities = {
            "C1": City(id="C1", name="C1", state="S", terrain=TerrainType.PLAIN,
                       defense=3, prosperity=5, owner="f1"),
        }
        armies = {
            "a1": Army(
                id="a1", faction="f2",
                troops=TroopComposition(regular=1000),
                position="C1", status=ArmyStatus.FIELD,
            ),
        }
        eng = _make_engine_with_state(factions, cities, armies)

        eliminations = eng.check_faction_elimination()
        assert len(eliminations) == 1
        assert eliminations[0]["faction"] == "f2"
        assert eng.state.factions["f2"].is_alive is False
        # Army should be disbanded
        assert "a1" not in eng.state.armies

    def test_no_elimination_with_cities(self, engine: GameEngine):
        eliminations = engine.check_faction_elimination()
        assert len(eliminations) == 0


# ---------------------------------------------------------------------------
# Tests: Action order by reputation
# ---------------------------------------------------------------------------


class TestActionOrder:

    def test_order_by_reputation(self):
        factions = {
            "f1": FactionState(id="f1", name="F1", lord="L1", reputation=80.0),
            "f2": FactionState(id="f2", name="F2", lord="L2", reputation=60.0),
            "f3": FactionState(id="f3", name="F3", lord="L3", reputation=70.0),
        }
        cities = {
            "C1": City(id="C1", name="C1", state="S", terrain=TerrainType.PLAIN,
                       defense=3, prosperity=5, owner="f1"),
            "C2": City(id="C2", name="C2", state="S", terrain=TerrainType.PLAIN,
                       defense=3, prosperity=5, owner="f2"),
            "C3": City(id="C3", name="C3", state="S", terrain=TerrainType.PLAIN,
                       defense=3, prosperity=5, owner="f3"),
        }
        eng = _make_engine_with_state(factions, cities)

        order = eng.get_action_order()
        assert order[0] == "f1"  # rep 80
        assert order[1] == "f3"  # rep 70
        assert order[2] == "f2"  # rep 60

    def test_dead_factions_excluded(self):
        factions = {
            "f1": FactionState(id="f1", name="F1", lord="L1", reputation=80.0),
            "f2": FactionState(id="f2", name="F2", lord="L2", reputation=90.0,
                               is_alive=False),
        }
        cities = {
            "C1": City(id="C1", name="C1", state="S", terrain=TerrainType.PLAIN,
                       defense=3, prosperity=5, owner="f1"),
        }
        eng = _make_engine_with_state(factions, cities)

        order = eng.get_action_order()
        assert order == ["f1"]


# ---------------------------------------------------------------------------
# Tests: Situation report generation
# ---------------------------------------------------------------------------


class TestSituationReport:

    def test_report_content(self, engine: GameEngine):
        report = engine.generate_situation_report("f1")

        assert report["faction"] == "f1"
        assert report["turn"] == 1
        assert report["season"] == "spring"
        assert report["gold"] == 50000
        assert report["reputation"] == 70.0
        assert report["is_alive"] is True
        assert len(report["cities"]) == 2  # C1 and C2
        assert len(report["armies"]) >= 1
        assert len(report["generals"]) >= 1

    def test_report_diplomacy(self, engine: GameEngine):
        report = engine.generate_situation_report("f1")
        assert "f2" in report["diplomacy"]
        assert "f3" in report["diplomacy"]

    def test_report_nonexistent_faction(self, engine: GameEngine):
        report = engine.generate_situation_report("nonexistent")
        assert "error" in report


# ---------------------------------------------------------------------------
# Tests: AP allocation
# ---------------------------------------------------------------------------


class TestActionPoints:

    def test_ap_allocation(self, engine: GameEngine):
        engine._allocate_action_points("f1")
        f1 = engine.state.factions["f1"]

        assert f1.action_points["lord"] == LORD_AP_PER_HALF_TURN
        # f1 has 2 generals (g_lord1 and g_gen1)
        assert f1.action_points.get("g_lord1") == GENERAL_AP_PER_HALF_TURN
        assert f1.action_points.get("g_gen1") == GENERAL_AP_PER_HALF_TURN


# ---------------------------------------------------------------------------
# Tests: Full turn cycle
# ---------------------------------------------------------------------------


class TestFullTurnCycle:

    def test_run_turn_returns_summary(self, engine: GameEngine):
        summary = engine.run_turn()

        assert summary["turn"] == 1
        assert "phases" in summary
        assert "phase_0" in summary["phases"]
        assert "phase_1" in summary["phases"]
        assert "phase_2" in summary["phases"]
        assert "phase_3" in summary["phases"]
        assert "phase_4" in summary["phases"]
        assert "phase_5" in summary["phases"]
        assert "victory" in summary

    def test_turn_increments(self, engine: GameEngine):
        assert engine.state.turn == 1
        engine.run_turn()
        assert engine.state.turn == 2

    def test_multiple_turns(self, engine: GameEngine):
        for _ in range(3):
            engine.run_turn()
        assert engine.state.turn == 4
        assert len(engine.turn_log) == 3

    def test_phase_transitions(self, engine: GameEngine):
        engine.state.phase = TurnPhase.TURN_START
        engine.run_turn()

        # After run_turn, state should be at TURN_END
        # (phase 5 increments turn and sets phase)
        # The final phase set is TURN_END before returning
        assert engine.state.phase == TurnPhase.TURN_END

    def test_ap_reset_at_turn_end(self, engine: GameEngine):
        # Allocate AP
        engine._allocate_action_points("f1")
        assert len(engine.state.factions["f1"].action_points) > 0

        engine.run_turn()

        # After turn, AP should be reset
        assert len(engine.state.factions["f1"].action_points) == 0
