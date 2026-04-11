"""
sanguo_game.tools.base -- Base class and result model for all agent tools.

Every tool callable by an AI agent inherits from ``ToolBase`` and returns a
``ToolResult`` indicating success/failure together with structured data.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Dict

from pydantic import BaseModel, Field

from sanguo_game.engine.game_state import GameState


class ToolResult(BaseModel):
    """Unified return type for every tool invocation."""

    success: bool
    message: str
    data: Dict = Field(default_factory=dict)
    state_changes: Dict = Field(default_factory=dict)


class ToolBase(ABC):
    """Abstract base class for all agent tools.

    Subclasses must define ``name``, ``description``, ``parameters`` and
    implement ``validate_params`` and ``execute``.
    """

    name: str
    description: str  # Used for function calling schema
    parameters: Dict  # JSON schema for parameters
    is_read_only: bool = False  # True if tool never mutates GameState

    @abstractmethod
    def validate_params(self, params: Dict, game_state: GameState) -> ToolResult:
        """Validate parameters before execution."""
        ...

    @abstractmethod
    def execute(self, params: Dict, game_state: GameState, **kwargs) -> ToolResult:
        """Execute the tool action.  Modifies *game_state* in place."""
        ...

    def get_schema(self) -> Dict:
        """Return an OpenAI-compatible function calling schema."""
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": self.parameters,
            },
        }

    def __call__(
        self, params: Dict, game_state: GameState, **kwargs
    ) -> ToolResult:
        """Run *validate_params* then *execute*."""
        validation = self.validate_params(params, game_state)
        if not validation.success:
            return validation
        return self.execute(params, game_state, **kwargs)
