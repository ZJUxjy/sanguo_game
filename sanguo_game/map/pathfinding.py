"""
sanguo_game.map.pathfinding -- Pathfinding algorithms on the game map.

Provides Dijkstra (weighted by march time), BFS reachability, and
convenience helpers for retreat / path-length queries.
"""

from __future__ import annotations

import heapq
from collections import deque
from typing import TYPE_CHECKING, List, Optional, Set, Tuple

from sanguo_game.map.map_data import GameMap

if TYPE_CHECKING:
    from sanguo_game.engine.game_state import GameState


def dijkstra(
    game_map: GameMap, start: str, end: str
) -> Tuple[List[str], float]:
    """Shortest path by march time (distance x terrain coefficient).

    Returns
    -------
    path : List[str]
        Ordered list of city ids from *start* to *end* (inclusive).
    total_cost : float
        Sum of march times along the path.

    Raises
    ------
    ValueError
        If *start* or *end* is not in the map, or no path exists.
    """
    if not game_map.city_exists(start):
        raise ValueError(f"Unknown city id: {start!r}")
    if not game_map.city_exists(end):
        raise ValueError(f"Unknown city id: {end!r}")

    # min-heap of (cumulative_cost, city_id)
    heap: List[Tuple[float, str]] = [(0.0, start)]
    # best known cost to each city
    dist: dict[str, float] = {start: 0.0}
    # predecessor map for path reconstruction
    prev: dict[str, Optional[str]] = {start: None}
    # set of visited nodes
    visited: set[str] = set()

    while heap:
        cost, node = heapq.heappop(heap)

        if node in visited:
            continue
        visited.add(node)

        if node == end:
            break

        for nbr, road in game_map.get_adjacent_cities(node):
            if nbr in visited:
                continue
            march_time = game_map.get_march_time(node, nbr)
            new_cost = cost + march_time
            if nbr not in dist or new_cost < dist[nbr]:
                dist[nbr] = new_cost
                prev[nbr] = node
                heapq.heappush(heap, (new_cost, nbr))

    if end not in visited:
        raise ValueError(f"No path from {start!r} to {end!r}")

    # reconstruct path
    path: List[str] = []
    cur: Optional[str] = end
    while cur is not None:
        path.append(cur)
        cur = prev[cur]
    path.reverse()

    return path, dist[end]


def bfs_reachable(game_map: GameMap, start: str, max_distance: int) -> Set[str]:
    """All cities reachable from *start* within *max_distance* (unweighted BFS).

    Uses raw grid-distance (ignoring terrain modifiers) as the weight, and
    considers each road segment's ``distance`` field as the edge cost.

    Parameters
    ----------
    game_map : GameMap
    start : str
        Starting city id.
    max_distance : int
        Maximum cumulative grid-distance to explore.

    Returns
    -------
    Set[str]
        City ids (including *start*) within range.
    """
    visited: dict[str, int] = {start: 0}
    queue: deque[Tuple[int, str]] = deque([(0, start)])

    while queue:
        dist_so_far, node = queue.popleft()  # FIFO for BFS
        for nbr, road in game_map.get_adjacent_cities(node):
            new_dist = dist_so_far + road.distance
            if new_dist <= max_distance and (nbr not in visited or new_dist < visited[nbr]):
                visited[nbr] = new_dist
                queue.append((new_dist, nbr))

    return set(visited.keys())


def find_nearest_friendly_city(
    game_map: GameMap,
    game_state: "GameState",
    city_id: str,
    faction_id: str,
) -> Optional[str]:
    """Find the nearest city owned by *faction_id* (Dijkstra by march time).

    The search starts from *city_id* and expands outward until it finds a
    city whose ``owner`` matches *faction_id*.  Returns ``None`` if the
    faction owns no reachable city.
    """
    # Collect the set of friendly city ids for quick lookup.
    friendly = {
        cid for cid, city in game_state.cities.items()
        if city.owner == faction_id
    }
    if not friendly:
        return None
    # If the start city itself is friendly, return it immediately.
    if city_id in friendly:
        return city_id

    # Dijkstra expansion from city_id
    heap: List[Tuple[float, str]] = [(0.0, city_id)]
    visited: set[str] = set()

    while heap:
        cost, node = heapq.heappop(heap)
        if node in visited:
            continue
        visited.add(node)

        if node in friendly:
            return node

        for nbr, _road in game_map.get_adjacent_cities(node):
            if nbr not in visited:
                march_time = game_map.get_march_time(node, nbr)
                heapq.heappush(heap, (cost + march_time, nbr))

    return None


def get_path_distance(game_map: GameMap, path: List[str]) -> float:
    """Total march time along a path (list of city ids).

    Raises
    ------
    ValueError
        If the path contains fewer than 2 cities, or any consecutive pair
        is not directly connected.
    """
    if len(path) < 2:
        raise ValueError("Path must contain at least 2 cities")

    total = 0.0
    for i in range(len(path) - 1):
        total += game_map.get_march_time(path[i], path[i + 1])
    return total
