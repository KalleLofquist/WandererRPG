# tests/test_tilemap.py — wall queries, per-map themes and pre-rendered drawing.

import dataclasses

import pygame
import pytest

import tilemap as tilemap_mod
from camera import Camera
from settings import (
    DUNGEON_FLOOR_COLOR,
    DUNGEON_WALL_COLOR,
    FLOOR_COLOR,
    SCREEN_HEIGHT,
    SCREEN_WIDTH,
    TILE_EXIT,
    TILE_FLOOR,
    TILE_SIZE,
    TILE_WALL,
    WALL_COLOR,
)
from tilemap import DUNGEON_THEME, TOWN_THEME, Theme, TileMap

GRID = [
    [TILE_WALL, TILE_FLOOR, TILE_EXIT],
    [TILE_FLOOR, TILE_WALL, TILE_FLOOR],
    [TILE_EXIT, TILE_FLOOR, TILE_FLOOR],
]


def _screen():
    surface = pygame.Surface((SCREEN_WIDTH, SCREEN_HEIGHT))
    surface.fill((0, 0, 0))
    return surface


def _exit_fill(theme):
    return tuple(min(255, c + 25) for c in theme.floor_color)


def test_dimensions_and_default_theme():
    tm = TileMap(GRID)
    assert tm.width == 3
    assert tm.height == 3
    assert tm.theme is TOWN_THEME


def test_themes_are_immutable_and_distinct():
    assert TOWN_THEME.wall_color == WALL_COLOR
    assert TOWN_THEME.floor_color == FLOOR_COLOR
    assert DUNGEON_THEME.wall_color == DUNGEON_WALL_COLOR
    assert DUNGEON_THEME.floor_color == DUNGEON_FLOOR_COLOR
    with pytest.raises(dataclasses.FrozenInstanceError):
        TOWN_THEME.wall_color = (1, 2, 3)
    custom = Theme((1, 2, 3), (4, 5, 6))
    assert custom != TOWN_THEME


def test_wall_queries_and_get_tile():
    tm = TileMap(GRID)
    assert tm.is_wall(0, 0) is True
    assert tm.is_wall(1, 0) is False
    assert tm.is_wall(2, 0) is False      # EXIT is walkable
    assert tm.is_wall(1, 1) is True
    assert tm.is_wall(0, 2) is False     # EXIT is walkable

    assert tm.get_tile(0, 0) == TILE_WALL
    assert tm.get_tile(1, 0) == TILE_FLOOR
    assert tm.get_tile(2, 0) == TILE_EXIT
    assert tm.get_tile(2, 2) == TILE_FLOOR

    # Out of bounds is always a wall / TILE_WALL.
    for x, y in ((-1, 0), (0, -1), (3, 0), (0, 3), (99, 99)):
        assert tm.is_wall(x, y) is True
        assert tm.get_tile(x, y) == TILE_WALL


def test_prerender_surface_covers_full_map():
    tm = TileMap(GRID)
    assert tm._surface.get_size() == (3 * TILE_SIZE, 3 * TILE_SIZE)


def test_draw_at_origin_uses_theme_colors():
    town = TileMap(GRID, theme=TOWN_THEME)
    dungeon = TileMap(GRID, theme=DUNGEON_THEME)
    assert town.theme is TOWN_THEME
    assert dungeon.theme is DUNGEON_THEME

    town_screen = _screen()
    town.draw(town_screen, (0, 0))
    dungeon_screen = _screen()
    dungeon.draw(dungeon_screen, (0, 0))

    # Tile centre pixels carry the fill colours.
    floor_center = (1 * TILE_SIZE + 16, 0 * TILE_SIZE + 16)
    wall_center = (0 * TILE_SIZE + 16, 0 * TILE_SIZE + 16)
    exit_center = (2 * TILE_SIZE + 16, 0 * TILE_SIZE + 16)

    assert town_screen.get_at(floor_center)[:3] == FLOOR_COLOR
    assert town_screen.get_at(wall_center)[:3] == WALL_COLOR
    assert town_screen.get_at(exit_center)[:3] == _exit_fill(TOWN_THEME)

    assert dungeon_screen.get_at(floor_center)[:3] == DUNGEON_FLOOR_COLOR
    assert dungeon_screen.get_at(wall_center)[:3] == DUNGEON_WALL_COLOR
    assert dungeon_screen.get_at(exit_center)[:3] == _exit_fill(DUNGEON_THEME)

    # The two instances render with independent colours.
    assert town_screen.get_at(floor_center) != dungeon_screen.get_at(floor_center)
    assert town_screen.get_at(wall_center) != dungeon_screen.get_at(wall_center)


def test_draw_with_positive_offset():
    tm = TileMap(GRID)
    screen = _screen()
    tm.draw(screen, (TILE_SIZE, TILE_SIZE))
    # Screen (0,0) now shows world pixel (32,32), the top-left of tile (1,1).
    # Tile (1,1) is a wall; tile (2,1) is floor.
    assert screen.get_at((16, 16))[:3] == WALL_COLOR          # tile (1,1)
    assert screen.get_at((48, 16))[:3] == FLOOR_COLOR         # tile (2,1)
    # Map only covers 64x64 px from the origin; the rest stays black.
    assert screen.get_at((70, 70))[:3] == (0, 0, 0)


def test_draw_with_fractional_offset_truncates():
    tm = TileMap(GRID)
    screen = _screen()
    tm.draw(screen, (10.5, 7.9))
    # int(10.5)=10, int(7.9)=7: screen (0,0) shows world (10,7), the interior
    # of wall tile (0, 0).
    assert screen.get_at((0, 0))[:3] == WALL_COLOR
    # Tile (1,0) centre world (48,16) -> screen (48 - 10, 16 - 7) = (38, 9).
    assert screen.get_at((38, 9))[:3] == FLOOR_COLOR


def test_draw_with_negative_offset():
    tm = TileMap(GRID)
    screen = _screen()
    tm.draw(screen, (-20, -10))
    # Destination is clipped to (20, 10); pixels outside remain background.
    assert screen.get_at((0, 0))[:3] == (0, 0, 0)
    assert screen.get_at((19, 10))[:3] == (0, 0, 0)
    # Tile (0,0) centre world (16,16) -> screen (16 + 20, 16 + 10) = (36, 26).
    assert screen.get_at((36, 26))[:3] == WALL_COLOR
    # Tile (1,0) centre world (48,16) -> screen (68, 26).
    assert screen.get_at((68, 26))[:3] == FLOOR_COLOR


def test_draw_offset_outside_map_draws_nothing():
    tm = TileMap(GRID)
    screen = _screen()
    tm.draw(screen, (200, 200))
    assert screen.get_at((0, 0))[:3] == (0, 0, 0)
    screen2 = _screen()
    tm.draw(screen2, (3 * TILE_SIZE, 0))  # exactly past the right edge
    assert screen2.get_at((0, 0))[:3] == (0, 0, 0)


def test_draw_with_camera_offset_including_shake():
    tm = TileMap(GRID)
    cam = Camera(3 * TILE_SIZE, 3 * TILE_SIZE)
    cam.offset_x = 0.0
    cam.offset_y = 0.0
    cam.shake_offset_x = 5.0
    cam.shake_offset_y = 7.0
    screen = _screen()
    tm.draw(screen, cam.offset)
    # Tile (1,0) centre world (48,16) -> screen (48-5, 16-7) = (43, 9).
    assert screen.get_at((43, 9))[:3] == FLOOR_COLOR
    # Tile (1,1) centre world (48,48) -> screen (43, 41).
    assert screen.get_at((43, 41))[:3] == WALL_COLOR


def test_draw_large_map_scrolled():
    tm = TileMap([[TILE_FLOOR] * 30 for _ in range(30)])
    screen = _screen()
    tm.draw(screen, (100, 50))
    # Screen pixel (0,0) maps to world (100, 50) -> interior of floor tile (3,1).
    assert screen.get_at((0, 0))[:3] == FLOOR_COLOR
    assert screen.get_at((SCREEN_WIDTH - 1, SCREEN_HEIGHT - 1))[:3] == FLOOR_COLOR


def test_construct_without_display_uses_plain_surface(monkeypatch):
    monkeypatch.setattr(pygame.display, "get_surface", lambda: None)
    tm = TileMap(GRID)
    assert tm._surface.get_size() == (3 * TILE_SIZE, 3 * TILE_SIZE)
    screen = _screen()
    tm.draw(screen, (0, 0))
    assert screen.get_at((16, 16))[:3] == WALL_COLOR


def test_theme_helpers_are_pure():
    assert tilemap_mod._wall_border(TOWN_THEME) == tuple(
        max(0, c - 20) for c in WALL_COLOR
    )
    assert tilemap_mod._floor_border(DUNGEON_THEME) == tuple(
        max(0, c - 15) for c in DUNGEON_FLOOR_COLOR
    )
