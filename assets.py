# assets.py — Asset path resolution and cached image loading.

import logging
from pathlib import Path

import pygame

logger = logging.getLogger(__name__)

ASSETS_DIR = Path(__file__).resolve().parent / "assets"

# Cache both successful loads and misses so missing assets do not hit disk
# every frame when a renderer falls back to its primitive drawing.
_image_cache: dict[str, pygame.Surface | None] = {}


def asset_path(relative_path: str | Path) -> Path:
    """Return the absolute path of an asset relative to the assets/ folder."""
    return ASSETS_DIR / Path(relative_path)


def load_image(relative_path: str | Path) -> pygame.Surface | None:
    """
    Load (and cache) a PNG/image from assets/.

    Returns None when the file is missing or cannot be loaded, allowing
    callers to fall back to procedural rendering.
    """
    path = asset_path(relative_path)
    key = path.as_posix()
    if key in _image_cache:
        return _image_cache[key]

    if not path.is_file():
        _image_cache[key] = None
        return None

    try:
        surface = pygame.image.load(str(path))
        # .convert_alpha() needs an active display; skip it for headless tests.
        if pygame.display.get_surface() is not None:
            surface = surface.convert_alpha()
    except (pygame.error, OSError) as exc:
        logger.warning("Failed to load image asset %s: %s", path, exc)
        surface = None

    _image_cache[key] = surface
    return surface


def load_spritesheet(
    relative_path: str | Path, frame_width: int, frame_height: int
) -> list[list[pygame.Surface]] | None:
    """
    Load an image and slice it into a grid of equal-sized frame surfaces.

    Returns rows of frames (``rows[row][col]``), or ``None`` if the image is
    missing/unreadable. Partial trailing cells are ignored.
    """
    sheet = load_image(relative_path)
    if sheet is None:
        return None
    cols = sheet.get_width() // frame_width
    rows = sheet.get_height() // frame_height
    if cols == 0 or rows == 0:
        return None
    return [
        [
            sheet.subsurface(
                pygame.Rect(col * frame_width, row * frame_height,
                            frame_width, frame_height)
            )
            for col in range(cols)
        ]
        for row in range(rows)
    ]


def clear_cache() -> None:
    """Clear the image cache (useful for tests or hot-reloading assets)."""
    _image_cache.clear()
