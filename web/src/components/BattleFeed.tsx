import type { BattleRecord } from "../types";
import { getFactionColor, getFactionName, THEME } from "../utils/colors";

const BATTLE_TYPE_CN: Record<string, string> = {
  encounter: "遭遇战",
  siege: "攻城战",
  mass_battle: "大会战",
  surround: "包围战",
  breakout: "突围战",
  ambush: "伏击战",
};

const BATTLE_ICONS: Record<string, string> = {
  encounter: "\u2694\ufe0f",   // ⚔️ 遭遇战
  siege: "\u{1F3EF}",         // 🏯 攻城战
  mass_battle: "\u{1F534}",   // 🔴 大会战
  surround: "\u{1F7E2}",      // 🟢 包围战
  breakout: "\u{1F6A1}",      // 🚡 突围战
  ambush: "\u{1F41B}",        // 🐛 伏击战
};

interface Props {
  battles: BattleRecord[];
}

export default function BattleFeed({ battles }: Props) {
  // Show newest first, max 50
  const recent = [...battles].reverse().slice(0, 50);

  if (recent.length === 0) {
    return (
      <div style={styles.container}>
        <div style={styles.label}>战报</div>
        <div style={styles.empty}>暂无战斗记录</div>
      </div>
    );
  }

  return (
    <div style={styles.container}>
      <div style={styles.label}>战报</div>
      <div style={styles.list}>
        {recent.map((b, i) => {
          const attackerColor = getFactionColor(b.attacker);
          const defenderColor = getFactionColor(b.defender);
          const isCapture = b.city_captured;

          return (
            <div
              key={`battle-${battles.length - i}`}
              style={{
                ...styles.item,
                borderLeftColor: isCapture ? THEME.accentRed : THEME.border,
                borderLeftWidth: isCapture ? "3px" : "1px",
              }}
            >
              <div style={styles.itemHeader}>
                <span style={{ color: attackerColor, fontWeight: 600 }}>
                  {getFactionName(b.attacker)}
                </span>
                <span style={styles.vs}> vs </span>
                <span style={{ color: defenderColor, fontWeight: 600 }}>
                  {getFactionName(b.defender)}
                </span>
              </div>

              <div style={styles.itemDetail}>
                <span style={styles.location}>
                  {BATTLE_ICONS[b.battle_type] || ""} {BATTLE_TYPE_CN[b.battle_type] ?? b.battle_type} · {b.location}
                </span>
                <span style={styles.turn}>第{b.turn}回合</span>
              </div>

              <div style={styles.itemResult}>
                <span
                  style={{
                    color: isAttackerWin(b.result) ? THEME.accentGreen : THEME.accentGold,
                  }}
                >
                  {resultText(b)}
                </span>
                <span style={styles.casualties}>
                  伤亡: {b.attacker_casualties}/{b.defender_casualties}
                </span>
              </div>

              {isCapture && (
                <div style={styles.captureBanner}>城池沦陷!</div>
              )}
            </div>
          );
        })}
      </div>
    </div>
  );
}

// Backend sends Chinese outcome strings:
// Attacker wins: 大胜, 小胜, 险胜, 惨胜
// Attacker loses: 战败, 溃败
function isAttackerWin(result: string): boolean {
  return ["大胜", "小胜", "险胜", "惨胜"].includes(result);
}

function resultText(b: BattleRecord): string {
  if (b.city_captured) return "攻占成功";
  if (isAttackerWin(b.result)) return "攻击方胜";
  return "防守方胜";
}

const styles: Record<string, React.CSSProperties> = {
  container: {
    padding: "12px",
    backgroundColor: THEME.bgSecondary,
    borderRadius: "8px",
    border: `1px solid ${THEME.border}`,
    display: "flex",
    flexDirection: "column",
    maxHeight: "300px",
  },
  label: {
    fontSize: "13px",
    fontWeight: 600,
    color: THEME.textMuted,
    marginBottom: "8px",
    textTransform: "uppercase",
    letterSpacing: "1px",
    flexShrink: 0,
  },
  list: {
    overflowY: "auto",
    flex: 1,
    paddingRight: "4px",
  },
  empty: {
    color: THEME.textMuted,
    fontSize: "12px",
    textAlign: "center",
    padding: "16px 0",
  },
  item: {
    padding: "8px 10px",
    marginBottom: "4px",
    backgroundColor: THEME.bgTertiary,
    borderRadius: "4px",
    borderLeft: `1px solid ${THEME.border}`,
    boxShadow: "0 1px 3px rgba(0,0,0,0.3)",
  },
  itemHeader: {
    fontSize: "12px",
    marginBottom: "3px",
  },
  vs: {
    color: THEME.textMuted,
    fontSize: "10px",
  },
  itemDetail: {
    display: "flex",
    justifyContent: "space-between",
    fontSize: "10px",
    color: THEME.textMuted,
    marginBottom: "2px",
  },
  location: {},
  turn: {},
  itemResult: {
    display: "flex",
    justifyContent: "space-between",
    fontSize: "11px",
  },
  casualties: {
    color: THEME.textMuted,
  },
  captureBanner: {
    marginTop: "4px",
    fontSize: "10px",
    fontWeight: 700,
    color: THEME.accentRed,
    textAlign: "center",
    backgroundColor: "rgba(201, 74, 58, 0.12)",
    padding: "2px 4px",
    borderRadius: "2px",
  },
};
