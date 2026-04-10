"""
sanguo_game.config -- Global configuration and game constants.

All numerical constants are sourced from the design document
(三国Agent游戏 — 完整设计文档 v2026-04-09).
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Final

# ---------------------------------------------------------------------------
# Project paths
# ---------------------------------------------------------------------------

PROJECT_ROOT: Final = Path(__file__).resolve().parent.parent  # repo root
PACKAGE_DIR: Final = Path(__file__).resolve().parent  # sanguo_game/

DATA_DIR: Final = PACKAGE_DIR / "data"

# JSON data files
FACTIONS_JSON: Final = DATA_DIR / "factions.json"
GENERALS_JSON: Final = DATA_DIR / "generals.json"
CITIES_JSON: Final = DATA_DIR / "cities.json"
EVENTS_JSON: Final = DATA_DIR / "events.json"

# ---------------------------------------------------------------------------
# Game constants
# ---------------------------------------------------------------------------

MAX_TURNS: Final = 100

# Field armies per faction (excludes garrison troops in cities)
MAX_FIELD_ARMIES: Final = 6

# Action points (AP) per half-turn
LORD_AP_PER_HALF_TURN: Final = 2  # 主公每半回合行动点
GENERAL_AP_PER_HALF_TURN: Final = 1  # 将领每半回合行动点

# Total per full turn
LORD_AP_PER_TURN: Final = LORD_AP_PER_HALF_TURN * 2

# ---------------------------------------------------------------------------
# Unit size limits
# ---------------------------------------------------------------------------

UNIT_SIZES: Final = {
    "squad": {"min": 500, "max": 3_000, "label": "小队"},
    "regiment": {"min": 3_000, "max": 10_000, "label": "部队"},
    "army": {"min": 10_000, "max": 30_000, "label": "大军"},
    "legion": {"min": 30_000, "max": 50_000, "label": "军团"},
}

MASS_BATTLE_MIN_TROOPS: Final = 20_000  # minimum for mass_battle

# ---------------------------------------------------------------------------
# Soldier quality -- combat factor & maintenance cost
# ---------------------------------------------------------------------------

SOLDIER_QUALITY: Final = {
    "recruit": {"combat_factor": 0.7, "gold_cost": 0.3, "grain_cost": 0.3, "label": "新兵"},
    "regular": {"combat_factor": 1.0, "gold_cost": 0.5, "grain_cost": 0.5, "label": "常兵"},
    "veteran": {"combat_factor": 1.3, "gold_cost": 0.8, "grain_cost": 0.8, "label": "精兵"},
    "elite": {"combat_factor": 1.5, "gold_cost": 1.2, "grain_cost": 1.2, "label": "亲卫"},
}

# Recruit cost (one-time, per soldier)
RECRUIT_GOLD_PER_SOLDIER: Final = 10

# ---------------------------------------------------------------------------
# Terrain modifiers -- march time, attack modifier, defense modifier
# ---------------------------------------------------------------------------

TERRAIN_MODIFIERS: Final = {
    "plain": {"march": 1.0, "attack": 0.0, "defense": 0.0, "label": "平原"},
    "mountain": {"march": 1.5, "attack": -0.15, "defense": 0.20, "label": "山地"},
    "water": {"march": 1.2, "attack": -0.10, "defense": 0.10, "label": "水路"},
    "pass": {"march": 2.0, "attack": -0.25, "defense": 0.35, "label": "关隘"},
    "forest": {"march": 1.3, "attack": -0.10, "defense": 0.15, "label": "森林"},
    "desert": {"march": 1.8, "attack": -0.20, "defense": 0.10, "label": "沙漠"},
}

# ---------------------------------------------------------------------------
# Prosperity levels (1-10) -- base income per turn
# ---------------------------------------------------------------------------

PROSPERITY_INCOME: Final = {
    1: {"gold": 800, "grain": 640, "label": "荒废", "recruit_mult": 0.3},
    2: {"gold": 1_200, "grain": 960, "label": "萧条", "recruit_mult": 0.5},
    3: {"gold": 1_800, "grain": 1_440, "label": "偏僻", "recruit_mult": 0.7},
    4: {"gold": 2_600, "grain": 2_080, "label": "小邑", "recruit_mult": 0.8},
    5: {"gold": 3_600, "grain": 2_880, "label": "县治", "recruit_mult": 1.0},
    6: {"gold": 4_800, "grain": 3_840, "label": "重镇", "recruit_mult": 1.2},
    7: {"gold": 6_200, "grain": 4_960, "label": "名城", "recruit_mult": 1.5},
    8: {"gold": 7_800, "grain": 6_240, "label": "大郡", "recruit_mult": 1.8},
    9: {"gold": 9_000, "grain": 7_200, "label": "要都", "recruit_mult": 2.2},
    10: {"gold": 10_000, "grain": 8_000, "label": "京都", "recruit_mult": 3.0},
}

# ---------------------------------------------------------------------------
# Season factors (cycles every 4 turns)
# ---------------------------------------------------------------------------

SEASON_FACTORS: Final = {
    "spring": {"gold": 1.0, "grain": 1.2, "label": "春"},
    "summer": {"gold": 1.1, "grain": 1.0, "label": "夏"},
    "autumn": {"gold": 1.2, "grain": 1.5, "label": "秋"},
    "winter": {"gold": 0.8, "grain": 0.8, "label": "冬"},
}

SEASON_ORDER: Final = ["spring", "summer", "autumn", "winter"]


def get_season(turn: int) -> str:
    """Return the season key for a given 1-indexed turn number."""
    return SEASON_ORDER[(turn - 1) % 4]

# ---------------------------------------------------------------------------
# Building / development projects
# ---------------------------------------------------------------------------

BUILDING_PROJECTS: Final = {
    "wall": {"label": "城墙", "effect_per_level": 0.10, "max_level": 5, "cost_range": (5_000, 20_000)},
    "farm": {"label": "农田", "effect_per_level": 0.15, "max_level": 5, "cost_range": (5_000, 20_000)},
    "market": {"label": "集市", "effect_per_level": 0.15, "max_level": 5, "cost_range": (5_000, 20_000)},
    "barracks": {"label": "军营", "effect_per_level": 0.20, "max_level": 5, "cost_range": (5_000, 20_000)},
    "academy": {"label": "学堂", "effect_per_level": 0.05, "max_level": 5, "cost_range": (5_000, 20_000)},
}

# ---------------------------------------------------------------------------
# Combat constants
# ---------------------------------------------------------------------------

BATTLE_INTENSITY: Final = {
    "encounter": {"intensity": 0.15, "time_cost": 0.5, "label": "遭遇战"},
    "siege": {"intensity": 0.25, "time_cost": 0.75, "label": "攻城战"},
    "mass_battle": {"intensity": 0.30, "time_cost": 1.0, "label": "大会战"},
    "annihilation": {"intensity": 0.40, "time_cost": 1.0, "label": "歼灭战"},
}

# Dice roll variance (simulates battlefield uncertainty)
COMBAT_RANDOM_RANGE: Final = (-0.25, 0.25)

# Retreat reduces casualties by 20%
RETREAT_CASUALTY_REDUCTION: Final = 0.20

# Fortification max bonus (+50% at max wall level)
MAX_FORTIFICATION_BONUS: Final = 0.50

# Routed threshold -- above this casualty % the losing army disintegrates
ROUT_CASUALTY_THRESHOLD: Final = 0.60

# Ambush bonuses
AMBUSH_ATTACKER_BONUS: Final = 0.40
AMBUSH_DEFENDER_PENALTY: Final = 0.30

# Surround penalty
SURROUND_CP_PENALTY: Final = 0.20  # surrounded army CP * (1 - penalty)

# Encircled army double supply consumption
SURROUNDED_SUPPLY_MULTIPLIER: Final = 2.0

# Breakout failure extra casualty
BREAKOUT_FAILURE_EXTRA_CASUALTY: Final = 0.30

# Encounter first-strike bonus
ENCOUNTER_FIRST_STRIKE_BONUS: Final = 0.15

# ---------------------------------------------------------------------------
# Reputation constants
# ---------------------------------------------------------------------------

REPUTATION_RANGE: Final = (0, 100)
REPUTATION_NATURAL_DECAY: Final = 0.2  # per turn
REPUTATION_INACTION_THRESHOLD: Final = 5  # turns without action
REPUTATION_INACTION_PENALTY: Final = 1.0  # extra decay per turn after threshold

# Base reputation gain from battle outcomes
REPUTATION_BATTLE_BASE: Final = {
    "encounter": 1,
    "siege": 2,
    "mass_battle": 3,
    "destroy_faction": 8,
}

# Underdog bonus (when own troops < enemy troops)
UNDERDOG_BONUS_CAP: Final = 2.0
UNDERDOG_BONUS_CAP_MASS_BATTLE: Final = 4.0  # relaxed cap for mass battles

# Battle loss reputation penalties
REPUTATION_LOSS: Final = {
    "minor": 1,  # casualties < 30%
    "moderate": 3,  # casualties 30-50%
    "major": 5,  # casualties > 50%
    "destroyed": 0,  # faction destroyed -- rep goes to 0
}

# Diplomatic reputation changes
REPUTATION_DIPLOMACY: Final = {
    "alliance_kept_10_turns": 3,
    "successful_mediation": 5,
    "peace_treaty_fulfilled": 2,
    "alliance_broken": -8,
    "undeclared_war": -10,  # 不宣而战
    "betrayal_after_peace": -15,  # 背信弃义
}

# Special reputation events
REPUTATION_SPECIAL: Final = {
    "gain_imperial_seal": 10,
    "control_emperor_per_20_turns": 2,
    "emperor_rescue": 8,
}

# Low reputation effects
REPUTATION_LOW_LOYALTY_PENALTY: Final = 1.0  # extra loyalty -1/turn when rep < 30
REPUTATION_LOW_THRESHOLD: Final = 30

# ---------------------------------------------------------------------------
# Morale constants
# ---------------------------------------------------------------------------

MORALE_RANGE: Final = (0.0, 1.5)
MORALE_DEFAULT: Final = 1.0

# Morale effects from supply shortage
MORALE_SUPPLY_SHORTAGE: Final = {
    "mild": -0.05,  # <20% shortfall
    "moderate": -0.10,  # 20-50% shortfall
    "severe": -0.25,  # >=50% shortfall
}

# Morale thresholds for effects
MORALE_DUEL_PENALTY_THRESHOLD: Final = 50
MORALE_NO_ATTACK_THRESHOLD: Final = 30
MORALE_ROUT_THRESHOLD: Final = 10

# ---------------------------------------------------------------------------
# Resource shortage penalties
# ---------------------------------------------------------------------------

SHORTAGE_LEVELS: Final = {
    "mild": {"threshold": 0.20, "desertion_rate": 0.0, "loyalty_penalty": 1, "label": "轻度"},
    "moderate": {"threshold": 0.50, "desertion_rate": 0.03, "loyalty_penalty": 2, "label": "中度"},
    "severe": {"threshold": float("inf"), "desertion_rate": 0.08, "loyalty_penalty": 3, "label": "重度"},
}

# Turns of severe shortage before general defects
SEVERE_SHORTAGE_DEFECTION_TURNS: Final = 3

# Supply cut effects (no grain at all)
SUPPLY_CUT_MORALE_LOSS: Final = 0.15  # per turn
SUPPLY_CUT_TROOP_LOSS_DELAY: Final = 3  # turns before troop loss starts
SUPPLY_CUT_TROOP_LOSS_RATE: Final = 0.10  # 10% per turn after delay

# Gold deficit effects
GOLD_DEFICIT_RECRUIT_BLOCKED: Final = True
GOLD_DEFICIT_BUILD_BLOCKED: Final = True
GOLD_DEFICIT_LOYALTY_PENALTY: Final = 2  # loyalty -2/turn

# ---------------------------------------------------------------------------
# Grain transport
# ---------------------------------------------------------------------------

GRAIN_TRANSPORT_MODES: Final = {
    "land": {"speed": 0.5, "loss_per_tile": 0.05, "label": "陆路运粮队"},
    "water": {"speed": 0.3, "loss_per_tile": 0.03, "label": "水路运粮船"},
    "army": {"speed": None, "loss_per_tile": 0.0, "label": "军队自带"},
}

# Max grain a unit can carry: troops * this multiplier
GRAIN_CARRY_TURNS: Final = 3  # troops * 3 turns of supply

# ---------------------------------------------------------------------------
# Victory conditions
# ---------------------------------------------------------------------------

VICTORY_DOMINATION_CITIES_RATIO: Final = 1.0  # control all cities
VICTORY_EMPEROR_CITIES_RATIO: Final = 0.60
VICTORY_EMPEROR_MIN_REPUTATION: Final = 90
VICTORY_EMPEROR_REQUIRE_SEAL: Final = True
VICTORY_TRUCE_TURNS: Final = 10  # 3 factions, no aggression for N turns
VICTORY_TRUCE_MIN_FACTIONS: Final = 3

# ---------------------------------------------------------------------------
# Recruiting
# ---------------------------------------------------------------------------

RECRUIT_BASE_RANGE: Final = (500, 2_000)  # base recruits before multipliers
GENERAL_RECRUIT_COST: Final = (2_000, 10_000)  # gold to recruit a new general
NEW_RECRUIT_TRAINING_TURNS: Final = 1  # turns to reach full combat factor

# ---------------------------------------------------------------------------
# Generals
# ---------------------------------------------------------------------------

GENERAL_STAT_RANGE: Final = (1, 100)

# Max generals per army: 1 martial + 1 strategist
MAX_MARTIAL_PER_ARMY: Final = 1
MAX_STRATEGIST_PER_ARMY: Final = 1

# Duel system (for future implementation)
DUEL_BASE_CHANCE: Final = 0.30
DUEL_STAT_DIFF_BONUS: Final = 0.05  # per 10-point difference
DUEL_MIN_MARTIAL: Final = 80
DUEL_WINNER_MORALE_BOOST: Final = 0.15
DUEL_LOSER_MORALE_PENALTY: Final = 0.20

# ---------------------------------------------------------------------------
# Diplomacy
# ---------------------------------------------------------------------------

MESSAGE_DELIVERY_ADJACENT: Final = 0.5  # turns
MESSAGE_DELIVERY_FAR: Final = 2  # max turns

# Surrounded army double supply consumption
SIEGE_PREP_TIME_SMALL: Final = 1.0  # <10k troops
SIEGE_PREP_TIME_LARGE: Final = 0.5  # >=10k troops

# Ambush duration
AMBUSH_DURATION_TURNS: Final = 3

# ---------------------------------------------------------------------------
# Internal instability (马腾 vs 韩遂)
# ---------------------------------------------------------------------------

INSTABILITY_BASE_DRIFT: Final = 1.0  # erxin +1/turn
INSTABILITY_REPUTATION_HIGH_THRESHOLD: Final = 60
INSTABILITY_REPUTATION_HIGH_OFFSET: Final = -0.5
INSTABILITY_GOLD_LOW_THRESHOLD: Final = 5_000
INSTABILITY_GOLD_LOW_OFFSET: Final = 2.0
INSTABILITY_BRIBERY_OFFSET: Final = 3.0  # per turn, lasts 3 turns
INSTABILITY_GIFT_OFFSET: Final = -5.0
INSTABILITY_VICTORY_OFFSET: Final = -1.0
INSTABILITY_REBELLION_THRESHOLD: Final = 80
INSTABILITY_SPLIT_TROOP_RATIO: Final = 0.60  # rebel takes 60%

# ---------------------------------------------------------------------------
# LLM configuration
# ---------------------------------------------------------------------------

LLM_DEFAULT_PROVIDER: Final = os.environ.get("SANGUO_LLM_PROVIDER", "openai")

LLM_MODELS: Final = {
    "default": os.environ.get("SANGUO_MODEL_DEFAULT", "gpt-4o"),
    "routine": os.environ.get("SANGUO_MODEL_ROUTINE", "gpt-4o-mini"),
    "strategic": os.environ.get("SANGUO_MODEL_STRATEGIC", "gpt-4o"),
    "diplomacy": os.environ.get("SANGUO_MODEL_DIPLOMACY", "gpt-4o"),
}

# API key placeholders -- read from environment
OPENAI_API_KEY: Final = os.environ.get("OPENAI_API_KEY", "")
ANTHROPIC_API_KEY: Final = os.environ.get("ANTHROPIC_API_KEY", "")

# Agent timeouts
AGENT_THINK_TIMEOUT_SECONDS: Final = 30
AGENT_FORCE_SKIP_TIMEOUT_SECONDS: Final = 60

# ---------------------------------------------------------------------------
# Persistence
# ---------------------------------------------------------------------------

PERSISTENCE_BACKEND: Final = os.environ.get("SANGUO_PERSISTENCE", "sqlite")
SQLITE_PATH: Final = PROJECT_ROOT / "sanguo_game.db"
REDIS_URL: Final = os.environ.get("SANGUO_REDIS_URL", "redis://localhost:6379/0")

# ---------------------------------------------------------------------------
# Observation / spectator
# ---------------------------------------------------------------------------

SPECTATOR_REALTIME: Final = True
SPECTATOR_EVENT_LOG: Final = PROJECT_ROOT / "game_events.jsonl"
