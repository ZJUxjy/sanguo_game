import type {
  GameStatus,
  MapState,
  FactionInfo,
  BattleRecord,
  TurnSummary,
  MapLayout,
} from "../types";

// In dev mode, hit backend directly to avoid Vite proxy issues
const BASE = import.meta.env.DEV ? "http://localhost:8000/api" : "/api";

async function fetchJSON<T>(url: string): Promise<T> {
  const res = await fetch(`${BASE}${url}`);
  if (!res.ok) {
    throw new Error(`API error: ${res.status} ${res.statusText}`);
  }
  return res.json() as Promise<T>;
}

export async function getGameStatus(): Promise<GameStatus> {
  return fetchJSON<GameStatus>("/game/status");
}

export async function getMap(): Promise<MapState> {
  return fetchJSON<MapState>("/map");
}

export async function getFactions(): Promise<FactionInfo[]> {
  return fetchJSON<FactionInfo[]>("/factions");
}

export async function getBattles(): Promise<BattleRecord[]> {
  return fetchJSON<BattleRecord[]>("/battles");
}

export async function getTurns(): Promise<TurnSummary[]> {
  return fetchJSON<TurnSummary[]>("/turns");
}

export async function getTurn(n: number): Promise<TurnSummary> {
  return fetchJSON<TurnSummary>(`/turns/${n}`);
}

export async function getMapLayout(): Promise<MapLayout> {
  return fetchJSON<MapLayout>("/map/layout");
}

export async function startGame(): Promise<void> {
  const res = await fetch(`${BASE}/game/start`, { method: "POST" });
  if (!res.ok) throw new Error(`API error: ${res.status}`);
}

export async function pauseGame(): Promise<void> {
  const res = await fetch(`${BASE}/game/pause`, { method: "POST" });
  if (!res.ok) throw new Error(`API error: ${res.status}`);
}

export async function setSpeed(speed: number): Promise<void> {
  const res = await fetch(`${BASE}/game/speed`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ speed }),
  });
  if (!res.ok) throw new Error(`API error: ${res.status}`);
}

export async function stepGame(): Promise<void> {
  const res = await fetch(`${BASE}/game/step`, { method: "POST" });
  if (!res.ok) throw new Error(`API error: ${res.status}`);
}
