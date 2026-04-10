"""
sanguo_game.api.spectator_api -- Spectator mode for watching AI games.

``SpectatorAPI`` provides a global read-only view of the game, suitable
for human spectators watching AI-vs-AI matches.
"""

from __future__ import annotations

from typing import Dict, List, Optional

from sanguo_game.engine.game_engine import GameEngine
from sanguo_game.engine.game_state import BattleRecord


class SpectatorAPI:
    """Spectator mode for watching AI games.

    Parameters
    ----------
    game_engine:
        The running ``GameEngine`` instance.
    """

    def __init__(self, game_engine: GameEngine) -> None:
        self.engine = game_engine
        self._event_stream: List[dict] = []

    # ------------------------------------------------------------------
    # Turn summary
    # ------------------------------------------------------------------

    def get_turn_summary(self, turn: Optional[int] = None) -> dict:
        """Get summary of a turn (current if *None*).

        Returns a structured event list with battles, diplomacy, and
        economy changes.
        """
        state = self.engine.state
        target_turn = turn if turn is not None else state.turn

        # Search the engine's turn_log for the requested turn
        for entry in self.engine.turn_log:
            if entry.get("turn") == target_turn:
                return entry

        # If the requested turn is the current turn, build a live summary
        if target_turn == state.turn:
            return self._build_current_summary()

        return {"turn": target_turn, "info": "No data available for this turn"}

    # ------------------------------------------------------------------
    # Battle log
    # ------------------------------------------------------------------

    def get_battle_log(self) -> List[dict]:
        """Get all battle records as a list of dicts."""
        return [
            {
                "turn": br.turn,
                "phase": br.phase,
                "battle_type": br.battle_type.value,
                "attacker": br.attacker_faction,
                "defender": br.defender_faction,
                "location": br.location,
                "attacker_cp": br.attacker_cp,
                "defender_cp": br.defender_cp,
                "result": br.result,
                "attacker_casualties": br.attacker_casualties,
                "defender_casualties": br.defender_casualties,
                "city_captured": br.city_captured,
            }
            for br in self.engine.state.battle_log
        ]

    # ------------------------------------------------------------------
    # Faction status
    # ------------------------------------------------------------------

    def get_faction_status(self) -> List[dict]:
        """Get status of all factions.

        Returns a list of faction summary dicts with name, resources,
        cities, armies, and diplomacy.
        """
        state = self.engine.state
        result: List[dict] = []

        for fid, faction in state.factions.items():
            cities = state.get_faction_cities(fid)
            armies = state.get_faction_armies(fid)
            generals = state.get_faction_generals(fid)

            total_troops = sum(a.troops.total for a in armies)

            # Diplomacy summary
            diplomacy: Dict[str, str] = {}
            for other_id in state.factions:
                if other_id == fid:
                    continue
                diplo = state.get_diplomacy(fid, other_id)
                diplomacy[other_id] = diplo.relation.value

            # Score from engine
            score = self.engine.get_faction_score(fid)

            result.append({
                "id": fid,
                "name": faction.name,
                "lord": faction.lord,
                "is_alive": faction.is_alive,
                "gold": faction.gold,
                "reputation": faction.reputation,
                "cities": len(cities),
                "armies": len(armies),
                "generals": len(generals),
                "total_troops": total_troops,
                "score": score,
                "diplomacy": diplomacy,
            })

        return result

    # ------------------------------------------------------------------
    # Map state
    # ------------------------------------------------------------------

    def get_map_state(self) -> dict:
        """Get full map state (city ownership, army positions).

        Returns a dict mapping city IDs to ownership and listing all
        army positions.
        """
        state = self.engine.state

        cities_info: Dict[str, dict] = {}
        for cid, city in state.cities.items():
            cities_info[cid] = {
                "name": city.name,
                "owner": city.owner,
                "terrain": city.terrain.value,
                "defense": city.defense,
                "prosperity": city.prosperity,
                "grain_stock": city.grain_stock,
            }

        armies_info: List[dict] = []
        for army in state.armies.values():
            armies_info.append({
                "id": army.id,
                "faction": army.faction,
                "position": army.position,
                "destination": army.destination,
                "status": army.status.value,
                "troops": army.troops.total,
                "morale": army.morale,
                "march_progress": army.march_progress,
            })

        return {
            "turn": state.turn,
            "season": state.season.value,
            "cities": cities_info,
            "armies": armies_info,
        }

    # ------------------------------------------------------------------
    # Event stream
    # ------------------------------------------------------------------

    def get_event_stream(self) -> List[dict]:
        """Get full event stream for replay.

        Returns the accumulated list of turn events and battles.
        """
        # Return a copy of accumulated events plus the engine's turn log
        return list(self._event_stream)

    def record_event(self, event: dict) -> None:
        """Record an event into the spectator's event stream.

        Called by ``GameServer`` after each turn.
        """
        self._event_stream.append(event)

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _build_current_summary(self) -> dict:
        """Build a summary dict for the current (in-progress) turn."""
        state = self.engine.state

        current_battles = [
            br.model_dump()
            for br in state.battle_log
            if br.turn == state.turn
        ]

        return {
            "turn": state.turn,
            "phase": state.phase.value,
            "season": state.season.value,
            "battles": current_battles,
            "events": list(state.event_log),
            "faction_status": self.get_faction_status(),
        }
