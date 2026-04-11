# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Commands

```bash
# Run all tests
python -m pytest

# Run a single test module
python -m pytest tests/engine/test_combat.py

# Run a specific test
python -m pytest tests/tools/test_military.py::TestMarchArmyTool::test_march_success

# Run the game (AI simulation)
python -m sanguo_game.api.game_server --mode ai_sim --max-turns 50

# Run with per-faction LLM config
python -m sanguo_game.api.game_server --llm-config sanguo_game/data/llm_config.json

# Install with dev dependencies
pip install -e ".[dev]"
```

There is no linting config file, but ruff has been used previously.

## Architecture

A Three Kingdoms strategy game where 8 AI factions (each powered by an LLM agent) compete on a map of 36 cities. Layered architecture:

**API layer** (`api/`): `GameServer` orchestrates the game loop, creates agents, drives turns via CLI. `PlayerAPI` and `SpectatorAPI` for human interfaces.

**Agent layer** (`agent/`): Each faction gets a `FactionAgent` that runs a `think_and_act()` loop — build prompt from situation + memory, call LLM with tool schemas, execute returned tool calls (up to 4 iterations per phase, 30s budget). `LLMClient` wraps OpenAI and Anthropic APIs with function calling. `AgentMemory` provides 3-layer context compression (current turn / recent 5 turns / long-term events).

**Tool layer** (`tools/`): 16 tools in 4 categories (military, domestic, diplomacy, intelligence). All inherit `ToolBase` ABC (`validate_params` + `execute` → `ToolResult`). `is_read_only: bool` attribute controls lock behavior in parallel mode.

**Engine layer** (`engine/`): `GameEngine` runs a 6-phase turn loop (turn_start → first_half_action → first_settle → second_half_action → second_settle → turn_end). `GameState` is a single Pydantic model holding all game state, mutated in place. `GameEngine.run_turn()` accepts an `action_callback` called during phases 1 and 3 so agents act while AP is allocated.

**Supporting systems**: `map/` (36-city directed graph with Dijkstra pathfinding), `diplomacy/` (distance-based message delivery, negotiation), `data/` (JSON: factions, generals, cities, roads, events, treasures).

## Key Patterns

- **Pydantic everywhere**: All game objects are Pydantic BaseModel subclasses. `GameState` is the single source of truth.
- **Parallel AI execution**: `GameServer` uses `ThreadPoolExecutor` for concurrent LLM calls across factions, with a shared `threading.Lock` for state-mutating tool execution.
- **Data-driven**: All initial game data loaded from JSON files in `sanguo_game/data/`.
- **Chinese language**: All user-facing strings (prompts, tool descriptions, output) are in Chinese. Code and docstrings are in English.
- **Gitignored config**: `sanguo_game/data/llm_config.json` (per-faction LLM provider/model/api_key) is gitignored.

## Conventions

- Python ≥3.11, Pydantic v2
- Tests mirror package structure under `tests/`
- Game constants centralized in `config.py` (~375 lines)
- Design documents (in Chinese) in repo root are the source of truth for game rules
