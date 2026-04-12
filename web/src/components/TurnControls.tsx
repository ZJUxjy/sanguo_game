import { startGame, pauseGame, stepGame, setSpeed } from "../api/client";
import type { GameStatus } from "../types";

interface Props {
  status: GameStatus | null;
}

export default function TurnControls({ status }: Props) {
  const handleStart = async () => {
    try {
      await startGame();
    } catch (e) {
      console.error("Failed to start game", e);
    }
  };

  const handlePause = async () => {
    try {
      await pauseGame();
    } catch (e) {
      console.error("Failed to pause game", e);
    }
  };

  const handleStep = async () => {
    try {
      await stepGame();
    } catch (e) {
      console.error("Failed to step game", e);
    }
  };

  const handleSpeed = async (newSpeed: number) => {
    try {
      // Invert: slider 1-10 (higher=faster) → backend delay 10s-1s (lower=faster)
      const delay = Math.max(0.5, 11 - newSpeed);
      await setSpeed(delay);
    } catch (e) {
      console.error("Failed to set speed", e);
    }
  };

  const isRunning = status?.running && !status?.paused;
  const isGameOver = status?.game_over ?? false;

  // Convert backend delay (seconds) back to slider position (1-10)
  const speedSlider = status ? Math.round(11 - status.speed) : 5;

  return (
    <div style={styles.container}>
      <div style={styles.label}>游戏控制</div>

      <div style={styles.buttonRow}>
        {!isRunning && !isGameOver && (
          <button
            style={{ ...styles.button, ...styles.startBtn }}
            onClick={handleStart}
          >
            开始
          </button>
        )}

        {isRunning && (
          <button
            style={{ ...styles.button, ...styles.pauseBtn }}
            onClick={handlePause}
          >
            暂停
          </button>
        )}

        {!isRunning && !isGameOver && (
          <button
            style={{ ...styles.button, ...styles.stepBtn }}
            onClick={handleStep}
          >
            单步
          </button>
        )}
      </div>

      <div style={styles.speedRow}>
        <span style={styles.speedLabel}>速度</span>
        <input
          type="range"
          min={1}
          max={10}
          value={speedSlider}
          onChange={(e) => handleSpeed(Number(e.target.value))}
          style={styles.slider}
          disabled={isGameOver}
        />
        <span style={styles.speedValue}>{speedSlider}x</span>
      </div>
    </div>
  );
}

const styles: Record<string, React.CSSProperties> = {
  container: {
    padding: "16px",
    backgroundColor: "#1a1a2e",
    borderRadius: "8px",
    border: "1px solid #2d2d44",
  },
  label: {
    fontSize: "13px",
    fontWeight: 600,
    color: "#94A3B8",
    marginBottom: "12px",
    textTransform: "uppercase",
    letterSpacing: "1px",
  },
  buttonRow: {
    display: "flex",
    gap: "8px",
    marginBottom: "12px",
  },
  button: {
    flex: 1,
    padding: "8px 12px",
    border: "none",
    borderRadius: "6px",
    fontSize: "13px",
    fontWeight: 600,
    cursor: "pointer",
    color: "#fff",
  },
  startBtn: {
    backgroundColor: "#22C55E",
  },
  pauseBtn: {
    backgroundColor: "#F59E0B",
  },
  stepBtn: {
    backgroundColor: "#3B82F6",
  },
  speedRow: {
    display: "flex",
    alignItems: "center",
    gap: "8px",
  },
  speedLabel: {
    fontSize: "12px",
    color: "#94A3B8",
    minWidth: "24px",
  },
  slider: {
    flex: 1,
    accentColor: "#3B82F6",
    height: "4px",
  },
  speedValue: {
    fontSize: "12px",
    color: "#E2E8F0",
    fontWeight: 600,
    minWidth: "24px",
    textAlign: "right",
  },
};
