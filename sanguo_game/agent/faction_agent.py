"""
sanguo_game.agent.faction_agent -- Agent controlling one faction.

Each ``FactionAgent`` owns an ``LLMClient``, an ``AgentMemory``, a
``PromptBuilder``, and a registry of tools it can call.  The main loop
is ``think_and_act`` which:
1. Builds a prompt from situation + memory
2. Calls the LLM with tools available
3. Executes tool calls if returned
4. Repeats until no tool calls or the iteration budget is reached
5. Updates memory
"""

from __future__ import annotations

import json
import logging
import time
from typing import Dict, List, Optional

from sanguo_game.agent.llm_client import LLMClient
from sanguo_game.agent.memory import AgentMemory
from sanguo_game.agent.prompt_builder import PromptBuilder
from sanguo_game.engine.game_state import GameState
from sanguo_game.tools.base import ToolBase, ToolResult

logger = logging.getLogger(__name__)


class FactionAgent:
    """Agent controlling one faction."""

    def __init__(
        self,
        faction_id: str,
        llm_client: Optional[LLMClient] = None,
    ):
        self.faction_id = faction_id
        self.llm = llm_client or LLMClient()
        self.memory = AgentMemory()
        self.prompt_builder = PromptBuilder(faction_id)
        self.tools: Dict[str, ToolBase] = {}  # registered tools
        self.max_tool_calls_per_phase: int = 4  # limit actions per phase

    # ------------------------------------------------------------------
    # Tool registration
    # ------------------------------------------------------------------

    def register_tool(self, tool: ToolBase) -> None:
        """Register a tool this agent can use."""
        self.tools[tool.name] = tool

    def register_all_tools(self) -> None:
        """Register all 16 tools (military + domestic + diplomacy + intelligence).

        Imports are done locally to avoid circular imports at module level.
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
            # Military (6)
            MarchArmyTool,
            SiegeCityTool,
            SurroundArmyTool,
            BreakoutTool,
            SetAmbushTool,
            MassBattleTool,
            # Domestic (4)
            RecruitTroopsTool,
            CollectTaxTool,
            DevelopCityTool,
            AssignGeneralTool,
            # Diplomacy (4)
            SendMessageTool,
            FormAllianceTool,
            DeclareWarTool,
            NegotiatePeaceTool,
            # Intelligence (2)
            ScoutTool,
            ViewSituationTool,
        ]

        for cls in tool_classes:
            tool = cls()
            self.register_tool(tool)

    # ------------------------------------------------------------------
    # Main decision loop
    # ------------------------------------------------------------------

    def think_and_act(
        self,
        game_state: GameState,
        pending_messages: Optional[List[dict]] = None,
        time_budget: float = 30.0,
    ) -> List[dict]:
        """Main agent decision loop for one phase.

        1. Build prompt from situation + memory
        2. Add pending messages to context
        3. Call LLM with tools available
        4. If tool call returned -> execute tool, add result to context
        5. Repeat until no tool calls or max iterations reached
        6. Update memory with this phase's actions

        Returns list of tool call results (each is a dict with
        ``tool_name``, ``arguments``, and ``result``).
        """
        start_time = time.time()
        results: List[dict] = []
        pending_messages = pending_messages or []

        # Build initial system prompt
        system_prompt = self.prompt_builder.build_system_prompt(
            game_state, self.memory
        )

        # Prepare messages list
        messages: List[dict] = [{"role": "system", "content": system_prompt}]

        # Add pending diplomatic messages to context
        if pending_messages:
            msg_text = "收到以下消息:\n"
            for msg in pending_messages:
                sender = msg.get("sender", "未知")
                content = msg.get("content", "")
                msg_text += f"  来自{sender}: {content}\n"
            msg_text += "请考虑是否回复或采取行动。"
            messages.append({"role": "user", "content": msg_text})
        else:
            messages.append({
                "role": "user",
                "content": "请根据当前形势采取行动。",
            })

        # Build tool schemas
        tool_schemas = [tool.get_schema() for tool in self.tools.values()]

        # Tool call loop
        for iteration in range(self.max_tool_calls_per_phase):
            # Check time budget
            if time.time() - start_time > time_budget:
                logger.info(
                    "Agent %s: time budget exceeded at iteration %d",
                    self.faction_id, iteration,
                )
                break

            # Call LLM
            try:
                response = self.llm.chat(
                    messages=messages,
                    tools=tool_schemas if tool_schemas else None,
                )
            except Exception as exc:
                logger.error(
                    "Agent %s: LLM call failed at iteration %d: %s",
                    self.faction_id, iteration, exc,
                )
                break

            # Check for tool calls
            tool_call = self.llm.parse_tool_call(response)
            if tool_call is None:
                # No tool call -- LLM is done deciding
                break

            tool_name = tool_call["name"]
            arguments = tool_call["arguments"]

            # Execute the tool
            tool_result = self.execute_tool(tool_name, arguments, game_state)

            # Record result
            results.append({
                "tool_name": tool_name,
                "arguments": arguments,
                "result": tool_result.model_dump(),
            })

            # Add tool call and result to conversation context
            messages.append({
                "role": "assistant",
                "content": None,
                "tool_calls": [{
                    "id": f"call_{iteration}",
                    "type": "function",
                    "function": {
                        "name": tool_name,
                        "arguments": json.dumps(arguments, ensure_ascii=False),
                    },
                }],
            })
            messages.append({
                "role": "tool",
                "tool_call_id": f"call_{iteration}",
                "content": json.dumps(tool_result.model_dump(), ensure_ascii=False),
            })

        return results

    # ------------------------------------------------------------------
    # Tool execution
    # ------------------------------------------------------------------

    def execute_tool(
        self,
        tool_name: str,
        arguments: dict,
        game_state: GameState,
    ) -> ToolResult:
        """Execute a tool by name with validation.

        Parameters
        ----------
        tool_name:
            Name of the registered tool.
        arguments:
            Arguments dict to pass to the tool.
        game_state:
            The current game state (mutated in place by the tool).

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
        # and the caller did not supply one.
        if "faction_id" not in arguments:
            # Check if the tool's parameter schema includes faction_id
            params_schema = tool.parameters.get("properties", {})
            if "faction_id" in params_schema:
                arguments = dict(arguments)
                arguments["faction_id"] = self.faction_id

        try:
            result = tool(arguments, game_state)
        except Exception as exc:
            logger.exception(
                "Agent %s: tool %s raised an exception", self.faction_id, tool_name
            )
            return ToolResult(
                success=False,
                message=f"Tool '{tool_name}' execution failed: {exc}",
            )

        return result

    # ------------------------------------------------------------------
    # Diplomatic message handling
    # ------------------------------------------------------------------

    def handle_message(
        self,
        message: dict,
        game_state: GameState,
    ) -> str:
        """Handle incoming diplomatic message.

        Generates a response using the LLM.  May trigger tool calls.

        Returns response text.
        """
        system_prompt = self.prompt_builder.build_system_prompt(
            game_state, self.memory
        )

        sender = message.get("sender", "未知势力")
        content = message.get("content", "")

        user_message = (
            f"收到来自{sender}的外交消息:\n"
            f"\"{content}\"\n\n"
            f"请决定如何回复。你可以选择直接回复文本，"
            f"也可以使用外交工具（如send_message）采取行动。"
        )

        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_message},
        ]

        tool_schemas = [tool.get_schema() for tool in self.tools.values()]

        try:
            response = self.llm.chat(
                messages=messages,
                tools=tool_schemas if tool_schemas else None,
            )
        except Exception as exc:
            logger.error(
                "Agent %s: failed to generate diplomatic response: %s",
                self.faction_id, exc,
            )
            return "（无法回复）"

        # If the LLM made a tool call, execute it
        tool_call = self.llm.parse_tool_call(response)
        if tool_call:
            self.execute_tool(
                tool_call["name"], tool_call["arguments"], game_state
            )

        return response.get("content", "")

    # ------------------------------------------------------------------
    # Memory helpers
    # ------------------------------------------------------------------

    def commit_turn_memory(
        self,
        turn: int,
        summary: str,
        events: Optional[List[str]] = None,
    ) -> None:
        """Save turn summary to memory."""
        self.memory.commit_turn(turn, summary, events)
