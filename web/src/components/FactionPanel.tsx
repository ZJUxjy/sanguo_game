import { useState, useMemo } from "react";
import type { FactionInfo } from "../types";
import { getFactionColor, getFactionName, THEME } from "../utils/colors";

interface Props {
  factions: FactionInfo[];
}

export default function FactionPanel({ factions }: Props) {
  const sorted = useMemo(() => [...factions].sort((a, b) => b.score - a.score), [factions]);
  const [expanded, setExpanded] = useState<string | null>(null);

  return (
    <div style={styles.container}>
      <div style={styles.label}>势力总览</div>
      <table style={styles.table}>
        <thead>
          <tr>
            <th style={styles.th}></th>
            <th style={styles.th}>势力</th>
            <th style={styles.th}>状态</th>
            <th style={styles.th}>金钱</th>
            <th style={styles.th}>声望</th>
            <th style={styles.th}>城/将</th>
            <th style={styles.th}>兵力</th>
            <th style={styles.th}>分数</th>
          </tr>
        </thead>
        <tbody>
          {sorted.map((f) => {
            const color = getFactionColor(f.id);
            const name = getFactionName(f.id);
            const eliminated = !f.is_alive;
            const isExpanded = expanded === f.id;

            return (
              <tbody key={f.id}>
                <tr
                  style={{
                    ...styles.row,
                    opacity: eliminated ? 0.4 : 1,
                    cursor: "pointer",
                  }}
                  onClick={() =>
                    setExpanded(isExpanded ? null : f.id)
                  }
                >
                  <td style={styles.td}>
                    <span
                      style={{
                        ...styles.swatch,
                        backgroundColor: color,
                      }}
                    />
                  </td>
                  <td
                    style={{
                      ...styles.td,
                      ...styles.nameCell,
                      color: eliminated ? THEME.textMuted : color,
                    }}
                  >
                    {name}
                  </td>
                  <td style={styles.td}>
                    {eliminated ? (
                      <span style={styles.dead}>灭亡</span>
                    ) : (
                      <span style={styles.alive}>存活</span>
                    )}
                  </td>
                  <td style={styles.td}>{formatNumber(f.gold)}</td>
                  <td style={styles.td}>
                    <div style={styles.barContainer}>
                      <div
                        style={{
                          ...styles.bar,
                          width: `${Math.min(f.reputation, 100)}%`,
                          backgroundColor: color,
                        }}
                      />
                      <span style={styles.barText}>
                        {Math.round(f.reputation)}
                      </span>
                    </div>
                  </td>
                  <td style={styles.td}>
                    {f.cities}/{f.generals}
                  </td>
                  <td style={styles.td}>{formatNumber(f.total_troops)}</td>
                  <td style={{ ...styles.td, fontWeight: 700 }}>{f.score}</td>
                </tr>
                {isExpanded && f.generals_detail.length > 0 && (
                  <tr>
                    <td colSpan={8} style={styles.detailCell}>
                      <div style={styles.generalList}>
                        {f.generals_detail.map((g) => (
                          <div key={g.id} style={styles.generalItem}>
                            <span
                              style={{
                                ...styles.generalType,
                                color:
                                  g.type === "主公"
                                    ? THEME.accentGold
                                    : g.type === "武将"
                                      ? THEME.accentRed
                                      : THEME.accentBlue,
                              }}
                            >
                              [{g.type}]
                            </span>
                            <span style={styles.generalName}>{g.name}</span>
                            <span style={styles.generalStats}>
                              武{g.martial} 智{g.intellect} 统{g.command}
                            </span>
                          </div>
                        ))}
                      </div>
                    </td>
                  </tr>
                )}
              </tbody>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

function formatNumber(n: number): string {
  if (n >= 10000) return `${(n / 10000).toFixed(1)}万`;
  if (n >= 1000) return `${(n / 1000).toFixed(1)}k`;
  return String(n);
}

const styles: Record<string, React.CSSProperties> = {
  container: {
    padding: "12px",
    backgroundColor: THEME.bgSecondary,
    borderRadius: "8px",
    border: `1px solid ${THEME.border}`,
  },
  label: {
    fontSize: "13px",
    fontWeight: 600,
    color: THEME.textMuted,
    marginBottom: "10px",
    textTransform: "uppercase",
    letterSpacing: "1px",
  },
  table: {
    width: "100%",
    borderCollapse: "collapse",
    fontSize: "12px",
  },
  th: {
    textAlign: "left",
    padding: "4px 6px",
    color: THEME.textMuted,
    fontSize: "10px",
    fontWeight: 600,
    textTransform: "uppercase",
    letterSpacing: "0.5px",
    borderBottom: `1px solid ${THEME.border}`,
  },
  row: {
    borderBottom: "1px solid #1a1a30",
  },
  td: {
    padding: "6px 6px",
    color: THEME.textSecondary,
    whiteSpace: "nowrap",
  },
  swatch: {
    display: "inline-block",
    width: "10px",
    height: "10px",
    borderRadius: "2px",
  },
  nameCell: {
    fontWeight: 600,
  },
  alive: {
    color: THEME.accentGreen,
    fontSize: "11px",
  },
  dead: {
    color: THEME.accentRed,
    fontSize: "11px",
  },
  barContainer: {
    position: "relative",
    width: "50px",
    height: "12px",
    backgroundColor: THEME.bgDark,
    borderRadius: "2px",
    overflow: "hidden",
  },
  bar: {
    position: "absolute",
    top: 0,
    left: 0,
    height: "100%",
    borderRadius: "2px",
    transition: "width 0.3s ease",
  },
  barText: {
    position: "relative",
    zIndex: 1,
    fontSize: "9px",
    color: THEME.textPrimary,
    lineHeight: "12px",
    paddingLeft: "4px",
  },
  detailCell: {
    padding: "6px 10px 8px",
    backgroundColor: THEME.bgDark,
    borderBottom: `1px solid ${THEME.border}`,
  },
  generalList: {
    display: "flex",
    flexDirection: "column",
    gap: "3px",
  },
  generalItem: {
    display: "flex",
    alignItems: "center",
    gap: "4px",
    fontSize: "11px",
  },
  generalType: {
    fontSize: "9px",
    fontWeight: 600,
    minWidth: "32px",
  },
  generalName: {
    color: THEME.textPrimary,
    fontWeight: 500,
    minWidth: "40px",
  },
  generalStats: {
    color: THEME.textMuted,
    fontSize: "10px",
  },
};
