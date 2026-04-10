"""
sanguo_game.diplomacy.protocol -- Alliance, war, and peace protocols.

Pure functions that mutate the diplomacy state in a ``GameState``,
returning ``ToolResult`` with the outcome.
"""

from __future__ import annotations

from typing import Dict, List, Optional

from sanguo_game.config import REPUTATION_DIPLOMACY, REPUTATION_RANGE
from sanguo_game.engine.game_state import (
    DiplomacyRelation,
    DiplomacyState,
    GameState,
)
from sanguo_game.tools.base import ToolResult


# =====================================================================
# Alliance
# =====================================================================


def form_alliance(
    faction_a: str,
    faction_b: str,
    terms: dict,
    game_state: GameState,
) -> ToolResult:
    """Establish an alliance between two factions.

    Parameters
    ----------
    faction_a, faction_b : str
        The two faction ids.
    terms : dict
        ``{non_aggression: bool, military_aid: bool,
        resource_sharing: bool, duration: int}``
    game_state : GameState

    Returns
    -------
    ToolResult
        success if the alliance was established.
    """
    # Validate factions exist
    fa = game_state.get_faction(faction_a)
    fb = game_state.get_faction(faction_b)
    if fa is None:
        return ToolResult(success=False, message=f"Faction '{faction_a}' not found")
    if fb is None:
        return ToolResult(success=False, message=f"Faction '{faction_b}' not found")

    # Validate factions are alive
    if not fa.is_alive:
        return ToolResult(success=False, message=f"Faction '{faction_a}' is eliminated")
    if not fb.is_alive:
        return ToolResult(success=False, message=f"Faction '{faction_b}' is eliminated")

    # Validate not already allied
    diplo = game_state.get_diplomacy(faction_a, faction_b)
    if diplo.relation == DiplomacyRelation.ALLIED:
        return ToolResult(
            success=False,
            message=f"'{faction_a}' and '{faction_b}' are already allied",
        )

    # Validate not at war (must negotiate peace first)
    if diplo.relation == DiplomacyRelation.AT_WAR:
        return ToolResult(
            success=False,
            message=(
                f"'{faction_a}' and '{faction_b}' are at war. "
                "Negotiate peace before forming an alliance."
            ),
        )

    # Set alliance
    diplo.relation = DiplomacyRelation.ALLIED
    diplo.alliance_terms = {
        "non_aggression": terms.get("non_aggression", True),
        "military_aid": terms.get("military_aid", False),
        "resource_sharing": terms.get("resource_sharing", False),
        "duration": terms.get("duration", 20),  # default 20 turns
        "formed_turn": game_state.turn,
    }

    return ToolResult(
        success=True,
        message=f"Alliance formed between '{faction_a}' and '{faction_b}'",
        data={
            "alliance_formed": True,
            "terms": diplo.alliance_terms,
        },
    )


def break_alliance(
    faction_a: str,
    faction_b: str,
    game_state: GameState,
) -> ToolResult:
    """Break an alliance between two factions.

    Applies a reputation penalty to the initiating faction.

    Parameters
    ----------
    faction_a : str
        The faction initiating the break.
    faction_b : str
        The other faction.
    game_state : GameState

    Returns
    -------
    ToolResult
    """
    # Validate factions exist
    fa = game_state.get_faction(faction_a)
    fb = game_state.get_faction(faction_b)
    if fa is None:
        return ToolResult(success=False, message=f"Faction '{faction_a}' not found")
    if fb is None:
        return ToolResult(success=False, message=f"Faction '{faction_b}' not found")

    # Validate currently allied
    diplo = game_state.get_diplomacy(faction_a, faction_b)
    if diplo.relation != DiplomacyRelation.ALLIED:
        return ToolResult(
            success=False,
            message=f"'{faction_a}' and '{faction_b}' are not allied",
        )

    # Apply reputation penalty to the breaker
    penalty = REPUTATION_DIPLOMACY["alliance_broken"]  # -8
    new_rep = max(REPUTATION_RANGE[0], fa.reputation + penalty)
    fa.reputation = new_rep

    # Reset diplomacy state
    diplo.relation = DiplomacyRelation.NEUTRAL
    diplo.alliance_terms = None

    return ToolResult(
        success=True,
        message=f"Alliance broken by '{faction_a}'. Reputation penalty: {penalty}",
        data={
            "alliance_broken": True,
            "reputation_change": penalty,
            "new_reputation": new_rep,
        },
        state_changes={
            "faction_id": faction_a,
            "reputation_change": penalty,
        },
    )


# =====================================================================
# War
# =====================================================================


def declare_war(
    faction_a: str,
    faction_b: str,
    game_state: GameState,
    casus_belli: Optional[str] = None,
) -> ToolResult:
    """Declare war from faction_a against faction_b.

    If no *casus_belli* is provided, applies an "undeclared war" reputation
    penalty.  Breaks any existing alliance.

    Parameters
    ----------
    faction_a : str
        The declaring faction.
    faction_b : str
        The target faction.
    game_state : GameState
    casus_belli : str or None
        Optional justification string.

    Returns
    -------
    ToolResult
    """
    fa = game_state.get_faction(faction_a)
    fb = game_state.get_faction(faction_b)
    if fa is None:
        return ToolResult(success=False, message=f"Faction '{faction_a}' not found")
    if fb is None:
        return ToolResult(success=False, message=f"Faction '{faction_b}' not found")

    if not fa.is_alive:
        return ToolResult(success=False, message=f"Faction '{faction_a}' is eliminated")
    if not fb.is_alive:
        return ToolResult(success=False, message=f"Faction '{faction_b}' is eliminated")

    # Already at war?
    diplo = game_state.get_diplomacy(faction_a, faction_b)
    if diplo.relation == DiplomacyRelation.AT_WAR:
        return ToolResult(
            success=False,
            message=f"'{faction_a}' and '{faction_b}' are already at war",
        )

    rep_change = 0

    # Break alliance if allied
    if diplo.relation == DiplomacyRelation.ALLIED:
        alliance_penalty = REPUTATION_DIPLOMACY["alliance_broken"]
        fa.reputation = max(REPUTATION_RANGE[0], fa.reputation + alliance_penalty)
        rep_change += alliance_penalty
        diplo.alliance_terms = None

    # No casus_belli → undeclared war penalty
    if not casus_belli:
        undeclared_penalty = REPUTATION_DIPLOMACY["undeclared_war"]  # -10
        fa.reputation = max(REPUTATION_RANGE[0], fa.reputation + undeclared_penalty)
        rep_change += undeclared_penalty

    # Check betrayal (attacking within 5 turns of peace)
    if check_betrayal(faction_a, faction_b, game_state):
        betrayal_penalty = REPUTATION_DIPLOMACY["betrayal_after_peace"]  # -15
        fa.reputation = max(REPUTATION_RANGE[0], fa.reputation + betrayal_penalty)
        rep_change += betrayal_penalty

    # Set war state
    diplo.relation = DiplomacyRelation.AT_WAR
    diplo.war_turn = game_state.turn
    diplo.peace_treaty = None

    return ToolResult(
        success=True,
        message=(
            f"War declared by '{faction_a}' against '{faction_b}'"
            + (f" (casus belli: {casus_belli})" if casus_belli else " (no casus belli)")
        ),
        data={
            "war_declared": True,
            "reputation_change": rep_change,
            "new_reputation": fa.reputation,
            "casus_belli": casus_belli,
        },
        state_changes={
            "faction_id": faction_a,
            "reputation_change": rep_change,
        },
    )


# =====================================================================
# Peace
# =====================================================================


def negotiate_peace(
    faction_a: str,
    faction_b: str,
    terms: dict,
    game_state: GameState,
) -> ToolResult:
    """Negotiate peace terms between warring factions.

    Parameters
    ----------
    faction_a, faction_b : str
        The two warring factions.
    terms : dict
        ``{tribute: int, cede_cities: list, submission: bool,
        non_aggression_years: int}``
    game_state : GameState

    Returns
    -------
    ToolResult
    """
    fa = game_state.get_faction(faction_a)
    fb = game_state.get_faction(faction_b)
    if fa is None:
        return ToolResult(success=False, message=f"Faction '{faction_a}' not found")
    if fb is None:
        return ToolResult(success=False, message=f"Faction '{faction_b}' not found")

    # Must be at war
    diplo = game_state.get_diplomacy(faction_a, faction_b)
    if diplo.relation != DiplomacyRelation.AT_WAR:
        return ToolResult(
            success=False,
            message=f"'{faction_a}' and '{faction_b}' are not at war",
        )

    # Validate tribute
    tribute = terms.get("tribute", 0)
    if tribute < 0:
        return ToolResult(success=False, message="Tribute cannot be negative")

    # Validate cede_cities: each city must exist and be owned by the ceding faction
    cede_cities: List[str] = terms.get("cede_cities", [])
    for city_id in cede_cities:
        city = game_state.get_city(city_id)
        if city is None:
            return ToolResult(
                success=False,
                message=f"City '{city_id}' does not exist",
            )
        # Cities must be owned by faction_a (the one offering peace)
        if city.owner != faction_a:
            return ToolResult(
                success=False,
                message=(
                    f"City '{city_id}' is owned by '{city.owner}', "
                    f"not '{faction_a}'"
                ),
            )

    # Validate non_aggression_years
    non_aggression_years = terms.get("non_aggression_years", 0)
    if non_aggression_years < 0:
        return ToolResult(
            success=False,
            message="non_aggression_years cannot be negative",
        )

    # Store the peace proposal in diplomacy state
    peace_treaty = {
        "proposer": faction_a,
        "target": faction_b,
        "tribute": tribute,
        "cede_cities": cede_cities,
        "submission": terms.get("submission", False),
        "non_aggression_years": non_aggression_years,
        "proposed_turn": game_state.turn,
        "status": "proposed",
    }

    diplo.peace_treaty = peace_treaty

    return ToolResult(
        success=True,
        message=f"Peace proposal created by '{faction_a}' to '{faction_b}'",
        data={
            "negotiation_started": True,
            "terms": peace_treaty,
        },
    )


def accept_peace(
    proposal: dict,
    game_state: GameState,
) -> ToolResult:
    """Accept a peace proposal and apply terms.

    Parameters
    ----------
    proposal : dict
        The peace treaty dict (from ``DiplomacyState.peace_treaty``).
    game_state : GameState

    Returns
    -------
    ToolResult
    """
    faction_a = proposal.get("proposer", "")
    faction_b = proposal.get("target", "")

    fa = game_state.get_faction(faction_a)
    fb = game_state.get_faction(faction_b)
    if fa is None or fb is None:
        return ToolResult(success=False, message="Faction not found")

    diplo = game_state.get_diplomacy(faction_a, faction_b)

    # Apply tribute
    tribute = proposal.get("tribute", 0)
    if tribute > 0:
        if fa.gold < tribute:
            return ToolResult(
                success=False,
                message=(
                    f"'{faction_a}' cannot afford tribute "
                    f"({tribute} gold, has {fa.gold})"
                ),
            )
        fa.gold -= tribute
        fb.gold += tribute

    # Apply city cession
    cede_cities = proposal.get("cede_cities", [])
    for city_id in cede_cities:
        city = game_state.get_city(city_id)
        if city is not None:
            city.owner = faction_b

    # Apply submission (faction_a becomes vassal -- represented as
    # neutral with a non-aggression term)
    non_aggression_years = proposal.get("non_aggression_years", 0)

    # Update diplomacy state to neutral
    diplo.relation = DiplomacyRelation.NEUTRAL
    diplo.war_turn = None
    diplo.peace_treaty = {
        **proposal,
        "status": "accepted",
        "accepted_turn": game_state.turn,
        "non_aggression_until": (
            game_state.turn + non_aggression_years * 4
            if non_aggression_years > 0 else None
        ),
    }

    return ToolResult(
        success=True,
        message=f"Peace accepted between '{faction_a}' and '{faction_b}'",
        data={
            "peace_accepted": True,
            "tribute_paid": tribute,
            "cities_ceded": cede_cities,
        },
        state_changes={
            "faction_a": faction_a,
            "faction_b": faction_b,
            "tribute": tribute,
            "ceded_cities": cede_cities,
        },
    )


def check_betrayal(
    faction_a: str,
    faction_b: str,
    game_state: GameState,
) -> bool:
    """Check if attacking within 5 turns of peace counts as betrayal.

    A betrayal occurs when *faction_a* declares war on *faction_b* within
    5 turns of an accepted peace treaty between them.

    Parameters
    ----------
    faction_a : str
        The attacking/declaring faction.
    faction_b : str
        The target faction.
    game_state : GameState

    Returns
    -------
    bool
        ``True`` if this counts as a betrayal.
    """
    diplo = game_state.get_diplomacy(faction_a, faction_b)

    if diplo.peace_treaty is None:
        return False

    treaty = diplo.peace_treaty
    if treaty.get("status") != "accepted":
        return False

    accepted_turn = treaty.get("accepted_turn", 0)
    if accepted_turn and (game_state.turn - accepted_turn) <= 5:
        return True

    return False
