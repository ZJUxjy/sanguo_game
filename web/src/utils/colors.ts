/** Faction color mapping - matches map_layout.json */

export const FACTION_COLORS: Record<string, string> = {
  cao_cao: "#3B82F6",
  yuan_shao: "#22C55E",
  lv_bu: "#EF4444",
  yuan_shu: "#A855F7",
  sun_ce: "#F97316",
  liu_bei: "#EAB308",
  liu_biao: "#06B6D4",
  ma_teng: "#A16207",
};

export const FACTION_BG: Record<string, string> = {
  cao_cao: "#1E3A5F",
  yuan_shao: "#14532D",
  lv_bu: "#7F1D1D",
  yuan_shu: "#581C87",
  sun_ce: "#7C2D12",
  liu_bei: "#713F12",
  liu_biao: "#164E63",
  ma_teng: "#451A03",
};

export const FACTION_NAMES: Record<string, string> = {
  cao_cao: "曹操",
  yuan_shao: "袁绍",
  lv_bu: "吕布",
  yuan_shu: "袁术",
  sun_ce: "孙策",
  liu_bei: "刘备",
  liu_biao: "刘表",
  ma_teng: "马腾",
};

export const NEUTRAL_COLOR = "#6B7280";

export function getFactionColor(factionId: string | null | undefined): string {
  if (!factionId) return NEUTRAL_COLOR;
  return FACTION_COLORS[factionId] ?? NEUTRAL_COLOR;
}

export function getFactionBg(factionId: string | null | undefined): string {
  if (!factionId) return "#374151";
  return FACTION_BG[factionId] ?? "#374151";
}

export function getFactionName(factionId: string | null | undefined): string {
  if (!factionId) return "无主";
  return FACTION_NAMES[factionId] ?? factionId;
}
