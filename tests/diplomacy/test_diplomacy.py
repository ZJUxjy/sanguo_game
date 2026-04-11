"""Tests for sanguo_game.diplomacy and sanguo_game.tools.diplomacy."""

from __future__ import annotations

import pytest

from sanguo_game.config import REPUTATION_DIPLOMACY, REPUTATION_RANGE
from sanguo_game.diplomacy.message_broker import MessageBroker
from sanguo_game.diplomacy.negotiation import Negotiation
from sanguo_game.diplomacy.protocol import (
    accept_peace,
    break_alliance,
    check_betrayal,
    declare_war,
    form_alliance,
    negotiate_peace,
)
from sanguo_game.engine.game_state import (
    City,
    DiplomacyRelation,
    DiplomacyState,
    FactionState,
    GameState,
    Message,
    TerrainType,
)
from sanguo_game.tools.base import ToolResult
from sanguo_game.tools.diplomacy import (
    DeclareWarTool,
    FormAllianceTool,
    NegotiatePeaceTool,
    SendMessageTool,
)


# ---------------------------------------------------------------------------
# Helpers / Fixtures
# ---------------------------------------------------------------------------


def _make_city(
    city_id: str = "city_a",
    name: str = "Test City A",
    owner: str | None = "faction_1",
    terrain: TerrainType = TerrainType.PLAIN,
    prosperity: int = 5,
    state: str = "test_state",
) -> City:
    return City(
        id=city_id,
        name=name,
        state=state,
        terrain=terrain,
        defense=3,
        prosperity=prosperity,
        owner=owner,
    )


def _make_faction(
    faction_id: str = "faction_1",
    name: str = "Test Faction 1",
    capital: str | None = "city_a",
    lord_ap: int = 4,
    gold: int = 50000,
    reputation: float = 50.0,
) -> FactionState:
    faction = FactionState(
        id=faction_id,
        name=name,
        lord=f"Lord {faction_id}",
        capital=capital,
        reputation=reputation,
        gold=gold,
    )
    faction.action_points["lord"] = lord_ap
    return faction


def _make_game_state(
    cities: list[City] | None = None,
    factions: list[FactionState] | None = None,
    turn: int = 1,
) -> GameState:
    if cities is None:
        cities = [_make_city(city_id="city_a", owner="faction_1"),
                  _make_city(city_id="city_b", owner="faction_2")]
    if factions is None:
        factions = [_make_faction(faction_id="faction_1"),
                    _make_faction(faction_id="faction_2", name="Test Faction 2")]

    gs = GameState(turn=turn)
    for city in cities:
        gs.cities[city.id] = city
    for faction in factions:
        gs.factions[faction.id] = faction
    return gs


# =====================================================================
# Tests for MessageBroker
# =====================================================================


class TestMessageBroker:
    """Tests for diplomacy.message_broker.MessageBroker."""

    def test_send_message_basic(self):
        """Basic message creation without a game map."""
        broker = MessageBroker()
        gs = _make_game_state()

        msg = broker.send_message(
            sender="faction_1",
            recipient="faction_2",
            content="Hello",
            turn=1,
            urgency="normal",
            game_map=None,
            cities=gs.cities,
        )

        assert msg.sender == "faction_1"
        assert msg.recipient == "faction_2"
        assert msg.content == "Hello"
        assert msg.turn_sent == 1
        assert msg.urgency == "normal"
        assert msg.is_delivered is False
        assert msg.delivery_turn > 1.0  # has some delay
        assert len(broker.pending_messages) == 1

    def test_send_urgent_message_faster(self):
        """Urgent messages should arrive sooner than normal ones."""
        broker = MessageBroker()
        gs = _make_game_state()

        normal_msg = broker.send_message(
            sender="faction_1",
            recipient="faction_2",
            content="Normal",
            turn=1,
            urgency="normal",
            game_map=None,
            cities=gs.cities,
        )

        urgent_msg = broker.send_message(
            sender="faction_1",
            recipient="faction_2",
            content="Urgent!",
            turn=1,
            urgency="urgent",
            game_map=None,
            cities=gs.cities,
        )

        assert urgent_msg.delivery_turn < normal_msg.delivery_turn

    def test_deliver_pending(self):
        """Messages are delivered when turn >= delivery_turn."""
        broker = MessageBroker()
        gs = _make_game_state()

        msg = broker.send_message(
            sender="faction_1",
            recipient="faction_2",
            content="Test",
            turn=1,
            urgency="normal",
            game_map=None,
            cities=gs.cities,
        )

        # Before delivery turn: nothing delivered
        delivered = broker.deliver_pending(current_turn=1)
        assert len(delivered) == 0

        # After delivery turn: message delivered
        delivered = broker.deliver_pending(current_turn=10)
        assert len(delivered) == 1
        assert delivered[0].is_delivered is True
        assert len(broker.pending_messages) == 0

    def test_get_pending_for(self):
        """Filter pending messages by recipient."""
        broker = MessageBroker()
        gs = _make_game_state()

        broker.send_message("faction_1", "faction_2", "Hi", 1, "normal", None, gs.cities)
        broker.send_message("faction_2", "faction_1", "Reply", 1, "normal", None, gs.cities)

        pending_f1 = broker.get_pending_for("faction_1")
        pending_f2 = broker.get_pending_for("faction_2")

        assert len(pending_f1) == 1
        assert pending_f1[0].recipient == "faction_1"
        assert len(pending_f2) == 1
        assert pending_f2[0].recipient == "faction_2"

    def test_get_messages_for(self):
        """Get all messages for a faction (both as sender and recipient)."""
        broker = MessageBroker()
        gs = _make_game_state()

        broker.send_message("faction_1", "faction_2", "Hi", 1, "normal", None, gs.cities)
        broker.send_message("faction_2", "faction_1", "Reply", 1, "normal", None, gs.cities)

        msgs_f1 = broker.get_messages_for("faction_1")
        assert len(msgs_f1) == 2

    def test_no_map_uses_default_distance(self):
        """Without a game map, uses default distance of 5.0."""
        broker = MessageBroker()
        gs = _make_game_state()

        msg = broker.send_message(
            sender="faction_1",
            recipient="faction_2",
            content="Test",
            turn=1,
            urgency="normal",
            game_map=None,
            cities=gs.cities,
        )

        # default distance 5.0 * 0.3 = 1.5 → ceil(1 + 1.5) = 3
        assert msg.delivery_turn == 3


# =====================================================================
# Tests for protocol functions
# =====================================================================


class TestProtocolFormAlliance:
    """Tests for protocol.form_alliance."""

    def test_form_alliance_success(self):
        gs = _make_game_state()
        terms = {"non_aggression": True, "military_aid": False}

        result = form_alliance("faction_1", "faction_2", terms, gs)

        assert result.success is True
        diplo = gs.get_diplomacy("faction_1", "faction_2")
        assert diplo.relation == DiplomacyRelation.ALLIED
        assert diplo.alliance_terms is not None

    def test_form_alliance_already_allied(self):
        gs = _make_game_state()
        form_alliance("faction_1", "faction_2", {}, gs)

        result = form_alliance("faction_1", "faction_2", {}, gs)
        assert result.success is False
        assert "already allied" in result.message

    def test_form_alliance_at_war(self):
        gs = _make_game_state()
        declare_war("faction_1", "faction_2", gs, casus_belli="test")

        result = form_alliance("faction_1", "faction_2", {}, gs)
        assert result.success is False
        assert "at war" in result.message

    def test_form_alliance_faction_not_found(self):
        gs = _make_game_state()
        result = form_alliance("nonexistent", "faction_2", {}, gs)
        assert result.success is False

    def test_form_alliance_faction_dead(self):
        gs = _make_game_state()
        gs.factions["faction_1"].is_alive = False
        result = form_alliance("faction_1", "faction_2", {}, gs)
        assert result.success is False
        assert "eliminated" in result.message


class TestProtocolBreakAlliance:
    """Tests for protocol.break_alliance."""

    def test_break_alliance_success(self):
        gs = _make_game_state()
        form_alliance("faction_1", "faction_2", {}, gs)

        result = break_alliance("faction_1", "faction_2", gs)

        assert result.success is True
        assert result.data["reputation_change"] == REPUTATION_DIPLOMACY["alliance_broken"]

        diplo = gs.get_diplomacy("faction_1", "faction_2")
        assert diplo.relation == DiplomacyRelation.NEUTRAL
        assert diplo.alliance_terms is None

    def test_break_alliance_reputation_penalty(self):
        gs = _make_game_state()
        form_alliance("faction_1", "faction_2", {}, gs)

        initial_rep = gs.factions["faction_1"].reputation
        break_alliance("faction_1", "faction_2", gs)

        expected = max(REPUTATION_RANGE[0], initial_rep + REPUTATION_DIPLOMACY["alliance_broken"])
        assert gs.factions["faction_1"].reputation == expected

    def test_break_alliance_not_allied(self):
        gs = _make_game_state()
        result = break_alliance("faction_1", "faction_2", gs)
        assert result.success is False
        assert "not allied" in result.message


class TestProtocolDeclareWar:
    """Tests for protocol.declare_war."""

    def test_declare_war_with_casus_belli(self):
        gs = _make_game_state()
        result = declare_war("faction_1", "faction_2", gs, casus_belli="border raid")

        assert result.success is True
        assert result.data["war_declared"] is True
        assert result.data["casus_belli"] == "border raid"

        diplo = gs.get_diplomacy("faction_1", "faction_2")
        assert diplo.relation == DiplomacyRelation.AT_WAR

    def test_declare_war_no_casus_belli_penalty(self):
        gs = _make_game_state()
        initial_rep = gs.factions["faction_1"].reputation

        result = declare_war("faction_1", "faction_2", gs, casus_belli=None)

        assert result.success is True
        penalty = REPUTATION_DIPLOMACY["undeclared_war"]
        assert result.data["reputation_change"] == penalty
        assert gs.factions["faction_1"].reputation == max(REPUTATION_RANGE[0], initial_rep + penalty)

    def test_declare_war_already_at_war(self):
        gs = _make_game_state()
        declare_war("faction_1", "faction_2", gs, casus_belli="test")

        result = declare_war("faction_1", "faction_2", gs, casus_belli="test2")
        assert result.success is False
        assert "already at war" in result.message

    def test_declare_war_breaks_alliance(self):
        gs = _make_game_state()
        form_alliance("faction_1", "faction_2", {}, gs)

        initial_rep = gs.factions["faction_1"].reputation
        result = declare_war("faction_1", "faction_2", gs, casus_belli="betrayal")

        assert result.success is True
        # Should have alliance_broken penalty even with casus_belli
        expected_penalty = REPUTATION_DIPLOMACY["alliance_broken"]
        assert gs.factions["faction_1"].reputation == max(REPUTATION_RANGE[0], initial_rep + expected_penalty)

        diplo = gs.get_diplomacy("faction_1", "faction_2")
        assert diplo.relation == DiplomacyRelation.AT_WAR
        assert diplo.alliance_terms is None

    def test_declare_war_faction_not_found(self):
        gs = _make_game_state()
        result = declare_war("nonexistent", "faction_2", gs)
        assert result.success is False


class TestProtocolNegotiatePeace:
    """Tests for protocol.negotiate_peace."""

    def test_negotiate_peace_success(self):
        gs = _make_game_state()
        declare_war("faction_1", "faction_2", gs, casus_belli="test")

        result = negotiate_peace("faction_1", "faction_2", {"tribute": 1000}, gs)

        assert result.success is True
        diplo = gs.get_diplomacy("faction_1", "faction_2")
        assert diplo.peace_treaty is not None
        assert diplo.peace_treaty["status"] == "proposed"

    def test_negotiate_peace_not_at_war(self):
        gs = _make_game_state()
        result = negotiate_peace("faction_1", "faction_2", {}, gs)
        assert result.success is False
        assert "not at war" in result.message

    def test_negotiate_peace_invalid_city(self):
        gs = _make_game_state()
        declare_war("faction_1", "faction_2", gs, casus_belli="test")

        result = negotiate_peace(
            "faction_1", "faction_2",
            {"cede_cities": ["nonexistent_city"]},
            gs,
        )
        assert result.success is False
        assert "does not exist" in result.message

    def test_negotiate_peace_city_not_owned(self):
        gs = _make_game_state(
            cities=[
                _make_city(city_id="city_a", owner="faction_1"),
                _make_city(city_id="city_b", owner="faction_2"),
                _make_city(city_id="city_c", owner="faction_2"),
            ],
            factions=[
                _make_faction(faction_id="faction_1"),
                _make_faction(faction_id="faction_2"),
            ],
        )
        declare_war("faction_1", "faction_2", gs, casus_belli="test")

        result = negotiate_peace(
            "faction_1", "faction_2",
            {"cede_cities": ["city_b"]},  # city_b owned by faction_2, not faction_1
            gs,
        )
        assert result.success is False
        assert "not" in result.message.lower() and "'faction_1'" in result.message

    def test_negotiate_peace_negative_tribute(self):
        gs = _make_game_state()
        declare_war("faction_1", "faction_2", gs, casus_belli="test")

        result = negotiate_peace(
            "faction_1", "faction_2",
            {"tribute": -100},
            gs,
        )
        assert result.success is False


class TestAcceptPeace:
    """Tests for protocol.accept_peace."""

    def test_accept_peace_basic(self):
        gs = _make_game_state(
            factions=[
                _make_faction(faction_id="faction_1", gold=10000),
                _make_faction(faction_id="faction_2", gold=5000),
            ],
        )
        declare_war("faction_1", "faction_2", gs, casus_belli="test")

        proposal = {
            "proposer": "faction_1",
            "target": "faction_2",
            "tribute": 2000,
            "cede_cities": [],
            "submission": False,
            "non_aggression_years": 0,
        }

        result = accept_peace(proposal, gs)
        assert result.success is True
        assert result.data["peace_accepted"] is True
        assert result.data["tribute_paid"] == 2000

        # Check gold transfer
        assert gs.factions["faction_1"].gold == 8000
        assert gs.factions["faction_2"].gold == 7000

        # Check diplomacy state
        diplo = gs.get_diplomacy("faction_1", "faction_2")
        assert diplo.relation == DiplomacyRelation.NEUTRAL
        assert diplo.peace_treaty["status"] == "accepted"

    def test_accept_peace_cede_city(self):
        gs = _make_game_state(
            cities=[
                _make_city(city_id="city_a", owner="faction_1"),
                _make_city(city_id="city_b", owner="faction_2"),
            ],
            factions=[
                _make_faction(faction_id="faction_1"),
                _make_faction(faction_id="faction_2"),
            ],
        )
        declare_war("faction_1", "faction_2", gs, casus_belli="test")

        proposal = {
            "proposer": "faction_1",
            "target": "faction_2",
            "tribute": 0,
            "cede_cities": ["city_a"],
            "submission": False,
            "non_aggression_years": 0,
        }

        result = accept_peace(proposal, gs)
        assert result.success is True
        assert result.data["cities_ceded"] == ["city_a"]
        assert gs.cities["city_a"].owner == "faction_2"

    def test_accept_peace_insufficient_tribute(self):
        gs = _make_game_state(
            factions=[
                _make_faction(faction_id="faction_1", gold=500),
                _make_faction(faction_id="faction_2"),
            ],
        )
        declare_war("faction_1", "faction_2", gs, casus_belli="test")

        proposal = {
            "proposer": "faction_1",
            "target": "faction_2",
            "tribute": 10000,
            "cede_cities": [],
            "submission": False,
            "non_aggression_years": 0,
        }

        result = accept_peace(proposal, gs)
        assert result.success is False
        assert "cannot afford" in result.message

    def test_accept_peace_with_non_aggression(self):
        gs = _make_game_state()
        declare_war("faction_1", "faction_2", gs, casus_belli="test")

        proposal = {
            "proposer": "faction_1",
            "target": "faction_2",
            "tribute": 0,
            "cede_cities": [],
            "submission": False,
            "non_aggression_years": 3,
        }

        result = accept_peace(proposal, gs)
        assert result.success is True
        diplo = gs.get_diplomacy("faction_1", "faction_2")
        assert diplo.peace_treaty["non_aggression_until"] is not None


class TestCheckBetrayal:
    """Tests for protocol.check_betrayal."""

    def test_betrayal_within_5_turns(self):
        gs = _make_game_state(turn=5)
        declare_war("faction_1", "faction_2", gs, casus_belli="test")

        # Create an accepted peace treaty
        negotiate_peace("faction_1", "faction_2", {}, gs)
        proposal = {
            "proposer": "faction_1",
            "target": "faction_2",
            "tribute": 0,
            "cede_cities": [],
            "submission": False,
            "non_aggression_years": 0,
        }
        accept_peace(proposal, gs)

        # Check betrayal on turn 8 (3 turns after peace at turn 5)
        gs.turn = 8
        assert check_betrayal("faction_1", "faction_2", gs) is True

    def test_no_betrayal_after_5_turns(self):
        gs = _make_game_state(turn=5)
        declare_war("faction_1", "faction_2", gs, casus_belli="test")

        proposal = {
            "proposer": "faction_1",
            "target": "faction_2",
            "tribute": 0,
            "cede_cities": [],
            "submission": False,
            "non_aggression_years": 0,
        }
        negotiate_peace("faction_1", "faction_2", {}, gs)
        accept_peace(proposal, gs)

        # Check after 6+ turns: no betrayal
        gs.turn = 12
        assert check_betrayal("faction_1", "faction_2", gs) is False

    def test_no_betrayal_without_peace(self):
        gs = _make_game_state()
        assert check_betrayal("faction_1", "faction_2", gs) is False


# =====================================================================
# Tests for Negotiation
# =====================================================================


class TestNegotiation:
    """Tests for diplomacy.negotiation.Negotiation."""

    def test_start_negotiation(self):
        neg = Negotiation()
        neg_id = neg.start_negotiation("faction_1", "faction_2", {"tribute": 100}, turn=1)

        assert neg_id.startswith("neg_")
        state = neg.get_negotiation(neg_id)
        assert state is not None
        assert state.initiator == "faction_1"
        assert state.target == "faction_2"

    def test_respond_accept(self):
        neg = Negotiation()
        neg_id = neg.start_negotiation("faction_1", "faction_2", {}, turn=1)

        result = neg.respond(neg_id, "accept", turn=2)
        assert result is not None
        assert result.response == "accept"
        assert result.turn_resolved == 2

    def test_respond_reject(self):
        neg = Negotiation()
        neg_id = neg.start_negotiation("faction_1", "faction_2", {}, turn=1)

        result = neg.respond(neg_id, "reject", turn=2)
        assert result is not None
        assert result.response == "reject"

    def test_respond_counter(self):
        neg = Negotiation()
        neg_id = neg.start_negotiation("faction_1", "faction_2", {"tribute": 100}, turn=1)

        result = neg.respond(neg_id, "counter", counter_proposal={"tribute": 50}, turn=2)
        assert result is not None
        assert result.response == "counter"
        assert result.counter_proposal == {"tribute": 50}
        assert result.turn_resolved is None  # counter doesn't resolve

    def test_get_active_negotiations(self):
        neg = Negotiation()
        neg.start_negotiation("faction_1", "faction_2", {}, turn=1)
        neg_id2 = neg.start_negotiation("faction_1", "faction_3", {}, turn=1)

        active_f1 = neg.get_active_negotiations("faction_1")
        assert len(active_f1) == 2

    def test_expire_old(self):
        neg = Negotiation()
        neg.start_negotiation("faction_1", "faction_2", {}, turn=1)
        neg.start_negotiation("faction_1", "faction_3", {}, turn=2)

        expired = neg.expire_old(current_turn=5, max_turns=3)
        # First negotiation (turn 1) should expire (5 - 1 = 4 > 3)
        # Second negotiation (turn 2) should NOT expire (5 - 2 = 3, not > 3)
        assert len(expired) == 1

    def test_get_negotiation_not_found(self):
        neg = Negotiation()
        assert neg.get_negotiation("nonexistent") is None

    def test_respond_not_found(self):
        neg = Negotiation()
        assert neg.respond("nonexistent", "accept") is None


# =====================================================================
# Tests for diplomacy tools
# =====================================================================


class TestSendMessageTool:
    """Tests for tools.diplomacy.SendMessageTool."""

    def test_send_message_success(self):
        gs = _make_game_state()
        tool = SendMessageTool()
        from sanguo_game.diplomacy.message_broker import MessageBroker
        broker = MessageBroker()

        result = tool(
            params={
                "faction_id": "faction_1",
                "target_faction": "faction_2",
                "content": "Greetings!",
                "urgency": "normal",
            },
            game_state=gs,
            message_broker=broker,
        )

        assert result.success is True
        assert "message_id" in result.data
        assert "delivery_turn" in result.data

    def test_send_message_no_ap(self):
        gs = _make_game_state()
        gs.factions["faction_1"].action_points["lord"] = 0
        tool = SendMessageTool()

        result = tool(
            params={
                "faction_id": "faction_1",
                "target_faction": "faction_2",
                "content": "Hello",
            },
            game_state=gs,
        )

        assert result.success is False
        assert "AP" in result.message

    def test_send_message_target_not_found(self):
        gs = _make_game_state()
        tool = SendMessageTool()

        result = tool(
            params={
                "faction_id": "faction_1",
                "target_faction": "nonexistent",
                "content": "Hello",
            },
            game_state=gs,
        )

        assert result.success is False

    def test_send_message_empty_content(self):
        gs = _make_game_state()
        tool = SendMessageTool()

        result = tool(
            params={
                "faction_id": "faction_1",
                "target_faction": "faction_2",
                "content": "   ",
            },
            game_state=gs,
        )

        assert result.success is False
        assert "empty" in result.message.lower()

    def test_send_message_deducts_ap(self):
        gs = _make_game_state()
        tool = SendMessageTool()
        from sanguo_game.diplomacy.message_broker import MessageBroker
        broker = MessageBroker()

        initial_ap = gs.factions["faction_1"].action_points["lord"]
        tool(
            params={
                "faction_id": "faction_1",
                "target_faction": "faction_2",
                "content": "Hello",
            },
            game_state=gs,
            message_broker=broker,
        )

        assert gs.factions["faction_1"].action_points["lord"] == initial_ap - 1


class TestFormAllianceTool:
    """Tests for tools.diplomacy.FormAllianceTool."""

    def test_form_alliance_success(self):
        gs = _make_game_state()
        tool = FormAllianceTool()

        result = tool(
            params={
                "faction_id": "faction_1",
                "target_faction": "faction_2",
                "terms": {"non_aggression": True},
            },
            game_state=gs,
        )

        assert result.success is True
        assert result.data["alliance_formed"] is True

        diplo = gs.get_diplomacy("faction_1", "faction_2")
        assert diplo.relation == DiplomacyRelation.ALLIED

    def test_form_alliance_already_allied(self):
        gs = _make_game_state()
        tool = FormAllianceTool()

        # First alliance succeeds
        tool(
            params={
                "faction_id": "faction_1",
                "target_faction": "faction_2",
            },
            game_state=gs,
        )

        # Second alliance fails
        result = tool(
            params={
                "faction_id": "faction_1",
                "target_faction": "faction_2",
            },
            game_state=gs,
        )

        assert result.success is False
        assert "Already allied" in result.message

    def test_form_alliance_no_ap(self):
        gs = _make_game_state()
        gs.factions["faction_1"].action_points["lord"] = 0
        tool = FormAllianceTool()

        result = tool(
            params={
                "faction_id": "faction_1",
                "target_faction": "faction_2",
            },
            game_state=gs,
        )

        assert result.success is False

    def test_form_alliance_deducts_ap(self):
        gs = _make_game_state()
        tool = FormAllianceTool()

        initial_ap = gs.factions["faction_1"].action_points["lord"]
        tool(
            params={
                "faction_id": "faction_1",
                "target_faction": "faction_2",
            },
            game_state=gs,
        )

        assert gs.factions["faction_1"].action_points["lord"] == initial_ap - 1


class TestDeclareWarTool:
    """Tests for tools.diplomacy.DeclareWarTool."""

    def test_declare_war_with_casus_belli(self):
        gs = _make_game_state()
        tool = DeclareWarTool()

        result = tool(
            params={
                "faction_id": "faction_1",
                "target_faction": "faction_2",
                "casus_belli": "border raid",
            },
            game_state=gs,
        )

        assert result.success is True
        assert result.data["war_declared"] is True

    def test_declare_war_no_casus_belli_penalty(self):
        gs = _make_game_state()
        tool = DeclareWarTool()

        initial_rep = gs.factions["faction_1"].reputation
        result = tool(
            params={
                "faction_id": "faction_1",
                "target_faction": "faction_2",
            },
            game_state=gs,
        )

        assert result.success is True
        assert gs.factions["faction_1"].reputation < initial_rep

    def test_declare_war_already_at_war(self):
        gs = _make_game_state()
        tool = DeclareWarTool()

        tool(
            params={
                "faction_id": "faction_1",
                "target_faction": "faction_2",
                "casus_belli": "test",
            },
            game_state=gs,
        )

        result = tool(
            params={
                "faction_id": "faction_1",
                "target_faction": "faction_2",
                "casus_belli": "test2",
            },
            game_state=gs,
        )

        assert result.success is False

    def test_declare_war_no_ap(self):
        gs = _make_game_state()
        gs.factions["faction_1"].action_points["lord"] = 0
        tool = DeclareWarTool()

        result = tool(
            params={
                "faction_id": "faction_1",
                "target_faction": "faction_2",
                "casus_belli": "test",
            },
            game_state=gs,
        )

        assert result.success is False

    def test_declare_war_deducts_ap(self):
        gs = _make_game_state()
        tool = DeclareWarTool()

        initial_ap = gs.factions["faction_1"].action_points["lord"]
        tool(
            params={
                "faction_id": "faction_1",
                "target_faction": "faction_2",
                "casus_belli": "test",
            },
            game_state=gs,
        )

        assert gs.factions["faction_1"].action_points["lord"] == initial_ap - 1


class TestNegotiatePeaceTool:
    """Tests for tools.diplomacy.NegotiatePeaceTool."""

    def test_negotiate_peace_success(self):
        gs = _make_game_state()
        # First declare war
        declare_war("faction_1", "faction_2", gs, casus_belli="test")
        # Reset AP
        gs.factions["faction_1"].action_points["lord"] = 4

        tool = NegotiatePeaceTool()
        result = tool(
            params={
                "faction_id": "faction_1",
                "target_faction": "faction_2",
                "terms": {"tribute": 1000},
            },
            game_state=gs,
        )

        assert result.success is True
        assert "negotiation_id" in result.data

    def test_negotiate_peace_not_at_war(self):
        gs = _make_game_state()
        tool = NegotiatePeaceTool()

        result = tool(
            params={
                "faction_id": "faction_1",
                "target_faction": "faction_2",
                "terms": {},
            },
            game_state=gs,
        )

        assert result.success is False
        assert "not at war" in result.message.lower()

    def test_negotiate_peace_cannot_afford_tribute(self):
        gs = _make_game_state(
            factions=[
                _make_faction(faction_id="faction_1", gold=500),
                _make_faction(faction_id="faction_2"),
            ],
        )
        declare_war("faction_1", "faction_2", gs, casus_belli="test")
        gs.factions["faction_1"].action_points["lord"] = 4

        tool = NegotiatePeaceTool()
        result = tool(
            params={
                "faction_id": "faction_1",
                "target_faction": "faction_2",
                "terms": {"tribute": 10000},
            },
            game_state=gs,
        )

        assert result.success is False
        assert "afford" in result.message.lower()

    def test_negotiate_peace_no_ap(self):
        gs = _make_game_state()
        declare_war("faction_1", "faction_2", gs, casus_belli="test")
        gs.factions["faction_1"].action_points["lord"] = 0

        tool = NegotiatePeaceTool()
        result = tool(
            params={
                "faction_id": "faction_1",
                "target_faction": "faction_2",
                "terms": {},
            },
            game_state=gs,
        )

        assert result.success is False

    def test_negotiate_peace_deducts_ap(self):
        gs = _make_game_state()
        declare_war("faction_1", "faction_2", gs, casus_belli="test")
        gs.factions["faction_1"].action_points["lord"] = 4

        tool = NegotiatePeaceTool()
        initial_ap = gs.factions["faction_1"].action_points["lord"]
        tool(
            params={
                "faction_id": "faction_1",
                "target_faction": "faction_2",
                "terms": {},
            },
            game_state=gs,
        )

        assert gs.factions["faction_1"].action_points["lord"] == initial_ap - 1


# ---------------------------------------------------------------------------
# Bug-fix regression tests: MessageBroker delivery & retrieval
# ---------------------------------------------------------------------------


class TestMessageBrokerDeliveryRetention:
    """Regression tests for Bug 2: delivered messages must remain
    accessible to AI agents.

    Before the fix, ``deliver_pending`` removed delivered messages from
    ``pending_messages``, and ``get_pending_for`` only returned
    undelivered messages — so AI agents could never read messages that
    arrived during phase 0.
    """

    def test_delivered_messages_stored_separately(self):
        """deliver_pending moves delivered messages to delivered_messages."""
        broker = MessageBroker()
        msg = broker.send_message(
            sender="f1", recipient="f2", content="hello",
            turn=1, urgency="normal", game_map=None, cities={},
        )

        delivered = broker.deliver_pending(current_turn=msg.delivery_turn)
        assert len(delivered) == 1
        assert delivered[0].is_delivered is True
        assert len(broker.pending_messages) == 0
        assert len(broker.delivered_messages) == 1

    def test_get_delivered_for_returns_delivered_messages(self):
        """get_delivered_for returns messages already delivered to a faction."""
        broker = MessageBroker()
        msg = broker.send_message(
            sender="f1", recipient="f2", content="hello",
            turn=1, urgency="normal", game_map=None, cities={},
        )
        broker.deliver_pending(current_turn=msg.delivery_turn)

        delivered_to_f2 = broker.get_delivered_for("f2")
        assert len(delivered_to_f2) == 1
        assert delivered_to_f2[0].content == "hello"
        assert delivered_to_f2[0].is_delivered is True

    def test_get_delivered_for_filters_by_recipient(self):
        """get_delivered_for only returns messages for the specified faction."""
        broker = MessageBroker()
        broker.send_message(
            sender="f1", recipient="f2", content="to f2",
            turn=1, urgency="normal", game_map=None, cities={},
        )
        broker.send_message(
            sender="f1", recipient="f3", content="to f3",
            turn=1, urgency="normal", game_map=None, cities={},
        )
        broker.deliver_pending(current_turn=10)

        assert len(broker.get_delivered_for("f2")) == 1
        assert len(broker.get_delivered_for("f3")) == 1
        assert len(broker.get_delivered_for("f1")) == 0

    def test_ai_can_read_delivered_messages(self):
        """After delivery in phase 0, AI can read messages via get_delivered_for."""
        broker = MessageBroker()
        msg = broker.send_message(
            sender="f1", recipient="f2", content="urgent alliance proposal",
            turn=1, urgency="urgent", game_map=None, cities={},
        )

        delivered = broker.deliver_pending(current_turn=msg.delivery_turn)
        assert len(delivered) == 1

        pending = broker.get_pending_for("f2")
        delivered_msgs = broker.get_delivered_for("f2")

        assert len(pending) == 0
        assert len(delivered_msgs) == 1
        assert delivered_msgs[0].content == "urgent alliance proposal"

    def test_delivered_messages_cleared_each_turn(self):
        """deliver_pending clears old delivered messages, keeping only current turn's."""
        broker = MessageBroker()
        # Send a message that delivers on turn 2
        broker.send_message(
            sender="f1", recipient="f2", content="msg1",
            turn=1, urgency="urgent", game_map=None, cities={},
        )
        # Deliver on turn 10
        broker.deliver_pending(current_turn=10)
        assert len(broker.get_delivered_for("f2")) == 1

        # Simulate next turn: send a new message and deliver
        # The old msg1 is gone from pending (already delivered), so only
        # the new message appears.  The old delivered messages are cleared.
        broker.send_message(
            sender="f3", recipient="f2", content="msg2",
            turn=3, urgency="normal", game_map=None, cities={},
        )
        broker.deliver_pending(current_turn=10)
        # Only msg2 should be visible (msg1 was cleared, msg2 just delivered)
        delivered = broker.get_delivered_for("f2")
        assert len(delivered) == 1
        assert delivered[0].content == "msg2"

    def test_same_turn_multiple_messages(self):
        """Multiple messages delivered in the same call are all visible."""
        broker = MessageBroker()
        broker.send_message(
            sender="f1", recipient="f2", content="msg1",
            turn=1, urgency="urgent", game_map=None, cities={},
        )
        broker.send_message(
            sender="f3", recipient="f2", content="msg2",
            turn=1, urgency="normal", game_map=None, cities={},
        )

        broker.deliver_pending(current_turn=10)

        all_delivered = broker.get_delivered_for("f2")
        assert len(all_delivered) == 2
