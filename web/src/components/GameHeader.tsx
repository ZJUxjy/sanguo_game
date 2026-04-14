import type { GameStatus } from "../types";
import { THEME } from "../utils/colors";

const SEASON_MAP: Record<string, string> = {
  spring: "春",
  summer: "夏",
  autumn: "秋",
  winter: "冬",
};

const SEASON_ICONS: Record<string, string> = {
  spring: "\u{1F33D}",       // 🌾
  summer: "\u{2600}\ufe0f",  // ☀️
  autumn: "\u{1F342}",       // 🍂
  winter: "\u{2744}\ufe0f",   // ❄️
};

interface Props {
  status: GameStatus | null;
  season: string | null;
  connected: boolean;
}

export default function GameHeader({ status, season: seasonStr, connected }: Props) {
  const season = seasonStr ? SEASON_MAP[seasonStr] ?? seasonStr : "";
  const seasonIcon = seasonStr ? SEASON_ICONS[seasonStr] ?? "" : "";

  function getStatusText(): string {
    if (!status) return "等待连接...";
    if (status.game_over) return "游戏结束";
    if (status.paused) return "已暂停";
    if (status.running) return "运行中";
    return "未开始";
  }

  function getStatusColor(): string {
    if (!status) return "#9CA3AF";
    if (status.game_over) return "#EF4444";
    if (status.paused) return "#F59E0B";
    if (status.running) return "#22C55E";
    return "#9CA3AF";
  }

  return (
    <header style={styles.header}>
      <div style={styles.title}>三国争霸</div>

      <div style={styles.infoGroup}>
        <div style={styles.infoItem}>
          <span style={styles.label}>回合</span>
          <span style={styles.value}>
            {status ? `${status.turn} / ${status.max_turns}` : "--"}
          </span>
        </div>

        <div style={styles.infoItem}>
          <span style={styles.label}>季节</span>
          <span style={styles.value}>{seasonIcon} {season || "--"}</span>
        </div>

        <div style={styles.infoItem}>
          <span style={styles.label}>状态</span>
          <span style={{ ...styles.value, color: getStatusColor() }}>
            {getStatusText()}
          </span>
        </div>

        <div style={styles.infoItem}>
          <span style={styles.label}>速度</span>
          <span style={styles.value}>{status?.speed ?? "--"}x</span>
        </div>
      </div>

      <div style={styles.connection}>
        <span
          style={{
            ...styles.dot,
            backgroundColor: connected ? THEME.accentGreen : THEME.accentRed,
          }}
        />
        <span style={styles.connText}>
          {connected ? "已连接" : "未连接"}
        </span>
      </div>
    </header>
  );
}

const styles: Record<string, React.CSSProperties> = {
  header: {
    display: "flex",
    alignItems: "center",
    justifyContent: "space-between",
    padding: "12px 24px",
    backgroundColor: THEME.bgTertiary,
    borderBottom: `1px solid ${THEME.border}`,
    boxShadow: `0 1px 0 ${THEME.accentGold}`,
  },
  title: {
    fontSize: "24px",
    fontWeight: 700,
    color: THEME.accentGold,
    letterSpacing: "6px",
  },
  infoGroup: {
    display: "flex",
    gap: "32px",
  },
  infoItem: {
    display: "flex",
    flexDirection: "column",
    alignItems: "center",
  },
  label: {
    fontSize: "10px",
    color: THEME.textMuted,
    textTransform: "uppercase",
    letterSpacing: "1px",
  },
  value: {
    fontSize: "15px",
    fontWeight: 600,
    color: THEME.textPrimary,
    marginTop: "2px",
  },
  connection: {
    display: "flex",
    alignItems: "center",
    gap: "6px",
  },
  dot: {
    width: "8px",
    height: "8px",
    borderRadius: "50%",
  },
  connText: {
    fontSize: "12px",
    color: THEME.textMuted,
  },
};
