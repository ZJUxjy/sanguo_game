import { useState, useEffect } from "react";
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
    backgroundColor: "#0f0f1a",
    color: "#E2E8F0",
    fontFamily:
      '-apple-system, BlinkMacSystemFont, "Segoe UI", "PingFang SC", "Microsoft YaHei", sans-serif',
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
    borderLeft: "1px solid #2d2d44",
    backgroundColor: "#0f0f1a",
  },
  overlay: {
    position: "fixed",
    top: 0,
    left: 0,
    right: 0,
    bottom: 0,
    backgroundColor: "rgba(0,0,0,0.7)",
    display: "flex",
    justifyContent: "center",
    alignItems: "center",
    zIndex: 1000,
  },
  overlayBox: {
    backgroundColor: "#1a1a2e",
    border: "2px solid #F59E0B",
    borderRadius: "12px",
    padding: "32px 48px",
    textAlign: "center",
  },
  overlayTitle: {
    fontSize: "28px",
    fontWeight: 700,
    color: "#F59E0B",
    marginBottom: "12px",
  },
  overlayText: {
    fontSize: "18px",
    color: "#E2E8F0",
  },
};
