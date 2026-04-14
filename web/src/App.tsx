import { useState, useEffect } from "react";
import { THEME } from "./utils/colors";
import { useGameState } from "./hooks/useGameState";
import { getMapLayout } from "./api/client";
import type { MapLayout } from "./types";
import GameHeader from "./components/GameHeader";
import MapView from "./components/MapView";
import FactionPanel from "./components/FactionPanel";
import BattleFeed from "./components/BattleFeed";
import EventLog from "./components/EventLog";
import TurnControls from "./components/TurnControls";

export default function App() {
  const { status, mapState, factions, battles, connected, victory } =
    useGameState();
  const [layout, setLayout] = useState<MapLayout | null>(null);

  useEffect(() => {
    getMapLayout()
      .then(setLayout)
      .catch((err) => console.error("Failed to load map layout:", err));
  }, []);

  return (
    <div style={styles.root}>
      <GameHeader status={status} season={mapState?.season ?? null} connected={connected} />

      <div style={styles.body}>
        {/* Main map area */}
        <div style={styles.center}>
          <MapView mapState={mapState} layout={layout} battles={battles} />
        </div>

        {/* Right sidebar */}
        <div style={styles.sidebar}>
          <TurnControls status={status} />
          <FactionPanel factions={factions} />
          <BattleFeed battles={battles} />
          <EventLog battles={battles} factions={factions} />
        </div>
      </div>

      {/* Victory overlay */}
      {victory && (
        <div style={styles.overlay}>
          <div style={styles.overlayBox}>
            <div style={styles.overlayTitle}>游戏结束</div>
            <div style={styles.overlayText}>{victory}</div>
          </div>
        </div>
      )}
    </div>
  );
}

const styles: Record<string, React.CSSProperties> = {
  root: {
    display: "flex",
    flexDirection: "column",
    height: "100vh",
    backgroundColor: THEME.bgPrimary,
    color: THEME.textPrimary,
    fontFamily:
      '"PingFang SC", "Microsoft YaHei", "Hiragino Sans GB", sans-serif',
    overflow: "hidden",
  },
  body: {
    display: "flex",
    flex: 1,
    overflow: "hidden",
  },
  center: {
    flex: 1,
    display: "flex",
    justifyContent: "center",
    alignItems: "center",
    overflow: "hidden",
  },
  sidebar: {
    width: "380px",
    display: "flex",
    flexDirection: "column",
    gap: "12px",
    padding: "12px",
    overflowY: "auto",
    borderLeft: `1px solid ${THEME.border}`,
    backgroundColor: THEME.bgPrimary,
  },
  overlay: {
    position: "fixed",
    top: 0, left: 0, right: 0, bottom: 0,
    backgroundColor: "rgba(10, 10, 18, 0.85)",
    backdropFilter: "blur(8px)",
    WebkitBackdropFilter: "blur(8px)",
    display: "flex",
    justifyContent: "center",
    alignItems: "center",
    zIndex: 1000,
  },
  overlayBox: {
    backgroundColor: THEME.bgSecondary,
    border: `2px solid ${THEME.accentGold}`,
    borderRadius: "12px",
    padding: "40px 56px",
    textAlign: "center",
    boxShadow: `0 0 40px rgba(201, 168, 78, 0.15), 0 8px 32px rgba(0,0,0,0.5)`,
  },
  overlayTitle: {
    fontSize: "28px",
    fontWeight: 700,
    color: THEME.accentGold,
    marginBottom: "12px",
    letterSpacing: "6px",
  },
  overlayText: {
    fontSize: "18px",
    color: THEME.textSecondary,
  },
};
