"""
sanguo_game.tools.diplomacy -- Four diplomacy tools for agent actions.

Tools:
    send_message    -- Send a diplomatic message to another faction.
    form_alliance   -- Establish an alliance with another faction.
    declare_war     -- Declare war on another faction.
    negotiate_peace -- Propose peace terms to an enemy faction.
"""

from __future__ import annotations

from typing import Dict

from sanguo_game.config import (
    REPUTATION_DIPLOMACY,
    REPUTATION_RANGE,
)
from sanguo_game.diplomacy.message_broker import MessageBroker
from sanguo_game.diplomacy.negotiation import Negotiation
from sanguo_game.diplomacy.protocol import (
    accept_peace,
    break_alliance,
    check_betrayal,
    declare_war as protocol_declare_war,
    form_alliance as protocol_form_alliance,
    negotiate_peace as protocol_negotiate_peace,
)
from sanguo_game.engine.game_state import (
    DiplomacyRelation,
    GameState,
)
from sanguo_game.engine.validator import validate_action_points
from sanguo_game.tools.base import ToolBase, ToolResult


# =====================================================================
# Shared negotiation tracker (tools use the same instance)
# =====================================================================

_negotiation_tracker = Negotiation()


# =====================================================================
# 1. send_message
# =====================================================================


class SendMessageTool(ToolBase):
    """Send a diplomatic message to another faction.

    Creates a message with delivery time based on distance between
    faction capitals.  Deducts lord AP.
    """

    name: str = "send_message"
    description: str = (
        "Send a diplomatic message to another faction.  Delivery time "
        "depends on the distance between faction capitals.  Costs 1 lord AP."
    )
    parameters: Dict = {
        "type": "object",
        "properties": {
            "faction_id": {
                "type": "string",
                "description": "ID of the sending faction.",
            },
            "target_faction": {
                "type": "string",
                "description": "ID of the receiving faction.",
            },
            "content": {
                "type": "string",
                "description": "Message content.",
            },
            "urgency": {
                "type": "string",
                "enum": ["normal", "urgent"],
                "description": "Message urgency. Urgent messages arrive faster.",
            },
        },
        "required": ["faction_id", "target_faction", "content"],
    }

    # ---------- validation ----------

    def validate_params(self, params: Dict, game_state: GameState) -> ToolResult:
        faction_id = params.get("faction_id", "")
        target_faction = params.get("target_faction", "")

        # Sender faction must exist and be alive
        faction = game_state.get_faction(faction_id)
        if faction is None:
            return ToolResult(
                success=False,
                message=f"Faction '{faction_id}' not found",
            )
        if not faction.is_alive:
            return ToolResult(
                success=False,
                message=f"Faction '{faction_id}' is eliminated",
            )

        # Target faction must exist and be alive
        target = game_state.get_faction(target_faction)
        if target is None:
            return ToolResult(
                success=False,
                message=f"Target faction '{target_faction}' not found",
            )
        if not target.is_alive:
            return ToolResult(
                success=False,
                message=f"Target faction '{target_faction}' is eliminated",
            )

        # Must have lord AP
        result = validate_action_points(faction_id, "lord", 1, game_state)
        if not result.valid:
            return ToolResult(success=False, message=result.reason)

        # Validate urgency
        urgency = params.get("urgency", "normal")
        if urgency not in ("normal", "urgent"):
            return ToolResult(
                success=False,
                message=f"Invalid urgency '{urgency}'. Must be 'normal' or 'urgent'",
            )

        # Validate content
        content = params.get("content", "")
        if not content.strip():
            return ToolResult(
                success=False,
                message="Message content cannot be empty",
            )

        return ToolResult(success=True, message="Validation passed")

    # ---------- execution ----------

    def execute(self, params: Dict, game_state: GameState, **kwargs) -> ToolResult:
        faction_id = params["faction_id"]
        target_faction = params["target_faction"]
        content = params["content"]
        urgency = params.get("urgency", "normal")

        faction = game_state.get_faction(faction_id)
        assert faction is not None

        # Deduct lord AP
        current_ap = faction.action_points.get("lord", 0)
        faction.action_points["lord"] = max(0, current_ap - 1)

        # Get or create a message broker from kwargs, or use game_state
        broker: MessageBroker = kwargs.get("message_broker", MessageBroker())

        # Get game_map from kwargs if available
        game_map = kwargs.get("game_map", None)

        message = broker.send_message(
            sender=faction_id,
            recipient=target_faction,
            content=content,
            turn=game_state.turn,
            urgency=urgency,
            game_map=game_map,
            cities=game_state.cities,
        )

        # Also store in game_state messages list for persistence
        game_state.messages.append(message)

        return ToolResult(
            success=True,
            message=f"Message sent to '{target_faction}'",
            data={
                "message_id": message.id,
                "delivery_turn": message.delivery_turn,
            },
            state_changes={
                "faction_id": faction_id,
                "ap_cost": 1,
                "target_faction": target_faction,
            },
        )


# =====================================================================
# 2. form_alliance
# =====================================================================


class FormAllianceTool(ToolBase):
    """Establish an alliance with another faction.

    Both factions must not already be allied and must not be at war.
    Costs 1 lord AP.  Reputation +3 if alliance is kept for 10 turns.
    """

    name: str = "form_alliance"
    description: str = (
        "Form an alliance with another faction.  Both factions must be "
        "neutral toward each other.  Costs 1 lord AP.  Reputation bonus "
        "if alliance lasts 10+ turns."
    )
    parameters: Dict = {
        "type": "object",
        "properties": {
            "faction_id": {
                "type": "string",
                "description": "ID of the faction proposing the alliance.",
            },
            "target_faction": {
                "type": "string",
                "description": "ID of the target faction.",
            },
            "terms": {
                "type": "object",
                "description": "Alliance terms.",
                "properties": {
                    "non_aggression": {"type": "boolean"},
                    "military_aid": {"type": "boolean"},
                    "resource_sharing": {"type": "boolean"},
                    "duration": {"type": "integer"},
                },
            },
        },
        "required": ["faction_id", "target_faction"],
    }

    # ---------- validation ----------

    def validate_params(self, params: Dict, game_state: GameState) -> ToolResult:
        faction_id = params.get("faction_id", "")
        target_faction = params.get("target_faction", "")

        faction = game_state.get_faction(faction_id)
        if faction is None:
            return ToolResult(
                success=False,
                message=f"Faction '{faction_id}' not found",
            )
        if not faction.is_alive:
            return ToolResult(
                success=False,
                message=f"Faction '{faction_id}' is eliminated",
            )

        target = game_state.get_faction(target_faction)
        if target is None:
            return ToolResult(
                success=False,
                message=f"Target faction '{target_faction}' not found",
            )
        if not target.is_alive:
            return ToolResult(
                success=False,
                message=f"Target faction '{target_faction}' is eliminated",
            )

        # Not already allied
        diplo = game_state.get_diplomacy(faction_id, target_faction)
        if diplo.relation == DiplomacyRelation.ALLIED:
            return ToolResult(
                success=False,
                message=f"Already allied with '{target_faction}'",
            )

        # Not at war
        if diplo.relation == DiplomacyRelation.AT_WAR:
            return ToolResult(
                success=False,
                message=(
                    f"Currently at war with '{target_faction}'. "
                    "Negotiate peace first."
                ),
            )

        # Must have lord AP
        result = validate_action_points(faction_id, "lord", 1, game_state)
        if not result.valid:
            return ToolResult(success=False, message=result.reason)

        return ToolResult(success=True, message="Validation passed")

    # ---------- execution ----------

    def execute(self, params: Dict, game_state: GameState, **kwargs) -> ToolResult:
        faction_id = params["faction_id"]
        target_faction = params["target_faction"]
        terms = params.get("terms", {})

        faction = game_state.get_faction(faction_id)
        assert faction is not None

        # Deduct lord AP
        current_ap = faction.action_points.get("lord", 0)
        faction.action_points["lord"] = max(0, current_ap - 1)

        # Call protocol
        result = protocol_form_alliance(faction_id, target_faction, terms, game_state)

        if result.success:
            # Record state changes
            result.state_changes.update({
                "faction_id": faction_id,
                "ap_cost": 1,
                "target_faction": target_faction,
            })

        return result


# =====================================================================
# 3. declare_war
# =====================================================================


class DeclareWarTool(ToolBase):
    """Declare war on another faction.

    If no casus_belli is provided, a reputation penalty is applied.
    Costs 1 lord AP.
    """

    name: str = "declare_war"
    description: str = (
        "Declare war on another faction.  Without a casus belli, "
        "a reputation penalty is applied.  Costs 1 lord AP."
    )
    parameters: Dict = {
        "type": "object",
        "properties": {
            "faction_id": {
                "type": "string",
                "description": "ID of the faction declaring war.",
            },
            "target_faction": {
                "type": "string",
                "description": "ID of the target faction.",
            },
            "casus_belli": {
                "type": "string",
                "description": "Optional justification for the war.",
            },
        },
        "required": ["faction_id", "target_faction"],
    }

    # ---------- validation ----------

    def validate_params(self, params: Dict, game_state: GameState) -> ToolResult:
        faction_id = params.get("faction_id", "")
        target_faction = params.get("target_faction", "")

        faction = game_state.get_faction(faction_id)
        if faction is None:
            return ToolResult(
                success=False,
                message=f"Faction '{faction_id}' not found",
            )
        if not faction.is_alive:
            return ToolResult(
                success=False,
                message=f"Faction '{faction_id}' is eliminated",
            )

        target = game_state.get_faction(target_faction)
        if target is None:
            return ToolResult(
                success=False,
                message=f"Target faction '{target_faction}' not found",
            )
        if not target.is_alive:
            return ToolResult(
                success=False,
                message=f"Target faction '{target_faction}' is eliminated",
            )

        # Not already at war
        diplo = game_state.get_diplomacy(faction_id, target_faction)
        if diplo.relation == DiplomacyRelation.AT_WAR:
            return ToolResult(
                success=False,
                message=f"Already at war with '{target_faction}'",
            )

        # Must have lord AP
        result = validate_action_points(faction_id, "lord", 1, game_state)
        if not result.valid:
            return ToolResult(success=False, message=result.reason)

        return ToolResult(success=True, message="Validation passed")

    # ---------- execution ----------

    def execute(self, params: Dict, game_state: GameState, **kwargs) -> ToolResult:
        faction_id = params["faction_id"]
        target_faction = params["target_faction"]
        casus_belli = params.get("casus_belli")

        faction = game_state.get_faction(faction_id)
        assert faction is not None

        # Deduct lord AP
        current_ap = faction.action_points.get("lord", 0)
        faction.action_points["lord"] = max(0, current_ap - 1)

        # Call protocol
        result = protocol_declare_war(
            faction_id, target_faction, game_state,
            casus_belli=casus_belli,
        )

        if result.success:
            result.state_changes.update({
                "faction_id": faction_id,
                "ap_cost": 1,
                "target_faction": target_faction,
            })

        return result


# =====================================================================
# 4. negotiate_peace
# =====================================================================


class NegotiatePeaceTool(ToolBase):
    """Propose peace terms to an enemy faction.

    Both factions must be at war.  Terms may include tribute, city
    cession, submission, and non-aggression years.  Costs 1 lord AP.
    """

    name: str = "negotiate_peace"
    description: str = (
        "Propose peace terms to a faction you are at war with.  "
        "Terms may include tribute, city cession, and non-aggression "
        "period.  Costs 1 lord AP."
    )
    parameters: Dict = {
        "type": "object",
        "properties": {
            "faction_id": {
                "type": "string",
                "description": "ID of the faction proposing peace.",
            },
            "target_faction": {
                "type": "string",
                "description": "ID of the enemy faction.",
            },
            "terms": {
                "type": "object",
                "description": "Peace terms.",
                "properties": {
                    "tribute": {
                        "type": "integer",
                        "description": "Gold to pay as tribute.",
                    },
                    "cede_cities": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "City IDs to cede.",
                    },
                    "submission": {
                        "type": "boolean",
                        "description": "Whether to submit to the target.",
                    },
                    "non_aggression_years": {
                        "type": "integer",
                        "description": "Years of non-aggression pact.",
                    },
                },
            },
        },
        "required": ["faction_id", "target_faction"],
    }

    # ---------- validation ----------

    def validate_params(self, params: Dict, game_state: GameState) -> ToolResult:
        faction_id = params.get("faction_id", "")
        target_faction = params.get("target_faction", "")

        faction = game_state.get_faction(faction_id)
        if faction is None:
            return ToolResult(
                success=False,
                message=f"Faction '{faction_id}' not found",
            )
        if not faction.is_alive:
            return ToolResult(
                success=False,
                message=f"Faction '{faction_id}' is eliminated",
            )

        target = game_state.get_faction(target_faction)
        if target is None:
            return ToolResult(
                success=False,
                message=f"Target faction '{target_faction}' not found",
            )
        if not target.is_alive:
            return ToolResult(
                success=False,
                message=f"Target faction '{target_faction}' is eliminated",
            )

        # Must be at war
        diplo = game_state.get_diplomacy(faction_id, target_faction)
        if diplo.relation != DiplomacyRelation.AT_WAR:
            return ToolResult(
                success=False,
                message=f"Not at war with '{target_faction}'",
            )

        # Must have lord AP
        result = validate_action_points(faction_id, "lord", 1, game_state)
        if not result.valid:
            return ToolResult(success=False, message=result.reason)

        # Validate terms feasibility
        terms = params.get("terms", {})
        tribute = terms.get("tribute", 0)
        if tribute < 0:
            return ToolResult(
                success=False,
                message="Tribute cannot be negative",
            )
        if faction.gold < tribute:
            return ToolResult(
                success=False,
                message=f"Cannot afford tribute {tribute} (have {faction.gold} gold)",
            )

        # Validate cede_cities
        cede_cities = terms.get("cede_cities", [])
        for city_id in cede_cities:
            city = game_state.get_city(city_id)
            if city is None:
                return ToolResult(
                    success=False,
                    message=f"City '{city_id}' does not exist",
                )
            if city.owner != faction_id:
                return ToolResult(
                    success=False,
                    message=f"City '{city_id}' is not owned by '{faction_id}'",
                )

        return ToolResult(success=True, message="Validation passed")

    # ---------- execution ----------

    def execute(self, params: Dict, game_state: GameState, **kwargs) -> ToolResult:
        faction_id = params["faction_id"]
        target_faction = params["target_faction"]
        terms = params.get("terms", {})

        faction = game_state.get_faction(faction_id)
        assert faction is not None

        # Deduct lord AP
        current_ap = faction.action_points.get("lord", 0)
        faction.action_points["lord"] = max(0, current_ap - 1)

        # Create negotiation
        negotiation_id = _negotiation_tracker.start_negotiation(
            initiator=faction_id,
            target=target_faction,
            proposal=terms,
            turn=game_state.turn,
        )

        # Call protocol to store peace proposal
        result = protocol_negotiate_peace(
            faction_id, target_faction, terms, game_state,
        )

        if result.success:
            result.data["negotiation_id"] = negotiation_id
            result.state_changes.update({
                "faction_id": faction_id,
                "ap_cost": 1,
                "target_faction": target_faction,
            })

        return result
