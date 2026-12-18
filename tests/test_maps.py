# tests/test_maps.py — BFS validation of both map layouts.

from collections import deque

import pytest

from collision import corners_clear
from maps import build_dungeon_map, build_town_map
from settings import (
    ENEMY_SIZE,
    MAP_ID_DUNGEON,
    MAP_ID_TOWN,
    PLAYER_SIZE,
    TILE_EXIT,
    TILE_FLOOR,
    TILE_SIZE,
    TILE_WALL,
)
from tilemap import TileMap


def _build_town():
    return build_town_map()


def _build_dungeon():
    return build_dungeon_map()


@pytest.fixture(
    params=[(MAP_ID_TOWN, _build_town), (MAP_ID_DUNGEON, _build_dungeon)],
    ids=[MAP_ID_TOWN, MAP_ID_DUNGEON],
)
def map_case(request):
    map_id, builder = request.param
    data = builder()
    tm = TileMap(data['grid'])
    return map_id, data, tm


def _reachable(tm, start):
    """BFS over 4-connected non-wall tiles from start."""
    seen = {start}
    queue = deque([start])
    while queue:
        col, row = queue.popleft()
        for dc, dr in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            nc, nr = col + dc, row + dr
            if (nc, nr) in seen:
                continue
            if 0 <= nc < tm.width and 0 <= nr < tm.height and not tm.is_wall(nc, nr):
                seen.add((nc, nr))
                queue.append((nc, nr))
    return seen


def _assert_tile_walkable_and_reachable(tm, reachable, col, row, label):
    assert 0 <= col < tm.width and 0 <= row < tm.height, (
        f"{label} tile ({col}, {row}) out of bounds"
    )
    assert not tm.is_wall(col, row), f"{label} tile ({col}, {row}) is not walkable"
    assert (col, row) in reachable, f"{label} tile ({col}, {row}) unreachable"


def test_grid_dimensions_match_metadata(map_case):
    _, data, _ = map_case
    grid = data['grid']
    assert len(grid) == data['map_height']
    assert all(len(row) == data['map_width'] for row in grid)
    assert data['map_width'] > 0
    assert data['map_height'] > 0


def test_only_known_tile_types_are_used(map_case):
    _, data, _ = map_case
    valid = {TILE_FLOOR, TILE_WALL, TILE_EXIT}
    for row in data['grid']:
        for tile in row:
            assert tile in valid


def test_player_spawn_is_walkable_and_reachable(map_case):
    map_id, data, tm = map_case
    spawn_x, spawn_y = data['player_spawn']
    col = int(spawn_x) // TILE_SIZE
    row = int(spawn_y) // TILE_SIZE
    reachable = _reachable(tm, (col, row))

    _assert_tile_walkable_and_reachable(tm, reachable, col, row, f"{map_id} player spawn")
    assert corners_clear(spawn_x, spawn_y, PLAYER_SIZE, tm)


def test_exit_tiles_walkable_and_reachable(map_case):
    map_id, data, tm = map_case
    spawn_x, spawn_y = data['player_spawn']
    spawn_tile = (int(spawn_x) // TILE_SIZE, int(spawn_y) // TILE_SIZE)
    reachable = _reachable(tm, spawn_tile)

    assert data['exit_tiles'], f"{map_id} has no exit tiles"
    for exit_tile in data['exit_tiles']:
        col, row = exit_tile['col'], exit_tile['row']
        _assert_tile_walkable_and_reachable(tm, reachable, col, row, f"{map_id} exit")
        assert tm.get_tile(col, row) == TILE_EXIT


def test_enemy_spawns_and_waypoints_walkable_and_reachable(map_case):
    map_id, data, tm = map_case
    spawn_x, spawn_y = data['player_spawn']
    spawn_tile = (int(spawn_x) // TILE_SIZE, int(spawn_y) // TILE_SIZE)
    reachable = _reachable(tm, spawn_tile)

    assert data['enemy_spawns'], f"{map_id} has no enemy spawns"
    for index, (ex, ey, patrol_start, patrol_end) in enumerate(data['enemy_spawns']):
        col = int(ex) // TILE_SIZE
        row = int(ey) // TILE_SIZE
        _assert_tile_walkable_and_reachable(
            tm, reachable, col, row, f"{map_id} enemy {index} spawn"
        )
        assert corners_clear(ex, ey, ENEMY_SIZE, tm), (
            f"{map_id} enemy {index} body blocked at spawn"
        )
        for wp_name, (wc, wr) in (("start", patrol_start), ("end", patrol_end)):
            _assert_tile_walkable_and_reachable(
                tm, reachable, wc, wr, f"{map_id} enemy {index} patrol {wp_name}"
            )


def test_npc_spawns_walkable_and_reachable(map_case):
    map_id, data, tm = map_case
    spawn_x, spawn_y = data['player_spawn']
    spawn_tile = (int(spawn_x) // TILE_SIZE, int(spawn_y) // TILE_SIZE)
    reachable = _reachable(tm, spawn_tile)

    for col, row, name, _lines in data['npc_spawns']:
        _assert_tile_walkable_and_reachable(tm, reachable, col, row, f"{map_id} NPC {name}")
        # NPC body is centered on its tile like a player box.
        offset = (TILE_SIZE - PLAYER_SIZE) // 2
        assert corners_clear(
            col * TILE_SIZE + offset, row * TILE_SIZE + offset, PLAYER_SIZE, tm
        )


def test_item_spawns_walkable_and_reachable(map_case):
    map_id, data, tm = map_case
    spawn_x, spawn_y = data['player_spawn']
    spawn_tile = (int(spawn_x) // TILE_SIZE, int(spawn_y) // TILE_SIZE)
    reachable = _reachable(tm, spawn_tile)

    for index, (col, row, _item_type) in enumerate(data['item_spawns']):
        _assert_tile_walkable_and_reachable(
            tm, reachable, col, row, f"{map_id} item {index}"
        )


def test_exit_targets_are_valid_map_ids(map_case):
    map_id, data, _ = map_case
    known_maps = {MAP_ID_TOWN, MAP_ID_DUNGEON}
    for exit_tile in data['exit_tiles']:
        target = exit_tile['target']
        assert target in known_maps, f"{map_id} exit targets unknown map {target!r}"
        assert target != map_id, f"{map_id} exit targets itself"


@pytest.mark.parametrize(
    "source_builder, target_id, target_builder",
    [
        (build_town_map, MAP_ID_DUNGEON, build_dungeon_map),
        (build_dungeon_map, MAP_ID_TOWN, build_town_map),
    ],
    ids=["town_to_dungeon", "dungeon_to_town"],
)
def test_exit_target_spawns_are_safe_walkable_floors(
    source_builder, target_id, target_builder
):
    source = source_builder()
    target = target_builder()
    tm = TileMap(target['grid'])
    target_exits = {
        (e['col'], e['row']) for e in target['exit_tiles']
    }

    target_spawn_x, target_spawn_y = target['player_spawn']
    target_spawn_tile = (
        int(target_spawn_x) // TILE_SIZE,
        int(target_spawn_y) // TILE_SIZE,
    )
    reachable = _reachable(tm, target_spawn_tile)

    matching = [e for e in source['exit_tiles'] if e['target'] == target_id]
    assert matching
    for index, exit_tile in enumerate(matching):
        assert 'target_spawn' in exit_tile
        spawn_x, spawn_y = exit_tile['target_spawn']
        col = int(spawn_x) // TILE_SIZE
        row = int(spawn_y) // TILE_SIZE
        assert 0 <= col < tm.width and 0 <= row < tm.height, (
            f"exit {index} target_spawn ({col}, {row}) out of bounds"
        )
        assert not tm.is_wall(col, row), (
            f"exit {index} target_spawn ({col}, {row}) is a wall"
        )
        assert (col, row) not in target_exits, (
            f"exit {index} target_spawn lands on an exit tile"
        )
        assert (col, row) in reachable, (
            f"exit {index} target_spawn ({col}, {row}) is unreachable from spawn"
        )
        assert corners_clear(spawn_x, spawn_y, PLAYER_SIZE, tm), (
            f"exit {index} target_spawn body blocked"
        )

