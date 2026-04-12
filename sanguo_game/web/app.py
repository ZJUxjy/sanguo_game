"""FastAPI application factory for the spectator web UI."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import TYPE_CHECKING

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from sanguo_game.web.routes.game import router as game_router
from sanguo_game.web.ws_manager import ConnectionManager

if TYPE_CHECKING:
    from sanguo_game.web.game_runner import GameRunner

logger = logging.getLogger(__name__)


def create_app(game_runner: "GameRunner") -> FastAPI:
    """Create and configure the FastAPI application.

    Parameters
    ----------
    game_runner:
        The game runner that manages the background game loop.

    Returns
    -------
    FastAPI
        Configured application instance.
    """
    app = FastAPI(title="三国观战", docs_url="/api/docs")

    # CORS — allow Vite dev server to connect directly
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # Store runner and ws_manager on app state for route access
    app.state.game_runner = game_runner
    app.state.ws_manager = game_runner.ws_manager

    # API routes
    app.include_router(game_router)

    # Serve built frontend static files
    dist_dir = Path(__file__).parent.parent.parent.parent / "web" / "dist"
    if dist_dir.exists():
        app.mount(
            "/",
            StaticFiles(directory=str(dist_dir), html=True),
            name="static",
        )
        logger.info("Serving frontend from %s", dist_dir)

    return app
