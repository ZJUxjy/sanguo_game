"""
sanguo_game.engine.game_engine -- Main game engine orchestrating turns and phases.

The ``GameEngine`` drives the six-phase turn loop (phases 0-5), manages
initialisation from JSON data files, and checks victory conditions after
every turn.
"""

from __future__ import annotations

import json
import random
import uuid
from pathlib import Path
from typing import Callable, Dict, List, Optional, Tuple

from sanguo_game.config import (
    BUILDING_PROJECTS,
    DATA_DIR,
    GENERAL_AP_PER_HALF_TURN,
    INSTABILITY_BASE_DRIFT,
    INSTABILITY_GOLD_LOW_OFFSET,
    INSTABILITY_GOLD_LOW_THRESHOLD,
    INSTABILITY_REBELLION_THRESHOLD,
    INSTABILITY_REPUTATION_HIGH_OFFSET,
    INSTABILITY_REPUTATION_HIGH_THRESHOLD,
    INSTABILITY_SPLIT_TROOP_RATIO,
    LORD_AP_PER_HALF_TURN,
    MAX_TURNS,
    REPUTATION_INACTION_PENALTY,
    REPUTATION_INACTION_THRESHOLD,
    REPUTATION_NATURAL_DECAY,
    REPUTATION_RANGE,
    VICTORY_DOMINATION_CITIES_RATIO,
    VICTORY_EMPEROR_MIN_REPUTATION,
    VICTORY_EMPEROR_REQUIRE_SEAL,
    VICTORY_EMPEROR_CITIES_RATIO,
    VICTORY_TRUCE_MIN_FACTIONS,
    VICTORY_TRUCE_TURNS,
    get_season,
)
from sanguo_game.engine.combat import (
    BattleType,
    apply_battle_result,
    resolve_battle,
    resolve_siege,
)
from sanguo_game.engine.economy import settle_economy
from sanguo_game.engine.game_state import (
    Army,
    ArmyStatus,
    Building,
    BuildingProject,
    City,
    DiplomacyRelation,
    FactionState,
    GameState,
    General,
    GeneralType,
    Season,
    TerrainType,
    Treasure,
    TroopComposition,
    TurnPhase,
)
from sanguo_game.map.map_data import GameMap
from sanguo_game.diplomacy.message_broker import MessageBroker
from sanguo_game.diplomacy.negotiation import Negotiation

# Type alias for the action callback injected by GameServer during
# action phases (phase 1 and phase 3).  Receives the ordered list of
# faction IDs that should act.
ActionCallback = Callable[[List[str]], None]


class GameEngine:
    """Main game engine orchestrating turns and phases."""

    def __init__(
        self,
        game_state: GameState,
        game_map: "GameMap",
        data_dir: Optional[Path] = None,
    ) -> None:
        self.state = game_state
        self.map = game_map
        self.data_dir = data_dir or DATA_DIR
        self.message_broker = MessageBroker()
        self.negotiation = Negotiation()
        self.turn_log: List[dict] = []
        self._events: Optional[List[dict]] = None  # cached events data
        self._situation_reports: Dict[str, dict] = {}  # populated each turn in phase 0

    # ------------------------------------------------------------------
    # Initialisation
    # ------------------------------------------------------------------

    def initialize_game(self, data_dir: Optional[Path] = None) -> None:
        """Set up initial game state from data files.

        - Load cities, factions, generals, armies from JSON
        - Set initial diplomacy relations (曹刘同盟, etc.)
        - Set initial action points
        - Set initial grain stocks in cities
        """
        dd = data_dir or self.data_dir

        factions_json = dd / "factions.json"
        cities_json = dd / "cities.json"
        generals_json = dd / "generals.json"
        events_json = dd / "events.json"
        treasures_json = dd / "treasures.json"

        # --- Load factions ---
        with open(factions_json, encoding="utf-8") as f:
            factions_raw = json.load(f)

        for entry in factions_raw:
            fid = entry["id"]
            faction = FactionState(
                id=fid,
                name=entry["name"],
                lord=entry["lord"],
                capital=entry["capital"],
                gold=entry["initial_gold"],
                reputation=float(entry["initial_reputation"]),
            )
            self.state.factions[fid] = faction

        # --- Load cities ---
        with open(cities_json, encoding="utf-8") as f:
            cities_raw = json.load(f)

        for entry in cities_raw:
            city = City(
                id=entry["id"],
                name=entry["name"],
                state=entry["state"],
                terrain=TerrainType(entry["terrain"]),
                defense=entry["defense"],
                prosperity=entry["prosperity"],
                owner=entry.get("initial_owner"),
            )
            self.state.cities[entry["id"]] = city

            # Distribute initial grain to each owned city
            if city.owner:
                faction = self.state.factions.get(city.owner)
                if faction:
                    # Give each city a base grain stock
                    city.grain_stock = entry.get("initial_garrison", 0) * 3

        # --- Load generals ---
        with open(generals_json, encoding="utf-8") as f:
            generals_raw = json.load(f)

        for entry in generals_raw:
            # Map "civil" type from JSON to "strategist" in model
            gtype = entry["type"]
            if gtype == "civil":
                gtype = "strategist"

            general = General(
                id=entry["id"],
                name=entry["name"],
                faction=entry["faction"],
                type=GeneralType(gtype),
                martial=entry["martial"],
                intellect=entry["intellect"],
                politics=entry["politics"],
                charisma=entry["charisma"],
                command=entry["command"],
                loyalty=entry["loyalty"],
                location=entry["initial_location"],
            )
            self.state.generals[entry["id"]] = general

        # --- Create garrison armies for each owned city ---
        # Reuse cities_raw from the first load instead of reading cities.json again
        for entry in cities_raw:
            owner = entry.get("initial_owner")
            garrison_size = entry.get("initial_garrison", 0)
            if not owner or garrison_size <= 0:
                continue

            city_id = entry["id"]
            # Find generals at this location for this faction
            city_generals = [
                g.id for g in self.state.generals.values()
                if g.faction == owner and g.location == city_id
            ]

            army_id = f"army_{owner}_{city_id}_garrison"
            army = Army(
                id=army_id,
                faction=owner,
                troops=TroopComposition(regular=garrison_size),
                generals=city_generals[:2],  # max 2 generals per army
                position=city_id,
                status=ArmyStatus.GARRISON,
            )
            self.state.armies[army_id] = army

            # Assign army to generals
            for gid in city_generals[:2]:
                gen = self.state.generals.get(gid)
                if gen:
                    gen.assigned_army = army_id

        # --- Load treasures ---
        if treasures_json.exists():
            with open(treasures_json, encoding="utf-8") as f:
                treasures_raw = json.load(f)

            for entry in treasures_raw:
                treasure = Treasure(
                    id=entry["id"],
                    name=entry["name"],
                    value=entry["value"],
                    owner=entry.get("owner"),
                    location=entry.get("location"),
                    favor_bonus=entry.get("favor", 0),
                    special=entry.get("special"),
                    rep_bonus=entry.get("rep_bonus_per_turn", 0.0),
                )
                self.state.treasures[entry["id"]] = treasure

        # --- Set initial diplomacy ---
        # Cao-Liu alliance
        self._set_alliance("cao_cao", "liu_bei", {"non_aggression": True, "military_aid": False})

        # Distribute initial gold grain from faction data to city stocks
        for entry in factions_raw:
            fid = entry["id"]
            faction = self.state.factions[fid]
            initial_grain = entry.get("initial_grain", 0)
            # Distribute grain across faction cities proportional to garrison
            faction_cities = self.state.get_faction_cities(fid)
            if faction_cities and initial_grain > 0:
                total_garrison = sum(
                    self.state.get_city_garrison(c.id).troops.total
                    if self.state.get_city_garrison(c.id) else 0
                    for c in faction_cities
                )
                if total_garrison > 0:
                    remaining = initial_grain
                    for i, city in enumerate(faction_cities):
                        garrison = self.state.get_city_garrison(city.id)
                        troops = garrison.troops.total if garrison else 0
                        if i == len(faction_cities) - 1:
                            city.grain_stock += remaining
                        else:
                            share = int(initial_grain * troops / total_garrison)
                            city.grain_stock += share
                            remaining -= share
                else:
                    per_city = initial_grain // max(len(faction_cities), 1)
                    for city in faction_cities:
                        city.grain_stock = per_city

        # --- Set season ---
        self.state.season = Season(get_season(self.state.turn))

        # --- Cache events data ---
        try:
            with open(events_json, encoding="utf-8") as f:
                self._events = json.load(f)
        except (FileNotFoundError, json.JSONDecodeError):
            self._events = []

    def _set_alliance(self, faction_a: str, faction_b: str, terms: dict) -> None:
        """Helper to set an alliance between two factions."""
        diplo = self.state.get_diplomacy(faction_a, faction_b)
        diplo.relation = DiplomacyRelation.ALLIED
        diplo.alliance_terms = {
            "non_aggression": terms.get("non_aggression", True),
            "military_aid": terms.get("military_aid", False),
            "resource_sharing": terms.get("resource_sharing", False),
            "duration": terms.get("duration", 20),
            "formed_turn": self.state.turn,
        }

    # ------------------------------------------------------------------
    # Turn execution
    # ------------------------------------------------------------------

    def run_turn(
        self,
        action_callback: Optional["ActionCallback"] = None,
    ) -> dict:
        """Execute one complete turn (phases 0-5).

        Parameters
        ----------
        action_callback : callable or None
            If provided, called during action phases (1 and 3) with
            ``(faction_order: List[str])`` so that external controllers
            (e.g. ``GameServer``) can inject AI / player actions while
            AP is still allocated.  If ``None``, phases run without
            external intervention (placeholder actions).

        Returns
        -------
        dict
            Turn summary with per-phase results and victory check.
        """
        summary: Dict = {
            "turn": self.state.turn,
            "phases": {},
            "victory": None,
        }

        # Phase 0: Turn start
        self.state.phase = TurnPhase.TURN_START
        summary["phases"]["phase_0"] = self.phase_0_turn_start()

        # Phase 1: First half actions
        self.state.phase = TurnPhase.FIRST_HALF_ACTION
        summary["phases"]["phase_1"] = self.phase_1_first_half_action(
            action_callback=action_callback,
        )

        # Phase 2: First half settlement
        self.state.phase = TurnPhase.FIRST_HALF_SETTLE
        summary["phases"]["phase_2"] = self.phase_2_first_half_settle()

        # Phase 3: Second half actions
        self.state.phase = TurnPhase.SECOND_HALF_ACTION
        summary["phases"]["phase_3"] = self.phase_3_second_half_action(
            action_callback=action_callback,
        )

        # Phase 4: Second half settlement
        self.state.phase = TurnPhase.SECOND_HALF_SETTLE
        summary["phases"]["phase_4"] = self.phase_4_second_half_settle()

        # Phase 5: Turn end
        self.state.phase = TurnPhase.TURN_END
        summary["phases"]["phase_5"] = self.phase_5_turn_end()

        # Check victory
        victory = self.check_victory()
        summary["victory"] = victory

        return summary

    # ------------------------------------------------------------------
    # Phase 0: Turn start (auto-settlement)
    # ------------------------------------------------------------------

    def phase_0_turn_start(self) -> dict:
        """Auto-settlement phase.

        1. Calculate season from turn number
        2. Settle economy (income + expenses + shortage penalties)
        3. Advance building projects
        4. Process ambush expirations
        5. Apply reputation decay
        6. Handle internal instability (ma_teng)
        7. Deliver pending diplomatic messages
        8. Expire old negotiations
        9. Generate situation reports for each faction
        10. Random event check
        """
        result: Dict = {}

        # 1. Season
        season_name = get_season(self.state.turn)
        self.state.season = Season(season_name)
        result["season"] = season_name

        # 2. Settle economy
        result["economy"] = settle_economy(self.state)

        # 3. Advance building projects
        result["buildings"] = self.advance_buildings()

        # 4. Process ambush expirations
        result["ambush_expirations"] = self._process_ambush_expirations()

        # 5. Reputation decay
        result["reputation_decay"] = self._apply_reputation_decay()

        # 6. Internal instability
        result["instability"] = self.process_instability()

        # 7. Deliver pending diplomatic messages
        delivered = self.message_broker.deliver_pending(self.state.turn)
        result["messages_delivered"] = len(delivered)

        # 8. Expire old negotiations
        expired = self.negotiation.expire_old(self.state.turn)
        result["negotiations_expired"] = len(expired)

        # 9. Situation reports -- stored on self so agents can access them
        self._situation_reports = {}
        for fid in self.state.factions:
            self._situation_reports[fid] = self.generate_situation_report(fid)
        result["situation_reports"] = self._situation_reports

        # 10. Random events
        result["random_events"] = self.check_random_events()

        return result

    # ------------------------------------------------------------------
    # Phase 1: First half action
    # ------------------------------------------------------------------

    def phase_1_first_half_action(
        self,
        action_callback: Optional["ActionCallback"] = None,
    ) -> dict:
        """First half action phase.

        - Sort factions by reputation (high first)
        - Allocate AP: lord 2 + each general 1
        - Call *action_callback* (if provided) with faction order so
          that AI agents / human players can act while AP is allocated
        """
        result: Dict = {}
        order = self.get_action_order()
        result["order"] = order

        for fid in order:
            faction = self.state.get_faction(fid)
            if faction is None or not faction.is_alive:
                continue
            self._allocate_action_points(fid)

        result["action_points_allocated"] = {
            fid: dict(self.state.factions[fid].action_points)
            for fid in order
            if fid in self.state.factions and self.state.factions[fid].is_alive
        }

        # Invoke external action callback (AI agents / human players)
        if action_callback is not None:
            action_callback(order)
        else:
            result["actions"] = []

        return result

    # ------------------------------------------------------------------
    # Phase 2: First half settlement
    # ------------------------------------------------------------------

    def phase_2_first_half_settle(self) -> dict:
        """First half settlement.

        1. Process march orders
        2. Check for encounter battles
        3. Resolve encounter battles
        """
        result: Dict = {}

        marches = self.process_marches()
        result["marches"] = marches

        encounters = self.check_encounters()
        result["encounters"] = encounters

        # Resolve encounter battles
        battles = self._resolve_encounter_battles(encounters)
        result["battles"] = battles

        # Check faction elimination
        eliminations = self.check_faction_elimination()
        result["eliminations"] = eliminations

        return result

    # ------------------------------------------------------------------
    # Phase 3: Second half action
    # ------------------------------------------------------------------

    def phase_3_second_half_action(
        self,
        action_callback: Optional["ActionCallback"] = None,
    ) -> dict:
        """Same as phase 1 but with remaining AP."""
        return self.phase_1_first_half_action(
            action_callback=action_callback,
        )

    # ------------------------------------------------------------------
    # Phase 4: Second half settlement
    # ------------------------------------------------------------------

    def phase_4_second_half_settle(self) -> dict:
        """Second half settlement.

        1. Process remaining march orders
        2. Execute siege battles
        3. Apply battle results
        4. Check faction elimination
        """
        result: Dict = {}

        marches = self.process_marches()
        result["marches"] = marches

        encounters = self.check_encounters()
        result["encounters"] = encounters

        battles = self._resolve_encounter_battles(encounters)
        result["encounter_battles"] = battles

        # Siege battles
        sieges = self._resolve_siege_battles()
        result["siege_battles"] = sieges

        # Check faction elimination
        eliminations = self.check_faction_elimination()
        result["eliminations"] = eliminations

        return result

    # ------------------------------------------------------------------
    # Phase 5: Turn end
    # ------------------------------------------------------------------

    def phase_5_turn_end(self) -> dict:
        """Turn end cleanup.

        1. Reset action points to 0
        2. Increment turn number
        3. Generate turn log
        4. Check victory conditions
        """
        result: Dict = {}

        # 1. Reset action points
        for faction in self.state.factions.values():
            faction.action_points = {}

        # 2. Increment turn
        self.state.turn += 1

        # 3. Generate turn log
        turn_entry = {
            "turn": self.state.turn - 1,
            "battles": [
                br.model_dump() for br in self.state.battle_log
                if br.turn == self.state.turn - 1
            ],
            "events": list(self.state.event_log),
        }
        self.turn_log.append(turn_entry)
        result["turn_log_entry"] = turn_entry

        # Clear per-turn event log
        self.state.event_log = []

        return result

    # ------------------------------------------------------------------
    # Victory checks
    # ------------------------------------------------------------------

    def check_victory(self) -> Optional[dict]:
        """Check all victory conditions.

        Returns winner info or None.

        1. Domination: control ALL cities
        2. Emperor: >60% cities + jade seal + reputation >= 90
        3. Three-way truce: 3+ factions, no aggression 10 turns
        4. Turn limit (100): score ranking
        """
        total_cities = len(self.state.cities)
        if total_cities == 0:
            return None

        alive_factions = [
            f for f in self.state.factions.values() if f.is_alive
        ]

        if len(alive_factions) == 0:
            return None

        # 1. Domination: one faction controls ALL cities
        for faction in alive_factions:
            owned = len(self.state.get_faction_cities(faction.id))
            if owned >= total_cities * VICTORY_DOMINATION_CITIES_RATIO:
                return {
                    "type": "domination",
                    "winner": faction.id,
                    "name": faction.name,
                    "cities": owned,
                }

        # 2. Emperor victory: >60% cities + jade seal + rep >= 90
        for faction in alive_factions:
            owned = len(self.state.get_faction_cities(faction.id))
            has_seal = self._faction_has_jade_seal(faction.id)
            if (
                owned >= total_cities * VICTORY_EMPEROR_CITIES_RATIO
                and (not VICTORY_EMPEROR_REQUIRE_SEAL or has_seal)
                and faction.reputation >= VICTORY_EMPEROR_MIN_REPUTATION
            ):
                return {
                    "type": "emperor",
                    "winner": faction.id,
                    "name": faction.name,
                    "cities": owned,
                    "reputation": faction.reputation,
                    "has_jade_seal": has_seal,
                }

        # 3. Three-way truce
        if len(alive_factions) >= VICTORY_TRUCE_MIN_FACTIONS:
            truce = self._check_three_way_truce(alive_factions)
            if truce is not None:
                return truce

        # 4. Turn limit
        if self.state.turn > MAX_TURNS:
            scores = {
                f.id: self.get_faction_score(f.id)
                for f in alive_factions
            }
            winner_id = max(scores, key=lambda k: scores[k]) if scores else None
            if winner_id:
                return {
                    "type": "turn_limit",
                    "winner": winner_id,
                    "name": self.state.factions[winner_id].name,
                    "score": scores[winner_id],
                    "all_scores": scores,
                }

        return None

    def _faction_has_jade_seal(self, faction_id: str) -> bool:
        """Check if a faction owns the jade seal treasure."""
        for treasure in self.state.treasures.values():
            if treasure.id == "jade_seal" and treasure.owner == faction_id:
                return True
        return False

    def _check_three_way_truce(self, alive_factions: list) -> Optional[dict]:
        """Check if all alive factions have been at peace for VICTORY_TRUCE_TURNS.

        Requires that no pair is at war AND that at least
        VICTORY_TRUCE_TURNS have passed without any war having occurred
        (or since the last war ended).
        """
        for i, fa in enumerate(alive_factions):
            for fb in alive_factions[i + 1:]:
                diplo = self.state.get_diplomacy(fa.id, fb.id)
                if diplo.relation == DiplomacyRelation.AT_WAR:
                    return None
                # If never been at war, require the game to have run
                # for at least VICTORY_TRUCE_TURNS.
                if diplo.war_turn is None:
                    if self.state.turn < VICTORY_TRUCE_TURNS:
                        return None
                else:
                    turns_since_war = self.state.turn - diplo.war_turn
                    if turns_since_war < VICTORY_TRUCE_TURNS:
                        return None
        # All at peace for long enough
        return {
            "type": "three_way_truce",
            "factions": [f.id for f in alive_factions],
            "names": [f.name for f in alive_factions],
        }

    def get_faction_score(self, faction_id: str) -> float:
        """Calculate faction score for turn-limit ranking.

        score = cities * 1000 + total_troops + gold / 10 + reputation * 10
        """
        faction = self.state.get_faction(faction_id)
        if faction is None:
            return 0.0

        cities = len(self.state.get_faction_cities(faction_id))
        troops = sum(a.troops.total for a in self.state.get_faction_armies(faction_id))
        gold = faction.gold
        reputation = faction.reputation

        return float(cities * 1000 + troops + gold // 10 + int(reputation * 10))

    # ------------------------------------------------------------------
    # March processing
    # ------------------------------------------------------------------

    def process_marches(self) -> List[dict]:
        """Process all armies in MARCHING status.

        Advance march_progress by 1/march_time per phase.
        If progress >= 1.0: arrive at destination, set status to FIELD.
        """
        events: List[dict] = []

        for army in list(self.state.armies.values()):
            if army.status != ArmyStatus.MARCHING or army.destination is None:
                continue

            # Calculate march time from map
            try:
                march_time = self.map.get_march_time(army.position, army.destination)
            except (KeyError, ValueError):
                # Direct road not found -- use default of 2 phases
                march_time = 2.0

            if march_time <= 0:
                march_time = 1.0

            army.march_progress += 1.0 / march_time

            if army.march_progress >= 1.0:
                # Arrive at destination
                old_pos = army.position
                army.position = army.destination
                army.destination = None
                army.march_progress = 0.0
                army.status = ArmyStatus.FIELD

                events.append({
                    "army_id": army.id,
                    "faction": army.faction,
                    "from": old_pos,
                    "to": army.position,
                    "arrived": True,
                })

        return events

    def check_encounters(self) -> List[dict]:
        """Check for encounter battles at each city.

        If enemy armies at same location, trigger encounter.
        Returns list of encounter events.
        """
        encounters: List[dict] = []

        # Group armies by position
        position_armies: Dict[str, List[Army]] = {}
        for army in self.state.armies.values():
            if army.status in (ArmyStatus.FIELD, ArmyStatus.GARRISON):
                pos = army.position
                position_armies.setdefault(pos, []).append(army)

        for city_id, armies in position_armies.items():
            # Group by faction
            faction_groups: Dict[str, List[Army]] = {}
            for army in armies:
                faction_groups.setdefault(army.faction, []).append(army)

            factions_present = list(faction_groups.keys())
            if len(factions_present) < 2:
                continue

            # Check which pairs are at war
            for i in range(len(factions_present)):
                for j in range(i + 1, len(factions_present)):
                    fa = factions_present[i]
                    fb = factions_present[j]
                    if self.state.are_at_war(fa, fb):
                        encounters.append({
                            "city": city_id,
                            "faction_a": fa,
                            "faction_b": fb,
                            "armies_a": [a.id for a in faction_groups[fa]],
                            "armies_b": [a.id for a in faction_groups[fb]],
                        })

        return encounters

    # ------------------------------------------------------------------
    # Building project processing
    # ------------------------------------------------------------------

    def advance_buildings(self) -> List[dict]:
        """Advance all active building projects.

        Reduce turns_remaining by 1. If 0, apply level-up and remove project.
        """
        completed: List[dict] = []

        for city in self.state.cities.values():
            remaining_projects: List[BuildingProject] = []
            for project in city.active_projects:
                project.turns_remaining -= 1
                if project.turns_remaining <= 0:
                    # Complete: apply level-up
                    bt = project.building_type.value
                    building = city.buildings.get(bt)
                    if building is None:
                        building = Building(
                            building_type=project.building_type,
                            level=1,
                        )
                        city.buildings[bt] = building

                    building.level = min(
                        building.level + 1,
                        BUILDING_PROJECTS.get(bt, {}).get("max_level", 5),
                    )

                    completed.append({
                        "city": city.id,
                        "building_type": bt,
                        "new_level": building.level,
                    })
                else:
                    remaining_projects.append(project)

            city.active_projects = remaining_projects

        return completed

    # ------------------------------------------------------------------
    # Internal instability
    # ------------------------------------------------------------------

    def process_instability(self) -> Optional[dict]:
        """Process ma_teng vs han_sui instability.

        Update erxin value based on conditions.
        If erxin >= 80: D100 check for rebellion.
        If rebellion: split faction, create new faction for han_sui.
        Returns event dict if something happened.
        """
        faction = self.state.get_faction("ma_teng")
        if faction is None or not faction.is_alive:
            return None

        # Calculate erxin drift
        drift = INSTABILITY_BASE_DRIFT

        # High reputation offsets
        if faction.reputation >= INSTABILITY_REPUTATION_HIGH_THRESHOLD:
            drift += INSTABILITY_REPUTATION_HIGH_OFFSET

        # Low gold offsets
        if faction.gold < INSTABILITY_GOLD_LOW_THRESHOLD:
            drift += INSTABILITY_GOLD_LOW_OFFSET

        faction.han_sui_erxin = max(
            0.0, min(100.0, faction.han_sui_erxin + drift)
        )

        # Check rebellion
        if faction.han_sui_erxin >= INSTABILITY_REBELLION_THRESHOLD:
            roll = random.randint(1, 100)
            if roll <= int(faction.han_sui_erxin):
                return self._trigger_rebellion(faction)

        return {"type": "instability_drift", "erxin": faction.han_sui_erxin}

    def _trigger_rebellion(self, faction: FactionState) -> dict:
        """Handle the ma_teng rebellion event."""
        # Find han_sui general
        han_sui_gen = None
        for gen in self.state.generals.values():
            if gen.faction == "ma_teng" and "hansui" in gen.id:
                han_sui_gen = gen
                break

        if han_sui_gen is None:
            return {"type": "rebellion_prevented", "reason": "han_sui_not_found"}

        # Create han_sui faction
        han_faction = FactionState(
            id="han_sui_rebel",
            name="韩遂叛军",
            lord="韩遂",
            reputation=30.0,
        )
        self.state.factions["han_sui_rebel"] = han_faction

        # Transfer generals
        han_sui_gen.faction = "han_sui_rebel"

        # Split troops from ma_teng armies
        for army in list(self.state.get_faction_armies("ma_teng")):
            split_troops = int(army.troops.total * INSTABILITY_SPLIT_TROOP_RATIO)
            if split_troops > 0:
                rebel_army = Army(
                    id=f"army_rebel_{uuid.uuid4().hex[:6]}",
                    faction="han_sui_rebel",
                    troops=TroopComposition(regular=split_troops),
                    position=army.position,
                    status=army.status,
                )
                self.state.armies[rebel_army.id] = rebel_army

                # Remove troops from original army
                army.troops.remove_troops(split_troops)

        # Set war
        diplo = self.state.get_diplomacy("ma_teng", "han_sui_rebel")
        diplo.relation = DiplomacyRelation.AT_WAR
        diplo.war_turn = self.state.turn

        # Capture erxin_before BEFORE resetting
        erxin_before = faction.han_sui_erxin
        faction.han_sui_erxin = 0.0

        return {
            "type": "rebellion",
            "new_faction": "han_sui_rebel",
            "erxin_before": erxin_before,
        }

    # ------------------------------------------------------------------
    # Random events
    # ------------------------------------------------------------------

    def check_random_events(self) -> List[dict]:
        """Roll for random events (10% chance per turn).

        Select from events.json, apply effects to a random faction.
        """
        events: List[dict] = []

        # 10% chance of a random event occurring
        if random.random() > 0.10:
            return events

        events_raw = self._events
        if not events_raw:
            return events

        # Filter events by current season
        season_name = get_season(self.state.turn)
        eligible = [
            e for e in events_raw
            if season_name in e.get("trigger_condition", {}).get("season", [])
        ]

        if not eligible:
            return events

        event = random.choice(eligible)
        trigger = event.get("trigger_condition", {})

        # Pick a random alive faction that meets conditions
        alive = [f for f in self.state.factions.values() if f.is_alive]

        # Filter by reputation constraints
        min_rep = trigger.get("min_reputation", 0)
        max_rep = trigger.get("max_reputation", 101)
        candidates = [
            f for f in alive
            if min_rep <= f.reputation <= max_rep
        ]

        if not candidates:
            return events

        target = random.choice(candidates)
        effects = event.get("effects", {})

        # Apply effects
        faction = self.state.get_faction(target.id)
        if faction is None:
            return events

        if "gold" in effects:
            faction.gold = max(0, faction.gold + effects["gold"])

        if "reputation" in effects:
            faction.reputation = max(
                REPUTATION_RANGE[0],
                min(REPUTATION_RANGE[1], faction.reputation + effects["reputation"]),
            )

        if "loyalty_all" in effects:
            for gen in self.state.get_faction_generals(target.id):
                gen.loyalty = max(0, min(100, gen.loyalty + effects["loyalty_all"]))

        # Grain effect: distribute to cities
        if "grain" in effects:
            grain_change = effects["grain"]
            faction_cities = self.state.get_faction_cities(target.id)
            if faction_cities:
                per_city = grain_change // len(faction_cities)
                for city in faction_cities:
                    city.grain_stock = max(0, city.grain_stock + per_city)

        # Garrison loss
        if "garrison_loss_rate" in effects and effects["garrison_loss_rate"] > 0:
            loss_rate = effects["garrison_loss_rate"]
            for army in self.state.get_faction_armies(target.id):
                losses = int(army.troops.total * loss_rate)
                army.troops.remove_troops(losses)

        events.append({
            "event_id": event["id"],
            "event_name": event["name"],
            "target_faction": target.id,
            "effects": effects,
        })

        return events

    # ------------------------------------------------------------------
    # Faction elimination
    # ------------------------------------------------------------------

    def check_faction_elimination(self) -> List[dict]:
        """Check if any faction lost all cities.

        Mark as dead, handle remaining armies (disband).
        Returns list of elimination events.
        """
        eliminations: List[dict] = []

        for faction in list(self.state.factions.values()):
            if not faction.is_alive:
                continue

            cities = self.state.get_faction_cities(faction.id)
            if len(cities) == 0:
                faction.is_alive = False

                # Disband remaining armies
                disbanded_armies = []
                for army in list(self.state.get_faction_armies(faction.id)):
                    disbanded_armies.append(army.id)
                    self.state.armies.pop(army.id, None)

                # Remove generals (captured or dispersed)
                for gen in self.state.get_faction_generals(faction.id):
                    gen.is_captured = True

                eliminations.append({
                    "faction": faction.id,
                    "name": faction.name,
                    "armies_disbanded": disbanded_armies,
                })

        return eliminations

    # ------------------------------------------------------------------
    # Situation report
    # ------------------------------------------------------------------

    def generate_situation_report(self, faction_id: str) -> dict:
        """Generate situation report for a faction.

        Includes: owned cities, armies, generals, resources, diplomacy,
        nearby threats, recent events, remaining AP.
        """
        faction = self.state.get_faction(faction_id)
        if faction is None:
            return {"error": f"Faction '{faction_id}' not found"}

        cities = self.state.get_faction_cities(faction_id)
        armies = self.state.get_faction_armies(faction_id)
        generals = self.state.get_faction_generals(faction_id)

        # Diplomacy summary
        diplomacy_summary: Dict[str, str] = {}
        for other_id in self.state.factions:
            if other_id == faction_id:
                continue
            diplo = self.state.get_diplomacy(faction_id, other_id)
            diplomacy_summary[other_id] = diplo.relation.value

        # Recent battles involving this faction
        recent_battles = [
            br.model_dump()
            for br in self.state.battle_log[-5:]
            if br.attacker_faction == faction_id or br.defender_faction == faction_id
        ]

        # Nearby threats: enemy armies near owned cities
        threats: List[dict] = []
        owned_city_ids = {c.id for c in cities}
        for army in self.state.armies.values():
            if army.faction != faction_id and army.position in owned_city_ids:
                # Check if at war
                if self.state.are_at_war(faction_id, army.faction):
                    threats.append({
                        "army_id": army.id,
                        "faction": army.faction,
                        "position": army.position,
                        "troops": army.troops.total,
                    })

        report = {
            "faction": faction_id,
            "turn": self.state.turn,
            "season": self.state.season.value,
            "gold": faction.gold,
            "reputation": faction.reputation,
            "action_points": dict(faction.action_points),
            "cities": [
                {"id": c.id, "name": c.name, "grain_stock": c.grain_stock}
                for c in cities
            ],
            "armies": [
                {
                    "id": a.id,
                    "position": a.position,
                    "status": a.status.value,
                    "troops": a.troops.total,
                    "morale": a.morale,
                }
                for a in armies
            ],
            "generals": [
                {"id": g.id, "name": g.name, "location": g.location, "loyalty": g.loyalty}
                for g in generals
            ],
            "diplomacy": diplomacy_summary,
            "threats": threats,
            "recent_battles": recent_battles,
            "is_alive": faction.is_alive,
        }

        return report

    # ------------------------------------------------------------------
    # Action order
    # ------------------------------------------------------------------

    def get_action_order(self) -> List[str]:
        """Get faction order by reputation (descending).

        Tiebreak: city count -> total troops -> random.
        """
        alive = [
            f for f in self.state.factions.values() if f.is_alive
        ]

        def sort_key(f: FactionState) -> Tuple:
            troops = sum(
                a.troops.total
                for a in self.state.get_faction_armies(f.id)
            )
            cities = len(self.state.get_faction_cities(f.id))
            # Use a stable random tiebreaker by hashing faction id + turn
            tiebreaker = hash(f.id) % 1000
            return (-f.reputation, -cities, -troops, tiebreaker)

        alive.sort(key=sort_key)
        return [f.id for f in alive]

    def get_situation_report(self, faction_id: str) -> Optional[dict]:
        """Return the situation report generated in phase 0 for a faction."""
        return self._situation_reports.get(faction_id)

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _allocate_action_points(self, faction_id: str) -> None:
        """Allocate AP for a faction: lord gets LORD_AP, each general gets GENERAL_AP."""
        faction = self.state.get_faction(faction_id)
        if faction is None:
            return

        ap: Dict[str, int] = {}
        ap["lord"] = LORD_AP_PER_HALF_TURN

        generals = self.state.get_faction_generals(faction_id)
        for gen in generals:
            ap[gen.id] = GENERAL_AP_PER_HALF_TURN

        faction.action_points = ap

    def _process_ambush_expirations(self) -> List[dict]:
        """Process ambush expirations. Reduce turns_left; expire if 0."""
        expired: List[dict] = []

        for army in list(self.state.armies.values()):
            if army.status != ArmyStatus.AMBUSHING:
                continue

            army.ambush_turns_left -= 1
            if army.ambush_turns_left <= 0:
                # Ambush expired without triggering
                army.status = ArmyStatus.FIELD
                army.ambush_target = None
                army.ambush_turns_left = 0
                expired.append({
                    "army_id": army.id,
                    "faction": army.faction,
                    "position": army.position,
                })

        return expired

    def _apply_reputation_decay(self) -> List[dict]:
        """Apply reputation decay (-0.2/turn, extra -1 if inactive)."""
        decay_events: List[dict] = []

        for faction in self.state.factions.values():
            if not faction.is_alive:
                continue

            old_rep = faction.reputation

            # Natural decay
            faction.reputation = max(
                REPUTATION_RANGE[0],
                faction.reputation - REPUTATION_NATURAL_DECAY,
            )

            # Inactivity penalty
            faction.inactive_turns += 1
            if faction.inactive_turns >= REPUTATION_INACTION_THRESHOLD:
                faction.reputation = max(
                    REPUTATION_RANGE[0],
                    faction.reputation - REPUTATION_INACTION_PENALTY,
                )

            actual_decay = old_rep - faction.reputation
            if actual_decay > 0:
                decay_events.append({
                    "faction": faction.id,
                    "old_reputation": old_rep,
                    "new_reputation": faction.reputation,
                    "decay": actual_decay,
                })

        return decay_events

    def _resolve_encounter_battles(self, encounters: List[dict]) -> List[dict]:
        """Resolve encounter battles from the encounters list."""
        battle_results: List[dict] = []

        for encounter in encounters:
            city_id = encounter["city"]
            city = self.state.get_city(city_id)
            terrain = city.terrain if city else TerrainType.PLAIN

            # Get first army from each side
            armies_a = [
                self.state.armies[aid]
                for aid in encounter["armies_a"]
                if aid in self.state.armies
            ]
            armies_b = [
                self.state.armies[aid]
                for aid in encounter["armies_b"]
                if aid in self.state.armies
            ]

            if not armies_a or not armies_b:
                continue

            attacker = armies_a[0]
            defender = armies_b[0]

            result = resolve_battle(
                attacker_army=attacker,
                defender_army=defender,
                battle_type=BattleType.ENCOUNTER,
                game_state=self.state,
                terrain=terrain,
            )

            apply_battle_result(
                result=result,
                attacker_army=attacker,
                defender_army=defender,
                game_state=self.state,
                target_city_id=city_id,
                battle_type=BattleType.ENCOUNTER,
            )

            battle_results.append({
                "city": city_id,
                "attacker": attacker.faction,
                "defender": defender.faction,
                "outcome": result.outcome.value,
                "attacker_casualties": result.attacker_casualties,
                "defender_casualties": result.defender_casualties,
                "city_captured": result.city_captured,
            })

        return battle_results

    def _resolve_siege_battles(self) -> List[dict]:
        """Resolve any siege battles (armies in SIEGING status)."""
        siege_results: List[dict] = []

        for army in list(self.state.armies.values()):
            if army.status != ArmyStatus.SIEGING:
                continue

            # Target city is the army's position
            target_city = army.position
            city = self.state.get_city(target_city)
            if city is None or city.owner == army.faction:
                # No longer a valid siege target
                army.status = ArmyStatus.FIELD
                continue

            result = resolve_siege(
                attacker_army=army,
                target_city=target_city,
                tactics="assault",
                game_state=self.state,
            )

            # Find the defender army
            defender = self.state.get_city_garrison(target_city)
            if defender is None:
                # Look for any army belonging to city owner
                if city.owner:
                    field_armies = self.state.get_field_armies_at(
                        target_city, city.owner
                    )
                    if field_armies:
                        defender = field_armies[0]

            if defender is not None:
                apply_battle_result(
                    result=result,
                    attacker_army=army,
                    defender_army=defender,
                    game_state=self.state,
                    target_city_id=target_city,
                    battle_type=BattleType.SIEGE,
                )
            else:
                # Auto-capture: just transfer city
                if result.city_captured:
                    city.owner = army.faction
                    army.status = ArmyStatus.GARRISON

            siege_results.append({
                "city": target_city,
                "attacker": army.faction,
                "outcome": result.outcome.value,
                "city_captured": result.city_captured,
            })

        return siege_results


# ---------------------------------------------------------------------------
# Factory function
# ---------------------------------------------------------------------------


def create_game_engine(data_dir: Optional[Path] = None) -> GameEngine:
    """Create a GameEngine with initial state from data files.

    Loads cities.json, factions.json, generals.json, roads.json.
    Creates initial armies for each faction's garrison.
    Sets up initial diplomacy relations.
    """
    if data_dir is None:
        data_dir = DATA_DIR

    cities_path = data_dir / "cities.json"
    roads_path = data_dir / "roads.json"

    game_map = GameMap(cities_path=cities_path, roads_path=roads_path)
    game_state = GameState()

    engine = GameEngine(game_state=game_state, game_map=game_map, data_dir=data_dir)
    engine.initialize_game(data_dir)

    return engine
