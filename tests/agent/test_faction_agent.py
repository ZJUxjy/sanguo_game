"""Tests for agent/faction_agent.py -- Agent tool registration and execution."""

from __future__ import annotations

import json
from unittest.mock import MagicMock, patch

import pytest

from sanguo_game.agent.faction_agent import FactionAgent
from sanguo_game.agent.llm_client import LLMClient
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
from sanguo_game.tools.base import ToolBase, ToolResult


# ---------------------------------------------------------------------------
# Helper tools for testing
# ---------------------------------------------------------------------------


class DummyTool(ToolBase):
    """A trivial tool for test purposes."""

    name: str = "dummy_tool"
    description: str = "A dummy tool for testing."
    parameters: dict = {
        "type": "object",
        "properties": {
            "faction_id": {"type": "string"},
            "value": {"type": "integer"},
        },
        "required": ["faction_id", "value"],
    }

    def validate_params(self, params: dict, game_state: GameState) -> ToolResult:
        if "value" not in params:
            return ToolResult(success=False, message="Missing 'value'")
        return ToolResult(success=True, message="OK")

    def execute(self, params: dict, game_state: GameState, **kwargs) -> ToolResult:
        return ToolResult(
            success=True,
            message=f"Executed with value={params['value']}",
            data={"value": params["value"]},
        )


class FailingTool(ToolBase):
    """A tool that always fails validation."""

    name: str = "failing_tool"
    description: str = "Always fails."
    parameters: dict = {
        "type": "object",
        "properties": {},
        "required": [],
    }

    def validate_params(self, params: dict, game_state: GameState) -> ToolResult:
        return ToolResult(success=False, message="Validation failed")

    def execute(self, params: dict, game_state: GameState, **kwargs) -> ToolResult:
        return ToolResult(success=True, message="Should not reach here")


# ---------------------------------------------------------------------------
# Helper game state
# ---------------------------------------------------------------------------


def _make_game_state() -> GameState:
    gs = GameState(
        turn=1,
        phase=TurnPhase.FIRST_HALF_ACTION,
        season=Season.SPRING,
    )
    gs.factions["cao_cao"] = FactionState(
        id="cao_cao",
        name="曹操",
        lord="曹操",
        gold=10000,
        action_points={"lord": 2},
        is_alive=True,
    )
    gs.cities["xuchang"] = City(
        id="xuchang",
        name="许昌",
        state="豫州",
        terrain=TerrainType.PLAIN,
        defense=3,
        prosperity=7,
        owner="cao_cao",
    )
    gs.generals["gen_1"] = General(
        id="gen_1",
        name="夏侯惇",
        faction="cao_cao",
        type=GeneralType.MARTIAL,
        martial=85,
        intellect=60,
        politics=50,
        charisma=55,
        command=80,
        loyalty=90,
        location="xuchang",
    )
    return gs


# ---------------------------------------------------------------------------
# Tests: Tool Registration
# ---------------------------------------------------------------------------


class TestToolRegistration:
    """Test tool registration and retrieval."""

    def test_register_single_tool(self):
        agent = FactionAgent("cao_cao")
        tool = DummyTool()
        agent.register_tool(tool)
        assert "dummy_tool" in agent.tools
        assert agent.tools["dummy_tool"] is tool

    def test_register_multiple_tools(self):
        agent = FactionAgent("cao_cao")
        agent.register_tool(DummyTool())
        agent.register_tool(FailingTool())
        assert len(agent.tools) == 2

    def test_register_all_tools_count(self):
        """register_all_tools should register exactly 16 tools."""
        agent = FactionAgent("cao_cao")
        agent.register_all_tools()
        assert len(agent.tools) == 16

    def test_register_all_tools_names(self):
        agent = FactionAgent("cao_cao")
        agent.register_all_tools()
        expected_names = {
            "march_army", "siege_city", "surround_army", "breakout",
            "set_ambush", "mass_battle",
            "recruit_troops", "collect_tax", "develop_city", "assign_general",
            "send_message", "form_alliance", "declare_war", "negotiate_peace",
            "scout", "view_situation",
        }
        assert set(agent.tools.keys()) == expected_names


# ---------------------------------------------------------------------------
# Tests: Tool Execution
# ---------------------------------------------------------------------------


class TestToolExecution:
    """Test the execute_tool method."""

    def test_execute_known_tool(self):
        agent = FactionAgent("cao_cao")
        agent.register_tool(DummyTool())
        gs = _make_game_state()
        result = agent.execute_tool("dummy_tool", {"value": 42}, gs)
        assert result.success is True
        assert result.data["value"] == 42

    def test_execute_unknown_tool(self):
        agent = FactionAgent("cao_cao")
        gs = _make_game_state()
        result = agent.execute_tool("nonexistent", {}, gs)
        assert result.success is False
        assert "Unknown tool" in result.message

    def test_execute_failing_validation(self):
        agent = FactionAgent("cao_cao")
        agent.register_tool(FailingTool())
        gs = _make_game_state()
        result = agent.execute_tool("failing_tool", {}, gs)
        assert result.success is False
        assert "Validation failed" in result.message

    def test_execute_injects_faction_id(self):
        """If the tool expects faction_id but it's missing, agent injects it."""

        class FactionTool(ToolBase):
            name: str = "faction_tool"
            description: str = "Needs faction_id"
            parameters: dict = {
                "type": "object",
                "properties": {
                    "faction_id": {"type": "string"},
                },
                "required": [],
            }

            def validate_params(self, params, game_state):
                return ToolResult(success=True, message="OK")

            def execute(self, params, game_state, **kwargs):
                return ToolResult(
                    success=True,
                    message=f"faction={params.get('faction_id', 'MISSING')}",
                    data={"faction_id": params.get("faction_id")},
                )

        agent = FactionAgent("cao_cao")
        agent.register_tool(FactionTool())
        gs = _make_game_state()
        result = agent.execute_tool("faction_tool", {}, gs)
        assert result.success is True
        assert result.data["faction_id"] == "cao_cao"

    def test_execute_does_not_overwrite_explicit_faction_id(self):
        """If caller provides faction_id, it should not be overwritten."""

        class FactionTool(ToolBase):
            name: str = "faction_tool2"
            description: str = "Needs faction_id"
            parameters: dict = {
                "type": "object",
                "properties": {
                    "faction_id": {"type": "string"},
                },
                "required": [],
            }

            def validate_params(self, params, game_state):
                return ToolResult(success=True, message="OK")

            def execute(self, params, game_state, **kwargs):
                return ToolResult(
                    success=True,
                    message="done",
                    data={"faction_id": params.get("faction_id")},
                )

        agent = FactionAgent("cao_cao")
        agent.register_tool(FactionTool())
        gs = _make_game_state()
        result = agent.execute_tool(
            "faction_tool2", {"faction_id": "other_faction"}, gs
        )
        assert result.data["faction_id"] == "other_faction"

    def test_execute_handles_exception(self):
        """Tool raising an exception should return a failed ToolResult."""

        class ExplodingTool(ToolBase):
            name: str = "explode"
            description: str = "Always raises"
            parameters: dict = {"type": "object", "properties": {}}

            def validate_params(self, params, game_state):
                return ToolResult(success=True, message="OK")

            def execute(self, params, game_state, **kwargs):
                raise RuntimeError("boom")

        agent = FactionAgent("cao_cao")
        agent.register_tool(ExplodingTool())
        gs = _make_game_state()
        result = agent.execute_tool("explode", {}, gs)
        assert result.success is False
        assert "boom" in result.message


# ---------------------------------------------------------------------------
# Tests: Think and Act
# ---------------------------------------------------------------------------


class TestThinkAndAct:
    """Test the think_and_act decision loop."""

    def test_single_tool_call(self):
        """LLM makes one tool call, agent executes it."""
        agent = FactionAgent("cao_cao")
        agent.register_tool(DummyTool())
        gs = _make_game_state()

        # Mock LLM to return a tool call on first call, then text
        mock_llm = MagicMock(spec=LLMClient)
        mock_llm.chat.side_effect = [
            {
                "content": "",
                "tool_calls": [{
                    "name": "dummy_tool",
                    "arguments": {"faction_id": "cao_cao", "value": 10},
                }],
            },
            {"content": "行动完成", "tool_calls": []},
        ]
        mock_llm.parse_tool_call.side_effect = [
            {"name": "dummy_tool", "arguments": {"faction_id": "cao_cao", "value": 10}},
            None,
        ]
        agent.llm = mock_llm

        results = agent.think_and_act(gs)
        assert len(results) == 1
        assert results[0]["tool_name"] == "dummy_tool"
        assert results[0]["result"]["success"] is True

    def test_no_tool_call(self):
        """LLM decides not to act."""
        agent = FactionAgent("cao_cao")
        agent.register_tool(DummyTool())
        gs = _make_game_state()

        mock_llm = MagicMock(spec=LLMClient)
        mock_llm.chat.return_value = {"content": "按兵不动", "tool_calls": []}
        mock_llm.parse_tool_call.return_value = None
        agent.llm = mock_llm

        results = agent.think_and_act(gs)
        assert len(results) == 0

    def test_max_tool_calls_limit(self):
        """Agent stops after max_tool_calls_per_phase iterations."""
        agent = FactionAgent("cao_cao")
        agent.max_tool_calls_per_phase = 2
        agent.register_tool(DummyTool())
        gs = _make_game_state()

        # LLM always returns a tool call
        tool_call = {
            "name": "dummy_tool",
            "arguments": {"faction_id": "cao_cao", "value": 1},
        }
        mock_llm = MagicMock(spec=LLMClient)
        mock_llm.chat.return_value = {
            "content": "",
            "tool_calls": [tool_call],
        }
        mock_llm.parse_tool_call.return_value = tool_call
        agent.llm = mock_llm

        results = agent.think_and_act(gs)
        assert len(results) == 2  # capped at max_tool_calls_per_phase

    def test_with_pending_messages(self):
        """Pending messages are included in the prompt."""
        agent = FactionAgent("cao_cao")
        agent.register_tool(DummyTool())
        gs = _make_game_state()

        mock_llm = MagicMock(spec=LLMClient)
        mock_llm.chat.return_value = {"content": "收到", "tool_calls": []}
        mock_llm.parse_tool_call.return_value = None
        agent.llm = mock_llm

        pending = [{"sender": "liu_bei", "content": "结盟？"}]
        results = agent.think_and_act(gs, pending_messages=pending)
        assert len(results) == 0

        # Check that the messages were sent to the LLM
        call_args = mock_llm.chat.call_args
        messages = call_args[1]["messages"] if "messages" in call_args[1] else call_args[0][0]
        # Find user message with pending messages
        user_msgs = [m for m in messages if m["role"] == "user"]
        assert any("liu_bei" in m.get("content", "") for m in user_msgs)

    def test_llm_error_stops_loop(self):
        """LLM call failure stops the loop gracefully."""
        agent = FactionAgent("cao_cao")
        agent.register_tool(DummyTool())
        gs = _make_game_state()

        mock_llm = MagicMock(spec=LLMClient)
        mock_llm.chat.side_effect = RuntimeError("API error")
        agent.llm = mock_llm

        results = agent.think_and_act(gs)
        assert len(results) == 0


# ---------------------------------------------------------------------------
# Tests: Handle Message
# ---------------------------------------------------------------------------


class TestHandleMessage:
    """Test diplomatic message handling."""

    def test_handle_message_returns_text(self):
        agent = FactionAgent("cao_cao")
        gs = _make_game_state()

        mock_llm = MagicMock(spec=LLMClient)
        mock_llm.chat.return_value = {
            "content": "同意结盟",
            "tool_calls": [],
        }
        mock_llm.parse_tool_call.return_value = None
        agent.llm = mock_llm

        msg = {"sender": "liu_bei", "content": "我们结盟吧"}
        response = agent.handle_message(msg, gs)
        assert "同意结盟" in response

    def test_handle_message_with_tool_call(self):
        agent = FactionAgent("cao_cao")
        agent.register_tool(DummyTool())
        gs = _make_game_state()

        tool_call = {
            "name": "dummy_tool",
            "arguments": {"faction_id": "cao_cao", "value": 5},
        }
        mock_llm = MagicMock(spec=LLMClient)
        mock_llm.chat.return_value = {
            "content": "让我先确认一下",
            "tool_calls": [tool_call],
        }
        mock_llm.parse_tool_call.return_value = tool_call
        agent.llm = mock_llm

        msg = {"sender": "liu_bei", "content": "进攻？"}
        response = agent.handle_message(msg, gs)
        assert "确认" in response

    def test_handle_message_error(self):
        agent = FactionAgent("cao_cao")
        gs = _make_game_state()

        mock_llm = MagicMock(spec=LLMClient)
        mock_llm.chat.side_effect = RuntimeError("fail")
        agent.llm = mock_llm

        msg = {"sender": "liu_bei", "content": "test"}
        response = agent.handle_message(msg, gs)
        assert "无法回复" in response


# ---------------------------------------------------------------------------
# Tests: Memory helpers
# ---------------------------------------------------------------------------


class TestCommitTurnMemory:
    """Test the commit_turn_memory helper."""

    def test_commit(self):
        agent = FactionAgent("cao_cao")
        agent.commit_turn_memory(turn=1, summary="征兵完成")
        assert len(agent.memory.layer2_recent) == 1
        assert agent.memory.layer2_recent[0].summary == "征兵完成"

    def test_commit_with_events(self):
        agent = FactionAgent("cao_cao")
        agent.commit_turn_memory(
            turn=2,
            summary="攻占许昌",
            events=["攻占许昌", "俘虏敌将"],
        )
        assert len(agent.memory.layer3_longterm) == 1
        assert "攻占许昌" in agent.memory.layer3_longterm[0].important_events


# ---------------------------------------------------------------------------
# Tests: Constructor
# ---------------------------------------------------------------------------


class TestFactionAgentInit:
    """Test FactionAgent construction."""

    def test_default_init(self):
        agent = FactionAgent("cao_cao")
        assert agent.faction_id == "cao_cao"
        assert isinstance(agent.llm, LLMClient)
        assert isinstance(agent.memory, MagicMock) is False
        assert len(agent.tools) == 0
        assert agent.max_tool_calls_per_phase == 4

    def test_custom_llm_client(self):
        mock_llm = MagicMock(spec=LLMClient)
        agent = FactionAgent("liu_bei", llm_client=mock_llm)
        assert agent.llm is mock_llm
