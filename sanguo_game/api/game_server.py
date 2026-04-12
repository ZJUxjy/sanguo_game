"""
sanguo_game.api.game_server -- Main entry point orchestrating the game loop.

``GameServer`` creates a ``GameEngine``, spawns agents for AI factions,
provides ``PlayerAPI`` instances for human factions, and drives the
turn loop until a winner is determined.

Usage::

    python -m sanguo_game.api.game_server --mode ai_sim --max-turns 50
"""

from __future__ import annotations

import argparse
import json
import logging
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import TYPE_CHECKING, Dict, List, Optional

from sanguo_game.api.player_api import PlayerAPI
from sanguo_game.api.spectator_api import SpectatorAPI
from sanguo_game.config import MAX_TURNS
from sanguo_game.engine.game_engine import GameEngine, create_game_engine

if TYPE_CHECKING:
    from sanguo_game.agent.faction_agent import FactionAgent

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# CLI argument parsing
# ---------------------------------------------------------------------------


def parse_args() -> argparse.Namespace:
    """Parse command line arguments.

    Returns
    -------
    argparse.Namespace
        Parsed arguments with keys: mode, factions, max_turns,
        llm_provider, llm_model, output, save, load, speed.
    """
    parser = argparse.ArgumentParser(
        description="Sanguo Agent Game - Three Kingdoms AI Strategy Game",
    )
    parser.add_argument(
        "--mode",
        choices=["ai_sim", "pvp", "pve", "web"],
        default="ai_sim",
        help='Game mode: "ai_sim" (all AI), "pvp" (player vs player), '
             '"pve" (player vs AI), "web" (browser spectator UI). Default: ai_sim',
    )
    parser.add_argument(
        "--factions",
        nargs="*",
        default=None,
        help="List of faction IDs for human control (pvp/pve mode).",
    )
    parser.add_argument(
        "--max-turns",
        type=int,
        default=MAX_TURNS,
        help=f"Maximum turns (default: {MAX_TURNS}).",
    )
    parser.add_argument(
        "--llm-provider",
        choices=["openai", "anthropic"],
        default=None,
        help="LLM provider for AI agents.",
    )
    parser.add_argument(
        "--llm-model",
        default=None,
        help="LLM model name for AI agents.",
    )
    parser.add_argument(
        "--llm-config",
        default=None,
        help="Path to per-faction LLM config JSON (overrides --llm-provider/model per faction).",
    )
    parser.add_argument(
        "--output",
        choices=["jsonl", "text"],
        default="text",
        help='Output format: "jsonl" or "text". Default: text',
    )
    parser.add_argument(
        "--save",
        default=None,
        help="Save game state to file after each turn.",
    )
    parser.add_argument(
        "--load",
        default=None,
        help="Load game state from file to resume.",
    )
    parser.add_argument(
        "--speed",
        type=float,
        default=2.0,
        help="Seconds between turns in AI sim mode (default: 2).",
    )
    parser.add_argument(
        "--no-parallel",
        dest="parallel",
        action="store_false",
        default=True,
        help="Disable parallel LLM calls (run factions sequentially).",
    )
    parser.add_argument(
        "--max-concurrent",
        type=int,
        default=8,
        help="Max concurrent LLM calls in parallel mode (default: 8).",
    )
    parser.add_argument(
        "--log-file",
        default=None,
        help="Write turn summary, battles, and agent actions to this file.",
    )
    parser.add_argument(
        "--host",
        default="0.0.0.0",
        help="Host for web mode (default: 0.0.0.0).",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=8000,
        help="Port for web mode (default: 8000).",
    )
    return parser.parse_args()


# ---------------------------------------------------------------------------
# GameServer
# ---------------------------------------------------------------------------


class GameServer:
    """Main game server orchestrating the game loop.

    Parameters
    ----------
    mode:
        Game mode: ``"ai_sim"``, ``"pvp"``, or ``"pve"``.
    human_factions:
        List of faction IDs controlled by human players.
    llm_provider:
        LLM provider name (e.g. ``"openai"``).
    llm_model:
        Specific LLM model name.
    max_turns:
        Maximum number of turns before declaring a winner by score.
    output_format:
        ``"text"`` or ``"jsonl"``.
    speed:
        Seconds to pause between turns in AI sim mode.
    save_path:
        If set, save game state to this file each turn.
    load_path:
        If set, load initial game state from this file.
    """

    def __init__(
        self,
        mode: str = "ai_sim",
        human_factions: Optional[List[str]] = None,
        llm_provider: Optional[str] = None,
        llm_model: Optional[str] = None,
        llm_config_path: Optional[str] = None,
        max_turns: int = MAX_TURNS,
        output_format: str = "text",
        speed: float = 2.0,
        save_path: Optional[str] = None,
        load_path: Optional[str] = None,
        parallel: bool = True,
        max_concurrent: int = 8,
        log_path: Optional[str] = None,
    ) -> None:
        self.mode = mode
        self.human_factions = set(human_factions or [])
        self.llm_provider = llm_provider
        self.llm_model = llm_model
        self.llm_config_path = llm_config_path
        self.max_turns = max_turns
        self.output_format = output_format
        self.speed = speed
        self.save_path = save_path
        self.load_path = load_path
        self.parallel = parallel
        self.max_concurrent = max_concurrent
        self.log_path = log_path

        # Will be initialized later
        self.engine: Optional[GameEngine] = None
        self.agents: Dict[str, "FactionAgent"] = {}
        self.players: Dict[str, PlayerAPI] = {}
        self.spectator: Optional[SpectatorAPI] = None
        self._state_lock = threading.Lock()
        self._llm_config: Optional[dict] = None
        self._log_file = None  # opened in run()

    # ------------------------------------------------------------------
    # Log file helpers
    # ------------------------------------------------------------------

    def _open_log(self) -> None:
        """Open the log file for writing."""
        if self.log_path:
            path = Path(self.log_path)
            path.parent.mkdir(parents=True, exist_ok=True)
            self._log_file = open(path, "w", encoding="utf-8")
            logger.info("Game log will be written to %s", self.log_path)

    def _close_log(self) -> None:
        """Close the log file."""
        if self._log_file is not None:
            self._log_file.close()
            self._log_file = None

    def _log(self, msg: str) -> None:
        """Write a line to the game log file."""
        if self._log_file is not None:
            self._log_file.write(msg + "\n")
            self._log_file.flush()

    # ------------------------------------------------------------------
    # Initialization
    # ------------------------------------------------------------------

    def initialize(self) -> None:
        """Initialize game: create engine, agents, register tools.

        - If ``load_path`` is set, load saved state; otherwise create fresh.
        - Create ``FactionAgent`` for AI factions.
        - Create ``PlayerAPI`` for human factions.
        - Create ``SpectatorAPI``.
        """
        if self.load_path:
            self.engine = self.load_game(self.load_path)
        else:
            self.engine = create_game_engine()

        self.spectator = SpectatorAPI(self.engine)

        # Create agents / player APIs for each faction
        for fid in self.engine.state.factions:
            if fid in self.human_factions:
                player = PlayerAPI(fid, self.engine)
                player.register_all_tools()
                self.players[fid] = player
            else:
                self._create_agent(fid)

        logger.info(
            "GameServer initialized: mode=%s, factions=%d, "
            "human=%d, ai=%d",
            self.mode,
            len(self.engine.state.factions),
            len(self.players),
            len(self.agents),
        )

    def _create_agent(self, faction_id: str) -> None:
        """Create a FactionAgent for the given faction.

        Uses per-faction LLM config if available, otherwise falls back
        to the global CLI --llm-provider/--llm-model settings.
        """
        from sanguo_game.agent.faction_agent import FactionAgent
        from sanguo_game.agent.llm_client import LLMClient

        cfg = self._resolve_llm(faction_id)

        client = LLMClient(
            provider=cfg.get("provider"),
            model=cfg.get("model"),
            base_url=cfg.get("base_url"),
            api_key=cfg.get("api_key"),
        )
        lock = self._state_lock if self.parallel else None
        agent = FactionAgent(faction_id=faction_id, llm_client=client, state_lock=lock)
        agent.register_all_tools()
        # Inject tool dependencies
        agent._tool_kwargs["message_broker"] = self.engine.message_broker
        self.agents[faction_id] = agent

    def _resolve_llm(self, faction_id: str) -> dict:
        """Resolve LLM config dict for a faction.

        Priority: per-faction config > config default > CLI overrides > code default.
        """
        # Lazy-load config on first call
        if self._llm_config is None:
            self._llm_config = self._load_llm_config()

        # Per-faction override
        faction_cfg = self._llm_config.get("factions", {}).get(faction_id)
        if faction_cfg:
            return faction_cfg

        # Config default
        default_cfg = dict(self._llm_config.get("default", {}))
        if self.llm_provider and not default_cfg.get("provider"):
            default_cfg["provider"] = self.llm_provider
        if self.llm_model and not default_cfg.get("model"):
            default_cfg["model"] = self.llm_model

        return default_cfg

    def _load_llm_config(self) -> dict:
        """Load per-faction LLM config from JSON file.

        Returns a dict with ``default`` and ``factions`` keys.
        If no config path is set, returns minimal defaults.
        """
        if not self.llm_config_path:
            return {
                "default": {
                    "provider": self.llm_provider,
                    "model": self.llm_model,
                },
                "factions": {},
            }

        config_path = Path(self.llm_config_path)
        if not config_path.exists():
            logger.warning("LLM config not found: %s", config_path)
            return {"default": {}, "factions": {}}

        try:
            data = json.loads(config_path.read_text(encoding="utf-8"))
            logger.info("Loaded LLM config from %s", config_path)
            return data
        except (json.JSONDecodeError, OSError) as exc:
            logger.error("Failed to load LLM config: %s", exc)
            return {"default": {}, "factions": {}}

    # ------------------------------------------------------------------
    # Main game loop
    # ------------------------------------------------------------------

    def run(self) -> dict:
        """Main game loop.

        For each turn:
        1. Run turn (engine handles all 6 phases)
        2. During action phases, collect actions from agents/players
        3. Display/output turn summary
        4. Check victory
        5. Save state if configured

        Returns
        -------
        dict
            Final game result with ``winner``, ``type``, and details.
        """
        if self.engine is None:
            raise RuntimeError("GameServer not initialized. Call initialize() first.")

        self._open_log()
        result: dict = {"winner": None, "type": None, "turns_played": 0}

        try:
            while self.engine.state.turn <= self.max_turns:
                turn = self.engine.state.turn
                logger.info("=== Turn %d ===", turn)

                # Run the engine turn with an action callback so that AI
                # agents act *during* phases 1 and 3 (while AP is allocated)
                # rather than after all phases complete.
                summary = self.engine.run_turn(
                    action_callback=self._on_action_phase,
                )

                # Record turn in spectator
                if self.spectator is not None:
                    self.spectator.record_event(summary)

                # Output
                self.output_turn_summary(summary)

                # Save
                if self.save_path:
                    self.save_game(self.save_path)

                # Check victory
                victory = summary.get("victory")
                if victory is not None:
                    result = victory
                    result["turns_played"] = turn
                    break

                # Speed delay in AI sim mode
                if self.mode == "ai_sim" and self.speed > 0:
                    time.sleep(self.speed)
            else:
                # Max turns reached without victory -- compute scores
                result = {
                    "type": "turn_limit",
                    "winner": None,
                    "message": f"Max turns ({self.max_turns}) reached",
                    "turns_played": self.engine.state.turn,
                }
        finally:
            self._close_log()

        return result

    # ------------------------------------------------------------------
    # AI phase execution
    # ------------------------------------------------------------------

    def _on_action_phase(self, faction_order: List[str]) -> None:
        """Callback invoked by the engine during action phases (1 & 3).

        In parallel mode, all AI agents run concurrently using a thread
        pool.  State-changing tool calls are serialized via a shared
        lock; read-only tools run freely.

        In serial mode (--no-parallel), agents run one by one.

        Parameters
        ----------
        faction_order:
            Ordered list of faction IDs (by reputation, descending).
        """
        ai_factions = [
            fid for fid in faction_order
            if fid in self.agents
        ]

        if not self.parallel or len(ai_factions) <= 1:
            for fid in ai_factions:
                self.run_ai_phase(fid)
            return

        with ThreadPoolExecutor(max_workers=min(self.max_concurrent, len(ai_factions))) as pool:
            futures = {
                pool.submit(self.run_ai_phase, fid): fid
                for fid in ai_factions
            }
            for future in as_completed(futures):
                fid = futures[future]
                if future.exception():
                    logger.error(
                        "Agent %s: thread raised %s", fid, future.exception(),
                    )

    def run_ai_phase(self, faction_id: str) -> None:
        """Run one AI agent's action phase.

        Calls ``think_and_act`` on the agent with the current game state
        and any pending diplomatic messages.  Before acting, feeds the
        engine-generated situation report into the agent's memory.

        Parameters
        ----------
        faction_id:
            The faction whose AI agent should act.
        """
        agent = self.agents.get(faction_id)
        if agent is None:
            return

        pending = self.engine.message_broker.get_pending_for(faction_id)
        delivered = self.engine.message_broker.get_delivered_for(faction_id)
        all_messages = pending + delivered
        pending_dicts = [
            {"sender": m.sender, "content": m.content, "urgency": m.urgency}
            for m in all_messages
        ]

        sitrep = self.engine.get_situation_report(faction_id)
        if sitrep:
            agent.memory.update_current_turn(
                turn=self.engine.state.turn,
                situation_report=sitrep,
                tool_results=[],
                messages=pending_dicts,
            )

        try:
            results = agent.think_and_act(
                game_state=self.engine.state,
                pending_messages=pending_dicts,
                log_callback=self._log,
            )
            logger.info(
                "Agent %s: %d tool calls in phase",
                faction_id, len(results),
            )

            # Log tool call details
            faction = self.engine.state.get_faction(faction_id)
            faction_name = faction.name if faction else faction_id
            for i, r in enumerate(results, 1):
                args_str = ", ".join(
                    f"{k}={v!r}" for k, v in r["arguments"].items()
                    if k != "faction_id"
                )
                self._log(f"[{faction_name}] 行动 {i}: {r['tool_name']}({args_str})")
                result_msg = r.get("result", {}).get("message", "")
                success = r.get("result", {}).get("success", False)
                status = "成功" if success else "失败"
                self._log(f"  → {status}: {result_msg}")

            if results:
                tool_names = [r["tool_name"] for r in results]
                summary = f"Phase actions: {', '.join(tool_names)}"
                important = [
                    f"Used {r['tool_name']}"
                    for r in results
                    if r.get("result", {}).get("state_changes")
                ]
                agent.commit_turn_memory(
                    turn=self.engine.state.turn,
                    summary=summary,
                    events=important,
                )
        except Exception as exc:
            logger.error(
                "Agent %s: error during think_and_act: %s",
                faction_id, exc,
            )

    # ------------------------------------------------------------------
    # Output
    # ------------------------------------------------------------------

    def output_turn_summary(self, summary: dict) -> None:
        """Output turn summary in configured format (text or jsonl).

        Also writes a clean game log to the log file if configured.
        """
        if self.output_format == "jsonl":
            line = json.dumps(summary, ensure_ascii=False, default=str)
            print(line, flush=True)

        # Build common data
        turn = summary.get("turn", "?")
        victory = summary.get("victory")
        phases = summary.get("phases", {})
        phase0 = phases.get("phase_0", {})
        season = phase0.get("season", "?")
        season_cn = {"spring": "春", "summer": "夏", "autumn": "秋", "winter": "冬"}.get(season, season)

        # Battles
        battles = []
        for pk in ("phase_2", "phase_4"):
            pd = phases.get(pk, {})
            battles.extend(pd.get("battles", []))
            battles.extend(pd.get("encounter_battles", []))
            battles.extend(pd.get("siege_battles", []))

        # Faction statuses
        faction_lines = []
        if self.spectator is not None:
            statuses = self.spectator.get_faction_status()
            for fs in statuses:
                status_str = "ALIVE" if fs["is_alive"] else "DEAD"
                status_cn = "存活" if fs["is_alive"] else "灭亡"
                faction_lines.append({
                    "en": (
                        f"  {fs['name']:12s} [{status_str:5s}] "
                        f"Gold:{fs['gold']:>7d} Rep:{fs['reputation']:>5.1f} "
                        f"Cities:{fs['cities']} Troops:{fs['total_troops']}"
                    ),
                    "cn": (
                        f"  {fs['name']:12s} [{status_cn:4s}] "
                        f"金:{fs['gold']:>7d} 声望:{fs['reputation']:>5.1f} "
                        f"城市:{fs['cities']} 兵力:{fs['total_troops']}"
                    ),
                })

        # --- Write to log file ---
        self._log(f"================ 第 {turn} 回合 ({season_cn}) ================")

        # Economy
        economy = phase0.get("economy", {})
        if economy:
            self._log("--- 经济结算 ---")
            for fid, eco in economy.items():
                faction = self.engine.state.get_faction(fid) if self.engine else None
                name = faction.name if faction else fid
                income = eco.get("income", {})
                maintenance = eco.get("maintenance", {})
                gold_in = income.get("gold", 0)
                grain_in = income.get("grain", 0)
                gold_cost = maintenance.get("gold", 0)
                grain_cost = maintenance.get("grain", 0)
                self._log(
                    f"  {name}: 金币收入{gold_in}/支出{gold_cost}, "
                    f"粮草收入{grain_in}/支出{grain_cost}"
                )

        # Faction status
        if faction_lines:
            self._log("--- 势力状态 ---")
            for fl in faction_lines:
                self._log(fl["cn"])

        # Battles
        if battles:
            self._log("--- 战斗 ---")
            for b in battles:
                attacker = b.get("attacker", "?")
                defender = b.get("defender", "?")
                city = b.get("city", b.get("location", "?"))
                outcome = b.get("outcome", "?")
                att_loss = b.get("attacker_casualties", 0)
                def_loss = b.get("defender_casualties", 0)
                captured = b.get("city_captured", False)
                line = f"  {attacker} vs {defender} at {city} -> {outcome}"
                if att_loss or def_loss:
                    line += f" (攻方损失{att_loss}, 守方损失{def_loss})"
                if captured:
                    line += " [城池被攻占]"
                self._log(line)

        # Random events
        random_events = phase0.get("random_events", [])
        if random_events:
            self._log("--- 随机事件 ---")
            for ev in random_events:
                self._log(f"  {ev.get('event_name', '?')} 影响了 {ev.get('target_faction', '?')}")

        # Eliminations
        for pk in ("phase_2", "phase_4"):
            for elim in phases.get(pk, {}).get("eliminations", []):
                self._log(f"--- {elim.get('name', elim.get('faction', '?'))} 已被消灭！---")

        if victory:
            self._log(f"=== 胜利: {victory} ===")

        self._log("")

        # --- Write to stdout ---
        if self.output_format != "jsonl":
            print(f"\n--- Turn {turn} ({season}) ---")
            if faction_lines:
                for fl in faction_lines:
                    print(fl["en"])
            if battles:
                print(f"Battles: {len(battles)}")
                for b in battles:
                    print(
                        f"  {b.get('attacker', '?')} vs "
                        f"{b.get('defender', '?')} at "
                        f"{b.get('city', b.get('location', '?'))} -> "
                        f"{b.get('outcome', '?')}"
                    )
            if victory:
                print(f"VICTORY: {victory}")

    # ------------------------------------------------------------------
    # Save / Load
    # ------------------------------------------------------------------

    def save_game(self, path: str) -> None:
        """Save game state to file.

        Serializes the engine's ``GameState`` to JSON.

        Parameters
        ----------
        path:
            File path to save to.
        """
        if self.engine is None:
            return

        state_data = self.engine.state.model_dump(mode="json")
        state_data["_meta"] = {
            "turn": self.engine.state.turn,
            "mode": self.mode,
        }

        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(
            json.dumps(state_data, ensure_ascii=False, indent=2, default=str),
            encoding="utf-8",
        )
        logger.info("Game saved to %s", path)

    def load_game(self, path: str) -> GameEngine:
        """Load game state from file.

        Parameters
        ----------
        path:
            File path to load from.

        Returns
        -------
        GameEngine
            A new ``GameEngine`` with the loaded state.
        """
        from sanguo_game.engine.game_state import GameState
        from sanguo_game.map.map_data import GameMap

        source = Path(path)
        data = json.loads(source.read_text(encoding="utf-8"))

        state = GameState.model_validate(data)

        # Rebuild a minimal map (roads data is not saved, use default)
        try:
            from sanguo_game.config import DATA_DIR
            cities_path = DATA_DIR / "cities.json"
            roads_path = DATA_DIR / "roads.json"
            game_map = GameMap(
                cities_path=cities_path,
                roads_path=roads_path,
            )
        except Exception:
            # If data files not available, create a minimal map
            game_map = GameMap.__new__(GameMap)
            game_map.cities = {}
            game_map.adjacency = {}

        engine = GameEngine(game_state=state, game_map=game_map)
        logger.info("Game loaded from %s (turn %d)", path, state.turn)
        return engine


# ---------------------------------------------------------------------------
# CLI entry point
# ---------------------------------------------------------------------------


def _run_web_mode(server: GameServer, args: argparse.Namespace) -> None:
    """Start the game in web spectator mode."""
    import uvicorn

    from sanguo_game.web.app import create_app
    from sanguo_game.web.game_runner import GameRunner
    from sanguo_game.web.ws_manager import ConnectionManager

    # Auto-enable game log if not explicitly set
    if not server.log_path:
        server.log_path = "game_log.txt"

    ws_manager = ConnectionManager()
    game_runner = GameRunner(
        game_server=server,
        ws_manager=ws_manager,
        max_turns=args.max_turns,
        speed=args.speed,
    )
    app = create_app(game_runner)
    logger.info(
        "Starting web UI at http://%s:%d — open in browser to watch the game",
        args.host,
        args.port,
    )
    uvicorn.run(app, host=args.host, port=args.port)


def main() -> None:
    """CLI entry point."""
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(name)s] %(levelname)s: %(message)s",
    )

    args = parse_args()

    server = GameServer(
        mode=args.mode,
        human_factions=args.factions,
        llm_provider=args.llm_provider,
        llm_model=args.llm_model,
        llm_config_path=args.llm_config,
        max_turns=args.max_turns,
        output_format=args.output,
        speed=args.speed,
        save_path=args.save,
        load_path=args.load,
        parallel=args.parallel,
        max_concurrent=args.max_concurrent,
        log_path=args.log_file,
    )
    server.initialize()

    if args.mode == "web":
        _run_web_mode(server, args)
    else:
        result = server.run()
        print(f"\nGame Over! Winner: {result.get('winner', 'None')}")


if __name__ == "__main__":
    main()
