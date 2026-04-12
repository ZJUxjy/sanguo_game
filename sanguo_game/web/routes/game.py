"""REST and WebSocket endpoints for the game spectator UI."""

from __future__ import annotations

import asyncio
import json
import logging
from pathlib import Path

from fastapi import APIRouter, Request, WebSocket, WebSocketDisconnect

logger = logging.getLogger(__name__)

router = APIRouter()


# ------------------------------------------------------------------
# REST endpoints
# ------------------------------------------------------------------


@router.get("/api/game/status")
async def get_game_status(request: Request):
    runner = request.app.state.game_runner
    return runner.status


@router.get("/api/map")
async def get_map(request: Request):
    snapshot = request.app.state.game_runner.get_snapshot()
    return snapshot.get("map_state", {})


@router.get("/api/factions")
async def get_factions(request: Request):
    snapshot = request.app.state.game_runner.get_snapshot()
    return snapshot.get("factions", [])


@router.get("/api/battles")
async def get_battles(request: Request):
    snapshot = request.app.state.game_runner.get_snapshot()
    return snapshot.get("battles", [])


@router.get("/api/turns")
async def get_turns(request: Request):
    return request.app.state.game_runner.get_turn_history()


@router.get("/api/turns/{turn}")
async def get_turn(request: Request, turn: int):
    data = request.app.state.game_runner.get_turn(turn)
    if data is None:
        return {"error": f"Turn {turn} not found"}
    return data


@router.get("/api/map/layout")
async def get_map_layout():
    layout_path = Path(__file__).parent.parent.parent / "data" / "map_layout.json"
    if layout_path.exists():
        return json.loads(layout_path.read_text(encoding="utf-8"))
    return {"error": "map_layout.json not found"}


# ------------------------------------------------------------------
# Game control endpoints
# ------------------------------------------------------------------


@router.post("/api/game/start")
async def start_game(request: Request):
    runner = request.app.state.game_runner
    if not runner.status["running"]:
        runner.start()
    else:
        runner.resume()
    return {"status": "started"}


@router.post("/api/game/pause")
async def pause_game(request: Request):
    request.app.state.game_runner.pause()
    return {"status": "paused"}


@router.post("/api/game/speed")
async def set_speed(request: Request):
    body = await request.json()
    seconds = float(body.get("speed", 2.0))
    request.app.state.game_runner.set_speed(seconds)
    return {"status": "ok", "speed": seconds}


@router.post("/api/game/step")
async def step_game(request: Request):
    runner = request.app.state.game_runner
    runner.step()
    return {"status": "stepping"}


# ------------------------------------------------------------------
# WebSocket
# ------------------------------------------------------------------


@router.websocket("/ws")
async def websocket_endpoint(ws: WebSocket):
    manager = ws.app.state.ws_manager
    runner = ws.app.state.game_runner

    await manager.connect(ws)
    try:
        snapshot = runner.get_snapshot()
        await ws.send_text(json.dumps(
            {
                "type": "init",
                "status": runner.status,
                "map_state": snapshot.get("map_state", {}),
                "factions": snapshot.get("factions", []),
                "battles": snapshot.get("battles", []),
            },
            ensure_ascii=False,
            default=str,
        ))

        # WSL2 localhost forwarding drops idle TCP connections
        async def heartbeat():
            while True:
                await asyncio.sleep(1)
                try:
                    await ws.send_text(json.dumps({"type": "ping"}))
                except Exception:
                    break

        ht_task = asyncio.ensure_future(heartbeat())
        try:
            while True:
                await ws.receive_text()
        finally:
            ht_task.cancel()
    except WebSocketDisconnect:
        manager.disconnect(ws)
    except Exception as exc:
        logger.error("WebSocket error: %s", exc, exc_info=True)
        manager.disconnect(ws)
