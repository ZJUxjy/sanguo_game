"""WebSocket connection manager for broadcasting game state updates."""

from __future__ import annotations

import asyncio
import json
import logging
from typing import List

from fastapi import WebSocket

logger = logging.getLogger(__name__)


class ConnectionManager:
    """Manages active WebSocket connections and broadcasts messages."""

    def __init__(self) -> None:
        self.active: List[WebSocket] = []

    async def connect(self, ws: WebSocket) -> None:
        await ws.accept()
        self.active.append(ws)
        logger.info("WebSocket client connected (total: %d)", len(self.active))

    def disconnect(self, ws: WebSocket) -> None:
        if ws in self.active:
            self.active.remove(ws)
        logger.info("WebSocket client disconnected (total: %d)", len(self.active))

    async def broadcast(self, message: dict) -> None:
        if not self.active:
            return
        text = json.dumps(message, ensure_ascii=False, default=str)
        stale: List[WebSocket] = []
        for ws in self.active:
            try:
                await ws.send_text(text)
            except Exception:
                stale.append(ws)
        for ws in stale:
            self.disconnect(ws)

    def broadcast_from_thread(
        self, message: dict, loop: asyncio.AbstractEventLoop
    ) -> None:
        """Schedule a broadcast on the async event loop from a sync thread."""
        asyncio.run_coroutine_threadsafe(self.broadcast(message), loop)
