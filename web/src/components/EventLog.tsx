import type { BattleRecord } from "../types";
import { getFactionName } from "../utils/colors";

interface Props {
  battles: BattleRecord[];
  factions: { id: string; is_alive: boolean; name: string }[];
}

export default function EventLog({ battles, factions }: Props) {
  // Build event items from battle records and faction eliminations
  const events: { turn: number; text: string; type: string }[] = [];

  // Add battle events
  for (const b of battles) {
    const attacker = getFactionName(b.attacker);
    const defender = getFactionName(b.defender);
    if (b.city_captured) {
      events.push({
        turn: b.turn,
        text: `${attacker} 攻占了 ${b.location}，击败 ${defender}`,
        type: "capture",
      });
    }
  }

  // Detect eliminations: if a faction had cities in a previous turn but now is dead,
  // we find the last battle involving them
  const eliminated = factions.filter((f) => !f.is_alive);
  for (const f of eliminated) {
    const lastBattle = [...battles]
      .reverse()
      .find((b) => b.attacker === f.id || b.defender === f.id);
    events.push({
      turn: lastBattle?.turn ?? 0,
      text: `${f.name} 势力灭亡!`,
      type: "elimination",
    });
  }

  // Sort by turn descending
  events.sort((a, b) => b.turn - a.turn);

  if (events.length === 0) {
    return (
      <div style={styles.container}>
        <div style={styles.label}>事件</div>
        <div style={styles.empty}>暂无事件</div>
      </div>
    );
  }

  return (
    <div style={styles.container}>
      <div style={styles.label}>事件</div>
      <div style={styles.list}>
        {events.map((ev, i) => (
          <div
            key={`event-${i}`}
            style={{
              ...styles.item,
              borderLeftColor:
                ev.type === "elimination"
                  ? "#EF4444"
                  : ev.type === "capture"
                  ? "#F59E0B"
                  : "#3d3d5c",
            }}
          >
            <span style={styles.turnBadge}>第{ev.turn}回合</span>
            <span style={styles.text}>{ev.text}</span>
          </div>
        ))}
      </div>
    </div>
  );
}

const styles: Record<string, React.CSSProperties> = {
  container: {
    padding: "12px",
    backgroundColor: "#1a1a2e",
    borderRadius: "8px",
    border: "1px solid #2d2d44",
    display: "flex",
    flexDirection: "column",
    maxHeight: "200px",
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
  },
  empty: {
    color: "#64748B",
    fontSize: "12px",
    textAlign: "center",
    padding: "12px 0",
  },
  item: {
    display: "flex",
    alignItems: "baseline",
    gap: "8px",
    padding: "5px 8px",
    marginBottom: "4px",
    fontSize: "11px",
    color: "#CBD5E1",
    borderLeft: "2px solid #3d3d5c",
    backgroundColor: "#14142a",
    borderRadius: "2px",
  },
  turnBadge: {
    fontSize: "9px",
    color: "#94A3B8",
    backgroundColor: "#2d2d44",
    padding: "1px 5px",
    borderRadius: "3px",
    flexShrink: 0,
  },
  text: {
    lineHeight: "1.4",
  },
};
