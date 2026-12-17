# tilemap.py — Tile map rendering, wall-query logic, and per-map themes.

from dataclasses import dataclass
import pygame
from settings import (
    TILE_SIZE, SCREEN_WIDTH, SCREEN_HEIGHT,
    WALL_COLOR, FLOOR_COLOR,
    DUNGEON_WALL_COLOR, DUNGEON_FLOOR_COLOR,
    TILE_WALL, TILE_EXIT,
)


# ---- Themes ------------------------------------------------------------

@dataclass(frozen=True)
class Theme:
    """Immutable colour palette for a map."""
    wall_color: tuple
    floor_color: tuple


TOWN_THEME = Theme(WALL_COLOR, FLOOR_COLOR)
DUNGEON_THEME = Theme(DUNGEON_WALL_COLOR, DUNGEON_FLOOR_COLOR)


def _wall_border(theme: Theme) -> tuple:
    return tuple(max(0, c - 20) for c in theme.wall_color)


def _floor_border(theme: Theme) -> tuple:
    return tuple(max(0, c - 15) for c in theme.floor_color)


def _exit_fill(theme: Theme) -> tuple:
    """EXIT tiles use a slightly brighter floor so they read as portals."""
    return tuple(min(255, c + 25) for c in theme.floor_color)


def _exit_border(theme: Theme) -> tuple:
    return tuple(min(255, c + 40) for c in theme.floor_color)


# ---- TileMap class -----------------------------------------------------

class TileMap:
    """
    Holds tile data, pre-renders the full map once, and blits only the
    visible portion when drawing.
    """

    def __init__(self, grid: list, theme: Theme = TOWN_THEME):
        """
        Args:
            grid:  2-D list [row][col] of tile type integers.
                   Row 0 is the top of the map.
            theme: Theme supplying wall/floor colors for this map instance.
        """
        self._data   = grid
        self._height = len(grid)
        self._width  = len(grid[0]) if self._height > 0 else 0
        self.theme   = theme
        self._surface = self._prerender()

    # ------------------------------------------------------------------ #
    #  Properties                                                          #
    # ------------------------------------------------------------------ #

    @property
    def width(self) -> int:
        """Map width in tiles."""
        return self._width

    @property
    def height(self) -> int:
        """Map height in tiles."""
        return self._height

    # ------------------------------------------------------------------ #
    #  Pre-rendering                                                       #
    # ------------------------------------------------------------------ #

    def _prerender(self) -> pygame.Surface:
        """Render every tile once onto an internal surface."""
        surface = pygame.Surface((self._width * TILE_SIZE, self._height * TILE_SIZE))
        # .convert() needs an active display; skip it for headless tests
        if pygame.display.get_surface() is not None:
            surface = surface.convert()

        theme        = self.theme
        wall_fill    = theme.wall_color
        wall_border  = _wall_border(theme)
        floor_fill   = theme.floor_color
        floor_border = _floor_border(theme)
        exit_fill    = _exit_fill(theme)
        exit_border  = _exit_border(theme)

        for row in range(self._height):
            for col in range(self._width):
                tile_type = self._data[row][col]

                if tile_type == TILE_WALL:
                    fill_color   = wall_fill
                    border_color = wall_border
                elif tile_type == TILE_EXIT:
                    fill_color   = exit_fill
                    border_color = exit_border
                else:
                    # TILE_FLOOR (and any future floor-like tiles)
                    fill_color   = floor_fill
                    border_color = floor_border

                rect = pygame.Rect(col * TILE_SIZE, row * TILE_SIZE, TILE_SIZE, TILE_SIZE)
                pygame.draw.rect(surface, fill_color,   rect)
                pygame.draw.rect(surface, border_color, rect, 1)  # 1-px border

        return surface

    # ------------------------------------------------------------------ #
    #  Public API                                                          #
    # ------------------------------------------------------------------ #

    def is_wall(self, tile_x: int, tile_y: int) -> bool:
        """
        Return True if the tile at (tile_x, tile_y) blocks movement.

        Out-of-bounds coords are treated as walls.
        TILE_EXIT (value 2) is walkable — returns False.
        """
        if tile_x < 0 or tile_y < 0 or tile_x >= self._width or tile_y >= self._height:
            return True
        tile = self._data[tile_y][tile_x]
        # TILE_WALL (1) blocks; everything else (FLOOR=0, EXIT=2) is walkable
        return tile == TILE_WALL

    def get_tile(self, tile_x: int, tile_y: int) -> int:
        """Return the tile type at (tile_x, tile_y), or TILE_WALL if out of bounds."""
        if tile_x < 0 or tile_y < 0 or tile_x >= self._width or tile_y >= self._height:
            return TILE_WALL
        return self._data[tile_y][tile_x]

    def draw(self, surface: pygame.Surface, camera_offset: tuple):
        """
        Blit the visible portion of the pre-rendered map onto *surface*.

        Args:
            surface:       The pygame surface to draw onto.
            camera_offset: (offset_x, offset_y) — world-pixel position of the
                           screen's top-left corner (from Camera.offset).
        """
        off_x, off_y = camera_offset

        # Source position inside the pre-rendered map (clamped to >= 0)
        src_x = int(off_x)
        src_y = int(off_y)
        dst_x = 0
        dst_y = 0
        if src_x < 0:
            dst_x = -src_x
            src_x = 0
        if src_y < 0:
            dst_y = -src_y
            src_y = 0

        # Clip the source area to the map bounds
        area_w = min(SCREEN_WIDTH - dst_x, self._surface.get_width() - src_x)
        area_h = min(SCREEN_HEIGHT - dst_y, self._surface.get_height() - src_y)
        if area_w <= 0 or area_h <= 0:
            return

        surface.blit(self._surface, (dst_x, dst_y), (src_x, src_y, area_w, area_h))
