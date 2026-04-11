"""
sanguo_game.map.map_data -- Map data loading and queries.

Loads city and road data from JSON, builds an adjacency graph, and provides
query methods for neighbours, distances, terrain types, and march times.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from pydantic import BaseModel

from sanguo_game.config import TERRAIN_MODIFIERS
from sanguo_game.engine.game_state import City, TerrainType


class Road(BaseModel):
    """A directed road segment between two cities."""

    from_city: str
    to_city: str
    distance: int  # grid tiles
    terrain: TerrainType


class GameMap:
    """Loads and manages the game map graph.

    The graph is built from two JSON files:
    - *cities_path*: list of city definitions (id, name, terrain, ...)
    - *roads_path*:  list of directed road segments (from, to, distance, terrain)
    """

    def __init__(self, cities_path: Path, roads_path: Path) -> None:
        # --- load cities ---
        with open(cities_path, encoding="utf-8") as f:
            cities_raw = json.load(f)

        self._cities: Dict[str, City] = {}
        for entry in cities_raw:
            city = City(
                id=entry["id"],
                name=entry["name"],
                state=entry["state"],
                terrain=TerrainType(entry["terrain"]),
                defense=entry["defense"],
                prosperity=entry["prosperity"],
            )
            self._cities[city.id] = city

        # --- load roads ---
        with open(roads_path, encoding="utf-8") as f:
            roads_raw = json.load(f)

        self._roads: Dict[Tuple[str, str], Road] = {}
        # adjacency list: city_id -> list of (neighbour_id, Road)
        self._adjacency: Dict[str, List[Tuple[str, Road]]] = {
            cid: [] for cid in self._cities
        }

        for entry in roads_raw:
            road = Road(
                from_city=entry["from"],
                to_city=entry["to"],
                distance=entry["distance"],
                terrain=TerrainType(entry["terrain"]),
            )
            key = (road.from_city, road.to_city)
            self._roads[key] = road
            self._adjacency[road.from_city].append((road.to_city, road))

    # ------------------------------------------------------------------
    # City queries
    # ------------------------------------------------------------------

    def get_city(self, city_id: str) -> City:
        """Return a City by its id.  Raises KeyError if not found."""
        return self._cities[city_id]

    def get_all_cities(self) -> Dict[str, City]:
        """Return the full {city_id: City} mapping."""
        return dict(self._cities)

    def city_exists(self, city_id: str) -> bool:
        """Check if a city id exists in the map."""
        return city_id in self._cities

    # ------------------------------------------------------------------
    # Graph / neighbour queries
    # ------------------------------------------------------------------

    def get_neighbors(self, city_id: str) -> List[str]:
        """Return the ids of all directly connected neighbour cities."""
        return [nbr for nbr, _road in self._adjacency.get(city_id, [])]

    def get_adjacent_cities(self, city_id: str) -> List[Tuple[str, Road]]:
        """Return (neighbour_id, Road) pairs for all direct connections."""
        return list(self._adjacency.get(city_id, []))

    def get_road(self, from_city: str, to_city: str) -> Road:
        """Return the Road object for a directed edge.  Raises KeyError."""
        return self._roads[(from_city, to_city)]

    # ------------------------------------------------------------------
    # Distance / terrain / march-time queries
    # ------------------------------------------------------------------

    def get_distance(self, from_city: str, to_city: str) -> int:
        """Grid distance for the direct road between two adjacent cities."""
        return self.get_road(from_city, to_city).distance

    def get_terrain(self, from_city: str, to_city: str) -> TerrainType:
        """Terrain type for the direct road between two adjacent cities."""
        return self.get_road(from_city, to_city).terrain

    def get_march_time(self, from_city: str, to_city: str) -> float:
        """March time = distance x terrain march coefficient.

        For a single road segment this is the weighted travel cost.
        """
        road = self.get_road(from_city, to_city)
        coefficient = TERRAIN_MODIFIERS[road.terrain.value]["march"]
        return road.distance * coefficient

    def is_connected(self, from_city: str, to_city: str) -> bool:
        """True if there is a *direct* road from *from_city* to *to_city*."""
        return (from_city, to_city) in self._roads

    # ------------------------------------------------------------------
    # Convenience
    # ------------------------------------------------------------------

    def __repr__(self) -> str:  # pragma: no cover
        return (
            f"GameMap(cities={len(self._cities)}, "
            f"roads={len(self._roads)})"
        )
