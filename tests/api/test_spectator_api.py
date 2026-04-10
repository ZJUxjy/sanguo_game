"""Tests for sanguo_game.api.spectator_api."""

from __future__ import annotations

import json
import tempfile
from pathlib import Path
from typing import Dict

import pytest

from sanguo_game.api.spectator_api import SpectatorAPI
from sanguo_game.engine.game_engine import GameEngine, create_game_engine
from sanguo_game.engine.game_state import (
    Army,
    ArmyStatus,
    BattleRecord,
    BattleType,
    City,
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
# Reusable minimal data
# ---------------------------------------------------------------------------

MINIMAL_CITIES = [
    {"id": "C1", "name": "City1", "state": "S1", "terrain": "plain",
     "defense": 3, "prosperity": 5, "initial_owner": "f1",
     "initial_garrison": 5000, "is_capital": True, "special": None},
    {"id": "C2", "name": "City2", "state": "S2", "terrain": "plain",
     "defense": 3, "prosperity": 5, "initial_owner": "f1",
     "initial_garrison": 3000, "is_capital": False, "special": None},
    {"id": "C3", "name": "City3", "state": "S3", "terrain": "mountain",
     "defense": 4, "prosperity": 6, "initial_owner": "f2",
     "initial_garrison": 4000, "is_capital": True, "special": None},
]

MINIMAL_ROADS = [
    {"from": "C1", "to": "C2", "distance": 3, "terrain": "plain"},
    {"from": "C2", "to": "C1", "distance": 3, "terrain": "plain"},
    {"from": "C2", "to": "C3", "distance": 4, "terrain": "plain"},
    {"from": "C3", "to": "C2", "distance": 4, "terrain": "plain"},
    {"from": "C1", "to": "C3", "distance": 5, "terrain": "plain"},
    {"from": "C3", "to": "C1", "distance": 5, "terrain": "plain"},
]

MINIMAL_FACTIONS = [
    {"id": "f1", "name": "Faction1", "lord": "Lord1", "capital": "C1",
     "initial_cities": ["C1", "C2"], "initial_gold": 50000,
     "initial_grain": 20000, "initial_reputation": 70,
     "personality": "test", "specialty": None},
    {"id": "f2", "name": "Faction2", "lord": "Lord2", "capital": "C3",
     "initial_cities": ["C3"], "initial_gold": 30000,
     "initial_grain": 10000, "initial_reputation": 60,
     "personality": "test", "specialty": None},
]

MINIMAL_GENERALS = [
    {"id": "g_lord1", "name": "Lord1", "faction": "f1", "type": "lord",
     "martial": 70, "intellect": 70, "politics": 70, "charisma": 70,
     "command": 70, "loyalty": 100, "initial_location": "C1"},
    {"id": "g_lord2", "name": "Lord2", "faction": "f2", "type": "lord",
     "martial": 65, "intellect": 65, "politics": 65, "charisma": 65,
     "command": 65, "loyalty": 100, "initial_location": "C3"},
]

MINIMAL_EVENTS = [
    {"id": "evt_test", "name": "TestEvent", "description": "test",
     "trigger_condition": {"season": ["spring", "summer", "autumn", "winter"],
                           "probability": 1.0},
     "effects": {"gold": 1000}},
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
        json.dumps(MINIMAL_FACTIONS, ensure_ascii=False), encoding="utf-8"
    )
    (tmp_path / "generals.json").write_text(
        json.dumps(MINIMAL_GENERALS, ensure_ascii=False), encoding="utf-8"
    )
    (tmp_path / "events.json").write_text(
        json.dumps(MINIMAL_EVENTS, ensure_ascii=False), encoding="utf-8"
    )
    return tmp_path


@pytest.fixture()
def engine(data_dir: Path) -> GameEngine:
    """Create a GameEngine from the minimal data directory."""
    return create_game_engine(data_dir)


@pytest.fixture()
def spectator(engine: GameEngine) -> SpectatorAPI:
    """Create a SpectatorAPI for the engine."""
    return SpectatorAPI(engine)


# ---------------------------------------------------------------------------
# Tests: Turn summary
# ---------------------------------------------------------------------------


class TestSpectatorTurnSummary:
    """Tests for get_turn_summary."""

    def test_current_turn_summary(self, spectator: SpectatorAPI, engine: GameEngine) -> None:
        """get_turn_summary with no args returns current turn info."""
        summary = spectator.get_turn_summary()
        assert "turn" in summary
        assert summary["turn"] == engine.state.turn

    def test_specific_turn_no_data(self, spectator: SpectatorAPI) -> None:
        """Requesting a turn with no data returns info message."""
        summary = spectator.get_turn_summary(turn=999)
        assert summary["turn"] == 999
        assert "info" in summary

    def test_summary_after_turn(self, spectator: SpectatorAPI, engine: GameEngine) -> None:
        """After running a turn, the turn log contains the turn data."""
        engine.run_turn()
        summary = spectator.get_turn_summary(turn=1)
        assert summary["turn"] == 1


# ---------------------------------------------------------------------------
# Tests: Battle log
# ---------------------------------------------------------------------------


class TestSpectatorBattleLog:
    """Tests for get_battle_log."""

    def test_initial_battle_log_empty(self, spectator: SpectatorAPI) -> None:
        """Battle log starts empty."""
        log = spectator.get_battle_log()
        assert isinstance(log, list)

    def test_battle_log_with_records(self, spectator: SpectatorAPI, engine: GameEngine) -> None:
        """Battle log returns records after battles are recorded."""
        # Manually add a battle record
        record = BattleRecord(
            turn=1,
            phase="first_half",
            battle_type=BattleType.ENCOUNTER,
            attacker_faction="f1",
            defender_faction="f2",
            location="C2",
            attacker_cp=100.0,
            defender_cp=80.0,
            result="大胜",
            attacker_casualties=100,
            defender_casualties=500,
            city_captured=False,
        )
        engine.state.battle_log.append(record)

        log = spectator.get_battle_log()
        assert len(log) == 1
        assert log[0]["turn"] == 1
        assert log[0]["attacker"] == "f1"
        assert log[0]["defender"] == "f2"
        assert log[0]["battle_type"] == "encounter"

    def test_battle_log_multiple(self, spectator: SpectatorAPI, engine: GameEngine) -> None:
        """Multiple battle records are returned in order."""
        for i in range(3):
            engine.state.battle_log.append(
                BattleRecord(
                    turn=1,
                    phase="first_half",
                    battle_type=BattleType.ENCOUNTER,
                    attacker_faction="f1",
                    defender_faction="f2",
                    location=f"C{i+1}",
                    attacker_cp=100.0,
                    defender_cp=80.0,
                    result="小胜",
                    attacker_casualties=50,
                    defender_casualties=200,
                )
            )

        log = spectator.get_battle_log()
        assert len(log) == 3


# ---------------------------------------------------------------------------
# Tests: Faction status
# ---------------------------------------------------------------------------


class TestSpectatorFactionStatus:
    """Tests for get_faction_status."""

    def test_returns_all_factions(self, spectator: SpectatorAPI, engine: GameEngine) -> None:
        """get_faction_status returns all factions."""
        statuses = spectator.get_faction_status()
        assert len(statuses) == len(engine.state.factions)

    def test_faction_data_fields(self, spectator: SpectatorAPI) -> None:
        """Each faction status has expected fields."""
        statuses = spectator.get_faction_status()
        for status in statuses:
            assert "id" in status
            assert "name" in status
            assert "lord" in status
            assert "is_alive" in status
            assert "gold" in status
            assert "reputation" in status
            assert "cities" in status
            assert "armies" in status
            assert "generals" in status
            assert "total_troops" in status
            assert "score" in status
            assert "diplomacy" in status

    def test_f1_has_two_cities(self, spectator: SpectatorAPI) -> None:
        """F1 starts with 2 cities."""
        statuses = spectator.get_faction_status()
        f1_status = next(s for s in statuses if s["id"] == "f1")
        assert f1_status["cities"] == 2

    def test_f2_has_one_city(self, spectator: SpectatorAPI) -> None:
        """F2 starts with 1 city."""
        statuses = spectator.get_faction_status()
        f2_status = next(s for s in statuses if s["id"] == "f2")
        assert f2_status["cities"] == 1

    def test_diplomacy_shows_relations(self, spectator: SpectatorAPI) -> None:
        """Faction status includes diplomacy relations."""
        statuses = spectator.get_faction_status()
        f1_status = next(s for s in statuses if s["id"] == "f1")
        assert "f2" in f1_status["diplomacy"]

    def test_score_calculation(self, spectator: SpectatorAPI) -> None:
        """Scores are positive for alive factions."""
        statuses = spectator.get_faction_status()
        for s in statuses:
            if s["is_alive"]:
                assert s["score"] > 0


# ---------------------------------------------------------------------------
# Tests: Map state
# ---------------------------------------------------------------------------


class TestSpectatorMapState:
    """Tests for get_map_state."""

    def test_returns_cities(self, spectator: SpectatorAPI, engine: GameEngine) -> None:
        """Map state includes all cities."""
        map_state = spectator.get_map_state()
        assert "cities" in map_state
        assert len(map_state["cities"]) == len(engine.state.cities)

    def test_city_has_owner(self, spectator: SpectatorAPI) -> None:
        """Each city in map state shows ownership."""
        map_state = spectator.get_map_state()
        c1 = map_state["cities"]["C1"]
        assert c1["owner"] == "f1"

    def test_returns_armies(self, spectator: SpectatorAPI, engine: GameEngine) -> None:
        """Map state includes all armies."""
        map_state = spectator.get_map_state()
        assert "armies" in map_state
        assert len(map_state["armies"]) > 0

    def test_army_fields(self, spectator: SpectatorAPI) -> None:
        """Each army entry has expected fields."""
        map_state = spectator.get_map_state()
        for army in map_state["armies"]:
            assert "id" in army
            assert "faction" in army
            assert "position" in army
            assert "status" in army
            assert "troops" in army

    def test_turn_and_season(self, spectator: SpectatorAPI, engine: GameEngine) -> None:
        """Map state shows current turn and season."""
        map_state = spectator.get_map_state()
        assert map_state["turn"] == engine.state.turn
        assert map_state["season"] == engine.state.season.value


# ---------------------------------------------------------------------------
# Tests: Event stream
# ---------------------------------------------------------------------------


class TestSpectatorEventStream:
    """Tests for get_event_stream and record_event."""

    def test_initial_event_stream_empty(self, spectator: SpectatorAPI) -> None:
        """Event stream starts empty."""
        stream = spectator.get_event_stream()
        assert isinstance(stream, list)
        assert len(stream) == 0

    def test_record_event(self, spectator: SpectatorAPI) -> None:
        """record_event adds an event to the stream."""
        event = {"turn": 1, "type": "test", "data": "hello"}
        spectator.record_event(event)
        stream = spectator.get_event_stream()
        assert len(stream) == 1
        assert stream[0]["type"] == "test"

    def test_multiple_events(self, spectator: SpectatorAPI) -> None:
        """Multiple events accumulate in order."""
        for i in range(5):
            spectator.record_event({"turn": i + 1, "type": "test"})
        stream = spectator.get_event_stream()
        assert len(stream) == 5
        assert stream[0]["turn"] == 1
        assert stream[4]["turn"] == 5

    def test_event_stream_is_copy(self, spectator: SpectatorAPI) -> None:
        """get_event_stream returns a copy, not the internal list."""
        spectator.record_event({"test": True})
        stream = spectator.get_event_stream()
        stream.clear()
        # Internal should still have the event
        assert len(spectator.get_event_stream()) == 1
