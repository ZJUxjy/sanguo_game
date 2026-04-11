"""
sanguo_game.agent.prompt_builder -- System prompt construction for faction agents.

Builds structured system prompts from:
- Faction personality (identity)
- Current game situation
- Available tools summary
- Agent memory (recent + long-term)
- Action guidance (turn, phase, AP)
"""

from __future__ import annotations

from typing import Dict, List

from sanguo_game.agent.memory import AgentMemory
from sanguo_game.engine.game_state import (
    ArmyStatus,
    DiplomacyRelation,
    GameState,
    TurnPhase,
)

# ---------------------------------------------------------------------------
# Faction personality data
# ---------------------------------------------------------------------------

FACTION_PERSONALITIES: Dict[str, str] = {
    "cao_cao": (
        "你雄才大略，深谋远虑。挟天子以令诸侯，实际掌控汉朝朝政。"
        "你重视人才，善于用兵，但也被一些人视为奸雄。"
        "你的策略是先稳固中原，再图天下。"
    ),
    "yuan_shao": (
        "你出身四世三公，门生故吏遍天下。"
        "你目前是北方最强大的诸侯，但优柔寡断。"
        "你需要利用你的资源优势迅速消灭曹操，否则时间不在你这边。"
    ),
    "lv_bu": (
        "你是天下第一猛将，武力无人能敌。"
        "但你反复无常，信用不佳。"
        "你需要凭借武力快速扩张，在四面受敌中杀出一条血路。"
    ),
    "yuan_shu": (
        "你拥有传国玉玺，自认为天命所归。"
        "但众叛亲离，地狭民稀。"
        "你需要利用玉玺的政治价值寻求转机，或者放手一搏。"
    ),
    "sun_ce": (
        "你是江东小霸王，勇猛善战。"
        "你刚刚平定江东，根基尚浅但发展潜力巨大。"
        "你需要巩固江东，利用水军优势，等待中原混战时机。"
    ),
    "liu_bei": (
        "你是汉室宗亲，仁义之名远播。"
        "虽然目前实力弱小，但你有关羽张飞等猛将，深受百姓爱戴。"
        "你需要依靠盟友曹操的支持，寻找机会壮大自己。"
    ),
    "liu_biao": (
        "你单骑入荆州，坐拥荆襄九郡。"
        "你爱好文学，不善军事。"
        "你需要利用荆州的天险自守，发展经济，静待天下变化。"
    ),
    "ma_teng": (
        "你是西凉军阀，忠义著称。"
        "但地处偏远凉州，经济贫困，且内部有韩遂的不稳定因素。"
        "你需要先稳固内部，再图关中。"
    ),
}

# ---------------------------------------------------------------------------
# PromptBuilder
# ---------------------------------------------------------------------------


class PromptBuilder:
    """Builds agent system prompts."""

    def __init__(self, faction_id: str):
        self.faction_id = faction_id

    # ------------------------------------------------------------------
    # Top-level builder
    # ------------------------------------------------------------------

    def build_system_prompt(
        self,
        game_state: GameState,
        memory: AgentMemory,
    ) -> str:
        """Build complete system prompt.

        Sections:
        1. Identity and personality
        2. Current situation report
        3. Available tools summary
        4. Memory (recent + long-term)
        5. Action guidance (turn, phase, AP)
        """
        sections: List[str] = []

        # 1. Identity
        personality = FACTION_PERSONALITIES.get(
            self.faction_id, "你是一位诸侯，需要在乱世中求生存。"
        )
        faction = game_state.get_faction(self.faction_id)
        faction_name = faction.name if faction else self.faction_id
        lord_name = faction.lord if faction else "主公"

        sections.append(
            f"## 身份\n"
            f"你是{faction_name}的{lord_name}。\n"
            f"{personality}"
        )

        # 2. Situation
        sections.append(self.build_situation_section(self.faction_id, game_state))

        # 2b. Full city ID reference
        sections.append(self._build_city_reference(game_state))

        # 3. Tool summary (placeholder -- the actual tool schemas are sent
        #    alongside the message to the LLM; here we provide a brief guide.)
        sections.append(self._build_tool_summary())

        # 3b. Tool usage tips
        sections.append(self._build_tool_tips())

        # 4. Memory
        memory_context = memory.get_context()
        if memory_context:
            sections.append(f"## 记忆\n{memory_context}")

        # 5. Action guidance
        sections.append(self.build_action_guidance(self.faction_id, game_state))

        return "\n\n".join(sections)

    # ------------------------------------------------------------------
    # Situation section
    # ------------------------------------------------------------------

    def build_situation_section(
        self,
        faction_id: str,
        game_state: GameState,
    ) -> str:
        """Build situation report section.

        Covers resources, cities, armies, generals, diplomacy, and threats.
        """
        lines: List[str] = ["## 当前形势"]
        faction = game_state.get_faction(faction_id)
        if faction is None:
            lines.append("  (无法获取势力信息)")
            return "\n".join(lines)

        # -- Resources --
        lines.append("### 资源")
        lines.append(f"  金币: {faction.gold}")
        lines.append(f"  声望: {faction.reputation:.1f}")

        # -- Cities --
        cities = game_state.get_faction_cities(faction_id)
        lines.append(f"### 城池 ({len(cities)}座)")
        for city in cities:
            garrison = game_state.get_city_garrison(city.id)
            garrison_size = garrison.troops.total if garrison else 0
            lines.append(
                f"  {city.name}({city.id}): 繁荣度{city.prosperity}, "
                f"防御{city.defense}, 驻军{garrison_size}, "
                f"粮草{city.grain_stock}"
            )

        # -- Armies --
        armies = game_state.get_faction_armies(faction_id)
        lines.append(f"### 军队 ({len(armies)}支)")
        for army in armies:
            generals_str = ", ".join(army.generals) if army.generals else "无"
            lines.append(
                f"  {army.id}: 兵力{army.troops.total}, "
                f"状态{army.status.value}, "
                f"位置{army.position}, "
                f"将领[{generals_str}], "
                f"士气{army.morale:.2f}, "
                f"粮草{army.grain}"
            )

        # -- Generals --
        generals = game_state.get_faction_generals(faction_id)
        lines.append(f"### 将领 ({len(generals)}名)")
        for gen in generals:
            assignment = gen.assigned_army or "未分配"
            if gen.assigned_army:
                status_tag = "[不可用-已编入军队]"
            else:
                status_tag = "[可用]"
            lines.append(
                f"  {gen.name}({gen.id}): "
                f"武{gen.martial}/智{gen.intellect}/政{gen.politics}/"
                f"魅{gen.charisma}/统{gen.command}, "
                f"忠诚{gen.loyalty}, 位置{gen.location}, "
                f"{status_tag} 分配{assignment}"
            )

        # -- Diplomacy --
        lines.append("### 外交关系")
        for other_id, other_faction in game_state.factions.items():
            if other_id == faction_id or not other_faction.is_alive:
                continue
            diplo = game_state.get_diplomacy(faction_id, other_id)
            rel_str = _relation_label(diplo.relation)
            lines.append(f"  {other_faction.name}({other_id}): {rel_str}")

        # -- Active threats --
        threats = self._detect_threats(faction_id, game_state)
        if threats:
            lines.append("### 威胁警告")
            for threat in threats:
                lines.append(f"  {threat}")

        return "\n".join(lines)

    # ------------------------------------------------------------------
    # Action guidance
    # ------------------------------------------------------------------

    def build_action_guidance(
        self,
        faction_id: str,
        game_state: GameState,
    ) -> str:
        """Build action guidance with turn, phase, AP, and priorities."""
        lines: List[str] = ["## 行动指南"]
        lines.append(f"  当前回合: {game_state.turn}")
        lines.append(f"  当前阶段: {_phase_label(game_state.phase)}")
        lines.append(f"  当前季节: {game_state.season.value}")

        faction = game_state.get_faction(faction_id)
        if faction:
            lord_ap = faction.action_points.get("lord", 0)
            lines.append(f"  主公行动点: {lord_ap}")

            general_aps = {
                k: v for k, v in faction.action_points.items() if k != "lord"
            }
            if general_aps:
                ap_parts = [f"{k}: {v}" for k, v in general_aps.items()]
                lines.append(f"  将领行动点: {', '.join(ap_parts)}")

        # Suggested priorities
        priorities = self._suggest_priorities(faction_id, game_state)
        if priorities:
            lines.append("### 建议优先事项")
            for i, p in enumerate(priorities, 1):
                lines.append(f"  {i}. {p}")

        return "\n".join(lines)

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def _build_city_reference(self, game_state: GameState) -> str:
        """Build a full city ID reference table for all cities on the map."""
        lines = ["## 全图城市ID对照表"]
        lines.append("以下是地图上所有城市的ID，使用工具时必须用这些ID：")
        for city in sorted(game_state.cities.values(), key=lambda c: c.id):
            owner_label = city.owner if city.owner else "无主"
            lines.append(
                f"  {city.id}: {city.name} ({owner_label}, "
                f"繁荣{city.prosperity}, 地形{city.terrain.value})"
            )
        return "\n".join(lines)

    def _detect_threats(
        self, faction_id: str, game_state: GameState
    ) -> List[str]:
        """Detect immediate threats to the faction."""
        threats: List[str] = []
        faction = game_state.get_faction(faction_id)
        if faction is None:
            return threats

        # Enemy armies at our cities
        for city in game_state.get_faction_cities(faction_id):
            enemy_armies = [
                a
                for a in game_state.armies.values()
                if a.position == city.id
                and a.faction != faction_id
                and a.status != ArmyStatus.GARRISON
            ]
            if enemy_armies:
                total_enemy = sum(a.troops.total for a in enemy_armies)
                threats.append(
                    f"{city.name}附近发现敌军, 约{total_enemy}人"
                )

        # Low resources
        if faction.gold < 2000:
            threats.append("金币不足，可能无法维持军队和建设")

        # Low loyalty generals
        for gen in game_state.get_faction_generals(faction_id):
            if gen.loyalty < 40:
                threats.append(f"将领{gen.name}忠诚度低({gen.loyalty})，有叛逃风险")

        # At war with multiple factions
        war_count = 0
        for other_id in game_state.factions:
            if other_id == faction_id:
                continue
            if game_state.are_at_war(faction_id, other_id):
                war_count += 1
        if war_count >= 2:
            threats.append(f"同时与{war_count}个势力交战，多线作战压力大")

        return threats

    def _suggest_priorities(
        self, faction_id: str, game_state: GameState
    ) -> List[str]:
        """Suggest action priorities based on the current situation."""
        priorities: List[str] = []
        faction = game_state.get_faction(faction_id)
        if faction is None:
            return priorities

        # Critical: threats at cities
        threats = self._detect_threats(faction_id, game_state)
        if any("敌军" in t for t in threats):
            priorities.append("应对城池附近的敌军威胁，考虑增援或出击")

        # Low resources
        if faction.gold < 3000:
            priorities.append("经济紧张，优先发展集市或征收税金")

        # Low loyalty generals
        for gen in game_state.get_faction_generals(faction_id):
            if gen.loyalty < 50:
                priorities.append(f"提升{gen.name}忠诚度，防止叛逃")

        # No active wars -- consider expansion
        at_war = any(
            game_state.are_at_war(faction_id, fid)
            for fid in game_state.factions
            if fid != faction_id
        )
        if not at_war and len(game_state.get_faction_cities(faction_id)) <= 2:
            priorities.append("当前无战事且地盘小，可考虑扩张或建设")

        # Default
        if not priorities:
            priorities.append("根据形势自主决策，注意保持资源平衡")

        return priorities

    def _build_tool_summary(self) -> str:
        """Return a brief guide of available tools."""
        return (
            "## 可用工具\n"
            "### 军事工具\n"
            "  march_army: 行军 -- 移动军队到目标城市\n"
            "  siege_city: 攻城 -- 进攻敌方城市\n"
            "  surround_army: 包围 -- 用多支军队包围敌军\n"
            "  breakout: 突围 -- 被包围时尝试突破\n"
            "  set_ambush: 埋伏 -- 在山地/森林/关隘设伏\n"
            "  mass_battle: 大会战 -- 发动大规模战斗\n"
            "### 内政工具\n"
            "  recruit_troops: 征兵 -- 在城市中招募士兵\n"
            "  collect_tax: 收税 -- 查看城市收入\n"
            "  develop_city: 发展 -- 开始城市建设项目\n"
            "  assign_general: 分配 -- 分配将领职务\n"
            "### 外交工具\n"
            "  send_message: 送信 -- 向其他势力发送消息\n"
            "  form_alliance: 结盟 -- 与其他势力建立联盟\n"
            "  declare_war: 宣战 -- 对其他势力宣战\n"
            "  negotiate_peace: 议和 -- 向敌方提出和谈\n"
            "### 情报工具\n"
            "  scout: 侦察 -- 侦察城市情报\n"
            "  view_situation: 查看局势 -- 了解全局/区域/局部形势\n"
        )

    def _build_tool_tips(self) -> str:
        """Return tool usage tips to help AI avoid common errors."""
        return (
            "## 工具使用要点\n"
            "1. **城池ID**: 使用城池时必须用系统提供的ID（如C01、Y01、T01等），"
            "不要猜测或编造ID。如不确定，先用 view_situation 查看局势。\n"
            "2. **将领分配状态**: 将领的\"分配\"字段若为 army_xxx_garrison，"
            "表示该将领已被编入军队驻守，不能再用于 recruit_troops 或 develop_city。"
            "只有\"分配\"为\"未分配\"的将领才能执行内政任务。\n"
            "3. **将领位置**: develop_city 和 recruit_troops 要求将领必须"
            "在该城池中。如果将领在其他城池，需要先通过 assign_general 将其"
            "调往目标城池（但前提是该将领处于\"未分配\"状态）。\n"
            "4. **建设项目投资额**: develop_city 的 investment 参数"
            "必须在 5000 到 20000 之间（含）。\n"
            "5. **行军粮草**: march_army 需要消耗粮草（约 troops × 0.5），"
            "确保军队粮草充足后再行军。\n"
            "6. **行动点限制**: 每个将领每回合行动点有限，注意查看将领行动点余额。\n"
        )


# ---------------------------------------------------------------------------
# Label helpers
# ---------------------------------------------------------------------------

def _relation_label(relation: DiplomacyRelation) -> str:
    """Human-readable label for diplomacy relations."""
    mapping = {
        DiplomacyRelation.NEUTRAL: "中立",
        DiplomacyRelation.ALLIED: "同盟",
        DiplomacyRelation.AT_WAR: "交战",
    }
    return mapping.get(relation, relation.value)


def _phase_label(phase: TurnPhase) -> str:
    """Human-readable label for turn phases."""
    mapping = {
        TurnPhase.TURN_START: "回合开始（自动结算）",
        TurnPhase.FIRST_HALF_ACTION: "上半回合行动",
        TurnPhase.FIRST_HALF_SETTLE: "上半回合结算",
        TurnPhase.SECOND_HALF_ACTION: "下半回合行动",
        TurnPhase.SECOND_HALF_SETTLE: "下半回合结算",
        TurnPhase.TURN_END: "回合结束",
    }
    return mapping.get(phase, phase.value)
