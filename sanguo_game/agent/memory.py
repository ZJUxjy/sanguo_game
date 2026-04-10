"""
sanguo_game.agent.memory -- 3-layer context management for agents.

Layers:
    1. **Current turn** -- real-time info, replaced every turn.
    2. **Recent** -- sliding window of the last N turn summaries.
    3. **Long-term** -- key decisions and events persisted indefinitely.
"""

from __future__ import annotations

from typing import Dict, List, Optional

from pydantic import BaseModel


class MemoryEntry(BaseModel):
    """A single summarised turn stored in memory."""

    turn: int
    summary: str
    important_events: List[str] = []


class AgentMemory:
    """Manages agent context across turns with 3-layer compression."""

    def __init__(self, max_recent_turns: int = 5):
        self.layer1_current: Dict = {}  # current turn real-time info (replaced each turn)
        self.layer2_recent: List[MemoryEntry] = []  # sliding window of recent turns
        self.layer3_longterm: List[MemoryEntry] = []  # key decisions and events
        self.max_recent = max_recent_turns

    # ------------------------------------------------------------------
    # Layer 1 -- current turn
    # ------------------------------------------------------------------

    def update_current_turn(
        self,
        turn: int,
        situation_report: Dict,
        tool_results: List[Dict],
        messages: List[Dict],
    ) -> None:
        """Update Layer 1 with current turn information.

        Parameters
        ----------
        turn:
            Current turn number.
        situation_report:
            Dict describing the current situation (resources, threats, etc.).
        tool_results:
            List of tool execution results so far this turn.
        messages:
            Pending incoming messages.
        """
        self.layer1_current = {
            "turn": turn,
            "situation_report": situation_report,
            "tool_results": tool_results,
            "messages": messages,
        }

    # ------------------------------------------------------------------
    # Turn commit -- moves Layer 1 to Layers 2 & 3
    # ------------------------------------------------------------------

    def commit_turn(
        self,
        turn: int,
        summary: str,
        important_events: Optional[List[str]] = None,
    ) -> None:
        """Move current turn to Layer 2 (recent) and optionally Layer 3 (long-term).

        Trims Layer 2 to ``max_recent`` entries.
        Important events (alliance, city capture, general loss) go to Layer 3.

        Parameters
        ----------
        turn:
            The turn number being committed.
        summary:
            A concise textual summary of what happened this turn.
        important_events:
            List of noteworthy events that should be remembered long-term.
        """
        important_events = important_events or []

        entry = MemoryEntry(
            turn=turn,
            summary=summary,
            important_events=important_events,
        )

        # Push into Layer 2
        self.layer2_recent.append(entry)

        # Trim Layer 2 to max_recent
        if len(self.layer2_recent) > self.max_recent:
            self.layer2_recent = self.layer2_recent[-self.max_recent :]

        # Promote events with important_events to Layer 3
        if important_events:
            self.layer3_longterm.append(
                MemoryEntry(
                    turn=turn,
                    summary=summary,
                    important_events=important_events,
                )
            )

        # Clear Layer 1 for the next turn
        self.layer1_current = {}

    # ------------------------------------------------------------------
    # Context building
    # ------------------------------------------------------------------

    def get_context(self) -> str:
        """Build full context string for LLM prompt.

        Returns structured text with sections for each layer.
        """
        sections: List[str] = []

        # Layer 1
        if self.layer1_current:
            sections.append("=== 当前回合情报 ===")
            turn = self.layer1_current.get("turn", "?")
            sections.append(f"回合: {turn}")

            report = self.layer1_current.get("situation_report", {})
            if report:
                sections.append("形势报告:")
                for key, value in report.items():
                    sections.append(f"  {key}: {value}")

            tool_results = self.layer1_current.get("tool_results", [])
            if tool_results:
                sections.append("本回合行动结果:")
                for i, result in enumerate(tool_results, 1):
                    sections.append(f"  行动{i}: {result}")

            messages = self.layer1_current.get("messages", [])
            if messages:
                sections.append("待处理消息:")
                for msg in messages:
                    sections.append(f"  {msg}")

        # Layer 2
        if self.layer2_recent:
            sections.append("=== 近期回合摘要 ===")
            for entry in self.layer2_recent:
                events_str = ""
                if entry.important_events:
                    events_str = f" [重要事件: {', '.join(entry.important_events)}]"
                sections.append(f"  回合{entry.turn}: {entry.summary}{events_str}")

        # Layer 3
        if self.layer3_longterm:
            sections.append("=== 重要历史事件 ===")
            for entry in self.layer3_longterm:
                for event in entry.important_events:
                    sections.append(f"  回合{entry.turn}: {event}")

        return "\n".join(sections)

    # ------------------------------------------------------------------
    # Direct long-term event injection
    # ------------------------------------------------------------------

    def add_long_term_event(self, turn: int, event: str, impact: str = "") -> None:
        """Add important event to Layer 3 directly.

        Parameters
        ----------
        turn:
            Turn number when the event occurred.
        event:
            Description of the event.
        impact:
            Optional description of the event's impact.
        """
        description = event
        if impact:
            description = f"{event} (影响: {impact})"

        # Append to an existing entry for the same turn if one exists,
        # otherwise create a new entry.
        for entry in self.layer3_longterm:
            if entry.turn == turn:
                entry.important_events.append(description)
                return

        self.layer3_longterm.append(
            MemoryEntry(
                turn=turn,
                summary=event,
                important_events=[description],
            )
        )

    # ------------------------------------------------------------------
    # Compact accessors
    # ------------------------------------------------------------------

    def get_recent_summary(self) -> str:
        """Get Layer 2 recent turn summaries as compact text."""
        if not self.layer2_recent:
            return ""
        lines: List[str] = []
        for entry in self.layer2_recent:
            lines.append(f"回合{entry.turn}: {entry.summary}")
        return "\n".join(lines)

    def get_long_term_events(self) -> str:
        """Get Layer 3 important events as compact text."""
        if not self.layer3_longterm:
            return ""
        lines: List[str] = []
        for entry in self.layer3_longterm:
            for event in entry.important_events:
                lines.append(f"回合{entry.turn}: {event}")
        return "\n".join(lines)
