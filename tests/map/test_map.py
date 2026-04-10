"""Tests for sanguo_game.map -- map_data and pathfinding."""

from __future__ import annotations

from pathlib import Path

import pytest

from sanguo_game.config import TERRAIN_MODIFIERS
from sanguo_game.engine.game_state import City, GameState, TerrainType
from sanguo_game.map.map_data import GameMap

# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

DATA_DIR = Path(__file__).resolve().parent.parent.parent / "sanguo_game" / "data"
CITIES_JSON = DATA_DIR / "cities.json"
ROADS_JSON = DATA_DIR / "roads.json"


@pytest.fixture
def game_map() -> GameMap:
    """GameMap loaded from the shipped JSON data."""
    return GameMap(CITIES_JSON, ROADS_JSON)


# ---------------------------------------------------------------------------
# map_data tests
# ---------------------------------------------------------------------------


class TestGameMapLoading:
    """Verify that the map loads correctly from JSON."""

    def test_all_cities_loaded(self, game_map: GameMap) -> None:
        cities = game_map.get_all_cities()
        # The design doc says 31 cities, but we just check the actual file.
        with open(CITIES_JSON, encoding="utf-8") as f:
            import json

            raw = json.load(f)
        assert len(cities) == len(raw)

    def test_city_fields(self, game_map: GameMap) -> None:
        city = game_map.get_city("C01")
        assert city.name == "许昌"
        assert city.terrain == TerrainType.PLAIN
        assert city.defense == 5
        assert city.prosperity == 8

    def test_get_city_missing_raises(self, game_map: GameMap) -> None:
        with pytest.raises(KeyError):
            game_map.get_city("ZZ99")


class TestGameMapNeighbours:
    """Verify adjacency for known cities."""

    def test_xuchang_neighbours(self, game_map: GameMap) -> None:
        # C01 (许昌) connects to: C02 (洛阳), C03 (陈留), T01 (襄阳), B01 (小沛)
        neighbours = set(game_map.get_neighbors("C01"))
        assert "C02" in neighbours  # 洛阳
        assert "C03" in neighbours  # 陈留
        assert "T01" in neighbours  # 襄阳
        assert "B01" in neighbours  # 小沛

    def test_is_connected_direct(self, game_map: GameMap) -> None:
        assert game_map.is_connected("C01", "C02")
        assert game_map.is_connected("C02", "C01")

    def test_is_connected_indirect_false(self, game_map: GameMap) -> None:
        # C01 and F01 are not directly connected
        assert not game_map.is_connected("C01", "F01")


class TestGameMapRoads:
    """Verify road properties."""

    def test_road_properties(self, game_map: GameMap) -> None:
        road = game_map.get_road("C01", "C02")
        assert road.from_city == "C01"
        assert road.to_city == "C02"
        assert road.distance == 3
        assert road.terrain == TerrainType.PLAIN

    def test_get_distance(self, game_map: GameMap) -> None:
        assert game_map.get_distance("C01", "C02") == 3

    def test_get_terrain(self, game_map: GameMap) -> None:
        assert game_map.get_terrain("Y01", "C02") == TerrainType.PASS


class TestMarchTime:
    """Verify march time calculation."""

    def test_plain_march_time(self, game_map: GameMap) -> None:
        # C01 -> C02: distance=3, terrain=plain, coefficient=1.0
        assert game_map.get_march_time("C01", "C02") == pytest.approx(3.0)

    def test_pass_march_time(self, game_map: GameMap) -> None:
        # Y01 -> C02: distance=4, terrain=pass, coefficient=2.0
        assert game_map.get_march_time("Y01", "C02") == pytest.approx(8.0)

    def test_mountain_march_time(self, game_map: GameMap) -> None:
        # C05 -> M01: distance=4, terrain=mountain, coefficient=1.5
        assert game_map.get_march_time("C05", "M01") == pytest.approx(6.0)


# ---------------------------------------------------------------------------
# pathfinding tests
# ---------------------------------------------------------------------------


class TestDijkstra:
    """Verify Dijkstra shortest-path algorithm."""

    def test_direct_neighbours(self, game_map: GameMap) -> None:
        from sanguo_game.map.pathfinding import dijkstra

        path, cost = dijkstra(game_map, "C01", "C02")
        assert path == ["C01", "C02"]
        assert cost == pytest.approx(3.0)

    def test_two_hop_path(self, game_map: GameMap) -> None:
        from sanguo_game.map.pathfinding import dijkstra

        # C01 -> C03 -> B01  (both plain, distances 3+3=6, cost 6.0)
        # vs   C01 -> B01     (distance 4, cost 4.0)
        # The direct route should win.
        path, cost = dijkstra(game_map, "C01", "B01")
        assert path[0] == "C01"
        assert path[-1] == "B01"
        assert cost == pytest.approx(4.0)

    def test_no_path_raises(self, game_map: GameMap) -> None:
        # Every city should be reachable in this map; test with an invalid
        # scenario by using start == end with a bogus city.
        from sanguo_game.map.pathfinding import dijkstra

        with pytest.raises(ValueError):
            dijkstra(game_map, "C01", "NONEXISTENT")

    def test_path_is_valid(self, game_map: GameMap) -> None:
        """Every consecutive pair in the path must be directly connected."""
        from sanguo_game.map.pathfinding import dijkstra

        path, _cost = dijkstra(game_map, "C01", "F01")
        for i in range(len(path) - 1):
            assert game_map.is_connected(path[i], path[i + 1]), (
                f"Path segment {path[i]} -> {path[i+1]} is not a direct road"
            )


class TestBfsReachable:
    """Verify BFS reachability."""

    def test_reach_from_xuchang_distance_3(self, game_map: GameMap) -> None:
        from sanguo_game.map.pathfinding import bfs_reachable

        reachable = bfs_reachable(game_map, "C01", 3)
        # C01 -> C02 (dist=3), C01 -> C03 (dist=3), C01 -> T01 (dist=4 > 3)
        assert "C01" in reachable
        assert "C02" in reachable
        assert "C03" in reachable
        # T01 is 4 away, should NOT be reachable within distance 3
        assert "T01" not in reachable

    def test_reach_from_xuchang_distance_4(self, game_map: GameMap) -> None:
        from sanguo_game.map.pathfinding import bfs_reachable

        reachable = bfs_reachable(game_map, "C01", 4)
        assert "T01" in reachable  # C01 -> T01 = 4
        assert "B01" in reachable  # C01 -> B01 = 4

    def test_reach_zero_distance(self, game_map: GameMap) -> None:
        from sanguo_game.map.pathfinding import bfs_reachable

        reachable = bfs_reachable(game_map, "C01", 0)
        assert reachable == {"C01"}


class TestFindNearestFriendlyCity:
    """Verify retreat / nearest-friendly-city search."""

    def test_finds_nearby_friendly(self, game_map: GameMap) -> None:
        from sanguo_game.map.pathfinding import find_nearest_friendly_city

        gs = GameState()
        # Set up two cities owned by cao_cao
        gs.cities["C01"] = City(
            id="C01", name="许昌", state="颍川郡",
            terrain=TerrainType.PLAIN, defense=5, prosperity=8, owner="cao_cao",
        )
        gs.cities["C02"] = City(
            id="C02", name="洛阳", state="河南郡",
            terrain=TerrainType.PLAIN, defense=4, prosperity=7, owner="cao_cao",
        )
        gs.cities["C03"] = City(
            id="C03", name="陈留", state="陈留郡",
            terrain=TerrainType.PLAIN, defense=3, prosperity=5, owner=None,
        )

        # From C03 (陈留, neutral), nearest cao_cao city is C01 (distance 3)
        result = find_nearest_friendly_city(game_map, gs, "C03", "cao_cao")
        assert result in ("C01", "C03")
        # C01 is directly connected to C03 at distance 3.
        # C02 is also 3 away (C03->C01->C02 or C03->B01->L02->C04->C03)
        # but C01 is the direct neighbour, and it is 3 away.
        # Since C01 is 3 away and C01 is also reachable via C03->C01,
        # C01 should be the first found.
        assert result == "C01"

    def test_no_friendly_returns_none(self, game_map: GameMap) -> None:
        from sanguo_game.map.pathfinding import find_nearest_friendly_city

        gs = GameState()
        gs.cities["C01"] = City(
            id="C01", name="许昌", state="颍川郡",
            terrain=TerrainType.PLAIN, defense=5, prosperity=8, owner="yuan_shao",
        )
        result = find_nearest_friendly_city(game_map, gs, "C01", "cao_cao")
        assert result is None


class TestGetPathDistance:
    """Verify path-distance accumulator."""

    def test_simple_path(self, game_map: GameMap) -> None:
        from sanguo_game.map.pathfinding import get_path_distance

        # C01 -> C02 (plain, dist=3, cost=3.0) -> C05 (pass, dist=3, cost=6.0)
        total = get_path_distance(game_map, ["C01", "C02", "C05"])
        assert total == pytest.approx(3.0 + 6.0)

    def test_single_city_raises(self, game_map: GameMap) -> None:
        from sanguo_game.map.pathfinding import get_path_distance

        with pytest.raises(ValueError):
            get_path_distance(game_map, ["C01"])
