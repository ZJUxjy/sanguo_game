import { useState, useEffect } from "react";
import type { MapState, MapLayout, BattleRecord, CityInfo, ArmyInfo } from "../types";
import { getFactionColor, getFactionName, THEME } from "../utils/colors";

interface Props {
  mapState: MapState | null;
  layout: MapLayout | null;
  battles: BattleRecord[];
}

interface TooltipData {
  cityId: string;
  name: string;
  owner: string;
  terrain: string;
  defense: number;
  prosperity: number;
  grain: number;
  buildings: Record<string, number>;
  armies: ArmyInfo[];
  x: number;
  y: number;
}

export default function MapView({ mapState, layout, battles }: Props) {
  const [tooltip, setTooltip] = useState<TooltipData | null>(null);

  // Track recent battle locations for flash animation
  const [battleFlashes, setBattleFlashes] = useState<Set<string>>(new Set());

  useEffect(() => {
    if (battles.length === 0) return;
    const latestTurn = battles[battles.length - 1].turn;
    const cities = new Set<string>();
    for (let i = battles.length - 1; i >= 0; i--) {
      if (battles[i].turn === latestTurn) {
        cities.add(battles[i].location);
      } else {
        break;
      }
    }
    setBattleFlashes(cities);
    const timer = setTimeout(() => setBattleFlashes(new Set()), 2000);
    return () => clearTimeout(timer);
  }, [battles]);

  if (!layout) {
    return (
      <div style={styles.loading}>
        <span>加载地图中...</span>
      </div>
    );
  }

  const cities = mapState?.cities ?? {};
  const armies = mapState?.armies ?? [];
  const cityPositions = layout.cities;
  const terrainStyles = layout.terrain_styles;

  // Group armies by position for rendering markers
  const armiesByPosition: Record<string, typeof armies> = {};
  for (const army of armies) {
    const pos = army.position;
    if (!armiesByPosition[pos]) armiesByPosition[pos] = [];
    armiesByPosition[pos].push(army);
  }

  // Find marching armies
  const marchingArmies = armies.filter(
    (a) => a.destination && a.destination !== a.position
  );

  function getCityRadius(info: CityInfo | undefined): number {
    if (!info) return 12;
    const base = 12;
    const prosperityBonus = (info.prosperity / 10) * 13;
    return base + prosperityBonus;
  }

  function getTerrainLineStyle(terrain: string) {
    const style = terrainStyles[terrain] ?? terrainStyles["plain"];
    return {
      stroke: style.stroke,
      strokeWidth: style.width,
      strokeDasharray: style.dash || undefined,
    };
  }

  return (
    <div style={styles.wrapper}>
      <svg
        width={layout.viewport.width}
        height={layout.viewport.height}
        viewBox={`0 0 ${layout.viewport.width} ${layout.viewport.height}`}
        style={styles.svg}
      >
        <defs>
          {/* 微妙网格纹理 */}
          <pattern id="gridPattern" width="30" height="30" patternUnits="userSpaceOnUse">
            <rect width="30" height="30" fill="#12121e" />
            <path d="M 30 0 L 0 0 0 30" fill="none" stroke="#1a1a2c" strokeWidth="0.5" opacity="0.5" />
          </pattern>
          {/* 城市光晕滤镜 */}
          <filter id="cityGlow" x="-50%" y="-50%" width="200%" height="200%">
            <feGaussianBlur stdDeviation="3" result="blur" />
            <feMerge>
              <feMergeNode in="blur" />
              <feMergeNode in="SourceGraphic" />
            </feMerge>
          </filter>
        </defs>

        {/* 纹理背景 */}
        <rect
          width={layout.viewport.width}
          height={layout.viewport.height}
          fill="url(#gridPattern)"
        />

        {/* Roads */}
        {DEDUPED_ROADS.map((road, i) => {
          const from = cityPositions[road.from];
          const to = cityPositions[road.to];
          if (!from || !to) return null;
          const lineStyle = getTerrainLineStyle(road.terrain);
          return (
            <>
              {/* Road with subtle glow */}
              <line
                key={`road-glow-${i}`}
                x1={from.x} y1={from.y} x2={to.x} y2={to.y}
                stroke={lineStyle.stroke}
                strokeWidth={lineStyle.strokeWidth + 3}
                strokeDasharray={lineStyle.strokeDasharray}
                opacity={0.12}
              />
              <line
                key={`road-${i}`}
                x1={from.x} y1={from.y} x2={to.x} y2={to.y}
                stroke={lineStyle.stroke}
                strokeWidth={lineStyle.strokeWidth}
                strokeDasharray={lineStyle.strokeDasharray}
                opacity={0.6}
              />
            </>
          );
        })}

        {/* Marching army arrows */}
        {marchingArmies.map((army) => {
          const from = cityPositions[army.position];
          const to = cityPositions[army.destination!];
          if (!from || !to) return null;

          const color = getFactionColor(army.faction);
          const dx = to.x - from.x;
          const dy = to.y - from.y;
          const len = Math.sqrt(dx * dx + dy * dy);
          const progress = army.march_progress;
          const endX = from.x + dx * progress;
          const endY = from.y + dy * progress;

          return (
            <g key={`march-${army.id}`}>
              <line
                x1={from.x}
                y1={from.y}
                x2={to.x}
                y2={to.y}
                stroke={color}
                strokeWidth={2}
                strokeDasharray="6,4"
                opacity={0.4}
              />
              {/* Progress marker */}
              <circle cx={endX} cy={endY} r={4} fill={color} opacity={0.9} />
              {/* Arrowhead at destination */}
              {len > 0 && (
                <polygon
                  points={arrowHead(to.x, to.y, dx / len, dy / len, 8)}
                  fill={color}
                  opacity={0.6}
                />
              )}
            </g>
          );
        })}

        {/* Cities */}
        {Object.entries(cityPositions).map(([cityId, pos]) => {
          const info = cities[cityId];
          const owner = info?.owner ?? null;
          const color = getFactionColor(owner);
          const radius = getCityRadius(info);
          const isFlashing = battleFlashes.has(cityId);

          return (
            <g
              key={`city-${cityId}`}
              onMouseEnter={() => handleMouseEnter(cityId, pos, info)}
              onMouseLeave={handleMouseLeave}
              style={{ cursor: "pointer" }}
            >
              {/* Battle flash pulse */}
              {isFlashing && (
                <circle
                  cx={pos.x}
                  cy={pos.y}
                  r={radius + 8}
                  fill="none"
                  stroke={THEME.accentRed}
                  strokeWidth={3}
                  opacity={0.8}
                >
                  <animate
                    attributeName="r"
                    from={radius}
                    to={radius + 16}
                    dur="0.6s"
                    repeatCount="indefinite"
                  />
                  <animate
                    attributeName="opacity"
                    from={0.9}
                    to={0}
                    dur="0.6s"
                    repeatCount="indefinite"
                  />
                </circle>
              )}

              {/* City circles - double ring design */}
              {/* Outer glow ring (territory influence) */}
              <circle
                cx={pos.x} cy={pos.y} r={radius + 4}
                fill={color} opacity={0.12}
              />

              {/* Main city circle */}
              <circle
                cx={pos.x} cy={pos.y} r={radius}
                fill={color}
                stroke={THEME.textPrimary}
                strokeWidth={1}
                opacity={0.88}
              />

              {/* Inner core for high prosperity cities */}
              {info && info.prosperity >= 7 && (
                <circle
                  cx={pos.x} cy={pos.y} r={radius * 0.45}
                  fill="#fff"
                  opacity={0.18}
                />
              )}

              {/* Capital star marker for highest prosperity */}
              {info && info.prosperity >= 9 && (
                <text
                  x={pos.x} y={pos.y + 1}
                  textAnchor="middle"
                  fontSize="8"
                  fill="#fff"
                  opacity={0.6}
                >
                  ★
                </text>
              )}

              {/* City name */}
              <text
                x={pos.x}
                y={pos.y + radius + 14}
                textAnchor="middle"
                fill={THEME.textSecondary}
                fontSize="11"
                fontWeight={500}
                opacity={0.85}
              >
                {pos.label}
              </text>

              {/* Army markers at this city */}
              {armiesByPosition[cityId]?.map((army, idx) => {
                const offset = (idx - (armiesByPosition[cityId].length - 1) / 2) * 10;
                return (
                  <g
                    key={`army-${army.id}`}
                    transform={`translate(${pos.x + offset}, ${pos.y - radius - 10})`}
                  >
                    {/* Shield shape */}
                    <path
                      d="M-5,-7 L5,-7 L5,2 L0,7 L-5,2 Z"
                      fill={getFactionColor(army.faction)}
                      stroke={THEME.textPrimary}
                      strokeWidth={0.8}
                      opacity={0.9}
                    />
                  </g>
                );
              })}
            </g>
          );
        })}
      </svg>

      {/* Tooltip */}
      {tooltip && (
        <div
          style={{
            ...styles.tooltip,
            left: tooltip.x + 16,
            top: tooltip.y - 10,
          }}
        >
          <div style={styles.tooltipTitle}>{tooltip.name}</div>
          <div style={styles.tooltipRow}>
            <span>势力:</span>
            <span style={{ color: getFactionColor(tooltip.owner) }}>
              {tooltip.owner ? getFactionName(tooltip.owner) : "无主"}
            </span>
          </div>
          <div style={styles.tooltipRow}>
            <span>地形:</span>
            <span>{tooltip.terrain}</span>
          </div>
          <div style={styles.tooltipRow}>
            <span>防御/繁荣:</span>
            <span>{tooltip.defense} / {tooltip.prosperity}</span>
          </div>
          <div style={styles.tooltipRow}>
            <span>粮草:</span>
            <span>{tooltip.grain.toLocaleString()}</span>
          </div>
          {Object.keys(tooltip.buildings).length > 0 && (
            <div style={styles.tooltipRow}>
              <span>建筑:</span>
              <span>
                {Object.entries(tooltip.buildings)
                  .map(([k, v]) => `${k}Lv${v}`)
                  .join(" ")}
              </span>
            </div>
          )}
          {tooltip.armies.length > 0 && (
            <div style={styles.tooltipSection}>
              <div style={styles.tooltipSectionTitle}>
                驻军 ({tooltip.armies.length})
              </div>
              {tooltip.armies.map((army) => (
                <div key={army.id} style={styles.tooltipArmy}>
                  <span style={{ display: "inline-flex", alignItems: "center", gap: "2px" }}>
                    <span style={{ display: "inline-block", width: "6px", height: "6px", borderRadius: "50%", backgroundColor: getFactionColor(army.faction) }} />
                    <span style={{ color: getFactionColor(army.faction) }}>
                      {getFactionName(army.faction)}
                    </span>
                  </span>
                  <span style={styles.tooltipArmyDetail}>
                    {army.troops.toLocaleString()}人
                    {army.generals.length > 0 && ` (${army.generals.join(", ")})`}
                  </span>
                  <span style={styles.tooltipArmyMorale}>
                    士气{Math.round(army.morale * 100)}%
                  </span>
                </div>
              ))}
            </div>
          )}
        </div>
      )}
    </div>
  );

  const allArmies = mapState?.armies ?? [];

  function handleMouseEnter(
    cityId: string,
    pos: { x: number; y: number },
    info: CityInfo | undefined
  ) {
    if (!info) return;
    // Find armies stationed at this city
    const cityArmies = allArmies.filter((a) => a.position === cityId);
    setTooltip({
      cityId,
      name: info.name,
      owner: info.owner ?? "无主",
      terrain: info.terrain,
      defense: info.defense,
      prosperity: info.prosperity,
      grain: info.grain_stock,
      buildings: info.buildings ?? {},
      armies: cityArmies,
      x: pos.x,
      y: pos.y,
    });
  }

  function handleMouseLeave() {
    setTooltip(null);
  }
}

function arrowHead(
  x: number,
  y: number,
  dx: number,
  dy: number,
  size: number
): string {
  const ax = x - dx * size;
  const ay = y - dy * size;
  const nx = -dy * size * 0.4;
  const ny = dx * size * 0.4;
  return `${x},${y} ${ax + nx},${ay + ny} ${ax - nx},${ay - ny}`;
}

// Embedded road data (derived from roads.json, deduplicated to one direction per pair)
const ROADS = [
  { from: "M03", to: "M02", terrain: "desert" },
  { from: "M02", to: "M01", terrain: "mountain" },
  { from: "M01", to: "N01", terrain: "mountain" },
  { from: "Y04", to: "Y05", terrain: "plain" },
  { from: "Y04", to: "Y01", terrain: "mountain" },
  { from: "Y05", to: "Y03", terrain: "plain" },
  { from: "Y01", to: "Y02", terrain: "plain" },
  { from: "Y02", to: "Y03", terrain: "plain" },
  { from: "Y01", to: "C02", terrain: "pass" },
  { from: "Y02", to: "C04", terrain: "plain" },
  { from: "C02", to: "C01", terrain: "plain" },
  { from: "C02", to: "C05", terrain: "pass" },
  { from: "C05", to: "M01", terrain: "mountain" },
  { from: "C01", to: "C03", terrain: "plain" },
  { from: "C03", to: "C04", terrain: "plain" },
  { from: "C04", to: "L02", terrain: "plain" },
  { from: "C03", to: "B01", terrain: "plain" },
  { from: "C01", to: "B01", terrain: "plain" },
  { from: "L02", to: "B01", terrain: "plain" },
  { from: "L02", to: "L01", terrain: "water" },
  { from: "B01", to: "L01", terrain: "plain" },
  { from: "L01", to: "S02", terrain: "water" },
  { from: "L01", to: "S01", terrain: "plain" },
  { from: "S02", to: "S01", terrain: "water" },
  { from: "L02", to: "S01", terrain: "plain" },
  { from: "F01", to: "F02", terrain: "water" },
  { from: "F01", to: "F03", terrain: "plain" },
  { from: "F03", to: "F04", terrain: "forest" },
  { from: "F02", to: "F04", terrain: "plain" },
  { from: "F01", to: "F04", terrain: "water" },
  { from: "F03", to: "S02", terrain: "forest" },
  { from: "F01", to: "S01", terrain: "water" },
  { from: "F04", to: "T03", terrain: "plain" },
  { from: "T01", to: "T02", terrain: "water" },
  { from: "T01", to: "N01", terrain: "plain" },
  { from: "T02", to: "T03", terrain: "water" },
  { from: "T03", to: "T04", terrain: "mountain" },
  { from: "T03", to: "T05", terrain: "mountain" },
  { from: "T02", to: "T05", terrain: "plain" },
  { from: "T01", to: "C01", terrain: "plain" },
  { from: "T02", to: "F04", terrain: "water" },
  { from: "T01", to: "N01", terrain: "mountain" },
  { from: "N01", to: "C02", terrain: "pass" },
  { from: "N01", to: "N02", terrain: "mountain" },
  { from: "N01", to: "M01", terrain: "desert" },
  { from: "N02", to: "N03", terrain: "mountain" },
  { from: "N03", to: "N04", terrain: "mountain" },
];

// Precompute deduplicated roads (one direction per pair)
const DEDUPED_ROADS = (() => {
  const seen = new Set<string>();
  const result: { from: string; to: string; terrain: string }[] = [];
  for (const r of ROADS) {
    const key = [r.from, r.to].sort().join("-");
    if (!seen.has(key)) {
      seen.add(key);
      result.push(r);
    }
  }
  return result;
})();

const styles: Record<string, React.CSSProperties> = {
  wrapper: {
    position: "relative",
    flex: 1,
    display: "flex",
    justifyContent: "center",
    alignItems: "center",
    backgroundColor: THEME.mapBg,
    overflow: "hidden",
  },
  svg: {
    display: "block",
  },
  loading: {
    flex: 1,
    display: "flex",
    justifyContent: "center",
    alignItems: "center",
    color: THEME.textSecondary,
    fontSize: "16px",
  },
  tooltip: {
    position: "absolute",
    backgroundColor: THEME.bgSecondary,
    border: `1px solid ${THEME.borderLight}`,
    borderRadius: "6px",
    padding: "10px 14px",
    fontSize: "12px",
    color: THEME.textPrimary,
    pointerEvents: "none",
    zIndex: 100,
    minWidth: "120px",
    boxShadow: `0 8px 24px rgba(0,0,0,0.5), 0 0 0 1px rgba(255,255,255,0.03) inset`,
  },
  tooltipTitle: {
    fontSize: "14px",
    fontWeight: 700,
    marginBottom: "6px",
    paddingBottom: "4px",
    color: THEME.textPrimary,
    borderBottom: `1px solid ${THEME.border}`,
  },
  tooltipRow: {
    display: "flex",
    justifyContent: "space-between",
    gap: "12px",
    padding: "2px 0",
    color: THEME.textSecondary,
  },
  tooltipSection: {
    borderTop: `1px solid ${THEME.border}`,
    marginTop: "4px",
    paddingTop: "4px",
  },
  tooltipSectionTitle: {
    fontSize: "10px",
    color: THEME.textMuted,
    marginBottom: "3px",
  },
  tooltipArmy: {
    display: "flex",
    gap: "6px",
    fontSize: "11px",
    padding: "1px 0",
  },
  tooltipArmyDetail: {
    color: THEME.textPrimary,
  },
  tooltipArmyMorale: {
    color: THEME.textMuted,
    fontSize: "10px",
  },
};
