"""Tests for agent/prompt_builder.py -- Prompt building."""

from __future__ import annotations

import pytest

from sanguo_game.agent.memory import AgentMemory, MemoryEntry
from sanguo_game.agent.prompt_builder import (
    FACTION_PERSONALITIES,
    PromptBuilder,
    _phase_label,
    _relation_label,
)
from sanguo_game.engine.game_state import (
    Army,
    ArmyStatus,
    City,
    DiplomacyRelation,
    DiplomacyState,
    FactionState,
    GameState,
    General,
    GeneralType,
    Season,
    TerrainType,
    TurnPhase,
    TroopComposition,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_game_state() -> GameState:
    """Create a minimal game state for prompt builder tests."""
    gs = GameState(
        turn=5,
        phase=TurnPhase.FIRST_HALF_ACTION,
        season=Season.SPRING,
    )

    # Faction
    gs.factions["cao_cao"] = FactionState(
        id="cao_cao",
        name="曹操",
        lord="曹操",
        capital="xuchang",
        gold=10000,
        reputation=60.0,
        action_points={"lord": 2},
        is_alive=True,
    )
    gs.factions["liu_bei"] = FactionState(
        id="liu_bei",
        name="刘备",
        lord="刘备",
        capital="xiangyang",
        gold=3000,
        reputation=70.0,
        is_alive=True,
    )

    # City
    gs.cities["xuchang"] = City(
        id="xuchang",
        name="许昌",
        state="豫州",
        terrain=TerrainType.PLAIN,
        defense=3,
        prosperity=7,
        owner="cao_cao",
        grain_stock=5000,
    )

    # Army
    gs.armies["army_1"] = Army(
        id="army_1",
        faction="cao_cao",
        troops=TroopComposition(regular=5000),
        generals=["gen_1"],
        position="xuchang",
        status=ArmyStatus.GARRISON,
        morale=1.0,
        grain=2000,
    )

    # General
    gs.generals["gen_1"] = General(
        id="gen_1",
        name="夏侯惇",
        faction="cao_cao",
        type=GeneralType.MARTIAL,
        martial=85,
        intellect=60,
        politics=50,
        charisma=55,
        command=80,
        loyalty=90,
        location="xuchang",
    )

    # Diplomacy
    gs.diplomacy["cao_cao|liu_bei"] = DiplomacyState(
        faction_a="cao_cao",
        faction_b="liu_bei",
        relation=DiplomacyRelation.ALLIED,
    )

    return gs


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------


class TestFactionPersonalities:
    """Test that all expected factions have personality definitions."""

    def test_all_factions_present(self):
        expected = {
            "cao_cao", "yuan_shao", "lv_bu", "yuan_shu",
            "sun_ce", "liu_bei", "liu_biao", "ma_teng",
        }
        assert set(FACTION_PERSONALITIES.keys()) == expected

    def test_personalities_are_nonempty(self):
        for fid, personality in FACTION_PERSONALITIES.items():
            assert len(personality) > 10, f"Personality for {fid} is too short"


class TestBuildSystemPrompt:
    """Test the full system prompt builder."""

    def test_contains_identity(self):
        gs = _make_game_state()
        builder = PromptBuilder("cao_cao")
        mem = AgentMemory()
        prompt = builder.build_system_prompt(gs, mem)
        assert "曹操" in prompt
        assert "雄才大略" in prompt

    def test_contains_situation(self):
        gs = _make_game_state()
        builder = PromptBuilder("cao_cao")
        mem = AgentMemory()
        prompt = builder.build_system_prompt(gs, mem)
        assert "当前形势" in prompt
        assert "许昌" in prompt

    def test_contains_tool_summary(self):
        gs = _make_game_state()
        builder = PromptBuilder("cao_cao")
        mem = AgentMemory()
        prompt = builder.build_system_prompt(gs, mem)
        assert "可用工具" in prompt
        assert "march_army" in prompt
        assert "scout" in prompt

    def test_contains_action_guidance(self):
        gs = _make_game_state()
        builder = PromptBuilder("cao_cao")
        mem = AgentMemory()
        prompt = builder.build_system_prompt(gs, mem)
        assert "行动指南" in prompt
        assert "回合" in prompt

    def test_contains_memory(self):
        gs = _make_game_state()
        builder = PromptBuilder("cao_cao")
        mem = AgentMemory()
        mem.layer2_recent.append(
            MemoryEntry(turn=3, summary="征兵完成")
        )
        prompt = builder.build_system_prompt(gs, mem)
        assert "征兵完成" in prompt
        assert "近期回合摘要" in prompt

    def test_empty_memory_not_included(self):
        gs = _make_game_state()
        builder = PromptBuilder("cao_cao")
        mem = AgentMemory()
        prompt = builder.build_system_prompt(gs, mem)
        assert "记忆" not in prompt


class TestBuildSituationSection:
    """Test the situation report section."""

    def test_resources(self):
        gs = _make_game_state()
        builder = PromptBuilder("cao_cao")
        section = builder.build_situation_section("cao_cao", gs)
        assert "金币: 10000" in section
        assert "声望: 60.0" in section

    def test_cities(self):
        gs = _make_game_state()
        builder = PromptBuilder("cao_cao")
        section = builder.build_situation_section("cao_cao", gs)
        assert "许昌" in section
        assert "繁荣度7" in section

    def test_armies(self):
        gs = _make_game_state()
        builder = PromptBuilder("cao_cao")
        section = builder.build_situation_section("cao_cao", gs)
        assert "army_1" in section
        assert "兵力5000" in section

    def test_generals(self):
        gs = _make_game_state()
        builder = PromptBuilder("cao_cao")
        section = builder.build_situation_section("cao_cao", gs)
        assert "夏侯惇" in section
        assert "武85" in section

    def test_diplomacy(self):
        gs = _make_game_state()
        builder = PromptBuilder("cao_cao")
        section = builder.build_situation_section("cao_cao", gs)
        assert "刘备" in section
        assert "同盟" in section

    def test_unknown_faction(self):
        gs = _make_game_state()
        builder = PromptBuilder("nonexistent")
        section = builder.build_situation_section("nonexistent", gs)
        assert "无法获取势力信息" in section


class TestBuildActionGuidance:
    """Test the action guidance section."""

    def test_turn_and_phase(self):
        gs = _make_game_state()
        builder = PromptBuilder("cao_cao")
        section = builder.build_action_guidance("cao_cao", gs)
        assert "当前回合: 5" in section
        assert "上半回合行动" in section

    def test_lord_ap(self):
        gs = _make_game_state()
        builder = PromptBuilder("cao_cao")
        section = builder.build_action_guidance("cao_cao", gs)
        assert "主公行动点: 2" in section

    def test_season(self):
        gs = _make_game_state()
        builder = PromptBuilder("cao_cao")
        section = builder.build_action_guidance("cao_cao", gs)
        assert "spring" in section

    def test_suggestions_when_low_gold(self):
        gs = _make_game_state()
        # liu_bei has only 3000 gold
        builder = PromptBuilder("liu_bei")
        section = builder.build_action_guidance("liu_bei", gs)
        assert "建议优先事项" in section


class TestThreatDetection:
    """Test the internal threat detection."""

    def test_low_gold_warning(self):
        gs = _make_game_state()
        gs.factions["cao_cao"].gold = 1000
        builder = PromptBuilder("cao_cao")
        section = builder.build_situation_section("cao_cao", gs)
        assert "金币不足" in section

    def test_low_loyalty_warning(self):
        gs = _make_game_state()
        gs.generals["gen_1"].loyalty = 30
        builder = PromptBuilder("cao_cao")
        section = builder.build_situation_section("cao_cao", gs)
        assert "忠诚度低" in section
        assert "叛逃风险" in section

    def test_enemy_at_city_warning(self):
        gs = _make_game_state()
        gs.armies["enemy_army"] = Army(
            id="enemy_army",
            faction="liu_bei",
            troops=TroopComposition(regular=3000),
            position="xuchang",
            status=ArmyStatus.FIELD,
        )
        builder = PromptBuilder("cao_cao")
        section = builder.build_situation_section("cao_cao", gs)
        assert "敌军" in section


class TestLabelHelpers:
    """Test the label helper functions."""

    def test_relation_labels(self):
        assert _relation_label(DiplomacyRelation.NEUTRAL) == "中立"
        assert _relation_label(DiplomacyRelation.ALLIED) == "同盟"
        assert _relation_label(DiplomacyRelation.AT_WAR) == "交战"

    def test_phase_labels(self):
        assert "上半回合行动" == _phase_label(TurnPhase.FIRST_HALF_ACTION)
        assert "下半回合行动" == _phase_label(TurnPhase.SECOND_HALF_ACTION)
        assert "回合开始（自动结算）" == _phase_label(TurnPhase.TURN_START)
        assert "回合结束" == _phase_label(TurnPhase.TURN_END)
