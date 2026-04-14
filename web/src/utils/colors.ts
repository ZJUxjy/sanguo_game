/** Faction color mapping - ancient Chinese style palette */
export const FACTION_COLORS: Record<string, string> = {
  cao_cao: "#4A7DC2",   // 魏蓝 - 从 #3B82F6 降低饱和度
  yuan_shao: "#3D9B5C",  // 绍绿 - 从 #22C55E 降低饱和度
  lv_bu: "#D44A3A",      // 布红 - 从 #EF4444 降低饱和度
  yuan_shu: "#9B6BC4",   // 术紫 - 从 #A855F7 降低饱和度
  sun_ce: "#E07830",     // 策橙 - 从 #F97316 降低饱和度
  liu_bei: "#C9A832",    // 备黄 - 从 #EAB308 降低饱和度
  liu_biao: "#2BA0B5",   // 表青 - 从 #06B6D4 降低饱和度
  ma_teng: "#B8864A",    // 腾褐 - 从 #A16207 提亮暖化
};

export const FACTION_BG: Record<string, string> = {
  cao_cao: "#1A2D4A",
  yuan_shao: "#1A3D2A",
  lv_bu: "#4A1D1D",
  yuan_shu: "#3D1D4A",
  sun_ce: "#4A2D1A",
  liu_bei: "#4A3D1A",
  liu_biao: "#1A3D4A",
  ma_teng: "#4A351A",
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

/** 全局主题色常量 */
export const THEME = {
  // 背景 — 从冷蓝改为墨色系
  bgPrimary: "#0d0d15",       // 主背景（最深）
  bgSecondary: "#141420",     // 次级背景（面板）
  bgTertiary: "#1a1a2e",     // 三级背景（header等）
  bgHover: "#22223a",        // 悬浮态

  // 边框
  border: "#2a2a40",         // 默认边框
  borderLight: "#333350",    // 亮边框
  borderAccent: "#4a4a65",   // 强调边框

  // 文字
  textPrimary: "#E8E4DC",    // 主文字（米白色，非纯白）
  textSecondary: "#A09A8C",  // 次文字（灰褐色）
  textMuted: "#6B655A",      // 弱文字

  // 强调色
  accentGold: "#C9A84E",     // 金色（标题/重要元素）
  accentRed: "#C94A3A",      // 朱红（危险/战斗）
  accentGreen: "#4A9B5C",    // 翠绿（存活/成功）
  accentBlue: "#4A7DB8",     // 靛蓝（信息）

  // 地图专用
  mapBg: "#12121e",          // 地图底色
  mapGrid: "#1e1e30",        // 网格线色
  cityNeutral: "#5A5A6A",    // 中立城池
} as const;

export const NEUTRAL_COLOR = THEME.cityNeutral;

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
