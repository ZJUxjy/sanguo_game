"""Tests for sanguo_game.api.game_server."""

from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path
from typing import Dict
from unittest.mock import MagicMock, patch

import pytest

from sanguo_game.api.game_server import GameServer, parse_args
from sanguo_game.api.spectator_api import SpectatorAPI
from sanguo_game.engine.game_engine import GameEngine, create_game_engine
from sanguo_game.engine.game_state import (
    Army,
    ArmyStatus,
    City,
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


# ---------------------------------------------------------------------------
# Tests: CLI argument parsing
# ---------------------------------------------------------------------------


class TestParseArgs:
    """Tests for parse_args."""

    def test_default_values(self) -> None:
        """Default args are correct."""
        with patch.object(sys, "argv", ["prog"]):
            args = parse_args()
        assert args.mode == "ai_sim"
        assert args.factions is None
        assert args.max_turns == 100
        assert args.llm_provider is None
        assert args.llm_model is None
        assert args.output == "text"
        assert args.save is None
        assert args.load is None
        assert args.speed == 2.0

    def test_pvp_mode(self) -> None:
        """--mode pvp is parsed correctly."""
        with patch.object(sys, "argv", ["prog", "--mode", "pvp"]):
            args = parse_args()
        assert args.mode == "pvp"

    def test_pve_mode_with_factions(self) -> None:
        """--mode pve with --factions is parsed."""
        with patch.object(
            sys, "argv",
            ["prog", "--mode", "pve", "--factions", "cao_cao", "liu_bei"],
        ):
            args = parse_args()
        assert args.mode == "pve"
        assert args.factions == ["cao_cao", "liu_bei"]

    def test_custom_max_turns(self) -> None:
        """--max-turns overrides the default."""
        with patch.object(sys, "argv", ["prog", "--max-turns", "50"]):
            args = parse_args()
        assert args.max_turns == 50

    def test_llm_options(self) -> None:
        """LLM provider and model are parsed."""
        with patch.object(
            sys, "argv",
            ["prog", "--llm-provider", "anthropic", "--llm-model", "claude-3"],
        ):
            args = parse_args()
        assert args.llm_provider == "anthropic"
        assert args.llm_model == "claude-3"

    def test_jsonl_output(self) -> None:
        """--output jsonl is parsed."""
        with patch.object(sys, "argv", ["prog", "--output", "jsonl"]):
            args = parse_args()
        assert args.output == "jsonl"

    def test_save_and_load(self) -> None:
        """--save and --load paths are parsed."""
        with patch.object(
            sys, "argv",
            ["prog", "--save", "/tmp/save.json", "--load", "/tmp/load.json"],
        ):
            args = parse_args()
        assert args.save == "/tmp/save.json"
        assert args.load == "/tmp/load.json"

    def test_speed_option(self) -> None:
        """--speed is parsed as float."""
        with patch.object(sys, "argv", ["prog", "--speed", "0.5"]):
            args = parse_args()
        assert args.speed == 0.5


# ---------------------------------------------------------------------------
# Tests: GameServer initialization
# ---------------------------------------------------------------------------


class TestGameServerInit:
    """Tests for GameServer initialization."""

    def test_default_construction(self) -> None:
        """GameServer can be constructed with defaults."""
        server = GameServer()
        assert server.mode == "ai_sim"
        assert server.engine is None
        assert server.agents == {}
        assert server.players == {}
        assert server.spectator is None

    def test_custom_construction(self) -> None:
        """GameServer stores custom parameters."""
        server = GameServer(
            mode="pve",
            human_factions=["f1"],
            max_turns=50,
            output_format="jsonl",
            speed=1.0,
        )
        assert server.mode == "pve"
        assert "f1" in server.human_factions
        assert server.max_turns == 50
        assert server.output_format == "jsonl"

    @patch("sanguo_game.api.game_server.create_game_engine")
    def test_initialize_creates_engine(
        self, mock_create: MagicMock, data_dir: Path,
    ) -> None:
        """initialize() creates a game engine."""
        engine = create_game_engine(data_dir)
        mock_create.return_value = engine

        server = GameServer(mode="ai_sim")
        server.initialize()

        assert server.engine is not None
        assert server.spectator is not None

    @patch("sanguo_game.api.game_server.create_game_engine")
    def test_initialize_ai_sim_creates_agents(
        self, mock_create: MagicMock, data_dir: Path,
    ) -> None:
        """In ai_sim mode, all factions get AI agents."""
        engine = create_game_engine(data_dir)
        mock_create.return_value = engine

        server = GameServer(mode="ai_sim")
        server.initialize()

        # All factions should have agents
        assert len(server.agents) == len(engine.state.factions)
        assert len(server.players) == 0

    @patch("sanguo_game.api.game_server.create_game_engine")
    def test_initialize_pve_creates_player_and_agents(
        self, mock_create: MagicMock, data_dir: Path,
    ) -> None:
        """In pve mode, human factions get PlayerAPI, rest get agents."""
        engine = create_game_engine(data_dir)
        mock_create.return_value = engine

        server = GameServer(mode="pve", human_factions=["f1"])
        server.initialize()

        assert "f1" in server.players
        assert "f2" in server.agents

    @patch("sanguo_game.api.game_server.create_game_engine")
    def test_initialize_pvp_creates_all_players(
        self, mock_create: MagicMock, data_dir: Path,
    ) -> None:
        """In pvp mode, all listed factions get PlayerAPI."""
        engine = create_game_engine(data_dir)
        mock_create.return_value = engine

        server = GameServer(
            mode="pvp", human_factions=["f1", "f2"],
        )
        server.initialize()

        assert len(server.players) == 2
        assert len(server.agents) == 0

    def test_run_without_initialize_raises(self) -> None:
        """Calling run() before initialize() raises RuntimeError."""
        server = GameServer()
        with pytest.raises(RuntimeError, match="not initialized"):
            server.run()


# ---------------------------------------------------------------------------
# Tests: GameServer save / load
# ---------------------------------------------------------------------------


class TestGameServerSaveLoad:
    """Tests for save_game and load_game."""

    @patch("sanguo_game.api.game_server.create_game_engine")
    def test_save_game_creates_file(
        self, mock_create: MagicMock, data_dir: Path, tmp_path: Path,
    ) -> None:
        """save_game writes a JSON file."""
        engine = create_game_engine(data_dir)
        mock_create.return_value = engine

        server = GameServer()
        server.initialize()

        save_path = str(tmp_path / "save.json")
        server.save_game(save_path)

        assert Path(save_path).exists()
        content = json.loads(Path(save_path).read_text(encoding="utf-8"))
        assert "factions" in content
        assert "cities" in content
        assert "_meta" in content

    @patch("sanguo_game.api.game_server.create_game_engine")
    def test_save_and_load_roundtrip(
        self, mock_create: MagicMock, data_dir: Path, tmp_path: Path,
    ) -> None:
        """Saved game can be loaded back."""
        engine = create_game_engine(data_dir)
        mock_create.return_value = engine

        server = GameServer()
        server.initialize()

        # Modify state to distinguish from initial
        engine.state.turn = 5

        save_path = str(tmp_path / "save.json")
        server.save_game(save_path)

        # Load into a new server
        server2 = GameServer(load_path=save_path)
        loaded_engine = server2.load_game(save_path)
        assert loaded_engine.state.turn == 5

    def test_save_without_engine(self) -> None:
        """save_game with no engine does nothing (no crash)."""
        server = GameServer()
        server.save_game("/tmp/should_not_exist.json")


# ---------------------------------------------------------------------------
# Tests: GameServer output
# ---------------------------------------------------------------------------


class TestGameServerOutput:
    """Tests for output_turn_summary."""

    @patch("sanguo_game.api.game_server.create_game_engine")
    def test_text_output(self, mock_create: MagicMock, data_dir: Path, capsys) -> None:
        """Text output prints turn info."""
        engine = create_game_engine(data_dir)
        mock_create.return_value = engine

        server = GameServer(output_format="text")
        server.initialize()

        summary = {
            "turn": 1,
            "phases": {
                "phase_0": {"season": "spring"},
                "phase_2": {"battles": []},
                "phase_4": {"battles": []},
            },
            "victory": None,
        }
        server.output_turn_summary(summary)

        captured = capsys.readouterr()
        assert "Turn 1" in captured.out

    @patch("sanguo_game.api.game_server.create_game_engine")
    def test_jsonl_output(self, mock_create: MagicMock, data_dir: Path, capsys) -> None:
        """JSONL output prints valid JSON line."""
        engine = create_game_engine(data_dir)
        mock_create.return_value = engine

        server = GameServer(output_format="jsonl")
        server.initialize()

        summary = {"turn": 1, "phases": {}, "victory": None}
        server.output_turn_summary(summary)

        captured = capsys.readouterr()
        parsed = json.loads(captured.out.strip())
        assert parsed["turn"] == 1
