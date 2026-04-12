import type { BattleRecord } from "../types";
import { getFactionColor, getFactionName } from "../utils/colors";

const BATTLE_TYPE_CN: Record<string, string> = {
  encounter: "遭遇战",
  siege: "攻城战",
  mass_battle: "大会战",
  surround: "包围战",
  breakout: "突围战",
  ambush: "伏击战",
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
                borderLeftColor: isCapture ? "#EF4444" : "#3d3d5c",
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
                  {BATTLE_TYPE_CN[b.battle_type] ?? b.battle_type} · {b.location}
                </span>
                <span style={styles.turn}>第{b.turn}回合</span>
              </div>

              <div style={styles.itemResult}>
                <span
                  style={{
                    color: isAttackerWin(b.result) ? "#22C55E" : "#F59E0B",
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
    backgroundColor: "#1a1a2e",
    borderRadius: "8px",
    border: "1px solid #2d2d44",
    display: "flex",
    flexDirection: "column",
    maxHeight: "300px",
  },
  label: {
    fontSize: "13px",
    fontWeight: 600,
    color: "#94A3B8",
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
    color: "#64748B",
    fontSize: "12px",
    textAlign: "center",
    padding: "16px 0",
  },
  item: {
    padding: "8px 10px",
    marginBottom: "6px",
    backgroundColor: "#14142a",
    borderRadius: "4px",
    borderLeft: "1px solid #3d3d5c",
  },
  itemHeader: {
    fontSize: "12px",
    marginBottom: "3px",
  },
  vs: {
    color: "#64748B",
    fontSize: "10px",
  },
  itemDetail: {
    display: "flex",
    justifyContent: "space-between",
    fontSize: "10px",
    color: "#94A3B8",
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
    color: "#94A3B8",
  },
  captureBanner: {
    marginTop: "4px",
    fontSize: "10px",
    fontWeight: 700,
    color: "#EF4444",
    textAlign: "center",
    backgroundColor: "rgba(239,68,68,0.1)",
    padding: "2px 4px",
    borderRadius: "2px",
  },
};
