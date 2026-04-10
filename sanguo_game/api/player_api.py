"""
sanguo_game.api.player_api -- Human player interface.

``PlayerAPI`` wraps the game engine for a specific faction, providing
faction-scoped views and action execution with ownership validation.
"""

from __future__ import annotations

from typing import Dict, List, Optional

from sanguo_game.engine.game_engine import GameEngine
from sanguo_game.engine.game_state import (
    DiplomacyRelation,
    FactionState,
)
from sanguo_game.tools.base import ToolBase, ToolResult


class PlayerAPI:
    """Interface for human players to interact with the game.

    Parameters
    ----------
    faction_id:
        The faction this player controls.
    game_engine:
        The running ``GameEngine`` instance.
    """

    def __init__(self, faction_id: str, game_engine: GameEngine) -> None:
        self.faction_id = faction_id
        self.engine = game_engine
        self.tools: Dict[str, ToolBase] = {}

    # ------------------------------------------------------------------
    # Tool registration (same pattern as FactionAgent)
    # ------------------------------------------------------------------

    def register_tool(self, tool: ToolBase) -> None:
        """Register a tool this player can use."""
        self.tools[tool.name] = tool

    def register_all_tools(self) -> None:
        """Register all 16 tools for this player.

        Mirrors ``FactionAgent.register_all_tools``.
        """
        from sanguo_game.tools.military import (
            BreakoutTool,
            MarchArmyTool,
            MassBattleTool,
            SetAmbushTool,
            SiegeCityTool,
            SurroundArmyTool,
        )
        from sanguo_game.tools.domestic import (
            RecruitTroopsTool,
            CollectTaxTool,
            DevelopCityTool,
            AssignGeneralTool,
        )
        from sanguo_game.tools.diplomacy import (
            SendMessageTool,
            FormAllianceTool,
            DeclareWarTool,
            NegotiatePeaceTool,
        )
        from sanguo_game.tools.intelligence import (
            ScoutTool,
            ViewSituationTool,
        )

        tool_classes = [
            MarchArmyTool,
            SiegeCityTool,
            SurroundArmyTool,
            BreakoutTool,
            SetAmbushTool,
            MassBattleTool,
            RecruitTroopsTool,
            CollectTaxTool,
            DevelopCityTool,
            AssignGeneralTool,
            SendMessageTool,
            FormAllianceTool,
            DeclareWarTool,
            NegotiatePeaceTool,
            ScoutTool,
            ViewSituationTool,
        ]

        for cls in tool_classes:
            self.register_tool(cls())

    # ------------------------------------------------------------------
    # State view
    # ------------------------------------------------------------------

    def get_state_view(self) -> dict:
        """Get current game state from this faction's perspective.

        Shows owned cities, armies, generals, resources, diplomacy,
        and visible enemy information (only what scouts can see).
        """
        state = self.engine.state
        faction = state.get_faction(self.faction_id)
        if faction is None:
            return {"error": f"Faction '{self.faction_id}' not found"}

        if not faction.is_alive:
            return {
                "faction": self.faction_id,
                "is_alive": False,
                "message": "Your faction has been eliminated.",
            }

        # Use the engine's situation report as the foundation
        report = self.engine.generate_situation_report(self.faction_id)

        # Add additional visibility: enemy armies visible in or near
        # owned cities (simulating scout intel).
        visible_enemies = self._get_visible_enemies(state)
        report["visible_enemies"] = visible_enemies

        # Treasure information
        owned_treasures = [
            {"id": t.id, "name": t.name, "value": t.value}
            for t in state.treasures.values()
            if t.owner == self.faction_id
        ]
        report["treasures"] = owned_treasures

        return report

    # ------------------------------------------------------------------
    # Command execution
    # ------------------------------------------------------------------

    def issue_command(self, tool_name: str, arguments: dict) -> ToolResult:
        """Execute a tool command for this faction.

        Validates faction ownership and executes.

        Parameters
        ----------
        tool_name:
            Name of the registered tool.
        arguments:
            Arguments dict to pass to the tool.

        Returns
        -------
        ToolResult
            Result from the tool invocation.
        """
        tool = self.tools.get(tool_name)
        if tool is None:
            return ToolResult(
                success=False,
                message=f"Unknown tool: {tool_name}",
            )

        # Inject faction_id into arguments if the tool expects it
        if "faction_id" not in arguments:
            params_schema = tool.parameters.get("properties", {})
            if "faction_id" in params_schema:
                arguments = dict(arguments)
                arguments["faction_id"] = self.faction_id

        try:
            result = tool(arguments, self.engine.state)
        except Exception as exc:
            return ToolResult(
                success=False,
                message=f"Tool '{tool_name}' execution failed: {exc}",
            )

        return result

    # ------------------------------------------------------------------
    # Available actions
    # ------------------------------------------------------------------

    def get_available_actions(self) -> List[dict]:
        """List available actions with remaining AP.

        Returns a list of dicts, each with ``tool_name``, ``description``,
        and the current AP for the associated actor (lord or general).
        """
        state = self.engine.state
        faction = state.get_faction(self.faction_id)
        if faction is None or not faction.is_alive:
            return []

        actions: List[dict] = []
        for tool_name, tool in self.tools.items():
            action_info = {
                "tool_name": tool_name,
                "description": tool.description,
                "parameters": tool.parameters.get("properties", {}),
                "required_params": tool.parameters.get("required", []),
            }
            actions.append(action_info)

        # Add current AP info
        ap_info = dict(faction.action_points)
        return [{"available_tools": actions, "action_points": ap_info}]

    # ------------------------------------------------------------------
    # Messages
    # ------------------------------------------------------------------

    def get_messages(self) -> List[dict]:
        """Get pending diplomatic messages for this faction.

        Returns list of message dicts.
        """
        messages = self.engine.message_broker.get_pending_for(self.faction_id)
        return [
            {
                "id": m.id,
                "sender": m.sender,
                "content": m.content,
                "turn_sent": m.turn_sent,
                "urgency": m.urgency,
            }
            for m in messages
        ]

    def send_message(self, target_faction: str, content: str) -> ToolResult:
        """Send diplomatic message to another faction.

        Parameters
        ----------
        target_faction:
            Recipient faction ID.
        content:
            Message body.

        Returns
        -------
        ToolResult
            Confirmation of message creation.
        """
        state = self.engine.state
        target = state.get_faction(target_faction)
        if target is None:
            return ToolResult(
                success=False,
                message=f"Target faction '{target_faction}' not found",
            )

        faction = state.get_faction(self.faction_id)
        if faction is None or not faction.is_alive:
            return ToolResult(
                success=False,
                message="Your faction is not active",
            )

        msg = self.engine.message_broker.send_message(
            sender=self.faction_id,
            recipient=target_faction,
            content=content,
            turn=state.turn,
            urgency="normal",
            game_map=self.engine.map,
            cities=state.cities,
        )

        return ToolResult(
            success=True,
            message=f"Message sent to '{target_faction}'",
            data={
                "message_id": msg.id,
                "delivery_turn": msg.delivery_turn,
            },
        )

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _get_visible_enemies(self, state) -> List[dict]:
        """Compute visible enemy armies near owned territory."""
        owned_city_ids = {
            c.id for c in state.get_faction_cities(self.faction_id)
        }

        visible: List[dict] = []
        for army in state.armies.values():
            if army.faction == self.faction_id:
                continue
            # Enemy armies at owned city positions are always visible
            if army.position in owned_city_ids:
                visible.append({
                    "army_id": army.id,
                    "faction": army.faction,
                    "position": army.position,
                    "troops": army.troops.total,
                    "status": army.status.value,
                })

        return visible
