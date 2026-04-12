// ── Game Status ──

export interface GameStatus {
  running: boolean;
  paused: boolean;
  turn: number;
  phase: string;
  speed: number;
  game_over: boolean;
  max_turns: number;
}

// ── Map ──

export interface CityInfo {
  name: string;
  owner: string | null;
  terrain: string;
  defense: number;
  prosperity: number;
  grain_stock: number;
  buildings: Record<string, number>;
}

export interface TroopDetail {
  recruit: number;
  regular: number;
  veteran: number;
  elite: number;
}

export interface ArmyInfo {
  id: string;
  faction: string;
  position: string;
  destination: string | null;
  status: string;
  troops: number;
  troop_detail: TroopDetail;
  morale: number;
  grain: number;
  generals: string[];
  march_progress: number;
}

export interface MapState {
  turn: number;
  season: string;
  cities: Record<string, CityInfo>;
  armies: ArmyInfo[];
}

// ── Factions ──

export interface GeneralInfo {
  id: string;
  name: string;
  type: string;
  martial: number;
  intellect: number;
  command: number;
  location: string;
  assigned_army: string | null;
}

export interface FactionInfo {
  id: string;
  name: string;
  lord: string;
  capital: string | null;
  is_alive: boolean;
  gold: number;
  reputation: number;
  cities: number;
  armies: number;
  generals: number;
  total_troops: number;
  score: number;
  diplomacy: Record<string, string>;
  generals_detail: GeneralInfo[];
}

// ── Battles ──

export interface BattleRecord {
  turn: number;
  phase: string;
  battle_type: string;
  attacker: string;
  defender: string;
  location: string;
  attacker_cp: number;
  defender_cp: number;
  result: string;
  attacker_casualties: number;
  defender_casualties: number;
  city_captured: boolean;
}

// ── Turn Summary ──

export interface TurnSummary {
  turn: number;
  phase?: string;
  season?: string;
  battles?: BattleRecord[];
  events?: string[];
  faction_status?: FactionInfo[];
  info?: string;
}

// ── Map Layout (static) ──

export interface CityLayout {
  x: number;
  y: number;
  label: string;
}

export interface FactionStyle {
  color: string;
  name: string;
  bg: string;
}

export interface TerrainStyle {
  stroke: string;
  dash: string;
  width: number;
}

export interface MapLayout {
  viewport: { width: number; height: number };
  cities: Record<string, CityLayout>;
  factions: Record<string, FactionStyle>;
  neutral_color: string;
  terrain_styles: Record<string, TerrainStyle>;
}

// ── Road (derived from roads.json) ──

export interface Road {
  from: string;
  to: string;
  distance: number;
  terrain: string;
}

// ── WebSocket Messages ──

export interface WSInitMessage {
  type: "init";
  status: GameStatus;
  map_state: MapState;
  factions: FactionInfo[];
  battles: BattleRecord[];
}

export interface WSTurnCompleteMessage {
  type: "turn_complete";
  turn: number;
  summary: TurnSummary;
  map_state: MapState;
  factions: FactionInfo[];
}

export interface WSGameOverMessage {
  type: "game_over";
  victory: string;
}

export type WSMessage = WSInitMessage | WSTurnCompleteMessage | WSGameOverMessage;
