"""
sanguo_game.diplomacy.message_broker -- Message delivery between factions.

Manages creation, routing, and delivery of diplomatic messages with
delivery time based on geographic distance between faction capitals.
"""

from __future__ import annotations

import math
import uuid
from typing import TYPE_CHECKING, List, Optional

from sanguo_game.config import MESSAGE_DELIVERY_FAR
from sanguo_game.engine.game_state import Message

if TYPE_CHECKING:
    from sanguo_game.map.map_data import GameMap


class MessageBroker:
    """Manages message delivery between factions.

    Messages are created with a delivery turn calculated from the
    geographic distance between the sender's and recipient's capital
    cities.  Messages accumulate in ``pending_messages`` until their
    delivery turn is reached.
    """

    def __init__(self) -> None:
        self.pending_messages: List[Message] = []
        self.delivered_messages: List[Message] = []

    # ------------------------------------------------------------------
    # Core API
    # ------------------------------------------------------------------

    def send_message(
        self,
        sender: str,
        recipient: str,
        content: str,
        turn: int,
        urgency: str,
        game_map: Optional["GameMap"],
        cities: dict,
    ) -> Message:
        """Create a message with delivery time based on distance.

        Delivery time = min(2.0, path_distance * 0.3).
        Adjacent factions arrive in ~0.5 turns; far factions up to 2 turns.
        Urgent messages get a 0.5-turn reduction (minimum 0.5 turns).

        Parameters
        ----------
        sender : str
            Faction id of the sender.
        recipient : str
            Faction id of the recipient.
        content : str
            Message body.
        turn : int
            Current turn when the message is sent.
        urgency : str
            ``"normal"`` or ``"urgent"``.
        game_map : GameMap or None
            The game map for pathfinding.  If ``None``, delivery defaults
            to MESSAGE_DELIVERY_FAR turns.
        cities : dict
            ``{city_id: City}`` mapping used to find faction capitals.

        Returns
        -------
        Message
            The newly created (undelivered) message.
        """
        path_distance = self._compute_path_distance(
            sender, recipient, game_map, cities,
        )

        # Base delivery time: min(2.0, path_distance * 0.3)
        delivery_time = min(MESSAGE_DELIVERY_FAR, path_distance * 0.3)

        # Urgency reduction
        if urgency == "urgent":
            delivery_time = max(0.5, delivery_time - 0.5)

        # Ensure minimum 0.5 turns
        delivery_time = max(0.5, delivery_time)

        delivery_turn = turn + delivery_time
        # Round up to next full turn for integer delivery_turn field
        delivery_turn_int = math.ceil(delivery_turn)

        message = Message(
            id=f"msg_{uuid.uuid4().hex[:8]}",
            sender=sender,
            recipient=recipient,
            content=content,
            turn_sent=turn,
            delivery_turn=delivery_turn_int,
            urgency=urgency,
            is_delivered=False,
        )

        self.pending_messages.append(message)
        return message

    def deliver_pending(self, current_turn: int) -> List[Message]:
        """Deliver all messages whose delivery_turn <= current_turn.

        Delivered messages are moved to ``delivered_messages`` so they
        remain accessible via ``get_delivered_for``.

        Returns
        -------
        List[Message]
            List of newly delivered messages.
        """
        delivered: List[Message] = []
        remaining: List[Message] = []

        # Clear previously delivered messages so AI only sees messages
        # delivered in the current turn (not accumulated history).
        self.delivered_messages.clear()

        for msg in self.pending_messages:
            if msg.delivery_turn <= current_turn and not msg.is_delivered:
                msg.is_delivered = True
                delivered.append(msg)
            else:
                remaining.append(msg)

        self.pending_messages = remaining
        self.delivered_messages.extend(delivered)
        return delivered

    def get_pending_for(self, faction_id: str) -> List[Message]:
        """Get undelivered messages for a faction.

        Parameters
        ----------
        faction_id : str
            The faction to query.

        Returns
        -------
        List[Message]
            All pending (undelivered) messages addressed to *faction_id*.
        """
        return [
            m for m in self.pending_messages
            if m.recipient == faction_id and not m.is_delivered
        ]

    def get_messages_for(self, faction_id: str) -> List[Message]:
        """Get all messages (delivered + pending) for a faction.

        Parameters
        ----------
        faction_id : str
            The faction to query.

        Returns
        -------
        List[Message]
            All messages involving *faction_id* as sender or recipient
            that are tracked by this broker.
        """
        return [
            m for m in self.pending_messages + self.delivered_messages
            if m.recipient == faction_id or m.sender == faction_id
        ]

    def get_delivered_for(self, faction_id: str) -> List[Message]:
        """Get delivered messages addressed to a faction.

        Unlike ``get_pending_for`` which only returns *undelivered*
        messages, this returns messages that have already been delivered
        (e.g. during phase 0) so that AI agents can read them when they
        act in phases 1 and 3.

        Parameters
        ----------
        faction_id : str
            The faction to query.

        Returns
        -------
        List[Message]
            All delivered messages addressed to *faction_id*.
        """
        return [
            m for m in self.delivered_messages
            if m.recipient == faction_id
        ]

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _find_capital(faction_id: str, cities: dict) -> Optional[str]:
        """Find the capital city_id for a faction.

        Looks for the first city owned by the faction.  Returns ``None``
        if the faction owns no cities.
        """
        for city_id, city in cities.items():
            if city.owner == faction_id:
                return city_id
        return None

    def _compute_path_distance(
        self,
        sender: str,
        recipient: str,
        game_map: Optional["GameMap"],
        cities: dict,
    ) -> float:
        """Compute shortest-path distance between faction capitals.

        Returns a default distance of 5.0 if the map is unavailable or
        either faction has no cities.
        """
        default_distance = 5.0

        if game_map is None:
            return default_distance

        sender_cap = self._find_capital(sender, cities)
        recipient_cap = self._find_capital(recipient, cities)

        if sender_cap is None or recipient_cap is None:
            return default_distance

        if sender_cap == recipient_cap:
            return 0.0

        try:
            from sanguo_game.map.pathfinding import dijkstra
            _path, cost = dijkstra(game_map, sender_cap, recipient_cap)
            return cost
        except (ValueError, KeyError):
            return default_distance
