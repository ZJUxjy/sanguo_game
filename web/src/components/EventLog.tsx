import type { BattleRecord } from "../types";
import { getFactionName, THEME } from "../utils/colors";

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
                  ? THEME.accentRed
                  : ev.type === "capture"
                  ? THEME.accentGold
                  : THEME.border,
            }}
          >
            <span style={styles.turnBadge}>第{ev.turn}回合</span>
            <span style={styles.eventText}>{ev.text}</span>
          </div>
        ))}
      </div>
    </div>
  );
}

const styles: Record<string, React.CSSProperties> = {
  container: {
    padding: "12px",
    backgroundColor: THEME.bgSecondary,
    borderRadius: "8px",
    border: `1px solid ${THEME.border}`,
    display: "flex",
    flexDirection: "column",
    maxHeight: "220px",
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
    fontSize: "12px",
    color: THEME.textSecondary,
    display: "flex",
    alignItems: "center",
    gap: "8px",
    borderLeft: `3px solid ${THEME.border}`,
  },
  turnBadge: {
    fontSize: "9px",
    color: THEME.textMuted,
    backgroundColor: THEME.bgHover,
    padding: "1px 6px",
    borderRadius: "8px",
    whiteSpace: "nowrap",
    flexShrink: 0,
  },
  eventText: {
    flex: 1,
    color: THEME.textSecondary,
  },
};
