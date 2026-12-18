# tests/test_collision.py — corner sampling for tile collision.

from collision import corners_clear, line_of_sight_clear
from settings import TILE_SIZE, TILE_FLOOR, TILE_WALL, TILE_EXIT
from tilemap import TileMap


def _map(grid):
    return TileMap(grid)


def test_all_corners_on_floor_is_clear():
    grid = [[TILE_FLOOR] * 4 for _ in range(4)]
    tm = _map(grid)
    # A 28px box sitting fully inside tile (1, 1)
    assert corners_clear(TILE_SIZE + 1, TILE_SIZE + 1, 28, tm) is True


def test_each_corner_is_sampled():
    # 3x3 map: floor everywhere except the centre tile (1, 1) is a wall.
    grid = [[TILE_FLOOR] * 3 for _ in range(3)]
    grid[1][1] = TILE_WALL
    tm = _map(grid)

    # Box covering tiles (1,1)-(2,2): every corner lands on a wall.
    assert corners_clear(TILE_SIZE, TILE_SIZE, TILE_SIZE + 1, tm) is False

    # Only the bottom-right corner touches the wall tile (1, 1).
    # Box spans tile (0,0) and just reaches into (1,1) at its bottom-right.
    assert corners_clear(1, 1, TILE_SIZE, tm) is False

    # Only the top-left corner touches a wall tile.
    grid2 = [[TILE_FLOOR] * 3 for _ in range(3)]
    grid2[0][0] = TILE_WALL
    tm2 = _map(grid2)
    # Box starts at pixel 1 so top-left is tile (0,0) but other corners are in
    # tile (1,0)/(1,1). Adjust size so only top-left samples tile (0,0):
    # size 1 samples the same pixel for all corners, so use a box whose
    # bottom-right is inside tile (1,1) while top-left is in wall tile (0,0).
    assert corners_clear(1, 1, 28, tm2) is False
    # Starting at tile (1,1) avoids the wall tile completely.
    assert corners_clear(TILE_SIZE, TILE_SIZE, 28, tm2) is True


def test_corner_exactly_on_tile_border_belongs_to_adjacent_tile():
    # Tile (0,0) is floor, tile (1,0) is wall. A 1px box at x=31 is tile 0;
    # at x=32 it is tile 1 and thus blocked.
    grid = [[TILE_FLOOR, TILE_WALL]]
    tm = _map(grid)
    assert corners_clear(31, 0, 1, tm) is True
    assert corners_clear(32, 0, 1, tm) is False


def test_out_of_bounds_is_blocking():
    tm = _map([[TILE_FLOOR] * 3 for _ in range(3)])
    # Top-left negative coordinate -> tile (-1, ...) treated as wall.
    assert corners_clear(-1, 0, 10, tm) is False
    assert corners_clear(0, -1, 10, tm) is False
    # Box extends past the right/bottom edge -> OOB corner is a wall.
    assert corners_clear(3 * TILE_SIZE - 5, 0, 10, tm) is False
    assert corners_clear(0, 3 * TILE_SIZE - 5, 10, tm) is False
    # Exactly reaching the last pixel inside the map is clear.
    assert corners_clear(3 * TILE_SIZE - 10, 0, 10, tm) is True


def test_exit_tile_is_walkable():
    tm = _map([[TILE_EXIT, TILE_FLOOR]])
    assert corners_clear(0, 0, TILE_SIZE, tm) is True


def test_wall_tile_blocks():
    tm = _map([[TILE_WALL, TILE_FLOOR]])
    assert corners_clear(0, 0, TILE_SIZE, tm) is False
    assert corners_clear(TILE_SIZE, 0, TILE_SIZE, tm) is True


def test_fractional_negative_coordinates_floor_to_out_of_bounds_tile():
    tm = _map([[TILE_FLOOR] * 3 for _ in range(3)])
    # Values in (-1, 0) must belong to tile -1 (out of bounds / wall), not 0.
    assert corners_clear(-0.5, 0, 10, tm) is False
    assert corners_clear(0, -0.5, 10, tm) is False
    assert corners_clear(-0.5, -0.5, 10, tm) is False
    # Positive fractional coordinates still resolve to their containing tile.
    assert corners_clear(0.5, 0.5, 10, tm) is True


def test_line_of_sight_clear_across_open_floor_and_blocked_by_wall():
    open_tm = _map([[TILE_FLOOR] * 4 for _ in range(3)])
    assert line_of_sight_clear(16, 16, 3 * TILE_SIZE + 16, 16, open_tm) is True

    grid = [[TILE_FLOOR, TILE_WALL, TILE_FLOOR] for _ in range(3)]
    wall_tm = _map(grid)
    assert line_of_sight_clear(16, 16, 2 * TILE_SIZE + 16, 16, wall_tm) is False


def test_line_of_sight_same_point_checks_tile():
    tm = _map([[TILE_FLOOR, TILE_WALL]])
    assert line_of_sight_clear(16, 16, 16, 16, tm) is True
    assert line_of_sight_clear(TILE_SIZE + 16, 16, TILE_SIZE + 16, 16, tm) is False


def test_line_of_sight_diagonal_blocked_by_wall():
    grid = [
        [TILE_FLOOR, TILE_FLOOR, TILE_FLOOR],
        [TILE_FLOOR, TILE_WALL, TILE_FLOOR],
        [TILE_FLOOR, TILE_FLOOR, TILE_FLOOR],
    ]
    tm = _map(grid)
    assert line_of_sight_clear(16, 16, 2 * TILE_SIZE + 16, 2 * TILE_SIZE + 16, tm) is False


def test_line_of_sight_open_diagonal_and_vertical_are_clear():
    tm = _map([[TILE_FLOOR] * 4 for _ in range(4)])
    assert line_of_sight_clear(16, 16, 2 * TILE_SIZE + 16, 2 * TILE_SIZE + 16, tm) is True
    assert line_of_sight_clear(16, 16, 16, 3 * TILE_SIZE + 16, tm) is True


def test_line_of_sight_endpoint_out_of_bounds_is_blocked():
    tm = _map([[TILE_FLOOR] * 3 for _ in range(3)])
    assert line_of_sight_clear(16, 16, -16, 16, tm) is False
