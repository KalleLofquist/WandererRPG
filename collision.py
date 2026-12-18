# collision.py — Shared collision detection utilities.

import math

from settings import TILE_SIZE


def line_of_sight_clear(x0: float, y0: float, x1: float, y1: float, tilemap) -> bool:
    """
    Return True if the straight segment from (x0, y0) to (x1, y1) crosses
    no wall tiles.

    The segment is approximated by sampling at sub-tile intervals
    (TILE_SIZE / 8) using floor-based tile lookup; a segment that only
    grazes a tiny corner sliver of a wall tile can be missed. Endpoints are
    included so a segment starting or ending inside a wall is also blocked.
    """
    dx = x1 - x0
    dy = y1 - y0
    dist = math.hypot(dx, dy)

    steps = max(1, int(math.ceil(dist / (TILE_SIZE / 8))))
    for i in range(steps + 1):
        t = i / steps
        x = x0 + dx * t
        y = y0 + dy * t
        tx = math.floor(x / TILE_SIZE)
        ty = math.floor(y / TILE_SIZE)
        if tilemap.is_wall(tx, ty):
            return False
    return True


def corners_clear(x: float, y: float, size: int, tilemap) -> bool:
    """
    Check if all four corners of a size×size bounding box at (x, y) are on walkable floor tiles.
    
    Args:
        x, y: Top-left corner in world-pixel space.
        size: Side length of the bounding box (typically PLAYER_SIZE or ENEMY_SIZE).
        tilemap: TileMap instance for wall queries.
    
    Returns:
        True if all four corners are floor tiles; False if any corner is a wall.
    """
    corners = [
        (x,             y),
        (x + size - 1,  y),
        (x,             y + size - 1),
        (x + size - 1,  y + size - 1),
    ]
    for cx, cy in corners:
        tile_x = math.floor(cx / TILE_SIZE)
        tile_y = math.floor(cy / TILE_SIZE)
        if tilemap.is_wall(tile_x, tile_y):
            return False
    return True
