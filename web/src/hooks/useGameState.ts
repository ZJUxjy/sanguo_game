import { useState, useEffect, useCallback, useRef } from "react";
import type {
  GameStatus,
  MapState,
  FactionInfo,
  BattleRecord,
  WSMessage,
} from "../types";

export interface GameState {
  status: GameStatus | null;
  mapState: MapState | null;
  factions: FactionInfo[];
  battles: BattleRecord[];
  connected: boolean;
  victory: string | null;
}

const RECONNECT_DELAY = 2000;

export function useGameState(): GameState {
  const [status, setStatus] = useState<GameStatus | null>(null);
  const [mapState, setMapState] = useState<MapState | null>(null);
  const [factions, setFactions] = useState<FactionInfo[]>([]);
  const [battles, setBattles] = useState<BattleRecord[]>([]);
  const [connected, setConnected] = useState(false);
  const [victory, setVictory] = useState<string | null>(null);
  const wsRef = useRef<WebSocket | null>(null);
  const reconnectTimer = useRef<ReturnType<typeof setTimeout> | null>(null);

  const connect = useCallback(() => {
    // Clear any pending reconnect timer (prevents StrictMode double-fire leak)
    if (reconnectTimer.current) {
      clearTimeout(reconnectTimer.current);
      reconnectTimer.current = null;
    }
    // Clean up old socket
    if (wsRef.current) {
      wsRef.current.close();
      wsRef.current = null;
    }

    const protocol = window.location.protocol === "https:" ? "wss:" : "ws:";
    // In dev mode, connect directly to backend (bypass Vite proxy)
    const host = import.meta.env.DEV ? "localhost:8000" : window.location.host;
    const wsUrl = `${protocol}//${host}/ws`;
    const ws = new WebSocket(wsUrl);
    wsRef.current = ws;

    ws.onopen = () => {
      setConnected(true);
    };

    ws.onmessage = (event) => {
      try {
        const msg = JSON.parse(event.data);

        // Ignore ping messages
        if (msg.type === "ping") return;

        const wsMsg: WSMessage = msg;

        switch (wsMsg.type) {
          case "init":
            setStatus(wsMsg.status);
            setMapState(wsMsg.map_state);
            setFactions(wsMsg.factions);
            setBattles(wsMsg.battles);
            break;

          case "turn_complete":
            setStatus((prev) =>
              prev
                ? { ...prev, turn: wsMsg.turn, phase: "turn_start" }
                : prev
            );
            setMapState(wsMsg.map_state);
            setFactions(wsMsg.factions);
            // Append new battles from summary if present
            if (wsMsg.summary?.battles) {
              setBattles((prev) => [...prev, ...wsMsg.summary.battles!]);
            }
            break;

          case "game_over":
            setVictory(wsMsg.victory);
            setStatus((prev) =>
              prev ? { ...prev, game_over: true } : prev
            );
            break;
        }
      } catch (e) {
        console.error("Failed to parse WS message", e);
      }
    };

    ws.onclose = () => {
      setConnected(false);
      // Auto-reconnect after delay
      reconnectTimer.current = setTimeout(connect, RECONNECT_DELAY);
    };

    ws.onerror = () => {
      // onclose will fire after onerror, so reconnect logic is there
      setConnected(false);
    };
  }, []);

  useEffect(() => {
    connect();
    return () => {
      if (reconnectTimer.current) {
        clearTimeout(reconnectTimer.current);
      }
      if (wsRef.current) {
        wsRef.current.close();
      }
    };
  }, [connect]);

  return { status, mapState, factions, battles, connected, victory };
}
