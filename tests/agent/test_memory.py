"""Tests for agent/memory.py -- Memory layer management."""

from __future__ import annotations

import pytest

from sanguo_game.agent.memory import AgentMemory, MemoryEntry


class TestMemoryEntry:
    """Test the MemoryEntry Pydantic model."""

    def test_basic_creation(self):
        entry = MemoryEntry(turn=1, summary="招募士兵1000人")
        assert entry.turn == 1
        assert entry.summary == "招募士兵1000人"
        assert entry.important_events == []

    def test_with_important_events(self):
        entry = MemoryEntry(
            turn=5,
            summary="攻占许昌",
            important_events=["攻占许昌", "俘虏敌将"],
        )
        assert len(entry.important_events) == 2


class TestAgentMemoryInit:
    """Test AgentMemory construction."""

    def test_default_init(self):
        mem = AgentMemory()
        assert mem.layer1_current == {}
        assert mem.layer2_recent == []
        assert mem.layer3_longterm == []
        assert mem.max_recent == 5

    def test_custom_max_recent(self):
        mem = AgentMemory(max_recent_turns=3)
        assert mem.max_recent == 3


class TestUpdateCurrentTurn:
    """Test Layer 1 -- current turn updates."""

    def test_update_stores_info(self):
        mem = AgentMemory()
        mem.update_current_turn(
            turn=1,
            situation_report={"gold": 5000, "grain": 3000},
            tool_results=[{"tool": "recruit", "result": "success"}],
            messages=[{"sender": "liu_bei", "content": "同盟？"}],
        )
        assert mem.layer1_current["turn"] == 1
        assert mem.layer1_current["situation_report"]["gold"] == 5000
        assert len(mem.layer1_current["tool_results"]) == 1
        assert len(mem.layer1_current["messages"]) == 1

    def test_update_replaces_previous(self):
        mem = AgentMemory()
        mem.update_current_turn(turn=1, situation_report={}, tool_results=[], messages=[])
        mem.update_current_turn(turn=2, situation_report={"gold": 100}, tool_results=[], messages=[])
        assert mem.layer1_current["turn"] == 2
        assert mem.layer1_current["situation_report"]["gold"] == 100


class TestCommitTurn:
    """Test turn commit -- Layer 1 to Layers 2 & 3."""

    def test_commit_moves_to_layer2(self):
        mem = AgentMemory()
        mem.update_current_turn(turn=1, situation_report={}, tool_results=[], messages=[])
        mem.commit_turn(turn=1, summary="征兵500人")
        assert len(mem.layer2_recent) == 1
        assert mem.layer2_recent[0].turn == 1
        assert mem.layer2_recent[0].summary == "征兵500人"

    def test_commit_clears_layer1(self):
        mem = AgentMemory()
        mem.update_current_turn(turn=1, situation_report={}, tool_results=[], messages=[])
        mem.commit_turn(turn=1, summary="征兵")
        assert mem.layer1_current == {}

    def test_commit_with_important_events_adds_to_layer3(self):
        mem = AgentMemory()
        mem.commit_turn(
            turn=3,
            summary="攻占洛阳",
            important_events=["攻占洛阳", "获得传国玉玺"],
        )
        assert len(mem.layer3_longterm) == 1
        assert "攻占洛阳" in mem.layer3_longterm[0].important_events
        assert "获得传国玉玺" in mem.layer3_longterm[0].important_events

    def test_commit_without_important_events_no_layer3(self):
        mem = AgentMemory()
        mem.commit_turn(turn=1, summary="征兵500人")
        assert len(mem.layer3_longterm) == 0

    def test_layer2_sliding_window(self):
        mem = AgentMemory(max_recent_turns=3)
        for t in range(1, 6):
            mem.commit_turn(turn=t, summary=f"回合{t}")

        assert len(mem.layer2_recent) == 3
        turns = [e.turn for e in mem.layer2_recent]
        assert turns == [3, 4, 5]

    def test_layer2_sliding_window_preserves_order(self):
        mem = AgentMemory(max_recent_turns=3)
        for t in range(1, 5):
            mem.commit_turn(turn=t, summary=f"回合{t}摘要")

        assert len(mem.layer2_recent) == 3
        assert mem.layer2_recent[0].summary == "回合2摘要"
        assert mem.layer2_recent[2].summary == "回合4摘要"


class TestAddLongTermEvent:
    """Test direct Layer 3 event injection."""

    def test_add_new_event(self):
        mem = AgentMemory()
        mem.add_long_term_event(turn=5, event="曹操称王", impact="声望+10")
        assert len(mem.layer3_longterm) == 1
        assert "曹操称王" in mem.layer3_longterm[0].important_events[0]

    def test_add_to_existing_turn(self):
        mem = AgentMemory()
        mem.add_long_term_event(turn=3, event="攻占许昌")
        mem.add_long_term_event(turn=3, event="俘获张辽")
        assert len(mem.layer3_longterm) == 1
        assert len(mem.layer3_longterm[0].important_events) == 2

    def test_add_event_without_impact(self):
        mem = AgentMemory()
        mem.add_long_term_event(turn=2, event="孙策遇刺")
        assert mem.layer3_longterm[0].important_events[0] == "孙策遇刺"


class TestGetContext:
    """Test the full context string builder."""

    def test_empty_memory(self):
        mem = AgentMemory()
        assert mem.get_context() == ""

    def test_context_includes_all_layers(self):
        mem = AgentMemory()
        mem.update_current_turn(
            turn=5,
            situation_report={"gold": 5000},
            tool_results=[],
            messages=[],
        )
        mem.layer2_recent.append(MemoryEntry(turn=4, summary="征兵完成"))
        mem.layer3_longterm.append(
            MemoryEntry(turn=2, summary="攻占许昌", important_events=["攻占许昌"])
        )

        context = mem.get_context()
        assert "当前回合情报" in context
        assert "近期回合摘要" in context
        assert "重要历史事件" in context
        assert "gold: 5000" in context
        assert "征兵完成" in context
        assert "攻占许昌" in context


class TestGetRecentSummary:
    """Test the compact recent summary accessor."""

    def test_empty(self):
        mem = AgentMemory()
        assert mem.get_recent_summary() == ""

    def test_with_entries(self):
        mem = AgentMemory()
        mem.layer2_recent = [
            MemoryEntry(turn=1, summary="征兵"),
            MemoryEntry(turn=2, summary="攻城"),
        ]
        summary = mem.get_recent_summary()
        assert "回合1: 征兵" in summary
        assert "回合2: 攻城" in summary


class TestGetLongTermEvents:
    """Test the compact long-term events accessor."""

    def test_empty(self):
        mem = AgentMemory()
        assert mem.get_long_term_events() == ""

    def test_with_entries(self):
        mem = AgentMemory()
        mem.layer3_longterm = [
            MemoryEntry(
                turn=3,
                summary="攻占许昌",
                important_events=["攻占许昌", "获玉玺"],
            ),
        ]
        events = mem.get_long_term_events()
        assert "回合3: 攻占许昌" in events
        assert "回合3: 获玉玺" in events


class TestMemoryIntegration:
    """Integration test: full cycle of update -> commit -> context."""

    def test_full_cycle(self):
        mem = AgentMemory(max_recent_turns=3)

        # Turn 1
        mem.update_current_turn(
            turn=1,
            situation_report={"gold": 10000},
            tool_results=[],
            messages=[],
        )
        mem.commit_turn(turn=1, summary="初始部署完成")

        # Turn 2
        mem.update_current_turn(
            turn=2,
            situation_report={"gold": 8000},
            tool_results=[{"tool": "recruit", "success": True}],
            messages=[],
        )
        mem.commit_turn(
            turn=2,
            summary="征兵1000人",
            important_events=["首次征兵完成"],
        )

        # Turn 3
        mem.update_current_turn(
            turn=3,
            situation_report={"gold": 5000},
            tool_results=[],
            messages=[{"sender": "liu_bei", "content": "同盟？"}],
        )

        # Verify layers
        assert mem.layer1_current["turn"] == 3
        assert len(mem.layer2_recent) == 2
        assert len(mem.layer3_longterm) == 1

        # Full context
        context = mem.get_context()
        assert "当前回合情报" in context
        assert "近期回合摘要" in context
        assert "重要历史事件" in context
        assert "首次征兵完成" in context

    def test_sliding_window_with_longterm(self):
        mem = AgentMemory(max_recent_turns=2)

        for t in range(1, 5):
            events = [f"重要事件{t}"] if t % 2 == 0 else []
            mem.commit_turn(turn=t, summary=f"回合{t}", important_events=events)

        # Layer 2 should only have turns 3, 4
        assert len(mem.layer2_recent) == 2
        assert mem.layer2_recent[0].turn == 3
        assert mem.layer2_recent[1].turn == 4

        # Layer 3 should have turns 2, 4 (even turns with events)
        assert len(mem.layer3_longterm) == 2
        lt_turns = [e.turn for e in mem.layer3_longterm]
        assert lt_turns == [2, 4]
