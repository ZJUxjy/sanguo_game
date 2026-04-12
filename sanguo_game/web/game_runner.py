"""GameRunner: runs the game engine in a background thread, bridges to WebSocket."""

from __future__ import annotations

import asyncio
import logging
import threading
import time
from typing import TYPE_CHECKING, List, Optional

if TYPE_CHECKING:
    from sanguo_game.api.game_server import GameServer
    from sanguo_game.web.ws_manager import ConnectionManager

logger = logging.getLogger(__name__)


class GameRunner:
    """Bridges the synchronous game engine to the async web server.

    Runs the game loop in a background thread. After each turn, broadcasts
    the updated state to WebSocket clients via ``asyncio.run_coroutine_threadsafe``.
    """

    def __init__(
        self,
        game_server: "GameServer",
        ws_manager: "ConnectionManager",
        max_turns: int = 50,
        speed: float = 2.0,
    ) -> None:
        self.game_server = game_server
        self.ws_manager = ws_manager
        self.max_turns = max_turns
        self._speed = speed
        self._lock = threading.Lock()
        self._running = threading.Event()
        self._paused = threading.Event()
        self._paused.set()  # start unpaused
        self._thread: Optional[threading.Thread] = None
        self._loop: Optional[asyncio.AbstractEventLoop] = None
        self._current_turn: int = 0
        self._phase: str = "idle"
        self._game_over: bool = False
        self._turn_history: List[dict] = []
        self._last_snapshot: Optional[dict] = None

    # ------------------------------------------------------------------
    # Controls
    # ------------------------------------------------------------------

    @property
    def status(self) -> dict:
        return {
            "running": self._running.is_set(),
            "paused": not self._paused.is_set(),
            "turn": self._current_turn,
            "phase": self._phase,
            "speed": self._speed,
            "game_over": self._game_over,
            "max_turns": self.max_turns,
        }

    def start(self) -> None:
        if self._running.is_set():
            return
        self._loop = asyncio.get_event_loop()  # capture in async thread
        self._running.set()
        self._paused.set()
        self._thread = threading.Thread(target=self._game_loop, daemon=True)
        self._thread.start()
        logger.info("GameRunner started")

    def pause(self) -> None:
        self._paused.clear()
        logger.info("GameRunner paused")

    def resume(self) -> None:
        self._paused.set()
        logger.info("GameRunner resumed")

    def step(self) -> None:
        """Execute one turn then pause."""
        if not self._running.is_set():
            self._running.set()
        self._loop = asyncio.get_event_loop()  # capture in async thread
        self._paused.set()
        self._thread = threading.Thread(target=self._step_once, daemon=True)
        self._thread.start()

    def set_speed(self, seconds: float) -> None:
        self._speed = max(0.1, seconds)

    # ------------------------------------------------------------------
    # Snapshots
    # ------------------------------------------------------------------

    def get_snapshot(self) -> dict:
        with self._lock:
            if self._last_snapshot:
                return self._last_snapshot
            return self._take_snapshot()

    def get_turn_history(self) -> List[dict]:
        with self._lock:
            return list(self._turn_history)

    def get_turn(self, turn: int) -> Optional[dict]:
        with self._lock:
            for entry in self._turn_history:
                if entry.get("turn") == turn:
                    return entry
            return None

    def _take_snapshot(self) -> dict:
        spectator = self.game_server.spectator
        return {
            "map_state": spectator.get_map_state() if spectator else {},
            "factions": spectator.get_faction_status() if spectator else [],
            "battles": spectator.get_battle_log() if spectator else [],
        }

    # ------------------------------------------------------------------
    # Game loop
    # ------------------------------------------------------------------

    def _game_loop(self) -> None:
        while self._running.is_set():
            self._paused.wait()
            if not self._running.is_set():
                break
            try:
                self._run_one_turn()
            except Exception as exc:
                logger.error("GameRunner turn error: %s", exc)
                break
            if self._game_over:
                break
            time.sleep(self._speed)
        self._running.clear()
        logger.info("GameRunner stopped")

    def _step_once(self) -> None:
        try:
            self._run_one_turn()
        except Exception as exc:
            logger.error("GameRunner step error: %s", exc)
        self._running.clear()

    def _run_one_turn(self) -> None:
        engine = self.game_server.engine
        if engine is None:
            return

        self._current_turn = engine.state.turn
        self._phase = "running"

        summary = engine.run_turn(
            action_callback=self.game_server._on_action_phase,
        )

        with self._lock:
            snapshot = self._take_snapshot()
            snapshot["turn"] = self._current_turn
            snapshot["summary"] = summary
            self._last_snapshot = snapshot
            self._turn_history.append(snapshot)

        self._phase = "idle"

        msg = {
            "type": "turn_complete",
            "turn": self._current_turn,
            "summary": summary,
            "map_state": snapshot["map_state"],
            "factions": snapshot["factions"],
        }
        self.ws_manager.broadcast_from_thread(msg, self._loop)

        victory = summary.get("victory")
        if victory is not None:
            self._game_over = True
            self.ws_manager.broadcast_from_thread(
                {"type": "game_over", "victory": victory},
                self._loop,
            )

        if self.game_server.spectator is not None:
            self.game_server.spectator.record_event(summary)
