import { startGame, pauseGame, stepGame, setSpeed } from "../api/client";
import type { GameStatus } from "../types";
import { THEME } from "../utils/colors";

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
            style={{ ...styles.button, ...styles.startButton }}
            onClick={handleStart}
          >
            开始
          </button>
        )}

        {isRunning && (
          <button
            style={{ ...styles.button, ...styles.pauseButton }}
            onClick={handlePause}
          >
            暂停
          </button>
        )}

        {!isRunning && !isGameOver && (
          <button
            style={{ ...styles.button, ...styles.stepButton }}
            onClick={handleStep}
          >
            单步
          </button>
        )}
      </div>

      <div style={styles.sliderContainer}>
        <div style={styles.sliderLabel}>
          <span>速度</span>
          <span>{speedSlider}x</span>
        </div>
        <input
          type="range"
          min={1}
          max={10}
          value={speedSlider}
          onChange={(e) => handleSpeed(Number(e.target.value))}
          style={styles.slider}
          disabled={isGameOver}
        />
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
  },
  label: {
    fontSize: "13px",
    fontWeight: 600,
    color: THEME.textMuted,
    marginBottom: "10px",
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
    padding: "6px 18px",
    fontSize: "13px",
    fontWeight: 600,
    border: "none",
    borderRadius: "6px",
    cursor: "pointer",
    transition: "all 0.2s ease",
  },
  startButton: {
    backgroundColor: "rgba(74, 155, 92, 0.15)",
    color: THEME.accentGreen,
    border: `1px solid ${THEME.accentGreen}`,
  },
  pauseButton: {
    backgroundColor: "rgba(201, 168, 78, 0.15)",
    color: THEME.accentGold,
    border: `1px solid ${THEME.accentGold}`,
  },
  stepButton: {
    backgroundColor: "rgba(74, 125, 184, 0.15)",
    color: THEME.accentBlue,
    border: `1px solid ${THEME.accentBlue}`,
  },
  buttonDisabled: {
    opacity: 0.4,
    cursor: "not-allowed",
  },
  sliderContainer: {
    display: "flex",
    flexDirection: "column",
    gap: "4px",
  },
  sliderLabel: {
    display: "flex",
    justifyContent: "space-between",
    fontSize: "11px",
    color: THEME.textMuted,
  },
  slider: {
    width: "100%",
    height: "4px",
    borderRadius: "2px",
    appearance: "none",
    background: "#252538",
    outline: "none",
  },
};
