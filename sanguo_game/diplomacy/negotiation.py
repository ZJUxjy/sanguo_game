"""
sanguo_game.diplomacy.negotiation -- Negotiation flow management.

Tracks active negotiations between factions: creation, response, and
expiration.
"""

from __future__ import annotations

import uuid
from typing import Dict, List, Optional

from pydantic import BaseModel, Field


class NegotiationState(BaseModel):
    """Snapshot of a single negotiation."""

    id: str
    initiator: str  # faction_id
    target: str  # faction_id
    proposal: Dict = Field(default_factory=dict)
    response: Optional[str] = None  # "accept" / "reject" / "counter"
    counter_proposal: Optional[Dict] = None
    turn_created: int = 0
    turn_resolved: Optional[int] = None


class Negotiation:
    """Manages ongoing negotiations.

    Negotiations are created by one faction proposing terms to another.
    The target can accept, reject, or counter-offer.  Negotiations that
    are not resolved within *max_turns* expire automatically.
    """

    def __init__(self) -> None:
        self._negotiations: Dict[str, NegotiationState] = {}

    # ------------------------------------------------------------------
    # Core API
    # ------------------------------------------------------------------

    def start_negotiation(
        self,
        initiator: str,
        target: str,
        proposal: dict,
        turn: int = 0,
    ) -> str:
        """Start a new negotiation.

        Parameters
        ----------
        initiator : str
            Faction id of the proposing side.
        target : str
            Faction id of the receiving side.
        proposal : dict
            The proposed terms.
        turn : int
            Current game turn.

        Returns
        -------
        str
            The negotiation id.
        """
        neg_id = f"neg_{uuid.uuid4().hex[:8]}"
        state = NegotiationState(
            id=neg_id,
            initiator=initiator,
            target=target,
            proposal=proposal,
            turn_created=turn,
        )
        self._negotiations[neg_id] = state
        return neg_id

    def respond(
        self,
        negotiation_id: str,
        response: str,
        counter_proposal: Optional[dict] = None,
        turn: int = 0,
    ) -> Optional[NegotiationState]:
        """Respond to a negotiation.

        Parameters
        ----------
        negotiation_id : str
            The id returned by ``start_negotiation``.
        response : str
            One of ``"accept"``, ``"reject"``, ``"counter"``.
        counter_proposal : dict or None
            Required when *response* is ``"counter"``.
        turn : int
            Current game turn (used for the resolved timestamp).

        Returns
        -------
        NegotiationState or None
            The updated negotiation state, or ``None`` if not found.
        """
        neg = self._negotiations.get(negotiation_id)
        if neg is None:
            return None

        if response not in ("accept", "reject", "counter"):
            return None

        neg.response = response
        neg.turn_resolved = turn if response != "counter" else None

        if response == "counter" and counter_proposal is not None:
            neg.counter_proposal = counter_proposal

        return neg

    def get_active_negotiations(self, faction_id: str) -> List[NegotiationState]:
        """Get negotiations involving this faction that are still open.

        Parameters
        ----------
        faction_id : str
            The faction to query.

        Returns
        -------
        List[NegotiationState]
            Active negotiations where *faction_id* is initiator or target.
        """
        return [
            n for n in self._negotiations.values()
            if (n.initiator == faction_id or n.target == faction_id)
            and n.turn_resolved is None
        ]

    def get_negotiation(self, negotiation_id: str) -> Optional[NegotiationState]:
        """Look up a negotiation by id."""
        return self._negotiations.get(negotiation_id)

    def expire_old(self, current_turn: int, max_turns: int = 3) -> List[str]:
        """Expire negotiations older than *max_turns* (auto-reject).

        Parameters
        ----------
        current_turn : int
            The current game turn.
        max_turns : int
            Maximum number of turns a negotiation may stay open.

        Returns
        -------
        List[str]
            Negotiation ids that were expired.
        """
        expired: List[str] = []
        for neg_id, neg in self._negotiations.items():
            if neg.turn_resolved is not None:
                continue
            if (current_turn - neg.turn_created) > max_turns:
                neg.response = "reject"
                neg.turn_resolved = current_turn
                expired.append(neg_id)
        return expired

    def get_all_negotiations(self, faction_id: str) -> List[NegotiationState]:
        """Get all negotiations (active + resolved) for a faction."""
        return [
            n for n in self._negotiations.values()
            if n.initiator == faction_id or n.target == faction_id
        ]
