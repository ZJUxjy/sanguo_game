"""
sanguo_game.tools -- Tool registry for all agent actions.

Provides ``get_all_tool_classes()`` which returns the complete list of
tool classes available in the game, avoiding duplicated import lists
across agent and API modules.
"""


def get_all_tool_classes():
    """Return a list of all tool classes in the game.

    Imports are done locally to avoid circular imports at module level.
    """
    from sanguo_game.tools.military import MarchArmyTool, SiegeCityTool, SurroundArmyTool, BreakoutTool, SetAmbushTool, MassBattleTool
    from sanguo_game.tools.domestic import RecruitTroopsTool, CollectTaxTool, DevelopCityTool, AssignGeneralTool
    from sanguo_game.tools.diplomacy import SendMessageTool, FormAllianceTool, DeclareWarTool, NegotiatePeaceTool
    from sanguo_game.tools.intelligence import ScoutTool, ViewSituationTool

    return [
        MarchArmyTool, SiegeCityTool, SurroundArmyTool, BreakoutTool, SetAmbushTool, MassBattleTool,
        RecruitTroopsTool, CollectTaxTool, DevelopCityTool, AssignGeneralTool,
        SendMessageTool, FormAllianceTool, DeclareWarTool, NegotiatePeaceTool,
        ScoutTool, ViewSituationTool,
    ]
