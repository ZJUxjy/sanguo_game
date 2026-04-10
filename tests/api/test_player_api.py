"""Tests for sanguo_game.api.player_api."""

from __future__ import annotations

import json
import tempfile
from pathlib import Path
from typing import Dict

import pytest

from sanguo_game.api.player_api import PlayerAPI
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
    Treasure,
    TroopComposition,
    TurnPhase,
)
from sanguo_game.map.map_data import GameMap
from sanguo_game.tools.base import ToolResult


# ---------------------------------------------------------------------------
# Reusable minimal data (same pattern as test_game_engine)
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
    {"id": "g_gen1", "name": "Gen1", "faction": "f1", "type": "martial",
     "martial": 80, "intellect": 50, "politics": 40, "charisma": 60,
     "command": 75, "loyalty": 85, "initial_location": "C1"},
    {"id": "g_lord2", "name": "Lord2", "faction": "f2", "type": "lord",
     "martial": 65, "intellect": 65, "politics": 65, "charisma": 65,
     "command": 65, "loyalty": 100, "initial_location": "C3"},
]

MINIMAL_EVENTS = [
    {"id": "evt_test", "name": "TestEvent", "description": "test",
     "trigger_condition": {"season": ["spring", "summer", "autumn", "winter"],
                           "probability": 1.0},
     "effects": {"gold": 1000, "grain": 500}},
]

MINIMAL_TREASURES = [
    {"id": "jade_seal", "name": "传国玉玺",
     "description": "test seal", "value": 50000,
     "owner": "f1", "location": None, "favor": 0,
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
        json.dumps(MINIMAL_FACTIONS, ensure_ascii=False), encoding="utf-8"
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


@pytest.fixture()
def player_f1(engine: GameEngine) -> PlayerAPI:
    """Create a PlayerAPI for faction f1 with all tools registered."""
    player = PlayerAPI("f1", engine)
    player.register_all_tools()
    return player


@pytest.fixture()
def player_f2(engine: GameEngine) -> PlayerAPI:
    """Create a PlayerAPI for faction f2 with all tools registered."""
    player = PlayerAPI("f2", engine)
    player.register_all_tools()
    return player


# ---------------------------------------------------------------------------
# Tests: PlayerAPI state view
# ---------------------------------------------------------------------------


class TestPlayerAPIStateView:
    """Tests for get_state_view."""

    def test_returns_faction_info(self, player_f1: PlayerAPI) -> None:
        """State view includes the correct faction ID."""
        view = player_f1.get_state_view()
        assert view["faction"] == "f1"

    def test_shows_owned_cities(self, player_f1: PlayerAPI) -> None:
        """State view lists cities owned by the faction."""
        view = player_f1.get_state_view()
        city_ids = {c["id"] for c in view["cities"]}
        assert "C1" in city_ids
        assert "C2" in city_ids
        # C3 belongs to f2
        assert "C3" not in city_ids

    def test_shows_armies(self, player_f1: PlayerAPI) -> None:
        """State view lists armies belonging to the faction."""
        view = player_f1.get_state_view()
        assert isinstance(view["armies"], list)
        assert len(view["armies"]) > 0

    def test_shows_generals(self, player_f1: PlayerAPI) -> None:
        """State view lists generals belonging to the faction."""
        view = player_f1.get_state_view()
        general_ids = {g["id"] for g in view["generals"]}
        assert "g_lord1" in general_ids
        assert "g_gen1" in general_ids

    def test_shows_resources(self, player_f1: PlayerAPI) -> None:
        """State view shows gold and reputation."""
        view = player_f1.get_state_view()
        assert "gold" in view
        assert "reputation" in view
        assert isinstance(view["gold"], int)
        assert isinstance(view["reputation"], float)

    def test_shows_diplomacy(self, player_f1: PlayerAPI) -> None:
        """State view includes diplomacy with other factions."""
        view = player_f1.get_state_view()
        assert "diplomacy" in view
        assert "f2" in view["diplomacy"]

    def test_shows_treasures(self, player_f1: PlayerAPI) -> None:
        """State view shows treasures owned by this faction."""
        view = player_f1.get_state_view()
        assert "treasures" in view
        treasure_ids = {t["id"] for t in view["treasures"]}
        assert "jade_seal" in treasure_ids

    def test_shows_visible_enemies(self, player_f1: PlayerAPI) -> None:
        """State view shows visible enemy armies."""
        view = player_f1.get_state_view()
        assert "visible_enemies" in view
        assert isinstance(view["visible_enemies"], list)

    def test_f2_does_not_see_f1_treasures(self, player_f2: PlayerAPI) -> None:
        """F2 should not see F1's treasures."""
        view = player_f2.get_state_view()
        treasure_ids = {t["id"] for t in view.get("treasures", [])}
        assert "jade_seal" not in treasure_ids

    def test_dead_faction_returns_eliminated(self, engine: GameEngine) -> None:
        """A dead faction returns a special view."""
        faction = engine.state.get_faction("f1")
        assert faction is not None
        faction.is_alive = False

        player = PlayerAPI("f1", engine)
        view = player.get_state_view()
        assert view["is_alive"] is False

    def test_nonexistent_faction(self, engine: GameEngine) -> None:
        """A player API with a bad faction ID returns an error."""
        player = PlayerAPI("nonexistent", engine)
        view = player.get_state_view()
        assert "error" in view


# ---------------------------------------------------------------------------
# Tests: PlayerAPI command execution
# ---------------------------------------------------------------------------


class TestPlayerAPICommandExecution:
    """Tests for issue_command."""

    def test_unknown_tool_returns_failure(self, player_f1: PlayerAPI) -> None:
        """Issuing a command with an unknown tool fails gracefully."""
        result = player_f1.issue_command("nonexistent_tool", {})
        assert result.success is False
        assert "Unknown tool" in result.message

    def test_collect_tax_command(self, player_f1: PlayerAPI) -> None:
        """collect_tax with faction_id returns income data."""
        result = player_f1.issue_command(
            "collect_tax", {"faction_id": "f1"}
        )
        assert result.success is True
        assert "cities" in result.data

    def test_collect_tax_auto_injects_faction_id(self, player_f1: PlayerAPI) -> None:
        """collect_tax without explicit faction_id auto-injects it."""
        result = player_f1.issue_command("collect_tax", {})
        assert result.success is True

    def test_view_situation_command(self, player_f1: PlayerAPI) -> None:
        """view_situation works with proper parameters."""
        result = player_f1.issue_command(
            "view_situation", {"faction_id": "f1", "scope": "global"}
        )
        assert result.success is True

    def test_invalid_params_returns_failure(self, player_f1: PlayerAPI) -> None:
        """Passing invalid parameters returns a failure ToolResult."""
        # recruit_troops requires city_id, general_id, amount
        result = player_f1.issue_command(
            "recruit_troops", {"city_id": "NONEXISTENT", "general_id": "g1", "amount": 100}
        )
        assert result.success is False

    def test_develop_city_validation(self, player_f1: PlayerAPI) -> None:
        """develop_city with invalid project type fails validation."""
        result = player_f1.issue_command(
            "develop_city",
            {"city_id": "C1", "project": "invalid_type", "investment": 5000, "general_id": "g_gen1"},
        )
        assert result.success is False


# ---------------------------------------------------------------------------
# Tests: PlayerAPI available actions
# ---------------------------------------------------------------------------


class TestPlayerAPIAvailableActions:
    """Tests for get_available_actions."""

    def test_returns_list_with_tools(self, player_f1: PlayerAPI) -> None:
        """Available actions returns a non-empty list."""
        actions = player_f1.get_available_actions()
        assert isinstance(actions, list)
        assert len(actions) > 0

    def test_contains_tool_info(self, player_f1: PlayerAPI) -> None:
        """Each action entry has tool metadata."""
        actions = player_f1.get_available_actions()
        # The first entry is the full dict with available_tools and action_points
        entry = actions[0]
        assert "available_tools" in entry
        assert "action_points" in entry

        tools = entry["available_tools"]
        tool_names = {t["tool_name"] for t in tools}
        assert "march_army" in tool_names
        assert "siege_city" in tool_names
        assert "recruit_troops" in tool_names

    def test_dead_faction_no_actions(self, engine: GameEngine) -> None:
        """A dead faction gets no available actions."""
        faction = engine.state.get_faction("f1")
        assert faction is not None
        faction.is_alive = False

        player = PlayerAPI("f1", engine)
        player.register_all_tools()
        actions = player.get_available_actions()
        assert actions == []


# ---------------------------------------------------------------------------
# Tests: PlayerAPI messages
# ---------------------------------------------------------------------------


class TestPlayerAPIMessages:
    """Tests for get_messages and send_message."""

    def test_get_messages_empty(self, player_f1: PlayerAPI) -> None:
        """No pending messages initially returns empty list."""
        messages = player_f1.get_messages()
        assert isinstance(messages, list)

    def test_send_message_success(self, player_f1: PlayerAPI) -> None:
        """Sending a message to a valid faction succeeds."""
        result = player_f1.send_message("f2", "Let's form an alliance!")
        assert result.success is True
        assert "message_id" in result.data

    def test_send_message_invalid_target(self, player_f1: PlayerAPI) -> None:
        """Sending a message to a nonexistent faction fails."""
        result = player_f1.send_message("nonexistent", "Hello?")
        assert result.success is False

    def test_send_message_creates_pending(self, player_f1: PlayerAPI, engine: GameEngine) -> None:
        """After sending, the message appears in the broker's pending."""
        player_f1.send_message("f2", "Test message")
        pending = engine.message_broker.get_pending_for("f2")
        assert len(pending) > 0
        assert pending[0].content == "Test message"

    def test_receive_message(self, player_f2: PlayerAPI, engine: GameEngine) -> None:
        """Messages sent to f2 can be retrieved by f2's player."""
        # Manually inject a message for immediate delivery
        from sanguo_game.engine.game_state import Message
        msg = Message(
            id="test_msg_1",
            sender="f1",
            recipient="f2",
            content="Alliance proposal",
            turn_sent=1,
            delivery_turn=1,
            urgency="normal",
            is_delivered=False,
        )
        engine.message_broker.pending_messages.append(msg)

        messages = player_f2.get_messages()
        assert len(messages) == 1
        assert messages[0]["sender"] == "f1"
        assert messages[0]["content"] == "Alliance proposal"
